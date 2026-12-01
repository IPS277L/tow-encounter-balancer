"""Concrete GM physical outcomes for a refused forced Portal route.

These are conditional scene facts, never a future Test result or an order for
a particular fighter. The native owner binds the actual body and geometry.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import NpcDefeatDisposition


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('forced Portal facts require exact nonempty identifiers')


class PortalForcedPhase(str,Enum):
    FALL='fall'
    COMPULSORY_LANDING='compulsory_landing'


class PortalForcedHazardKind(str,Enum):
    FALL='fall'
    ENVIRONMENTAL='environmental'


@dataclass(frozen=True,slots=True)
class PortalForcedHazardFact:
    id:str
    gm_confirmation_id:str
    kind:PortalForcedHazardKind
    rating:int
    failure_causes_wound:bool
    failure_conditions:tuple[Condition,...]=()
    profile_defeat_disposition:NpcDefeatDisposition|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _id(self.id);_id(self.gm_confirmation_id)
        if type(self.kind) is not PortalForcedHazardKind:
            raise TypeError('forced-route Hazard retains its actual fall/environmental source kind')
        if type(self.rating) is not int or self.rating<0:
            raise ValueError('an actual forced-route Hazard needs its nonnegative GM rating')
        if type(self.failure_causes_wound) is not bool:
            raise TypeError('a forced-route Hazard keeps its actual Wound consequence')
        if (type(self.failure_conditions) is not tuple
                or any(type(row) is not Condition for row in self.failure_conditions)
                or len(set(self.failure_conditions))!=len(self.failure_conditions)):
            raise TypeError('a forced-route Hazard keeps its exact distinct failure Conditions')
        if self.profile_defeat_disposition is not None:
            if type(self.profile_defeat_disposition) is not NpcDefeatDisposition:
                raise TypeError('forced-route Hazard profile outcome requires its exact GM disposition')
            if self.profile_defeat_disposition not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
                raise ValueError('an environmental Hazard cannot invent disarming or surrender')


@dataclass(frozen=True,slots=True)
class PortalForcedRouteOutcome:
    id:str
    gm_confirmation_id:str
    boundary_id:str
    route_id:str
    phase:PortalForcedPhase
    blocked_zone_id:str
    resolution_zone_ids:tuple[str,...]
    resolution_path_ids:tuple[str,...]
    hazard:PortalForcedHazardFact|None=None

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.boundary_id,self.route_id,self.blocked_zone_id):_id(value)
        if type(self.phase) is not PortalForcedPhase:
            raise TypeError('forced Portal outcome requires its exact physical phase')
        for values in (self.resolution_zone_ids,self.resolution_path_ids):
            if type(values) is not tuple:raise TypeError('forced outcome retains its exact physical route')
            for value in values:_id(value)
            if len(set(values))!=len(values):raise ValueError('forced outcome cannot invent a cyclic landing route')
        if len(self.resolution_zone_ids)!=len(self.resolution_path_ids):
            raise ValueError('each actual fallback edge retains its physical path identifier')
        if self.hazard is not None:
            if type(self.hazard) is not PortalForcedHazardFact or replace(self.hazard)!=self.hazard:
                raise TypeError('forced outcome retains its exact concrete GM Hazard')

    @property
    def destination_zone_id(self):
        return self.resolution_zone_ids[-1] if self.resolution_zone_ids else self.blocked_zone_id
