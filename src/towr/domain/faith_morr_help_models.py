"""Actual post-Help Allies in Arms removal, preserving the protected body."""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.talent_allies_in_arms_models import AlliesInArmsApplication
from towr.domain.faith_prayer_test_models import _same


@dataclass(frozen=True,slots=True)
class MorrAlliesInArms:
    application:AlliesInArmsApplication
    previous_state:CharacterInjuryState|ProfileInjuryState
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if type(self.application) is not AlliesInArmsApplication or not _same(self.application,replace(self.application)):
            raise TypeError('Morr Help retains the exact completed Allies in Arms application')
        _injury(self.previous_state)
        # A Help Test may already have caused Critical injury. The removal
        # retains those consequences and cannot replace any other Condition.
        if not self.previous_state.conditions.has(Condition.STAGGERED):
            raise ValueError('Morr Help requires its actual still-Staggered target')
        previous=self.application.previous.conditions
        current=self.previous_state.conditions.conditions
        if previous-current or current-previous-frozenset((Condition.CRITICALLY_INJURED,)):
            raise ValueError('Morr Help changed its actual post-Test Condition source')
        object.__setattr__(self,'state',replace(self.previous_state,
            conditions=self.previous_state.conditions.without_condition(Condition.STAGGERED)))

    @property
    def target_id(self):return self.application.target_id
    @property
    def source_id(self):return self.application.execution.request_id+':allies-in-arms'
