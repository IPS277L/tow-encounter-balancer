"""Finite C56 GM patient references; no body or healing is created here."""
from dataclasses import dataclass,replace
from enum import Enum


class MiraclePatientKind(str,Enum):
    MOUNT_COMPANION='mount_companion'
    PRAYER_SUMMON='prayer_summon'
    MIRACLE_REINFORCEMENT='miracle_reinforcement'


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Miracle patient source requires an exact nonempty source identifier')


@dataclass(frozen=True,slots=True)
class MiraclePatientSource:
    kind:MiraclePatientKind
    same_side_only:bool
    owner_id:str|None=None
    offer_id:str|None=None
    reinforcement_id:str|None=None

    def __post_init__(self):
        if type(self.kind) is not MiraclePatientKind or type(self.same_side_only) is not bool:
            raise TypeError('Miracle patient source requires its exact kind and explicit side permission')
        if self.owner_id is not None:_id(self.owner_id)
        if self.kind is MiraclePatientKind.MIRACLE_REINFORCEMENT:
            _id(self.offer_id);_id(self.reinforcement_id)
        elif self.offer_id is not None or self.reinforcement_id is not None:
            raise ValueError('only a Miracle reinforcement patient references an arrival offer and spec')

    def validate_actors(self,actual):
        if replace(self)!=self:raise ValueError('Miracle patient source changed its canonical fields')
        if self.owner_id is not None and self.owner_id not in actual:
            raise ValueError('Miracle patient owner must be an actual initial participant')

    def validate_offers(self,offers):
        if self.kind is MiraclePatientKind.MIRACLE_REINFORCEMENT:
            offer=next((row for row in offers if row.id==self.offer_id),None)
            if offer is None or not any(row.id==self.reinforcement_id for row in offer.reinforcements):
                raise ValueError('Miracle patient requires its actual declared reinforcement offer and spec')
