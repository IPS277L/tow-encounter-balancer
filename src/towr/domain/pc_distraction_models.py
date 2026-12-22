"""Native single-target Distract with a journaled actor and actual Skill."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, EffectClassification
from towr.domain.distraction_models import (DISTRACT_RULE_ID, DISTRACT_SKILLS, VERBAL_DISTRACT_SKILLS,
    DistractOpportunity, GroupDistractOpportunity)
from towr.domain.pc_social_expectation_models import PcSocialStanding
from towr.domain.skill_improvise_models import (SkillImproviseActionExecutionRequest,
    SkillImproviseActionExecutionResult, SkillImproviseApproach, SkillImproviseConditionEffect,
    SkillImproviseConditionResolutionRequest, SkillImproviseConditionResolutionResult)
from towr.domain.test_models import OpposedTestRequest, Skill
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.faith_miracle_patient_models import MiraclePatientSource
    from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverActionExecutionResult
    from towr.domain.pc_melee_result_models import PcFateDecline


def distract_declaration(offer):
    return CombatActionDeclaration(CombatActionKind.IMPROVISE, improvise_kind=ImproviseKind.SKILL,
        improvise_approach_id=DISTRACT_RULE_ID+':'+offer.id)


def active_distract_source(state, target):
    spec = state.source.battlefield
    if spec is None or not (spec.distract_opportunities or getattr(state,'wyvern_stench_entries',())):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    if not pc_actor_injury(state,target).conditions.has(Condition.DISTRACTED):
        return None
    from towr.domain.pc_investigation_models import clue_restarted_attention
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    if any(row.actor_id == target for row in state.npc_distractions):
        return None
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    for _, row in reversed(tuple(bilocation_body_history(state,target))):
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_troll_hag_models import PcBigSmartz
        if type(row) is PcMagicEffectProof and type(row.result) is PcBigSmartz and row.result.target_id==target:
            return None
        if (type(row) is PcWyvernStenchProof and row.target_id == target
                and row.result.condition_application is not None and not row.result.condition_application.blocked):
            return row
        if (type(row) is PcDistractEnded and row.target_id == target
                or type(row) is PcNpcDistractionExpiredProof and row.source.actor_id == target
                or type(row) is PcDistractRecovery and row.actor_id == target and row.result.resolution.removed
                or type(row) is PcCoolerHeadsActionProof and target in row.target_ids
                or clue_restarted_attention(state,row,target)):
            return None
        if type(row) is PcDistractProof and row.offer.target_id == target and row.condition is not None:
            if not row.condition.application.blocked:
                return row
        if type(row) is PcGroupDistractProof:
            effect = next((effect for effect in row.effects if effect.target_id == target), None)
            if effect is not None and not effect.application.blocked:
                return effect
    return None


def distract_test_modifiers(state, actor, focus):
    from towr.domain.test_models import DiceModifier
    from towr.domain.pc_troll_hag_models import troll_brainz_active
    if troll_brainz_active(state,actor):return ()
    source = active_distract_source(state,actor)
    if source is None:
        return None
    if focus == source.actor_id:
        return ()
    from towr.domain.pc_npc_distraction_models import DISTRACTED_TEST_RULE_ID
    return (DiceModifier(DISTRACTED_TEST_RULE_ID,-1),)


@dataclass(frozen=True, slots=True)
class _DistractTarget:
    target_id: str | None
    patient_source: MiraclePatientSource | None


def selected_pc_distract(state):
    turn = state.round_state.active_turn
    if turn is None:
        return None
    return attainable_distract(state,turn.actor_id,turn=turn)


def attainable_distract(state, actor, *, turn=None):
    spec = state.source.battlefield
    if spec is None or not spec.distract_opportunities or (
            state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_broken_battlefield_models import pc_broken_must_leave_zone
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof, heard_distract_audience
    used = {row.offer.id for entry in state.history
        if type(row := pc_melee_proof_event(entry)) in (PcDistractProof, PcGroupDistractProof) and row.actor_id == actor}
    if not _available_body(state,actor) or (pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)
            and pc_broken_must_leave_zone(state,actor)):
        return None
    available = set(pc_active_actor_ids(state)) & {row.entity_id for row in state.round_state.participants}
    for offer in spec.distract_opportunities:
        if (offer.id in used or offer.actor_id != actor
                or offer.round_number != state.round_state.round_number):
            continue
        if turn is not None and turn.action_slots and (turn.action_slots[-1].closed
                or turn.action_slots[-1].declaration != distract_declaration(offer)):
            continue
        if type(offer) is GroupDistractOpportunity:
            if heard_distract_audience(state, offer, available):
                return offer
            continue
        from towr.domain.pc_miracle_patient_models import miracle_patient_ids
        for target in miracle_patient_ids(state,actor,_DistractTarget(offer.target_id,offer.target_source)):
            if (target == actor or target not in available
                    or pc_actor_injury(state,target).conditions.has(Condition.DEFENCELESS)
                    or pc_actor_injury(state,target).conditions.immunity(Condition.DISTRACTED) is not None):
                continue
            if offer.skill in VERBAL_DISTRACT_SKILLS:
                from towr.domain.pc_hold_line_models import _heard
                if not _heard(state,actor,target):
                    continue
            else:
                from towr.domain.pc_scene_feature_models import scene_attack_visibility
                if not scene_attack_visibility(state,target,actor,Skill.SHOOTING,check_arcane_sight=False).visible:
                    continue
            return replace(offer,target_id=target,target_source=None)
    return None


def prepare_pc_distract(state, offer):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test, _scrutiny_tie_break
    from towr.domain.pc_distraction_talent_models import select_snake_charmer_test
    from towr.domain.pc_distract_help_models import distract_test_id
    actor,target = offer.actor_id,offer.target_id
    identifier = pc_melee_action_id(state,actor)+':distract:'+offer.id
    source = _social_test(state,actor,distract_test_id(state,offer),offer.skill,target,
        sight_required=False,assisted=True)
    from towr.domain.pc_social_expectation_models import pc_social_standing, social_expectation_test
    source = social_expectation_test(source,pc_social_standing(state,actor,target,offer.id,offer.skill))
    from towr.domain.pc_social_illusion_models import modify_social_illusion_test
    source = modify_social_illusion_test(state,actor,target,offer.id,offer.skill,source)
    from towr.domain.pc_npc_psychology_models import heard_it_all_before_test
    source = heard_it_all_before_test(state,source,((target,offer.bribe_confirmed),))
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    source = prepare_luckstone_test(state,actor,source)
    ordinary = _social_test(state,target,identifier+':opposition',Skill.WILLPOWER,actor,sight_required=False)
    snake, opposition = select_snake_charmer_test(state,actor,target,ordinary)
    skill = Skill.WILLPOWER if snake is None else snake.opportunity.skill
    opposed = OpposedTestRequest(identifier+':opposed',source,opposition,
        _scrutiny_tie_break(state,actor,target,initiator_skill=offer.skill,opponent_skill=skill))
    return SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,
        pc_actor_injury(state,actor).conditions,len(state.round_state.active_turn.action_slots),
        SkillImproviseApproach(distract_declaration(offer).improvise_approach_id,offer.skill),opposed,
        SkillImproviseConditionEffect(target,Condition.DISTRACTED,offer.id,EffectClassification.PSYCHOLOGICAL)), skill


@dataclass(frozen=True, slots=True)
class PcDistractProof:
    offer: DistractOpportunity
    execution: SkillImproviseActionExecutionResult
    condition: SkillImproviseConditionResolutionResult | None
    resistance_skill: Skill
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None
    opposition_decline: PcFateDecline | None = None
    opposition_glorious: FateGloriousSpendResult | None = None
    focus_initially_visible: bool = False
    social_standing: PcSocialStanding | None = None

    @property
    def id(self): return self.execution.request_id

    @property
    def actor_id(self): return self.offer.actor_id

    @property
    def tests(self):
        source = self.execution.source_request.test
        result = self.execution.test_result
        return ((self.actor_id, source.initiator, result.initiator),
            (self.offer.target_id, source.opponent, result.opponent))


def distract_focus_visible(state, offer):
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    return scene_attack_visibility(state,offer.target_id,offer.actor_id,Skill.SHOOTING,check_arcane_sight=False).visible


def distract_condition(state, execution):
    application = execution.condition_application
    if application is None:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    from towr.rules.skill_improvise_resolution import resolve_skill_improvise_condition
    target = application.target_id
    return resolve_skill_improvise_condition(SkillImproviseConditionResolutionRequest(
        execution.request_id+':condition',execution,target,pc_actor_injury(state,target).conditions,
        pc_undead_psychological_immunities(state,target)))


def project_pc_distract(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.opposed_test import complete_opposed_test
    from towr.rules.skill_improvise_resolution import prepare_skill_improvise, complete_skill_improvise
    offer = selected_pc_distract(state)
    if offer is None:
        raise ValueError('Distract needs its actual unused scene opportunity')
    _same(proof.offer,offer,'Distract needs its actual unused scene opportunity')
    _same(proof.focus_initially_visible,distract_focus_visible(state,offer),
        'Distract changed the original visibility of its focus')
    from towr.domain.pc_social_expectation_models import pc_social_standing
    _same(proof.social_standing,pc_social_standing(state,offer.actor_id,offer.target_id,offer.id,offer.skill),
        'Distract changed its actual social standing')
    request,skill = prepare_pc_distract(state,offer)
    _same(proof.resistance_skill,skill,'Distract changed the actual resistance Skill')
    slot = prepare_skill_improvise(request)
    result = proof.execution.test_result
    updates = {}
    effective = []
    for actor,used,test,roll,decline,glorious in (
        (offer.actor_id,offer.skill,request.test.initiator,result.initiator,proof.decline,proof.glorious),
        (offer.target_id,skill,request.test.opponent,result.opponent,proof.opposition_decline,proof.opposition_glorious)):
        effective.append(project_distract_test(state,updates,actor,used,test,roll,decline,glorious,
            action=CombatActionKind.IMPROVISE if actor == offer.actor_id else None))
    opposed = replace(request.test,initiator=effective[0],opponent=effective[1])
    canonical = complete_skill_improvise(replace(request,test=opposed),
        complete_opposed_test(opposed,result.initiator,result.opponent),slot)
    _same(proof.execution,canonical,'Distract changed its completed comparison or action cost')
    view = MorrPhysicalView(state,updates)
    condition = distract_condition(view,canonical)
    _same(proof.condition,condition,'Distract changed its awarded condition')
    if condition is not None:
        _put_injury(state,updates,offer.target_id,replace(pc_actor_injury(view,offer.target_id),
            conditions=condition.target_state))
        if not condition.application.blocked:
            updates['npc_distractions'] = tuple(row for row in state.npc_distractions
                if row.actor_id != offer.target_id)
    updates['round_state'] = canonical.round_state
    return updates


def project_distract_test(state,updates,actor,skill,test,roll,decline,glorious,*,action=None,hands=(),allow_honour=True):
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_melee_result_models import _test_result, pc_after_test
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_champion_models import npc_champion_after_test
    view = MorrPhysicalView(state,updates)
    injury = (pc_injury_after_hand_use(view,actor,action,hands) if action is not None or hands
        else pc_actor_injury(view,actor))
    if actor in state.source.pc_activation_order:
        test,fate = validate_pc_test_fate(state,actor,skill,test,roll,decline,glorious,allow_honour=allow_honour)
        injury = pc_after_test(state,actor,injury)
        updates['party'] = tuple(replace(row,injury=injury,fate=fate) if row.actor_id == actor else row for row in view.party)
    else:
        if decline is not None or glorious is not None:
            raise ValueError('NPC distraction has no PC Fate')
        _test_result(test,roll)
        if type(injury) is CharacterInjuryState:
            injury = npc_champion_after_test(view,actor,injury)
        _put_injury(state,updates,actor,injury)
    return test


@dataclass(frozen=True, slots=True)
class PcDistractEnded:
    target_id: str
    source_id: str

    @property
    def id(self): return self.source_id+':distract-ended'


def expected_pc_distract_end(state):
    spec = state.source.battlefield
    if (spec is None or not (spec.distract_opportunities or getattr(state,'wyvern_stench_entries',())) or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_miracle_patient_models import miracle_patient_present
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    attached = tuple(row.snapshot.state.actor_id for row in state.companions
        if any(mount.actor_id==row.rider_id and mount.mounted for mount in state.mounts))
    for target in (*pc_active_actor_ids(state),*attached):
        source = active_distract_source(state,target)
        if source is None:
            continue
        actor = source.actor_id
        observer = target
        if type(source) is PcWyvernStenchProof:
            from towr.domain.injury_models import injury_is_defeated
            from towr.domain.pc_actor_models import pc_attached_monstrosity
            present = (pc_attached_monstrosity(state,actor) is not None or miracle_patient_present(state,actor))
            unavailable = not present or injury_is_defeated(pc_actor_injury(state,actor))
            target_mount = next((row for row in state.companions if row.snapshot.state.actor_id==target),None)
            if target in attached and target_mount is not None:
                observer=target_mount.rider_id
        else:
            unavailable = (actor in state.exited_npc_ids or not miracle_patient_present(state,actor)
                or _confirmed_dead(state,actor,pc_actor_injury(state,actor)))
        lost_sight = source.focus_initially_visible and not unavailable and not scene_attack_visibility(
            state,observer,actor,Skill.SHOOTING,check_arcane_sight=False).visible
        if unavailable or lost_sight:
            return PcDistractEnded(target,source.id)
    return None


def project_distract_end(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    _same(proof,expected_pc_distract_end(state),'Distract may end only after its actual focus is lost')
    injury = pc_actor_injury(state,proof.target_id)
    updates = {}
    if not _underlying_distraction(state,proof.target_id,injury):
        _put_injury(state,updates,proof.target_id,replace(injury,
            conditions=injury.conditions.without_condition(Condition.DISTRACTED)))
    return updates


def _underlying_distraction(state, actor, injury):
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.pc_troll_stupidity_models import active_stupidity
    return (active_stupidity(state,actor) or (type(injury) is CharacterInjuryState and has_ongoing_condition(injury,Condition.DISTRACTED))
        or Condition.DISTRACTED in (pc_prayer_ongoing_conditions(state,actor)
            | external_magic_conditions(state,actor))
        or any(row.actor_id == actor for row in state.npc_distractions))


def selected_distract_recovery(state):
    turn = state.round_state.active_turn
    if (turn is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None):
        return None
    if turn.action_slots and (turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_extinguish_models import _enemy_in_zone
    from towr.domain.pc_golden_voice_models import _available_body
    actor = turn.actor_id
    source = active_distract_source(state,actor)
    npc_focus = None if state.source.battlefield is None else next((row for row in state.npc_distractions
        if row.actor_id==actor),None)
    if source is None:
        source=npc_focus
    # This automatic controller regathers attention when it is safe to do so.
    if source is None or not _available_body(state,actor) or _enemy_in_zone(state,actor):
        return None
    if npc_focus is None and _underlying_distraction(state,actor,pc_actor_injury(state,actor)):
        return None
    if npc_focus is not None:
        from towr.domain.pc_condition_recover_models import _recovery_profile_available
        from towr.domain.pc_troll_stupidity_models import active_stupidity
        if active_stupidity(state,actor) or not _recovery_profile_available(state,actor,Skill.WILLPOWER):
            return None
    return source


def build_distract_recovery(state):
    source = selected_distract_recovery(state)
    if source is None:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.recover_models import (RecoverActionExecutionRequest,
        RecoverConditionRemovalChoice, RecoverConditionTarget, RecoverMode, _validate_recover_action)
    turn = state.round_state.active_turn
    actor = turn.actor_id
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    from towr.domain.pc_npc_distraction_models import npc_focus_source_id
    npc_source_id=npc_focus_source_id(source)
    source_id = (npc_source_id if npc_source_id is not None else
        source.id if type(source) is PcWyvernStenchProof else source.offer.id)
    identifier = pc_melee_action_id(state,actor)+':refocus:'+source_id
    conditions = pc_actor_injury(state,actor).conditions
    test = longbeard_recovery_test(state,actor,
        _social_test(state,actor,identifier+':willpower',Skill.WILLPOWER,None,sight_required=False))
    from towr.domain.pc_action_help_models import AssistedAction, apply_action_help
    test = apply_action_help(state,actor,AssistedAction.REFOCUS,Skill.WILLPOWER,test,
        target_id=npc_source_id if npc_source_id is not None else source.id)
    choice = RecoverConditionRemovalChoice(RecoverConditionTarget(actor,conditions,None),
        Condition.DISTRACTED,test,Skill.WILLPOWER,True)
    request = RecoverActionExecutionRequest(identifier,state.round_state,actor,conditions,
        False,len(turn.action_slots),RecoverMode.REMOVE_CONDITION,choice)
    _validate_recover_action(request)
    return request


@dataclass(frozen=True, slots=True)
class PcDistractRecovery:
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self): return self.request.actor_id

    @property
    def id(self): return self.request.id

    @property
    def tests(self):
        return ((self.actor_id,self.result.source_request.choice.test,self.result.resolution.test_result),)


def project_distract_recovery(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.recover_models import _expected_recover_execution
    from towr.rules.recover_resolution import _complete_condition_removal_after_test
    request = build_distract_recovery(state)
    if request is None:
        raise ValueError('Distracted Recover requires its actual source and unused slot')
    _same(proof.request,request,'Distracted Recover requires its actual source and unused slot')
    roll = proof.result.resolution.test_result
    actor = request.actor_id
    updates = {}
    test = project_distract_test(state,updates,actor,Skill.WILLPOWER,request.choice.test,roll,
        proof.decline,proof.glorious,action=CombatActionKind.RECOVER)
    choice = replace(request.choice,test=test)
    result = _expected_recover_execution(replace(request,choice=choice),
        _complete_condition_removal_after_test(choice,roll))
    _same(proof.result,result,'Distracted Recover changed its actual Test or result')
    injury = pc_actor_injury(MorrPhysicalView(state,updates),actor)
    if result.resolution.removed:
        if any(row.actor_id==actor for row in state.npc_distractions):
            updates['npc_distractions']=tuple(row for row in state.npc_distractions if row.actor_id!=actor)
        from towr.domain.pc_cooler_heads_models import _persistent_condition
        from towr.domain.pc_troll_stupidity_models import active_stupidity
        if not (_persistent_condition(state,actor,injury) or active_stupidity(state,actor)):
            _put_injury(state,updates,actor,replace(injury,
                conditions=injury.conditions.without_condition(Condition.DISTRACTED)))
    updates['round_state'] = result.round_state
    return updates


def distraction_body_updates(state, proof):
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof, project_cooler_heads_action
    if type(proof) is PcCoolerHeadsActionProof:
        return tuple(dict.fromkeys((proof.actor_id,*proof.target_ids))),project_cooler_heads_action(state,proof)
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof, project_crystal_ball_study
    if type(proof) is PcCrystalBallProof:
        return (proof.actor_id,),project_crystal_ball_study(state,proof)
    from towr.domain.pc_investigation_models import PcInvestigationProof, project_investigation
    if type(proof) is PcInvestigationProof:
        return (proof.actor_id,),project_investigation(state,proof)
    if type(proof) is PcDistractProof:
        return (proof.actor_id,proof.offer.target_id),project_pc_distract(state,proof)
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof, project_group_distract
    if type(proof) is PcGroupDistractProof:
        return (proof.actor_id, *(effect.target_id for effect in proof.effects)), project_group_distract(state,proof)
    if type(proof) is PcDistractRecovery:
        return (proof.actor_id,),project_distract_recovery(state,proof)
    if type(proof) is PcDistractEnded:
        return (proof.target_id,),project_distract_end(state,proof)
    raise TypeError('expected a native distraction event')


def distract_skill_profile(description, skill, *, definition=None):
    """Read the actual numeric source for one supported Distract Skill."""
    from towr.domain.test_models import TestProfile
    if description is None:
        from towr.domain.pc_book_npc_test_sources import book_distract_profile
        profile = None if definition is None else book_distract_profile(definition,skill)
        if profile is not None:
            return profile
        raise ValueError(f'{skill.value} needs a complete NPC Skill source')
    if callable(getattr(description,'characteristic_for_skill',None)):
        return TestProfile(description.characteristic_for_skill(skill),description.skill_rating(skill))
    if skill in (Skill.ATHLETICS,Skill.BRAWN):
        base = description.agility if skill is Skill.ATHLETICS else description.strength
        rating = getattr(description,skill.value)
        if rating is not None:
            return TestProfile(base,rating)
    else:
        return getattr(description,skill.value+'_profile')
    raise ValueError(f'{skill.value} needs an actual NPC Skill rating')


def validate_distract_profiles(spec, actor_sources, definitions, max_rounds):
    if spec is None:
        return
    for offer in spec.distract_opportunities:
        if offer.round_number > max_rounds:
            raise ValueError('Distract opportunity lies beyond the declared battle rounds')
        if type(offer) is GroupDistractOpportunity:
            if offer.actor_id in actor_sources:
                distract_skill_profile(actor_sources[offer.actor_id],offer.skill,
                    definition=definitions.get(offer.actor_id))
            continue
        for actor, skill in ((offer.actor_id,offer.skill),(offer.target_id,Skill.WILLPOWER)):
            if actor in actor_sources:
                distract_skill_profile(actor_sources[actor],skill,definition=definitions.get(actor))
        from towr.domain.faith_miracle_patient_models import MiraclePatientKind
        reference = offer.target_source
        if reference is not None and reference.kind is MiraclePatientKind.MIRACLE_REINFORCEMENT:
            offers = spec.faith_context.miracle_offers
            arrival = next(row for row in offers if row.id == reference.offer_id)
            source = next(row.npc for row in arrival.reinforcements if row.id == reference.reinforcement_id)
            distract_skill_profile(source,Skill.WILLPOWER)
