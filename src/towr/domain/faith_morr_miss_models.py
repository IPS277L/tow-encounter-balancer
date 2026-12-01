"""Actual Close MISS Staggered from the same completed physical Attack."""
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.action_execution_models import AttackActionExecutionRequest,AttackActionExecutionResult
from towr.domain.attack_models import AttackOutcome,MissConsequence
from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.resolution_models import AttackerStaggerRequest
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeRequest,PcImmediateStrikeExecutionResult


@dataclass(frozen=True,slots=True)
class MorrMissStagger:
    request:'AttackActionExecutionRequest|PcImmediateStrikeRequest'
    execution:'AttackActionExecutionResult|PcImmediateStrikeExecutionResult'
    previous_state:CharacterInjuryState|ProfileInjuryState
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        from towr.domain.faith_morr_attack_conditions_models import _wound_source
        from towr.rules.attack_action_execution import _complete_attack_action
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeRequest,PcImmediateStrikeExecutionResult
        ordinary=type(self.request) is AttackActionExecutionRequest and type(self.execution) is AttackActionExecutionResult
        immediate=type(self.request) is PcImmediateStrikeRequest and type(self.execution) is PcImmediateStrikeExecutionResult
        if not (ordinary or immediate):
            raise TypeError('Morr MISS retains the actual completed Attack and its source')
        _injury(self.previous_state)
        kernel=self.request.kernel_request;result=self.execution.resolution
        _wound_source(kernel,result)
        expected=(_complete_attack_action(self.request,result) if ordinary
            else PcImmediateStrikeExecutionResult(self.request,result))
        if not _same(self.execution,expected):
            raise ValueError('Morr MISS changed its actual action or full resolution')
        if (result.attack.outcome is not AttackOutcome.MISS
                or result.attack.miss_consequence is not MissConsequence.STAGGER_ATTACKER
                or AttackerStaggerRequest(kernel.attack.id) not in result.follow_ups
                or self.previous_state.conditions.has(Condition.STAGGERED)):
            raise ValueError('Morr MISS requires the actual outstanding first Staggered consequence')
        object.__setattr__(self,'state',replace(self.previous_state,
            conditions=self.previous_state.conditions.with_condition(Condition.STAGGERED)))

    @property
    def target_id(self):return self.request.actor_id
    @property
    def source_id(self):return self.request.id+':morr-miss-stagger'
