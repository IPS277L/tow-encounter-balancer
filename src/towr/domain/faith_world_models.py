"""Concrete GM world sources for PG1.4 VII140–148 Faith effects.

These facts identify actual objects, access and observations. They do not
interpret commands, manufacture navigation, choose probabilities or grant
combat actions. The scene owner binds their confirmation IDs to its world.
"""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.faith_prayer_test_models import _same


def world_id(value, label):
    if type(value) is not str or not value.strip():
        raise TypeError(label + ' requires an exact nonempty identifier')


def world_ids(values, label):
    if type(values) is not tuple:
        raise TypeError(label + ' requires an immutable tuple')
    for value in values:
        world_id(value, label)
    if len(set(values)) != len(values):
        raise ValueError(label + ' cannot repeat identifiers')


def world_bool(value, label):
    if type(value) is not bool:
        raise TypeError(label + ' requires an exact GM boolean')


def world_int(value, label, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(label + ' requires an exact integer within its source bounds')


def world_source(value, kind):
    if type(value) is not kind or not _same(value, replace(value)):
        raise TypeError('world effect requires its canonical complete ' + kind.__name__)


def _identifiers(value, names):
    for name in names:
        world_id(getattr(value, name), name)


@dataclass(frozen=True, slots=True)
class BeastOrderFacts:
    gm_confirmation_id: str
    beast_id: str
    intended_order_id: str
    interpreted_order_id: str
    within_understanding: bool
    great_danger: bool
    far_from_hunting_grounds: bool
    complication_applied: bool
    complication_test_id: str | None = None

    def __post_init__(self):
        _identifiers(self, ('gm_confirmation_id','beast_id','intended_order_id','interpreted_order_id'))
        for name in ('within_understanding','great_danger','far_from_hunting_grounds','complication_applied'):
            world_bool(getattr(self,name),name)
        if not self.complication_applied and self.interpreted_order_id != self.intended_order_id:
            raise ValueError('a different interpreted order requires an actual GM Complication source')
        if self.complication_applied:
            world_id(self.complication_test_id,'actual GM-complicated Willpower Test')
        elif self.complication_test_id is not None:
            raise ValueError('a complication Test cannot be borrowed without a GM Complication')


class NaturalShelterKind(str, Enum):
    CAVE='cave'
    FALLEN_TREE='fallen_tree'
    OTHER_NATURAL='other_natural'


@dataclass(frozen=True, slots=True)
class NaturalShelterOffer:
    gm_confirmation_id: str
    shelter_id: str
    actor_id: str
    origin_location_id: str
    location_id: str
    chosen_direction_id: str
    kind: NaturalShelterKind
    walk_seconds: int
    fire_material_ids: tuple[str,...]
    in_wilderness: bool

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','shelter_id','actor_id','origin_location_id','location_id','chosen_direction_id'))
        if type(self.kind) is not NaturalShelterKind:
            raise TypeError('Rhya offers an actual natural shelter')
        world_int(self.walk_seconds,'actual walk duration')
        if self.walk_seconds >= 60:
            raise ValueError('Rhya\u2019s Shelter is less than a minute\u2019s walk away')
        world_ids(self.fire_material_ids,'actual nearby fire material')
        if not self.fire_material_ids:
            raise ValueError('Rhya shelter retains actual means of starting a fire')
        world_bool(self.in_wilderness,'actual wilderness')


@dataclass(frozen=True, slots=True)
class ShelterDeparture:
    id: str
    gm_confirmation_id: str
    actor_id: str
    shelter_id: str
    destination_location_id: str

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','actor_id','shelter_id','destination_location_id'))


class HarvestFoodKind(str, Enum):
    FRUIT='fruit'
    VEGETABLE='vegetable'
    MUSHROOM='mushroom'


@dataclass(frozen=True, slots=True)
class HarvestFood:
    id: str
    kind: HarvestFoodKind
    quantity: int

    def __post_init__(self):
        world_id(self.id,'actual harvested food')
        if type(self.kind) is not HarvestFoodKind:
            raise TypeError('Rhya Harvest creates the printed fresh plant foods')
        world_int(self.quantity,'actual food quantity',1)


@dataclass(frozen=True, slots=True)
class HarvestOffer:
    gm_confirmation_id: str
    batch_id: str
    actor_id: str
    touched_soil_id: str
    fed_actor_ids: tuple[str,...]
    handful_confirmation_id: str
    food: tuple[HarvestFood,...]

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','batch_id','actor_id','touched_soil_id','handful_confirmation_id'))
        world_ids(self.fed_actor_ids,'actual self and handful of companions')
        if self.actor_id not in self.fed_actor_ids:
            raise ValueError('Rhya Harvest feeds its praying owner as well as the confirmed companions')
        if type(self.food) is not tuple or not self.food:
            raise TypeError('Harvest retains an actual immutable nonempty food batch')
        for item in self.food:
            world_source(item,HarvestFood)
        if len({item.id for item in self.food}) != len(self.food):
            raise ValueError('one physical food stock cannot occur twice in a Harvest offer')


class FoodDispositionKind(str, Enum):
    CONSUMED='consumed'
    RETURNED_TO_EARTH='returned_to_earth'


@dataclass(frozen=True, slots=True)
class HarvestFoodDisposition:
    id: str
    gm_confirmation_id: str
    batch_id: str
    food_id: str
    quantity: int
    kind: FoodDispositionKind

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','batch_id','food_id'))
        world_int(self.quantity,'disposed food quantity',1)
        if type(self.kind) is not FoodDispositionKind:
            raise TypeError('Harvest food must actually be consumed or returned to the earth')


@dataclass(frozen=True, slots=True)
class LivingIndividual:
    id: str
    species: str
    zone_id: str
    location_id: str

    def __post_init__(self):
        _identifiers(self,('id','species','zone_id','location_id'))


@dataclass(frozen=True, slots=True)
class LivingPresenceKnowledge:
    """The learned content, without revealing the individual's source identity."""
    species: str
    zone_id: str
    location_id: str

    def __post_init__(self):
        _identifiers(self,('species','zone_id','location_id'))


@dataclass(frozen=True, slots=True)
class LivingCensus:
    gm_confirmation_id: str
    complete_zone_ids: tuple[str,...]
    individuals: tuple[LivingIndividual,...]

    def __post_init__(self):
        world_id(self.gm_confirmation_id,'actual living census')
        world_ids(self.complete_zone_ids,'GM-confirmed census coverage')
        if type(self.individuals) is not tuple:
            raise TypeError('living census retains actual immutable individuals')
        for item in self.individuals:
            world_source(item,LivingIndividual)
            if item.zone_id not in self.complete_zone_ids:
                raise ValueError('living census individual lies outside its confirmed coverage')
        if len({item.id for item in self.individuals}) != len(self.individuals):
            raise ValueError('a living individual cannot be counted twice')


@dataclass(frozen=True, slots=True)
class ShipFacts:
    gm_confirmation_id: str
    ship_id: str
    location_id: str
    next_voyage_id: str
    purely_wind_driven: bool
    blessing_access_actor_ids: tuple[str,...]

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','ship_id','location_id','next_voyage_id'))
        world_bool(self.purely_wind_driven,'actual ship propulsion')
        world_ids(self.blessing_access_actor_ids,'actual boat blessing access')


@dataclass(frozen=True, slots=True)
class ShipSight:
    id: str
    gm_confirmation_id: str
    observer_id: str
    ship_id: str
    visible: bool

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','observer_id','ship_id'))
        world_bool(self.visible,'actual current ship line of sight')


@dataclass(frozen=True, slots=True)
class ShipVoyageCompletion:
    id: str
    gm_confirmation_id: str
    ship_id: str
    voyage_id: str

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','ship_id','voyage_id'))


@dataclass(frozen=True, slots=True)
class ShipBecalmingRelease:
    id: str
    gm_confirmation_id: str
    ship_id: str
    lost_sight_source_id: str
    elapsed_minutes_since_loss: int

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','ship_id','lost_sight_source_id'))
        world_int(self.elapsed_minutes_since_loss,'actual elapsed becalming minutes')
        if self.elapsed_minutes_since_loss < 60:
            raise ValueError('a purely wind-driven vessel remains becalmed at least an hour after losing sight')


@dataclass(frozen=True, slots=True)
class SocialSetting:
    gm_confirmation_id: str
    id: str
    location_id: str
    appearance_id: str

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','id','location_id','appearance_id'))


@dataclass(frozen=True, slots=True)
class GazeFact:
    id: str
    gm_confirmation_id: str
    connection_id: str
    observer_id: str
    target_id: str
    held: bool

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','connection_id','observer_id','target_id'))
        world_bool(self.held,'actual maintained gaze')
        if self.observer_id == self.target_id:
            raise ValueError('Shackles of Truth needs the target\u2019s actual gaze')


class SpeechKind(str, Enum):
    TRUTH='truth'
    DIRECT_FALSEHOOD='direct_falsehood'
    OMISSION='omission'
    VERBAL_TRICKERY='verbal_trickery'
    SILENCE='silence'


@dataclass(frozen=True, slots=True)
class EagleViewFact:
    gm_confirmation_id: str
    eagle_id: str
    owner_actor_id: str
    owner_location_id: str
    eagle_location_id: str
    within_mile_confirmed: bool
    viewed_object_ids: tuple[str,...]

    def __post_init__(self):
        _identifiers(self,('gm_confirmation_id','eagle_id','owner_actor_id','owner_location_id','eagle_location_id'))
        world_bool(self.within_mile_confirmed,'actual mile-scale eagle distance')
        world_ids(self.viewed_object_ids,'actual eagle-view objects')


@dataclass(frozen=True, slots=True)
class WorldSessionStart:
    id: str
    gm_confirmation_id: str
    session_id: str
    pc_actor_ids: tuple[str,...]

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','session_id'))
        world_ids(self.pc_actor_ids,'actual session-start PCs')


class RanaldGameOutcome(str, Enum):
    WON='won'
    LOST='lost'
    DRAW='draw'


@dataclass(frozen=True, slots=True)
class RanaldGameFact:
    id: str
    gm_confirmation_id: str
    session_start_id: str
    session_id: str
    actor_id: str
    outcome: RanaldGameOutcome

    def __post_init__(self):
        _identifiers(self,('id','gm_confirmation_id','session_start_id','session_id','actor_id'))
        if type(self.outcome) is not RanaldGameOutcome:
            raise TypeError('Ranald\u2019s Luck requires the actual GM game outcome')
