"""One recorded Miscast Table die replacement, PG1.4 III75/VIII157.

This evidence does not authorise a reroll. The battle owner must bind it to
its actual live Chaos Sink source and the one unconsumed table-roll window.
It never rerolls Casting nines or changes the Miscast Pool.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace

from towr.domain.faith_prayer_test_models import _same
from towr.domain.magic_models import MiscastRollRequest,MiscastRollResult


class _RecordedD10:
    def __init__(self,values):
        if type(values) is not tuple or any(type(value) is not int or not 1<=value<=10 for value in values):
            raise TypeError('recorded Miscast values require an exact tuple of d10 integers')
        self.values=values;self.position=0

    def randint(self,low,high):
        if (low,high)!=(1,10) or self.position>=len(self.values):
            raise ValueError('recorded Miscast dice do not match the actual table roll')
        value=self.values[self.position];self.position+=1
        return value


def canonical_miscast_roll(request:MiscastRollRequest,original:MiscastRollResult)->MiscastRollResult:
    if type(request) is not MiscastRollRequest or type(original) is not MiscastRollResult:
        raise TypeError('Miscast reroll retains its exact table request and original result')
    if not _same(request,replace(request)):
        raise ValueError('Miscast reroll changed its actual table request')
    from towr.domain.magic_models import WizardMagicState
    if type(original.state) is not WizardMagicState or not _same(original.state,replace(original.state)):
        raise ValueError('Miscast reroll changed its actual magic-state source')
    from towr.rules.miscast_resolution import resolve_miscast_roll
    dice=_RecordedD10(original.roll_values)
    expected=resolve_miscast_roll(request,original.state,dice)
    if dice.position!=len(dice.values) or not _same(original,expected):
        raise ValueError('Miscast reroll changed the complete original table roll')
    return expected


@dataclass(frozen=True,slots=True)
class FamiliarMiscastReroll:
    request:MiscastRollRequest
    original:MiscastRollResult
    die_index:int
    replacement:int
    result:MiscastRollResult=field(init=False)

    def __post_init__(self):
        canonical_miscast_roll(self.request,self.original)
        if type(self.die_index) is not int or not 0<=self.die_index<len(self.original.roll_values):
            raise ValueError('Chaos Sink chooses one actual table die, including a real bonus die')
        if type(self.replacement) is not int or not 1<=self.replacement<=10:
            raise TypeError('Chaos Sink retains one exact replacement d10')
        values=tuple(self.replacement if index==self.die_index else value
            for index,value in enumerate(self.original.roll_values))
        from towr.rules.miscast_resolution import resolve_miscast_roll
        result=resolve_miscast_roll(self.request,self.original.state,_RecordedD10(values))
        object.__setattr__(self,'result',result)

    @property
    def source_id(self):return self.request.resolution_id
