"""Concrete GM exposure events, PG1.4 III77/V107/115–116, accepted C66.

An event confirms a real exposure. It grants no free drink action and supplies
no universal dose, disease probability, poison duration or environmental label.
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
from towr.domain.faith_miracle_patient_models import MiraclePatientSource
from towr.domain.iron_gut_models import IngestionKind
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.test_models import Skill,TestResult


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('an exposure retains its exact nonempty source identifier')


class ToxinExposurePhase(str, Enum):
    BEFORE_TURN = 'before_turn'
    AFTER_TURN = 'after_turn'


def validate_toxin_exposures(values):
    if type(values) is not tuple or any(type(row) is not ToxinExposure for row in values):
        raise TypeError('exposures retain their exact immutable complete source bank')
    for row in values:
        if replace(row)!=row:raise ValueError('an exposure changed its canonical actual source')
    if len({row.id for row in values})!=len(values):
        raise ValueError('one exposure source cannot repeat under the same identity')


def validate_scene_ailment_sources(context,toxin_exposures):
    """Bind declared treatment IDs without pretending future symptoms exist."""
    validate_toxin_exposures(toxin_exposures)
    if context is None:return
    from towr.domain.faith_scene_models import FaithSceneContext
    if type(context) is not FaithSceneContext:
        raise TypeError('treatment permissions retain their actual complete GM context')
    for treatment in context.ailment_treatments:
        initial=next((row for row in context.ailments if row.actor_id==treatment.target_id),None)
        available=set() if initial is None else {row.id for row in initial.ailments}
        available.update(row.acquired_ailment.id for row in toxin_exposures
            if row.target_id==treatment.target_id and row.acquired_ailment is not None)
        if not set(treatment.available_ailment_ids)<=available:
            raise ValueError('treatment needs actual initial or explicitly scheduled patient ailment sources')


@dataclass(frozen=True, slots=True)
class ToxinExposure:
    id: str
    gm_confirmation_id: str
    round_number: int
    phase: ToxinExposurePhase
    anchor_actor_id: str
    target_id: str | None
    kind: IngestionKind
    avoidance_skill: Skill
    rating: int
    failure_causes_wound: bool
    failure_conditions: tuple[Condition, ...] = ()
    target_source: MiraclePatientSource | None = field(default=None, kw_only=True)
    acquired_ailment: FaithAilment | None = field(default=None, kw_only=True)
    profile_defeat_disposition: NpcDefeatDisposition | None = field(default=None, kw_only=True)
    environmental: bool = field(default=False, kw_only=True)

    @property
    def patient_source(self):
        return self.target_source

    @property
    def all_failure_conditions(self):
        symptoms=() if self.acquired_ailment is None else tuple(sorted(self.acquired_ailment.conditions,key=lambda row:row.value))
        return tuple(dict.fromkeys((*self.failure_conditions,*symptoms)))

    @property
    def has_physical_hazard(self):
        return self.failure_causes_wound or bool(self.all_failure_conditions)

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.anchor_actor_id):_id(value)
        if type(self.round_number) is not int or self.round_number<1:
            raise TypeError('an exposure belongs to an exact positive round')
        if type(self.phase) is not ToxinExposurePhase or type(self.kind) is not IngestionKind:
            raise TypeError('an exposure retains its exact timing and actual category')
        if type(self.avoidance_skill) is not Skill:
            raise TypeError('an exposure retains the GM actual resistance Skill')
        if type(self.rating) is not int or self.rating<1:
            raise TypeError('an exposure retains its exact positive Hazard rating')
        if type(self.failure_causes_wound) is not bool or type(self.environmental) is not bool:
            raise TypeError('exposure consequences and environmental classification are explicit GM facts')
        if (type(self.failure_conditions) is not tuple
                or any(type(row) is not Condition for row in self.failure_conditions)
                or len(set(self.failure_conditions))!=len(self.failure_conditions)):
            raise TypeError('exposure Conditions are immutable distinct typed facts')
        if (self.target_id is None)==(self.target_source is None):
            raise ValueError('an exposure targets a concrete participant or one typed actual-body reference')
        if self.target_id is not None:_id(self.target_id)
        elif type(self.target_source) is not MiraclePatientSource:
            raise TypeError('an exposure cannot guess an arriving body identifier')
        else:replace(self.target_source)
        if self.profile_defeat_disposition is not None and type(self.profile_defeat_disposition) is not NpcDefeatDisposition:
            raise TypeError('an exposure keeps its own explicit profile defeat outcome')
        if self.acquired_ailment is not None:
            if type(self.acquired_ailment) is not FaithAilment:
                raise TypeError('new symptoms retain their full actual ailment source')
            replace(self.acquired_ailment)
            disease=self.kind in (IngestionKind.FOOD_WATER_ILLNESS,IngestionKind.OTHER_ILLNESS)
            if (self.acquired_ailment.kind is FaithAilmentKind.DISEASE)!=disease:
                raise ValueError('the acquired disease or poison must match the exposure category')
        if not self.has_physical_hazard and self.acquired_ailment is None:
            raise ValueError('an exposure needs its actual failed resistance consequence or acquired ailment')


@dataclass(frozen=True,slots=True)
class IngestionResistanceResult:
    """An actual resistance Test for acquisition without a physical Hazard."""
    id:str
    exposure:ToxinExposure
    test:TestResult
    avoided:bool=field(init=False)
    successes:int=field(init=False)
    rating:int=field(init=False)
    shortfall:int=field(init=False)

    def __post_init__(self):
        _id(self.id)
        if type(self.exposure) is not ToxinExposure or type(self.test) is not TestResult:
            raise TypeError('resistance retains its complete actual exposure and recorded Test')
        replace(self.exposure);replace(self.test)
        if self.exposure.has_physical_hazard or self.exposure.acquired_ailment is None:
            raise ValueError('physical consequences belong to their actual Hazard owner')
        if self.test.trace.request_id!=self.id+':'+self.exposure.avoidance_skill.value:
            raise ValueError('resistance cannot borrow another actual exposure Test')
        successes=self.test.effective_successes;rating=self.exposure.rating
        for name,value in dict(avoided=successes>=rating,successes=successes,rating=rating,
                shortfall=max(0,rating-successes)).items():object.__setattr__(self,name,value)


@dataclass(frozen=True, slots=True)
class AilmentExposureResult:
    """One actual new acquisition, distinct from a cure or transferred symptom."""
    id: str
    battle_id: str
    exposure_id: str
    previous: FaithAilmentState
    ailment: FaithAilment
    current: FaithAilmentState = field(init=False)

    def __post_init__(self):
        for value in (self.id,self.battle_id,self.exposure_id):_id(value)
        if type(self.previous) is not FaithAilmentState or type(self.ailment) is not FaithAilment:
            raise TypeError('new acquisition retains complete previous symptoms and actual new source')
        replace(self.previous);replace(self.ailment)
        if any(row.id==self.ailment.id for row in self.previous.ailments):
            raise ValueError('new poison or disease instances need distinct actual GM identities')
        object.__setattr__(self,'current',replace(self.previous,ailments=(*self.previous.ailments,self.ailment)))
