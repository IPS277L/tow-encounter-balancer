"""Familiar acquisition and explicit C3 facts, PG1.4 III75.

Entitlement is separate from a particular battle. These descriptors never
invent a creature statblock, action, proximity or Wizard acquisition.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.talent_catalog import FamiliarEffect,TalentId
from towr.domain.talent_models import AcquiredTalent,talent_purchases


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True,slots=True)
class FamiliarAccess:
    talents:tuple[AcquiredTalent,...]
    effects:tuple[FamiliarEffect,...]=field(init=False)

    def __post_init__(self):
        count=talent_purchases(self.talents,TalentId.FAMILIAR)
        acquisition=next((row for row in self.talents if row.id is TalentId.FAMILIAR),None)
        effects=() if acquisition is None else tuple(row.choice.effect for row in acquisition.acquisitions)
        if len(effects)!=count:
            raise ValueError('Familiar effects retain every distinct actual acquisition')
        object.__setattr__(self,'effects',effects)


class FamiliarPresence(str,Enum):
    MANIFESTED='manifested'
    LINKED_AWAY='linked_away'
    HIDDEN='hidden'


@dataclass(frozen=True,slots=True)
class FamiliarFacts:
    id:str
    gm_confirmation_id:str
    alive:bool
    presence:FamiliarPresence
    nearby_confirmed:bool
    participation_confirmed:bool
    holding_grimoire_id:str|None=None

    def __post_init__(self):
        _id(self.id,'Familiar');_id(self.gm_confirmation_id,'Familiar GM facts')
        if type(self.presence) is not FamiliarPresence:
            raise TypeError('Familiar presence requires its exact typed mode')
        for value in (self.alive,self.nearby_confirmed,self.participation_confirmed):
            if type(value) is not bool:
                raise TypeError('Familiar life/proximity/participation require exact GM booleans')
        if self.holding_grimoire_id is not None:_id(self.holding_grimoire_id,'actual held grimoire')
        if not self.alive and (self.nearby_confirmed or self.participation_confirmed or self.holding_grimoire_id is not None):
            raise ValueError('a destroyed Familiar cannot participate, interpose or hold an item')
        if self.presence is not FamiliarPresence.MANIFESTED and (self.nearby_confirmed or self.participation_confirmed):
            raise ValueError('an away/hidden Familiar cannot claim nearby physical participation')
        if self.presence is FamiliarPresence.HIDDEN and self.holding_grimoire_id is not None:
            raise ValueError('Skulker leaves the physical grimoire at its preceding location')


def validate_familiar_facts(access:FamiliarAccess,facts:FamiliarFacts)->None:
    if type(access) is not FamiliarAccess or type(facts) is not FamiliarFacts:
        raise TypeError('Familiar facts retain their exact acquisition and GM source')
    if access!=replace(access) or facts!=replace(facts):
        raise ValueError('Familiar source changed its canonical acquisition or facts')
    if not access.effects:
        raise ValueError('Familiar facts require an actual Familiar acquisition')
    if facts.presence is FamiliarPresence.LINKED_AWAY and FamiliarEffect.LINKED not in access.effects:
        raise ValueError('linked-away presence requires the actual Linked choice')
    if facts.presence is FamiliarPresence.HIDDEN and FamiliarEffect.SKULKER not in access.effects:
        raise ValueError('hidden presence requires the actual Skulker choice')
    if facts.holding_grimoire_id is not None and FamiliarEffect.BOOKREST not in access.effects:
        raise ValueError('Familiar grimoire holding requires the actual Bookrest choice')


def familiar_resilience_bonus(access:FamiliarAccess,facts:FamiliarFacts)->int:
    validate_familiar_facts(access,facts)
    return int(facts.alive and facts.presence is FamiliarPresence.MANIFESTED
        and facts.nearby_confirmed and FamiliarEffect.ARMOURED in access.effects)


def familiar_outnumbering_weight(access:FamiliarAccess,facts:FamiliarFacts)->int:
    """Weight of an otherwise eligible owner; no extra Familiar roster actor."""
    validate_familiar_facts(access,facts)
    return 2 if (facts.alive and facts.presence is FamiliarPresence.MANIFESTED
        and facts.participation_confirmed and FamiliarEffect.COMBATANT in access.effects) else 1
