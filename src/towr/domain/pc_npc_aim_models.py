"""Actual NPC Aim actions and one-use next-action consumption (PG1.4 V116).

Awareness uses the complete generated ranged source, without NPC Fate. Free
positioning is incidental movement and does not itself consume Aim: the next
actual Combat Action applies or loses it through the existing K1 follow-up.
"""
from __future__ import annotations

from towr.domain.injury_models import injury_is_defeated
from dataclasses import dataclass, field, replace
from towr.domain.talent_careful_aim_models import CarefulAimApplication, careful_aim_application
from typing import TYPE_CHECKING

from towr.domain.aim_models import (
    AIM_ACTION_RULE_ID, AIM_FOLLOW_UP_RULE_ID, AimActionExecutionRequest,
    AimActionExecutionResult, AimBonusSnapshot, AimFollowUpOutcome,
    AimFollowUpRequest, AimFollowUpResult,
)
from towr.domain.condition_models import Condition
from towr.domain.ranged_weapon_profiles import (
    RangedWeaponHands, RangedWeaponRange, ranged_weapon_combat_profile,
)
from towr.domain.reload_models import ranged_weapon_is_loaded
from towr.domain.test_models import DiceModifier, QualityModifier, Skill, TestQuality, TestRequest
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionKind

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True, slots=True)
class PcNpcAimProof:
    request: AimActionExecutionRequest
    result: AimActionExecutionResult
    careful_aim: CarefulAimApplication | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class PcNpcAimConsumptionProof:
    follow_up: AimFollowUpResult
    action: ActionExecutionReceipt


def _npc_source(state, actor):
    if type(actor) is not str or not actor.strip():
        raise TypeError('NPC Aim needs an exact nonempty actor ID')
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_source
    if actor not in pc_npc_actor_ids(state):
        raise ValueError('NPC Aim actor must belong to the opposition source')
    return pc_npc_source(state,actor)


def _action(proof):
    from towr.domain.pc_countercasting_models import PcCastingTestProof,PcCastingCommitProof
    from towr.domain.pc_magic_models import PcCastingProof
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
    """Only completed typed actions consume Aim; movement and turn clocks do not."""
    from towr.domain.pc_melee_result_models import PcAttackProof, PcNpcHelpProof, PcHelpProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_flagellant_models import PcNpcRecoverProof
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldRecoverProof
    from towr.domain.pc_battlefield_manoeuvre_models import (
        PcBattlefieldChargeProof, PcBattlefieldRunProof,
    )
    from towr.domain.pc_weighted_net_models import PcNetReleaseProof, PcNetPickupProof
    from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
    from towr.domain.pc_enchanted_drinks_models import PcWhisperRecoverProof
    from towr.domain.pc_gauntlet_models import PcGauntletPickupProof
    from towr.domain.pc_silver_horn_models import PcSilverHornActionProof
    if type(proof) is PcSilverHornActionProof:
        return proof.action_receipt
    if type(proof) in (PcNpcAimProof,PcNpcPotionRecoverProof,PcWhisperRecoverProof,PcGauntletPickupProof):
        return proof.result.slot.execution
    if type(proof) is PcAttackProof:
        return proof.execution.state.active_turn.action_slots[proof.execution.slot_index - 1].execution
    if type(proof) in (PcCastingProof,PcCastingTestProof):
        return proof.execution.slot.execution
    if type(proof) in (PcNpcRangedReloadProof, PcBattlefieldRecoverProof,
            PcNetReleaseProof, PcNetPickupProof):
        return proof.result.slot.execution
    if type(proof) in (PcNpcHelpProof, PcHelpProof, PcNpcRecoverProof):
        return proof.execution.slot.execution
    if type(proof) is PcBattlefieldRunProof:
        return proof.result.slot.execution
    if type(proof) is PcBattlefieldChargeProof and not proof.result.attack_allowed:
        return proof.result.round_state.active_turn.action_slots[proof.request.slot_index - 1].execution
    return None


def _consumption(aim, proof, receipt):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.rules.aim_resolution import resolve_aim_follow_up
    if type(proof) is PcAttackProof and proof.npc_ranged_shot is not None:
        preparation = proof.npc_ranged_shot.preparation
        follow_up = preparation.aim_follow_up
        if (follow_up is None or preparation.source_request.aim != aim
                or follow_up.source_request.aim != aim
                or follow_up != resolve_aim_follow_up(follow_up.source_request)):
            raise ValueError('NPC shot lacks its exact canonical one-use Aim preparation')
        expected_outcome = (AimFollowUpOutcome.APPLIED_TO_RANGED_ATTACK
            if proof.request.target_id == aim.bonus.target_id else AimFollowUpOutcome.LOST)
        if follow_up.outcome is not expected_outcome:
            raise ValueError('NPC shot Aim outcome changed its actual target')
    else:
        from towr.domain.pc_aim_source_models import actual_aim_follow_up
        follow_up = actual_aim_follow_up(aim, proof, receipt)
    request = follow_up.source_request
    if (request.actor_id != receipt.actor_id or request.next_action_id != receipt.id
            or request.declaration != receipt.declaration):
        raise ValueError('NPC Aim consumption differs from its actual next action receipt')
    return PcNpcAimConsumptionProof(follow_up, receipt)


def _journal(state):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_profile
    bank, seen, consumed = {}, set(), set()
    from towr.domain.pc_bilocation_combat import PcBilocationEnd, PcBilocationRevealProof, aim_body_keys
    focused,update_focus = aim_body_keys(state)
    pending = None
    pending_key = None
    replacement = None
    from towr.domain.pc_stand_and_shoot_models import spent_stand_and_shoot_aim
    from towr.domain.brute_wound_models import brute_wound_source
    from towr.domain.pc_npc_source_registry import pc_npc_source_snapshots
    cancel_owners = {row.state.actor_id for row in pc_npc_source_snapshots(state)
        if (bands := brute_wound_source(row.definition)) is not None and bands.cancel_aim}
    for index,proof in enumerate(state.history):
        if pending is not None:
            if update_focus is not None and type(proof) in (PcBilocationRevealProof,PcBilocationEnd):
                update_focus(proof)
                continue
            if type(proof) is not PcNpcAimConsumptionProof or proof != pending:
                raise ValueError('NPC next action must consume or lose Aim exactly once')
            validate_pc_melee_source_types(proof, pending)
            aim = proof.follow_up.source_request.aim
            if aim.request_id in consumed:
                raise ValueError('NPC Aim source has already been consumed')
            consumed.add(aim.request_id)
            bank[pending_key] = replacement
            pending, replacement = None, None
            continue
        if type(proof) is PcNpcAimConsumptionProof:
            raise ValueError('NPC Aim consumption has no actual next action')
        if update_focus is not None:
            update_focus(proof)
        spent = spent_stand_and_shoot_aim(proof)
        if spent is not None and spent.bonus.actor_id not in state.source.pc_activation_order:
            actor = spent.bonus.actor_id
            key = focused.get(actor,actor)
            if bank.get(key) != spent or spent.request_id in consumed:
                raise ValueError('Stand and Shoot must spend its current NPC Aim once')
            consumed.add(spent.request_id)
            bank[key] = None
            continue
        if cancel_owners:
            from towr.domain.pc_npc_wound_models import acknowledged_brute_crossing,crosses_first_wound
            crossing = acknowledged_brute_crossing(state.history,index)
            if crossing is not None and crossing[0] in cancel_owners and crosses_first_wound(crossing[1]):
                key = focused.get(crossing[0],crossing[0])
                bank[key] = None
        receipt = _action(proof)
        if receipt is None:
            continue
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
        if receipt.actor_id not in pc_npc_actor_ids(state):
            if type(proof) is PcNpcAimProof:
                raise ValueError('NPC Aim proof belongs to a player actor')
            continue
        actor = receipt.actor_id
        key = focused.get(actor,actor)
        previous = bank.get(key)
        fresh = proof.result if type(proof) is PcNpcAimProof else None
        if fresh is not None:
            if type(proof.request) is not AimActionExecutionRequest or type(fresh) is not AimActionExecutionResult:
                raise TypeError('NPC Aim must retain its exact request and K1 result')
            replace(proof.request)
            replace(fresh)
            from towr.domain.pc_aim_source_models import actor_awareness_profile
            # A later transformation must not rewrite the Awareness source
            # of an earlier Aim, including one spent on Stand and Shoot.
            scene = state.source.battlefield
            at_aim = state
            if scene is not None and any(row.actor_id == actor and row.murder_aspect_round is not None
                    for row in scene.changelings):
                from towr.domain.pc_morr_body_models import MorrPhysicalView
                at_aim = MorrPhysicalView(state, dict(history=state.history[:index]))
            profile = actor_awareness_profile(at_aim, actor)
            if (profile is None or fresh.source_request != proof.request
                    or proof.request.actor_id != actor or fresh.bonus.actor_id != actor
                    or proof.request.awareness_test.profile != profile
                    or fresh.request_id in seen or fresh.request_id in consumed):
                raise ValueError('NPC Aim changed its actor, Awareness source or unique action')
            seen.add(fresh.request_id)
        if previous is not None:
            pending = _consumption(previous, proof, receipt)
            pending_key = key
            replacement = fresh
        elif fresh is not None:
            bank[key] = fresh
    return {actor:bank.get(focused.get(actor,actor))
        for actor in (*bank,*focused)}, pending


def current_npc_aim(state: PcMeleeState, actor: str) -> AimActionExecutionResult | None:
    _npc_source(state, actor)
    return _journal(state)[0].get(actor)


def expected_npc_aim_consumption(state: PcMeleeState) -> PcNpcAimConsumptionProof | None:
    return _journal(state)[1]


def _target(state, actor):
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
    from towr.domain.pc_battlefield_movement_models import _enemies
    return next((candidate for candidate in _enemies(state,actor)
        if pc_battlefield_attack_available(state, actor, candidate)), None)


def npc_can_aim(state,actor):
    from towr.domain.pc_aim_source_models import actor_can_aim
    if not actor_can_aim(state,actor):return False
    from towr.domain.injury_models import CharacterInjuryState,WoundRestriction
    from towr.domain.pc_medical_models import medical_effective_body
    from towr.domain.pc_heavy_wound_models import restriction_sources
    body=medical_effective_body(state,actor)
    return type(body.injury) is not CharacterInjuryState or not restriction_sources(body.injury,WoundRestriction.CANNOT_AIM)


def npc_needs_aim(state: PcMeleeState, actor: str) -> bool:
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
    from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_profile
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.pc_careful_aim_advice import npc_careful_aim_action
    _npc_source(state, actor)
    enemy = state.enemy(actor)
    weapon = pc_npc_ranged_weapon(state, actor)
    if (injury_is_defeated(enemy.state.injury) or actor in state.exited_npc_ids
            or not npc_can_aim(state, actor)):
        return False
    target = _target(state, actor)
    if target is None:
        return False
    from towr.domain.pc_stand_and_shoot_models import stand_and_shoot_ready_to_aim
    if stand_and_shoot_ready_to_aim(state, actor):
        return True
    if weapon is None or not ranged_weapon_is_loaded(weapon):
        return npc_careful_aim_action(state, actor) is CombatActionKind.AIM
    profile = ranged_weapon_combat_profile(weapon.weapon_id)
    if not profile.requires_aim_before_attack and pc_enemy_range(state, actor, target) is not RangedWeaponRange.EXTREME:
        return npc_careful_aim_action(state, actor) is CombatActionKind.AIM
    from towr.domain.pc_aim_source_models import actor_awareness_profile
    if actor_awareness_profile(state, actor) is None:
        raise ValueError('NPC mandatory Aim requires its complete Awareness source')
    aim = current_npc_aim(state, actor)
    return aim is None or aim.bonus.target_id != target


def npc_aim_awareness_test(state, actor, target, *, assisted=True):
    from towr.domain.pc_aim_help_models import aim_test_id, apply_aim_help
    from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    from towr.domain.pc_medical_models import effective_medical_injury
    injury=effective_medical_injury(state,actor)
    from towr.domain.pc_aim_source_models import actor_aim_weapon_use, actor_awareness_profile
    profile = actor_awareness_profile(state, actor)
    if profile is None:
        raise ValueError('NPC Awareness cannot be inferred from Shooting or another Skill')
    modifiers = pc_npc_distraction_test_modifiers(state, actor, target)
    magic_dice, magic_qualities = pc_ongoing_test_modifiers(state, actor, Skill.AWARENESS)
    modifiers = (*modifiers, *magic_dice)
    from towr.domain.pc_oath_models import filter_honour_test
    from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
    body_dice,body_quality=npc_champion_test_modifiers(state,actor,Skill.AWARENESS)
    modifiers=(*modifiers,*body_dice)
    qualities=tuple(dict.fromkeys((*magic_qualities,*body_quality)))
    drained = injury.conditions.has(Condition.DRAINED)
    if drained:
        modifiers = tuple(modifier for modifier in modifiers if modifier.amount <= 0)
        # An NPC cannot spend PC Fate to preserve Glorious through Drained.
        qualities = tuple(modifier for modifier in qualities if modifier.quality is not TestQuality.GLORIOUS)
    use = actor_aim_weapon_use(state,actor)
    if use is None:
        raise ValueError('NPC Aim Awareness requires the actual ranged weapon')
    from towr.domain.pc_npc_potion_models import npc_enhanced_profile
    test = TestRequest(aim_test_id(state,actor,target,use.primary_item_id), npc_enhanced_profile(state,actor,Skill.AWARENESS,profile), modifiers, qualities)
    from towr.domain.pc_professional_pride_models import weapon_pride_test
    test=weapon_pride_test(state,actor,test,use)
    if assisted:
        test = apply_aim_help(state,actor,test,drained=drained)
    from towr.domain.miscast_effect_models import MiscastArcaneSightTestContext
    from towr.domain.pc_arcane_sight_models import pc_arcane_sight_test
    test = pc_arcane_sight_test(state,actor,test,MiscastArcaneSightTestContext.AFFECTED_NORMAL_AWARENESS)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    from towr.domain.pc_gauntlet_models import gauntlet_interference_test
    test=gauntlet_interference_test(state,actor,(target,),test)
    return prepare_luckstone_test(state,actor,filter_honour_test(test))


def build_npc_aim(state: PcMeleeState) -> AimActionExecutionRequest:
    from towr.domain.pc_melee_result_models import _ready, pc_melee_action_id
    _ready(state)
    turn = state.round_state.active_turn
    from towr.domain.pc_rapid_reload_models import pending_rapid_reload
    rapid = pending_rapid_reload(state)
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if (turn is None or turn.actor_id not in pc_npc_actor_ids(state)
            or len(turn.action_slots) > 1 and rapid is None):
        raise ValueError('NPC Aim requires its own ordinary turn and standard slot')
    actor = turn.actor_id
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if rapid is None and active_bilocation_channel(state) is None and not npc_needs_aim(state, actor):
        raise ValueError('no mandatory NPC Aim is selected for the current legal target')
    if not npc_can_aim(state, actor):
        raise ValueError('NPC Aim requires its actual usable ranged implement and Awareness source')
    if turn.action_slots and (turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.AIM):
        raise ValueError('NPC Aim cannot replace an executed or different action slot')
    target = rapid.target_id if rapid is not None else _target(state, actor)
    if target is None:
        raise ValueError('NPC Aim requires its live legal target')
    action = pc_melee_action_id(state, actor) + ':aim'
    return AimActionExecutionRequest(action, state.round_state, actor, target, len(turn.action_slots) or 1,
        npc_aim_awareness_test(state, actor, target))


def npc_aim_attack_modifiers(state: PcMeleeState, actor: str, target: str) -> tuple[DiceModifier, ...]:
    aim = current_npc_aim(state, actor)
    if aim is None or aim.bonus.target_id != target or aim.bonus.bonus_dice == 0:
        return ()
    return (DiceModifier(AIM_FOLLOW_UP_RULE_ID, aim.bonus.bonus_dice),)


def project_npc_aim_step(state: PcMeleeState, proof) -> PcMeleeState:
    return replace(state,**project_npc_aim_step_updates(state,proof))


def project_npc_aim_step_updates(state: PcMeleeState, proof):
    from towr.domain.pc_melee_result_models import (
        _test_result, pc_melee_selected_action, validate_pc_melee_source_types,
    )
    if type(proof) is PcNpcAimConsumptionProof:
        expected = expected_npc_aim_consumption(state)
        if expected is None or proof != expected:
            raise ValueError('NPC Aim consumption changed its source or actual action')
        validate_pc_melee_source_types(proof, expected)
        return dict(history=(*state.history, proof))
    if type(proof) is not PcNpcAimProof:
        raise TypeError('NPC Aim projection requires its exact typed proof')
    if pc_melee_selected_action(state) is not CombatActionKind.AIM:
        raise ValueError('NPC Aim cannot replace the selected actual action')
    request = build_npc_aim(state)
    if proof.request != request or type(proof.result) is not AimActionExecutionResult:
        raise ValueError('NPC Aim changed its actual Awareness, actor, target or source')
    turn = state.round_state.active_turn
    if turn.action_slots[request.slot_index - 1].closed:
        raise ValueError('NPC Aim must execute one unused reserved standard Aim slot')
    result = proof.result
    _test_result(request.awareness_test, result.awareness_test_result)
    slot = turn.action_slots[request.slot_index - 1]
    receipt = ActionExecutionReceipt(request.id, AIM_ACTION_RULE_ID, request.id,
        result.awareness_test_result.trace.request_id, request.actor_id,
        state.round_state.round_number, request.slot_index, slot.declaration)
    executed = replace(slot, execution=receipt)
    clock = replace(state.round_state, active_turn=replace(turn, action_slots=(*turn.action_slots[:-1], executed)))
    expected = PcNpcAimProof(request, AimActionExecutionResult(
        request.id, AIM_ACTION_RULE_ID, request, result.awareness_test_result,
        AimBonusSnapshot(request.id + ':bonus', request.id, request.awareness_test.id,
            request.actor_id, request.target_id, result.awareness_test_result.effective_successes),
        state.round_state, clock, executed,
        tuple(dict.fromkeys((AIM_ACTION_RULE_ID, *result.awareness_test_result.trace.applied_rule_ids)))),
        careful_aim=careful_aim_application(state,result))
    if proof != expected:
        raise ValueError('NPC Aim altered its roll, bonus, standard slot or round receipt')
    validate_pc_melee_source_types(proof, expected)
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
    from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_after_test
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_aim_source_models import actor_aim_weapon_use
    use=actor_aim_weapon_use(state,request.actor_id)
    injury=pc_injury_after_hand_use(state,request.actor_id,CombatActionKind.AIM,
        () if use is None else use.used_hands)
    if is_npc_champion(state,request.actor_id):
        injury=npc_champion_after_test(state,request.actor_id,injury)
    if expected.careful_aim is not None:
        injury=replace(injury,conditions=injury.conditions.without_condition(Condition.STAGGERED))
    updates=pc_actor_npc_update(state,request.actor_id,injury=injury)
    return dict(history=(*state.history, proof), round_state=clock, **updates,
        magic_modifiers=consume_magic_modifiers(state.magic_modifiers, proof))


def validate_pc_npc_aim_history(state: PcMeleeState) -> None:
    _journal(state)
