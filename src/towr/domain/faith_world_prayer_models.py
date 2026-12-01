"""Concrete world Prayer results and finite state, PG1.4 VII141–148.

World sources are GM facts, not commands executed from text. These receipts
retain real paid actions and canonical Tests. Movement, actor admission,
duration windows and Fate-pool mutation remain with their native owners.
"""
from dataclasses import dataclass, field
from enum import Enum

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_effect_source_models import (
    PaidPrayerEffectSource, validate_paid_prayer_effect_source, paid_prayer_slot_key,
)
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.faith_world_models import (
    world_id, world_ids, world_source, BeastOrderFacts, NaturalShelterOffer, ShelterDeparture,
    HarvestOffer, HarvestFood, HarvestFoodDisposition, LivingCensus, LivingIndividual, LivingPresenceKnowledge,
    ShipFacts, ShipSight, ShipVoyageCompletion, ShipBecalmingRelease, SocialSetting,
    GazeFact, SpeechKind, EagleViewFact, WorldSessionStart, RanaldGameFact, RanaldGameOutcome,
)
from towr.domain.pc_battlefield_models import battlefield_range, _zone_distance
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill


def _paid(source, prayer, *, self_target=False):
    validate_paid_prayer_effect_source(source)
    if source.activation.prayer_id is not prayer or not source.active:
        raise ValueError('world Prayer requires its own effective actual paid invocation')
    if self_target and source.activation.target_ids != (source.activation.actor_id,):
        raise ValueError('this world Prayer affects its actual praying owner')


def _current(original, current):
    validate_paid_prayer_effect_source(current)
    if (current.payment != original.payment
            or current.activation_battlefield != original.activation_battlefield
            or current.observance.entries[:len(original.observance.entries)] != original.observance.entries):
        raise ValueError('ongoing world Prayer cannot replace its paid source or rewind known observance')


def _test(result, actor):
    world_source(result, PrayerTestResult)
    if result.source.actor_id != actor or result.source.skill is not Skill.WILLPOWER:
        raise ValueError('world Prayer requires its owner actual Willpower Test')


@dataclass(frozen=True, slots=True)
class LordOfTheWildResult:
    source: PaidPrayerEffectSource
    order: BeastOrderFacts
    willpower: PrayerTestResult
    accepted_order_id: str | None = field(init=False)

    def __post_init__(self):
        _paid(self.source, PrayerId.LORD_OF_THE_WILD)
        world_source(self.order, BeastOrderFacts)
        _test(self.willpower, self.source.activation.actor_id)
        if self.source.activation.target_ids != (self.order.beast_id,):
            raise ValueError('Lord of the Wild commands its actual chosen beast')
        if (self.order.complication_applied
                and self.order.complication_test_id != self.willpower.source.test.id):
            raise ValueError('beast misunderstanding belongs to another actual Willpower Test')
        legal = (self.order.within_understanding and not self.order.great_danger
            and not self.order.far_from_hunting_grounds)
        object.__setattr__(self,'accepted_order_id', self.order.interpreted_order_id
            if legal and self.willpower.test.effective_successes > 0 else None)


@dataclass(frozen=True, slots=True)
class RhyaShelterResult:
    source: PaidPrayerEffectSource
    offer: NaturalShelterOffer

    def __post_init__(self):
        _paid(self.source, PrayerId.RHYAS_SHELTER, self_target=True)
        world_source(self.offer, NaturalShelterOffer)
        if self.offer.actor_id != self.source.activation.actor_id or not self.offer.in_wilderness:
            raise ValueError('Rhya Shelter requires this owner actual wilderness refuge offer')


@dataclass(frozen=True, slots=True)
class RhyaShelterState:
    prayer: RhyaShelterResult
    departures: tuple[ShelterDeparture,...] = ()
    available_for_rest: bool = field(init=False)
    rediscoverable: bool = field(init=False)

    def __post_init__(self):
        world_source(self.prayer, RhyaShelterResult)
        if type(self.departures) is not tuple or len(self.departures) > 1:
            raise ValueError('one actual departure ends this particular Rhya refuge')
        for departure in self.departures:
            world_source(departure, ShelterDeparture)
            if (departure.actor_id != self.prayer.offer.actor_id
                    or departure.shelter_id != self.prayer.offer.shelter_id
                    or departure.destination_location_id == self.prayer.offer.location_id):
                raise ValueError('shelter departure must actually leave this owner refuge')
        object.__setattr__(self,'available_for_rest', not self.departures)
        object.__setattr__(self,'rediscoverable', not self.departures)


@dataclass(frozen=True, slots=True)
class RhyaHarvestResult:
    source: PaidPrayerEffectSource
    offer: HarvestOffer

    def __post_init__(self):
        _paid(self.source, PrayerId.RHYAS_HARVEST, self_target=True)
        world_source(self.offer, HarvestOffer)
        if self.offer.actor_id != self.source.activation.actor_id:
            raise ValueError('Rhya Harvest keeps its actual owner and soil-touch source')


@dataclass(frozen=True, slots=True)
class HarvestStock:
    batch_id: str
    food: HarvestFood
    remaining: int

    def __post_init__(self):
        world_id(self.batch_id,'Harvest stock batch')
        world_source(self.food, HarvestFood)
        if type(self.remaining) is not int or not 0 <= self.remaining <= self.food.quantity:
            raise ValueError('Harvest stock cannot invent, restore or over-consume physical food')


@dataclass(frozen=True, slots=True)
class RhyaHarvestHistory:
    actor_id: str
    events: tuple[RhyaHarvestResult | HarvestFoodDisposition,...] = ()
    stock: tuple[HarvestStock,...] = field(init=False)
    may_invoke_again: bool = field(init=False)

    def __post_init__(self):
        world_id(self.actor_id,'Harvest owner')
        if type(self.events) is not tuple:
            raise TypeError('Harvest history retains ordered actual creation and disposition receipts')
        stock={}; remaining={}; batches=set(); ids=set(); prayers=set(); slots=set(); actions=set(); rounds={}
        for event in self.events:
            if type(event) is RhyaHarvestResult:
                world_source(event, RhyaHarvestResult)
                invocation=event.source.activation
                slot=paid_prayer_slot_key(event.source)
                action=(invocation.battle_id,invocation.actor_id,invocation.activation_action_id)
                if (event.offer.actor_id != self.actor_id or event.offer.batch_id in batches
                        or invocation.instance_id in prayers or slot in slots or action in actions):
                    raise ValueError('Harvest cannot reuse another owner, food batch or paid action')
                if invocation.activation_round < rounds.get(invocation.battle_id,0):
                    raise ValueError('Harvest invocations retain their actual combat-round order')
                if any(remaining.values()):
                    raise ValueError('Rhya will not answer again until all earlier food is consumed or returned')
                batches.add(event.offer.batch_id); prayers.add(invocation.instance_id); slots.add(slot); actions.add(action)
                rounds[invocation.battle_id]=invocation.activation_round
                for food in event.offer.food:
                    if food.id in stock:
                        raise ValueError('a new Harvest cannot recreate an existing physical food identity')
                    stock[food.id]=(event.offer.batch_id,food)
                    remaining[food.id]=food.quantity
            else:
                world_source(event, HarvestFoodDisposition)
                if event.id in ids or event.food_id not in stock:
                    raise ValueError('food disposition is replayed or refers to absent Harvest stock')
                batch,food=stock[event.food_id]
                if event.batch_id != batch or event.quantity > remaining[event.food_id]:
                    raise ValueError('food disposition cannot borrow another batch or exceed actual remaining stock')
                ids.add(event.id); remaining[event.food_id]-=event.quantity
        object.__setattr__(self,'stock',tuple(HarvestStock(batch,food,remaining[key]) for key,(batch,food) in stock.items()))
        object.__setattr__(self,'may_invoke_again', not any(remaining.values()))


@dataclass(frozen=True, slots=True)
class RhyaChildrenResult:
    source: PaidPrayerEffectSource
    census: LivingCensus
    willpower: PrayerTestResult | None = None
    sensed: tuple[LivingIndividual,...] = field(init=False)
    knowledge: tuple[LivingPresenceKnowledge,...] = field(init=False)

    def __post_init__(self):
        _paid(self.source, PrayerId.RHYAS_CHILDREN, self_target=True)
        world_source(self.census, LivingCensus)
        extra=0
        actor=self.source.activation.actor_id
        if self.willpower is not None:
            _test(self.willpower,actor)
            extra=self.willpower.test.effective_successes
        sensed=_sensed_living(self.census,self.source.activation_battlefield,actor,extra)
        object.__setattr__(self,'sensed',tuple(sensed))
        object.__setattr__(self,'knowledge',tuple(LivingPresenceKnowledge(
            item.species,item.zone_id,item.location_id) for item in sensed))


def _sensed_living(census,field,actor,extra):
    world_source(census,LivingCensus)
    world_source(field,PcBattlefieldState)
    origin=field.spatial.placement_for(actor).zone_id
    zones=set()
    for zone in field.spatial.graph.zone_ids:
        try:
            if _zone_distance(field.spatial.graph,origin,zone)<=extra:zones.add(zone)
        except ValueError:pass
    if not zones<=set(census.complete_zone_ids):
        raise ValueError('Rhya Children requires a real complete census for every sensed Zone')
    close={second if first==actor else first for first,second in field.close_pairs if actor in (first,second)}
    sensed=[]
    for item in census.individuals:
        if not field.spatial.graph.contains(item.zone_id):
            raise ValueError('living census cannot invent a Zone outside the actual scene')
        placed=next((row for row in field.spatial.placements if row.entity_id==item.id),None)
        if placed is not None and placed.zone_id!=item.zone_id:
            raise ValueError('living census cannot change an actual known current position')
        if item.zone_id in zones or item.id in close:sensed.append(item)
    return tuple(sensed)


@dataclass(frozen=True,slots=True)
class RhyaChildrenState:
    original:RhyaChildrenResult
    current_source:PaidPrayerEffectSource
    current_battlefield:PcBattlefieldState
    census:LivingCensus
    sensed:tuple[LivingIndividual,...]=field(init=False)
    knowledge:tuple[LivingPresenceKnowledge,...]=field(init=False)
    active:bool=field(init=False)

    def __post_init__(self):
        world_source(self.original,RhyaChildrenResult)
        _current(self.original.source,self.current_source)
        world_source(self.current_battlefield,PcBattlefieldState)
        if (self.current_battlefield.spatial.graph!=self.original.source.activation_battlefield.spatial.graph
                or self.current_battlefield.spatial.round_number<self.original.source.activation.activation_round):
            raise ValueError('current Rhya perception must retain the actual scene and cannot rewind its invocation')
        extra=0 if self.original.willpower is None else self.original.willpower.test.effective_successes
        sensed=_sensed_living(self.census,self.current_battlefield,self.original.source.activation.actor_id,extra)
        active=self.current_source.active
        object.__setattr__(self,'active',active)
        object.__setattr__(self,'sensed',sensed if active else ())
        object.__setattr__(self,'knowledge',tuple(LivingPresenceKnowledge(item.species,item.zone_id,item.location_id)
            for item in sensed) if active else ())


class WindsMode(str, Enum):
    FAIR='fair'
    FOUL='foul'


@dataclass(frozen=True, slots=True)
class WindsPrayerResult:
    source: PaidPrayerEffectSource
    ship: ShipFacts
    mode: WindsMode
    sight: ShipSight | None = None

    def __post_init__(self):
        _paid(self.source, PrayerId.WINDS_FAIR_AND_FOUL)
        world_source(self.ship, ShipFacts)
        actor=self.source.activation.actor_id
        if self.source.activation.target_ids != (self.ship.ship_id,) or type(self.mode) is not WindsMode:
            raise ValueError('Winds Prayer requires its actual chosen boat and exact mode')
        if self.mode is WindsMode.FAIR:
            if actor not in self.ship.blessing_access_actor_ids or self.sight is not None:
                raise ValueError('Fair Winds requires real boat-blessing access, not a substituted sight trigger')
        else:
            world_source(self.sight, ShipSight)
            if self.sight.observer_id != actor or self.sight.ship_id != self.ship.ship_id or not self.sight.visible:
                raise ValueError('Foul Winds requires the chosen ship to be actually visible')


@dataclass(frozen=True, slots=True)
class WindsPrayerState:
    prayer: WindsPrayerResult
    current_source: PaidPrayerEffectSource
    events: tuple[ShipSight | ShipVoyageCompletion | ShipBecalmingRelease,...] = ()
    active: bool = field(init=False)
    wind_travel_blocked_by_prayer: bool = field(init=False)
    all_propulsion_blocked_by_prayer: bool = field(init=False)
    natural_events_protected: bool = field(init=False)
    natural_voyage_prompt: bool = field(init=False)

    def __post_init__(self):
        world_source(self.prayer, WindsPrayerResult)
        _current(self.prayer.source,self.current_source)
        if type(self.events) is not tuple:
            raise TypeError('Winds Prayer retains its actual ordered voyage/sight/expiry boundaries')
        seen=set(); ended=False; visible=True; lost=None
        if self.prayer.sight is not None:seen.add(self.prayer.sight.id)
        for event in self.events:
            if type(event) not in (ShipSight,ShipVoyageCompletion,ShipBecalmingRelease):
                raise TypeError('Winds state accepts only actual typed ship boundaries')
            world_source(event,type(event))
            if event.id in seen or event.ship_id != self.prayer.ship.ship_id or ended:
                raise ValueError('ship boundary is replayed, foreign or follows actual Prayer expiry')
            seen.add(event.id)
            if self.prayer.mode is WindsMode.FAIR:
                if type(event) is not ShipVoyageCompletion or event.voyage_id != self.prayer.ship.next_voyage_id:
                    raise ValueError('Fair Winds ends with this boat actual next voyage')
                ended=True
            elif type(event) is ShipSight:
                if event.observer_id != self.prayer.source.activation.actor_id:
                    raise ValueError('ship line of sight belongs to another actual observer')
                if visible and not event.visible:lost=event.id
                if event.visible:lost=None
                visible=event.visible
            elif type(event) is ShipBecalmingRelease:
                if visible or lost is None or event.lost_sight_source_id != lost:
                    raise ValueError('becalming release must retain its actual latest loss of sight and minimum hour')
                ended=True
            else:
                raise ValueError('Foul Winds is not released by merely completing a voyage')
        active=self.current_source.active and not ended
        foul=active and self.prayer.mode is WindsMode.FOUL
        object.__setattr__(self,'active',active)
        object.__setattr__(self,'wind_travel_blocked_by_prayer',foul)
        object.__setattr__(self,'all_propulsion_blocked_by_prayer',foul and self.prayer.ship.purely_wind_driven)
        object.__setattr__(self,'natural_events_protected',active and self.prayer.mode is WindsMode.FAIR)
        object.__setattr__(self,'natural_voyage_prompt',active and self.prayer.mode is WindsMode.FAIR)


@dataclass(frozen=True, slots=True)
class RichManPrayerResult:
    source: PaidPrayerEffectSource
    setting: SocialSetting
    additional_ally_ids: tuple[str,...] = ()
    willpower: PrayerTestResult | None = None
    appearance_actor_ids: tuple[str,...] = field(init=False)

    def __post_init__(self):
        _paid(self.source, PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF, self_target=True)
        world_source(self.setting,SocialSetting)
        world_ids(self.additional_ally_ids,'additional disguised ally')
        actor=self.source.activation.actor_id
        capacity=0
        if self.willpower is not None:
            _test(self.willpower,actor); capacity=self.willpower.test.effective_successes
        if actor in self.additional_ally_ids or len(self.additional_ally_ids)>capacity:
            raise ValueError('each actual Willpower success adds at most one different ally')
        field=self.source.activation_battlefield
        owner=field.spatial.placement_for(actor)
        for ally in self.additional_ally_ids:
            if (field.spatial.placement_for(ally).side_id != owner.side_id
                    or battlefield_range(field,actor,ally) not in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT)):
                raise ValueError('the disguise can extend only to actual allies within Short Range')
        object.__setattr__(self,'appearance_actor_ids',(actor,*self.additional_ally_ids))


@dataclass(frozen=True, slots=True)
class ShacklesTruthResult:
    source: PaidPrayerEffectSource
    gaze: GazeFact

    def __post_init__(self):
        _paid(self.source,PrayerId.SHACKLES_OF_TRUTH)
        world_source(self.gaze,GazeFact)
        actor=self.source.activation.actor_id
        if self.gaze.observer_id != actor or self.source.activation.target_ids != (self.gaze.target_id,):
            raise ValueError('Shackles of Truth retains its actual targeted gaze')
        if battlefield_range(self.source.activation_battlefield,actor,self.gaze.target_id) not in (
                RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT):
            raise ValueError('Shackles of Truth initially targets actual Short Range')


@dataclass(frozen=True, slots=True)
class ShacklesTruthState:
    prayer: ShacklesTruthResult
    current_source: PaidPrayerEffectSource
    gaze_events: tuple[GazeFact,...] = ()
    active: bool = field(init=False)

    def __post_init__(self):
        world_source(self.prayer,ShacklesTruthResult)
        _current(self.prayer.source,self.current_source)
        if type(self.gaze_events) is not tuple:
            raise TypeError('Shackles retains actual immutable gaze-continuity facts')
        initial=self.prayer.gaze; held=initial.held; seen={initial.id}
        for event in self.gaze_events:
            world_source(event,GazeFact)
            if (event.id in seen or (event.connection_id,event.observer_id,event.target_id) != (
                    initial.connection_id,initial.observer_id,initial.target_id)):
                raise ValueError('gaze continuity cannot replay or borrow another actual connection')
            seen.add(event.id); held=held and event.held
        object.__setattr__(self,'active',held and self.current_source.active)

    def permits_speech(self,kind:SpeechKind)->bool:
        world_source(self,ShacklesTruthState)
        if type(kind) is not SpeechKind:raise TypeError('truth query requires its actual typed speech category')
        return not self.active or kind is not SpeechKind.DIRECT_FALSEHOOD


@dataclass(frozen=True, slots=True)
class EaglesEyesResult:
    source: PaidPrayerEffectSource
    initial_view: EagleViewFact

    def __post_init__(self):
        _paid(self.source,PrayerId.EAGLES_EYES,self_target=True)
        world_source(self.initial_view,EagleViewFact)
        if self.initial_view.owner_actor_id != self.source.activation.actor_id or not self.initial_view.within_mile_confirmed:
            raise ValueError('the actual spectral eagle must remain within one mile of its current owner')


@dataclass(frozen=True, slots=True)
class EaglesEyesState:
    prayer: EaglesEyesResult
    current_source: PaidPrayerEffectSource
    view: EagleViewFact
    viewed_object_ids: tuple[str,...] = field(init=False)
    local_vision_replaced: bool = field(init=False)

    def __post_init__(self):
        world_source(self.prayer,EaglesEyesResult)
        _current(self.prayer.source,self.current_source)
        world_source(self.view,EagleViewFact)
        original=self.prayer.initial_view
        if ((self.view.eagle_id,self.view.owner_actor_id) != (original.eagle_id,original.owner_actor_id)
                or not self.view.within_mile_confirmed):
            raise ValueError('eagle viewing retains the same actual bird and a current mile-distance confirmation')
        object.__setattr__(self,'viewed_object_ids',self.view.viewed_object_ids if self.current_source.active else ())
        object.__setattr__(self,'local_vision_replaced',self.current_source.active)


def _luck_sources(observance,session,game):
    world_source(observance,FaithObservanceLedger)
    world_source(session,WorldSessionStart); world_source(game,RanaldGameFact)
    actor=observance.source.actor_id
    if (not observance.benefits_active or observance.source.access.deity is not DeityId.RANALD
            or PrayerId.RANALDS_LUCK not in observance.source.access.prayers):
        raise ValueError('Ranald Luck requires actual current Faith and the acquired Prayer')
    if (actor not in session.pc_actor_ids or game.actor_id != actor
            or game.session_id != session.session_id or game.session_start_id != session.id):
        raise ValueError('Ranald Luck requires this actual PC game at the start of this session')


@dataclass(frozen=True, slots=True)
class RanaldTemporaryFateGrant:
    observance: FaithObservanceLedger
    session: WorldSessionStart
    game: RanaldGameFact
    amount: int = field(init=False,default=1)
    burn_allowed: bool = field(init=False,default=False)

    def __post_init__(self):
        _luck_sources(self.observance,self.session,self.game)
        if self.game.outcome is not RanaldGameOutcome.WON:
            raise ValueError('temporary Fate requires the actual won game, never an assumed probability')


@dataclass(frozen=True, slots=True)
class RanaldLuckResult:
    observance: FaithObservanceLedger
    session: WorldSessionStart
    game: RanaldGameFact
    grant: RanaldTemporaryFateGrant | None = field(init=False)

    def __post_init__(self):
        _luck_sources(self.observance,self.session,self.game)
        object.__setattr__(self,'grant',RanaldTemporaryFateGrant(self.observance,self.session,self.game)
            if self.game.outcome is RanaldGameOutcome.WON else None)


@dataclass(frozen=True, slots=True)
class RanaldLuckHistory:
    results: tuple[RanaldLuckResult,...] = ()

    def __post_init__(self):
        if type(self.results) is not tuple:raise TypeError('Ranald Luck retains immutable actual session games')
        sessions=set(); games=set()
        for result in self.results:
            world_source(result,RanaldLuckResult)
            key=(result.session.session_id,result.game.actor_id)
            if key in sessions or result.game.id in games:
                raise ValueError('one PC cannot replay or rename the session-start game for another Fate point')
            sessions.add(key); games.add(result.game.id)


@dataclass(frozen=True, slots=True)
class WorldPrayerInvocations:
    results: tuple[LordOfTheWildResult | RhyaShelterResult | RhyaHarvestResult | RhyaChildrenResult |
        WindsPrayerResult | RichManPrayerResult | ShacklesTruthResult | EaglesEyesResult,...] = ()

    def __post_init__(self):
        if type(self.results) is not tuple:raise TypeError('world Prayer results retain an immutable actual sequence')
        kinds=(LordOfTheWildResult,RhyaShelterResult,RhyaHarvestResult,RhyaChildrenResult,
            WindsPrayerResult,RichManPrayerResult,ShacklesTruthResult,EaglesEyesResult)
        ids=set(); slots=set(); actions=set(); tests=set(); rounds={}
        for result in self.results:
            if type(result) not in kinds:raise TypeError('world Prayer bank accepts only its closed concrete results')
            world_source(result,type(result))
            invocation=result.source.activation
            slot=paid_prayer_slot_key(result.source)
            action=(invocation.battle_id,invocation.actor_id,invocation.activation_action_id)
            if invocation.instance_id in ids or slot in slots or action in actions:
                raise ValueError('a paid world Prayer cannot recur under another result or invocation alias')
            if invocation.activation_round < rounds.get(invocation.battle_id,0):
                raise ValueError('world Prayer receipts retain their actual combat-round order')
            willpower=getattr(result,'willpower',None)
            if willpower is not None:
                key=(willpower.source.actor_id,willpower.source.test.id)
                if key in tests:raise ValueError('a world Prayer cannot borrow an earlier actual Willpower roll')
                tests.add(key)
            ids.add(invocation.instance_id); slots.add(slot); actions.add(action)
            rounds[invocation.battle_id]=invocation.activation_round
