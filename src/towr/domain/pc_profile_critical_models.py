"""Actual profile Endurance at its end phase, with no PC body or Fate proxy."""
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.profile_critical_injury_models import ProfileCriticalInjuryTestRequest,ProfileCriticalInjuryTestResult
from towr.domain.test_models import TestRequest,Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True,slots=True)
class PcProfileCriticalProof:
    test_request:TestRequest
    result:ProfileCriticalInjuryTestResult

    @property
    def fate_decline(self):return None
    @property
    def glorious(self):return None


def pc_profile_critical_due(state,actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    injury=pc_actor_injury(state,actor)
    if type(injury) is not ProfileInjuryState or not injury.conditions.has(Condition.CRITICALLY_INJURED):return False
    ledger=next((row for row in state.morr_protections if row.target_id==actor),None)
    return not ledger.dead if ledger is not None else not injury.defeated


def pc_critical_kept_alive(state,actor):
    """Keep only this actual deferred Critical death in the physical turn bank."""
    ledger=next((row for row in state.morr_protections if row.target_id==actor),None)
    if ledger is None or ledger.dead:return False
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import ProfileCriticalDeathCause
    injury=pc_actor_injury(state,actor)
    if type(injury) is not ProfileInjuryState or type(injury.defeat_cause) is not ProfileCriticalDeathCause:return False
    from towr.domain.faith_prayer_test_models import _same
    if not _same(ledger.state,injury) or not injury.conditions.has(Condition.DEFENCELESS):
        raise ValueError('living Critical turn bank lost its actual protected Defenceless body')
    return True


def pc_critical_end_required(state):
    """An actually ready own end phase precedes terminal classification."""
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import CharacterInjuryState
    turn=state.round_state.active_turn
    if turn is None:return False
    injury=pc_actor_injury(state,turn.actor_id)
    if type(injury) is CharacterInjuryState:
        due=not injury.dead and injury.conditions.has(Condition.CRITICALLY_INJURED)
    else:due=pc_profile_critical_due(state,turn.actor_id)
    if not due:return False
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    return _end_phase_ready(state)


def pc_profile_critical_request(state,*,actor_id=None,source_id=None):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_prayer_action_models import _pc_prayer_test_request
    turn=state.round_state.active_turn
    if turn is None:raise ValueError('profile Critical Test requires its actual active end phase')
    actor=turn.actor_id if actor_id is None else actor_id
    injury=pc_actor_injury(state,actor)
    if type(injury) is not ProfileInjuryState:
        raise TypeError('profile Critical Test cannot replace a Character/Champion source')
    source_id=pc_melee_action_id(state,actor)+':critical' if source_id is None else source_id
    test=_pc_prayer_test_request(state,actor,source_id+':endurance',Skill.ENDURANCE).test
    living=None
    if injury.defeated:
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        ledger=next((row for row in state.morr_protections if row.target_id==actor),None)
        if ledger is None:raise ValueError('defeated Critical actor needs its actual living protection')
        living=MorrProfileHarmPermission(ledger,source_id)
    return ProfileCriticalInjuryTestRequest(source_id,actor,injury,test,living_profile_harm=living)


def project_pc_profile_critical(state,critical):
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    injury=pc_actor_injury(state,state.round_state.active_turn.actor_id)
    if not pc_profile_critical_due(state,state.round_state.active_turn.actor_id):
        if critical is not None:raise ValueError('healthy profile end phase cannot invent a Critical Test')
        return injury
    if type(critical) is not PcProfileCriticalProof or type(critical.result) is not ProfileCriticalInjuryTestResult:
        raise TypeError('Critical profile end phase retains its actual completed Endurance Test')
    source=pc_profile_critical_request(state)
    if not _same(critical.test_request,source.endurance_test) or not _same(critical.result.source_request,source):
        raise ValueError('profile Critical Test changed its complete current source')
    if not _same(critical.result,replace(critical.result)):
        raise ValueError('profile Critical result changed its canonical consequence')
    return critical.result.state


def expected_mounted_profile_critical(state):
    """C14 gives an attached body its periodic phase on the rider's turn."""
    turn=state.round_state.active_turn
    if turn is None:return None
    rider=turn.actor_id
    if not any(row.actor_id==rider and row.mounted for row in state.mounts):return None
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    if not _end_phase_ready(state):return None
    candidates=[]
    for row in state.companions:
        actor=row.snapshot.state.actor_id
        if row.rider_id!=rider or not pc_profile_critical_due(state,actor):continue
        event=f'{state.source.id}:r{state.round_state.round_number}:{actor}:mounted-critical'
        if any(type(proof) is PcMountedProfileCriticalProof and proof.id==event for proof in state.history):continue
        candidates.append((actor,event))
    if not candidates:return None
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
    from towr.domain.pc_water_rescue_models import expected_pc_water_rescue
    if (expected_pc_water_hazard(state) is not None or water_hazard_completion(state) is not None
            or expected_pc_water_rescue(state) is not None):return None
    from towr.domain.pc_weapon_area_models import expected_ablaze_hazard
    if expected_ablaze_hazard(state) is not None:return None
    actor,event=candidates[0]
    return pc_profile_critical_request(state,actor_id=actor,source_id=event)


@dataclass(frozen=True,slots=True)
class PcMountedProfileCriticalProof:
    source:'PcMeleeState'
    request:ProfileCriticalInjuryTestRequest
    result:ProfileCriticalInjuryTestResult

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.faith_prayer_test_models import _same
        if type(self.source) is not PcMeleeState:
            raise TypeError('mounted Critical phase retains its exact actual rider-turn source')
        expected=expected_mounted_profile_critical(self.source)
        if expected is None or not _same(self.request,expected):
            raise ValueError('mounted Critical phase changed its actual living body, clock or Test')
        if (type(self.result) is not ProfileCriticalInjuryTestResult
                or not _same(self.result.source_request,self.request) or not _same(self.result,replace(self.result))):
            raise ValueError('mounted Critical phase changed its actual completed result')

    @property
    def id(self):return self.request.id


def project_mounted_profile_critical(state,proof):
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_actor_models import pc_actor_npc_update
    if type(proof) is not PcMountedProfileCriticalProof:return None
    if not _same(proof.source,state) or not _same(proof,replace(proof)):
        raise ValueError('mounted Critical continuation lost its complete native before source')
    return pc_actor_npc_update(state,proof.request.actor_id,injury=proof.result.state)


def profile_critical_death_receipt(history,actor,cause):
    """One actual recorded own-turn Test owns a direct profile death cause."""
    from towr.domain.pc_melee_result_models import PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.injury_models import ProfileCriticalDeathCause
    from towr.domain.faith_prayer_test_models import _same
    if type(cause) is not ProfileCriticalDeathCause:raise TypeError('profile Critical death needs its exact cause')
    replace(cause)
    rows=tuple((row,row.result) if type(row) is PcMountedProfileCriticalProof else (row,row.critical.result)
        for row in history if (type(row) is PcMountedProfileCriticalProof and row.id==cause.source_id)
        or (type(row) in (PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBeastTurnEndProof,PcCompanionWaitProof)
        and type(row.critical) is PcProfileCriticalProof and row.critical.result.source_request.id==cause.source_id))
    if len(rows)!=1:raise ValueError('Critical death requires exactly one actual own-turn Test')
    proof,result=rows[0]
    test=proof.request.endurance_test if type(proof) is PcMountedProfileCriticalProof else proof.critical.test_request
    completed_actor=proof.request.actor_id if type(proof) is PcMountedProfileCriticalProof else proof.result.completed_turn.actor_id
    if (type(result) is not ProfileCriticalInjuryTestResult or not _same(result,replace(result))
            or not result.fatal or result.source_request.actor_id!=actor or cause.target_id!=actor
            or not _same(result.state.defeat_cause,cause)
            or not _same(test,result.source_request.endurance_test) or completed_actor!=actor):
        raise ValueError('Critical death changed its actual actor, completed Test or direct cause')
    return result
