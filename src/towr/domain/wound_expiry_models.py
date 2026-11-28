"""Explicit Wound-condition expiry at a real ordinary turn end.

The combat owner binds each timed source to its actual Wound application and
deadline. This component neither invents that application nor closes a turn;
its receipt retains the canonical completed turn and the entire current bank.
"""
from dataclasses import dataclass,field,fields,is_dataclass,replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.injury_models import (
    CharacterInjuryState,WoundRecord,WoundConditionEffect,WoundRestrictionEffect,WoundEffectDuration,
)
from towr.domain.turn_models import CombatTurnEndRequest,CombatTurnEndResult
from towr.rules.turn_resolution import end_combat_turn


def _exact(actual,expected):
    if type(actual) is not type(expected):
        raise TypeError('Wound expiry changed a canonical source value type')
    if is_dataclass(expected):
        for item in fields(expected):_exact(getattr(actual,item.name),getattr(expected,item.name))
    elif isinstance(expected,tuple):
        for left,right in zip(actual,expected):_exact(left,right)
    elif isinstance(expected,frozenset):
        if {(type(value),value) for value in actual}!={(type(value),value) for value in expected}:
            raise TypeError('Wound expiry changed a canonical source set value type')


def _readmit_children(value,seen=None):
    """Recheck copied source children, not only equal derived snapshots."""
    seen=set() if seen is None else seen
    if id(value) in seen:return
    seen.add(id(value))
    if is_dataclass(value):
        if replace(value)!=value:
            raise ValueError('Wound expiry changed a canonical cached source child')
        for item in fields(value):_readmit_children(getattr(value,item.name),seen)
    elif type(value) in (tuple,frozenset):
        for child in value:_readmit_children(child,seen)


@dataclass(frozen=True,slots=True)
class TimedWoundCondition:
    effect:WoundConditionEffect
    source_id:str
    deadline_round:int

    def __post_init__(self):
        if (type(self.effect) is not WoundConditionEffect
                or self.effect.duration is not WoundEffectDuration.END_OF_NEXT_TURN
                or type(self.effect.condition) is not Condition
                or self.effect.condition not in (Condition.DRAINED,Condition.BLINDED)):
            raise ValueError('Wound expiry supports its bound Drained/Blinded effect only')
        if (type(self.source_id) is not str or not self.source_id.strip()
                or type(self.deadline_round) is not int or self.deadline_round<1):
            raise ValueError('Wound expiry requires its exact source and deadline')
        if replace(self.effect)!=self.effect or type(self.effect.wound_sequence) is not int:
            raise ValueError('Wound expiry retains its complete canonical Wound effect')


def expired_wound_body(injury,expired,independent_conditions):
    """Shared body projection; the caller authenticates timing and provenance."""
    effects=tuple(effect for effect in injury.active_wound_effects if effect not in expired)
    conditions=injury.conditions
    for effect in expired:
        if (not any(type(other) is WoundConditionEffect and other.condition is effect.condition for other in effects)
                and effect.condition not in independent_conditions):
            conditions=conditions.without_condition(effect.condition)
    return replace(injury,active_wound_effects=effects,conditions=conditions)


@dataclass(frozen=True,slots=True)
class WoundEffectExpiryRequest:
    id:str
    target_id:str
    injury:CharacterInjuryState
    timed_sources:tuple[TimedWoundCondition,...]
    closing_turn:CombatTurnEndRequest
    turn_end:CombatTurnEndResult
    independent_conditions:frozenset[Condition]=field(default=frozenset(),kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.id,self.target_id)):
            raise TypeError('Wound expiry requires exact source and target identifiers')
        if type(self.injury) is not CharacterInjuryState or replace(self.injury)!=self.injury:
            raise TypeError('Wound expiry retains its actual complete Character injury')
        if (type(self.injury.dead) is not bool or type(self.injury.wounds) is not tuple
                or type(self.injury.active_wound_effects) is not tuple
                or type(self.injury.conditions) is not ConditionState
                or type(self.injury.conditions.conditions) is not frozenset):
            raise TypeError('Wound expiry retains canonical body scalar and collection types')
        if (any(type(row) is not WoundRecord for row in self.injury.wounds)
                or any(type(row) not in (WoundConditionEffect,WoundRestrictionEffect)
                    for row in self.injury.active_wound_effects)):
            raise TypeError('Wound expiry retains exact typed Wounds and effects')
        _readmit_children(self.injury)
        if type(self.closing_turn) is not CombatTurnEndRequest or type(self.turn_end) is not CombatTurnEndResult:
            raise TypeError('Wound expiry requires its actual ordinary closing turn request and result')
        replace(self.closing_turn)
        _readmit_children(self.closing_turn)
        _readmit_children(self.turn_end)
        if self.closing_turn.actor_id!=self.target_id:
            raise ValueError('Wound effects expire at their actual owner turn, not another actor turn')
        if self.id!=self.closing_turn.id+':wound-expiry':
            raise ValueError('Wound expiry cannot rename its actual closing-turn identity')
        expected=end_combat_turn(self.closing_turn)
        if self.turn_end!=expected:
            raise ValueError('Wound expiry changed its actual paid closing turn')
        _exact(self.turn_end,expected)
        if type(self.closing_turn.state.round_number) is not int:
            raise TypeError('Wound expiry round must remain an exact integer')
        for slot in self.closing_turn.state.active_turn.action_slots:
            if type(slot.index) is not int or type(slot.executed) is not bool:
                raise TypeError('Wound expiry retains exact paid slot indices and execution flags')
        if type(self.timed_sources) is not tuple or any(type(row) is not TimedWoundCondition for row in self.timed_sources):
            raise TypeError('Wound expiry retains its complete immutable timed source bank')
        effects=[]
        for row in self.timed_sources:
            if replace(row)!=row:raise ValueError('Wound expiry changed a cached timed source')
            if row.effect not in self.injury.active_wound_effects:
                raise ValueError('Wound expiry source must refer to an actual current effect')
            if row.effect in effects:raise ValueError('Wound expiry cannot repeat an effect source')
            effects.append(row.effect)
            if row.deadline_round<self.closing_turn.state.round_number:
                raise ValueError('Wound expiry cannot skip a past actual deadline')
        if (type(self.independent_conditions) is not frozenset
                or any(type(value) is not Condition for value in self.independent_conditions)):
            raise TypeError('Wound expiry retains exact independent Condition sources')


@dataclass(frozen=True,slots=True)
class WoundEffectExpiryResult:
    source:WoundEffectExpiryRequest
    state:CharacterInjuryState=field(init=False)
    expired_sources:tuple[TimedWoundCondition,...]=field(init=False)
    remaining_sources:tuple[TimedWoundCondition,...]=field(init=False)

    def __post_init__(self):
        if type(self.source) is not WoundEffectExpiryRequest or replace(self.source)!=self.source:
            raise TypeError('Wound expiry result retains its complete canonical source')
        due=tuple(row for row in self.source.timed_sources if row.deadline_round==self.source.closing_turn.state.round_number)
        object.__setattr__(self,'expired_sources',due)
        object.__setattr__(self,'remaining_sources',tuple(row for row in self.source.timed_sources if row not in due))
        object.__setattr__(self,'state',expired_wound_body(self.source.injury,
            tuple(row.effect for row in due),self.source.independent_conditions))


def resolve_wound_effect_expiry(request:WoundEffectExpiryRequest)->WoundEffectExpiryResult:
    return WoundEffectExpiryResult(request)
