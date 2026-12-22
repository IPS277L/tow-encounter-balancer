"""Stand and Shoot at one legal point of the opponent's actual Charge."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.aim_models import AimActionExecutionResult
from towr.domain.condition_models import Condition
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.test_models import Skill
from towr.domain.weapon_use_models import WeaponUse

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.charge_models import ChargeMovementRequest

STAND_AND_SHOOT_RULE_ID = 'RULE-TALENT-002:stand-and-shoot'


def stand_and_shoot_ready_to_aim(state, actor):
    """Aim when the current legal target can plausibly Charge back."""
    from towr.domain.talent_actor_models import actor_has_talent
    if state.battlefield is None or not actor_has_talent(state, actor, TalentId.STAND_AND_SHOOT):
        return False
    from towr.domain.pc_aim_source_models import actor_can_aim, actor_aim_weapon_use
    from towr.domain.pc_aim_models import current_pc_aim, pc_aim_target
    from towr.domain.pc_npc_aim_models import current_npc_aim, _target
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.pc_battlefield_manoeuvre_models import _attack_skill, _speed
    from towr.domain.pc_my_will_be_done_models import my_will_manoeuvre_speed
    from towr.domain.movement_models import MovementSpeed
    from towr.domain.pc_battlefield_movement_models import _has_close_enemy
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.reload_models import ranged_weapon_is_loaded
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon

    use = actor_aim_weapon_use(state, actor)
    if use is None or use.skill is not Skill.SHOOTING or not actor_can_aim(state, actor):
        return False
    is_pc = actor in state.source.pc_activation_order
    aim = current_pc_aim(state, actor) if is_pc else current_npc_aim(state, actor)
    if aim is not None:
        return False
    weapon = state.participant(actor).ranged if is_pc else pc_npc_ranged_weapon(state, actor)
    if weapon is None or not ranged_weapon_is_loaded(weapon):
        return False
    target = pc_aim_target(state, actor) if is_pc else _target(state, actor)
    return (target is not None and not _has_close_enemy(state, target)
        and pc_enemy_range(state, actor, target) in (
            RangedWeaponRange.SHORT, RangedWeaponRange.MEDIUM, RangedWeaponRange.LONG)
        and (_speed(state,target,None) is not MovementSpeed.SLOW or state.battlefield is not None
            and my_will_manoeuvre_speed(state,target,MovementSpeed.SLOW,
                state.battlefield.spatial.placement_for(actor).zone_id) is not MovementSpeed.SLOW)
        and _attack_skill(state, target) in (Skill.MELEE, Skill.BRAWN, Skill.THROWING)
        and not any(pc_actor_injury(state, target).conditions.has(condition)
            for condition in (Condition.BURDENED, Condition.PRONE, Condition.DEFENCELESS, Condition.BROKEN)))


def stand_and_shoot_aim(state, actor, target):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_aim_models import current_pc_aim
    from towr.domain.pc_npc_aim_models import current_npc_aim
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    from towr.domain.pc_aim_source_models import actor_aim_weapon_use
    from towr.domain.reload_models import ranged_weapon_is_loaded
    from towr.domain.pc_weapon_inventory import pc_member_ranged
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon

    owned = next((entry for entry in actor_acquired_talents(state, actor)
        if entry.id is TalentId.STAND_AND_SHOOT), None)
    if owned is None or not _available_body(state, actor) or pc_actor_injury(
            state, actor).conditions.has(Condition.BROKEN):
        return None
    is_pc = actor in state.source.pc_activation_order
    if not is_pc and actor not in pc_npc_actor_ids(state):
        return None
    use = actor_aim_weapon_use(state, actor)
    if use is None or use.skill is not Skill.SHOOTING:
        return None
    weapon = pc_member_ranged(state.participant(actor), use.primary_item_id) if is_pc else pc_npc_ranged_weapon(state, actor)
    if weapon is None or not ranged_weapon_is_loaded(weapon):
        return None
    aim = current_pc_aim(state, actor) if is_pc else current_npc_aim(state, actor)
    if aim is None or aim.bonus.target_id != target:
        return None
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    previous_turn = next((start for row in reversed(state.history)
        if (start := pc_turn_start_evidence(row)) is not None and start.turn.actor_id == actor), None)
    if previous_turn is None or previous_turn.state.round_number != aim.round_state.round_number:
        return None
    return owned, aim, use


def stand_and_shoot_stop(state, charge, route, *, reaches_close):
    """Prefer Optimum among legal route points, breaking ties by route order."""
    from towr.domain.pc_battlefield_models import battlefield_range, with_actor_placement
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    from towr.domain.weapon_range_models import weapon_optimum_range
    from towr.domain.pc_morr_body_models import morr_strength

    shooter, charger = charge.target_id, charge.actor_id
    source = stand_and_shoot_aim(state, shooter, charger)
    if source is None or not oath_allows_attack(state, shooter, Skill.SHOOTING, weapon_use=source[2]):
        return None
    use = source[2]
    low, high = weapon_optimum_range(use.kind, strength=morr_strength(state, shooter))
    ranks = tuple(RangedWeaponRange)
    field = state.battlefield
    origin = field.spatial.placement_for(charger).zone_id
    points = [(origin, field, False)]
    for zone in route:
        points.append((zone, with_actor_placement(field, charger, zone), False))
    if reaches_close:
        final = route[-1] if route else origin
        points.append((final, with_actor_placement(field, charger, final, close_to_ids=(shooter,)), True))
    legal = []
    for position, battlefield, close in points:
        view = MorrPhysicalView(state, {'battlefield': battlefield})
        if pc_battlefield_attack_available(view, shooter, charger, weapon=use.kind):
            distance = battlefield_range(battlefield, shooter, charger)
            visibility = scene_attack_visibility(view, shooter, charger, Skill.SHOOTING)
            if visibility.visible or visibility.known_column_shot:
                penalty = not ranks.index(low) <= ranks.index(distance) <= ranks.index(high)
                legal.append((penalty, position, close))
    if not legal:
        return None
    _, zone, close = min(legal, key=lambda row: row[0])
    return zone, close


@dataclass(frozen=True, slots=True)
class StandAndShootGrant:
    charge: ChargeMovementRequest
    route_index: int
    talent: AcquiredTalent
    aim: AimActionExecutionResult
    use: WeaponUse

    def __post_init__(self):
        from towr.domain.charge_models import ChargeMovementRequest
        if (type(self.charge) is not ChargeMovementRequest or type(self.route_index) is not int
                or type(self.talent) is not AcquiredTalent or type(self.aim) is not AimActionExecutionResult
                or type(self.use) is not WeaponUse):
            raise TypeError('Stand and Shoot retains its exact Charge, Aim and physical weapon')
        if (self.route_index < 0 or self.talent.id is not TalentId.STAND_AND_SHOOT
                or self.aim.bonus.actor_id != self.actor_id or self.aim.bonus.target_id != self.target_id
                or self.use.actor_id != self.actor_id or self.use.skill is not Skill.SHOOTING):
            raise ValueError('Stand and Shoot changed its aimed charger or ready Shooting source')

    @property
    def actor_id(self):
        return self.charge.target_id

    @property
    def target_id(self):
        return self.charge.actor_id

    @property
    def id(self):
        return self.charge.id + ':stand-and-shoot'


def build_stand_and_shoot(state):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.interceptions or state.round_state.active_turn is None):
        return None
    from towr.domain.pc_water_route_models import pending_pc_water_route, water_route_original_producer
    route = pending_pc_water_route(state)
    if route is None or not route[1].paused_stand_and_shoot:
        return None
    index, segment = route
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    original = water_route_original_producer(state, index)
    if type(original) is not PcPortalManoeuvreProof:
        return None
    charge = original.request.intent
    from towr.domain.charge_models import ChargeMovementRequest
    if type(charge) is not ChargeMovementRequest:
        return None
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof, PcImmediateStrikeRequest
    if any(type(row) is PcImmediateStrikeProof and row.request.id == charge.id + ':stand-and-shoot'
            for row in state.history[index + 1:]):
        return None
    actor, target = charge.target_id, charge.actor_id
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    source = stand_and_shoot_aim(state, actor, target)
    if (source is None or target not in pc_combatant_actor_ids(state)
            or segment.battlefield.spatial.placement_for(target).zone_id !=
                state.battlefield.spatial.placement_for(target).zone_id
            or not pc_battlefield_attack_available(state, actor, target, weapon=source[2].kind)):
        return None
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    visibility = scene_attack_visibility(state, actor, target, Skill.SHOOTING)
    from towr.domain.pc_glamourweave_models import committed_glamour_target
    if (not oath_allows_attack(state, actor, Skill.SHOOTING, weapon_use=source[2])
            or not (visibility.visible or visibility.known_column_shot or committed_glamour_target(state,actor,target))):
        return None
    grant = StandAndShootGrant(charge, index, *source)
    from towr.domain.pc_melee_result_models import prepare_pc_weapon_kernel
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    from towr.domain.enchanted_item_models import HailArrowWindow
    intent = build_pc_explicit_attack_weapon_intent(state, actor, target, grant.id, weapon_use=grant.use,
        hail_window=HailArrowWindow.STAND_AND_SHOOT)
    kernel, protection = prepare_pc_weapon_kernel(state, intent, grant.id)
    from towr.domain.ranged_weapon_attack_preparation_models import WOUNDS_TABLE_BONUS_RULE_ID
    from towr.domain.ranged_weapon_profiles import RangedWeaponId, ranged_weapon_combat_profile
    from towr.domain.resolution_models import TargetInjuryPolicy
    from towr.domain.injury_models import AdditionalProfileWound, WoundDiceModifier
    profile = ranged_weapon_combat_profile(RangedWeaponId(grant.use.kind.value))
    if profile.wounds_table_bonus_dice and kernel.target_policy in (
            TargetInjuryPolicy.PLAYER, TargetInjuryPolicy.CHAMPION):
        modifier = WoundDiceModifier(WOUNDS_TABLE_BONUS_RULE_ID, profile.wounds_table_bonus_dice)
        kernel = replace(kernel, wound_dice_modifiers=tuple(dict.fromkeys((*kernel.wound_dice_modifiers, modifier))))
    elif profile.wounds_table_bonus_dice and kernel.target_policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
        modifier=AdditionalProfileWound(WOUNDS_TABLE_BONUS_RULE_ID,profile.wounds_table_bonus_dice)
        kernel=replace(kernel,additional_profile_wounds=tuple(dict.fromkeys((*kernel.additional_profile_wounds,modifier))))
    return PcImmediateStrikeRequest(grant, state.round_state, kernel, intent), protection


def stand_and_shoot_spent_weapon(weapon, request):
    """Use the same finite reload-cycle transition as an ordinary shot."""
    from towr.domain.ranged_weapon_profiles import RangedReloadTrigger, ranged_weapon_reload_profile, REPEATER_SHOOTING_BONUS_RULE_ID
    from towr.domain.reload_models import begin_reload_cycle
    from towr.domain.weapon_inventory_models import weapon_reload_cycle_id
    trigger = ranged_weapon_reload_profile(weapon.weapon_id).trigger
    bonus = any(modifier.rule_id == REPEATER_SHOOTING_BONUS_RULE_ID
        for modifier in request.kernel_request.attack.attacker_test.dice_modifiers)
    if trigger is RangedReloadTrigger.AFTER_EVERY_SHOT or bonus:
        cycle = weapon_reload_cycle_id(weapon.weapon_instance_id, len(weapon.reload_cycle_ids) + 1)
        return begin_reload_cycle(weapon, cycle)
    return weapon


def project_stand_and_shoot_weapon(state, request, updates):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_melee_result_models import _party_update
    from towr.domain.pc_weapon_inventory import pc_member_ranged
    from towr.domain.pc_npc_ranged_models import npc_ranged_inventory_updates, pc_npc_ranged_weapon
    view = MorrPhysicalView(state, updates)
    actor = request.actor_id
    item = request.weapon_intent.attack_use.primary_item_id
    if actor in state.source.pc_activation_order:
        weapon = stand_and_shoot_spent_weapon(pc_member_ranged(state.participant(actor), item), request)
        updates['party'] = _party_update(view, actor, ranged=weapon)
    else:
        weapon = stand_and_shoot_spent_weapon(pc_npc_ranged_weapon(state, actor, item), request)
        updates.update(npc_ranged_inventory_updates(view, actor, weapon))


def project_stand_and_shoot(state, proof):
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    if type(proof) is not PcImmediateStrikeProof or type(proof.request.decision) is not StandAndShootGrant:
        return None
    selected = build_stand_and_shoot(state)
    if selected is None:
        raise ValueError('Stand and Shoot requires its actual live, unconsumed Charge window')
    request, _ = selected
    pc_actor = (request.actor_id if request.actor_id in state.source.pc_activation_order else
        request.target_id if request.target_id in state.source.pc_activation_order else None)
    member = None if pc_actor is None else state.participant(pc_actor)
    from towr.domain._pc_attack_projection import project_pc_attack_step
    from towr.domain._pc_projection_common import _inventory_conditions
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.pc_tool_models import reconcile_native_tool_losses
    from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment

    def finish(**updates):
        updates = reconcile_native_tool_losses(state, proof, updates)
        updates = weighted_nets_after_equipment(state, proof, updates)
        updates = _inventory_conditions(state, updates)
        updates.setdefault('magic_modifiers', consume_magic_modifiers(state.magic_modifiers, proof))
        return updates

    return project_pc_attack_step(state, proof, finish, pc_actor=pc_actor, member=member,
        selected_attack_intent=None, immediate_strike=selected, demigryph_strike=None)


def spent_stand_and_shoot_aim(proof):
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_detachment_models import DetachmentPermission
    if type(proof) is PcImmediateStrikeProof and type(proof.request.grant) in (StandAndShootGrant,DetachmentPermission):
        return proof.request.grant.aim
    return None


def stand_and_shoot_charge_reaction(state, charge):
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    for row in reversed(state.history):
        if type(row) is PcImmediateStrikeProof and type(row.request.decision) is StandAndShootGrant:
            grant = row.request.grant
            if (grant.charge.id == charge.source_request.id
                    and grant.target_id == charge.actor_id and grant.actor_id == charge.target_id):
                return row.execution
    return None
