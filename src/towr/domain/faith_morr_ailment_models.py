"""Literal ailment symptom changes under a real Morr protection ledger.

These receipts change Conditions only. A transferred symptom is neither a
new disease nor a Wound, and its actual Dawn never restores missing anatomy.
"""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_ailment_prayer_models import (
    FaithAilmentHistory,BitterCarthasisResult,ailment_conditions_after,
)
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState


@dataclass(frozen=True,slots=True)
class MorrAilmentConditions:
    battle_id:str
    history:FaithAilmentHistory
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    independent_conditions:frozenset[Condition]
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if type(self.battle_id) is not str or not self.battle_id.strip():raise TypeError('ailment change retains its actual battle')
        if type(self.history) is not FaithAilmentHistory or not _same(self.history,replace(self.history)) or not self.history.events:
            raise TypeError('ailment change retains its complete actual chronological symptom history')
        _injury(self.previous_state)
        prior=FaithAilmentHistory(self.history.initial,self.history.events[:-1])
        old=next((row for row in prior.current if row.actor_id==self.target_id),None)
        new=next((row for row in self.history.current if row.actor_id==self.target_id),None)
        if old is None or new is None:raise ValueError('ailment change cannot borrow an unrelated body')
        event=self.history.events[-1]
        if type(event) is BitterCarthasisResult:
            if (self.battle_id!=event.source.activation.battle_id
                    or self.target_id not in (event.patient.actor_id,event.priest.actor_id)):
                raise ValueError('ailment change requires its actual paid cure or symptom transfer target')
        elif type(event) is not FaithHealingBoundary or event.moment is not FaithHealingMoment.DAWN:
            raise ValueError('only an actual Dawn expires transferred symptoms')
        conditions=ailment_conditions_after(old,new,self.previous_state.conditions,self.independent_conditions)
        if (type(event) is BitterCarthasisResult and self.target_id==event.priest.actor_id
                and event.complication.occurs and any(Condition.STAGGERED in row.ailment.conditions
                    for row in event.after_priest.transferred[len(event.priest.transferred):])):
            # C45: the newly transferred physical Staggered source has one
            # real K1 application next. Existing Staggered remains in place
            # so that owner must charge its real repeated-condition price.
            conditions=conditions.replacing((conditions.conditions-frozenset((Condition.STAGGERED,)))
                |(self.previous_state.conditions.conditions&frozenset((Condition.STAGGERED,))))
        if type(event) is FaithHealingBoundary:
            # A completed Dawn removes its expired cause; it does not add
            # Conditions to a corpse or invent a new illness application.
            conditions=self.previous_state.conditions.replacing(self.previous_state.conditions.conditions & conditions.conditions)
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))

    @property
    def source_id(self):
        event=self.history.events[-1]
        identity=event.source.activation.instance_id if type(event) is BitterCarthasisResult else event.id
        return identity+':ailments:'+self.target_id


@dataclass(frozen=True,slots=True)
class MorrAilmentRetention:
    battle_id:str
    history:FaithAilmentHistory
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    observation_id:str
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if any(type(value) is not str or not value.strip() for value in (self.battle_id,self.target_id,self.observation_id)):
            raise TypeError('ailment retention retains exact battle, actor and actual observation IDs')
        if type(self.history) is not FaithAilmentHistory or not _same(self.history,replace(self.history)):
            raise TypeError('ailment retention retains its actual symptom sources')
        _injury(self.previous_state)
        current=next((row for row in self.history.current if row.actor_id==self.target_id),None)
        if current is None or not current.conditions-self.previous_state.conditions.conditions:
            raise ValueError('ailment retention needs an actual ongoing missing symptom cause')
        object.__setattr__(self,'state',replace(self.previous_state,
            conditions=self.previous_state.conditions.replacing(self.previous_state.conditions.conditions|current.conditions)))

    @property
    def source_id(self):return self.observation_id+':ailment-retention:'+self.target_id
