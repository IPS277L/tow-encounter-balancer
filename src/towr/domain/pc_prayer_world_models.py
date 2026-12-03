"""Native world Prayer receipts and their concrete, source-bound world history.

World actors and objects remain world actors and objects. These effects grant
no combat membership, action, position, Condition or automatic answer.
Ranald's ninth world Prayer belongs to the existing session-start prelude.
"""
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_world_context_models import FaithWorldContext
from towr.domain.faith_world_models import (
    world_id, world_source, ShelterDeparture, HarvestFoodDisposition, ShipSight,
    ShipVoyageCompletion, ShipBecalmingRelease, GazeFact, EagleViewFact,
    LivingCensus,
)
from towr.domain.faith_world_prayer_models import (
    LordOfTheWildResult, RhyaShelterResult, RhyaShelterState, RhyaHarvestResult,
    RhyaHarvestHistory, RhyaChildrenResult, RhyaChildrenState, WindsPrayerResult, WindsPrayerState,
    RichManPrayerResult, ShacklesTruthResult, ShacklesTruthState,
    EaglesEyesResult, EaglesEyesState, WorldPrayerInvocations,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


WorldEffect = (LordOfTheWildResult | RhyaShelterResult | RhyaHarvestResult | RhyaChildrenResult |
    WindsPrayerResult | RichManPrayerResult | ShacklesTruthResult | EaglesEyesResult)
_EFFECT_TYPES = (LordOfTheWildResult, RhyaShelterResult, RhyaHarvestResult, RhyaChildrenResult,
    WindsPrayerResult, RichManPrayerResult, ShacklesTruthResult, EaglesEyesResult)
WorldObservation = (ShelterDeparture | HarvestFoodDisposition | ShipSight | ShipVoyageCompletion |
    ShipBecalmingRelease | GazeFact | EagleViewFact | LivingCensus)
_OBSERVATION_TYPES = (ShelterDeparture, HarvestFoodDisposition, ShipSight, ShipVoyageCompletion,
    ShipBecalmingRelease, GazeFact, EagleViewFact, LivingCensus)


def _world(before):
    context=None if before.source.battlefield is None else before.source.battlefield.faith_context
    world=None if context is None else context.world
    if world is None:raise ValueError('native world Prayer requires its actual declared GM world context')
    world_source(world,FaithWorldContext)
    return world


@dataclass(frozen=True,slots=True)
class PcWorldPrayerEffect:
    effect:WorldEffect

    def __post_init__(self):
        if type(self.effect) not in _EFFECT_TYPES:
            raise TypeError('native world effect requires one of its eight actual paid Prayer results')
        world_source(self.effect,type(self.effect))

    @property
    def source(self)->PaidPrayerEffectSource:return self.effect.source


def pc_world_prayer_test_request(before,action):
    """The optional/required Test always belongs to this real paid action."""
    from towr.domain.pc_prayer_action_models import _pc_prayer_test_request
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_post_payment_view
    from towr.domain.test_models import Skill
    if not _same(before,action.source_request.source):
        raise ValueError('world Prayer Test changed its actual paid before source')
    return _pc_prayer_test_request(pc_prayer_post_payment_view(action),
        action.source_request.actor_id,action.id+':willpower',Skill.WILLPOWER)


def _declared(value,values,label):
    if not any(_same(value,declared) for declared in values):
        raise ValueError('native world Prayer changed its actual declared '+label)


def validate_pc_world_effect(before,action,effect,*,test_fates=()):
    from towr.domain.pc_prayer_action_models import PcPrayerActionResult
    if type(action) is not PcPrayerActionResult or not _same(action,replace(action)):
        raise TypeError('world Prayer must retain the actual complete native paid action')
    world_source(effect,PcWorldPrayerEffect)
    if not _same(action.source_request.source,before):
        raise ValueError('world Prayer replaced its actual native before-frame')
    source=effect.source
    if (not _same(source.payment,action.prayer) or not _same(source.observance,action.prayer.observance)
            or not _same(source.activation_battlefield,before.battlefield)):
        raise ValueError('world Prayer replaced its actual payment, current owner or activation positions')
    world=_world(before);result=effect.effect;actor=source.activation.actor_id
    test=getattr(result,'willpower',None)
    if test is not None:
        from towr.domain.pc_prayer_test_fate_models import effective_pc_prayer_test
        expected=effective_pc_prayer_test(pc_world_prayer_test_request(before,action),test_fates)
        if not _same(test.source,expected):
            raise ValueError('world Prayer replaced this action actual Willpower Test or actor profile')
    if type(result) is LordOfTheWildResult:
        order=result.order
        combatants=(*before.source.pc_activation_order,*before.source.npc_activation_order,
            *(row.snapshot.state.actor_id for row in before.companions))
        offers=tuple(row for row in world.beast_orders if actor in row.accessible_actor_ids
            and (row.gm_confirmation_id,row.beast_id,row.intended_order_id,row.within_understanding,
                 row.great_danger,row.far_from_hunting_grounds)==(
                order.gm_confirmation_id,order.beast_id,order.intended_order_id,order.within_understanding,
                order.great_danger,order.far_from_hunting_grounds))
        if not offers:raise ValueError('Lord of the Wild requires the actual accessible GM beast-command offer')
        offer=offers[0]
        if order.beast_id in combatants and offer.combat_goal is None:
            raise ValueError('a combat beast command requires its actual typed combat goal')
        if offer.combat_goal is not None:
            from towr.domain.pc_beast_command_models import validate_pc_beast_offer
            from towr.domain.faith_beast_goal_models import BeastCommandBinding
            validate_pc_beast_offer(before,offer)
            BeastCommandBinding(result,offer)
        if order.complication_applied and result.willpower.test.effective_successes!=1:
            raise ValueError('the actual marginal Willpower success must authorise this GM Complication')
    elif type(result) is RhyaShelterResult:
        _declared(result.offer,world.shelter_offers,'natural shelter offer')
    elif type(result) is RhyaHarvestResult:
        _declared(result.offer,world.harvest_offers,'physical food batch and soil-touch offer')
    elif type(result) is RhyaChildrenResult:
        if not _same(result.census,world.living_census):
            raise ValueError('Rhya Children requires the actual declared complete living census')
    elif type(result) is WindsPrayerResult:
        _declared(result.ship,world.ships,'ship')
        if result.sight is not None:_declared(result.sight,world.ship_sights,'current ship sight')
    elif type(result) is RichManPrayerResult:
        _declared(result.setting,world.social_settings,'social setting')
    elif type(result) is ShacklesTruthResult:
        _declared(result.gaze,world.gazes,'current targeted gaze')
    elif type(result) is EaglesEyesResult:
        _declared(result.initial_view,world.eagle_views,'spectral eagle and current mile-distance view')
    _fold(before,extra=(effect,))


def apply_pc_world_effect(before,proof,updates):
    """The paid action owner applies body/clock; commit only this actual Test."""
    validate_pc_world_effect(before,proof.action,proof.effect,test_fates=proof.test_fates)
    test=getattr(proof.effect.effect,'willpower',None)
    if test is not None:
        from towr.domain.pc_prayer_projection import consume_pc_prayer_test
        consume_pc_prayer_test(before,updates,test)


@dataclass(frozen=True,slots=True)
class PcWorldObservationProof:
    id:str
    source:'PcMeleeState'
    instance_id:str
    event:WorldObservation

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        for value in (self.id,self.instance_id):world_id(value,'world observation identity')
        if type(self.source) is not PcMeleeState:
            raise TypeError('world observation requires its full actual native before-frame')
        validate_pc_melee_state_source(self.source)
        if type(self.event) not in _OBSERVATION_TYPES:
            raise TypeError('world observation requires one of its concrete actual GM boundaries')
        world_source(self.event,type(self.event))
        if hasattr(self.event,'id') and self.event.id!=self.id:
            raise ValueError('world observation cannot rename its actual GM event identity')
        validate_pc_world_observation(self.source,self)


def validate_pc_world_observation(before,proof):
    if type(proof) is not PcWorldObservationProof or not _same(proof.source,before):
        raise ValueError('world observation replaced the actual preceding native frame')
    _fold(before,extra=(proof,))


def apply_pc_world_observation(before,proof,updates):
    """A real GM boundary changes derived world history, never a combat body."""
    validate_pc_world_observation(before,proof)


def _records(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    return tuple(proof.effect if type(proof) is PcPrayerEffectProof else proof
        for proof in state.history if (type(proof) is PcPrayerEffectProof
            and type(proof.effect) is PcWorldPrayerEffect) or type(proof) is PcWorldObservationProof)


def _current(state,original):
    from towr.domain.pc_faith_models import actor_faith
    owner=actor_faith(state,original.activation.actor_id)
    if owner is None:raise ValueError('world Prayer lost its actual native Faith owner')
    return replace(original,observance=owner.observance)


def _fold(state,*,extra=()):
    """Closed effect and boundary fold; no arbitrary commands or state patches."""
    effects=[];observations=[];instances={};ids=set();departed=set()
    harvest={};shelter_events={};wind_events={};gaze_events={};eagle_views={};censuses={}
    for record in (*_records(state),*extra):
        if type(record) is PcWorldPrayerEffect:
            world_source(record,PcWorldPrayerEffect)
            effect=record.effect;activation=record.source.activation
            if activation.instance_id in instances or activation.activation_action_id in ids:
                raise ValueError('world Prayer cannot replay or rename an already paid action')
            if type(effect) is RhyaShelterResult and effect.offer.shelter_id in departed:
                raise ValueError('a departed Rhya refuge cannot be found again under another Prayer')
            if type(effect) is RhyaHarvestResult:
                actor=activation.actor_id
                events=(*harvest.get(actor,()),effect)
                RhyaHarvestHistory(actor,events)
                harvest[actor]=events
            instances[activation.instance_id]=effect;effects.append(effect)
            ids.add(activation.activation_action_id)
        else:
            if type(record) is not PcWorldObservationProof:
                raise TypeError('world history accepts only actual paid effects and typed GM boundaries')
            if record.id in ids:raise ValueError('world observation identity was already consumed')
            if record.instance_id not in instances:
                raise ValueError('world observation needs an actual earlier owned Prayer invocation')
            effect=instances[record.instance_id];event=record.event
            world_source(event,type(event));ids.add(record.id);observations.append(record)
            if type(effect) is RhyaShelterResult and type(event) is ShelterDeparture:
                if event.shelter_id!=effect.offer.shelter_id:
                    raise ValueError('shelter observation belongs to another actual refuge')
                RhyaShelterState(effect,(event,))
                if event.shelter_id in departed:raise ValueError('the actual Rhya refuge was already left')
                departed.add(event.shelter_id);shelter_events[event.shelter_id]=(event,)
            elif type(effect) is RhyaHarvestResult and type(event) is HarvestFoodDisposition:
                if event.batch_id!=effect.offer.batch_id:
                    raise ValueError('Harvest observation cannot borrow a different invocation food batch')
                actor=effect.source.activation.actor_id;events=(*harvest[actor],event)
                RhyaHarvestHistory(actor,events);harvest[actor]=events
            elif type(effect) is WindsPrayerResult and type(event) in (ShipSight,ShipVoyageCompletion,ShipBecalmingRelease):
                events=(*wind_events.get(record.instance_id,()),event)
                WindsPrayerState(effect,_current(state,effect.source),events)
                wind_events[record.instance_id]=events
            elif type(effect) is ShacklesTruthResult and type(event) is GazeFact:
                events=(*gaze_events.get(record.instance_id,()),event)
                ShacklesTruthState(effect,_current(state,effect.source),events)
                gaze_events[record.instance_id]=events
            elif type(effect) is EaglesEyesResult and type(event) is EagleViewFact:
                EaglesEyesState(effect,_current(state,effect.source),event)
                eagle_views[record.instance_id]=event
            elif type(effect) is RhyaChildrenResult and type(event) is LivingCensus:
                RhyaChildrenState(effect,_current(record.source,effect.source),record.source.battlefield,event)
                censuses[record.instance_id]=event
            else:raise ValueError('GM world boundary does not belong to this concrete Prayer effect')
    invocations=WorldPrayerInvocations(tuple(effects))
    latest_commands={}
    for row in effects:
        if type(row) is LordOfTheWildResult and row.accepted_order_id is not None:
            latest_commands[row.order.beast_id]=row
    from towr.domain.pc_beast_command_models import pc_beast_commands
    combat_commands={row.instance_id for row in pc_beast_commands(state)}
    world=_world(state) if latest_commands else None
    def command_active(row):
        offer=next(offer for offer in world.beast_orders if offer.beast_id==row.order.beast_id
            and offer.intended_order_id==row.order.intended_order_id)
        return (row.source.activation.instance_id in combat_commands if offer.combat_goal is not None
            else _current(state,row.source).active)
    return dict(invocations=invocations,observations=tuple(observations),
        commands=tuple(row for row in effects if type(row) is LordOfTheWildResult),
        active_commands=tuple(row for row in latest_commands.values() if command_active(row)),
        shelters=tuple(RhyaShelterState(row,shelter_events.get(row.offer.shelter_id,()))
            for row in effects if type(row) is RhyaShelterResult),
        harvests=tuple(RhyaHarvestHistory(actor,events) for actor,events in harvest.items()),
        senses=tuple(row for row in effects if type(row) is RhyaChildrenResult),
        current_senses=tuple(RhyaChildrenState(row,_current(state,row.source),state.battlefield,
            censuses.get(row.source.activation.instance_id,row.census))
            for row in effects if type(row) is RhyaChildrenResult),
        winds=tuple(WindsPrayerState(row,_current(state,row.source),wind_events.get(row.source.activation.instance_id,()))
            for row in effects if type(row) is WindsPrayerResult),
        appearances=tuple(row for row in effects if type(row) is RichManPrayerResult and _current(state,row.source).active),
        truths=tuple(ShacklesTruthState(row,_current(state,row.source),gaze_events.get(row.source.activation.instance_id,()))
            for row in effects if type(row) is ShacklesTruthResult),
        eagles=tuple(EaglesEyesState(row,_current(state,row.source),eagle_views.get(row.source.activation.instance_id,row.initial_view))
            for row in effects if type(row) is EaglesEyesResult))


@dataclass(frozen=True,slots=True)
class PcPrayerWorldContext:
    source:'PcMeleeState'
    initial:FaithWorldContext|None=field(init=False)
    invocations:WorldPrayerInvocations=field(init=False)
    observations:tuple[PcWorldObservationProof,...]=field(init=False)
    commands:tuple[LordOfTheWildResult,...]=field(init=False)
    active_commands:tuple[LordOfTheWildResult,...]=field(init=False)
    shelters:tuple[RhyaShelterState,...]=field(init=False)
    harvests:tuple[RhyaHarvestHistory,...]=field(init=False)
    senses:tuple[RhyaChildrenResult,...]=field(init=False)
    current_senses:tuple[RhyaChildrenState,...]=field(init=False)
    winds:tuple[WindsPrayerState,...]=field(init=False)
    appearances:tuple[RichManPrayerResult,...]=field(init=False)
    truths:tuple[ShacklesTruthState,...]=field(init=False)
    eagles:tuple[EaglesEyesState,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('world queries require the actual full native frame, not free-standing receipts')
        context=None if self.source.source.battlefield is None else self.source.source.battlefield.faith_context
        world=None if context is None else context.world
        if world is not None:world_source(world,FaithWorldContext)
        object.__setattr__(self,'initial',world)
        for name,value in _fold(self.source).items():object.__setattr__(self,name,value)


def pc_prayer_world_context(state)->PcPrayerWorldContext:return PcPrayerWorldContext(state)
