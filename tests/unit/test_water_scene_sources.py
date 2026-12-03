"""Finite water source validation is independent of future native outcomes."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.spatial_models import ZoneGraph,ZoneConnection
from towr.domain.test_models import Skill
from towr.domain.water_scene_models import (
    WaterScene,WaterZoneFact,WaterPassageFact,WaterSwimmingTest,WaterHazardFact,
    WaterHazardKind,WaterHazardScope,WaterHazardFrequency,ManannRescueEvent,WaterRescuePhase,
)


def graph():return ZoneGraph(('bank','water','boat'),(ZoneConnection('bank','water'),ZoneConnection('water','boat')))
def zone():return WaterZoneFact('water-fact','gm:water','water',True)
def passage():return WaterPassageFact('swim','gm:swim','bank','water','water',True,WaterSwimmingTest(2,'bank'))
def hazard():return WaterHazardFact('cold','gm:cold','water',WaterHazardKind.OTHER_WATER,
    WaterHazardScope.IMMERSION,WaterHazardFrequency.END_OWN_TURN,Skill.ENDURANCE,3,True,(Condition.DRAINED,),
    profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
def rescue():return ManannRescueEvent('rescue','gm:rescue','pc','adrift',3,
    WaterRescuePhase.END_OWN_TURN,'water',('boat',))


class WaterSceneSourceTests(TestCase):
    def test_exact_finite_source_and_actual_directed_geometry(self):
        source=WaterScene((zone(),),(passage(),),(hazard(),),(rescue(),))
        source.validate_geometry(graph());source.validate_actors(('pc',))
        self.assertEqual(replace(source),source)
        self.assertEqual(len(source.passages),1)  # reverse permission is never invented
        self.assertEqual(WaterScene().hazards,())
        with self.assertRaises(ValueError):source.validate_actors(('other',))
        with self.assertRaises(ValueError):source.validate_geometry(ZoneGraph(('bank','water','boat')))

    def test_swim_permission_threshold_failure_endpoint_are_independent(self):
        calm=replace(passage(),swimming_test=None)
        self.assertTrue(calm.swimmable)
        self.assertIsNone(calm.swimming_test)
        self.assertFalse(replace(calm,swimmable=False).swimmable)
        for kwargs in ({'swimmable':False},{'swimming_test':WaterSwimmingTest(1,'boat')},
                {'swimmable':1},{'origin_zone_id':'water'}):
            with self.assertRaises((TypeError,ValueError)):replace(passage(),**kwargs)
        with self.assertRaises(ValueError):WaterSwimmingTest(0,'water')
        with self.assertRaises(ValueError):WaterSwimmingTest(True,'water')

    def test_hazards_retain_actual_skill_source_and_c50_disposition(self):
        for skill in Skill:self.assertIs(replace(hazard(),avoidance_skill=skill).avoidance_skill,skill)
        for kwargs in ({'rating':0},{'rating':True},{'avoidance_skill':'endurance'},
                {'failure_conditions':[Condition.DRAINED]},
                {'failure_conditions':(Condition.DRAINED,Condition.DRAINED)},
                {'profile_defeat_disposition':'killed'}):
            with self.assertRaises((TypeError,ValueError)):replace(hazard(),**kwargs)
        with self.assertRaises(ValueError):replace(hazard(),failure_causes_wound=False,failure_conditions=())
        with self.assertRaises(ValueError):WaterScene((zone(),),hazards=(replace(hazard(),water_zone_id='missing'),))

    def test_future_body_permission_does_not_create_body_or_unknown_initial_id(self):
        mount=MiraclePatientSource(MiraclePatientKind.MOUNT_COMPANION,True,'pc')
        future=replace(rescue(),actor_id=None,body_source=mount)
        WaterScene((zone(),),rescues=(future,)).validate_actors(('pc',))
        with self.assertRaises(ValueError):replace(future,actor_id='pc')
        with self.assertRaises(ValueError):replace(rescue(),actor_id=None)
        with self.assertRaises(ValueError):WaterScene((zone(),),rescues=(future,)).validate_actors(('other',))
        with self.assertRaises(ValueError):replace(rescue(),destination_zone_ids=('bank','water'))

    def test_duplicate_and_tampered_sources_reject_before_execution(self):
        with self.assertRaises(ValueError):WaterScene((zone(),zone()))
        with self.assertRaises(ValueError):WaterScene((zone(),),(passage(),replace(passage(),id='other')))
        source=WaterScene((zone(),),(passage(),))
        bad=deepcopy(source);object.__setattr__(bad.passages[0],'swimmable',False)
        with self.assertRaises((TypeError,ValueError)):bad.validate_geometry(graph())

    def test_rescue_keeps_its_own_typed_drift_context_and_confirmed_destination(self):
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_favour_models import ManannWaterFacts
        drift=ManannWaterFacts('gm:drift','pc','adrift',True,True,True,'boat',False)
        world=FaithWorldContext('gm:world',('pc',),manann_water=(drift,))
        source=WaterScene((zone(),),rescues=(rescue(),))
        source.validate_world(world)
        for bad in (None,replace(world,manann_water=()),
                replace(world,manann_water=(replace(drift,nearest_rescue_destination_id='bank'),))):
            with self.assertRaises((TypeError,ValueError)):source.validate_world(bad)
        local=replace(rescue(),origin_zone_id='water',destination_zone_ids=('water',),destination_path_ids=('actual:path',))
        WaterScene((zone(),),rescues=(local,)).validate_geometry(graph())
