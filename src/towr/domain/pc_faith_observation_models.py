"""Explicit native GM judgements/consciousness and voluntary Morr release.

These receipts record new input at one actual history prefix. They do not
classify an attack as a breach or infer awareness from a Condition flag.
"""
from dataclasses import dataclass,replace

from towr.domain.faith_observance_models import FaithObservanceEvent
from towr.domain.faith_scene_models import FaithConsciousnessFact


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


def _prefix(value):
    if type(value) is not int or value<0:
        raise TypeError('Faith observation requires an exact nonnegative history prefix count')


@dataclass(frozen=True,slots=True)
class PcFaithGmJudgementProof:
    event:FaithObservanceEvent
    after_step_count:int

    def __post_init__(self):
        if type(self.event) is not FaithObservanceEvent or replace(self.event)!=self.event:
            raise TypeError('native GM judgement requires its complete exact Faith event')
        _id(self.event.gm_confirmation_id,'Faith judgement GM confirmation')
        _prefix(self.after_step_count)

    @property
    def id(self):return self.event.event_id


@dataclass(frozen=True,slots=True)
class PcFaithGmConsciousnessProof:
    fact:FaithConsciousnessFact
    gm_confirmation_id:str
    after_step_count:int

    def __post_init__(self):
        if type(self.fact) is not FaithConsciousnessFact or replace(self.fact)!=self.fact:
            raise TypeError('native consciousness observation requires its complete exact GM fact')
        _id(self.gm_confirmation_id,'consciousness GM confirmation')
        _prefix(self.after_step_count)

    @property
    def id(self):return self.fact.id


@dataclass(frozen=True,slots=True)
class PcMorrReleaseProof:
    id:str
    actor_id:str
    instance_id:str
    after_step_count:int

    def __post_init__(self):
        for field in ('id','actor_id','instance_id'):_id(getattr(self,field),'Morr release '+field)
        _prefix(self.after_step_count)
