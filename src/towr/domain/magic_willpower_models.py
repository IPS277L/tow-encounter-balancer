"""Recorded PG74 magical Willpower Tests, independent of actor role or actions.

This receipt registers Rule-of-Nine dice only. The native owner must authorize
the ability, spend its action/reaction, apply this receipt once and finish any
triggered Miscast before continuing. No Casting/dispelling progress is invented.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.magic_models import (WizardMagicState,MiscastPoolIncreaseRequest,
    MiscastPoolIncreaseSourceKind,MiscastPoolResolutionRequest,MiscastPoolResolutionResult)
from towr.domain.test_models import TestRequest,TestResult


DISPEL_SCROLL_RULE_ID = "RULE-MAGIC-ITEM-006:dispel-scroll"


class MagicWillpowerPurpose(str,Enum):
    COUNTERCASTING='countercasting'
    DISPELLING='dispelling'
    MAINTAINING='maintaining'


@dataclass(frozen=True,slots=True)
class MagicWillpowerTestRequest:
    id:str
    actor_id:str
    purpose:MagicWillpowerPurpose
    test:TestRequest
    state:WizardMagicState
    wizard_level:int
    rule_id:str='RULE-TALENT-002:dispeller'
    dispel_scroll:bool=field(default=False,kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id,self.rule_id)):
            raise TypeError('magical Willpower needs exact nonempty source identifiers')
        if type(self.purpose) is not MagicWillpowerPurpose:
            raise TypeError('only countercasting, dispelling and maintaining receive this Rule of Nine')
        if type(self.test) is not TestRequest or type(self.state) is not WizardMagicState:
            raise TypeError('magical Willpower needs its actual prepared Test and magic state')
        replace(self.test);replace(self.state)
        # A lawful Creation-Free Dispeller need not own Wizard (PG73).
        # Level zero has no safe capacity; one actual nine triggers a Miscast.
        if type(self.wizard_level) is not int or not 0<=self.wizard_level<=4:
            raise ValueError('Wizard Level must be an exact integer from zero to four')
        if type(self.dispel_scroll) is not bool:
            raise TypeError('Dispel Scroll use requires its exact boolean receipt')
        if self.dispel_scroll and self.wizard_level == 0:
            raise ValueError('Dispel Scroll requires an actual Wizard Level')
        if not self.dispel_scroll and any(modifier.rule_id == DISPEL_SCROLL_RULE_ID
                for modifier in self.test.quality_modifiers):
            raise ValueError('Dispel Scroll quality requires its actual use receipt')
        if self.state.miscast_dice>self.wizard_level:
            raise ValueError('an already triggered Miscast must be finished before another Test')
        if any(lock.value==9 or lock.rule_id=='RULE-MAGIC-003:rule-of-nine' for lock in self.test.reroll_locks):
            raise ValueError('magical Willpower owns its Rule-of-Nine reroll lock')


def guarded_magic_willpower_test(request:MagicWillpowerTestRequest)->TestRequest:
    if type(request) is not MagicWillpowerTestRequest:
        raise TypeError('magical Willpower preparation requires its exact typed source')
    replace(request)
    from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
    return replace(request.test,reroll_locks=(*request.test.reroll_locks,rule_of_nine_reroll_lock()))


@dataclass(frozen=True,slots=True)
class MagicWillpowerTestResult:
    source:MagicWillpowerTestRequest
    test:TestResult
    miscast_dice_added:int=field(init=False)
    increase:MiscastPoolIncreaseRequest|None=field(init=False)
    pool_resolution:MiscastPoolResolutionResult|None=field(init=False)

    def __post_init__(self):
        if type(self.source) is not MagicWillpowerTestRequest or type(self.test) is not TestResult:
            raise TypeError('magical Willpower completion requires its full source and actual final Test')
        from towr.domain.talent_test_source import validate_completed_talent_test
        from towr.domain.honour_bound_models import validate_honour_bound_test_source
        guarded=guarded_magic_willpower_test(self.source)
        validate_completed_talent_test(guarded,self.test)
        validate_honour_bound_test_source(guarded,self.test,actor_id=self.source.actor_id)
        replace(self.test)
        nines=self.test.trace.final_values.count(9)
        increase=pool=None
        if nines:
            increase=MiscastPoolIncreaseRequest(self.source.id+':rule-of-nine',self.source.actor_id,nines,
                MiscastPoolIncreaseSourceKind.TEST,self.source.test.id,self.source.rule_id)
            from towr.rules.miscast_pool_resolution import resolve_miscast_pool_increase
            pool=resolve_miscast_pool_increase(MiscastPoolResolutionRequest(
                self.source.id+':miscast-pool',increase,self.source.state,self.source.wizard_level))
        object.__setattr__(self,'miscast_dice_added',nines)
        object.__setattr__(self,'increase',increase)
        object.__setattr__(self,'pool_resolution',pool)

    @property
    def state(self):
        return self.source.state if self.pool_resolution is None else self.pool_resolution.state

    @property
    def roll_request(self):
        return None if self.pool_resolution is None else self.pool_resolution.roll_request

    @property
    def applied_rule_ids(self):
        return tuple(dict.fromkeys((self.source.rule_id,*((DISPEL_SCROLL_RULE_ID,) if self.source.dispel_scroll else ()),
            *self.test.trace.applied_rule_ids,
            *((self.pool_resolution.applied_rule_ids) if self.pool_resolution is not None else ()))))
