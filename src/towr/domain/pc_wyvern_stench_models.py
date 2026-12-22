"""Foul Stench from an actual Wyvern entering an enemy Zone (GM1.1 VII180)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.injury_models import injury_is_defeated
from towr.domain.npc_effect_models import FoulStenchChoice, FoulStenchOutcome, FoulStenchRequest, FoulStenchResult
from towr.domain.pc_mount_models import CombatMount
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation
from towr.rules.foul_stench_resolution import resolve_foul_stench

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon
    from towr.domain.pc_npc_shield_models import PcNpcShieldState
    from towr.domain.pc_shield_models import PcShieldState
    from towr.domain.tool_inventory_models import ToolInventoryTransition


def _identifier(value):
    if type(value) is not str or not value.strip() or value != value.strip():
        raise ValueError('Foul Stench requires exact nonempty source identifiers')


@dataclass(frozen=True, slots=True)
class PcWyvernStenchDrop:
    round_number: int
    wyvern_id: str
    target_id: str
    item_id: str

    def __post_init__(self):
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Foul Stench drop requires its actual positive round')
        for value in (self.wyvern_id,self.target_id,self.item_id):
            _identifier(value)
        if self.wyvern_id == self.target_id:
            raise ValueError('Foul Stench drop requires an enemy target')


@dataclass(frozen=True, slots=True)
class PcWyvernStenchTarget:
    actor_id: str
    body: BilocationImpactTarget | None = None

    def __post_init__(self):
        _identifier(self.actor_id)
        if self.body is not None and (type(self.body) is not BilocationImpactTarget
                or self.body.effect.caster_id != self.actor_id):
            raise ValueError('Foul Stench requires its actual physical target')


@dataclass(frozen=True, slots=True)
class PcWyvernStenchEntry:
    event_id: str
    round_number: int
    history_index: int
    wyvern_id: str
    focus_id: str
    zone_id: str
    targets: tuple[PcWyvernStenchTarget, ...]

    def __post_init__(self):
        for value in (self.event_id,self.wyvern_id,self.focus_id,self.zone_id):
            _identifier(value)
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Foul Stench requires its actual positive round')
        if type(self.history_index) is not int or self.history_index < 0:
            raise ValueError('Foul Stench requires its actual movement index')
        if (type(self.targets) is not tuple or not self.targets
                or any(type(row) is not PcWyvernStenchTarget for row in self.targets)
                or len(set(self.targets)) != len(self.targets)):
            raise ValueError('Foul Stench requires its frozen distinct physical victims')
        if any(row.actor_id in (self.wyvern_id,self.focus_id) for row in self.targets):
            raise ValueError('Foul Stench applies to enemies of the actual Wyvern')


def _wyvern_focus(state, mover):
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_mount_models import mounted_monster_body
    from towr.domain.pc_companion_effect_models import companion_profile
    from towr.domain.pc_brute_ability_models import actor_brute_source
    from towr.domain.pc_actor_models import pc_actor_injury
    bands = actor_brute_source(state,mover)
    if bands is not None and bands.river_troll and not injury_is_defeated(pc_actor_injury(state,mover)):
        return mover
    companion = mounted_monster_body(state,mover) or pc_companion(state,mover)
    if companion is None or injury_is_defeated(companion.snapshot.state.injury):
        return None
    if mover == companion.snapshot.state.actor_id and companion.retained_since_round is None:
        return None
    if companion_profile(state,companion.snapshot.state.actor_id).kind is not CombatMount.WYVERN:
        return None
    return companion.snapshot.state.actor_id


def _entry_id(state, index, offset, mover):
    return f'{state.source.id}:wyvern-stench:{index}:{offset}:{mover}'


def wyvern_stench_entries_after(before, after):
    """Freeze actual enemy bodies at every entered zone of the completed path."""
    from towr.domain.pc_actor_models import pc_actor_side, pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_petty_hazard_models import _entered_zones_for_proof
    from towr.domain.pc_bilocation_combat import physical_spell_targets,bilocation_targets_by_placement
    from towr.domain.pc_water_movement_models import water_physical_subjects
    if before.battlefield is None or before.battlefield is after.battlefield:
        return before.wyvern_stench_entries
    if not any(row.mount is CombatMount.WYVERN for row in before.mounts):
        from towr.domain.pc_brute_ability_models import actor_brute_source
        if not any((bands := actor_brute_source(before,actor)) is not None and bands.river_troll
                for actor in pc_active_actor_ids(before)):
            return before.wyvern_stench_entries
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    proof = pc_melee_proof_event(after.history[-1])
    paths = _entered_zones_for_proof(proof,before.battlefield,after.battlefield)
    # No birth, disappearance, or remount can create an entry without a route.
    arrivals = []
    bodies = bilocation_targets_by_placement(before)
    active = pc_active_actor_ids(before)
    index = len(after.history)-1
    spatial = before.battlefield.spatial
    position = {row.entity_id: row.zone_id for row in spatial.placements}
    for mover,origin,path in paths:
        if origin is None or mover not in position:
            continue
        focus = _wyvern_focus(before,mover)
        if focus is None:
            continue
        opponents = tuple(actor for actor in active if pc_actor_side(before,actor) is not pc_actor_side(before,mover))
        physical = physical_spell_targets(before,opponents,origin=mover,reachable=True)
        current = origin
        for offset,zone in enumerate(path):
            if zone == current:
                continue
            current = zone
            targets = []
            for placement in physical:
                if position.get(placement) != zone:
                    continue
                body = bodies.get(placement)
                actor = placement if body is None else body.effect.caster_id
                targets.append(PcWyvernStenchTarget(actor,body))
                if body is None:
                    targets.extend(PcWyvernStenchTarget(animal) for animal in water_physical_subjects(before,actor)[1:]
                        if not injury_is_defeated(pc_actor_injury(before,animal)))
            if targets:
                arrivals.append(PcWyvernStenchEntry(_entry_id(before,index,offset,mover),
                    before.round_state.round_number,index,mover,focus,zone,tuple(targets)))
    return (*before.wyvern_stench_entries,*arrivals) if arrivals else before.wyvern_stench_entries


@dataclass(frozen=True, slots=True)
class PcWyvernStenchEquipmentDrop:
    item_id: str
    hand: WeaponGrip
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState
    weapon: PcBriarrootDroppedWeapon | None = None
    previous_weapon: PcBriarrootDroppedWeapon | None = None
    tool: ToolInventoryTransition | None = None
    shield: PcShieldState | PcNpcShieldState | None = None
    previous_shield: PcShieldState | PcNpcShieldState | None = None

    def __post_init__(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldState
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon
        from towr.domain.tool_inventory_models import ToolInventoryTransition
        from towr.domain.pc_shield_models import PcShieldState
        from towr.domain.pc_npc_shield_models import PcNpcShieldState
        _identifier(self.item_id)
        if type(self.hand) is not WeaponGrip or self.hand is WeaponGrip.BOTH:
            raise ValueError('Foul Stench needs one usable hand')
        if type(self.battlefield_before) is not PcBattlefieldState or type(self.battlefield_after) is not PcBattlefieldState:
            raise TypeError('Foul Stench drop retains actual battlefield positions')
        if sum(item is not None for item in (self.weapon,self.tool,self.shield)) != 1:
            raise ValueError('Foul Stench must drop exactly one held item')
        if self.weapon is not None and type(self.weapon) is not PcBriarrootDroppedWeapon:
            raise TypeError('Foul Stench weapon drop retains its actual item')
        if self.tool is not None and type(self.tool) is not ToolInventoryTransition:
            raise TypeError('Foul Stench tool drop retains its actual item transition')
        if self.shield is not None and type(self.shield) not in (PcShieldState,PcNpcShieldState):
            raise TypeError('Foul Stench Shield drop retains its actual item')


@dataclass(frozen=True, slots=True)
class PcWyvernStenchProof:
    entry: PcWyvernStenchEntry
    target: PcWyvernStenchTarget
    request: FoulStenchRequest
    result: FoulStenchResult
    free_hand: WeaponGrip | None
    drop: PcWyvernStenchEquipmentDrop | None
    focus_initially_visible: bool

    @property
    def id(self): return self.entry.event_id + ':target:' + str(self.entry.targets.index(self.target))
    @property
    def actor_id(self): return self.entry.focus_id
    @property
    def target_id(self): return self.target.actor_id

    def __post_init__(self):
        if (type(self.entry) is not PcWyvernStenchEntry or type(self.target) is not PcWyvernStenchTarget
                or self.target not in self.entry.targets or type(self.request) is not FoulStenchRequest
                or type(self.result) is not FoulStenchResult or self.request.id != self.id
                or self.request.target_id != self.target_id or self.result.request_id != self.id
                or self.result.target_id != self.target_id):
            raise ValueError('Foul Stench proof requires its exact ordered source target')
        if self.free_hand is not None and (type(self.free_hand) is not WeaponGrip or self.free_hand is WeaponGrip.BOTH):
            raise ValueError('Foul Stench uses one actual free hand')
        if type(self.focus_initially_visible) is not bool:
            raise TypeError('Foul Stench requires confirmed visibility')
        if self.request.has_free_hand != (self.free_hand is not None):
            raise ValueError('Foul Stench changed its actual free hand option')
        if (self.result.outcome is FoulStenchOutcome.DROP_HELD_HAND_ITEM_REQUESTED) != (self.drop is not None):
            raise ValueError('Foul Stench requires its actual item drop')


class _Response:
    def __init__(self,drop): self.drop=drop
    def choose_foul_stench_response(self,**kwargs):
        return FoulStenchChoice.DROP_HELD_HAND_ITEM if self.drop else FoulStenchChoice.SUFFER_DISTRACTED


def _pending_target(state):
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    from towr.domain.pc_actor_models import pc_actor_injury
    if not state.wyvern_stench_entries or state.pending or state.pending_wound is not None:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    done = {(row.entry.event_id,row.target) for recorded in state.history
        if type(row := pc_melee_proof_event(recorded)) is PcWyvernStenchProof}
    for entry in state.wyvern_stench_entries:
        for target in entry.targets:
            if ((entry.event_id,target) in done or injury_is_defeated(pc_actor_injury(state,target.actor_id))
                    or target.body is not None and not frozen_bilocation_body_present(state,target.body)):
                continue
            return entry,target
    return None


def expected_wyvern_stench_focus(state):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target
    selected = _pending_target(state)
    return None if selected is None else focus_for_bilocation_target(state,selected[1].body)


def _droppable_items(state, actor):
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_tool_models import actor_tools
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    inventory = pc_actor_inventory(state,actor)
    usable = pc_actor_usable_hands(state,actor)
    result = {}
    if inventory is not None:
        for item in inventory.items:
            if item.location is WeaponItemLocation.HELD and (item.grip in usable or item.grip is WeaponGrip.BOTH and usable):
                result[item.id] = item.grip if item.grip is not WeaponGrip.BOTH else usable[0]
        if inventory.shield_hand in usable:
            result['shield'] = inventory.shield_hand
    for item in actor_tools(state,actor).items:
        if item.location is WeaponItemLocation.HELD and (item.grip in usable or item.grip is WeaponGrip.BOTH and usable):
            result[item.id] = item.grip if item.grip is not WeaponGrip.BOTH else usable[0]
    return result


def _drop_item(state, actor, item_id, hand):
    from towr.domain.pc_actor_models import pc_actor_inventory,pc_actor_npc_snapshot,pc_actor_npc_update
    from towr.domain.pc_tool_models import actor_tools,actor_tool_ground_zone
    from towr.domain.tool_inventory_models import drop_tool
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon,_ground,_item,_set_item,_add_marker
    from towr.domain.pc_shield_models import PcShieldState,PcShieldLocation,_shield_ground,_add_shield_marker
    from towr.domain.pc_npc_shield_models import NpcShieldLocation,npc_shield_item,_drop_position,_add_marker as add_npc_shield
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_inventory_conditions import reconcile_pc_inventory_burden,reconcile_npc_inventory_burden
    from towr.domain.pc_npc_weapon_inventory import npc_inventory_attack_ids
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    pc = actor in state.source.pc_activation_order
    inventory = pc_actor_inventory(state,actor)
    tools = actor_tools(state,actor)
    field = state.battlefield
    updates = {}
    dropped = previous_weapon = tool = shield = previous_shield = None
    if item_id == 'shield':
        if pc:
            previous_shield = state.participant(actor).shield
            shield = PcShieldState(PcShieldLocation.DROPPED,None,ground=_shield_ground(state,actor))
            field = _add_shield_marker(field,actor,shield)
        else:
            previous_shield = npc_shield_item(state,actor)
            if previous_shield is None or previous_shield.location is not NpcShieldLocation.HELD:
                raise ValueError('Foul Stench cannot drop a source-less NPC Shield')
            shield = replace(previous_shield,location=NpcShieldLocation.DROPPED,ground=_drop_position(state,actor))
            field = add_npc_shield(field,shield)
            updates['npc_shields'] = tuple(shield if row.actor_id==actor else row for row in state.npc_shields)
        inventory = replace(inventory,shield_hand=None)
    elif inventory is not None and any(item.id == item_id for item in inventory.items):
        item = inventory.item(item_id)
        inventory = inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
        previous_weapon = _item(state,actor,item_id)
        if previous_weapon is not None and previous_weapon.ground is not None:
            raise ValueError('Foul Stench cannot duplicate a grounded weapon')
        dropped = PcBriarrootDroppedWeapon(actor,item_id,_ground(state,actor),
            () if pc else pc_actor_npc_snapshot(state,actor).state.available_attack_ids)
        updates['briarroot_dropped_weapons']=_set_item(state.briarroot_dropped_weapons,dropped)
        field = _add_marker(field,dropped)
    else:
        tool = drop_tool(actor,tools,item_id,actor_zone_id=actor_tool_ground_zone(state,actor))
        tools = tool.after
    injury = pc_injury_after_hand_use(state,actor,None,(hand,))
    updates['battlefield']=field
    if pc:
        member = state.participant(actor)
        member = replace(member,weapon_inventory=inventory,tool_inventory=tools,
            injury=injury,shield=shield if shield is not None else member.shield)
        member = reconcile_pc_inventory_burden(state,member)
        updates['party']=tuple(member if row.actor_id==actor else row for row in state.party)
    else:
        npc = pc_actor_npc_snapshot(state,actor)
        changed = dict(injury=injury,tool_inventory=tools,weapon_inventory=inventory)
        if inventory is not None:
            changed.update(wields_weapon=any(item.location is WeaponItemLocation.HELD for item in inventory.items),
                holds_shield=inventory.shield_hand is not None,available_attack_ids=npc_inventory_attack_ids(npc.definition,inventory))
        npc = reconcile_npc_inventory_burden(state,replace(npc,state=replace(npc.state,**changed)))
        updates.update(pc_actor_npc_update(state,actor,snapshot=npc))
        resilience = npc_current_resilience(MorrPhysicalView(state,updates),actor)
        updates.update(pc_actor_npc_update(MorrPhysicalView(state,updates),actor,
            snapshot=replace(npc,state=replace(npc.state,current_resilience=resilience))))
    return PcWyvernStenchEquipmentDrop(item_id,hand,state.battlefield,field,dropped,previous_weapon,tool,shield,previous_shield),updates


def expected_wyvern_stench(state):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion,pc_actor_inventory,pc_actor_npc_snapshot
    from towr.domain.pc_hand_use_models import pc_actor_free_hands
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    from towr.domain.test_models import Skill
    selected = _pending_target(state)
    if selected is None or expected_wyvern_stench_focus(state) is not None:
        return None
    entry,target = selected
    actor = target.actor_id
    free = () if pc_companion(state,actor) is not None else pc_actor_free_hands(state,actor)
    if actor not in state.source.pc_activation_order and pc_actor_inventory(state,actor) is None:
        npc = pc_actor_npc_snapshot(state,actor)
        # Legacy profile has published hand count, but no particular held item ID.
        held = tuple(profile.hands for profile in npc.definition.attacks
            if profile.id in npc.state.available_attack_ids and profile.hands is not None)
        occupied = (2 if RangedWeaponHands.TWO_HANDED in held else int(bool(held))) + int(npc.state.holds_shield)
        if occupied:
            free = free[min(occupied,len(free)):]
    droppable = _droppable_items(state,actor)
    declaration = next((row for row in state.source.battlefield.wyvern_stench_drops if (
        row.round_number,row.wyvern_id,row.target_id)==(entry.round_number,entry.wyvern_id,actor)),None)
    selected_item = None if declaration is None or declaration.item_id not in droppable or free else declaration.item_id
    identifier = entry.event_id + ':target:' + str(entry.targets.index(target))
    request = FoulStenchRequest(identifier,actor,pc_actor_injury(state,actor),bool(free),bool(droppable))
    result = resolve_foul_stench(request,decisions=_Response(selected_item is not None))
    drop = None if selected_item is None else _drop_item(state,actor,selected_item,droppable[selected_item])[0]
    view_actor = state.battlefield.spatial.placement_owner(actor)
    visible = (view_actor in {row.entity_id for row in state.battlefield.spatial.placements}
        and scene_attack_visibility(state,view_actor,entry.focus_id,Skill.SHOOTING,check_arcane_sight=False).visible)
    return PcWyvernStenchProof(entry,target,request,result,free[0] if free else None,drop,visible)


def project_wyvern_stench(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_drowned_prayer_models import _put_injury
    _same(proof,expected_wyvern_stench(state),'Foul Stench changed its actual movement, target or response')
    if proof.drop is not None:
        return _drop_item(state,proof.target_id,proof.drop.item_id,proof.drop.hand)[1]
    updates = {}
    if proof.free_hand is not None:
        _put_injury(state,updates,proof.target_id,pc_injury_after_hand_use(state,proof.target_id,None,(proof.free_hand,)))
    else:
        _put_injury(state,updates,proof.target_id,proof.result.state)
        if not proof.result.condition_application.blocked:
            updates['npc_distractions']=tuple(row for row in state.npc_distractions if row.actor_id != proof.target_id)
    return updates


def validate_wyvern_stench_entries(state):
    """Cold check entry identities and routes against the actual spatial journal."""
    from towr.domain.pc_battlefield_models import build_pc_initial_battlefield
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_after_history_entry
    from towr.domain.pc_terminal_equipment_models import native_terminal_equipment_changes
    from towr.domain.pc_petty_hazard_models import _entered_zones_for_proof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_actor_models import pc_companion,pc_actor_side
    from towr.domain.pc_companion_effect_models import companion_profile
    if type(state.wyvern_stench_entries) is not tuple:
        raise TypeError('Foul Stench requires the actual immutable movement entries')
    if not state.wyvern_stench_entries:
        if any(type(pc_melee_proof_event(row)) is PcWyvernStenchProof for row in state.history):
            raise ValueError('Foul Stench proof lost its movement entries')
        return
    if state.source.battlefield is None:
        raise ValueError('Foul Stench cannot invent spatial movement')
    ids = set()
    previous_index = -1
    by_index = {}
    for row in state.wyvern_stench_entries:
        if type(row) is not PcWyvernStenchEntry:
            raise TypeError('Foul Stench requires exact entries')
        replace(row)
        if (row.event_id in ids or not previous_index <= row.history_index < len(state.history)
                or row.round_number > state.round_state.round_number):
            raise ValueError('Foul Stench entries changed their actual ordered movement prefix')
        companion = pc_companion(state,row.focus_id)
        from towr.domain.pc_brute_ability_models import actor_brute_source
        bands = actor_brute_source(state,row.focus_id)
        river = bands is not None and bands.river_troll and row.wyvern_id == row.focus_id
        if not river and (companion is None or companion_profile(state,row.focus_id).kind is not CombatMount.WYVERN
                or row.wyvern_id not in (companion.rider_id,row.focus_id)):
            raise ValueError('Foul Stench entry lacks its actual Wyvern source')
        ids.add(row.event_id)
        previous_index = row.history_index
        by_index.setdefault(row.history_index,[]).append(row)
    field = build_pc_initial_battlefield(state.source)
    terminal = native_terminal_equipment_changes(state)
    settled = set()
    for index,recorded in enumerate(state.history):
        proof = pc_melee_proof_event(recorded)
        after = pc_battlefield_after_history_entry(state,field,index,recorded,terminal.get(index,()))
        if index in by_index:
            paths = _entered_zones_for_proof(proof,field,after)
            valid = {}
            for mover,origin,path in paths:
                current = origin
                for offset,zone in enumerate(path):
                    if current is not None and current != zone:
                        valid[_entry_id(state,index,offset,mover)] = mover,zone
                    current = zone
            for row in by_index[index]:
                if (valid.get(row.event_id) != (row.wyvern_id,row.zone_id)
                        or row.round_number != field.spatial.round_number
                        or field.spatial.placement_owner(row.focus_id) != row.wyvern_id):
                    raise ValueError('Foul Stench entry changed its actual Wyvern movement path')
                for target in row.targets:
                    if pc_actor_side(state,target.actor_id) is pc_actor_side(state,row.focus_id):
                        raise ValueError('Foul Stench entry cannot affect a friendly creature')
                    placements = {unit.entity_id: unit.zone_id for unit in field.spatial.placements}
                    placement = field.spatial.placement_owner(target.actor_id)
                    companion = pc_companion(state,target.actor_id)
                    if placement not in placements and companion is not None:
                        placement = companion.rider_id
                    if target.body is None and placements.get(placement) != row.zone_id:
                        raise ValueError('Foul Stench victim was not present in the entered Zone')
                    if target.body is not None and row.zone_id not in (
                            placements.get(target.actor_id),placements.get(target.body.effect.source_cast_id+':bilocation-body')):
                        raise ValueError('Foul Stench body was not present in the entered Zone')
        field = after
        if type(proof) is not PcWyvernStenchProof:
            continue
        replace(proof)
        key = proof.entry.event_id,proof.target
        if proof.entry not in state.wyvern_stench_entries or index <= proof.entry.history_index or key in settled:
            raise ValueError('Foul Stench effect changed or repeated its actual movement source')
        settled.add(key)


def validate_wyvern_stench_drops(source):
    """The GM selects an actual finite item of an actual enemy of a Wyvern."""
    from towr.domain.pc_mount_models import initial_pc_mounts
    from towr.domain.pc_companion_models import mount_companion_actor_id
    scene = source.battlefield
    if scene is None or not scene.wyvern_stench_drops:
        return
    mounts = initial_pc_mounts(source)
    riders = {row.actor_id for row in mounts if row.mount is CombatMount.WYVERN}
    owners = dict((actor,actor) for actor in (*source.player_activation_order,*source.enemy_activation_order))
    owners.update((mount_companion_actor_id(row.actor_id),row.actor_id) for row in mounts)
    from towr.domain.brute_wound_models import brute_wound_source
    rivers = {row.state.actor_id for row in source.npc_sources
        if (bands := brute_wound_source(row.definition)) is not None and bands.river_troll}
    wyverns = riders | {mount_companion_actor_id(actor) for actor in riders} | rivers
    players = set(source.player_activation_order)
    declarations = scene.wyvern_stench_drops
    if type(declarations) is not tuple or any(type(row) is not PcWyvernStenchDrop for row in declarations):
        raise TypeError('Foul Stench requires exact immutable drop declarations')
    keys = set()
    for row in declarations:
        replace(row)
        key = row.round_number,row.wyvern_id,row.target_id
        if (row.wyvern_id not in wyverns or row.target_id not in owners or key in keys
                or row.round_number > source.max_rounds
                or (owners[row.wyvern_id] in players)==(owners[row.target_id] in players)):
            raise ValueError('Foul Stench declaration needs one actual Wyvern, enemy and round')
        if row.target_id not in (*source.player_activation_order,*source.enemy_activation_order):
            raise ValueError('Foul Stench item drops require a source-owned inventory actor')
        from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
        from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
        from towr.domain.tool_inventory_models import initial_tool_inventory
        if row.target_id in source.pc_activation_order:
            participant = source.participant(row.target_id)
            inventory = initial_pc_weapon_inventory(participant)
            tools = initial_tool_inventory(row.target_id,participant.pc.tools)
        else:
            snapshot = next(item for item in initial_pc_npc_weapon_inventories(source) if item.state.actor_id==row.target_id)
            inventory = snapshot.state.weapon_inventory
            tools = snapshot.state.tool_inventory
        items = set(item.id for item in tools.items)
        if inventory is not None:
            items.update(item.id for item in inventory.items)
            if inventory.shield_hand is not None:
                items.add('shield')
        if row.item_id not in items:
            raise ValueError('Foul Stench declaration must name an actual source-owned item')
        keys.add(key)
