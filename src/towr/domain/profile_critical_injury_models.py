"""PG1.4 V123: the same Critical Endurance consequence on a profile body."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.injury_models import ProfileInjuryState,ProfileCriticalDeathCause
from towr.domain.test_models import TestRequest,TestResult

if TYPE_CHECKING:
    from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission


@dataclass(frozen=True,slots=True)
class ProfileCriticalInjuryTestRequest:
    id:str
    actor_id:str
    state:ProfileInjuryState
    endurance_test:TestRequest
    living_profile_harm:MorrProfileHarmPermission|None=field(default=None,kw_only=True)

    def __post_init__(self):
        from towr.domain.wound_expiry_models import _readmit_children
        for value in (self.id,self.actor_id):
            if type(value) is not str or not value.strip():raise TypeError('Critical Test retains exact source identifiers')
        if type(self.state) is not ProfileInjuryState or type(self.state.conditions) is not ConditionState:
            raise TypeError('profile Critical Test retains its actual profile body')
        if type(self.state.conditions.conditions) is not frozenset:
            raise TypeError('profile Critical Test retains exact immutable Conditions')
        _readmit_children(self.state)
        if type(self.endurance_test) is not TestRequest:
            raise TypeError('profile Critical Test retains its actual prepared Endurance Test')
        _readmit_children(self.endurance_test)
        if not self.state.conditions.has(Condition.CRITICALLY_INJURED):
            raise ValueError('only an actually Critically Injured profile makes this Test')
        if self.living_profile_harm is not None:
            from towr.domain.morr_profile_harm_models import validate_living_profile_harm
            validate_living_profile_harm(self.living_profile_harm,target_id=self.actor_id,
                state=self.state,source_id=self.id)
        if self.state.defeated and self.living_profile_harm is None:
            raise ValueError('a defeated profile requires an actual living mortality source')


def profile_critical_injury_state_after_test(request,test):
    from towr.domain.talent_bash_attack_models import _completed_test
    if type(request) is not ProfileCriticalInjuryTestRequest:
        raise TypeError('profile Critical result requires its exact source request')
    replace(request)
    _completed_test(request.endurance_test,test)
    if test.honour_bound is not None:
        from towr.domain.honour_bound_models import validate_honour_bound_test_source
        validate_honour_bound_test_source(request.endurance_test,test,actor_id=request.actor_id)
    if test.succeeded:return request.state
    if request.state.conditions.has(Condition.DEFENCELESS):
        return replace(request.state,defeated=True,defeat_cause=ProfileCriticalDeathCause(
            request.id,request.actor_id,request.endurance_test.id))
    return replace(request.state,conditions=request.state.conditions.with_condition(Condition.DEFENCELESS))


@dataclass(frozen=True,slots=True)
class ProfileCriticalInjuryTestResult:
    source_request:ProfileCriticalInjuryTestRequest
    test:TestResult
    state:ProfileInjuryState=field(init=False)

    def __post_init__(self):
        object.__setattr__(self,'state',profile_critical_injury_state_after_test(self.source_request,self.test))

    @property
    def fatal(self):
        return (not self.test.succeeded and self.source_request.state.conditions.has(Condition.DEFENCELESS))
