"""Actual Familiar destruction, without a new Wound or invented creature HP."""
from __future__ import annotations

from dataclasses import dataclass,field,replace

from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,_id,validate_familiar_facts
from towr.domain.injury_models import ProfileWoundRequest
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,FixedCharacterWoundLifecycleRequest


@dataclass(frozen=True,slots=True)
class FamiliarGmDestruction:
    id:str
    gm_confirmation_id:str
    cause_reference_id:str

    def __post_init__(self):
        for value,label in ((self.id,'Familiar destruction event'),(self.gm_confirmation_id,'GM destruction'),
                (self.cause_reference_id,'actual destruction cause')):_id(value,label)


@dataclass(frozen=True,slots=True)
class FamiliarDestructionRequest:
    id:str
    owner_id:str
    access:FamiliarAccess
    previous:FamiliarFacts
    gm_event:FamiliarGmDestruction|None=None
    wound:CharacterWoundLifecycleRollRequest|FixedCharacterWoundLifecycleRequest|ProfileWoundRequest|None=None

    def __post_init__(self):
        _id(self.id,'Familiar destruction');_id(self.owner_id,'Familiar owner')
        validate_familiar_facts(self.access,self.previous)
        if not self.previous.alive:raise ValueError('an already destroyed Familiar cannot die again')
        if (self.gm_event is None)==(self.wound is None):
            raise ValueError('Familiar destruction retains exactly one actual GM or Wound source')
        if self.gm_event is not None:
            if type(self.gm_event) is not FamiliarGmDestruction or replace(self.gm_event)!=self.gm_event:
                raise TypeError('Familiar destruction needs its exact GM event')
            if self.gm_event.gm_confirmation_id!=self.previous.gm_confirmation_id:
                raise ValueError('Familiar destruction cannot borrow another GM source')
        else:
            from towr.domain.talent_catalog import FamiliarEffect
            from towr.domain.familiar_models import FamiliarPresence
            if (FamiliarEffect.COMBATANT not in self.access.effects
                    or self.previous.presence is not FamiliarPresence.MANIFESTED
                    or not self.previous.participation_confirmed):
                raise ValueError('Wound substitution requires the actual participating Combatant')
            allowed=(CharacterWoundLifecycleRollRequest,FixedCharacterWoundLifecycleRequest,ProfileWoundRequest)
            if type(self.wound) not in allowed:raise TypeError('Combatant replaces an actual typed Wound request')
            from towr.domain.wound_expiry_models import _readmit_children
            _readmit_children(self.wound)
            if self.wound.target_id!=self.owner_id:
                raise ValueError('Combatant replaces only its actual owner\'s Wound')


@dataclass(frozen=True,slots=True)
class FamiliarDestructionResult:
    source:FamiliarDestructionRequest
    state:FamiliarFacts=field(init=False)

    def __post_init__(self):
        if type(self.source) is not FamiliarDestructionRequest or replace(self.source)!=self.source:
            raise TypeError('Familiar destruction retains its full exact actual source')
        object.__setattr__(self,'state',replace(self.source.previous,alive=False,nearby_confirmed=False,
            participation_confirmed=False,holding_grimoire_id=None))

    @property
    def id(self):return self.source.id
    @property
    def owner_id(self):return self.source.owner_id
    @property
    def access(self):return self.source.access
    @property
    def previous(self):return self.source.previous
