"""Actual Portal Drained applications and C41 source-specific cleanup.

The threshold history authenticates the actual return crossing or following
dawn. This Condition owner retains independent causes; it neither moves the
creature nor authenticates a complete native movement or injury journal.
"""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition,ConditionState,ConditionApplicationResult
from towr.domain.faith_prayer_effect_source_models import paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_timed_condition_models import ExternalPrayerConditionApplication
from towr.domain.faith_undead_prayer_models import PortalThresholdHistory,PortalDrainedCause,PortalCrossingResult
from towr.rules.condition_effect_resolution import resolve_condition_application


def _canonical(value,kind):
    if type(value) is not kind or not _same(value,replace(value)):
        raise TypeError('Portal Conditions retain their exact canonical actual source')


def _conditions(value):
    _canonical(value,ConditionState)
    if type(value.conditions) is not frozenset or any(type(row) is not Condition for row in value.conditions):
        raise TypeError('Portal Conditions retain actual immutable typed Condition causes')


@dataclass(frozen=True,slots=True)
class PortalDrainedApplication:
    history:PortalThresholdHistory
    cause:PortalDrainedCause
    result:ConditionApplicationResult

    def __post_init__(self):
        _canonical(self.history,PortalThresholdHistory)
        _canonical(self.cause,PortalDrainedCause)
        if (not self.history.events or self.history.events[-1]!=self.cause.crossing
                or self.cause not in self.history.drained_causes):
            raise ValueError('Portal Drained requires the actual latest crossing that created this cause')
        _conditions(self.cause.application.state)
        if type(self.result) is not ConditionApplicationResult or not _same(self.result,resolve_condition_application(self.cause.application)):
            raise ValueError('Portal Drained changed its actual existing-owner Condition application')

    @property
    def previous_history(self):
        return PortalThresholdHistory(self.history.threshold,self.history.events[:-1])


@dataclass(frozen=True,slots=True)
class PortalDrainedGroupApplication:
    """One physical line crossing applies Drained once, retaining every cause.

    Several paid wards on the same line do not produce several simultaneous
    false-to-true body transitions. Each threshold keeps its independent
    duration/return source, while the actual Condition application is singular.
    """
    id:str
    histories:tuple[PortalThresholdHistory,...]
    causes:tuple[PortalDrainedCause,...]
    result:ConditionApplicationResult=field(init=False)

    def __post_init__(self):
        from towr.domain.condition_models import ConditionApplicationRequest
        from towr.domain.faith_undead_prayer_models import PORTAL_RULE_ID
        if type(self.id) is not str or not self.id.strip():raise TypeError('a physical Portal application keeps its actual event id')
        if (type(self.histories) is not tuple or type(self.causes) is not tuple or not self.causes
                or len(self.histories)!=len(self.causes)):
            raise TypeError('one physical Portal application retains every complete threshold/cause source')
        actor=boundary=previous=geometry=battlefield=battle=None;seen=set();slots=set()
        for history,cause in zip(self.histories,self.causes,strict=True):
            _canonical(history,PortalThresholdHistory);_canonical(cause,PortalDrainedCause)
            if (not history.events or history.events[-1]!=cause.crossing or cause not in history.drained_causes
                    or history.threshold.id in seen):
                raise ValueError('Portal group cause lost its one actual committed crossing/invocation')
            slot=paid_prayer_slot_key(history.threshold.source)
            if slot in slots:raise ValueError('one paid Portal slot cannot create several independent group causes')
            seen.add(history.threshold.id);slots.add(slot)
            if actor is None:
                actor=cause.actor_id;boundary=history.threshold.shape.boundary_id;previous=cause.application.state
                geometry=cause.crossing.request.geometry;battlefield=cause.crossing.request.battlefield
                battle=history.threshold.source.activation.battle_id
            elif (cause.actor_id!=actor or history.threshold.shape.boundary_id!=boundary
                    or not _same(cause.application.state,previous)
                    or not _same(cause.crossing.request.geometry,geometry)
                    or not _same(cause.crossing.request.battlefield,battlefield)
                    or history.threshold.source.activation.battle_id!=battle):
                raise ValueError('one physical Portal application cannot merge different bodies/lines/current Conditions')
        object.__setattr__(self,'result',resolve_condition_application(
            ConditionApplicationRequest(self.id,previous,Condition.DRAINED,PORTAL_RULE_ID)))

    @property
    def actor_id(self):return self.causes[0].actor_id

    @property
    def previous_conditions(self):return self.causes[0].application.state


@dataclass(frozen=True,slots=True)
class PortalDrainedCleanup:
    before:PortalThresholdHistory
    after:PortalThresholdHistory
    removed_causes:tuple[PortalDrainedCause,...]=field(init=False)

    def __post_init__(self):
        _canonical(self.before,PortalThresholdHistory)
        _canonical(self.after,PortalThresholdHistory)
        if (self.before.threshold!=self.after.threshold or len(self.after.events)!=len(self.before.events)+1
                or self.after.events[:-1]!=self.before.events
                or self.after.removed_source_ids[:len(self.before.removed_source_ids)]!=self.before.removed_source_ids):
            raise ValueError('Portal cleanup requires its actual single next crossing/dawn transition')
        removed=self.after.removed_source_ids[len(self.before.removed_source_ids):]
        by_id={cause.source_id:cause for cause in self.before.drained_causes}
        if not removed or len(set(removed))!=len(removed) or any(source not in by_id for source in removed):
            raise ValueError('Portal cleanup requires actual sources removed by this return or following dawn')
        if any(cause.source_id in removed for cause in self.after.drained_causes):
            raise ValueError('a removed Portal cause cannot remain active')
        object.__setattr__(self,'removed_causes',tuple(by_id[source] for source in removed))


@dataclass(frozen=True,slots=True)
class PortalDrainedConditionLedger:
    initial:tuple[tuple[str,ConditionState],...]
    events:tuple[PortalDrainedApplication|PortalDrainedCleanup|ExternalPrayerConditionApplication,...]=()
    current:tuple[tuple[str,ConditionState],...]=field(init=False)
    active_causes:tuple[PortalDrainedCause,...]=field(init=False)
    histories:tuple[PortalThresholdHistory,...]=field(init=False)

    def __post_init__(self):
        if type(self.initial) is not tuple or type(self.events) is not tuple:
            raise TypeError('Portal Condition history retains immutable actual bodies and receipts')
        for pair in self.initial:
            if type(pair) is not tuple or len(pair)!=2 or type(pair[0]) is not str or not pair[0].strip():
                raise TypeError('Portal Conditions require exact actual actor/Condition source pairs')
            _conditions(pair[1])
        if len({actor for actor,_ in self.initial})!=len(self.initial):raise ValueError('Portal Condition owners cannot alias')
        current=dict(self.initial)
        independent={actor:state.conditions for actor,state in self.initial}
        causes={};histories={};slots={};used_applications=set();used_cleanup=set();battle=None

        def accept_previous(history):
            nonlocal battle
            identifier=history.threshold.id
            source=history.threshold.source
            slot=paid_prayer_slot_key(source)
            if battle is None:battle=source.activation.battle_id
            elif battle!=source.activation.battle_id:raise ValueError('Portal Conditions cannot combine independent battles')
            known=histories.get(identifier)
            if known is None:
                if slot in slots and slots[slot]!=identifier:
                    raise ValueError('one actual paid Portal slot cannot create aliased threshold invocations')
                if history.drained_causes or history.removed_source_ids:
                    raise ValueError('Portal Condition history lost earlier actual application or cleanup receipts')
                slots[slot]=identifier
                histories[identifier]=history
            elif (known.threshold!=history.threshold or history.events[:len(known.events)]!=known.events
                    or known.drained_causes!=history.drained_causes
                    or known.removed_source_ids!=history.removed_source_ids):
                raise ValueError('Portal Condition history rewrote or skipped an actual source transition')

        for event in self.events:
            if type(event) not in (PortalDrainedApplication,PortalDrainedCleanup,ExternalPrayerConditionApplication):
                raise TypeError('Portal Conditions accept only actual typed application/cleanup receipts')
            _canonical(event,type(event))
            if type(event) is ExternalPrayerConditionApplication:
                actor=event.target_id
                if actor not in current or not _same(current[actor],event.request.state):
                    raise ValueError('independent Portal-era Condition replaced its actual current target')
                if event.request.id in used_applications:raise ValueError('an independent actual Condition application cannot recur')
                used_applications.add(event.request.id)
                if not event.result.blocked:independent[actor]=independent[actor]|{event.request.condition}
                current[actor]=event.result.state
                continue
            if type(event) is PortalDrainedApplication:
                accept_previous(event.previous_history)
                cause=event.cause
                actor=cause.actor_id
                if cause.source_id in used_applications:
                    raise ValueError('an actual Portal Condition application cannot repeat under another source')
                if actor not in current or not _same(current[actor],cause.application.state):
                    raise ValueError('Portal Drained replaced its actual current target Conditions')
                used_applications.add(cause.source_id)
                if not event.result.blocked:causes[cause.source_id]=cause
                current[actor]=event.result.state
                histories[event.history.threshold.id]=event.history
            else:
                accept_previous(event.before)
                boundary=event.after.events[-1]
                if type(boundary) is PortalCrossingResult:
                    actor=boundary.request.creature.actor_id
                    if actor not in current or not _same(current[actor],boundary.request.creature_conditions):
                        raise ValueError('return-crossing cleanup replaced its actual current target Conditions')
                key=(event.after.threshold.id,len(event.after.events))
                if key in used_cleanup:raise ValueError('an actual Portal cleanup cannot be consumed twice')
                for cause in event.removed_causes:
                    if cause.source_id not in causes or causes[cause.source_id]!=cause:
                        raise ValueError('Portal cleanup cannot erase an independent or different threshold source')
                    del causes[cause.source_id]
                used_cleanup.add(key)
                histories[event.after.threshold.id]=event.after
                for actor in current:
                    drained=frozenset((Condition.DRAINED,)) if any(row.actor_id==actor for row in causes.values()) else frozenset()
                    current[actor]=current[actor].replacing(independent[actor]|drained)
        object.__setattr__(self,'current',tuple((actor,current[actor]) for actor,_ in self.initial))
        object.__setattr__(self,'active_causes',tuple(causes.values()))
        object.__setattr__(self,'histories',tuple(histories.values()))

    def conditions_for(self,actor_id):
        _canonical(self,PortalDrainedConditionLedger)
        try:return next(state for actor,state in self.current if actor==actor_id)
        except StopIteration:raise ValueError('Portal Condition owner is absent from its actual body sources') from None
