"""Physical GM boundaries remain separate from future Portal Tests/effects."""
from dataclasses import replace
from unittest import TestCase

from towr.domain.faith_portal_scene_models import (
    FaithPortalScene,PortalBoundaryOffer,PortalRouteFact,PortalRouteRelation,PortalActorSideFact,
)
from towr.domain.faith_undead_prayer_models import PortalThresholdShape,PortalShapeKind,PortalSide,FaithUndeadCreatureFact,UndeadMind
from towr.domain.spatial_models import ZoneGraph,ZoneConnection
from towr.domain.faith_scene_models import FaithSceneContext,FaithCreatureFact


def physical_scene():
    shape=PortalThresholdShape('actual:circle','gm:shape',PortalShapeKind.CIRCLE,('room',))
    enter=PortalRouteFact('actual:enter','gm:entry','door','room',PortalRouteRelation.CROSSING,
        'room',PortalSide.FIRST,PortalSide.SECOND,1)
    local=PortalRouteFact('actual:step-back','gm:local','room','room',PortalRouteRelation.CROSSING,
        'room',PortalSide.SECOND,PortalSide.FIRST,1)
    clear=PortalRouteFact('actual:clear','gm:clear','door','outside',PortalRouteRelation.CLEAR)
    return FaithPortalScene('gm:scene',(PortalBoundaryOffer(shape,('pc',),(enter,local,clear)),),
        (FaithUndeadCreatureFact('gm:undead','npc',UndeadMind.SENTIENT),),
        (PortalActorSideFact('actual:npc-side','gm:side','actual:circle','npc','door',PortalSide.FIRST),))


class PortalSceneSourceTests(TestCase):
    def test_explicit_local_crossing_is_distinct_from_clear_route_and_combat_sides(self):
        source=physical_scene()
        graph=ZoneGraph(('room','door','outside'),(ZoneConnection('room','door'),ZoneConnection('door','outside')))
        source.validate_scene('gm:scene',('pc','npc'),graph)
        self.assertEqual(source.boundaries[0].routes[1].origin_zone_id,
            source.boundaries[0].routes[1].destination_zone_id)
        self.assertFalse(hasattr(source,'test_results'))
        FaithSceneContext('gm:scene',(),(),portal_scene=source)

    def test_clear_route_cannot_hide_crossing_or_two_conflicting_routes(self):
        source=physical_scene();offer=source.boundaries[0];clear=offer.routes[-1]
        with self.assertRaises((TypeError,ValueError)):replace(clear,from_side=PortalSide.FIRST)
        with self.assertRaises(ValueError):
            replace(offer,routes=(*offer.routes,replace(offer.routes[0],
                relation=PortalRouteRelation.CLEAR,crossing_zone_id=None,from_side=None,to_side=None,crossing_order=None)))
        with self.assertRaises(ValueError):replace(offer,routes=(*offer.routes,offer.routes[0]))
        for order in (None,True,0,-1):
            with self.subTest(order=order),self.assertRaises((TypeError,ValueError)):
                replace(offer.routes[0],crossing_order=order)

    def test_shared_directed_path_keeps_endpoints_and_actual_order_across_different_boundaries(self):
        source=physical_scene();first=source.boundaries[0]
        second=replace(first,shape=replace(first.shape,boundary_id='actual:second-circle'),
            routes=(replace(first.routes[0],crossing_order=2),))
        combined=replace(source,boundaries=(first,second))
        self.assertEqual(combined.boundaries[0].routes[0].id,combined.boundaries[1].routes[0].id)
        with self.assertRaises(ValueError):
            replace(source,boundaries=(first,replace(second,routes=(replace(first.routes[0]),))))
        with self.assertRaises(ValueError):
            replace(source,boundaries=(first,replace(second,routes=(replace(second.routes[0],
                origin_zone_id='room'),))))

    def test_two_real_opposite_local_paths_do_not_alias_or_require_coordinates(self):
        source=physical_scene();offer=source.boundaries[0];back=offer.routes[1]
        forward=replace(back,id='actual:step-in',from_side=PortalSide.FIRST,to_side=PortalSide.SECOND)
        actual=replace(offer,routes=(*offer.routes,forward))
        replace(source,boundaries=(actual,))
        self.assertEqual(back.origin_zone_id,forward.origin_zone_id)
        self.assertNotEqual(back.id,forward.id)
        self.assertIs(back.to_side,forward.from_side)

    def test_unknown_actor_zone_scene_or_nonadjacent_route_is_rejected(self):
        source=physical_scene()
        graph=ZoneGraph(('room','door','outside'),(ZoneConnection('room','door'),ZoneConnection('door','outside')))
        for actors,confirmation in ((('pc',),'gm:scene'),(('pc','npc'),'gm:other')):
            with self.subTest(actors=actors,confirmation=confirmation),self.assertRaises(ValueError):
                source.validate_scene(confirmation,actors,graph)
        with self.assertRaises(ValueError):
            source.validate_scene('gm:scene',('pc','npc'),ZoneGraph(('room','door','outside'),(ZoneConnection('room','door'),)))
        with self.assertRaises(ValueError):
            replace(source,initial_sides=(replace(source.initial_sides[0],zone_id='nowhere'),)).validate_scene(
                'gm:scene',('pc','npc'),graph)

    def test_physical_id_alias_and_conflicting_undeath_cannot_enter_context(self):
        source=physical_scene()
        with self.assertRaises(ValueError):replace(source,boundaries=(*source.boundaries,*source.boundaries))
        with self.assertRaises(ValueError):replace(source,undead_minds=(*source.undead_minds,*source.undead_minds))
        with self.assertRaises(ValueError):replace(source,initial_sides=(*source.initial_sides,*source.initial_sides))
        with self.assertRaises(ValueError):
            FaithSceneContext('gm:scene',(),(),(FaithCreatureFact('npc',False),),portal_scene=source)
        with self.assertRaises(ValueError):FaithSceneContext('gm:wrong',(),(),portal_scene=source)
