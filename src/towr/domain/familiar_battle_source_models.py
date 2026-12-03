"""Explicit Familiar scene facts; no invented body statistics or extra turn."""
from __future__ import annotations

from dataclasses import dataclass,replace
from enum import Enum

from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,FamiliarPresence,_id,validate_familiar_facts
from towr.domain.talent_catalog import FamiliarEffect,TalentId
from towr.domain.talent_models import AcquiredTalent,TalentOwnerFacts,has_talent,validate_acquired_talents


class FamiliarLocationKind(str,Enum):
    BESIDE_OWNER='beside_owner'
    ZONE='zone'
    EXTERNAL='external'


@dataclass(frozen=True,slots=True)
class FamiliarLocation:
    kind:FamiliarLocationKind
    zone_id:str|None=None
    reference_id:str|None=None
    within_long_confirmed:bool|None=None
    several_miles_confirmed:bool=False

    def __post_init__(self):
        if type(self.kind) is not FamiliarLocationKind:raise TypeError('Familiar location requires its exact kind')
        if type(self.several_miles_confirmed) is not bool:raise TypeError('Linked distance requires an exact GM boolean')
        if self.within_long_confirmed is not None and type(self.within_long_confirmed) is not bool:
            raise TypeError('external Familiar Long distance requires an explicit bool or None')
        if self.kind is FamiliarLocationKind.ZONE:
            _id(self.zone_id,'actual Familiar Zone')
            if self.reference_id is not None or self.within_long_confirmed is not None:
                raise ValueError('an actual Familiar Zone uses the real scene geometry')
        elif self.kind is FamiliarLocationKind.EXTERNAL:
            _id(self.reference_id,'external Familiar place')
            if self.zone_id is not None or self.within_long_confirmed is None:
                raise ValueError('external Familiar location retains its explicit place and Long fact')
        elif any(value is not None for value in (self.zone_id,self.reference_id,self.within_long_confirmed)):
            raise ValueError('beside-owner placement is bound to the actual initial owner position')


@dataclass(frozen=True,slots=True)
class FamiliarSensoryFact:
    id:str
    subject_id:str
    seen:bool
    heard:bool

    def __post_init__(self):
        _id(self.id,'Familiar sensory fact');_id(self.subject_id,'Familiar sensory subject')
        if type(self.seen) is not bool or type(self.heard) is not bool:
            raise TypeError('Familiar sight/hearing retain exact GM observations')


@dataclass(frozen=True,slots=True)
class FamiliarBattleSource:
    facts:FamiliarFacts
    location:FamiliarLocation|None
    readable_grimoire_confirmed:bool=False
    grimoire_transfer_reachable_confirmed:bool=False
    speech_confirmed:bool=False
    focus_confirmed:bool=False
    sensory_facts:tuple[FamiliarSensoryFact,...]=()

    def __post_init__(self):
        if type(self.facts) is not FamiliarFacts or replace(self.facts)!=self.facts:
            raise TypeError('Familiar scene retains its exact canonical C3 facts')
        if self.location is not None and (type(self.location) is not FamiliarLocation or replace(self.location)!=self.location):
            raise TypeError('Familiar scene retains its exact physical location or None')
        for value in (self.readable_grimoire_confirmed,self.grimoire_transfer_reachable_confirmed,
                self.speech_confirmed,self.focus_confirmed):
            if type(value) is not bool:raise TypeError('Familiar reading/speech/focus are exact GM booleans')
        if type(self.sensory_facts) is not tuple or any(type(row) is not FamiliarSensoryFact
                or replace(row)!=row for row in self.sensory_facts):
            raise TypeError('Familiar senses retain immutable actual observations')
        if len({row.id for row in self.sensory_facts})!=len(self.sensory_facts):
            raise ValueError('Familiar sensory sources cannot alias an observation')
        if self.facts.alive and self.facts.presence is not FamiliarPresence.HIDDEN and self.location is None:
            raise ValueError('a present or linked Familiar needs its actual physical location')
        if self.focus_confirmed and (not self.facts.alive or self.facts.presence is not FamiliarPresence.LINKED_AWAY):
            raise ValueError('remote Familiar focus requires its actual live linked-away state')
        if self.facts.presence is FamiliarPresence.LINKED_AWAY and (
                self.location is None or not self.location.several_miles_confirmed):
            raise ValueError('Linked departure requires its actual GM-confirmed distance')


def validate_familiar_battle_source(talents:tuple[AcquiredTalent,...],facts:TalentOwnerFacts,
        source:FamiliarBattleSource|None)->FamiliarAccess|None:
    validate_acquired_talents(talents,facts)
    acquired=has_talent(talents,TalentId.FAMILIAR)
    if source is None:
        if acquired:raise TypeError('acquired Familiar requires its explicit current FamiliarBattleSource')
        return None
    if type(source) is not FamiliarBattleSource or replace(source)!=source:
        raise TypeError('Familiar requires its complete exact current scene source')
    access=FamiliarAccess(talents)
    validate_familiar_facts(access,source.facts)
    if source.focus_confirmed and FamiliarEffect.LINKED not in access.effects:
        raise ValueError('remote focus requires the actual Linked choice')
    return access
