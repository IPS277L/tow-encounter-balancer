"""Actual Aim actions, one-use follow-ups and paid second-slot PC shots."""
from __future__ import annotations

from towr.domain.injury_models import injury_is_defeated
from towr.domain.reload_models import ranged_weapon_is_loaded
from dataclasses import dataclass, field, replace
from towr.domain.talent_careful_aim_models import CarefulAimApplication, careful_aim_application
from typing import TYPE_CHECKING

from towr.domain.aim_models import (
    AIM_ACTION_RULE_ID, AimActionExecutionRequest, AimActionExecutionResult,
    AimFollowUpRequest, AimFollowUpResult, AimFollowUpOutcome, AimBonusSnapshot,
)
from towr.domain.condition_models import Condition
from towr.domain.fate_models import FateSecondActionSpendRequest, FateSecondActionSpendResult, FateGloriousSpendResult
from towr.domain.pc_heavy_wound_models import usable_weapon_hand, critical_for_action, restriction_sources
from towr.domain.injury_models import WoundRestriction
from towr.domain.pc_melee_models import PcMeleeWeapon, PcTwoHandedGrip
from towr.domain.pc_short_opening_models import pc_has_close_enemy
from towr.domain.test_models import Skill, DiceModifier
from towr.domain.turn_models import (
    ActionExecutionReceipt, CombatActionKind, CombatActionDeclaration,
    CombatActionSlotRequest, ActionSlotGrant,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline


@dataclass(frozen=True, slots=True)
class PcAimProof:
    request: AimActionExecutionRequest
    result: AimActionExecutionResult
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None = field(default=None, kw_only=True)
    careful_aim: CarefulAimApplication | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class PcAimSecondActionProof:
    result: FateSecondActionSpendResult


@dataclass(frozen=True, slots=True)
class PcAimConsumptionProof:
    follow_up: AimFollowUpResult
    action: ActionExecutionReceipt


def _action(proof):
    from towr.domain.pc_countercasting_models import PcCastingTestProof,PcCastingCommitProof
    if type(proof) is PcCastingCommitProof:
        return None
    from towr.domain.pc_aim_source_models import other_aim_action_receipt
    extra = other_aim_action_receipt(proof)
    if extra is not None:
        return extra
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
    from towr.domain.pc_oath_models import PcLadyPrayerProof
    if type(proof) in (PcMusicianActionProof,PcMusicianRecoverProof,PcLadyPrayerProof):
        return proof.result.slot.execution
    from towr.domain.pc_melee_result_models import PcAttackProof, PcRecoverProof, PcHelpProof
    from towr.domain.pc_ranged_models import PcRangedReloadProof
    from towr.domain.pc_potion_models import PcPotionRecoverProof
    from towr.domain.pc_magic_models import PcCastingProof
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof,PcBattlefieldRunProof
    from towr.domain.pc_weighted_net_models import PcNetReleaseProof,PcNetPickupProof
    if type(proof) is PcBattlefieldRunProof:
        return proof.result.slot.execution
    if type(proof) is PcBattlefieldChargeProof and not proof.result.attack_allowed:
        return proof.result.round_state.active_turn.action_slots[proof.request.slot_index-1].execution
    if type(proof) is PcAimProof:
        return proof.result.slot.execution
    if type(proof) is PcAttackProof:
        return proof.execution.state.active_turn.action_slots[proof.execution.slot_index-1].execution
    if type(proof) in (PcRecoverProof, PcRangedReloadProof,PcNetReleaseProof,PcNetPickupProof):
        return proof.result.slot.execution
    if type(proof) is PcHelpProof:
        return proof.execution.slot.execution
    if type(proof) in (PcCastingProof,PcCastingTestProof):
        return proof.execution.slot.execution
    from towr.domain.pc_enchanted_drinks_models import PcWhisperRecoverProof
    from towr.domain.pc_gauntlet_models import PcGauntletPickupProof
    from towr.domain.pc_silver_horn_models import PcSilverHornActionProof
    if type(proof) is PcSilverHornActionProof:
        return proof.action_receipt
    if type(proof) in (PcPotionRecoverProof,PcWhisperRecoverProof,PcGauntletPickupProof):
        return proof.result.slot.execution
    return None


def _consumption(aim, proof, receipt):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.rules.aim_resolution import resolve_aim_follow_up
    if type(proof) is PcAttackProof and proof.ranged_shot is not None:
        follow_up = proof.ranged_shot.preparation.aim_follow_up
        outcome = (AimFollowUpOutcome.APPLIED_TO_RANGED_ATTACK
            if proof.request.target_id == aim.bonus.target_id else AimFollowUpOutcome.LOST)
        if (follow_up is None or follow_up.source_request.aim != aim
                or follow_up.outcome is not outcome
                or follow_up != resolve_aim_follow_up(follow_up.source_request)):
            raise ValueError('PC ranged shot lost its actual one-use Aim follow-up')
    else:
        from towr.domain.pc_aim_source_models import actual_aim_follow_up
        follow_up = actual_aim_follow_up(aim, proof, receipt)
    source = follow_up.source_request
    if (source.actor_id != receipt.actor_id or source.next_action_id != receipt.id
            or source.declaration != receipt.declaration):
        raise ValueError('Aim consumption differs from its actual next action receipt')
    return PcAimConsumptionProof(follow_up,receipt)


def _journal(state):
    """A single next-action consumption is completed before any other transition."""
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    enabled = any(m.pc.awareness is not None for m in state.source.party)
    if not enabled:
        if any(type(p) in (PcAimProof,PcAimSecondActionProof,PcAimConsumptionProof) for p in state.history):
            raise ValueError('Aim receipts require an admitted ranged Awareness source')
        return {}, None
    bank, consumed = {}, set()
    from towr.domain.pc_bilocation_combat import PcBilocationEnd, PcBilocationRevealProof, aim_body_keys
    focused,update_focus = aim_body_keys(state)
    pending = None
    pending_key = None
    replacement = None
    from towr.domain.pc_stand_and_shoot_models import spent_stand_and_shoot_aim
    for proof in state.history:
        if pending is not None:
            if update_focus is not None and type(proof) in (PcBilocationRevealProof,PcBilocationEnd):
                update_focus(proof)
                continue
            if type(proof) is not PcAimConsumptionProof or proof != pending:
                raise ValueError('the actual next action must consume or lose Aim exactly once')
            validate_pc_melee_source_types(proof,pending)
            aim = proof.follow_up.source_request.aim
            if aim.request_id in consumed:
                raise ValueError('Aim source has already been consumed')
            consumed.add(aim.request_id)
            bank[pending_key] = replacement
            pending, replacement = None, None
            continue
        if type(proof) is PcAimConsumptionProof:
            raise ValueError('Aim consumption has no actual next action')
        if update_focus is not None:
            update_focus(proof)
        spent = spent_stand_and_shoot_aim(proof)
        if spent is not None and spent.bonus.actor_id in state.source.pc_activation_order:
            actor = spent.bonus.actor_id
            key = focused.get(actor,actor)
            if bank.get(key) != spent or spent.request_id in consumed:
                raise ValueError('Stand and Shoot must spend its current PC Aim once')
            consumed.add(spent.request_id)
            bank[key] = None
            continue
        receipt = _action(proof)
        if receipt is None or receipt.actor_id not in state.source.pc_activation_order:
            continue
        actor = receipt.actor_id
        key = focused.get(actor,actor)
        previous = bank.get(key)
        fresh = proof.result if type(proof) is PcAimProof else None
        if fresh is not None:
            replace(fresh)
            if (state.source.participant(actor).pc.awareness is None
                    or fresh.request_id in consumed or fresh.bonus.actor_id != actor):
                raise ValueError('Aim source belongs to another actor, loadout or consumed action')
        if previous is not None:
            pending = _consumption(previous,proof,receipt)
            pending_key = key
            replacement = fresh
        elif fresh is not None:
            bank[key] = fresh
    return {actor:bank.get(focused.get(actor,actor))
        for actor in (*bank,*focused)}, pending


def current_pc_aim(state, actor):
    return _journal(state)[0].get(actor)


def expected_pc_aim_consumption(state):
    return _journal(state)[1]


def pc_hochland_needs_aim(state, actor):
    member = state.participant(actor)
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    if pc_active_weapon(state,actor) is not PcMeleeWeapon.HOCHLAND_LONG_RIFLE:
        return False
    target = next(a for a in state.source.participant(actor).target_priority
        if not injury_is_defeated(state.enemy(a).state.injury) and a not in state.exited_npc_ids)
    aim = current_pc_aim(state,actor)
    return aim is None or aim.bonus.target_id != target


def pc_ranged_needs_aim(state, actor, target):
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    from towr.domain.pc_melee_models import PC_RANGED_WEAPONS
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    weapon=pc_active_weapon(state,actor)
    if weapon not in PC_RANGED_WEAPONS:
        return False
    required=(weapon is PcMeleeWeapon.HOCHLAND_LONG_RIFLE
        or pc_enemy_range(state,actor,target) is RangedWeaponRange.EXTREME)
    aim=current_pc_aim(state,actor)
    return required and (aim is None or aim.bonus.target_id != target)


def pc_aim_target(state, actor):
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    return next((target for target in state.source.participant(actor).target_priority
        if not injury_is_defeated(state.enemy(target).state.injury) and target not in state.exited_npc_ids
        and pc_battlefield_attack_available(state,actor,target)),None)


def build_pc_aim(state):
    from towr.domain.pc_melee_result_models import pc_melee_action_id, _ready
    _ready(state)
    turn = state.round_state.active_turn
    from towr.domain.pc_rapid_reload_models import pending_rapid_reload
    rapid = pending_rapid_reload(state)
    if (turn is None or turn.actor_id not in state.source.pc_activation_order
            or len(turn.action_slots) > 1 and rapid is None):
        raise ValueError('Aim requires its own standard PC action')
    actor = turn.actor_id
    from towr.domain.pc_aim_source_models import actor_can_aim
    if not actor_can_aim(state, actor):
        raise ValueError('Aim requires its actual usable ranged implement and Awareness source')
    target = rapid.target_id if rapid is not None else pc_aim_target(state,actor)
    if target is None:
        raise ValueError('Aim requires a living target inside the scene maximum')
    action = pc_melee_action_id(state,actor)+':aim'
    return AimActionExecutionRequest(action,state.round_state,actor,target,len(turn.action_slots) or 1,
        pc_aim_awareness_test(state,actor,target))


def pc_aim_awareness_test(state, actor, target, *, assisted=True):
    from towr.domain.pc_aim_help_models import aim_test_id
    from towr.domain.pc_aim_source_models import actor_aim_weapon_use
    from towr.domain.pc_melee_result_models import _pc_test
    use = actor_aim_weapon_use(state,actor)
    if use is None:
        raise ValueError('Aim Awareness requires the actual ranged weapon')
    identifier = aim_test_id(state,actor,target,use.primary_item_id)
    test = _pc_test(state,actor,identifier,Skill.AWARENESS,focus_actor_id=target,aim_help=assisted)
    from towr.domain.pc_professional_pride_models import weapon_pride_test
    test=weapon_pride_test(state,actor,test,use)
    from towr.domain.miscast_effect_models import MiscastArcaneSightTestContext
    from towr.domain.pc_arcane_sight_models import pc_arcane_sight_test
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,pc_arcane_sight_test(state,actor,test,MiscastArcaneSightTestContext.AFFECTED_NORMAL_AWARENESS))


def pc_aim_attack_modifiers(state, actor, target):
    aim = current_pc_aim(state,actor)
    if aim is None or aim.bonus.target_id != target or aim.bonus.bonus_dice == 0:
        return ()
    from towr.domain.aim_models import AIM_FOLLOW_UP_RULE_ID
    return (DiceModifier(AIM_FOLLOW_UP_RULE_ID,aim.bonus.bonus_dice),)


def build_pc_aim_second_action(state):
    if (state.pending or state.pending_wound is not None or not state.live_party or not state.live_enemies
            or expected_pc_aim_consumption(state) is not None):
        return None
    turn = state.round_state.active_turn
    if (turn is None or turn.actor_id not in state.source.pc_activation_order
            or len(turn.action_slots) != 1 or not turn.action_slots[0].executed
            or turn.action_slots[0].declaration.kind is not CombatActionKind.AIM):
        return None
    actor = turn.actor_id
    source, member = state.source.participant(actor), state.participant(actor)
    policy = source.aim_second_action_policy
    aim = current_pc_aim(state,actor)
    from towr.domain.pc_backup_weapon_models import pc_active_weapon
    if (policy is None or pc_active_weapon(state,actor) is not PcMeleeWeapon.HOCHLAND_LONG_RIFLE or aim is None
            or aim.request_id != turn.action_slots[0].execution.id
            or member.injury.conditions.has(Condition.DEFENCELESS)
            or usable_weapon_hand(member) is not PcTwoHandedGrip.BOTH
            or not ranged_weapon_is_loaded(member.ranged) or pc_has_close_enemy(state,actor)
            or injury_is_defeated(state.enemy(aim.bonus.target_id).state.injury)
            or pc_hochland_needs_aim(state,actor)):
        return None
    fate = member.fate
    cost = 0 if fate.lucky_free_spend_available else 1
    if not fate.can_spend or (fate.remaining_spends+fate.remaining_temporary_spends)-cost < policy.minimum_remaining_session_spends:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action = pc_melee_action_id(state,actor)+':aim-second'
    return FateSecondActionSpendRequest(action+':fate',fate,CombatActionSlotRequest(
        action+':reserve',state.round_state,actor,CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.FATE))


def project_pc_aim_step(state, proof):
    return replace(state,**project_pc_aim_step_updates(state,proof))


def project_pc_aim_step_updates(state, proof):
    from towr.domain.pc_melee_result_models import (
        _party_update, _test_result, _decline, pc_after_test, validate_pc_melee_source_types,
        pc_melee_selected_action,
    )
    if type(proof) is PcAimConsumptionProof:
        expected = expected_pc_aim_consumption(state)
        if expected is None or proof != expected:
            raise ValueError('Aim consumption changed its source or actual action')
        validate_pc_melee_source_types(proof,expected)
        return dict(history=(*state.history,proof))
    if type(proof) is PcAimSecondActionProof:
        from towr.rules.fate_resolution import spend_fate_for_second_action
        request = build_pc_aim_second_action(state)
        if request is None:
            raise ValueError('no admitted funded Aim second action is due')
        expected = PcAimSecondActionProof(spend_fate_for_second_action(request))
        if proof != expected:
            raise ValueError('second action changed its funding, actor, session, slot or declaration')
        validate_pc_melee_source_types(proof,expected)
        return dict(history=(*state.history,proof),round_state=proof.result.slot_result.state,
            party=_party_update(state,request.state.actor_id,fate=proof.result.state))
    if pc_melee_selected_action(state) is not CombatActionKind.AIM:
        raise ValueError('Aim cannot replace the selected action')
    request = build_pc_aim(state)
    if proof.request != request or type(proof.result) is not AimActionExecutionResult:
        raise ValueError('Aim changed its actual Awareness, actor, target or held weapon source')
    result = proof.result
    turn = state.round_state.active_turn
    if (len(turn.action_slots) < request.slot_index or turn.action_slots[request.slot_index-1].closed
            or turn.action_slots[request.slot_index-1].declaration.kind is not CombatActionKind.AIM):
        raise ValueError('Aim requires its one unused standard Aim slot')
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.rules.aim_resolution import _complete_aim_action_after_test
    effective, fate = validate_pc_test_fate(state, request.actor_id, Skill.AWARENESS,
        request.awareness_test, result.awareness_test_result, proof.fate_decline, proof.glorious)
    canonical = _complete_aim_action_after_test(replace(request, awareness_test=effective), result.awareness_test_result)
    combat = canonical.round_state
    expected = PcAimProof(request, canonical, proof.fate_decline,
        glorious=proof.glorious, careful_aim=careful_aim_application(state, canonical))
    if proof != expected:
        raise ValueError('Aim altered its roll, bonus, slot receipt or round')
    validate_pc_melee_source_types(proof,expected)
    member = state.participant(request.actor_id)
    injury = pc_after_test(state,request.actor_id,critical_for_action(member,CombatActionKind.AIM,
        used_hand=usable_weapon_hand(member)))
    if expected.careful_aim is not None:
        injury = replace(injury, conditions=injury.conditions.without_condition(Condition.STAGGERED))
    from towr.domain.pc_magic_models import consume_magic_modifiers
    return dict(history=(*state.history,proof),round_state=combat,
        magic_modifiers=consume_magic_modifiers(state.magic_modifiers,proof),
        party=_party_update(state,request.actor_id,injury=injury,fate=fate))


def validate_pc_aim_history(state):
    _journal(state)
