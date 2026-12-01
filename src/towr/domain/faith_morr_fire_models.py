"""Actual alternate Recover removes fire without healing a protected body."""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.recover_models import RecoverActionExecutionResult,RecoverMode,_expected_recover_execution
from towr.domain.faith_prayer_test_models import _same


@dataclass(frozen=True,slots=True)
class MorrFireRecovery:
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    recover:RecoverActionExecutionResult
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        from towr.domain.recover_models import RecoverConditionRemovalChoice,RecoverConditionRemovalResult
        from towr.rules.recover_resolution import _complete_condition_removal_after_test
        from towr.domain.pc_heavy_wound_models import has_ongoing_condition
        from towr.domain.test_models import Skill
        _injury(self.previous_state)
        if type(self.recover) is not RecoverActionExecutionResult or not _same(self.recover,replace(self.recover)):
            raise TypeError('Morr fire recovery retains its actual completed Recover')
        request=self.recover.source_request
        if (request.mode is not RecoverMode.REMOVE_CONDITION or request.actor_id!=self.target_id
                or type(request.choice) is not RecoverConditionRemovalChoice
                or request.choice.condition is not Condition.ABLAZE
                or request.choice.test_skill is not Skill.ATHLETICS
                or not request.choice.underlying_cause_allows_removal
                or request.choice.target.entity_id!=self.target_id
                or request.actor_conditions!=self.previous_state.conditions):
            raise ValueError('Morr fire recovery requires its own actual alternate Recover and burning body')
        result=self.recover.resolution
        if type(result) is not RecoverConditionRemovalResult:
            raise TypeError('Morr fire recovery retains its real condition-removal Test')
        expected=_complete_condition_removal_after_test(request.choice,result.test_result)
        if not _same(self.recover,_expected_recover_execution(request,expected)):
            raise ValueError('Morr fire recovery changed its actual result or action price')
        if (type(self.previous_state) is CharacterInjuryState
                and has_ongoing_condition(self.previous_state,Condition.ABLAZE)):
            raise ValueError('Morr fire recovery cannot remove an independent ongoing Wound fire')
        object.__setattr__(self,'state',replace(self.previous_state,conditions=result.conditions))

    @property
    def source_id(self):return self.recover.request_id+':morr-fire-recovery'
