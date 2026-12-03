"""The real failed ordinary Athletics price inside a Portal manoeuvre."""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_water_manoeuvre_models import WaterRunExtensionAthleticsSource

from towr.domain.charge_models import ChargeMovementRequest
from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.portal_run_extension_models import PortalRunExtensionAthleticsSource
from towr.domain.test_models import TestResult


@dataclass(frozen=True,slots=True)
class MorrPortalAthletics:
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    source:ChargeMovementRequest|PortalRunExtensionAthleticsSource|WaterRunExtensionAthleticsSource
    test:TestResult
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        _injury(self.previous_state)
        from towr.domain.talent_test_source import validate_completed_talent_test
        from towr.domain.pc_water_manoeuvre_models import WaterRunExtensionAthleticsSource
        if type(self.source) not in (ChargeMovementRequest,PortalRunExtensionAthleticsSource,WaterRunExtensionAthleticsSource) or not _same(self.source,replace(self.source)):
            raise TypeError('Portal Athletics retains its exact ordinary prepared phase source')
        actor=self.source.actor_id
        if actor!=self.target_id or self.source.athletics_test is None:
            raise ValueError('Portal Athletics cannot borrow another actor or a deterministic phase')
        validate_completed_talent_test(self.source.athletics_test,self.test)
        if self.test.succeeded:raise ValueError('only the actual failed Athletics applies its Staggered price')
        previous=self.source.actor_conditions.conditions
        actual=self.previous_state.conditions.conditions
        if previous-actual or actual-previous-frozenset((Condition.CRITICALLY_INJURED,)):
            raise ValueError('Portal Athletics changed its actual preceding Conditions')
        object.__setattr__(self,'state',replace(self.previous_state,
            conditions=self.previous_state.conditions.with_condition(Condition.STAGGERED)))

    @property
    def source_id(self):return self.source.id+':portal-athletics-stagger'
