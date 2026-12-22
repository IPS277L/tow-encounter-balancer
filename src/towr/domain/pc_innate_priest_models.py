"""Printed Sigmarite priest abilities, GM1.1 VII125."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.pc_npc_psychology_models import actor_npc_support
from towr.domain.skill_improvise_models import (
    SkillImproviseActionExecutionRequest, SkillImproviseActionExecutionResult, SkillImproviseApproach,
)
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

SIGMAR_FAVOUR_RULE_ID = 'BOOK-GM-GUIDE:1.1:p125:priest-of-sigmar:favour'
INNATE_BEACON_RULE_ID = 'BOOK-GM-GUIDE:1.1:p125:priest-of-sigmar:beacon'
INNATE_BEACON_DECLARATION = CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.SKILL,improvise_approach_id=INNATE_BEACON_RULE_ID)


def _quiet_own_turn(state):
    turn = state.round_state.active_turn
    return (turn is not None and not state.pending and state.pending_wound is None
        and state.magic_pending is None and state.casting_window is None
        and state.ongoing_dispel_window is None and not state.interceptions)


def _removable(state,actor,condition):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _ongoing
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    injury=pc_actor_injury(state,actor)
    return (injury.conditions.has(condition) and condition not in _ongoing(state,actor,injury)
        and condition not in pc_ailment_conditions(state,actor))


def _remove(injury,condition):
    from towr.domain.injury_models import CharacterInjuryState,WoundConditionEffect,WoundEffectDuration
    changes={'conditions':injury.conditions.without_condition(condition)}
    if type(injury) is CharacterInjuryState:
        changes['active_wound_effects']=tuple(row for row in injury.active_wound_effects if not (
            type(row) is WoundConditionEffect and row.condition is condition and row.duration is WoundEffectDuration.UNTIL_REMOVED))
    return replace(injury,**changes)


@dataclass(frozen=True,slots=True)
class PcInnateSigmarProof:
    id: str
    actor_id: str
    previous_injury: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState

    @property
    def applied_rule_ids(self): return (SIGMAR_FAVOUR_RULE_ID,)


def expected_innate_sigmar(state):
    if not _quiet_own_turn(state):return None
    actor=state.round_state.active_turn.actor_id
    source=actor_npc_support(state,actor)
    if source is None or not source.sigmars_favour:return None
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_sigmar_favour_models import PcSigmarRecoveryProof
    if not _available_body(state,actor) or not _removable(state,actor,Condition.STAGGERED):
        return None
    if any(type(proof:=pc_melee_proof_event(row)) in (PcInnateSigmarProof,PcSigmarRecoveryProof)
            and proof.actor_id==actor for row in state.history):
        return None
    injury=pc_actor_injury(state,actor)
    return PcInnateSigmarProof(state.source.id+':innate-sigmar:'+actor,actor,injury,_remove(injury,Condition.STAGGERED))


def project_innate_sigmar(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_drowned_prayer_models import _put_injury
    _same(proof,expected_innate_sigmar(state),'Sigmar Favour changed its actual once-per-battle recovery')
    updates={}
    _put_injury(state,updates,proof.actor_id,proof.injury)
    return updates


def selected_innate_beacon(state,*,paid=False):
    if not _quiet_own_turn(state):return None
    turn=state.round_state.active_turn
    actor=turn.actor_id
    source=actor_npc_support(state,actor)
    if source is None or not source.beacon_of_righteous_virtue:return None
    from towr.domain.pc_golden_voice_models import _available_body
    if not _available_body(state,actor):return None
    if paid:
        if not turn.action_slots or turn.action_slots[-1].closed or turn.action_slots[-1].declaration!=INNATE_BEACON_DECLARATION:
            return None
    elif turn.action_slots:return None
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_side,pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    targets=(actor,*(target for target in pc_active_actor_ids(state,pc_actor_side(state,actor)) if target!=actor
        and (state.battlefield is None or battlefield_range(state.battlefield,pc_spatial_actor_id(state,actor),
            pc_spatial_actor_id(state,target)) in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT))))
    return targets if any(_removable(state,target,condition) for target in targets
        for condition in (Condition.BROKEN,Condition.STAGGERED)) else None


@dataclass(frozen=True,slots=True)
class PcInnateBeaconProof:
    actor_id: str
    execution: SkillImproviseActionExecutionResult
    targets: tuple[str,...]
    broken_removed: tuple[str,...]
    staggered_removed: tuple[str,...]

    @property
    def id(self):return self.execution.request_id
    @property
    def applied_rule_ids(self):return (INNATE_BEACON_RULE_ID,*self.execution.applied_rule_ids)
    @property
    def tests(self):return ((self.actor_id,self.execution.source_request.test,self.execution.test_result),)


def _beacon_preparation(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    targets=selected_innate_beacon(state,paid=True)
    if targets is None:raise ValueError('Beacon requires its actual paid action')
    actor=state.round_state.active_turn.actor_id
    updates={}
    broken=tuple(target for target in targets if _removable(state,target,Condition.BROKEN))
    for target in broken:
        _put_injury(state,updates,target,_remove(pc_actor_injury(MorrPhysicalView(state,updates),target),Condition.BROKEN))
    view=MorrPhysicalView(state,updates)
    identifier=pc_melee_action_id(state,actor)+':innate-beacon'
    test=actor_willpower_test(view,actor,identifier+':willpower')
    if any(_removable(view,target,Condition.STAGGERED) for target in targets):
        test=longbeard_recovery_test(view,actor,test)
    request=SkillImproviseActionExecutionRequest(identifier,state.round_state,actor,pc_actor_injury(state,actor).conditions,
        len(state.round_state.active_turn.action_slots),SkillImproviseApproach(INNATE_BEACON_RULE_ID,Skill.WILLPOWER),test)
    return targets,broken,request,updates


def _complete_beacon(state,targets,broken,request,updates,test):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.skill_improvise_resolution import complete_skill_improvise,prepare_skill_improvise
    view=MorrPhysicalView(state,updates)
    project_distract_test(view,updates,request.actor_id,Skill.WILLPOWER,request.test,test,None,None,
        action=CombatActionKind.IMPROVISE)
    execution=complete_skill_improvise(request,test,prepare_skill_improvise(request))
    staggered=tuple(target for target in targets if _removable(MorrPhysicalView(state,updates),target,Condition.STAGGERED))[:test.effective_successes]
    for target in staggered:
        _put_injury(state,updates,target,_remove(pc_actor_injury(MorrPhysicalView(state,updates),target),Condition.STAGGERED))
    updates['round_state']=execution.round_state
    return PcInnateBeaconProof(request.actor_id,execution,targets,broken,staggered),updates


def resolve_innate_beacon(state,rng,decisions):
    from towr.rules.test_resolution import resolve_test
    targets,broken,request,updates=_beacon_preparation(state)
    return _complete_beacon(state,targets,broken,request,updates,resolve_test(request.test,rng,decisions=decisions))[0]


def project_innate_beacon(state,proof):
    from towr.domain._pc_projection_common import _same
    expected,updates=_complete_beacon(state,*_beacon_preparation(state),proof.execution.test_result)
    _same(proof,expected,'Beacon changed its actual paid Test or allied recoveries')
    return updates
