"""Explicit actor queries for PCs, NPCs, mounts and independently arrived NPCs.

An allied NPC stays a profile NPC. Side does not imply a Character injury
table, Fate resource or membership of the original PC/enemy source rosters.
These helpers propose typed bank updates; the native owner admits receipts.
"""
from __future__ import annotations

from dataclasses import replace
from contextvars import ContextVar
from functools import wraps

from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState,injury_is_defeated
from towr.domain.pc_companion_models import PcMountCompanionState, _actor_id, _readmit_npc_snapshot
from towr.domain.pc_mount_models import PcMountedState
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_inventory_models import WeaponInventoryState


_actor_query_admissions: ContextVar[dict[tuple[object, ...], object] | None] = ContextVar(
    'actor_query_admissions', default=None)
_actor_query_tactics: ContextVar[dict | None] = ContextVar('actor_query_tactics', default=None)


def _actor_query_operation(operation):
    """Reuse actor-query audits only during one synchronous pure calculation.

    Do not apply to execution, RNG or external callbacks. Each outer invocation
    owns a fresh memo; nested pure queries share it. Constructors and cold source/result
    admission still use the unconditional full snapshot validator.
    """
    @wraps(operation)
    def calculate(*args, **kwargs):
        if _actor_query_admissions.get() is not None:
            return operation(*args, **kwargs)
        token = _actor_query_admissions.set({})
        tactics_token = _actor_query_tactics.set({})
        try:
            return operation(*args, **kwargs)
        finally:
            _actor_query_tactics.reset(tactics_token)
            _actor_query_admissions.reset(token)
    return calculate


def _readmit_actor_snapshot(snapshot):
    admissions = _actor_query_admissions.get()
    key = ('snapshot', id(snapshot))
    if admissions is not None and admissions.get(key) is snapshot:
        return
    _readmit_npc_snapshot(snapshot)
    if admissions is not None:
        # Retain the actual object: an id alone could be reused after GC.
        admissions[key] = snapshot
        admissions[('definition', id(snapshot.definition))] = snapshot.definition


def _readmit_actor_definition(definition):
    """Query-only reuse; NpcDefinition constructors remain unconditional."""
    admissions = _actor_query_admissions.get()
    key = ('definition', id(definition))
    if admissions is not None and admissions.get(key) is definition:
        return
    replace(definition)
    if admissions is not None:
        admissions[key] = definition


def _readmit_actor_companion(row):
    admissions = _actor_query_admissions.get()
    key = ('companion', id(row))
    if admissions is not None and admissions.get(key) is row:
        return
    replace(row)
    if admissions is not None:
        admissions[key] = row
        admissions[('snapshot', id(row.snapshot))] = row.snapshot
        admissions[('definition', id(row.snapshot.definition))] = row.snapshot.definition


def _readmit_actor_summon(row):
    admissions = _actor_query_admissions.get()
    key = ('summon', id(row))
    if admissions is not None and admissions.get(key) is row:
        return
    from towr.domain.faith_prayer_test_models import _same
    if not _same(row, replace(row)):
        raise ValueError('summoned actor differs from its complete canonical physical source')
    _readmit_actor_snapshot(row.snapshot)
    if admissions is not None:
        admissions[key] = row


def _readmit_actor_reinforcement(row):
    admissions=_actor_query_admissions.get()
    key=('reinforcement',id(row))
    if admissions is not None and admissions.get(key) is row:return
    from towr.domain.faith_prayer_test_models import _same
    if not _same(row,replace(row)):
        raise ValueError('reinforcement changed its complete canonical physical source')
    _readmit_actor_snapshot(row.snapshot)
    if admissions is not None:admissions[key]=row


def _companions(state) -> tuple[PcMountCompanionState, ...]:
    rows = state.companions
    if type(rows) is not tuple or any(type(row) is not PcMountCompanionState for row in rows):
        raise TypeError('companion actors require an exact ordered state bank')
    from towr.domain._pc_runtime_frame import owned_pc_runtime_frame
    if owned_pc_runtime_frame(state) is None:
        for row in rows:
            _readmit_actor_companion(row)
    if len({row.rider_id for row in rows}) != len(rows):
        raise ValueError('each rider owns exactly one actual mount companion')
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    source_ids = (*state.source.pc_activation_order, *pc_npc_actor_ids(state))
    if any(row.snapshot.state.actor_id in source_ids for row in rows):
        raise ValueError('mount companion identity collides with an original or arrived actor')
    if any(row.rider_id not in source_ids for row in rows):
        raise ValueError('mount companion must retain its actual source rider')
    return rows


def pc_companion(state, actor: str) -> PcMountCompanionState | None:
    _actor_id(actor)
    return next((row for row in _companions(state) if row.snapshot.state.actor_id == actor), None)


def _original_npc(state, actor):
    snapshot = state.enemy(actor)
    from towr.domain._pc_runtime_frame import owned_pc_runtime_frame
    if owned_pc_runtime_frame(state) is None:
        _readmit_actor_snapshot(snapshot)
    from towr.domain.pc_npc_source_registry import pc_npc_current_source
    source = pc_npc_current_source(state,actor)
    if snapshot.definition != source.definition or snapshot.state.side is not source.state.side:
        raise ValueError('NPC actor changed its static definition or source side')
    return snapshot


@_actor_query_operation
def pc_actor_npc_snapshot(state, actor: str):
    _actor_id(actor)
    if actor in state.source.pc_activation_order:
        raise ValueError('a PC actor has no profile NPC snapshot')
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if actor in pc_npc_actor_ids(state):
        return _original_npc(state, actor)
    row = pc_companion(state, actor)
    if row is not None:
        return row.snapshot
    from towr.domain.pc_trained_pet_models import pc_pet
    pet=pc_pet(state,actor)
    if pet is not None:return pet.snapshot
    from towr.domain.pc_summon_registry_models import pc_summon
    summoned = pc_summon(state, actor)
    if summoned is not None:
        return summoned.snapshot
    raise ValueError('actor does not belong to the actual encounter')


def pc_actor_is_pc(state, actor: str) -> bool:
    """Actual injury-role membership, independent of allied/opposing side."""
    _actor_id(actor)
    if actor in state.source.pc_activation_order:
        return True
    pc_actor_npc_snapshot(state, actor)
    return False


@_actor_query_operation
def pc_actor_side(state, actor: str) -> CombatSide:
    _actor_id(actor)
    if actor in state.source.pc_activation_order:
        state.participant(actor)
        return CombatSide.PLAYERS_AND_ALLIES
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if actor in pc_npc_actor_ids(state):
        return _original_npc(state, actor).state.side
    row = pc_companion(state, actor)
    if row is not None:
        return row.snapshot.state.side
    from towr.domain.pc_trained_pet_models import pc_pet
    pet=pc_pet(state,actor)
    if pet is not None:return pet.snapshot.state.side
    from towr.domain.pc_summon_registry_models import pc_summon
    summoned = pc_summon(state, actor)
    if summoned is not None:
        return summoned.snapshot.state.side
    raise ValueError('actor does not belong to the actual encounter')


def pc_actor_injury(state, actor: str):
    _actor_id(actor)
    if actor in state.source.pc_activation_order:
        injury = state.participant(actor).injury
        if type(injury) is not CharacterInjuryState:
            raise TypeError('PC actor requires its exact CharacterInjuryState')
        replace(injury)
        return injury
    return pc_actor_npc_snapshot(state, actor).state.injury


def pc_actor_character_body(state,actor:str):
    """Anatomical view for a PC or actual NPC Champion, never a profile NPC."""
    if actor in state.source.pc_activation_order:
        return state.participant(actor)
    from towr.domain.pc_npc_champion_models import npc_champion_body
    return npc_champion_body(state,actor)


def pc_actor_inventory(state, actor: str):
    pc_actor_side(state, actor)  # Exact actor/source admission precedes the view.
    inventory = (state.participant(actor).weapon_inventory
        if actor in state.source.pc_activation_order else pc_actor_npc_snapshot(state, actor).state.weapon_inventory)
    if inventory is not None:
        if type(inventory) is not WeaponInventoryState:
            raise TypeError('actor inventory requires its exact actual typed source')
        replace(inventory)
    return inventory


def _detached_alive(state, row: PcMountCompanionState) -> bool:
    mounts = state.mounts
    if type(mounts) is not tuple or any(type(mount) is not PcMountedState for mount in mounts):
        raise TypeError('companion activity requires the actual typed mount bank')
    matches = tuple(mount for mount in mounts if mount.actor_id == row.rider_id)
    if len(matches) != 1:
        raise ValueError('companion activity requires its one actual rider mount state')
    mounted, = matches
    replace(mounted)
    from towr.domain.pc_profile_critical_models import pc_critical_kept_alive
    return (row.retained_since_round is not None and not mounted.mounted
        and (not injury_is_defeated(row.snapshot.state.injury)
            or pc_critical_kept_alive(state,row.snapshot.state.actor_id)))


def pc_companion_turn_eligible(state, actor: str) -> bool:
    row = pc_companion(state, actor)
    if row is None or not _detached_alive(state, row):
        return False
    current = state.round_state.round_number
    if type(current) is not int or current < 1:
        raise ValueError('companion turn requires the actual positive combat round')
    return current > row.retained_since_round


def pc_active_actor_ids(state, side: CombatSide | None = None) -> tuple[str, ...]:
    if side is not None and type(side) is not CombatSide:
        raise TypeError('actor side filter requires an exact CombatSide or None')
    return _pc_actor_activation_order(state, side)


@_actor_query_operation
def pc_retained_activation_order(state, clock, retained: tuple[str, ...]) -> tuple[str, ...]:
    """Keep earlier slots alongside confirmed arrivals in the supplied clock."""
    known = frozenset((*retained, *(row.entity_id for row in clock.participants)))
    order = _pc_actor_activation_order(state, None, known)
    if frozenset(order) != known:
        raise ValueError('a lifetime participant requires a committed activation position')
    priority = frozenset(clock.opening_priority_entity_ids)
    return tuple(actor for opening in (True, False) for side in clock.side_order
        for actor in order if (actor in priority) is opening and pc_actor_side(state, actor) is side)


@_actor_query_operation
def _pc_actor_activation_order(state, side, retained_ids=None) -> tuple[str, ...]:
    companions = _companions(state)
    from towr.domain.pc_summon_registry_models import pc_summon_bank
    summons = pc_summon_bank(state)
    from towr.domain.pc_npc_source_registry import _reinforcements
    reinforcements = _reinforcements(state)
    from towr.domain.pc_daemon_rift_models import PcDaemonArrival
    ordered = []
    visited = set()

    def arrived_children(actor,current_side):
        # Native history binds the order across Howl and Miracle arrivals.
        # A pure Howl-only component view can retain its original bank order.
        if not summons and not reinforcements:
            return ()
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_summon_models import PcSummonPrayerEffect
        history=getattr(state,'history',())
        if type(history) is not tuple:
            raise TypeError('arrival activation order requires its immutable actual history')
        children=[]
        for index,row in enumerate(summons):
            if row.source.summoner_id!=actor or row.snapshot.state.side is not current_side:
                continue
            from towr.domain.pc_profile_critical_models import pc_critical_kept_alive
            if retained_ids is None and (row.vanished or (injury_is_defeated(row.snapshot.state.injury)
                    and not pc_critical_kept_alive(state,row.source.actor_id))):
                continue
            position=next((position for position,proof in enumerate(history)
                if type(proof) is PcPrayerEffectProof and type(proof.effect) is PcSummonPrayerEffect
                and proof.effect.creature.actor_id==row.source.actor_id),None)
            key=(-1,index) if position is None else (position,0)
            children.append((key,row.source.actor_id))
        for row in reinforcements:
            if row.source.summoner_id==actor and row.snapshot.state.side is current_side:
                children.append(((row.source.history_index,row.source.index),row.source.actor_id))
        return tuple(child for _,child in sorted(children,key=lambda item:item[0]))

    def visit(actor,current_side,descend):
        if actor in visited:
            raise ValueError('an actual actor cannot occupy two activation positions')
        visited.add(actor)
        arrival=next((row for row in reinforcements if row.source.actor_id==actor),None)
        if retained_ids is not None:
            if actor in retained_ids:
                ordered.append(actor)
        elif pc_actor_side(state, actor) is current_side:
            injury = pc_actor_injury(state, actor)
            from towr.domain.pc_beast_command_models import pc_beast_departed_actor_ids
            from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
            from towr.domain.pc_group_retreat_models import retreat_departed_pc_ids
            from towr.domain.pc_profile_critical_models import pc_critical_kept_alive
            alive = ((not injury_is_defeated(injury) or pc_critical_kept_alive(state,actor)) and actor not in state.exited_npc_ids
                and actor not in pc_beast_departed_actor_ids(state)
                and actor not in rift_departed_actor_ids(state) and actor not in retreat_departed_pc_ids(state)
                and (arrival is None or not arrival.departed))
            if alive:
                ordered.append(actor)
        # A dead/departed anchor does not erase an independently living NPC.
        for row in companions:
            if (row.rider_id == actor and row.snapshot.state.side is current_side
                    and (_detached_alive(state, row) if retained_ids is None
                        else row.snapshot.state.actor_id in retained_ids)):
                descend(row.snapshot.state.actor_id,current_side,descend)
        for child in arrived_children(actor,current_side):
            descend(child,current_side,descend)

    for current_side in CombatSide:
        if side is not None and current_side is not side:
            continue
        order=(state.source.player_activation_order if current_side is CombatSide.PLAYERS_AND_ALLIES
            else state.source.enemy_activation_order)
        for row in reinforcements:
            if (type(row.source.arrival) is PcDaemonArrival and row.snapshot.state.side is current_side
                    and row.source.actor_id not in visited):
                visit(row.source.actor_id, current_side,visit)
        for actor in order:
            visit(actor,current_side,visit)
    if any(row.source.actor_id not in visited for row in reinforcements
            if side is None or row.snapshot.state.side is side):
        raise ValueError('a reinforcement lacks its actual invoker activation position')
    return tuple(ordered)


def pc_opponent_ids(state, actor: str) -> tuple[str, ...]:
    side = pc_actor_side(state, actor)
    return pc_combatant_actor_ids(state,
        CombatSide.OPPOSITION if side is CombatSide.PLAYERS_AND_ALLIES else CombatSide.PLAYERS_AND_ALLIES)


def pc_attached_monstrosity(state, actor: str) -> PcMountCompanionState | None:
    """Actual Monstrosity body sharing the physical position of its rider."""
    _actor_id(actor)
    if not any(row.snapshot.state.actor_id == actor and row.snapshot.definition.monstrosity is not None
            for row in state.companions):
        return None
    body = pc_companion(state, actor)
    mounted = next((row for row in state.mounts if row.actor_id == body.rider_id), None)
    if mounted is None or not mounted.mounted or body.retained_since_round is not None:
        return None
    replace(mounted)
    return body


def pc_spatial_actor_id(state, actor: str) -> str:
    """Resolve a ridden Monstrosity to the one actual movement entity."""
    body = pc_attached_monstrosity(state, actor)
    return actor if body is None else body.rider_id


def pc_attack_target_ids(state, actor: str) -> tuple[str, ...]:
    """Separate direct target eligibility from round/formation membership."""
    from towr.domain.pc_gullet_models import gullet_target_allowed
    opponents = tuple(target for target in pc_opponent_ids(state, actor)
        if gullet_target_allowed(state,actor,target))
    attached = tuple(row.snapshot.state.actor_id for row in state.companions
        if row.rider_id in opponents and row.snapshot.definition.monstrosity is not None
        and not injury_is_defeated(row.snapshot.state.injury)
        and pc_attached_monstrosity(state, row.snapshot.state.actor_id) is not None)
    return (*opponents, *attached)


def pc_combatant_actor_ids(state, side: CombatSide | None = None) -> tuple[str,...]:
    """Voluntary action/target candidates, separate from physically living bodies.

    A living Justice defeat preserves the raw round/area body list so that
    existing fire and wound end phases continue while this battle continues.
    """
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    from towr.domain.pc_profile_critical_models import pc_critical_kept_alive
    defeated=frozenset(pc_justice_defeated_actor_ids(state))
    return tuple(actor for actor in pc_active_actor_ids(state,side)
        if actor not in defeated and not pc_critical_kept_alive(state,actor))


def pc_actor_npc_update(state, actor: str, *, injury=None, snapshot=None) -> dict:
    if (injury is None) == (snapshot is None):
        raise ValueError('NPC bank update requires exactly one injury or complete snapshot')
    before = pc_actor_npc_snapshot(state, actor)
    if injury is not None:
        if type(injury) not in (ProfileInjuryState, CharacterInjuryState):
            raise TypeError('NPC bank update requires an exact typed injury state')
        replace(injury)
        after = replace(before, state=replace(before.state, injury=injury))
    else:
        after = snapshot
    _readmit_npc_snapshot(after)
    if (after.definition != before.definition or after.state.actor_id != actor
            or after.state.definition_id != before.state.definition_id or after.state.side is not before.state.side):
        raise ValueError('NPC bank update changed actual identity, static source or side')
    companion = pc_companion(state, actor)
    if companion is not None:
        return dict(companions=tuple(replace(row, snapshot=after) if row.rider_id == companion.rider_id else row
            for row in state.companions))
    from towr.domain.pc_trained_pet_models import pc_pet
    if pc_pet(state,actor) is not None:
        return dict(pets=tuple(replace(row,snapshot=after) if row.actor_id==actor else row for row in state.pets))
    from towr.domain.pc_summon_registry_models import pc_summon
    summoned = pc_summon(state, actor)
    if summoned is not None:
        if summoned.vanished:
            raise ValueError('a vanished summoned body cannot receive a new physical update')
        return dict(summons=tuple(replace(row, snapshot=after) if row.source.actor_id == actor else row
            for row in state.summons))
    from towr.domain.pc_npc_source_registry import _reinforcements
    reinforcements=_reinforcements(state)
    arrival=next((row for row in reinforcements if row.source.actor_id==actor),None)
    if arrival is not None:
        if arrival.departed:
            raise ValueError('a departed reinforcement cannot receive a new physical update')
        return dict(reinforcements=tuple(replace(row,snapshot=after) if row is arrival else row
            for row in reinforcements))
    return dict(enemies=tuple(after if row.state.actor_id == actor else row for row in state.enemies))
