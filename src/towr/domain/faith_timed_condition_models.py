"""Actual Prayer Condition applications and source-specific C40 expiry.

Only Conditions are folded here. A repeated Stagger requesting a Wound keeps
that real unpaid health consequence pending for its existing Wound owner; no
complete injury body, fake Wound or new action is produced by this ledger.
"""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition,ConditionState,StaggerResult,ConditionApplicationRequest,ConditionApplicationResult
from towr.domain.faith_prayer_condition_models import (DrownedManPrayerResult,BlazingSunResult,
    drowned_man_give_ground_prohibited,_same_deadline_origin)
from towr.domain.faith_prayer_duration_models import PrayerTurnDeadline,validate_prayer_turn_deadline
from towr.domain.faith_prayer_effect_source_models import paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import _same
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.rules.stagger_resolution import resolve_stagger


def _id(value):
    if type(value) is not str or not value.strip():raise TypeError('timed Prayer Conditions require exact actual actor IDs')


def _conditions(value):
    if (type(value) is not ConditionState or type(value.conditions) is not frozenset
            or any(type(row) is not Condition for row in value.conditions)
            or not _same(value,replace(value))):
        raise TypeError('timed Prayer Conditions retain their actual immutable before/after sources')


class _RecordedStaggerChoice:
    def __init__(self,choice):self.choice=choice
    def choose_repeated_stagger(self,*,request,allowed_choices):return self.choice


@dataclass(frozen=True,slots=True)
class AppliedDrowned:
    result:DrownedManPrayerResult
    stagger:StaggerResult

    def __post_init__(self):
        if type(self.result) is not DrownedManPrayerResult or not _same(self.result,replace(self.result)):
            raise TypeError('applied Drowned Man\u2019s Face retains its real paid opposed outcome')
        if not self.result.successful or self.result.stagger_request is None:
            raise ValueError('a failed Drowned Man\u2019s Face cannot apply Staggered')
        if type(self.stagger) is not StaggerResult:
            raise TypeError('applied Drowned Man\u2019s Face retains its actual Stagger result')
        expected=resolve_stagger(self.result.stagger_request,decisions=_RecordedStaggerChoice(self.stagger.selected_choice))
        if not _same(self.stagger,expected):
            raise ValueError('Drowned Man\u2019s Face changed its actual lawful repeated-Stagger price')

    @property
    def source(self):return self.result.source.source
    @property
    def deadline(self):return self.result.deadline
    @property
    def before_targets(self):return ((self.result.source.target_id,self.result.source.target_conditions),)
    @property
    def after_targets(self):return ((self.result.source.target_id,self.stagger.state),)
    @property
    def cause_targets(self):
        # When the target was already Staggered, the newly paid condition has
        # its own deadline. The previous cause never becomes this Prayer's.
        return ((self.result.source.target_id,Condition.STAGGERED),)
    @property
    def application_ids(self):return (self.stagger.request_id,)
    @property
    def wound_pending(self):return self.stagger.wound_requested


@dataclass(frozen=True,slots=True)
class AppliedBlazing:
    result:BlazingSunResult
    applications:tuple[ConditionApplicationResult,...]

    def __post_init__(self):
        if type(self.result) is not BlazingSunResult or not _same(self.result,replace(self.result)):
            raise TypeError('applied Blazing Sun retains its real paid target/Condition source')
        if type(self.applications) is not tuple or len(self.applications)!=len(self.result.applications):
            raise TypeError('Blazing Sun retains every actual immutable Condition application')
        for request,actual in zip(self.result.applications,self.applications):
            if type(actual) is not ConditionApplicationResult or not _same(actual,resolve_condition_application(request)):
                raise ValueError('Blazing Sun changed an actual canonical Condition application')

    @property
    def source(self):return self.result.source.source
    @property
    def deadline(self):return self.result.deadline
    @property
    def before_targets(self):return self.result.source.affected_conditions
    @property
    def after_targets(self):
        return tuple((actor,result.state) for (actor,_),result in zip(self.before_targets,self.applications))
    @property
    def cause_targets(self):
        return tuple((actor,Condition.BLINDED) for (actor,_),result in zip(self.before_targets,self.applications) if not result.blocked)
    @property
    def application_ids(self):return tuple(row.request_id for row in self.applications)


TimedPrayerApplication=AppliedDrowned|AppliedBlazing


@dataclass(frozen=True,slots=True)
class TimedPrayerConditionCause:
    application:TimedPrayerApplication
    target_id:str
    condition:Condition

    def __post_init__(self):
        if type(self.application) not in (AppliedDrowned,AppliedBlazing) or not _same(self.application,replace(self.application)):
            raise TypeError('a timed Condition cause retains its complete actual application')
        if (self.target_id,self.condition) not in self.application.cause_targets or type(self.condition) is not Condition:
            raise ValueError('a timed Condition cause replaced its actual target or Condition')

    @property
    def invocation_id(self):return self.application.source.activation.instance_id


@dataclass(frozen=True,slots=True)
class PrayerTimedExpiry:
    deadline:PrayerTurnDeadline

    def __post_init__(self):
        validate_prayer_turn_deadline(self.deadline)
        if not self.deadline.expired:raise ValueError('a timed Condition cannot expire before its actual queued boundary')


@dataclass(frozen=True,slots=True)
class ExternalPrayerConditionApplication:
    """One real independent Condition source; never the Stagger price bypass.

    The native caller authenticates the source rule and target against its
    actual external effect. Canonical existing-owner replay proves the fold.
    """
    target_id:str
    request:ConditionApplicationRequest
    result:ConditionApplicationResult

    def __post_init__(self):
        _id(self.target_id)
        if type(self.request) is not ConditionApplicationRequest or not _same(self.request,replace(self.request)):
            raise TypeError('an independent Condition retains its exact actual application source')
        _conditions(self.request.state)
        if self.request.condition is Condition.STAGGERED:
            raise ValueError('independent Staggered requires its actual repeated-Stagger price owner')
        if type(self.result) is not ConditionApplicationResult or not _same(self.result,resolve_condition_application(self.request)):
            raise ValueError('an independent Condition changed its actual existing-owner application')


def _rank(clock,order):
    current=tuple(row.entity_id for side in clock.side_order for row in clock.participants if row.side is side)
    if current!=tuple(actor for actor in order if actor in current):
        raise ValueError('timed Prayer Conditions require their actual original participant order')
    if clock.active_turn is not None:
        phase=2*order.index(clock.active_turn.actor_id)
        actions=len(clock.active_turn.action_slots)
    else:
        phase=max((2*order.index(actor)+1 for actor in clock.completed_turn_entity_ids),default=-1)
        actions=0
    return clock.round_number,phase,actions


@dataclass(frozen=True,slots=True)
class TimedPrayerConditionLedger:
    initial:tuple[tuple[str,ConditionState],...]
    events:tuple[TimedPrayerApplication|PrayerTimedExpiry|ExternalPrayerConditionApplication,...]=()
    current:tuple[tuple[str,ConditionState],...]=field(init=False)
    active_causes:tuple[TimedPrayerConditionCause,...]=field(init=False)
    pending_wounds:tuple[AppliedDrowned,...]=field(init=False)
    current_deadlines:tuple[PrayerTurnDeadline,...]=field(init=False)

    def __post_init__(self):
        if type(self.initial) is not tuple or type(self.events) is not tuple:
            raise TypeError('timed Prayer Conditions retain exact immutable bodies and actual event history')
        for pair in self.initial:
            if type(pair) is not tuple or len(pair)!=2:raise TypeError('timed Prayer Conditions require actual actor/Condition source pairs')
            _id(pair[0]);_conditions(pair[1])
        if len({actor for actor,_ in self.initial})!=len(self.initial):raise ValueError('initial Condition owners cannot alias')
        current=dict(self.initial)
        independent={actor:conditions.conditions for actor,conditions in self.initial}
        invocations={};deadlines={};causes=[];pending=[];expired=set();slots=set();application_ids=set()
        battle=None;order=None;side_order=None;latest=None
        for event in self.events:
            if type(event) not in (AppliedDrowned,AppliedBlazing,PrayerTimedExpiry,ExternalPrayerConditionApplication) or not _same(event,replace(event)):
                raise TypeError('timed Prayer Conditions require complete actual application/expiry receipts')
            if type(event) is ExternalPrayerConditionApplication:
                actor=event.target_id
                if actor not in current or not _same(current[actor],event.request.state):
                    raise ValueError('an independent Condition replaced its actual current target')
                if event.request.id in application_ids:
                    raise ValueError('an independent actual Condition application cannot repeat or alias another source')
                application_ids.add(event.request.id)
                if not event.result.blocked:
                    independent[actor]=independent[actor]|{event.request.condition}
                current[actor]=event.result.state
                continue
            if type(event) is PrayerTimedExpiry:
                deadline=event.deadline
                identity=deadline.source.activation.instance_id
                if identity not in invocations or identity in expired:
                    raise ValueError('timed Prayer expiry cannot repeat or borrow an unregistered invocation')
                previous=deadlines[identity]
                _same_deadline_origin(previous,deadline)
                if deadline.boundaries[:len(previous.boundaries)]!=previous.boundaries:
                    raise ValueError('timed Prayer expiry rewrote its actual clock progression')
                clock=deadline.current_clock
                rank=_rank(clock,order)
                if clock.side_order!=side_order or latest is not None and rank<latest:
                    raise ValueError('timed Prayer expiry cannot rewind the actual combat phase')
                latest=rank
                expired.add(identity);deadlines[identity]=deadline
                causes=[cause for cause in causes if cause.invocation_id!=identity]
                for actor in current:
                    owned=frozenset(cause.condition for cause in causes if cause.target_id==actor)
                    current[actor]=current[actor].replacing(independent[actor]|owned)
                continue
            source=event.source
            identity=source.activation.instance_id
            slot=paid_prayer_slot_key(source)
            if identity in invocations or slot in slots:
                raise ValueError('a timed Prayer invocation or actual paid action slot cannot recur under aliases')
            if any(identifier in application_ids for identifier in event.application_ids):
                raise ValueError('an actual timed Condition application cannot recur under another invocation')
            if len(set(event.application_ids))!=len(event.application_ids):raise ValueError('one Prayer cannot alias its actual applications')
            if battle is None:
                battle=source.activation.battle_id;order=event.deadline.activation_order
                side_order=source.payment.round_state.side_order
            elif source.activation.battle_id!=battle or source.payment.round_state.side_order!=side_order:
                raise ValueError('timed Prayer Condition history cannot combine independent battle clocks')
            rank=_rank(source.payment.round_state,order)
            if latest is not None and rank<latest:raise ValueError('a Prayer application cannot rewind its actual combat phase')
            latest=rank
            invocations[identity]=event;deadlines[identity]=event.deadline
            slots.add(slot);application_ids.update(event.application_ids)
            for (actor,before),(after_actor,after) in zip(event.before_targets,event.after_targets):
                if actor!=after_actor or actor not in current or not _same(current[actor],before):
                    raise ValueError('a timed Prayer application replaced its actual current target Conditions')
                _conditions(after)
                owned_here=frozenset(condition for target,condition in event.cause_targets if target==actor)
                independent[actor]=independent[actor]|(after.conditions-before.conditions-owned_here)
                current[actor]=after
            causes.extend(TimedPrayerConditionCause(event,actor,condition) for actor,condition in event.cause_targets)
            if type(event) is AppliedDrowned and event.wound_pending:pending.append(event)
            for actor in current:
                owned=frozenset(cause.condition for cause in causes if cause.target_id==actor)
                if current[actor].conditions!=independent[actor]|owned:
                    raise ValueError('timed Prayer Condition projection lost an independent actual cause')
        object.__setattr__(self,'current',tuple((actor,current[actor]) for actor,_ in self.initial))
        object.__setattr__(self,'active_causes',tuple(causes))
        object.__setattr__(self,'pending_wounds',tuple(pending))
        object.__setattr__(self,'current_deadlines',tuple(deadlines.values()))

    def conditions_for(self,actor_id):
        _id(actor_id)
        if not _same(self,replace(self)):raise ValueError('timed Prayer Conditions changed their actual history')
        try:return next(state for actor,state in self.current if actor==actor_id)
        except StopIteration:raise ValueError('timed Prayer Conditions reference an absent actual actor') from None

    def give_ground_prohibited(self,actor_id):
        self.conditions_for(actor_id)
        for event in self.events:
            if type(event) is not AppliedDrowned or event.result.source.target_id!=actor_id:continue
            deadline=next(row for row in self.current_deadlines if row.source.activation.instance_id==event.source.activation.instance_id)
            if drowned_man_give_ground_prohibited(event.result,deadline):return True
        return False
