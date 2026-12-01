"""Explicit physical Portal boundaries; source facts contain no future Tests.

A Zone does not identify which side of a drawn line an actor occupies.
Directed routes and initial sides are GM facts, independent of combat sides.
"""
from dataclasses import dataclass,replace
from enum import Enum

from towr.domain.faith_undead_prayer_models import (
    PortalThresholdShape,PortalSide,FaithUndeadCreatureFact,
)
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_portal_forced_models import PortalForcedRouteOutcome


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Portal physical facts require exact nonempty identifiers')


def _ids(values):
    if type(values) is not tuple:raise TypeError('Portal physical identities require an exact tuple')
    for value in values:_id(value)
    if len(set(values))!=len(values):raise ValueError('Portal physical identities cannot repeat')


class PortalRouteRelation(str,Enum):
    CLEAR='clear'
    CROSSING='crossing'


@dataclass(frozen=True,slots=True)
class PortalRouteFact:
    """One directed physical path, referenced against this particular boundary.

    The same id may describe its relation to several different boundaries.
    It never stands for an event, a new actor, or a guessed within-Zone point.
    """
    id:str
    gm_confirmation_id:str
    origin_zone_id:str
    destination_zone_id:str
    relation:PortalRouteRelation
    crossing_zone_id:str|None=None
    from_side:PortalSide|None=None
    to_side:PortalSide|None=None
    crossing_order:int|None=None

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.origin_zone_id,self.destination_zone_id):_id(value)
        if type(self.relation) is not PortalRouteRelation:
            raise TypeError('Portal route relation requires its exact physical enum')
        if self.relation is PortalRouteRelation.CLEAR:
            if any(value is not None for value in (self.crossing_zone_id,self.from_side,self.to_side,self.crossing_order)):
                raise ValueError('an explicitly clear route cannot contain an invented crossing or side change')
        else:
            _id(self.crossing_zone_id)
            if (type(self.from_side) is not PortalSide or type(self.to_side) is not PortalSide
                    or self.from_side is self.to_side):
                raise ValueError('a crossing route needs its exact two different physical sides')
            if self.crossing_zone_id not in (self.origin_zone_id,self.destination_zone_id):
                raise ValueError('a one-edge crossing must occur on its actual route')
            if type(self.crossing_order) is not int or self.crossing_order<1:
                raise ValueError('a crossing keeps its actual positive GM order along this directed route')


@dataclass(frozen=True,slots=True)
class PortalBoundaryOffer:
    shape:PortalThresholdShape
    accessible_actor_ids:tuple[str,...]
    routes:tuple[PortalRouteFact,...]

    def __post_init__(self):
        if type(self.shape) is not PortalThresholdShape or not _same(self.shape,replace(self.shape)):
            raise TypeError('a Portal offer retains its actual complete GM shape')
        _ids(self.accessible_actor_ids)
        if type(self.routes) is not tuple or any(type(row) is not PortalRouteFact for row in self.routes):
            raise TypeError('a Portal offer retains its exact ordered physical route facts')
        identities=set()
        for row in self.routes:
            replace(row)
            if row.id in identities:raise ValueError('a boundary cannot duplicate or contradict one actual path relation')
            identities.add(row.id)
            if row.relation is PortalRouteRelation.CROSSING and row.crossing_zone_id not in self.shape.zone_ids:
                raise ValueError('Portal crossing lies outside its actual drawn boundary')


@dataclass(frozen=True,slots=True)
class PortalActorSideFact:
    id:str
    gm_confirmation_id:str
    boundary_id:str
    actor_id:str
    zone_id:str
    side:PortalSide

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.boundary_id,self.actor_id,self.zone_id):_id(value)
        if type(self.side) is not PortalSide:raise TypeError('Portal position retains its exact physical side')


@dataclass(frozen=True,slots=True)
class FaithPortalScene:
    gm_confirmation_id:str
    boundaries:tuple[PortalBoundaryOffer,...]=()
    undead_minds:tuple[FaithUndeadCreatureFact,...]=()
    initial_sides:tuple[PortalActorSideFact,...]=()
    forced_outcomes:tuple[PortalForcedRouteOutcome,...]=()

    def __post_init__(self):
        _id(self.gm_confirmation_id)
        for values,kind in ((self.boundaries,PortalBoundaryOffer),(self.undead_minds,FaithUndeadCreatureFact),
                (self.initial_sides,PortalActorSideFact),(self.forced_outcomes,PortalForcedRouteOutcome)):
            if type(values) is not tuple or any(type(row) is not kind for row in values):
                raise TypeError('Portal scene keeps finite exact typed source tuples')
            for row in values:
                if not _same(row,replace(row)):raise ValueError('Portal scene changed a canonical physical fact')
        boundary_ids=tuple(row.shape.boundary_id for row in self.boundaries)
        if len(set(boundary_ids))!=len(boundary_ids):raise ValueError('Portal boundaries cannot duplicate')
        if len({row.actor_id for row in self.undead_minds})!=len(self.undead_minds):
            raise ValueError('a Portal creature cannot have several initial mind classifications')
        pairs=set();ids=set(boundary_ids)
        edge_orders=set();physical_paths={};ordered_points={}
        for boundary in self.boundaries:
            for route in boundary.routes:
                path=(route.origin_zone_id,route.destination_zone_id)
                if route.id in boundary_ids or route.id in physical_paths and physical_paths[route.id]!=path:
                    raise ValueError('a shared Portal path cannot alias a boundary or change its actual endpoints')
                physical_paths[route.id]=path
                ids.add(route.id)
                if route.relation is PortalRouteRelation.CROSSING:
                    key=(route.id,route.crossing_order)
                    prior=(key,boundary.shape.boundary_id)
                    if any(old_key==key and owner!=boundary.shape.boundary_id for old_key,owner in edge_orders):
                        raise ValueError('different Portal boundaries cannot share an ambiguous directed crossing order')
                    edge_orders.add(prior)
                    ordered_points.setdefault(route.id,[]).append((route.crossing_order,route.crossing_zone_id))
        for path_id,points in ordered_points.items():
            origin,destination=physical_paths[path_id]
            if origin!=destination:
                reached=False
                for _,zone in sorted(points):
                    if reached and zone==origin:
                        raise ValueError('a one-edge Portal path cannot secretly return across a Zone boundary')
                    reached=reached or zone==destination
        for side in self.initial_sides:
            pair=(side.boundary_id,side.actor_id)
            if side.boundary_id not in boundary_ids or pair in pairs or side.id in ids:
                raise ValueError('Portal initial sides need one actual boundary/body identity')
            pairs.add(pair);ids.add(side.id)
        outcome_keys=set();hazards={}
        for outcome in self.forced_outcomes:
            key=(outcome.boundary_id,outcome.route_id,outcome.phase,outcome.blocked_zone_id)
            if outcome.id in ids or outcome.id in hazards or key in outcome_keys:
                raise ValueError('forced Portal outcomes cannot alias physical sources or conflict at one blocked route')
            ids.add(outcome.id);outcome_keys.add(key)
            if outcome.hazard is not None:
                hazard=outcome.hazard
                if hazard.id in ids or hazard.id in hazards and not _same(hazard,hazards[hazard.id]):
                    raise ValueError('forced-route Hazard cannot alias another physical object or change its actual source')
                hazards[hazard.id]=hazard
            boundary=next((row for row in self.boundaries if row.shape.boundary_id==outcome.boundary_id),None)
            route=None if boundary is None else next((row for row in boundary.routes if row.id==outcome.route_id),None)
            if (route is None or route.relation is not PortalRouteRelation.CROSSING
                    or outcome.blocked_zone_id not in (route.origin_zone_id,route.destination_zone_id)):
                raise ValueError('forced outcome must bind its actual blocked boundary/path and physical Zone')
            previous=outcome.blocked_zone_id
            for path_id,zone in zip(outcome.resolution_path_ids,outcome.resolution_zone_ids):
                if physical_paths.get(path_id)!=(previous,zone):
                    raise ValueError('forced fallback must retain every actual consecutive directed path')
                for offer in self.boundaries:
                    if previous not in offer.shape.zone_ids and zone not in offer.shape.zone_ids:continue
                    relation=next((row for row in offer.routes if row.id==path_id),None)
                    if relation is None or relation.relation is not PortalRouteRelation.CLEAR:
                        raise ValueError('forced fallback cannot bypass a boundary or retry its refused crossing')
                previous=zone

    def validate_scene(self,gm_confirmation_id,actor_ids,graph):
        """The native source owner supplies all actual bodies and real Zones."""
        _id(gm_confirmation_id);_ids(actor_ids)
        if gm_confirmation_id!=self.gm_confirmation_id:
            raise ValueError('Portal facts belong to a different actual GM scene')
        from towr.domain.spatial_models import ZoneGraph
        if type(graph) is not ZoneGraph:raise TypeError('Portal source binds the actual typed Zone graph')
        replace(graph)
        actors=set(actor_ids)
        if (any(row.shape.boundary_id in actors for row in self.boundaries)
                or any(route.id in actors for boundary in self.boundaries for route in boundary.routes)
                or any(row.id in actors or row.hazard is not None and row.hazard.id in actors
                    for row in self.forced_outcomes)):
            raise ValueError('a physical Portal boundary/path cannot alias an actual actor/body')
        if (any(row.actor_id not in actors for row in (*self.undead_minds,*self.initial_sides))
                or any(not set(row.accessible_actor_ids)<=actors for row in self.boundaries)):
            raise ValueError('Portal facts cannot invent actual world/body actors')
        for boundary in self.boundaries:
            if any(not graph.contains(zone) for zone in boundary.shape.zone_ids):
                raise ValueError('Portal shape must use actual scene Zones')
            for route in boundary.routes:
                first,second=route.origin_zone_id,route.destination_zone_id
                if (not graph.contains(first) or not graph.contains(second)
                        or first!=second and not graph.are_adjacent(first,second)):
                    raise ValueError('Portal route must be an actual local path or one adjacent Zone edge')
        if any(not graph.contains(row.zone_id) for row in self.initial_sides):
            raise ValueError('Portal initial side facts need actual scene Zones')
        if any(not graph.contains(zone) for outcome in self.forced_outcomes
                for zone in (outcome.blocked_zone_id,*outcome.resolution_zone_ids)):
            raise ValueError('forced Portal outcomes need actual scene Zones')
