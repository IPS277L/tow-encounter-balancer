"""The finite summoned mount source and its transitions, PG V118,124 and VIII173."""
from __future__ import annotations

from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide
from towr.domain.faith_creature_source_models import _id
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_mount_models import CombatMount, PcMountedState, RiderKind, validate_mount_rider
from towr.domain.pc_companion_models import PcMountCompanionState, mount_companion_actor_id
from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverActionExecutionResult
from towr.domain.pc_battlefield_models import PcBattlefieldState

STEED = PcSpellId.SPECTRAL_STEED
RULE_ID = 'RULE-SPELL-005:spectral-steed'
HORSES = (CombatMount.HORSE, CombatMount.BRETONNIAN_WARHORSE, CombatMount.ELVEN_STEED)


@dataclass(frozen=True, slots=True)
class PcSpectralSteed:
    id: str
    caster_id: str
    rider_id: str
    zone: int
    mount: CombatMount
    departed_mount_confirmation_id: str
    gm_confirmation_id: str
    skull_item_id: str | None = None
    rider_kind: RiderKind | None = None
    recast_round: int | None = None
    initially_mounted: bool = False
    portal_sides: tuple[MiraclePortalSide, ...] = ()

    def __post_init__(self):
        for value in (self.id, self.caster_id, self.rider_id,
                self.departed_mount_confirmation_id, self.gm_confirmation_id):
            _id(value, 'Spectral Steed source')
        if type(self.zone) is not int or type(self.mount) is not CombatMount:
            raise TypeError('Spectral Steed requires its actual zone and mount profile')
        from towr.domain.pc_mount_models import MONSTROSITY_MOUNTS
        if self.mount in MONSTROSITY_MOUNTS:
            raise ValueError('Spectral Steed requires one of its admitted mount sources')
        validate_mount_rider(self.mount, self.rider_kind)
        if type(self.initially_mounted) is not bool:
            raise TypeError('initial spectral mount relation must be explicit')
        if type(self.portal_sides) is not tuple or any(type(side) is not MiraclePortalSide for side in self.portal_sides):
            raise TypeError('spectral steed needs exact declared Portal sides')
        for side in self.portal_sides:
            replace(side)
        if len({side.boundary_id for side in self.portal_sides}) != len(self.portal_sides):
            raise ValueError('spectral steed cannot repeat a Portal boundary')
        if self.recast_round is not None and (type(self.recast_round) is not int or self.recast_round < 2):
            raise ValueError('Spectral Steed replacement requires its actual later round')
        if self.mount not in HORSES:
            _id(self.skull_item_id, 'skull of the departed mount')
        elif self.skull_item_id is not None:
            _id(self.skull_item_id, 'skull of the departed horse')


@dataclass(frozen=True, slots=True)
class PcSpectralArrival:
    effect_id: str
    source: PcSpectralSteed
    instance_id: str
    round_number: int
    mount: PcMountedState
    companion: PcMountCompanionState
    previous_battlefield: PcBattlefieldState
    battlefield: PcBattlefieldState

    def __post_init__(self):
        _id(self.effect_id,'spectral release effect')
        _id(self.instance_id,'spectral spell instance')
        if type(self.round_number) is not int or self.round_number < 0:
            raise ValueError('spectral arrival requires its actual creation round')
        for value,kind in ((self.source,PcSpectralSteed),(self.mount,PcMountedState),
                (self.companion,PcMountCompanionState),(self.previous_battlefield,PcBattlefieldState),
                (self.battlefield,PcBattlefieldState)):
            if type(value) is not kind:
                raise TypeError('spectral arrival retains its complete typed source and bodies')
        if (self.mount.actor_id != self.source.rider_id or self.companion.rider_id != self.source.rider_id
                or self.mount.mount is not self.source.mount
                or self.mount.mounted != (self.round_number == 0 and self.source.initially_mounted)
                or self.companion.retained_since_round != (None if self.mount.mounted else self.round_number)):
            raise ValueError('spectral arrival changed its actual mounted relation')

    @property
    def id(self):
        return self.effect_id + ':spectral-appearance'


@dataclass(frozen=True, slots=True)
class PcSpectralMountProof:
    arrival: PcSpectralArrival
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    previous_battlefield: PcBattlefieldState
    battlefield: PcBattlefieldState
    companion: PcMountCompanionState

    @property
    def actor_id(self):
        return self.request.actor_id

    @property
    def id(self):
        return self.request.id


@dataclass(frozen=True, slots=True)
class PcSpectralEnd:
    id: str
    actor_id: str
    arrival: PcSpectralArrival
    previous_battlefield: PcBattlefieldState
    battlefield: PcBattlefieldState
    falling_actor_id: str | None
    disappears: bool

    @property
    def falling(self):
        return self.falling_actor_id is not None


def spectral_arrival_from_proof(proof):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    if type(proof) is PcSpectralArrival:
        return proof
    if type(proof) is PcMagicEffectProof and type(proof.result) is PcSpectralArrival:
        return proof.result
    return None


def arrivals_from_history(history):
    return tuple(arrival for proof in history if (arrival := spectral_arrival_from_proof(proof)) is not None)


def spectral_arrivals(state):
    scene = state.source.battlefield
    if scene is None or not scene.spectral_steeds:
        return ()
    ended = {proof.arrival.effect_id for proof in state.history if type(proof) is PcSpectralEnd and proof.disappears}
    return tuple(row for row in arrivals_from_history(state.history) if row.effect_id not in ended)


def spectral_rider(state, actor):
    return next((row for row in spectral_arrivals(state) if row.source.rider_id == actor), None)


def _possessed(state, caster, item_id):
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_tool_models import actor_tools
    from towr.domain.weapon_inventory_models import WeaponItemLocation

    inventory = pc_actor_inventory(state, caster)
    tools = actor_tools(state, caster)
    carried = (WeaponItemLocation.HELD, WeaponItemLocation.CARRIED)
    return any(item.id == item_id and item.location in carried
        for item in (*(() if inventory is None else inventory.items), *tools.items))


def spectral_plan(state, caster, potency, priority, maximum_targets, *, recast=False):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_magic_models import SpellChoice

    scene = state.source.battlefield
    if scene is None or not scene.spectral_steeds:
        return SpellChoice()
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state, caster):
        return SpellChoice()
    field = state.battlefield.spatial
    origin = field.placement_for(caster).zone_id
    active = tuple(row for row in spectral_arrivals(state) if row.source.caster_id == caster)
    mounted_sources = {row.actor_id for row in state.mounts} - {row.source.rider_id for row in active}
    live = set(pc_combatant_actor_ids(state))
    eligible = {row.id: row for row in scene.spectral_steeds if row.caster_id == caster and row.rider_id in live
        and row.rider_id not in mounted_sources
        and origin == ground_zone_id(state, row.zone)
        and (row.skull_item_id is None or _possessed(state, caster, row.skull_item_id))}
    limit = potency if maximum_targets is None else min(potency, maximum_targets)
    targets = []
    riders = set()
    for identifier in eligible if priority is None else priority:
        if identifier in eligible and eligible[identifier].rider_id not in riders:
            targets.append(identifier)
            riders.add(eligible[identifier].rider_id)
    targets = tuple(targets[:limit])
    if not targets:
        return SpellChoice()
    if active and not recast:
        current = state.round_state.round_number
        previous = max(row.round_number for row in active)
        if not any((at := eligible[target].recast_round) is not None and previous < at <= current
                for target in targets):
            return SpellChoice()
    return SpellChoice(STEED, targets, 1.15 * len(targets))


def spectral_arrival(state, task):
    from towr.domain.pc_countercasting_models import completed_casting_proofs

    source = next(row for row in state.source.battlefield.spectral_steeds if row.id == task.target_id)
    cast = next(row for row in reversed(completed_casting_proofs(state.history))
        if row.spell_id is STEED and any(effect.resolution_id == task.id for effect in row.targets.follow_ups))
    return _build_spectral_arrival(state,source,cast.ongoing_origin.instance.id,task.id,
        state.round_state.round_number)


def _build_spectral_arrival(state, source, instance_id, effect_id, round_number):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_mount_companion_sources import initial_mount_companion_snapshot
    from towr.domain.spatial_models import SpatialEntityPlacement

    rider = source.rider_id
    zone = ground_zone_id(state, source.zone)
    actor = mount_companion_actor_id(rider)
    side = pc_actor_side(state, rider)
    snapshot = initial_mount_companion_snapshot(actor, side, source.mount)
    field = state.battlefield
    mounted = round_number == 0 and source.initially_mounted
    if mounted:
        battlefield = field
    else:
        placement = SpatialEntityPlacement(actor, side.value, zone)
        at_zone = tuple(row.entity_id for row in field.spatial.placements_in(zone))
        links = ((rider,actor),) if rider in at_zone else ()
        battlefield = replace(field, spatial=replace(field.spatial, placements=(*field.spatial.placements, placement)),
            close_pairs=(*field.close_pairs, *links))
    return PcSpectralArrival(effect_id, source, instance_id, round_number,
        PcMountedState(rider, source.mount, mounted),
        PcMountCompanionState(rider,snapshot,None if mounted else round_number), field, battlefield)


def validate_initial_spectral_targets(scene, caster, target_ids, riders, casters):
    declarations = {} if scene is None else {row.id: row for row in scene.spectral_steeds}
    if caster in casters:
        raise ValueError('initial Spectral Steed allows one current invocation per caster')
    casters.add(caster)
    result = []
    for identifier in target_ids:
        steed = declarations.get(identifier)
        if steed is None or steed.caster_id != caster or steed.rider_id in riders:
            raise ValueError('initial Spectral Steed needs distinct appointed riders and actual declared mounts')
        riders.add(steed.rider_id)
        result.append(steed)
    return tuple(result)


def spectral_rider_origin_matches(kind, origin):
    from towr.domain.talent_catalog import TalentOrigin
    if kind is None or origin is None:
        return True
    actual = (RiderKind.HUMAN if origin in (TalentOrigin.HUMAN,TalentOrigin.EMPIRE_HUMAN,TalentOrigin.BRETONNIAN_HUMAN)
        else RiderKind.ELF if origin in (TalentOrigin.HIGH_ELF,TalentOrigin.WOOD_ELF) else RiderKind.OTHER)
    return kind is actual


def validate_initial_spectral_rider(steed, member):
    from towr.domain.talent_actor_models import wizard_talent_facts
    if member is None or member.mount is not None or member.enchanted_items.flying_carpet:
        raise ValueError('initial Spectral Steed needs an actual rider without an independent mundane mount')
    facts = wizard_talent_facts(member.talent_facts, member.wizard)
    if not spectral_rider_origin_matches(steed.rider_kind,None if facts is None else facts.origin):
        raise ValueError('initial Spectral Steed rider kind contradicts actual Origin')


def validate_initial_spectral_placement(source, field, steed):
    zone = f'{source.facts.zone_id}:zone:{steed.zone}'
    if steed.initially_mounted and field.spatial.placement_for(steed.rider_id).zone_id != zone:
        raise ValueError('initially mounted spectral rider must occupy the declared Zone')
    context = source.battlefield.faith_context
    portal = None if context is None else context.portal_scene
    relevant = () if portal is None else tuple(row.shape.boundary_id
        for row in portal.boundaries if zone in row.shape.zone_ids)
    if steed.initially_mounted:
        if steed.portal_sides:
            raise ValueError('initially mounted steed shares the rider’s actual Portal sides')
    elif set(relevant) != {row.boundary_id for row in steed.portal_sides}:
        raise ValueError('initial detached spectral steed needs its actual Portal sides')


def initial_spectral_sources(source):
    scene = source.battlefield
    if scene is None or not scene.spectral_steeds:
        return ()
    return tuple(steed for row in source.ongoing_spells if row.spell_id is STEED
        for identifier in row.target_item_ids for steed in scene.spectral_steeds if steed.id == identifier)


def initial_spectral_expired(state, row):
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment, moon_boundary_reached
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    return (moon_boundary_reached(state,0,EnvironmentMoment.SUNRISE)
        or any(cast.spell_id is STEED and cast.actor_id == row.instance.caster_id
            for cast in completed_casting_proofs(state.history)))


def expected_initial_spectral_arrival(state):
    if not state.source.ongoing_spells or state.round_state.round_number != 1:
        return None
    from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance
    from towr.domain.pc_raise_dead_models import PcInitialSkeletonAppearance
    if state.history and type(state.history[-1]) not in (
            PcRanaldLuckPreludeProof,PcBilocationAppearance,PcInitialSkeletonAppearance,PcSpectralArrival):
        return None
    opened = {row.effect_id for row in arrivals_from_history(state.history)}
    for row in state.source.ongoing_spells:
        if row.spell_id is not STEED or initial_spectral_expired(state,row):
            continue
        for effect in row.instance.execution.follow_ups:
            if effect.resolution_id not in opened:
                source = next(item for item in state.source.battlefield.spectral_steeds if item.id == effect.target_id)
                return _build_spectral_arrival(state,source,row.instance.id,effect.resolution_id,0)
    return None


def project_initial_spectral_arrival(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.turn_models import CombatTurnParticipant

    _same(proof,expected_initial_spectral_arrival(state),'initial Spectral Steed changed its actual prior source')
    updates = dict(history=(*state.history,proof),battlefield=proof.battlefield,mounts=(*state.mounts,proof.mount),
        companions=(*state.companions,proof.companion))
    if not proof.mount.mounted:
        clock = state.round_state
        participant = CombatTurnParticipant(proof.companion.snapshot.state.actor_id,proof.companion.snapshot.state.side)
        updates['round_state'] = replace(clock,participants=(*clock.participants,participant))
    return _refresh_rider_resilience(state,updates,proof.source.rider_id)


def spectral_can_fly(state, arrival):
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment

    if state.source.battlefield.airspace is None:
        return False
    facts = tuple(row for row in state.source.battlefield.environment_boundaries
        if row.round_number <= state.round_state.round_number
        and row.moment in (EnvironmentMoment.MORRSLIEB_VISIBLE, EnvironmentMoment.MORRSLIEB_HIDDEN,
            EnvironmentMoment.DAWN, EnvironmentMoment.SUNRISE))
    visible = bool(facts and max(facts,key=lambda row: (row.round_number,
        row.moment is not EnvironmentMoment.MORRSLIEB_VISIBLE)).moment is EnvironmentMoment.MORRSLIEB_VISIBLE)
    if not visible:
        return False
    companion = next(row for row in state.companions if row.rider_id == arrival.source.rider_id)
    injury = companion.snapshot.state.injury
    return not injury.defeated and (arrival.source.mount is not CombatMount.PEGASUS or injury.wounds == 0)


def expected_spectral_end(state):
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    from towr.domain.pc_ongoing_spell_models import _spell_ended_ids

    if state.source.battlefield is None or not state.source.battlefield.spectral_steeds:
        return None
    if state.pending or state.pending_wound is not None:
        return None
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
    used = {row.request.dismount_history_index for row in state.history if type(row) is PcFallingProof}
    used.update(row.producer_index for row in state.history if type(row) is PcPortalForcedMovementProof)
    unsettled = any(type(row) is PcSpectralEnd and row.falling and index not in used
        for index,row in enumerate(state.history))
    if unsettled or any(type(row) is PcPortalForcedMovementProof and type(row.producer) is PcSpectralEnd
            and not any(type(fall) is PcFallingProof and fall.request.forced_movement is row for fall in state.history)
            for row in state.history):
        return None
    arrivals = spectral_arrivals(state)
    if not arrivals:
        return None
    ended = _spell_ended_ids(state.source, state.history)
    latest = {cast.actor_id: cast.ongoing_origin.instance.id for cast in completed_casting_proofs(state.history)
        if cast.spell_id is STEED}
    for arrival in arrivals:
        rider = arrival.source.rider_id
        mount = next(row for row in state.mounts if row.actor_id == rider)
        dawn = any(row.moment is EnvironmentMoment.SUNRISE
            and arrival.round_number < row.round_number <= state.round_state.round_number
            for row in state.source.battlefield.environment_boundaries)
        disappears = dawn or arrival.instance_id in ended or latest.get(arrival.source.caster_id,arrival.instance_id) != arrival.instance_id
        companion_id = arrival.companion.snapshot.state.actor_id
        flying = rider if mount.mounted else companion_id
        from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
        if flying in rift_departed_actor_ids(state):
            continue
        falling = (flying if battlefield_is_midair(state.battlefield, flying)
            and (not disappears or mount.mounted)
            and (disappears or not spectral_can_fly(state, arrival)) else None)
        if disappears or falling is not None:
            field = _remove_mount_placement(state.battlefield, companion_id) if disappears else state.battlefield
            return PcSpectralEnd(f'{state.source.id}:spectral-end:{len(state.history)}:{rider}', rider,
                arrival, state.battlefield, field, falling, disappears)
    return None


def _remove_mount_placement(field, actor):
    changes = {name: tuple(item for item in getattr(field.spatial,name) if item != actor)
        for name in ('free_move_used_entity_ids','gave_ground_entity_ids','difficult_terrain_tested_entity_ids')}
    return replace(field, spatial=replace(field.spatial,
        placements=tuple(row for row in field.spatial.placements if row.entity_id != actor), **changes),
        close_pairs=tuple(pair for pair in field.close_pairs if actor not in pair))


def spectral_mount_available(state):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_combatant_actor_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_portal_prayer_models import pc_portal_remount_permitted
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.turn_models import CombatActionKind

    turn = state.round_state.active_turn
    if turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    if turn.action_slots and (turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER):
        return None
    actor = turn.actor_id
    arrival = spectral_rider(state, actor)
    if arrival is None or actor not in pc_combatant_actor_ids(state) or pit_burial(state,actor) is not None:
        return None
    from towr.domain.pc_apparition_models import apparition_fleeing
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    if (apparition_fleeing(state,actor) or active_bilocation_channel(state) is not None
            or not returned_body_allows_actions(state,actor)
            or state.casting_window is not None or state.ongoing_dispel_window is not None
            or state.interceptions):
        return None
    from towr.domain.pc_back_in_saddle_models import available_remount
    if available_remount(state,actor) is not None:
        return None  # The acquired Talent keeps its existing cheaper option.
    mount = next(row for row in state.mounts if row.actor_id == actor)
    body = next(row for row in state.companions if row.rider_id == actor)
    animal = body.snapshot.state.injury
    conditions = pc_actor_injury(state, actor).conditions
    if (mount.mounted or body.retained_since_round is None or animal.defeated
            or any(animal.conditions.has(c) for c in (Condition.PRONE, Condition.DEFENCELESS))
            or any(conditions.has(c) for c in (Condition.PRONE, Condition.DEFENCELESS))):
        return None
    occupied, valour = recover_enemy_zone_source(state, actor, conditions, pc_has_close_enemy(state, actor))
    if conditions.has(Condition.BROKEN) and occupied and valour is None:
        return None
    body_id = body.snapshot.state.actor_id
    if (battlefield_range(state.battlefield, actor, body_id) is not RangedWeaponRange.CLOSE
            or not pc_portal_remount_permitted(state,actor,body_id)):
        return None
    return arrival


def build_spectral_mount(state):
    from towr.domain.magic_models import WizardMagicState
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover, pc_recover_removable
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_back_in_saddle_models import _mounted_battlefield, _remounted_body
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_magic_actor_models import actor_magic_capable, actor_magic_state
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.recover_models import RecoverConditionTarget, RecoverMode, RecoverMountFollowUp, RecoverStandardChoice

    arrival = spectral_mount_available(state)
    if arrival is None or not state.round_state.active_turn.action_slots:
        raise ValueError('Spectral Steed requires its actual unused Recover slot and Close mount')
    actor = arrival.source.rider_id
    injury = pc_actor_injury(state,actor)
    conditions = injury.conditions
    identifier = pc_melee_action_id(state, actor) + ':spectral-mount'
    magic = actor_magic_state(state, actor) if actor_magic_capable(state, actor) else WizardMagicState()
    can_recover = (pc_recover_removable(pc_actor_character_body(state,actor),Condition.STAGGERED,state=state)
        if type(injury) is CharacterInjuryState else conditions.has(Condition.STAGGERED))
    staggered = RecoverConditionTarget(actor, conditions, None) if can_recover else None
    mount = RecoverMountFollowUp(identifier + ':mount', actor, arrival.companion.snapshot.state.actor_id, True, False)
    choice = RecoverStandardChoice(magic, staggered_target=staggered, mount=mount)
    occupied, valour = recover_enemy_zone_source(state, actor, conditions, pc_has_close_enemy(state, actor))
    request = RecoverActionExecutionRequest(identifier, state.round_state, actor, conditions, occupied, 1,
        RecoverMode.STANDARD, choice, valour=valour)
    body = next(row for row in state.companions if row.rider_id == actor)
    return PcSpectralMountProof(arrival, request, expected_pc_standard_recover(request), state.battlefield,
        _mounted_battlefield(state.battlefield, actor, mount.mount_id, spend_free_move=False),
        _remounted_body(body,state.battlefield))


def _exclude_mount_turn(clock, actor):
    if (actor in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)
            or not any(row.entity_id == actor for row in clock.participants)):
        return clock
    return replace(clock,
        active_turn=None if clock.active_turn is not None and clock.active_turn.actor_id == actor else clock.active_turn,
        excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,actor))


def _refresh_rider_resilience(state, updates, actor):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_actor_npc_update
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience

    if actor not in state.source.pc_activation_order:
        view = MorrPhysicalView(state, updates)
        snapshot = pc_actor_npc_snapshot(view, actor)
        updates.update(pc_actor_npc_update(view, actor, snapshot=replace(snapshot,
            state=replace(snapshot.state, current_resilience=npc_current_resilience(view, actor)))))
    return updates


def project_spectral_mount(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_actor_models import actor_magic_capable, actor_magic_update
    from towr.domain.pc_magic_models import consume_magic_modifiers

    _same(proof, build_spectral_mount(state), 'Spectral Steed changed the actual mounted rider or paid action')
    actor = proof.actor_id
    clock = _exclude_mount_turn(proof.result.round_state,proof.companion.snapshot.state.actor_id)
    updates = dict(round_state=clock, battlefield=proof.battlefield,
        magic_modifiers=consume_magic_modifiers(state.magic_modifiers, proof),
        mounts=tuple(replace(row,mounted=True) if row.actor_id == actor else row for row in state.mounts),
        companions=tuple(proof.companion if row.rider_id == actor else row
            for row in state.companions))
    if actor_magic_capable(state, actor):
        updates.update(actor_magic_update(state, actor, proof.result.resolution.magic_state))
    _put_injury(state, updates, actor, battlefield_recovered_injury(pc_actor_injury(state, actor), proof.result))
    return _refresh_rider_resilience(state, updates, actor)


def project_spectral_end(state, proof):
    from towr.domain._pc_projection_common import _same

    _same(proof, expected_spectral_end(state), 'Spectral Steed expiry changed its actual spell or rider')
    actor = proof.actor_id
    updates = dict(history=(*state.history,proof), battlefield=proof.battlefield)
    if proof.disappears:
        updates['round_state'] = _exclude_mount_turn(state.round_state,proof.arrival.companion.snapshot.state.actor_id)
        updates['mounts'] = tuple(row for row in state.mounts if row.actor_id != actor)
        updates['companions'] = tuple(row for row in state.companions if row.rider_id != actor)
    return _refresh_rider_resilience(state, updates, actor)


def validate_spectral_scene(scene, maximum_zone):
    rows = scene.spectral_steeds
    if type(rows) is not tuple or any(type(row) is not PcSpectralSteed for row in rows):
        raise TypeError('Spectral Steed requires immutable typed declarations')
    if len({row.id for row in rows}) != len(rows):
        raise ValueError('Spectral Steed source identity cannot repeat')
    declarations = {(row.caster_id,row.skull_item_id) for row in rows if row.skull_item_id is not None}
    if len(declarations) != sum(row.skull_item_id is not None for row in rows):
        raise ValueError('one skull cannot summon several departed mounts for a caster')
    for row in rows:
        replace(row)
        if not -3 <= row.zone <= maximum_zone:
            raise ValueError('Spectral Steed requires an actual ground zone')
