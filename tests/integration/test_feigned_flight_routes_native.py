"""Feigned Flight executes actual paid Portal and swimming route Tests."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.portal_give_ground import portal_retreat_source
from tests.integration.test_feigned_flight_native import scene
from tests.integration.test_feigned_flight_morr_native import missed_attack
from tests.integration.test_pc_morr_combat import start_attack,finish_turn,Constant
from tests.integration.test_pc_miracle_revival import settle
from tests.support.talent_sources import paid_talent
from tests.helpers import SequenceRandom
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import PortalRouteRelation
from towr.domain.pc_feigned_flight_models import execute_pc_feigned_flight
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect
from towr.domain.talent_catalog import TalentId
from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact,WaterSwimmingTest
from towr.engine.pc_melee_runner import complete_pc_melee_step


def portal_prefix(*,clear=False):
    source,destination=portal_retreat_source(lines=1)
    actor=source.party[0]
    source=replace(source,party=(replace(actor,talents=(*actor.talents,paid_talent(TalentId.FEIGNED_FLIGHT))),))
    if clear:
        context=source.battlefield.faith_context
        portal=context.portal_scene
        offer=portal.boundaries[0]
        route=replace(offer.routes[0],relation=PortalRouteRelation.CLEAR,crossing_zone_id=None,
            from_side=None,to_side=None,crossing_order=None)
        portal=replace(portal,boundaries=(replace(offer,routes=(route,)),))
        source=replace(source,battlefield=replace(source.battlefield,
            faith_context=replace(context,portal_scene=portal)))
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'ally',PrayerId.PORTALS_THRESHOLD,('line:1',)))
    before=PcMeleeStep(before,PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action))).state
    before=finish_turn(before)
    before=finish_turn(settle(missed_attack(start_attack(before))))
    before=settle(missed_attack(start_attack(before)))
    return before,destination


class FeignedFlightRouteNativeTests(TestCase):
    def assert_replay_once(self,before,proof):
        step=complete_pc_melee_step(before,proof)
        self.assertEqual(step.state.round_state,before.round_state)
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(step.state,step.proof)
        return step.state

    def test_paid_portal_crossing_success_and_refusal_keep_the_actual_test_and_physical_result(self):
        before,destination=portal_prefix()
        for allowed,values in ((True,(1,1,1,10,10,10)),(False,(10,10,10,1,1,1))):
            with self.subTest(allowed=allowed):
                proof=execute_pc_feigned_flight(before,SequenceRandom(values),retreat=True)
                self.assertIsNotNone(proof)
                self.assertEqual(len(proof.segment.crossings),1)
                self.assertEqual(proof.segment.blocked,not allowed)
                self.assertEqual(proof.ground is not None,allowed)
                after=self.assert_replay_once(before,proof)
                self.assertEqual(after.participant('pc').injury.wounds,before.participant('pc').injury.wounds)
                self.assertEqual(after.participant('pc').injury.conditions.has(Condition.PRONE),
                    before.participant('pc').injury.conditions.has(Condition.PRONE))
                self.assertEqual(after.participant('pc').injury.conditions.has(Condition.DRAINED),allowed)
                self.assertEqual(after.battlefield.spatial.gave_ground_entity_ids,('pc',) if allowed else ())
                self.assertEqual(after.battlefield.spatial.placement_for('pc').zone_id,
                    destination if allowed else before.battlefield.spatial.placement_for('pc').zone_id)

    def test_explicit_clear_portal_route_does_not_invent_a_crossing_or_test(self):
        before,destination=portal_prefix(clear=True)
        proof=execute_pc_feigned_flight(before,SequenceRandom(()),retreat=True)
        self.assertEqual(proof.segment.crossings,())
        self.assertEqual(proof.segment.ordered_test_fates,())
        self.assertIsNotNone(proof.ground)
        after=self.assert_replay_once(before,proof)
        self.assertEqual(after.battlefield.spatial.placement_for('pc').zone_id,destination)
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.DRAINED))

    def test_real_swim_success_and_failure_do_not_spend_an_action_or_replace_failure_with_a_price(self):
        source=scene();initial=prepare_pc_melee_state(source)
        origin=initial.battlefield.spatial.placement_for('minion1').zone_id
        destination=initial.battlefield.spatial.graph.adjacent_zone_ids(origin)[0]
        water=WaterScene((WaterZoneFact('river','gm:river',destination,True),),(
            WaterPassageFact('swim','gm:swim',origin,destination,destination,True,WaterSwimmingTest(1,origin)),))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        before=settle(missed_attack(start_attack(prepare_pc_melee_state(source))))
        for passed,value in ((True,1),(False,10)):
            with self.subTest(passed=passed):
                proof=execute_pc_feigned_flight(before,Constant(value),retreat=True)
                self.assertIsNotNone(proof)
                test,=proof.segment.water_tests
                self.assertEqual(test.passed,passed)
                self.assertEqual(proof.ground is not None,passed)
                after=self.assert_replay_once(before,proof)
                self.assertEqual(after.enemy('minion1').state.injury.wounds,before.enemy('minion1').state.injury.wounds)
                self.assertFalse(after.enemy('minion1').state.injury.conditions.has(Condition.PRONE))
                self.assertEqual(after.battlefield.spatial.placement_for('minion1').zone_id,
                    destination if passed else origin)

