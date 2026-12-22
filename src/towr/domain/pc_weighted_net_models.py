"""Finite physical Weighted Nets shared by PC, generated and canonical NPCs.

A thrown Net remains the same item. Dynamic scenes use a real object marker;
the explicitly stationary all-Close scene uses a virtual position in its one
Zone. Neither representation adds a combat actor or a free replacement item.
"""
from __future__ import annotations
from towr.domain.pc_acrobatic_models import actor_acrobatic_source
from towr.domain.pc_movement_block_models import pc_enemy_path_blockers

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.attack_models import AttackOutcome, ConditionImpactSpec
from towr.domain.condition_models import Condition
from towr.domain.fate_models import FateGloriousSpendResult
from towr.domain.magic_models import WizardMagicState
from towr.domain.movement_models import FreeMovementRequest, FreeMovementResult
from towr.domain.pc_battlefield_models import PcBattlefieldState, battlefield_range, with_actor_placement
from towr.domain.pc_net_models import PcNetConditionSource, is_net_impact, net_condition_sources_from_attack
from towr.domain.pc_npc_net_policy_models import NET_DEFINITION_ID, NET_RULE_ID
from towr.domain.ranged_weapon_profiles import RangedWeaponHands, RangedWeaponRange
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverActionExecutionResult, RecoverConditionRemovalChoice,
    RecoverConditionTarget, RecoverMode, RecoverObjectInteractionFollowUp, RecoverStandardChoice,
    _expected_recover_execution,
)
from towr.domain.spatial_models import SpatialEntityPlacement
from towr.domain.test_models import InlineProfile, Skill, TestRequest
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_range_models import weapon_optimum_range
from towr.domain.turn_models import CombatActionKind, CombatRoundState
from towr.rules.free_movement_resolution import resolve_free_movement
from towr.rules.recover_resolution import _complete_condition_removal_after_test, _resolve_standard

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline,PcMeleeState


class PcNetLocation(str,Enum):
    HELD = 'held'
    CARRIED = 'carried'
    FREE = 'free'
    BOUND = 'bound'
    SPENT = 'spent'


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Net identity requires an exact nonempty string')


@dataclass(frozen=True,slots=True)
class PcNetGroundPosition:
    zone_id: str
    initial_close_actor_ids: tuple[str,...]

    def __post_init__(self):
        _identifier(self.zone_id)
        if (type(self.initial_close_actor_ids) is not tuple
                or len(set(self.initial_close_actor_ids)) != len(self.initial_close_actor_ids)):
            raise TypeError('Net position requires its exact distinct Close actor tuple')
        for actor in self.initial_close_actor_ids:
            _identifier(actor)


@dataclass(frozen=True,slots=True)
class PcWeightedNetState:
    item_id: str
    owner_id: str
    location: PcNetLocation
    bound_target_id: str | None = field(default=None,kw_only=True)
    binding: PcNetConditionSource | None = field(default=None,kw_only=True)
    ground: PcNetGroundPosition | None = field(default=None,kw_only=True)

    def __post_init__(self):
        _identifier(self.item_id); _identifier(self.owner_id)
        if type(self.location) is not PcNetLocation:
            raise TypeError('Net item requires its exact physical location enum')
        if self.location is PcNetLocation.BOUND:
            _identifier(self.bound_target_id)
            if type(self.binding) is not PcNetConditionSource or self.ground is not None:
                raise TypeError('a bound Net requires its exact Condition cause and no ground marker')
            replace(self.binding)
            if self.binding.target_id != self.bound_target_id or self.binding.attacker_id != self.owner_id:
                raise ValueError('Net binding is detached from its actual owner or target')
        elif self.bound_target_id is not None or self.binding is not None:
            raise ValueError('only a bound physical Net retains a target Condition cause')
        if self.location is PcNetLocation.FREE:
            if type(self.ground) is not PcNetGroundPosition:
                raise TypeError('a free Net requires its exact static ground position')
            replace(self.ground)
        elif self.ground is not None:
            raise ValueError('a held, carried or bound Net has no ground position')

    @property
    def marker_id(self):
        return self.item_id+':ground'


def weighted_net_profile(ballistic_skill: int,throwing: int,strength: int):
    """PG68 uses BS/Throwing; PG96 uses Strength only to extend Optimum."""
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile
    for value,name in ((ballistic_skill,'Ballistic Skill'),(strength,'Strength')):
        if type(value) is not int or value < 1:
            raise ValueError(f'Net {name} must be a positive exact integer')
    if type(throwing) is not int or not 1 <= throwing <= 10:
        raise ValueError('Net Throwing must be an explicit Skill rating')
    minimum, maximum = weapon_optimum_range(WeaponKind.WEIGHTED_NET, strength=strength)
    return NpcAttackProfile('primary','RULE-EQUIPMENT-005:weighted-net',Skill.THROWING,
        InlineProfile(ballistic_skill,throwing),None,minimum,maximum,
        RangedWeaponHands.TWO_HANDED,condition_impact=ConditionImpactSpec(Condition.BURDENED,NET_RULE_ID))


def initial_weighted_nets(source):
    from towr.domain.pc_melee_models import PcMeleeWeapon
    from towr.domain.pc_combat_equipment_models import PcItemLocation
    result = []
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    from towr.domain.weapon_inventory_models import weapon_unit_id
    for member in source.party:
        for item in initial_pc_weapon_inventory(member).items:
            if item.weapon is PcMeleeWeapon.WEIGHTED_NET:
                location=PcNetLocation.HELD if item.location is PcItemLocation.HELD else PcNetLocation.CARRIED
                result.append(PcWeightedNetState(item.id,member.actor_id,location))
    for enemy in source.npc_sources:
        result.extend(initial_npc_weighted_nets_for_source(enemy))
    if len({item.item_id for item in result}) != len(result):
        raise ValueError('physical Net instances must have distinct source-bound identities')
    if {item.marker_id for item in result} & {*source.pc_activation_order,*source.npc_activation_order}:
        raise ValueError('Net marker identities must not collide with combat participants')
    return tuple(result)


def initial_npc_weighted_nets_for_source(snapshot):
    """Finite actual initial units, with the original canonical Net policy."""
    from towr.domain.pc_actor_models import _readmit_actor_snapshot
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    if type(snapshot) is not NpcParticipantSnapshot:
        raise TypeError('NPC Nets require their exact complete initial source snapshot')
    _readmit_actor_snapshot(snapshot)
    actor=snapshot.state.actor_id
    if snapshot.definition.id==NET_DEFINITION_ID:
        return (PcWeightedNetState(actor+':weapon',actor,PcNetLocation.HELD),)
    components=snapshot.definition.generated_components
    if components is not None:
        from towr.domain.generated_npc_models import generated_initial_weapon_inventory
        inventory=generated_initial_weapon_inventory(components,actor)
    else:inventory=snapshot.state.weapon_inventory
    if inventory is None:return ()
    result=[]
    for unit in inventory.items:
        if unit.kind is not WeaponKind.WEIGHTED_NET:continue
        if unit.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):
            raise ValueError('initial NPC Net requires its actual held or carried inventory source')
        result.append(PcWeightedNetState(unit.id,actor,
            PcNetLocation.HELD if unit.location is WeaponItemLocation.HELD else PcNetLocation.CARRIED))
    return tuple(result)


def _npc_ids(state):
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    return pc_npc_actor_ids(state)


def _ordinary_actors(state):return (*state.source.pc_activation_order,*_npc_ids(state))


def _arrival_turn_eligible(state,actor):
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.injury_models import injury_is_defeated
    row=pc_reinforcement(state,actor)
    return row is None or (not row.departed and not injury_is_defeated(row.snapshot.state.injury)
        and state.round_state.round_number>=row.source.first_turn_round)


def weighted_net_item(state,item_id):
    return next((item for item in state.weighted_nets if item.item_id == item_id),None)


def weighted_net_for_actor(state,actor):
    if actor in state.source.pc_activation_order:
        member = state.participant(actor)
        if member.weapon_inventory is not None:
            active = member.weapon_inventory.active_item_id
            found = weighted_net_item(state,active)
            if found is not None:
                return found
    elif actor in _npc_ids(state):
        inventory=state.enemy(actor).state.weapon_inventory
        if inventory is not None:
            found=weighted_net_item(state,inventory.active_item_id)
            if found is not None:return found
    return next((item for item in state.weighted_nets if item.owner_id == actor),None)


def weighted_net_condition_sources(state,target_id,*,bank=None):
    return tuple(item.binding for item in (state.weighted_nets if bank is None else bank)
        if item.location is PcNetLocation.BOUND and item.bound_target_id == target_id)


def _actors(state):
    departed={row.source.actor_id for row in getattr(state,'reinforcements',()) if row.departed}
    originals = (*state.source.pc_activation_order,
        *(actor for actor in _npc_ids(state) if actor not in state.exited_npc_ids and actor not in departed))
    from towr.domain.pc_actor_models import pc_active_actor_ids
    return (*originals, *(actor for actor in pc_active_actor_ids(state)
        if actor not in _ordinary_actors(state)))


def _ground_position(state,anchor):
    actors = _actors(state)
    if anchor not in actors:
        raise ValueError('Net ground position requires its actual available anchor actor')
    if state.battlefield is None:
        if not state.source.facts.all_opponents_close:
            raise ValueError('stationary Net geometry requires the explicit all-Close scene')
        return PcNetGroundPosition(state.source.facts.zone_id,actors)
    zone = state.battlefield.spatial.placement_for(anchor).zone_id
    from towr.domain.pc_battlefield_models import battlefield_is_midair,battlefield_ground_below
    if battlefield_is_midair(state.battlefield,zone,zone=True):
        return PcNetGroundPosition(battlefield_ground_below(state.battlefield,zone),())
    close = tuple(actor for actor in actors if actor == anchor or
        battlefield_range(state.battlefield,anchor,actor) is RangedWeaponRange.CLOSE)
    return PcNetGroundPosition(zone,close)


def _add_marker(battlefield,item):
    if battlefield is None:
        return None
    if any(placement.entity_id == item.marker_id for placement in battlefield.spatial.placements):
        raise ValueError('the same physical Net already has a ground marker')
    placement = SpatialEntityPlacement(item.marker_id,'objects',item.ground.zone_id)
    spatial = replace(battlefield.spatial,placements=(*battlefield.spatial.placements,placement))
    pairs = (*battlefield.close_pairs,*(tuple(sorted((item.marker_id,actor)))
        for actor in item.ground.initial_close_actor_ids))
    return replace(battlefield,spatial=spatial,close_pairs=pairs)


def _remove_marker(battlefield,item):
    if battlefield is None:
        return None
    marker = battlefield.spatial.placement_for(item.marker_id)
    if marker.side_id != 'objects' or marker.zone_id != item.ground.zone_id:
        raise ValueError('Net ground marker changed its static item identity or location')
    return replace(battlefield,spatial=replace(battlefield.spatial,placements=tuple(
        placement for placement in battlefield.spatial.placements if placement.entity_id != item.marker_id)),
        close_pairs=tuple(pair for pair in battlefield.close_pairs if item.marker_id not in pair))


def weighted_net_item_close(state,actor,item_id):
    item = weighted_net_item(state,item_id)
    if item is None or item.location is not PcNetLocation.FREE or actor not in _actors(state):
        return False
    return (actor in item.ground.initial_close_actor_ids if state.battlefield is None else
        battlefield_range(state.battlefield,actor,item.marker_id) is RangedWeaponRange.CLOSE)


def _replace_item(bank,item):
    if not any(current.item_id == item.item_id for current in bank):
        raise ValueError('Net transition cannot create a source-less physical item')
    return tuple(item if current.item_id == item.item_id else current for current in bank)


def weighted_nets_after_theft(bank,receipt):
    """Change custody of the same unheld physical Net with the weapon receipt."""
    from towr.domain.pc_thieving_blighter_models import ThievablePhysicalKind
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    if receipt is None or receipt.item.physical.kind is not ThievablePhysicalKind.WEAPON:
        return bank
    unit=receipt.before.item(receipt.item.physical.unit_id)
    if unit.kind is not WeaponKind.WEIGHTED_NET:return bank
    net=next((item for item in bank if item.item_id==unit.id),None)
    if (net is None or net.owner_id!=receipt.previous_owner_id
            or (net.location,unit.location) not in ((PcNetLocation.CARRIED,WeaponItemLocation.CARRIED),
                (PcNetLocation.FREE,WeaponItemLocation.DEPLOYED))):
        raise ValueError('Net transfer requires its actual carried or free item and custodian')
    return _replace_item(bank,replace(net,owner_id=receipt.owner_id,location=PcNetLocation.CARRIED,ground=None))


def weighted_net_drop_for_custody(state,item_id,actor):
    """Prepare a real ground placement for a stolen carried or held Net."""
    item=weighted_net_item(state,item_id)
    if (item is None or item.owner_id!=actor
            or item.location not in (PcNetLocation.HELD,PcNetLocation.CARRIED)):
        raise ValueError('Net custody drop requires actual held or carried Net')
    following=replace(item,location=PcNetLocation.FREE,ground=_ground_position(state,actor))
    return item,following,_add_marker(state.battlefield,following)


def _same(actual,expected):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if actual != expected:
        raise ValueError('Net proof changed its complete physical item, action or spatial source')
    validate_pc_melee_source_types(actual,expected)


@dataclass(frozen=True,slots=True)
class PcNetThrowLanding:
    attack_id: str
    item_id: str
    actor_id: str
    target_id: str
    previous_item: PcWeightedNetState
    item: PcWeightedNetState
    previous: PcBattlefieldState | None
    state: PcBattlefieldState | None


def complete_weighted_net_throw(state,request,execution):
    if not is_net_impact(request.kernel_request.attack.impact_spec):
        return None
    if request.actor_id not in _ordinary_actors(state):
        raise ValueError('a passive mount body cannot throw or acquire its rider\'s Net')
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeRequest
    from towr.domain.pc_detachment_models import DetachmentPermission
    automatic=(type(request) is PcImmediateStrikeRequest and type(request.grant) is DetachmentPermission)
    if not automatic and not _arrival_turn_eligible(state,request.actor_id):
        raise ValueError('a Net throw requires the actual living arrival own first eligible turn')
    item = weighted_net_for_actor(state,request.actor_id)
    if item is None or item.location is not PcNetLocation.HELD:
        raise ValueError('Net throw requires its same actual held physical item')
    if request.target_id not in _actors(state) or request.actor_id not in _actors(state):
        raise ValueError('Net throw must retain actual encounter participants')
    if execution.request_id != request.id or execution.target_id != request.target_id:
        raise ValueError('Net landing belongs to another actual Attack execution')
    causes = net_condition_sources_from_attack(request,execution.resolution)
    if execution.resolution.attack.outcome is AttackOutcome.HIT:
        if len(causes) != 1:
            raise ValueError('successful Net must retain its one actual Burdened application')
        after = replace(item,location=PcNetLocation.BOUND,bound_target_id=request.target_id,binding=causes[0])
        battlefield = state.battlefield
    else:
        after = replace(item,location=PcNetLocation.FREE,ground=_ground_position(state,request.target_id))
        battlefield = _add_marker(state.battlefield,after)
    return PcNetThrowLanding(request.id,item.item_id,request.actor_id,request.target_id,
        item,after,state.battlefield,battlefield)


def weighted_net_updates_from_attack(state,request,execution,landing):
    expected = complete_weighted_net_throw(state,request,execution)
    _same(landing,expected)
    return {} if expected is None else dict(weighted_nets=_replace_item(state.weighted_nets,expected.item),
        battlefield=expected.state)


def _injury(state,actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    return pc_actor_injury(state,actor)


def _conditions(state,actor):
    return _injury(state,actor).conditions


def _allied(state,first,second):
    from towr.domain.pc_actor_models import pc_actor_side
    return pc_actor_side(state,first) is pc_actor_side(state,second)


def _close_actors(state,first,second):
    return (first in _actors(state) and second in _actors(state) and
        (state.source.facts.all_opponents_close if state.battlefield is None else
            battlefield_range(state.battlefield,first,second) is RangedWeaponRange.CLOSE))


def _recover_actor(state):
    turn = state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):
        raise ValueError('Net recovery requires the actual unused Recover action after mandatory work')
    if turn.actor_id not in _ordinary_actors(state):
        from towr.domain.pc_summon_registry_models import pc_summon,pc_summon_turn_eligible
        if pc_summon(state,turn.actor_id) is None or not pc_summon_turn_eligible(state,turn.actor_id):
            raise ValueError('alternate Net Recover requires an actual original or admitted summoned actor')
    elif not _arrival_turn_eligible(state,turn.actor_id):
        raise ValueError('Net Recover requires the actual living arrival own first eligible turn')
    if _conditions(state,turn.actor_id).has(Condition.DEFENCELESS):
        raise ValueError('Defenceless actors cannot perform a Net Recover')
    return turn.actor_id,len(turn.action_slots)


def _has_close_enemy(state,actor):
    from towr.domain.pc_actor_models import pc_opponent_ids
    return any(_close_actors(state,actor,other) for other in pc_opponent_ids(state,actor))


def _brawn_test(state,actor,test_id):
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor) is not None:
        from towr.domain.pc_summon_tactics_models import summon_test_request
        return summon_test_request(state,actor,test_id,Skill.BRAWN)
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import _pc_test
        if state.source.participant(actor).pc.brawn is None:
            raise ValueError('Net release requires the actor\'s actual Brawn source')
        return _pc_test(state,actor,test_id,Skill.BRAWN)
    enemy = state.enemy(actor)
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    components = pc_npc_creature_source(state,actor)
    if type(components) is FullCreatureSource:
        profile=InlineProfile(components.characteristic_for_skill(Skill.BRAWN),components.skill_rating(Skill.BRAWN))
    elif components is not None and components.brawn is not None:
        profile=InlineProfile(components.strength,components.brawn)
    else:
        raise ValueError('NPC Net release requires its explicit Brawn source')
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    modifiers = pc_npc_distraction_test_modifiers(state,actor,None)
    magic,quality = pc_ongoing_test_modifiers(state,actor,Skill.BRAWN)
    from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.test_models import TestQuality
    body_dice,body_quality=npc_champion_test_modifiers(state,actor,Skill.BRAWN)
    modifiers=(*modifiers,*magic,*body_dice)
    quality=tuple(dict.fromkeys((*quality,*body_quality)))
    if effective_medical_injury(state,actor).conditions.has(Condition.DRAINED):
        modifiers=tuple(modifier for modifier in modifiers if modifier.amount<=0)
        quality=tuple(modifier for modifier in quality if modifier.quality is not TestQuality.GLORIOUS)
    from towr.domain.pc_oath_models import filter_honour_test
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    from towr.domain.pc_npc_potion_models import npc_enhanced_profile
    return prepare_luckstone_test(state,actor,filter_honour_test(TestRequest(test_id,npc_enhanced_profile(state,actor,Skill.BRAWN,profile),modifiers,quality)))


def build_weighted_net_release(state,target_id,item_id):
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    actor,slot = _recover_actor(state)
    item = weighted_net_item(state,item_id)
    if (item is None or item.location is not PcNetLocation.BOUND or item.bound_target_id != target_id
            or not _allied(state,actor,target_id) or actor != target_id and not _close_actors(state,actor,target_id)):
        raise ValueError('Net release requires one actual bound self/Close ally item')
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action = pc_melee_action_id(state,actor)+':net:release:'+item_id
    target = RecoverConditionTarget(target_id,_conditions(state,target_id),None if actor == target_id else True)
    test = _brawn_test(state,actor,action+':brawn')
    if actor_has_talent(state,actor,TalentId.LONGBEARD):
        remaining=tuple(row for row in state.weighted_nets if row.item_id!=item_id)
        can_remove=not _release_target_injury(state,target_id,remaining).conditions.has(Condition.BURDENED)
        test = longbeard_recovery_test(state,actor,test,can_remove=can_remove)
    from towr.domain.pc_action_help_models import AssistedAction, apply_action_help
    test = apply_action_help(state,actor,AssistedAction.NET_RELEASE,Skill.BRAWN,test,target_id=target_id)
    choice = RecoverConditionRemovalChoice(target,Condition.BURDENED,test,Skill.BRAWN,True)
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    conditions=_conditions(state,actor)
    occupied,valour=recover_enemy_zone_source(state,actor,conditions,_has_close_enemy(state,actor))
    return RecoverActionExecutionRequest(action,state.round_state,actor,conditions,
        occupied,slot,RecoverMode.REMOVE_CONDITION,choice,valour=valour)


def _pickup_hands(state,actor):
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor) is not None:
        return False
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_heavy_wound_models import usable_hands
        return len(usable_hands(state.participant(actor))) == 2
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    body=state.enemy(actor).state
    inventory=body.weapon_inventory
    hands=tuple(hand for hand in pc_actor_usable_hands(state,actor) if hand not in body.tool_inventory.occupied_hands)
    return (len(hands)==2 and not _conditions(state,actor).has(Condition.DEFENCELESS)
        and (inventory is None or inventory.shield_hand is None))


def build_weighted_net_pickup(state,item_id):
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    actor,slot = _recover_actor(state)
    item = weighted_net_item(state,item_id)
    if (item is None or item.owner_id != actor or not weighted_net_item_close(state,actor,item_id)
            or not _pickup_hands(state,actor)):
        raise ValueError('Net pickup requires its actual Close free item and available two-handed grip')
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    action = pc_melee_action_id(state,actor)+':net:pickup:'+item_id
    conditions = _conditions(state,actor)
    def self_target(condition):
        return RecoverConditionTarget(actor,conditions,None) if conditions.has(condition) and not (
            actor in state.source.pc_activation_order and has_ongoing_condition(_injury(state,actor),condition)) else None
    magic = state.participant(actor).magic if actor in state.source.pc_activation_order else None
    choice = RecoverStandardChoice(magic if magic is not None else WizardMagicState(),
        staggered_target=self_target(Condition.STAGGERED),prone_target=dwellers_prone_target(state, self_target(Condition.PRONE)),
        object_interaction=RecoverObjectInteractionFollowUp(action+':object',actor,item_id,True))
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    occupied,valour=recover_enemy_zone_source(state,actor,conditions,_has_close_enemy(state,actor))
    return RecoverActionExecutionRequest(action,state.round_state,actor,conditions,
        occupied,slot,RecoverMode.STANDARD,choice,valour=valour)


@dataclass(frozen=True,slots=True)
class PcNetReleaseProof:
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    item_id: str
    previous_item: PcWeightedNetState
    item: PcWeightedNetState
    previous: PcBattlefieldState | None
    state: PcBattlefieldState | None
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None


@dataclass(frozen=True,slots=True)
class PcNetPickupProof:
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    item_id: str
    previous_item: PcWeightedNetState
    item: PcWeightedNetState
    previous: PcBattlefieldState | None
    state: PcBattlefieldState | None


@dataclass(frozen=True,slots=True)
class PcNetIncidentalPickupProof:
    actor_id: str
    item_id: str
    action_id: str
    previous_item: PcWeightedNetState
    item: PcWeightedNetState
    previous: PcBattlefieldState | None
    state: PcBattlefieldState | None


@dataclass(frozen=True,slots=True)
class PcNetApproachProof:
    actor_id: str
    item_id: str
    source_round: CombatRoundState
    previous: PcBattlefieldState | None
    state: PcBattlefieldState | None
    movement_request: FreeMovementRequest | None
    movement_result: FreeMovementResult | None


@dataclass(frozen=True,slots=True)
class PcNetDrop:
    item_id: str
    actor_id: str
    source_id: str
    previous_item: PcWeightedNetState
    item: PcWeightedNetState
    previous: PcBattlefieldState | None
    state: PcBattlefieldState | None


NET_PROOFS = (PcNetReleaseProof,PcNetPickupProof,PcNetApproachProof,PcNetIncidentalPickupProof)


class PcNetRecoverKind(str,Enum):
    RELEASE = 'release'
    PICKUP = 'pickup'


@dataclass(frozen=True,slots=True)
class PcNetRecoveryIntent:
    actor_id: str
    item_id: str
    target_id: str | None
    kind: PcNetRecoverKind
    requires_approach: bool = False


def weighted_net_recovery_options(state,actor):
    """Pure legal alternatives; the owner binds the final automatic intent."""
    from towr.domain.pc_summon_registry_models import pc_summon,pc_summon_turn_eligible
    summoned=pc_summon(state,actor)
    if actor not in _ordinary_actors(state) and summoned is None:
        return ()
    if summoned is not None and not pc_summon_turn_eligible(state,actor):return ()
    if not _arrival_turn_eligible(state,actor):return ()
    turn = state.round_state.active_turn
    if (turn is None or turn.actor_id != actor or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or _conditions(state,actor).has(Condition.DEFENCELESS)):
        return ()
    if summoned is not None:
        brawn=summoned.source.profile.skill_rating(Skill.BRAWN)
    elif actor in state.source.pc_activation_order:
        brawn = state.source.participant(actor).pc.brawn
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        components=pc_npc_creature_source(state,actor)
        brawn=(components.skill_rating(Skill.BRAWN) if type(components) is FullCreatureSource else
            getattr(components,'brawn',None))
    options = []
    if brawn is not None:
        for item in state.weighted_nets:
            target = item.bound_target_id
            if item.location is PcNetLocation.BOUND and _allied(state,actor,target) and (
                    target == actor or _close_actors(state,actor,target)):
                options.append(PcNetRecoveryIntent(actor,item.item_id,target,PcNetRecoverKind.RELEASE))
    if _pickup_hands(state,actor):
        for item in state.weighted_nets:
            if item.owner_id == actor and item.location is PcNetLocation.FREE:
                options.append(PcNetRecoveryIntent(actor,item.item_id,None,PcNetRecoverKind.PICKUP,
                    not weighted_net_item_close(state,actor,item.item_id)))
    return tuple(options)


def selected_weighted_net_recovery(state,actor):
    """Release a movement-blocking restraint, otherwise recover one's free Net."""
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    options = weighted_net_recovery_options(state,actor)
    for option in options:
        if option.kind is not PcNetRecoverKind.RELEASE or state.battlefield is None:
            continue
        target = option.target_id
        from towr.domain.pc_summon_registry_models import pc_summon
        if (target not in _ordinary_actors(state)
                and pc_summon(state,target) is None):
            continue  # A passive creature has no Attack tactic to repair here.
        from towr.domain.pc_actor_models import pc_opponent_ids
        enemies = pc_opponent_ids(state,target)
        if not any(pc_battlefield_attack_available(state,target,enemy) for enemy in enemies):
            return option
    if actor in _npc_ids(state) and state.enemy(actor).definition.id == NET_DEFINITION_ID:
        return None  # Keep the explicit printed Throw-once-then-Spear tactic.
    if actor in _npc_ids(state):
        if weighted_net_has_usable_attack(state,actor):
            return None  # A ready alternate implement remains a genuine Attack choice.
    return next((option for option in options if option.kind is PcNetRecoverKind.PICKUP),None)


def weighted_net_has_usable_attack(state,actor):
    """Only Net availability is answered; other weapon/actor rules stay owned."""
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor) is not None:return True
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_backup_weapon_models import pc_active_weapon
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcTwoHandedGrip
        from towr.domain.pc_heavy_wound_models import usable_weapon_hand
        if pc_active_weapon(state,actor) is not PcMeleeWeapon.WEIGHTED_NET:
            return True
        held = usable_weapon_hand(state.participant(actor)) is PcTwoHandedGrip.BOTH
    elif actor in _npc_ids(state):
        from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile
        profile = pc_selected_npc_attack_profile(state,actor)
        if not is_net_impact(profile.condition_impact):
            return True
        held = state.enemy(actor).state.wields_weapon and bool(state.enemy(actor).state.available_attack_ids)
    else:
        raise ValueError('Net availability requires an actual encounter actor')
    item = weighted_net_for_actor(state,actor)
    if (actor in _npc_ids(state) and item is not None
            and item.location is PcNetLocation.CARRIED
            and state.enemy(actor).definition.id == NET_DEFINITION_ID
            and 'weighted_net' in state.enemy(actor).state.available_attack_ids):
        # The printed policy owns an explicit free draw after reserving Attack.
        # A retained carried item may reach that draw; FREE/BOUND items cannot.
        return True
    return bool(held and item is not None and item.location is PcNetLocation.HELD)


def weighted_net_actor_waits(state,actor):
    if weighted_net_has_usable_attack(state,actor):
        return False
    selected = selected_weighted_net_recovery(state,actor)
    return selected is None or selected.requires_approach


def weighted_net_release_item(state,item_id,result):
    """Only an actually successful Brawn Recover releases this one physical Net."""
    item = weighted_net_item(state,item_id)
    if item is None or item.location is not PcNetLocation.BOUND:
        raise ValueError('Net release requires an actual binding')
    if not result.resolution.removed:
        return item,state.battlefield
    after = replace(item,location=PcNetLocation.FREE,bound_target_id=None,binding=None,
        ground=_ground_position(state,item.bound_target_id))
    return after,_add_marker(state.battlefield,after)


def weighted_net_pickup_item(state,item_id):
    item = weighted_net_item(state,item_id)
    if item is None or item.location is not PcNetLocation.FREE:
        raise ValueError('Net pickup cannot remove a bound or unavailable item')
    return replace(item,location=PcNetLocation.HELD,ground=None),_remove_marker(state.battlefield,item)


def expected_weighted_net_incidental_pickup(state):
    turn = state.round_state.active_turn
    if (turn is None or turn.action_slots or state.pending or state.pending_wound is not None
            or state.magic_pending is not None):
        return None
    actor = turn.actor_id
    if actor not in _ordinary_actors(state) or not _arrival_turn_eligible(state,actor):
        return None
    if (any(_conditions(state,actor).has(condition) for condition in (Condition.DEFENCELESS,Condition.BROKEN))
            or _has_close_enemy(state,actor) or not _pickup_hands(state,actor)
            or actor in _npc_ids(state) and state.enemy(actor).definition.id == NET_DEFINITION_ID):
        return None
    item = next((item for item in state.weighted_nets if item.owner_id == actor
        and weighted_net_item_close(state,actor,item.item_id)),None)
    if item is None:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    after,battlefield = weighted_net_pickup_item(state,item.item_id)
    return PcNetIncidentalPickupProof(actor,item.item_id,
        pc_melee_action_id(state,actor)+':net:incidental-pickup:'+item.item_id,
        item,after,state.battlefield,battlefield)


def expected_weighted_net_approach(state,actor,item_id):
    item = weighted_net_item(state,item_id)
    turn = state.round_state.active_turn
    if (item is None or item.owner_id != actor or item.location is not PcNetLocation.FREE
            or state.battlefield is None or turn is None or turn.actor_id != actor or turn.action_slots
            or weighted_net_item_close(state,actor,item_id) or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or any(_conditions(state,actor).has(condition) for condition in (
                Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN))):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_battlefield_movement_models import (
        _zone_distance,aerialmovement_permission,battlefield_path_available,
    )
    previous = state.battlefield
    spatial = previous.spatial
    origin = spatial.placement_for(actor).zone_id
    destination = item.ground.zone_id
    # This is an explicit approach to the item's local position. It does not
    # make Close globally transitive or reconnect a creature that moved away.
    close = (item.marker_id,*(other for other in _actors(state) if other != actor
        and battlefield_range(previous,item.marker_id,other) is RangedWeaponRange.CLOSE))
    if origin == destination:
        if not battlefield_path_available(state,actor,(),close_to_ids=close):
            return None
        after = with_actor_placement(previous,actor,destination,close_to_ids=close)
        return PcNetApproachProof(actor,item_id,state.round_state,previous,after,None,None)
    if actor in spatial.free_move_used_entity_ids:
        return None
    speed = pc_battlefield_actor_speed(state,actor)
    route = []
    current = origin
    for _ in range(speed.free_move_zone_limit):
        options = tuple(zone for zone in spatial.graph.adjacent_zone_ids(current)
            if aerialmovement_permission(state,actor,(*route,zone)))
        if not options:
            break
        following = min(options,
            key=lambda zone:_zone_distance(spatial.graph,zone,destination))
        if _zone_distance(spatial.graph,following,destination) >= _zone_distance(spatial.graph,current,destination):
            break
        route.append(following); current = following
        if current == destination:
            break
    if not route:
        return None
    if not battlefield_path_available(state,actor,tuple(route),
            close_to_ids=close if current==destination else ()):
        return None
    from towr.domain.pc_terrain_models import terrain_test_required_for_route
    terrain=terrain_test_required_for_route(state,actor,tuple(route))
    request = FreeMovementRequest(pc_melee_action_id(state,actor)+':net:approach:'+item_id,
        state.round_state,spatial,actor,speed,_conditions(state,actor),tuple(route),
        crosses_difficult_terrain=terrain,terrain_resolution_deferred=terrain,acrobatic=actor_acrobatic_source(state,actor),path_entity_ids=pc_enemy_path_blockers(state,actor,tuple(route)))
    result = resolve_free_movement(request)
    after = replace(with_actor_placement(previous,actor,current,
        close_to_ids=close if current == destination else ()),spatial=result.state)
    return PcNetApproachProof(actor,item_id,state.round_state,previous,after,request,result)


def _independent_burden(state,target):
    from towr.domain.injury_models import WoundConditionEffect
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.pc_inventory_conditions import external_inventory_conditions
    from towr.domain.pc_briarroot_models import external_briarroot_conditions
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_summon_registry_models import pc_summon
    summoned=pc_summon(state,target)
    if summoned is not None:
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
        from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
        return (summoned.source.initial_snapshot.state.injury.conditions.has(Condition.BURDENED)
            or Condition.BURDENED in (external_briarroot_conditions(state,target)
                | external_magic_conditions(state,target) | pc_prayer_ongoing_conditions(state,target)
                | pc_ailment_conditions(state,target)))
    if target not in _ordinary_actors(state):
        from towr.domain.pc_companion_effect_models import companion_profile
        from towr.domain.pc_mount_companion_owner import initial_pc_actor_companions
        companion_profile(state,target)  # Exact own species/Barding source, not rider equipment.
        original = next(row for row in initial_pc_actor_companions(state)
            if row.snapshot.state.actor_id == target)
        return (original.snapshot.state.injury.conditions.has(Condition.BURDENED)
            or Condition.BURDENED in (external_briarroot_conditions(state,target)
                | external_magic_conditions(state,target)))
    if Condition.BURDENED in (external_inventory_conditions(state,target) | external_armour_conditions(state,target)
            | external_briarroot_conditions(state,target) | external_magic_conditions(state,target)):
        return True
    injury = _injury(state,target)
    if target in state.source.pc_activation_order:
        return any(type(effect) is WoundConditionEffect and effect.condition is Condition.BURDENED
            for effect in injury.active_wound_effects)
    from towr.domain.pc_npc_source_registry import pc_npc_source
    return pc_npc_source(state,target).state.injury.conditions.has(Condition.BURDENED)


def _release_target_injury(state,target,bank):
    injury = _injury(state,target)
    conditions = injury.conditions
    if weighted_net_condition_sources(state,target,bank=bank) or _independent_burden(state,target):
        conditions = conditions.with_condition(Condition.BURDENED)
    else:
        conditions = conditions.without_condition(Condition.BURDENED)
    return replace(injury,conditions=conditions)


def _pc_pickup_member(state,member,item_id,injury,*,incidental=False):
    """The one paid object interaction also stows the actual held backup."""
    from towr.domain.pc_melee_models import PcTwoHandedGrip
    from towr.domain.weapon_inventory_models import WeaponItemLocation as PcItemLocation, WeaponInventoryState, WeaponGrip
    from towr.domain.pc_heavy_wound_models import critical_for_incidental_hand_use,critical_for_hand
    source = state.source.participant(member.actor_id)
    actual_id = item_id
    inventory = member.weapon_inventory
    if any(item.location is PcItemLocation.HELD and item.id != actual_id for item in inventory.items):
        injury = critical_for_incidental_hand_use(replace(member,injury=injury),member.weapon_hand)
    injury = (critical_for_incidental_hand_use(replace(member,injury=injury),PcTwoHandedGrip.BOTH)
        if incidental else critical_for_hand(replace(member,injury=injury),PcTwoHandedGrip.BOTH))
    items = tuple(replace(item,location=PcItemLocation.HELD,grip=WeaponGrip.BOTH)
        if item.id == actual_id else replace(item,location=PcItemLocation.CARRIED,grip=None)
        if item.location is PcItemLocation.HELD else item for item in inventory.items)
    return replace(member,injury=injury,weapon_inventory=WeaponInventoryState(items,actual_id,inventory.shield_hand))


def project_weighted_net_step(state,proof):
    from towr.domain.pc_melee_result_models import _party_update,_enemy_update,pc_after_test,_test_result
    from towr.domain.pc_heavy_wound_models import critical_for_action
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    if type(proof) not in NET_PROOFS:
        raise TypeError('Net step requires its exact typed supported proof')
    if type(proof) is PcNetIncidentalPickupProof:
        expected = expected_weighted_net_incidental_pickup(state)
        if expected is None:
            raise ValueError('no legal incidental Net pickup is available in this actual turn')
        _same(proof,expected)
        updates = dict(weighted_nets=_replace_item(state.weighted_nets,proof.item),battlefield=proof.state)
        if proof.actor_id in state.source.pc_activation_order:
            member = state.participant(proof.actor_id)
            picked = _pc_pickup_member(state,member,proof.item_id,member.injury,incidental=True)
            updates['party'] = tuple(picked if current.actor_id == proof.actor_id else current for current in state.party)
        else:
            enemy = state.enemy(proof.actor_id)
            picked = replace(enemy,state=replace(enemy.state,wields_weapon=True,
                available_attack_ids=tuple(profile.id for profile in enemy.definition.attacks),
                weapon_inventory=_npc_pickup_inventory(enemy.state.weapon_inventory,proof.item_id)))
            from towr.domain.pc_actor_models import pc_actor_npc_update
            updates.update(pc_actor_npc_update(state,proof.actor_id,snapshot=picked))
        return updates
    if type(proof) is PcNetApproachProof:
        expected = expected_weighted_net_approach(state,proof.actor_id,proof.item_id)
        if expected is None:
            raise ValueError('no actual Net item approach is due')
        _same(proof,expected)
        updates = dict(battlefield=proof.state)
        if proof.actor_id in state.source.pc_activation_order:
            member = state.participant(proof.actor_id)
            updates['party'] = _party_update(state,proof.actor_id,injury=critical_for_action(member,None))
        return updates
    item = weighted_net_item(state,proof.item_id)
    _same(proof.previous_item,item); _same(proof.previous,state.battlefield)
    actor,_ = _recover_actor(state)
    if type(proof) is PcNetReleaseProof:
        target = item.bound_target_id
        request = build_weighted_net_release(state,target,proof.item_id)
        _same(proof.request,request)
        actual_test = proof.result.resolution.test_result
        fate = None
        if actor in state.source.pc_activation_order:
            effective,fate = validate_pc_test_fate(state,actor,Skill.BRAWN,request.choice.test,
                actual_test,proof.fate_decline,proof.glorious)
        else:
            if proof.fate_decline is not None or proof.glorious is not None:
                raise ValueError('NPC Net release cannot invent a PC Fate resource')
            _test_result(request.choice.test,actual_test)
            effective = request.choice.test
        choice = replace(request.choice,test=effective)
        result = _expected_recover_execution(replace(request,choice=choice),
            _complete_condition_removal_after_test(choice,actual_test))
        _same(proof.result,result)
        after,battlefield = weighted_net_release_item(state,item.item_id,result)
        _same((proof.item,proof.state),(after,battlefield))
        bank = _replace_item(state.weighted_nets,after)
        injury = _release_target_injury(state,target,bank)
        updates = dict(weighted_nets=bank,battlefield=battlefield,round_state=result.round_state)
        if target in state.source.pc_activation_order:
            updates['party'] = _party_update(state,target,injury=injury,
                net_condition_sources=weighted_net_condition_sources(state,target,bank=bank))
        else:
            from towr.domain.pc_actor_models import pc_actor_npc_update
            updates.update(pc_actor_npc_update(state,target,injury=injury))
        if actor in state.source.pc_activation_order:
            member = next(member for member in updates.get('party',state.party) if member.actor_id == actor)
            actor_injury = pc_after_test(state,actor,critical_for_action(member,CombatActionKind.RECOVER))
            party = tuple(replace(member,injury=actor_injury,fate=fate) if member.actor_id == actor else member
                for member in updates.get('party',state.party))
            updates['party'] = party
        return updates
    request = build_weighted_net_pickup(state,item.item_id)
    _same(proof.request,request)
    result = _expected_recover_execution(request,_resolve_standard(request.choice))
    _same(proof.result,result)
    after,battlefield = weighted_net_pickup_item(state,item.item_id)
    _same((proof.item,proof.state),(after,battlefield))
    conditions = _conditions(state,actor)
    for change in result.resolution.condition_changes:
        if change.entity_id != actor:
            raise ValueError('Net pickup changed an unselected Recover target')
        conditions = change.conditions
    updates = dict(weighted_nets=_replace_item(state.weighted_nets,after),
        battlefield=battlefield,round_state=result.round_state)
    if actor in state.source.pc_activation_order:
        member = state.participant(actor)
        critical = critical_for_action(member,CombatActionKind.RECOVER,
            removes_prone=member.injury.conditions.has(Condition.PRONE) and not conditions.has(Condition.PRONE))
        if critical.conditions.has(Condition.CRITICALLY_INJURED):
            conditions = conditions.with_condition(Condition.CRITICALLY_INJURED)
        picked = _pc_pickup_member(state,member,item.item_id,replace(critical,conditions=conditions))
        picked = replace(picked,magic=result.resolution.magic_state if member.magic is not None else None)
        updates['party'] = tuple(picked if current.actor_id == actor else current for current in state.party)
    else:
        enemy = state.enemy(actor)
        picked = replace(enemy,state=replace(enemy.state,injury=replace(enemy.state.injury,conditions=conditions),
            wields_weapon=True,available_attack_ids=tuple(profile.id for profile in enemy.definition.attacks),
            weapon_inventory=_npc_pickup_inventory(enemy.state.weapon_inventory,item.item_id)))
        from towr.domain.pc_actor_models import pc_actor_npc_update
        updates.update(pc_actor_npc_update(state,actor,snapshot=picked))
    return updates


def _npc_pickup_inventory(inventory,item_id):
    if inventory is None:return None  # The complete canonical printed Net/Spear policy.
    from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
    selected=inventory.item(item_id)
    if selected.kind is not WeaponKind.WEIGHTED_NET:
        raise ValueError('Net pickup cannot replace another physical inventory item')
    units=tuple(replace(unit,location=WeaponItemLocation.HELD,grip=WeaponGrip.BOTH) if unit.id==item_id else
        replace(unit,location=WeaponItemLocation.CARRIED,grip=None) if unit.location is WeaponItemLocation.HELD else unit
        for unit in inventory.items)
    return replace(inventory,items=units,active_item_id=item_id)


def _expected_net_drops(state,proof):
    from towr.domain.pc_melee_result_models import PcHandDropProof,PcBodyConsequenceProof,PcMinionStaggerDefeatProof
    from towr.domain._pc_heavy_wound_projection import body_consequence
    from towr.domain.pc_warped_form_models import PcWarpedFormMinionDefeatProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingMinionDefeatProof
    from towr.domain.pc_magic_minion_models import PcMagicMinionDefeatAck
    actor = None
    if type(proof) is PcMagicMinionDefeatAck:
        actor=proof.target_id
    elif type(proof) is PcMinionStaggerDefeatProof:
        actor = proof.source.target_id
    elif type(proof) in (PcWarpedFormMinionDefeatProof,PcCleavingMinionDefeatProof):
        actor = proof.target_id
    elif type(proof) in (PcHandDropProof,PcBodyConsequenceProof):
        actor = state.pending_actor_id
        if actor not in state.source.pc_activation_order:
            return ()
        member = state.participant(actor)
        argument = (PcBodyConsequenceProof(proof.source,proof.die,proof.hand)
            if type(proof) is PcHandDropProof else proof)
        changed = body_consequence(member,argument)
        if member.weapon_hand is None or changed.weapon_hand is not None:
            return ()
    if actor is None:
        return ()
    item = weighted_net_for_actor(state,actor)
    if item is None or item.location is not PcNetLocation.HELD:
        return ()
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory
    from towr.domain.injury_models import MinionStaggerDefeatCause,MinionStaggerDefeatOutcome
    cause=getattr(pc_actor_injury(state,actor),'defeat_cause',None)
    inventory=pc_actor_inventory(state,actor)
    unit=next((row for row in inventory.items if row.id==item.item_id),None) if inventory is not None else None
    if (type(cause) is MinionStaggerDefeatCause and cause.outcome is MinionStaggerDefeatOutcome.FLED
            and unit is not None and unit.initial_actor_id!=actor):
        return ()  # The stolen unit is stowed by the fleeing profile.
    after = replace(item,location=PcNetLocation.FREE,ground=_ground_position(state,actor))
    source_id = (proof.cause.source_id if type(proof) is PcMagicMinionDefeatAck else
        proof.source.source_id if type(proof) is PcMinionStaggerDefeatProof else
        proof.wave_id if type(proof) is PcCleavingMinionDefeatProof else
        proof.activation_id if type(proof) is PcWarpedFormMinionDefeatProof else
        'wound:'+str(proof.source.wound_sequence)+':'+proof.source.consequence.value)
    return (PcNetDrop(item.item_id,actor,source_id,item,after,state.battlefield,_add_marker(state.battlefield,after)),)


def complete_weighted_net_equipment_proof(state,proof):
    if not hasattr(proof,'weighted_net_drops'):
        return proof
    expected = _expected_net_drops(state,proof)
    if proof.weighted_net_drops:
        _same(proof.weighted_net_drops,expected)
    return replace(proof,weighted_net_drops=expected)


def _bound_net_destruction_bank(bank,proof):
    """Retain a destroyed Net as the same unavailable physical source unit."""
    from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof
    from towr.domain.bound_spell_object_models import BoundSpellWeaponObjectSource
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    if type(proof) is not PcBoundWeaponDestructionProof:
        return bank
    replace(proof)
    physical=proof.result.source.permission.object_source
    if type(physical) is not BoundSpellWeaponObjectSource or physical.weapon.kind is not WeaponKind.WEIGHTED_NET:
        return bank
    unit=physical.weapon
    item=next((item for item in bank if item.item_id==unit.id),None)
    if item is None or item.owner_id!=proof.actor_id:
        raise ValueError('Net destruction requires its actual source item and current owner')
    expected=(PcNetLocation.HELD if unit.location is WeaponItemLocation.HELD else
        PcNetLocation.CARRIED if unit.location is WeaponItemLocation.CARRIED else None)
    if expected is None or item.location is not expected:
        raise ValueError('Net destruction lost its actual held/carried physical prefix')
    return (_replace_item(bank,replace(item,location=PcNetLocation.SPENT))
        if proof.result.destroyed else bank)


def _material_net_destruction_bank(source,bank,proof):
    if not bank:
        return bank
    from towr.domain.pc_rust_models import destroyed_rust_object
    from towr.domain.pc_smash_models import PcSmashEffect, PcInitialSmash
    from towr.domain.pc_magic_models import PcMagicEffectProof
    rust = destroyed_rust_object(source,proof)
    weapon_id = rust.weapon_id if rust is not None else None
    if type(proof) in (PcMagicEffectProof,PcInitialSmash) and type(proof.result) is PcSmashEffect:
        weapon_id = proof.result.target.weapon_id
    item=next((item for item in bank if item.item_id == weapon_id),None)
    if item is None:
        return bank
    if item.location not in (PcNetLocation.HELD,PcNetLocation.CARRIED):
        raise ValueError('material Net destruction requires its actual held or carried source')
    return _replace_item(bank,replace(item,location=PcNetLocation.SPENT))


def weighted_nets_after_equipment(state,proof,updates):
    """Atomic final inventory/bank synchronisation after a validated owner step."""
    from towr.domain.pc_net_models import PcNpcNetDrawProof
    from towr.domain.pc_combat_equipment_models import PcItemLocation
    from towr.domain.pc_melee_models import PcMeleeWeapon
    values = dict(updates)
    bank = _bound_net_destruction_bank(values.get('weighted_nets',state.weighted_nets),proof)
    bank = _material_net_destruction_bank(state.source,bank,proof)
    if hasattr(proof,'weighted_net_drops'):
        expected = _expected_net_drops(state,proof)
        _same(proof.weighted_net_drops,expected)
        for drop in expected:
            bank = _replace_item(bank,drop.item)
            values['battlefield'] = drop.state
    if type(proof) is PcNpcNetDrawProof:
        item = next((item for item in bank if item.owner_id == proof.actor_id),None)
        if item is not None:
            if proof.attack_id == 'weighted_net':
                if item.location not in (PcNetLocation.CARRIED,PcNetLocation.HELD):
                    raise ValueError('free draw cannot recover a thrown or bound Net')
                item = replace(item,location=PcNetLocation.HELD)
            elif item.location is PcNetLocation.HELD:
                item = replace(item,location=PcNetLocation.CARRIED)
            bank = _replace_item(bank,item)
    party = list(values.get('party',state.party))
    for index,member in enumerate(party):
        inventory = member.weapon_inventory
        if inventory is None:
            party[index] = replace(member,net_condition_sources=weighted_net_condition_sources(state,
                member.actor_id,bank=bank))
            continue
        items = list(inventory.items)
        for item_index,weapon_item in enumerate(items):
            if weapon_item.weapon is not PcMeleeWeapon.WEIGHTED_NET:
                continue
            physical = next(item for item in bank if item.item_id == weapon_item.id)
            if physical.location is PcNetLocation.SPENT:
                if weapon_item.location is not PcItemLocation.SPENT or weapon_item.grip is not None:
                    raise ValueError('destroyed physical Net cannot return to usable inventory')
            elif physical.location in (PcNetLocation.FREE,PcNetLocation.BOUND):
                if weapon_item.location is PcItemLocation.HELD:
                    original = weighted_net_item(state,physical.item_id)
                    if original.location in (PcNetLocation.FREE,PcNetLocation.BOUND):
                        raise ValueError('generic equipment changes cannot silently retrieve a deployed Net')
                items[item_index] = replace(weapon_item,location=PcItemLocation.DEPLOYED,grip=None)
            elif weapon_item.location in (PcItemLocation.HELD,PcItemLocation.CARRIED):
                physical = replace(physical,location=PcNetLocation.HELD if weapon_item.location is PcItemLocation.HELD else PcNetLocation.CARRIED)
                bank = _replace_item(bank,physical)
            else:
                raise ValueError('Net cannot leave inventory without its actual throw/drop proof')
        inventory = replace(inventory,items=tuple(items))
        party[index] = replace(member,weapon_inventory=inventory,
            net_condition_sources=tuple(item.binding for item in bank
                if item.location is PcNetLocation.BOUND and item.bound_target_id == member.actor_id))
    enemies = []
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    proposed=MorrPhysicalView(state,values)
    originals=values.get('enemies',state.enemies)
    arrivals=values.get('reinforcements',getattr(state,'reinforcements',()))
    from towr.domain.pc_last_rites_models import pc_last_rites_cleared_actor_ids
    last_rites_cleared=set(pc_last_rites_cleared_actor_ids(state))
    from towr.domain.pc_magic_minion_models import magic_minion_cleared_actor_ids,PcMagicMinionDefeatAck
    magic_cleared=set(magic_minion_cleared_actor_ids(state))
    if type(proof) is PcMagicMinionDefeatAck:magic_cleared.add(proof.target_id)
    for enemy in (*originals,*(row.snapshot for row in arrivals)):
        physical = next((item for item in bank if item.owner_id == enemy.state.actor_id),None)
        if pc_npc_creature_source(proposed,enemy.state.actor_id) is not None:
            inventory=enemy.state.weapon_inventory
            if inventory is not None:
                for unit in inventory.items:
                    if unit.kind.value!='weighted_net':continue
                    physical=next(item for item in bank if item.item_id==unit.id)
                    if physical.location is PcNetLocation.SPENT:
                        if unit.location is not PcItemLocation.SPENT or unit.grip is not None:
                            raise ValueError('destroyed NPC Net cannot return to usable inventory')
                    elif physical.location in (PcNetLocation.FREE,PcNetLocation.BOUND):
                        inventory=inventory.with_item(replace(unit,location=PcItemLocation.DEPLOYED,grip=None))
                    elif unit.location in (PcItemLocation.HELD,PcItemLocation.CARRIED):
                        physical=replace(physical,location=PcNetLocation.HELD
                            if unit.location is PcItemLocation.HELD else PcNetLocation.CARRIED)
                        bank=_replace_item(bank,physical)
                    elif (physical.location is PcNetLocation.HELD
                            and type(proof) in (PcNetPickupProof,PcNetIncidentalPickupProof)):
                        from towr.domain.weapon_inventory_models import WeaponGrip
                        inventory=inventory.with_item(replace(unit,location=PcItemLocation.HELD,
                            grip=unit.source.initial_grip or WeaponGrip.BOTH))
                    else:raise ValueError('NPC Net must retain its actual finite item lifecycle')
            available=inventory is not None and any(unit.location is PcItemLocation.HELD for unit in inventory.items)
            from towr.domain.pc_npc_weapon_inventory import npc_inventory_attack_ids
            enemy = replace(enemy,state=replace(enemy.state,wields_weapon=available,
                available_attack_ids=npc_inventory_attack_ids(enemy.definition,inventory),
                weapon_inventory=inventory))
        elif physical is not None and enemy.definition.id == NET_DEFINITION_ID:
            from towr.domain.pc_net_models import net_stock_and_held
            # The existing printed Spear draw remains a distinct validated
            # equipment change. A throw itself leaves no weapon in the hands.
            landed = getattr(proof,'weighted_net_landing',None)
            if landed is not None and landed.actor_id == enemy.state.actor_id:
                enemy = replace(enemy,state=replace(enemy.state,wields_weapon=False,
                    available_attack_ids=('jagged_spear',)))
            elif type(proof) is PcNetPickupProof and physical.location is PcNetLocation.HELD:
                enemy = replace(enemy,state=replace(enemy.state,wields_weapon=True,
                    available_attack_ids=tuple(profile.id for profile in enemy.definition.attacks)))
        if enemy.state.actor_id in last_rites_cleared|magic_cleared:
            # Inventory synchronization cannot undo an actual direct-death
            # availability ACK. The original items still have their physical
            # owner; no pickup or re-arming happened during this unrelated step.
            enemy=replace(enemy,state=replace(enemy.state,wields_weapon=False,available_attack_ids=()))
        enemies.append(enemy)
    values['weighted_nets'] = bank
    if tuple(party) != state.party or 'party' in values:
        values['party'] = tuple(party)
    if tuple(enemies[:len(originals)]) != state.enemies or 'enemies' in values:
        values['enemies'] = tuple(enemies[:len(originals)])
    if arrivals:
        snapshots={row.state.actor_id:row for row in enemies[len(originals):]}
        updated=tuple(replace(row,snapshot=snapshots[row.source.actor_id]) for row in arrivals)
        if updated!=getattr(state,'reinforcements',()) or 'reinforcements' in values:
            values['reinforcements']=updated
    return values


weighted_nets_after_drop = weighted_nets_after_equipment


def validate_weighted_net_bank(state):
    """Retain each physical item and the complete ordered receipt prefix."""
    from towr.domain.weapon_inventory_models import WeaponItemLocation as PcItemLocation, WeaponInventoryState, WeaponGrip
    initial = initial_weighted_nets(state.source)
    from towr.domain.pc_reinforcement_models import reinforcement_arrivals_for_proof
    source=(*initial,*(item for proof in state.history for arrival in reinforcement_arrivals_for_proof(proof)
        for item in initial_npc_weighted_nets_for_source(arrival.initial_snapshot)))
    if len({item.item_id for item in source})!=len(source):
        raise ValueError('actual arrivals cannot duplicate an existing physical Net instance')
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    actors={*_ordinary_actors(state),*(row.snapshot.state.actor_id for row in state.companions),
        *(row.source.actor_id for row in getattr(state,'summons',()))}
    if {item.marker_id for item in source}&actors:
        raise ValueError('actual Net marker aliases an original or arrived body')
    if type(state.weighted_nets) is not tuple or len(source) != len(state.weighted_nets):
        raise TypeError('Net bank must retain its exact source-ordered physical item tuple')
    for actual,original in zip(state.weighted_nets,source,strict=True):
        if type(actual) is not PcWeightedNetState:
            raise TypeError('Net bank requires exact physical item states')
        replace(actual)
        if actual.item_id != original.item_id or actual.owner_id not in actors:
            raise ValueError('Net bank changed physical source membership or actual custodian')
        if actual.location is PcNetLocation.BOUND:
            from towr.domain.pc_actor_models import pc_actor_side
            pc_actor_side(state,actual.bound_target_id)
        inventory=None
        if actual.owner_id in state.source.pc_activation_order:
            inventory = state.participant(actual.owner_id).weapon_inventory
            if type(inventory) is not WeaponInventoryState:
                raise TypeError('PC physical Net requires its actual source inventory state')
        elif pc_npc_creature_source(state,actual.owner_id) is not None:
            inventory=state.enemy(actual.owner_id).state.weapon_inventory
            if type(inventory) is not WeaponInventoryState:
                raise TypeError('generated NPC Net requires its actual source inventory state')
        if inventory is not None:
            weapon = next((item for item in inventory.items
                if item.id == actual.item_id),None)
            expected_location = (PcItemLocation.HELD if actual.location is PcNetLocation.HELD else
                PcItemLocation.CARRIED if actual.location is PcNetLocation.CARRIED else
                PcItemLocation.SPENT if actual.location is PcNetLocation.SPENT else PcItemLocation.DEPLOYED)
            if weapon is None or weapon.location is not expected_location:
                raise ValueError('PC equipment changed the location of its actual physical Net')
        if state.battlefield is not None:
            markers = tuple(placement for placement in state.battlefield.spatial.placements
                if placement.entity_id == actual.marker_id)
            if actual.location is PcNetLocation.FREE:
                if len(markers) != 1 or markers[0].side_id != 'objects' or markers[0].zone_id != actual.ground.zone_id:
                    raise ValueError('free physical Net lost or moved its actual static object marker')
            elif markers:
                raise ValueError('a non-free Net cannot keep a ground marker')
    if source:
        _same(state.weighted_nets,_weighted_net_history_bank(state,initial))


def _weighted_net_history_bank(state,source):
    """Fold physical receipts without rerunning combat, dice or action choices.

    The action owner proves each receipt when it is created. This independent
    prefix check prevents a later state from erasing/reordering that receipt
    while keeping its physical item, binding or restored equipment.
    """
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_net_models import PcNpcNetDrawProof
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
    from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof,PcMedicalToolRecoverProof
    from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,PcGrimoireRecoverProof
    from towr.domain.pc_combat_equipment_models import PcItemLocation
    from towr.domain.pc_melee_models import PcMeleeWeapon
    from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof,PcBoundWeaponPreparationProof
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_reinforcement_models import reinforcement_arrivals_for_proof
    from towr.domain.pc_thieving_blighter_models import physical_theft_proof_receipt,PcStolenItemDropProof,PcStolenItemPickupProof
    bank = source
    destruction_actions=set()
    destruction_slots=set()

    def current(item_id):
        item = next((item for item in bank if item.item_id == item_id),None)
        if item is None:
            raise ValueError('Net receipt invented a physical item outside its source')
        return item

    def physical_transition(proof,*,before,after):
        item = current(proof.item_id)
        _same(proof.previous_item,item)
        if item.location not in before:
            raise ValueError('Net receipt does not follow its actual physical item prefix')
        _same(proof.item,after(item))
        return _replace_item(bank,proof.item)

    for index,proof in enumerate(state.history):
        arrivals = reinforcement_arrivals_for_proof(proof)
        if type(proof) is PcMiracleProof:
            _same(proof.source.history,state.history[:index])
        if arrivals:
            arrived=tuple(item for arrival in arrivals
                for item in initial_npc_weighted_nets_for_source(arrival.initial_snapshot))
            if {item.item_id for item in arrived}&{item.item_id for item in bank}:
                raise ValueError('a paid arrival cannot supply the same physical Net twice')
            bank=(*bank,*arrived)
        if type(proof) is PcStolenItemDropProof and proof.net_before is not None:
            item=current(proof.net_before.item_id)
            _same(item,proof.net_before)
            if item.owner_id!=proof.actor_id or item.location not in (PcNetLocation.HELD,PcNetLocation.CARRIED):
                raise ValueError('Net custody drop changed its actual held/carried prefix')
            _same(proof.net_after,replace(item,location=PcNetLocation.FREE,ground=proof.net_after.ground))
            bank=_replace_item(bank,proof.net_after)
        if type(proof) is PcStolenItemPickupProof and proof.net_before is not None:
            _same(current(proof.net_before.item_id),proof.net_before)
        bank=weighted_nets_after_theft(bank,physical_theft_proof_receipt(proof))
        if type(proof) is PcStolenItemPickupProof and proof.net_after is not None:
            _same(current(proof.net_after.item_id),proof.net_after)
        if type(proof) is PcBoundWeaponDestructionProof:
            result=proof.result
            slot=(result.actor_id,result.action.round_number,result.action.slot_index)
            if result.action.id in destruction_actions or slot in destruction_slots:
                raise ValueError('physical destruction action was already consumed')
            destruction_actions.add(result.action.id);destruction_slots.add(slot)
        # Fleeing thief stows a previously stolen held Net. Its ordinary
        # defeat receipt does not create a ground marker or lose custody.
        from towr.domain.pc_melee_result_models import PcMinionStaggerDefeatProof
        from towr.domain.pc_magic_minion_models import PcMagicMinionDefeatAck
        from towr.domain.pc_warped_form_models import PcWarpedFormMinionDefeatProof
        from towr.domain.pc_cleaving_blow_models import PcCleavingMinionDefeatProof
        from towr.domain.injury_models import MinionStaggerDefeatOutcome
        if type(proof) in (PcMinionStaggerDefeatProof,PcMagicMinionDefeatAck,
                PcWarpedFormMinionDefeatProof,PcCleavingMinionDefeatProof):
            actor=proof.source.target_id if type(proof) is PcMinionStaggerDefeatProof else proof.target_id
            cause=getattr(proof,'cause',getattr(proof,'source',None))
            if type(proof) is PcWarpedFormMinionDefeatProof:
                from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
                previous=next(row for row in reversed(state.history[:index]) if type(row) is PcWarpedFormTargetProof
                    and row.request.target_id==actor and row.activation_id==proof.activation_id)
                cause=previous.result.minion_stagger_defeat.cause
            if getattr(cause,'outcome',None) is MinionStaggerDefeatOutcome.FLED:
                origins={row.item_id:row.owner_id for row in source}
                bank=tuple(replace(row,location=PcNetLocation.CARRIED)
                    if row.owner_id==actor and row.location is PcNetLocation.HELD
                    and origins.get(row.item_id,row.owner_id)!=actor else row for row in bank)
        bank=_bound_net_destruction_bank(bank,proof)
        bank=_material_net_destruction_bank(state.source,bank,proof)
        for drop in getattr(proof,'weighted_net_drops',()):
            if type(drop) is not PcNetDrop:
                raise TypeError('Net drop history requires its exact physical receipt')
            if drop.actor_id != current(drop.item_id).owner_id:
                raise ValueError('Net drop changed its physical owner')
            bank = physical_transition(drop,before=(PcNetLocation.HELD,),after=lambda item:
                replace(item,location=PcNetLocation.FREE,ground=drop.item.ground))
        if type(proof) in (PcAttackProof,PcImmediateStrikeProof):
            landing = proof.weighted_net_landing
            if not is_net_impact(proof.request.kernel_request.attack.impact_spec):
                if landing is not None:
                    raise ValueError('ordinary Attack cannot invent a physical Net landing')
                continue
            if type(landing) is not PcNetThrowLanding:
                raise TypeError('Net Attack history lost its actual physical landing receipt')
            _same((landing.attack_id,landing.actor_id,landing.target_id),
                (proof.request.id,proof.request.actor_id,proof.request.target_id))
            if landing.actor_id != current(landing.item_id).owner_id:
                raise ValueError('Net throw changed its physical owner')
            causes = net_condition_sources_from_attack(proof.request,proof.execution.resolution)
            if proof.execution.resolution.attack.outcome is AttackOutcome.HIT:
                if len(causes) != 1:
                    raise ValueError('Net hit history lost its one actual Burdened source')
                after = lambda item:replace(item,location=PcNetLocation.BOUND,
                    bound_target_id=landing.target_id,binding=causes[0])
            else:
                after = lambda item:replace(item,location=PcNetLocation.FREE,ground=landing.item.ground)
            bank = physical_transition(landing,before=(PcNetLocation.HELD,),after=after)
        elif type(proof) is PcNetReleaseProof:
            released = proof.result.resolution.removed
            bank = physical_transition(proof,before=(PcNetLocation.BOUND,),after=lambda item:
                replace(item,location=PcNetLocation.FREE,bound_target_id=None,binding=None,
                    ground=proof.item.ground) if released else item)
        elif type(proof) in (PcNetPickupProof,PcNetIncidentalPickupProof):
            bank = physical_transition(proof,before=(PcNetLocation.FREE,),after=lambda item:
                replace(item,location=PcNetLocation.HELD,ground=None))
        elif type(proof) is PcNpcNetDrawProof:
            item = next((item for item in bank if item.owner_id == proof.actor_id),None)
            if item is None:
                raise ValueError('Net draw history lost its physical source item')
            if proof.attack_id == 'weighted_net':
                if item.location not in (PcNetLocation.HELD,PcNetLocation.CARRIED):
                    raise ValueError('free draw cannot restore a deployed physical Net')
                bank = _replace_item(bank,replace(item,location=PcNetLocation.HELD))
            elif item.location is PcNetLocation.HELD:
                bank = _replace_item(bank,replace(item,location=PcNetLocation.CARRIED))
        elif type(proof) in (PcWeaponSwapProof,PcNpcWeaponEquipProof,PcMusicianEquipmentProof,PcMusicianRecoverProof,
                PcMedicalEquipmentProof,PcMedicalToolRecoverProof,PcBoundWeaponPreparationProof,
                PcGrimoireEquipmentProof,PcGrimoireRecoverProof):
            if type(proof) in (PcMusicianEquipmentProof,PcMusicianRecoverProof,
                    PcMedicalEquipmentProof,PcMedicalToolRecoverProof,PcBoundWeaponPreparationProof,
                    PcGrimoireEquipmentProof,PcGrimoireRecoverProof):
                wrapped=type(proof) is not PcMusicianEquipmentProof
                if wrapped:
                    replace(proof)
                equipment=proof.equipment if wrapped else proof
                if equipment is None:
                    continue
                replace(equipment)
                if wrapped and equipment.history_index!=index:
                    raise ValueError('physical preparation changed its actual Net journal position')
                previous,following=equipment.previous_weapons,equipment.weapons
            else:
                previous=proof.previous if type(proof) is PcWeaponSwapProof else proof.transition.before
                following=proof.state if type(proof) is PcWeaponSwapProof else proof.transition.after
            for before,after in zip(previous.items,following.items,strict=True):
                if before.weapon is not PcMeleeWeapon.WEIGHTED_NET:
                    continue
                item = current(before.id)
                if before.location is PcItemLocation.SPENT:
                    _same(item.location,PcNetLocation.SPENT)
                    _same(before,after)
                    continue
                if before.location in (PcItemLocation.HELD,PcItemLocation.CARRIED):
                    _same(item.location,PcNetLocation(before.location.value))
                elif item.location not in (PcNetLocation.FREE,PcNetLocation.BOUND):
                    raise ValueError('weapon swap changed its deployed physical Net prefix')
                if after.location in (PcItemLocation.HELD,PcItemLocation.CARRIED):
                    if item.location not in (PcNetLocation.HELD,PcNetLocation.CARRIED):
                        raise ValueError('weapon swap cannot retrieve a deployed physical Net')
                    bank = _replace_item(bank,replace(item,location=PcNetLocation(after.location.value)))
    return bank
