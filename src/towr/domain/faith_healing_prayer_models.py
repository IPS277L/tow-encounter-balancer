"""Shallya's actual healing outcomes, PG1.4 VII149; accepted C40D.

The native caller binds the prepared Willpower profile to its actor. This
owner retains the real paid action, Test, stable injury identity and healing
calendar. It neither rolls dice again nor treats a profile HP counter as a
Wounds Table injury. Healing never recreates a severed arm or leg.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourTestPurpose,faith_favour_test
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source,paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.injury_models import (
    CharacterInjuryState,WoundRecord,WoundConditionEffect,WoundRestrictionEffect,
    WoundEffectDuration,WoundRestriction,WoundEntryId,
)
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty identifier')


def _body(body):
    if type(body) is not CharacterInjuryState:raise TypeError('Tears requires an actual table injury body')
    if type(body.wounds) is not tuple or type(body.active_wound_effects) is not tuple:
        raise TypeError('Tears retains immutable actual Wounds and effects')
    if type(body.conditions) is not ConditionState or type(body.conditions.conditions) is not frozenset:
        raise TypeError('Tears retains exact immutable Conditions')
    replace(body.conditions)
    for wound in body.wounds:
        if type(wound) is not WoundRecord or replace(wound)!=wound:
            raise TypeError('Tears retains canonical actual Wound records')
    for effect in body.active_wound_effects:
        if type(effect) not in (WoundConditionEffect,WoundRestrictionEffect) or replace(effect)!=effect:
            raise TypeError('Tears retains actual typed Wound effects')
    if replace(body)!=body:raise ValueError('Tears cannot replace its current injury source')


class FaithHealingMoment(str,Enum):
    DAWN='dawn'
    NIGHT='night'
    DOWNTIME='downtime'


@dataclass(frozen=True,slots=True)
class FaithHealingBoundary:
    id:str
    gm_confirmation_id:str
    before_period_id:str
    after_period_id:str
    moment:FaithHealingMoment

    def __post_init__(self):
        for name in ('id','gm_confirmation_id','before_period_id','after_period_id'):_id(getattr(self,name),name)
        if self.before_period_id==self.after_period_id:raise ValueError('a real completed boundary changes the period')
        if type(self.moment) is not FaithHealingMoment:raise TypeError('healing uses its actual typed calendar boundary')


class ShallyaTearsOutcome(str,Enum):
    RETRY_AFTER_DAWN='retry_after_dawn'
    NEXT_DOWNTIME='next_downtime'
    AFTER_ONE_NIGHT='after_one_night'
    IMMEDIATE='immediate'


def _heal(body,sequence,independent_conditions):
    """One real healed wound, keeping permanent consequences of lost limbs."""
    _body(body)
    if body.dead:raise ValueError('Shallya\u2019s Tears cannot resurrect a dead patient')
    if type(sequence) is not int or not 1<=sequence<=len(body.wounds):raise ValueError('Tears requires the actual injury sequence')
    wound=body.wounds[sequence-1]
    if wound.healed or not wound.effect_resolved:raise ValueError('Tears requires an unhealed resolved injury')
    if type(independent_conditions) is not frozenset or any(type(row) is not Condition for row in independent_conditions):
        raise TypeError('Tears preserves exact independent Condition causes')
    permanent_loss={WoundRestriction.ARM_LOST,WoundRestriction.LEG_LOST}
    # The permanent Slow in row21 is the actual consequence of the missing
    # leg; healing the stump cannot grant the missing limb's movement.
    if wound.entry_id is WoundEntryId.SEVERED_LEG:permanent_loss.add(WoundRestriction.SPEED_IS_SLOW)
    retained=tuple(effect for effect in body.active_wound_effects if effect.wound_sequence!=sequence
        or type(effect) is WoundRestrictionEffect and effect.duration is WoundEffectDuration.PERMANENT
        and effect.restriction in permanent_loss)
    retained_conditions=independent_conditions|frozenset(effect.condition for effect in retained
        if type(effect) is WoundConditionEffect)
    conditions=body.conditions
    for effect in body.active_wound_effects:
        if (effect.wound_sequence==sequence and type(effect) is WoundConditionEffect
                and effect.condition not in retained_conditions):
            conditions=conditions.without_condition(effect.condition)
    return replace(body,wounds=tuple(replace(row,treated=True,healed=True) if row.sequence==sequence else row
        for row in body.wounds),active_wound_effects=retained,conditions=conditions)


@dataclass(frozen=True,slots=True)
class ShallyaTearsAttempt:
    source:PaidPrayerEffectSource
    target_id:str
    injury_id:str
    period_id:str
    before:CharacterInjuryState
    wound_sequence:int
    test:PrayerTestResult
    independent_conditions:frozenset[Condition]=frozenset()
    outcome:ShallyaTearsOutcome=field(init=False)
    after:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        if self.source.activation.prayer_id is not PrayerId.SHALLYAS_TEARS or not self.source.active:
            raise ValueError('Tears requires its actually paid currently effective Prayer')
        for name in ('target_id','injury_id','period_id'):_id(getattr(self,name),name)
        if self.source.activation.target_ids!=(self.target_id,):raise ValueError('Tears must retain its chosen patient')
        if battlefield_range(self.source.activation_battlefield,self.source.activation.actor_id,self.target_id) is not RangedWeaponRange.CLOSE:
            raise ValueError('Tears requires actual Close, not merely the same Zone')
        _body(self.before)
        # Validate a hypothetical immediate healing even for a deferred result:
        # no malformed/stale/dead injury can reserve its successful use.
        healed=_heal(self.before,self.wound_sequence,self.independent_conditions)
        if type(self.test) is not PrayerTestResult or replace(self.test)!=self.test:
            raise TypeError('Tears retains its complete actual Willpower Test')
        prepared=self.test.source
        if (prepared.actor_id!=self.source.activation.actor_id or prepared.skill is not Skill.WILLPOWER
                or prepared.test.id!=self.source.activation.activation_action_id+':willpower'):
            raise ValueError('Tears cannot borrow another actor, Skill or Prayer Test')
        expected=faith_favour_test(self.source.observance.effective_favour_source,prepared.test,
            FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS,self.source.payment.source_request.actor_conditions)
        if expected!=prepared.test:raise ValueError('Tears must retain the actual Shallya Favour quality before rolling')
        count=self.test.test.effective_successes
        outcome=(ShallyaTearsOutcome.RETRY_AFTER_DAWN if count==0 else
            ShallyaTearsOutcome.NEXT_DOWNTIME if count==1 else
            ShallyaTearsOutcome.AFTER_ONE_NIGHT if count==2 else ShallyaTearsOutcome.IMMEDIATE)
        object.__setattr__(self,'outcome',outcome)
        object.__setattr__(self,'after',healed if outcome is ShallyaTearsOutcome.IMMEDIATE else self.before)

    @property
    def previous_state(self):return self.before
    @property
    def state(self):return self.after
    @property
    def source_id(self):return self.source.activation.activation_action_id


@dataclass(frozen=True,slots=True)
class ShallyaDeferredHealing:
    attempt:ShallyaTearsAttempt
    boundary:FaithHealingBoundary
    current:CharacterInjuryState
    independent_conditions:frozenset[Condition]=frozenset()
    prior_boundaries:tuple[FaithHealingBoundary,...]=field(default=(),kw_only=True)
    after:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        if type(self.attempt) is not ShallyaTearsAttempt or replace(self.attempt)!=self.attempt:
            raise TypeError('deferred healing retains its real successful Prayer')
        if type(self.boundary) is not FaithHealingBoundary or replace(self.boundary)!=self.boundary:
            raise TypeError('deferred healing requires a real completed night/downtime')
        expected={ShallyaTearsOutcome.NEXT_DOWNTIME:FaithHealingMoment.DOWNTIME,
            ShallyaTearsOutcome.AFTER_ONE_NIGHT:FaithHealingMoment.NIGHT}.get(self.attempt.outcome)
        if expected is None or self.boundary.moment is not expected:
            raise ValueError('this Prayer has no healing due at that boundary')
        if type(self.prior_boundaries) is not tuple:
            raise TypeError('deferred healing retains its exact intervening calendar receipts')
        period=self.attempt.period_id;seen={self.boundary.id}
        for boundary in self.prior_boundaries:
            if type(boundary) is not FaithHealingBoundary or replace(boundary)!=boundary:
                raise TypeError('deferred healing retains actual canonical intervening boundaries')
            if boundary.id in seen or boundary.before_period_id!=period:
                raise ValueError('deferred healing cannot alias or break its actual intervening calendar')
            if boundary.moment is expected:
                raise ValueError('deferred healing cannot skip its first actual healing opportunity')
            seen.add(boundary.id);period=boundary.after_period_id
        if self.boundary.before_period_id!=period:
            raise ValueError('healing cannot borrow an unrelated calendar boundary')
        _body(self.current)
        old=self.attempt.before.wounds[self.attempt.wound_sequence-1]
        if len(self.current.wounds)<self.attempt.wound_sequence:raise ValueError('deferred healing lost its actual injury')
        actual=self.current.wounds[self.attempt.wound_sequence-1]
        if replace(actual,treated=old.treated,healed=old.healed,effect_resolved=old.effect_resolved)!=old:
            raise ValueError('deferred healing replaced its intrinsic injury identity')
        object.__setattr__(self,'after',_heal(self.current,self.attempt.wound_sequence,self.independent_conditions))


@dataclass(frozen=True,slots=True)
class ShallyaHealingHistory:
    events:tuple[ShallyaTearsAttempt|FaithHealingBoundary|ShallyaDeferredHealing,...]=()
    _successful:frozenset[tuple[str,str]]=field(init=False,repr=False)
    _cooldowns:frozenset[tuple[str,str,str]]=field(init=False,repr=False)

    def __post_init__(self):
        if type(self.events) is not tuple:raise TypeError('healing history retains an exact ordered event tuple')
        identities=set();slots=set();injuries={};successful=set();cooldowns=set();pending={};period=None;boundaries={};latest_boundary=None;positions={}
        for index,event in enumerate(self.events):
            if type(event) not in (ShallyaTearsAttempt,FaithHealingBoundary,ShallyaDeferredHealing) or replace(event)!=event:
                raise TypeError('healing history retains complete actual typed receipts')
            if type(event) is FaithHealingBoundary:
                if event.id in identities or period is not None and period!=event.before_period_id:
                    raise ValueError('healing calendar cannot alias or rewind a boundary')
                identities.add(event.id);boundaries[event.id]=event
                latest_boundary=event.id
                if event.moment is FaithHealingMoment.DAWN:cooldowns.clear()
                period=event.after_period_id
                continue
            if type(event) is ShallyaDeferredHealing:
                identifier=event.attempt.source.activation.instance_id
                if pending.get(identifier)!=event.attempt or boundaries.get(event.boundary.id)!=event.boundary:
                    raise ValueError('a deferred cure must follow its actual unpaid healing opportunity and successful invocation')
                if latest_boundary!=event.boundary.id or period!=event.boundary.after_period_id:
                    raise ValueError('deferred healing cannot replay an already passed calendar opportunity')
                expected=tuple(boundary for boundary in self.events[positions[identifier]+1:index]
                    if type(boundary) is FaithHealingBoundary and boundary.id!=event.boundary.id)
                from towr.domain.faith_prayer_test_models import _same
                if not _same(event.prior_boundaries,expected):
                    raise ValueError('deferred healing changed its actual intervening calendar history')
                del pending[identifier]
                continue
            activation=event.source.activation
            identity=activation.instance_id
            positions[identity]=index
            action=('action',activation.actor_id,activation.activation_action_id)
            slot=paid_prayer_slot_key(event.source)
            if identity in identities or action in identities or slot in slots:
                raise ValueError('a paid healing Prayer cannot repeat under an alias')
            identities.update((identity,action));slots.add(slot)
            if period is not None and event.period_id!=period:raise ValueError('healing cannot rewind the actual calendar')
            period=event.period_id
            intrinsic=event.before.wounds[event.wound_sequence-1]
            key=(event.target_id,event.wound_sequence)
            stable=(event.target_id,event.injury_id)
            original=(intrinsic.entry_id,intrinsic.table_total,intrinsic.roll_values,intrinsic.origin)
            previous=injuries.get(key)
            if previous is not None and previous!=(stable,original):
                raise ValueError('the same actual injury cannot receive a new identity to bypass a prior Prayer')
            if any(value[0]==stable and existing!=key for existing,value in injuries.items()):
                raise ValueError('an injury identity cannot alias a different actual Wound')
            injuries[key]=(stable,original)
            retry=(activation.actor_id,*stable)
            if stable in successful or retry in cooldowns:
                raise ValueError('Tears already succeeded for this injury or this priest must wait for dawn')
            if event.outcome is ShallyaTearsOutcome.RETRY_AFTER_DAWN:cooldowns.add(retry)
            else:
                successful.add(stable)
                if event.outcome is not ShallyaTearsOutcome.IMMEDIATE:pending[identity]=event
        object.__setattr__(self,'_successful',frozenset(successful))
        object.__setattr__(self,'_cooldowns',frozenset(cooldowns))

    def may_attempt(self,actor_id:str,target_id:str,injury_id:str)->bool:
        """Existing successes/cooldowns decide eligibility before another roll."""
        for value,label in ((actor_id,'Tears priest'),(target_id,'Tears patient'),(injury_id,'Tears injury')):
            _id(value,label)
        if (type(self._successful) is not frozenset or type(self._cooldowns) is not frozenset
                or replace(self)!=self):raise ValueError('Tears history changed its canonical eligibility source')
        return ((target_id,injury_id) not in self._successful
            and (actor_id,target_id,injury_id) not in self._cooldowns)

    def validate_next_attempt(self,actor_id:str,target_id:str,injury_id:str)->None:
        if not self.may_attempt(actor_id,target_id,injury_id):
            raise ValueError('Tears already succeeded for this injury or this priest must wait for dawn')
