"""Portal JSON1 preserves physical sources rather than future roll receipts."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_portal_scene import physical_scene
from tests.integration.test_pc_initial_morr_prayer import source
from towr.adapters._faith_portal_json import parse_faith_portal_scene,faith_portal_scene_document
from towr.adapters._faith_json import parse_faith_scene_context,faith_scene_context_document
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.faith_portal_scene_models import FaithPortalScene,PortalBoundaryOffer,PortalActorSideFact
from towr.domain.faith_undead_prayer_models import PortalThresholdShape,PortalShapeKind,PortalSide,FaithUndeadCreatureFact,UndeadMind


class PortalJsonTests(TestCase):
    def test_vehicle_traction_uses_its_actual_source_and_shared_initial_side(self):
        from tests.integration.test_combat_vehicle_native import cart_battle
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_vehicle_source_models import VehicleTractionAnimal
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state

        base = cart_battle(attack=False)
        vehicle = replace(base.battlefield.combat_vehicles[0],
            traction_animals=(VehicleTractionAnimal('skeletal-steed', CombatMount.SKELETAL_STEED),))
        zone = base.facts.zone_id + ':zone:0'
        boundary = PortalBoundaryOffer(PortalThresholdShape('line', 'gm:line', PortalShapeKind.LINE,
            (zone,)), ('pc',), ())
        side = PortalActorSideFact('traction-side', 'gm:side', 'line', 'skeletal-steed', zone, PortalSide.FIRST)
        mind = FaithUndeadCreatureFact('gm:mind', 'skeletal-steed', UndeadMind.MINDLESS)
        portal = FaithPortalScene('gm:vehicle', (boundary,), (mind,), (side,))
        context = FaithSceneContext('gm:vehicle', (), (), portal_scene=portal)

        def scenario(value):
            return replace(base, battlefield=replace(base.battlefield,
                combat_vehicles=(vehicle,), faith_context=replace(context, portal_scene=value)))

        actual = scenario(portal)
        field = prepare_pc_melee_state(actual).battlefield
        self.assertNotIn('skeletal-steed', tuple(row.entity_id for row in field.spatial.placements))
        self.assertEqual(parse_faith_scene_context(faith_scene_context_document(context)), context)
        with self.assertRaisesRegex(ValueError, 'actual body initial Zone'):
            scenario(replace(portal, initial_sides=(replace(side, zone_id=zone[:-1] + '1'),)))
        with self.assertRaisesRegex(ValueError, 'contradictory Portal sides'):
            scenario(replace(portal, initial_sides=(side, replace(side, id='passenger-side',
                actor_id='ally:1', side=PortalSide.SECOND))))
        with self.assertRaisesRegex(ValueError, 'canonical traction animal'):
            scenario(replace(portal, undead_minds=(replace(mind, mind=UndeadMind.SENTIENT),)))
        with self.assertRaisesRegex(ValueError, 'cannot invoke'):
            scenario(replace(portal, boundaries=(replace(boundary, accessible_actor_ids=('skeletal-steed',)),)))

    def test_attached_mount_side_references_rider_zone_without_a_second_placement(self):
        from tests.unit.test_pc_mount import scene
        from towr.domain.pc_battlefield_models import build_pc_battlefield
        from towr.domain.pc_companion_models import mount_companion_actor_id
        base=scene();rider=base.pc_activation_order[0]
        zone=base.facts.zone_id+':zone:0'
        animal=mount_companion_actor_id(rider)
        portal=FaithPortalScene('gm:mounted',
            (PortalBoundaryOffer(PortalThresholdShape('line','gm:line',PortalShapeKind.LINE,(zone,)),(rider,),()),),
            initial_sides=(PortalActorSideFact('animal-side','gm:side','line',animal,zone,PortalSide.FIRST),))
        context=FaithSceneContext('gm:mounted',(),(),portal_scene=portal)
        actual=replace(base,battlefield=replace(base.battlefield,faith_context=context))
        field=build_pc_battlefield(actual.battlefield,actual.pc_activation_order,
            actual.npc_activation_order,actual.facts.zone_id)
        self.assertNotIn(animal,tuple(row.entity_id for row in field.spatial.placements))
        wrong=replace(portal,initial_sides=(replace(portal.initial_sides[0],
            zone_id=base.facts.zone_id+':zone:1'),))
        with self.assertRaisesRegex(ValueError,'actual body initial Zone'):
            replace(base,battlefield=replace(base.battlefield,faith_context=replace(context,portal_scene=wrong)))

    def test_current_offline_schema_checks_real_crossing_shape_and_conditional_fields(self):
        from jsonschema import ValidationError
        from towr.adapters.pc_melee_json_schema import _validator
        validator=_validator('request').evolve(schema={'$ref':'urn:towr:pc-melee:common:1#/$defs/faith_scene_context'})
        context=FaithSceneContext('gm:scene',(),(),portal_scene=physical_scene())
        wire=faith_scene_context_document(context)
        validator.validate(wire)
        for field,value in (('crossing_order',None),('crossing_order',True),('to_side','first')):
            wrong=deepcopy(wire);wrong['portal_scene']['boundaries'][0]['routes'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValidationError):validator.validate(wrong)
        wrong=deepcopy(wire);wrong['portal_scene']['crossing_results']=[]
        with self.assertRaises(ValidationError):validator.validate(wrong)

    def test_round_trip_retains_explicit_crossing_order_and_no_future_result(self):
        portal=physical_scene()
        wire=faith_portal_scene_document(portal)
        self.assertEqual(parse_faith_portal_scene(deepcopy(wire)),portal)
        self.assertEqual(wire['boundaries'][0]['routes'][0]['crossing_order'],1)
        self.assertNotIn('passed',wire['boundaries'][0]['routes'][0])
        context=FaithSceneContext(portal.gm_confirmation_id,(),(),portal_scene=portal)
        self.assertEqual(parse_faith_scene_context(faith_scene_context_document(context)),context)
        with self.assertRaises(ValueError):
            parse_faith_portal_scene({**wire,'crossing_result':True})
        for field,value in (('relation',True),('crossing_order',True),('to_side','first')):
            wrong=deepcopy(wire);wrong['boundaries'][0]['routes'][0][field]=value
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):
                parse_faith_portal_scene(wrong)

    def test_native_source_binds_real_zone_and_actor_without_creating_a_body(self):
        base=source()
        zone=base.facts.zone_id+':zone:0'
        portal=FaithPortalScene(base.battlefield.faith_context.gm_confirmation_id,
            (PortalBoundaryOffer(PortalThresholdShape('circle','gm:shape',PortalShapeKind.CIRCLE,(zone,)),('pc',),()),),
            (FaithUndeadCreatureFact('gm:undead','minion1',UndeadMind.SENTIENT),),
            (PortalActorSideFact('side','gm:side','circle','minion1',zone,PortalSide.FIRST),))
        context=replace(base.battlefield.faith_context,portal_scene=portal)
        actual=replace(base,battlefield=replace(base.battlefield,faith_context=context))
        self.assertEqual(actual.pc_activation_order,base.pc_activation_order)
        self.assertEqual(actual.npc_activation_order,base.npc_activation_order)
        self.assertTrue(context.undead_status('minion1'))
        self.assertIsNone(context.undead_status('pc'))
        wrong=replace(portal,undead_minds=(replace(portal.undead_minds[0],actor_id='invented'),),initial_sides=())
        with self.assertRaisesRegex(ValueError,'invent actual world/body actors'):
            replace(base,battlefield=replace(base.battlefield,faith_context=replace(context,portal_scene=wrong)))
        wrong=replace(portal,initial_sides=(replace(portal.initial_sides[0],zone_id='foreign'),))
        with self.assertRaisesRegex(ValueError,'actual scene Zones'):
            replace(base,battlefield=replace(base.battlefield,faith_context=replace(context,portal_scene=wrong)))
        wrong=replace(portal,initial_sides=(replace(portal.initial_sides[0],
            zone_id=base.facts.zone_id+':zone:1'),))
        with self.assertRaisesRegex(ValueError,'actual body initial Zone'):
            replace(base,battlefield=replace(base.battlefield,faith_context=replace(context,portal_scene=wrong)))
