"""Actual Catastrophic Death evidence, PG1.4 VIII159, without a Morr ruling.

This witness replays the existing Miscast roll and catastrophic resolver. It
does not prevent destruction, preserve contact, apply protection or prove the
native Casting/pool prefix. In particular it is not an executable C37 choice.
"""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,WoundRecord,WoundConditionEffect,WoundRestrictionEffect,
)
from towr.domain.magic_models import (
    MiscastRollRequest,MiscastRollResult,MiscastTableEntry,MiscastTableEntryId,
    MiscastTableEffectRequest,WizardMagicState,
)
from towr.domain.miscast_effect_models import (
    MiscastEffectTarget,MiscastCatastrophicDeathRequest,MiscastCatastrophicDeathResult,
)
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.rules.miscast_resolution import resolve_miscast_roll
from towr.rules.miscast_effect_resolution import resolve_catastrophic_death


def _canonical(value,cls,label):
    if type(value) is not cls:raise TypeError(label+' requires its exact actual typed source')
    if replace(value)!=value:raise ValueError(label+' differs from its canonical source')


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty identifier')


def _body(body):
    if type(body) not in (CharacterInjuryState,ProfileInjuryState):
        raise TypeError('catastrophic evidence retains its actual Character/Profile injury state')
    _canonical(body.conditions,ConditionState,'catastrophic Conditions')
    if type(body.conditions.conditions) is not frozenset or any(type(c) is not Condition for c in body.conditions.conditions):
        raise TypeError('catastrophic Conditions remain an immutable typed set')
    if type(body) is CharacterInjuryState:
        if type(body.wounds) is not tuple or type(body.active_wound_effects) is not tuple:
            raise TypeError('catastrophic Character retains immutable Wound/effect banks')
        for wound in body.wounds:_canonical(wound,WoundRecord,'catastrophic Wound record')
        for effect in body.active_wound_effects:
            if type(effect) not in (WoundConditionEffect,WoundRestrictionEffect):
                raise TypeError('catastrophic Character retains its actual typed Wound effects')
            if replace(effect)!=effect:raise ValueError('catastrophic Wound effect changed its source')
        if type(body.dead) is not bool:raise TypeError('catastrophic Character mortality flag requires an exact bool')
    elif (type(body.wounds) is not int or type(body.wound_limit) is not int
            or type(body.defeated) is not bool):
        raise TypeError('catastrophic Profile retains exact Wound counters and defeat state')
    if replace(body)!=body:raise ValueError('catastrophic injury differs from its actual source')


class _RecordedDice:
    def __init__(self,values):self.values=values;self.index=0
    def randint(self,low,high):
        if (low,high)!=(1,10) or self.index>=len(self.values):
            raise ValueError('catastrophic replay cannot invent a die beyond the actual Miscast trace')
        value=self.values[self.index];self.index+=1
        return value


@dataclass(frozen=True,slots=True)
class MorrCatastrophicMiscast:
    roll_request:MiscastRollRequest
    roll:MiscastRollResult
    effect_request:MiscastCatastrophicDeathRequest
    result:MiscastCatastrophicDeathResult

    def __post_init__(self):
        _canonical(self.roll_request,MiscastRollRequest,'catastrophic Miscast roll request')
        request=self.roll_request
        for name in ('resolution_id','source_resolution_id','target_id','rule_id'):_id(getattr(request,name),name)
        if type(request.pool_dice_count) is not int or type(request.bonus_dice) is not int:
            raise TypeError('catastrophic Miscast retains exact actual dice counts')
        if request.rule_id!='RULE-MAGIC-004:miscast-pool':
            raise ValueError('catastrophic evidence requires the existing canonical Miscast rule')
        _canonical(self.roll,MiscastRollResult,'catastrophic Miscast roll result')
        roll=self.roll
        for name in ('request_id','target_id'):_id(getattr(roll,name),name)
        if (type(roll.roll_values) is not tuple or any(type(value) is not int or not 1<=value<=10 for value in roll.roll_values)
                or len(roll.roll_values)!=request.dice_count or type(roll.total) is not int):
            raise TypeError('catastrophic evidence retains the exact actual d10 trace and total')
        if type(roll.applied_rule_ids) is not tuple:
            raise TypeError('catastrophic Miscast retains immutable applied rules')
        _canonical(roll.entry,MiscastTableEntry,'catastrophic table entry')
        if type(roll.entry.id) is not MiscastTableEntryId or roll.entry.id is not MiscastTableEntryId.CATASTROPHIC_DEATH:
            raise ValueError('catastrophic evidence requires the actual39+ table entry')
        _canonical(roll.effect_request,MiscastTableEffectRequest,'catastrophic table-effect source')
        _canonical(roll.state,WizardMagicState,'actual Miscast magic state')
        _canonical(self.effect_request,MiscastCatastrophicDeathRequest,'catastrophic effect request')
        effect=self.effect_request
        _id(effect.id,'catastrophic effect id')
        _canonical(effect.source,MiscastTableEffectRequest,'actual catastrophic table source')
        _canonical(effect.magic_state,WizardMagicState,'catastrophic effect magic state')
        if effect.magic_state!=roll.state or effect.source!=roll.effect_request:
            raise ValueError('catastrophic effect differs from its actual Miscast roll')
        _canonical(effect.caster,MiscastEffectTarget,'catastrophic actual target')
        _id(effect.caster.target_id,'catastrophic caster id')
        if type(effect.caster.policy) is not TargetInjuryPolicy:
            raise TypeError('catastrophic target retains its exact injury policy')
        _body(effect.caster.state)
        replay=_RecordedDice(roll.roll_values)
        if resolve_miscast_roll(request,effect.magic_state,replay)!=roll or replay.index!=len(roll.roll_values):
            raise ValueError('catastrophic Miscast result differs from the actual recorded dice/pool source')
        _canonical(self.result,MiscastCatastrophicDeathResult,'catastrophic death result')
        for name in ('request_id','caster_id'):_id(getattr(self.result,name),name)
        for name in ('dead','body_destroyed','can_be_reanimated'):
            if type(getattr(self.result,name)) is not bool:
                raise TypeError('catastrophic destruction and death retain exact boolean outcomes')
        if type(self.result.applied_rule_ids) is not tuple:
            raise TypeError('catastrophic death retains immutable applied rules')
        _body(self.result.state)
        _canonical(self.result.magic_state,WizardMagicState,'post-catastrophe magic state')
        if resolve_catastrophic_death(effect)!=self.result:
            raise ValueError('catastrophic result changed the actual death/destruction transition')

    @property
    def target_id(self):return self.roll_request.target_id
    @property
    def previous_state(self):return self.effect_request.caster.state
    @property
    def state(self):return self.result.state
    @property
    def source_id(self):return self.roll_request.resolution_id
    @property
    def cause_key(self):return ('catastrophic_miscast',self.roll_request.resolution_id)
    @property
    def fatal(self):return self.result.dead
    @property
    def body_destroyed(self):return self.result.body_destroyed
    @property
    def can_be_reanimated(self):return self.result.can_be_reanimated
