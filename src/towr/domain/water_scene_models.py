"""C60 finite GM water geography and conditional physical consequences.

PG1.4 III71, V115–116, VII144. No source predicts a Test result, creates a
future body, or assigns the example drowning Hazard to unspecified water.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_patient_models import MiraclePatientSource
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.spatial_models import ZoneGraph
from towr.domain.test_models import Skill


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('water sources require exact nonempty identifiers')


def _tuple(values,kind):
    if type(values) is not tuple or any(type(row) is not kind for row in values):
        raise TypeError('water sources retain exact immutable typed collections')
    for row in values:
        if replace(row)!=row:raise ValueError('water source changed its canonical fields')


class WaterHazardKind(str,Enum):
    PURE_DROWNING='pure_drowning'
    OTHER_WATER='other_water'


class WaterHazardScope(str,Enum):
    IMMERSION='immersion'
    SURFACE_AND_IMMERSION='surface_and_immersion'


class WaterHazardFrequency(str,Enum):
    CROSSING='crossing'
    END_OWN_TURN='end_own_turn'


class WaterRescuePhase(str,Enum):
    START_OWN_TURN='start_own_turn'
    END_OWN_TURN='end_own_turn'


@dataclass(frozen=True,slots=True)
class WaterZoneFact:
    id:str
    gm_confirmation_id:str
    zone_id:str
    open_water:bool
    initial_dry_actor_ids:tuple[str,...]=()

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.zone_id):_id(value)
        if type(self.open_water) is not bool:raise TypeError('open water is an explicit GM fact')
        if type(self.initial_dry_actor_ids) is not tuple:
            raise TypeError('initial dry positions require actual immutable actor IDs')
        for actor in self.initial_dry_actor_ids:_id(actor)
        if len(set(self.initial_dry_actor_ids))!=len(self.initial_dry_actor_ids):
            raise ValueError('initial dry positions cannot repeat an actor')


@dataclass(frozen=True,slots=True)
class WaterSwimmingTest:
    required_successes:int
    failure_destination_zone_id:str

    def __post_init__(self):
        if type(self.required_successes) is not int or self.required_successes<1:
            raise ValueError('a concrete swimming Test requires a positive success threshold')
        _id(self.failure_destination_zone_id)


@dataclass(frozen=True,slots=True)
class WaterPassageFact:
    id:str
    gm_confirmation_id:str
    origin_zone_id:str
    destination_zone_id:str
    water_zone_id:str
    swimmable:bool
    swimming_test:WaterSwimmingTest|None=None
    dry:bool=False

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.origin_zone_id,
                self.destination_zone_id,self.water_zone_id):_id(value)
        if self.origin_zone_id==self.destination_zone_id:
            raise ValueError('a water passage names two different adjacent Zones')
        ends=(self.origin_zone_id,self.destination_zone_id)
        if self.water_zone_id not in ends:raise ValueError('the declared water Zone belongs to this edge')
        if type(self.swimmable) is not bool:raise TypeError('swimming permission is an explicit GM fact')
        if type(self.dry) is not bool:raise TypeError('dry passage requires exact GM confirmation')
        if self.dry and (self.swimmable or self.swimming_test is not None):
            raise ValueError('one directed passage must describe either dry ground or water traversal')
        if self.swimming_test is not None:
            if type(self.swimming_test) is not WaterSwimmingTest or replace(self.swimming_test)!=self.swimming_test:
                raise TypeError('water passage retains its exact concrete swimming Test')
            if not self.swimmable:raise ValueError('a forbidden swim cannot carry a Test permission')
            if self.swimming_test.failure_destination_zone_id not in ends:
                raise ValueError('a failed swim ends at one actual endpoint of its own edge')


@dataclass(frozen=True,slots=True)
class WaterHazardFact:
    id:str
    gm_confirmation_id:str
    water_zone_id:str
    kind:WaterHazardKind
    scope:WaterHazardScope
    frequency:WaterHazardFrequency
    avoidance_skill:Skill
    rating:int
    failure_causes_wound:bool
    failure_conditions:tuple[Condition,...]=()
    profile_defeat_disposition:NpcDefeatDisposition|None=field(default=None,kw_only=True)

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.water_zone_id):_id(value)
        for value,kind in ((self.kind,WaterHazardKind),(self.scope,WaterHazardScope),
                (self.frequency,WaterHazardFrequency),(self.avoidance_skill,Skill)):
            if type(value) is not kind:raise TypeError('water Hazard retains its exact source classification and Skill')
        if type(self.rating) is not int or self.rating<1:
            raise ValueError('water Hazard requires its positive GM rating')
        if type(self.failure_causes_wound) is not bool:
            raise TypeError('water Hazard keeps its actual GM Wound consequence')
        if (type(self.failure_conditions) is not tuple
                or any(type(row) is not Condition for row in self.failure_conditions)
                or len(set(self.failure_conditions))!=len(self.failure_conditions)):
            raise TypeError('water Hazard keeps its exact distinct failure Conditions')
        if not self.failure_causes_wound and not self.failure_conditions:
            raise ValueError('a concrete water Hazard must retain at least one actual consequence')
        if self.profile_defeat_disposition is not None:
            if type(self.profile_defeat_disposition) is not NpcDefeatDisposition:
                raise TypeError('water Hazard profile defeat keeps the actual C50 disposition')
            if self.profile_defeat_disposition not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
                raise ValueError('water Hazard cannot invent surrender or disarming')


@dataclass(frozen=True,slots=True)
class ManannRescueEvent:
    id:str
    gm_confirmation_id:str
    actor_id:str|None
    context_id:str
    round_number:int
    phase:WaterRescuePhase
    origin_zone_id:str
    destination_zone_ids:tuple[str,...]
    body_source:MiraclePatientSource|None=field(default=None,kw_only=True)
    destination_path_ids:tuple[str,...]=field(default=(),kw_only=True)

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.context_id,self.origin_zone_id):_id(value)
        if self.actor_id is not None:_id(self.actor_id)
        if (self.actor_id is None)==(self.body_source is None):
            raise ValueError('a rescue selects one initial actor or one typed actual future body source')
        if self.body_source is not None:
            if type(self.body_source) is not MiraclePatientSource or replace(self.body_source)!=self.body_source:
                raise TypeError('a rescue retains the actual C56 body identity permission')
        if type(self.round_number) is not int or self.round_number<1:
            raise ValueError('a rescue names one positive actual round')
        if type(self.phase) is not WaterRescuePhase:raise TypeError('a rescue names its exact own-turn phase')
        if type(self.destination_zone_ids) is not tuple or not self.destination_zone_ids:
            raise TypeError('a rescue keeps its nonempty adjacent physical route')
        for value in self.destination_zone_ids:_id(value)
        if len(set(self.destination_zone_ids))!=len(self.destination_zone_ids):
            raise ValueError('a rescue cannot invent a cyclic current route')
        if type(self.destination_path_ids) is not tuple:
            raise TypeError('a rescue retains exact selected physical path identifiers')
        for value in self.destination_path_ids:_id(value)
        if self.destination_path_ids and len(self.destination_path_ids)!=len(self.destination_zone_ids):
            raise ValueError('a rescue selects one actual physical path per declared edge')
        if self.origin_zone_id in self.destination_zone_ids and not (
                self.destination_zone_ids==(self.origin_zone_id,) and self.destination_path_ids):
            raise ValueError('within-Zone rescue movement requires its explicit actual physical path')


@dataclass(frozen=True,slots=True)
class WaterScene:
    zones:tuple[WaterZoneFact,...]=()
    passages:tuple[WaterPassageFact,...]=()
    hazards:tuple[WaterHazardFact,...]=()
    rescues:tuple[ManannRescueEvent,...]=()

    def __post_init__(self):
        for values,kind in ((self.zones,WaterZoneFact),(self.passages,WaterPassageFact),
                (self.hazards,WaterHazardFact),(self.rescues,ManannRescueEvent)):_tuple(values,kind)
        ids=tuple(row.id for values in (self.zones,self.passages,self.hazards,self.rescues) for row in values)
        if len(set(ids))!=len(ids):raise ValueError('each concrete water source has one unique identity')
        water_ids=tuple(row.zone_id for row in self.zones)
        if len(set(water_ids))!=len(water_ids):raise ValueError('each water Zone has one concrete GM fact')
        dry_actors=tuple(actor for row in self.zones for actor in row.initial_dry_actor_ids)
        if len(set(dry_actors))!=len(dry_actors):raise ValueError('one initial dry Zone per actual actor')
        routes=tuple((row.origin_zone_id,row.destination_zone_id) for row in self.passages)
        if len(set(routes))!=len(routes):raise ValueError('each directed water edge has one GM permission')
        if any(row.water_zone_id not in water_ids for row in (*self.passages,*self.hazards)):
            raise ValueError('water passage/Hazard requires its declared water Zone')

    def validate_geometry(self,graph):
        if type(graph) is not ZoneGraph:raise TypeError('water geometry requires the actual scene Zone graph')
        if replace(self)!=self:raise ValueError('water scene changed its complete canonical source')
        for row in self.zones:
            if not graph.contains(row.zone_id):raise ValueError('water fact names an unknown Zone')
        for row in self.passages:
            if not graph.are_adjacent(row.origin_zone_id,row.destination_zone_id):
                raise ValueError('water passage must follow an actual adjacent scene edge')
        for row in self.rescues:
            first=row.origin_zone_id
            for last in row.destination_zone_ids:
                if not graph.are_adjacent(first,last) and not (first==last and row.destination_path_ids):
                    raise ValueError('rescue must follow every actual adjacent scene edge')
                first=last

    def validate_actors(self,actual,offers=()):
        if replace(self)!=self:raise ValueError('water scene changed its complete canonical source')
        if any(actor not in actual for row in self.zones for actor in row.initial_dry_actor_ids):
            raise ValueError('initial dry position requires an actual initial actor')
        for row in self.rescues:
            if row.actor_id is not None:
                if row.actor_id not in actual:raise ValueError('rescue initial actor must actually belong to this scenario')
            else:
                row.body_source.validate_actors(actual)
                row.body_source.validate_offers(offers)

    def validate_world(self,world):
        """An event references its own explicit drift source, not a rider's."""
        if not self.rescues:return
        if world is None:raise ValueError('actual Manann rescue events require their concrete drift context')
        from towr.domain.faith_world_context_models import FaithWorldContext
        if type(world) is not FaithWorldContext or replace(world)!=world:
            raise TypeError('water rescue retains its exact complete actual GM world context')
        for event in self.rescues:
            matching=tuple(row for row in world.manann_water if row.context_id==event.context_id
                and row.actor_id==event.actor_id and row.body_source==event.body_source)
            if len(matching)!=1 or not matching[0].cast_adrift:
                raise ValueError('rescue must bind its own actual initial/future-body drift source')
            if matching[0].nearest_rescue_destination_id!=event.destination_zone_ids[-1]:
                raise ValueError('rescue route must reach the GM-confirmed nearest boat or dry land')
