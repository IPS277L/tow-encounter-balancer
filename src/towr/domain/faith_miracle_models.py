"""Concrete GM permissions, PG1.4 VII139/149 and accepted ADR-0141 C33.

These are encounter inputs, never a prepared future result or a script of
turns. Invocation proves current availability and pays the lifetime ledger.
Prayer prices, tests and durations are not borrowed by a Miracle.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.talent_models import DeityId

if TYPE_CHECKING:
    from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery
    from towr.domain.faith_miracle_revival_models import MorrMiracleReturn
    from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementSpec


MIRACLE_RULE_ID='RULE-FAITH-001:gm-miracle'


class MiracleCost(str,Enum):
    ACTION='action'
    FREE='free'


class MiracleTiming(str,Enum):
    OWN_TURN='own_turn'


def miracle_id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True,slots=True)
class FaithMiracleOffer:
    id:str
    gm_confirmation_id:str
    deity:DeityId
    timing:MiracleTiming
    cost:MiracleCost
    recoveries:tuple[ShallyaMiracleRecovery,...]
    actor_ids:tuple[str,...]=()
    returns:tuple[MorrMiracleReturn,...]=field(default=(),kw_only=True)
    reinforcements:tuple[MiracleReinforcementSpec,...]=field(default=(),kw_only=True)

    def __post_init__(self):
        from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery
        from towr.domain.faith_miracle_revival_models import MorrMiracleReturn
        from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementSpec
        miracle_id(self.id,'Miracle offer')
        miracle_id(self.gm_confirmation_id,'Miracle GM confirmation')
        if type(self.deity) is not DeityId or type(self.timing) is not MiracleTiming or type(self.cost) is not MiracleCost:
            raise TypeError('Miracle retains exact deity, GM timing and price')
        if type(self.actor_ids) is not tuple or len(set(self.actor_ids))!=len(self.actor_ids):
            raise TypeError('Miracle allowed actors require distinct immutable identifiers')
        for actor in self.actor_ids:miracle_id(actor,'Miracle allowed actor')
        if (any(type(rows) is not tuple for rows in (self.recoveries,self.returns,self.reinforcements))
                or not (self.recoveries or self.returns or self.reinforcements)):
            raise TypeError('Miracle needs its concrete immutable outcomes')
        ids={self.id};targets=set()
        for effect in self.recoveries:
            if type(effect) is not ShallyaMiracleRecovery or replace(effect)!=effect:
                raise TypeError('Miracle needs its full canonical typed recovery, not an arbitrary command')
            recipient=effect.patient_source if effect.patient_source is not None else effect.target_id
            if effect.id in ids or recipient in targets:
                raise ValueError('Miracle cannot alias outcomes or heal a target twice in one invocation')
            ids.add(effect.id);targets.add(recipient)
        for effect in self.returns:
            if type(effect) is not MorrMiracleReturn or replace(effect)!=effect:
                raise TypeError('Miracle needs its exact canonical returned-body outcome')
            if effect.id in ids or effect.target_id in targets:
                raise ValueError('Miracle cannot alias outcomes or return one target twice')
            ids.add(effect.id);targets.add(effect.target_id)
        if self.recoveries and self.deity is not DeityId.SHALLYA:
            raise ValueError('Shallya recovery requires its own deity; other Miracle outcomes have separate owners')
        if self.returns and self.deity is not DeityId.MORR:
            raise ValueError('returning a fallen hero requires its actual Morr Miracle scope')
        for effect in self.reinforcements:
            if type(effect) is not MiracleReinforcementSpec or replace(effect)!=effect:
                raise TypeError('Miracle reinforcement retains its complete concrete NPC and arrival source')
            if effect.id in ids:raise ValueError('Miracle reinforcement cannot alias another declared outcome')
            ids.add(effect.id)

    def validate_actors(self,actual:tuple[str,...]):
        if replace(self)!=self:raise ValueError('Miracle offer changed its canonical GM source')
        for effect in self.recoveries:
            if effect.patient_source is not None:effect.patient_source.validate_actors(actual)
        if any(actor not in actual for actor in (*self.actor_ids,
                *(effect.target_id for effect in self.recoveries if effect.patient_source is None),
                *(effect.target_id for effect in self.returns))):
            raise ValueError('Miracle offer references an actor outside the actual encounter')
        if any(actor not in actual for effect in self.reinforcements for actor in effect.arrival.close_actor_ids):
            raise ValueError('Miracle arrival Close references an actor outside its initial encounter')
