"""Alternative Recover from one proved Condition, using the actual body and slot."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.fate_models import FateGloriousSpendResult
from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect, injury_is_defeated
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverActionExecutionResult, RecoverConditionRemovalChoice,
    RecoverConditionRemovalResult, RecoverConditionTarget, RecoverMode, _expected_recover_execution,
)
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind


if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline


_TRANSIENT_SKILLS = {
    Condition.BLINDED: Skill.AWARENESS,
    Condition.DEAFENED: Skill.AWARENESS,
    Condition.DRAINED: Skill.ENDURANCE,
}


def transient_condition_application(proof):
    """Recognize independent, one-off exposure receipts."""
    from towr.domain.pc_ingestion_models import ingestion_condition_application
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind

    from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
    if type(proof) is PcGlamourweaveProof:
        return proof.attacker_id, frozenset((Condition.BLINDED,)), frozenset()
    if (type(proof) is PcMagicEffectProof and proof.task.kind is PcMagicTaskKind.SPELL_CONDITION
            and proof.task.spell_duration is None and proof.result is not None and not proof.result.blocked):
        return proof.task.target_id, frozenset((proof.result.condition,)), frozenset()
    application = ingestion_condition_application(proof)
    return _terrain_hazard_application(proof) if application is None else application


def _terrain_hazard_application(proof):
    from towr.domain.hazard_condition_phase_models import HazardConditionPhase
    from towr.domain.pc_falling_models import PcFallingProof, PcFallingAcknowledgementProof
    from towr.domain.pc_hazard_stagger_models import PcHazardConditionsProof, hazard_stagger_origin, _pending_impact
    from towr.domain.pc_martyr_models import PcMartyrReturnProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof, PcWaterHazardCompletionProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, PcWeaponHazardCompletionProof
    from towr.domain.pc_monster_breath_models import SOPORIFIC_BREATH_RULE_ID

    if type(proof) in (PcFallingProof,PcWaterHazardProof):
        actor, result = proof.actor_id, proof.result
    elif type(proof) in (PcFallingAcknowledgementProof,PcWaterHazardCompletionProof):
        actor, result = proof.completion.source_request.roll.source_request.target_id, proof.result
    elif type(proof) is PcWeaponHazardProof and proof.request.exposure.rule_id == SOPORIFIC_BREATH_RULE_ID:
        actor, result = proof.request.actor_id, proof.result
    elif type(proof) is PcWeaponHazardCompletionProof and SOPORIFIC_BREATH_RULE_ID in proof.result.applied_rule_ids:
        actor, result = proof.completion.source_request.roll.source_request.target_id, proof.result
    elif type(proof) is PcMartyrReturnProof and proof.hazard_completion is not None:
        result = proof.hazard_completion
        original = next((row for row in proof.source.history
            if (type(row) in (PcFallingProof,PcWaterHazardProof)
                or type(row) is PcWeaponHazardProof and row.request.exposure.rule_id == SOPORIFIC_BREATH_RULE_ID)
            and row.request.id == result.request_id),None)
        if original is None:
            return None
        actor = original.request.actor_id if type(original) is PcWeaponHazardProof else original.actor_id
    elif type(proof) is PcHazardConditionsProof:
        impact = _pending_impact(proof.source,proof.stagger_id)
        original, phase = hazard_stagger_origin(proof.source,impact.hazard_id)
        if type(original) not in (PcFallingProof,PcWaterHazardProof):
            return None
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        if _confirmed_dead(proof.source,original.actor_id,pc_actor_injury(proof.source,original.actor_id)):
            return None
        tail = phase.result.condition_applications[phase.application_index+1:]
        return original.actor_id, frozenset(row.condition for row in tail if not row.blocked), frozenset()
    else:
        return None
    if result is None or not result.condition_applications:
        return None
    phase = HazardConditionPhase(result)
    prefix = result.condition_applications[:phase.application_index]
    return actor, frozenset(row.condition for row in prefix if not row.blocked), frozenset()


def active_transient_conditions(state, actor):
    from towr.domain.pc_investigation_models import PcInvestigationProof, clue_restarted_attention
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_bilocation_combat import bilocation_body_history

    active = set()
    for _,proof in bilocation_body_history(state,actor):
        application = transient_condition_application(proof)
        if application is not None and application[0] == actor:
            _, added, removed = application
            active.difference_update(removed)
            active.update(added & _TRANSIENT_SKILLS.keys())
        elif type(proof) is PcConditionRecoverProof and proof.target_id == actor and proof.result.resolution.removed:
            active.discard(proof.request.choice.condition)
        elif type(proof) is PcVitaeProof and proof.item.caster_id == actor:
            active.difference_update((Condition.DRAINED, Condition.BURDENED))
        elif type(proof) is PcInvestigationProof and clue_restarted_attention(state,proof,actor):
            active.discard(Condition.DRAINED)
    return frozenset(active)


def _profile_wound_retains_drained(state, actor, injury):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_miracle_patient_models import miracle_profile_wound_conditions
    from towr.domain.pc_npc_wound_models import pc_npc_wound_band_retains_drained

    return bool(miracle_profile_wound_conditions(state,actor)
        or injury.wounds and pc_npc_wound_band_retains_drained(pc_actor_npc_snapshot(state,actor).definition,injury))


def _removable_transient_conditions(state, actor, injury, supported):
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.weapon_impact_preparation import SCARAB_DRAINED_RULE_ID

    if injury_is_defeated(injury):
        return frozenset()
    candidates = injury.conditions.conditions & supported
    if not candidates:
        return frozenset()
    retained = pc_prayer_ongoing_conditions(state,actor) | external_magic_conditions(state,actor)
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_medical_models import medical_suppressions
        retained |= frozenset(effect.condition for effect in injury.active_wound_effects
            if type(effect) is WoundConditionEffect)
        retained |= frozenset(effect.condition for suppression in medical_suppressions(state).suppressions
            if suppression.target_id == actor for effect in suppression.suppressed_effects
            if type(effect) is WoundConditionEffect and not injury.wounds[effect.wound_sequence-1].healed)
    elif Condition.DRAINED in candidates and _profile_wound_retains_drained(state,actor,injury):
        retained |= {Condition.DRAINED}
    candidates -= retained
    if not candidates:
        return frozenset()
    transient = active_transient_conditions(state,actor)
    if Condition.DRAINED in candidates:
        hit_sources = (state.participant(actor).hit_condition_sources if actor in state.source.pc_activation_order
            else active_hit_condition_sources(state,{actor}))
        if any(cause.rule_id != SCARAB_DRAINED_RULE_ID for cause in hit_sources):
            candidates -= {Condition.DRAINED}
        elif hit_sources:
            transient |= {Condition.DRAINED}
    return candidates & transient


def _recovery_profile_available(state, actor, skill):
    if actor in state.source.pc_activation_order:
        description = state.source.participant(actor).pc
    else:
        from towr.domain.pc_actor_models import pc_companion
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.pc_summon_registry_models import pc_summon
        companion = pc_companion(state,actor)
        summon = pc_summon(state,actor)
        if companion is not None:
            from towr.domain.pc_companion_effect_models import companion_profile
            description = companion_profile(state,actor)
        elif summon is not None:
            description = summon.source.profile
        else:
            description = pc_npc_creature_source(state,actor)
    if callable(getattr(description,'characteristic_for_skill',None)):
        return description.characteristic_for_skill(skill)>0 and description.skill_rating(skill) is not None
    characteristic = {Skill.WILLPOWER:'reason', Skill.LEADERSHIP:'fellowship',
        Skill.AWARENESS:'initiative', Skill.ENDURANCE:'toughness'}[skill]
    return getattr(description,characteristic,None) is not None and getattr(description,skill.value,None) is not None


def _reserved_condition_recover(state):
    turn = state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration != CombatActionDeclaration(CombatActionKind.RECOVER)):
        return None
    actor = turn.actor_id
    from towr.domain.pc_hold_line_models import pending_pc_hold_line_intent
    from towr.domain.pc_medical_tactics import committed_medical_intent
    from towr.domain.pc_musician_tactics import committed_musician_intent
    from towr.domain.pc_beast_command_models import pc_beast_command
    if (committed_medical_intent(state) is not None or committed_musician_intent(state) is not None
            or pending_pc_hold_line_intent(state) is not None):
        return None
    if pc_beast_command(state,actor) is not None:
        from towr.domain.pc_broken_battlefield_models import rally_recover_selected
        if rally_recover_selected(state, actor):
            return turn
        return None
    return turn


def selected_transient_recover(state):
    """Choose one actual recipient, self first, then Close allies in activation order."""
    turn = state.round_state.active_turn
    if (turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None
            or turn.action_slots and (turn.action_slots[-1].closed
                or turn.action_slots[-1].declaration != CombatActionDeclaration(CombatActionKind.RECOVER))):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_extinguish_models import _enemy_in_zone
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    actor = turn.actor_id
    own = pc_actor_injury(state,actor)
    target_ids = [actor]
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    # The passive mount and summoned wolf recover on their own behalf.
    if active_bilocation_channel(state) is None and pc_companion(state,actor) is None and pc_summon(state,actor) is None:
        roster = {row.entity_id for row in state.round_state.participants} - set(state.round_state.excluded_turn_entity_ids)
        target_ids.extend(ally for ally in pc_active_actor_ids(state,turn.side)
            if ally != actor and ally in roster and (state.battlefield is None
                or battlefield_range(state.battlefield,actor,ally) is RangedWeaponRange.CLOSE))
    from towr.domain.pc_troll_stupidity_models import active_stupidity
    from towr.domain.pc_hold_line_models import _heard
    from towr.domain.pc_golden_voice_models import _voice_owner
    if _available_body(state,actor) and not own.conditions.has(Condition.BROKEN):
        for target in target_ids:
            if not active_stupidity(state,target):
                continue
            skill = Skill.WILLPOWER if target == actor else Skill.LEADERSHIP
            if not _recovery_profile_available(state,actor,skill):
                continue
            if target == actor and not _enemy_in_zone(state,actor):
                return target, Condition.DISTRACTED
            voice = _voice_owner(state,actor)
            if (target != actor and (voice is None or voice.voice_available_confirmed)
                    and _heard(state,actor,target)):
                return target, Condition.DISTRACTED
    supported = None
    for target in target_ids:
        injury = own if target == actor else pc_actor_injury(state,target)
        if not injury.conditions.conditions.intersection(_TRANSIENT_SKILLS):
            continue
        if supported is None:
            if not _available_body(state,actor):
                return None
            if own.conditions.has(Condition.BROKEN):
                occupied, valour = recover_enemy_zone_source(state,actor,own.conditions,_enemy_in_zone(state,actor))
                if occupied and valour is None:
                    return None
            supported = {condition for condition, skill in _TRANSIENT_SKILLS.items()
                if _recovery_profile_available(state,actor,skill)}
            if not supported:
                return None
        choices = _removable_transient_conditions(state,target,injury,supported)
        if choices:
            return target, next(condition for condition in _TRANSIENT_SKILLS if condition in choices)
    return None


def _build_transient_recover(state, turn):
    from towr.domain.pc_hold_line_models import selected_pc_hold_line
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    selected = selected_transient_recover(state)
    if selected is None or (active_bilocation_channel(state) is None and selected_pc_hold_line(state)):
        return None
    from towr.domain.pc_action_help_models import apply_condition_recover_help
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_extinguish_models import _enemy_in_zone
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test

    actor = turn.actor_id
    target, condition = selected
    skill = ((Skill.WILLPOWER if actor == target else Skill.LEADERSHIP)
        if condition is Condition.DISTRACTED else _TRANSIENT_SKILLS[condition])
    own_conditions = pc_actor_injury(state,actor).conditions
    occupied, valour = recover_enemy_zone_source(state,actor,own_conditions,_enemy_in_zone(state,actor))
    identifier = f'{pc_melee_action_id(state,actor)}:{condition.value}-recover'
    test = _social_test(state,actor,f'{identifier}:{skill.value}:{target}',skill,target,sight_required=False)
    test = longbeard_recovery_test(state,actor,test)
    if condition is not Condition.DISTRACTED or skill is Skill.WILLPOWER:
        test = apply_condition_recover_help(state,actor,condition,skill,test)
    choice = RecoverConditionRemovalChoice(RecoverConditionTarget(target,pc_actor_injury(state,target).conditions,
        None if actor == target else True),condition,test,skill,True)
    return RecoverActionExecutionRequest(identifier,state.round_state,actor,own_conditions,
        occupied,len(turn.action_slots),RecoverMode.REMOVE_CONDITION,choice,valour=valour)


def build_condition_recover(state):
    from towr.domain.pc_broken_battlefield_models import build_broken_recover
    broken = build_broken_recover(state)
    if broken is not None:
        return broken
    turn = _reserved_condition_recover(state)
    return None if turn is None else _build_transient_recover(state,turn)


@dataclass(frozen=True, slots=True)
class PcConditionRecoverProof:
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):
        return self.request.actor_id

    @property
    def target_id(self):
        return self.request.choice.target.entity_id


def project_condition_recover(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_melee_result_models import _ready
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.recover_resolution import _complete_condition_removal_after_test
    if (type(proof) is not PcConditionRecoverProof or type(proof.request) is not RecoverActionExecutionRequest
            or type(proof.result) is not RecoverActionExecutionResult
            or type(proof.result.resolution) is not RecoverConditionRemovalResult):
        raise TypeError('Condition Recover requires its exact source and execution')
    _ready(state)
    request = build_condition_recover(state)
    if request is None:
        raise ValueError('Recover lost its actual target or removable Condition')
    _same(proof.request, request, 'Recover changed its actual Test, target or Condition')
    roll = proof.result.resolution.test_result
    updates = {}
    test = project_distract_test(state,updates,request.actor_id,request.choice.test_skill,
        request.choice.test,roll,proof.fate_decline,proof.glorious,action=CombatActionKind.RECOVER)
    choice = replace(request.choice, test=test)
    canonical = _expected_recover_execution(replace(request, choice=choice),
        _complete_condition_removal_after_test(choice, roll))
    _same(proof.result, canonical, 'Recover changed its completed Test or action')
    if canonical.resolution.removed:
        target = request.choice.target.entity_id
        condition = request.choice.condition
        view = MorrPhysicalView(state,updates)
        injury = pc_actor_injury(view,target)
        from towr.domain.pc_broken_battlefield_models import recovered_broken_injury
        injury = (recovered_broken_injury(injury) if condition is Condition.BROKEN
            else replace(injury, conditions=injury.conditions.without_condition(condition)))
        if condition is Condition.DISTRACTED:
            from towr.domain.pc_troll_stupidity_models import other_distracted
            if other_distracted(state,target):
                injury = pc_actor_injury(view,target)
        if condition is Condition.DRAINED and target in state.source.pc_activation_order:
            from towr.domain.pc_melee_result_models import _party_update
            from towr.domain.pc_hit_condition_models import retire_scarab_hit_conditions
            bank = view.participant(target).hit_condition_sources
            updates['party'] = _party_update(view,target,injury=injury,
                hit_condition_sources=retire_scarab_hit_conditions(bank,target))
        else:
            _put_injury(state,updates,target,injury)
    updates['round_state'] = canonical.round_state
    return updates
