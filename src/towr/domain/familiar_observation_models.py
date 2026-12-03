"""Explicit observations of a living Familiar, without an invented turn or speed."""
from dataclasses import dataclass,field,replace

from towr.domain.familiar_battle_source_models import FamiliarBattleSource
from towr.domain.familiar_models import FamiliarAccess,FamiliarPresence,_id,validate_familiar_facts
from towr.domain.talent_catalog import FamiliarEffect
from towr.domain.faith_prayer_test_models import _same


@dataclass(frozen=True,slots=True)
class FamiliarObservationRequest:
    id:str
    owner_id:str
    gm_confirmation_id:str
    access:FamiliarAccess
    previous:FamiliarBattleSource
    observed:FamiliarBattleSource
    flight_required:bool=False

    def __post_init__(self):
        for value in (self.id,self.owner_id,self.gm_confirmation_id):_id(value,'Familiar observation')
        for source in (self.previous,self.observed):
            if type(source) is not FamiliarBattleSource or not _same(source,replace(source)):
                raise TypeError('Familiar observation retains complete canonical scene facts')
            validate_familiar_facts(self.access,source.facts)
        before=self.previous.facts;after=self.observed.facts
        if before.id!=after.id or before.gm_confirmation_id!=after.gm_confirmation_id:
            raise ValueError('an observation cannot replace the actual Familiar or its acquisition source')
        if not before.alive or not after.alive:
            raise ValueError('life changes require actual destruction or a paid resummoning Endeavour')
        if type(self.flight_required) is not bool:raise TypeError('Familiar flight is an exact GM requirement')
        if self.flight_required and FamiliarEffect.FLIGHT not in self.access.effects:
            raise ValueError('this actual Familiar movement requires Flight')
        if after.holding_grimoire_id!=before.holding_grimoire_id and not (
                after.presence is FamiliarPresence.HIDDEN and after.holding_grimoire_id is None):
            raise ValueError('an observation cannot give away or conjure a physical grimoire')
        if self.observed.focus_confirmed and FamiliarEffect.LINKED not in self.access.effects:
            raise ValueError('seeing through a Familiar requires actual Linked')


@dataclass(frozen=True,slots=True)
class FamiliarObservationResult:
    source:FamiliarObservationRequest
    state:FamiliarBattleSource=field(init=False)

    def __post_init__(self):
        if type(self.source) is not FamiliarObservationRequest or not _same(self.source,replace(self.source)):
            raise TypeError('Familiar observation result retains its exact complete request')
        object.__setattr__(self,'state',self.source.observed)

    @property
    def id(self):return self.source.id
    @property
    def owner_id(self):return self.source.owner_id
    @property
    def previous(self):return self.source.previous.facts

