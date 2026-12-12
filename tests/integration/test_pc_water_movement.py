"""Genuine native swimming prefixes, real once costs and water consequences."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.integration.test_pc_battlefield_movement import scene
from tests.helpers import SequenceRandom
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id,validate_pc_melee_state_source
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_battlefield_movement_models import expected_pc_battlefield_move
from towr.domain.pc_portal_prayer_models import build_pc_portal_movement,execute_pc_portal_movement
from towr.domain.pc_rapid_reload_models import actor_moved_this_turn
from towr.domain.turn_models import CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn
from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact,WaterSwimmingTest


def swimming_source(*,failure_at_destination=False,water=None):
    source=scene()
    actor=source.party[0]
    source=replace(source,party=(replace(actor,fate=replace(actor.fate,rating=0,session_spend_limit=0)),))
    actual=prepare_pc_melee_state(source)
    origin=actual.battlefield.spatial.placement_for('pc1').zone_id
    destination=actual.battlefield.spatial.placement_for('minion1').zone_id
    water=(WaterScene((WaterZoneFact('river','gm:river',destination,True),),(
        WaterPassageFact('enter','gm:enter',origin,destination,destination,True,
            WaterSwimmingTest(2,destination if failure_at_destination else origin)),)) if water is None else water)
    return replace(source,battlefield=replace(source.battlefield,water=water))


def started(source):
    state=prepare_pc_melee_state(source)
    start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'pc1')+':start',state.round_state,'pc1'))
    return PcMeleeStep(state,PcFaithCombatProof(state,start)).state


def swim(state,value):
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_battlefield_models import with_actor_placement
    from towr.domain.movement_models import FreeMovementRequest
    from towr.rules.free_movement_resolution import resolve_free_movement
    actor='pc1';target='minion1';field=state.battlefield
    destination=field.spatial.placement_for(target).zone_id
    speed=pc_battlefield_actor_speed(state,actor);conditions=state.participant(actor).injury.conditions
    identifier=pc_melee_action_id(state,actor)+':battlefield:move'
    movement=FreeMovementRequest(identifier,state.round_state,field.spatial,actor,speed,conditions,(destination,))
    actual=resolve_free_movement(movement)
    positioned=replace(with_actor_placement(field,actor,destination,close_to_ids=(target,)),spatial=actual.state)
    intent=PcBattlefieldMoveProof(actor,identifier,target,state.round_state,field,conditions,speed,(target,),
        movement,actual,positioned)
    request=build_pc_portal_movement(state,intent)
    return execute_pc_portal_movement(request,SequenceRandom((value,)*30))


class PcWaterMovementTests(TestCase):
    def test_paid_waterwalk_crosses_forbidden_swim_without_dice_and_suspension_removes_permission(self):
        from tests.unit.test_pc_prayer_action import description
        from tests.integration.test_pc_faith_journal import judgement
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.faith_observance_models import FaithObservanceKind
        from towr.domain.pc_prayer_intent_models import PcFaithPrayerChoice
        from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move
        from towr.domain.pc_water_movement_models import waterwalk_active,water_edge_permitted
        source=description(PrayerId.WATERWALK);before=prepare_pc_melee_state(source)
        origin=before.battlefield.spatial.placement_for('pc').zone_id
        destination=before.battlefield.spatial.graph.adjacent_zone_ids(origin)[0]
        water=WaterScene((WaterZoneFact('deep-water','gm:deep',destination,True),),(
            WaterPassageFact('not-swimmable','gm:not-swimmable',origin,destination,destination,False),))
        before=prepare_pc_melee_state(replace(source,battlefield=replace(source.battlefield,water=water)))
        paid=execute_pc_prayer_choice(before,PcFaithPrayerChoice('pc',PrayerId.WATERWALK,('pc',)),SequenceRandom(()),None)
        state=PcMeleeStep(before,paid).state
        self.assertTrue(waterwalk_active(state,'pc'))
        self.assertTrue(water_edge_permitted(state,'pc',origin,destination))
        self.assertFalse(water_edge_permitted(state,'minion1',origin,destination))
        suspended=PcMeleeStep(state,judgement(state,FaithObservanceKind.BREACH)).state
        self.assertFalse(waterwalk_active(suspended,'pc'))
        self.assertFalse(water_edge_permitted(suspended,'pc',origin,destination))
        with self.assertRaises((ValueError,TypeError)):
            build_pc_portal_movement(suspended,build_pc_faith_free_move(suspended,'pc',(destination,)))
        proof=execute_pc_portal_movement(build_pc_portal_movement(state,
            build_pc_faith_free_move(state,'pc',(destination,))),SequenceRandom(()))
        self.assertEqual(proof.result.water_tests,())
        after=PcMeleeStep(state,proof).state
        self.assertEqual(after.battlefield.spatial.placement_for('pc').zone_id,destination)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertEqual(after.round_state,state.round_state)

    def test_crossing_hazard_pauses_before_close_and_real_condition_settles_before_resume(self):
        from towr.domain.condition_models import Condition
        from towr.domain.water_scene_models import WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency
        from towr.domain.test_models import Skill
        from towr.engine.pc_water_execution import resolve_pc_water_hazard,resolve_pc_water_route
        from towr.domain.pc_water_hazard_models import expected_pc_water_hazard
        from towr.domain.pc_water_route_models import pending_pc_water_route
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_battlefield_models import battlefield_range
        source=swimming_source();water=source.battlefield.water
        hazard=WaterHazardFact('cold','gm:cold',water.zones[0].zone_id,WaterHazardKind.OTHER_WATER,
            WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,Skill.ENDURANCE,1,False,
            (Condition.DRAINED,))
        source=replace(source,battlefield=replace(source.battlefield,water=replace(water,hazards=(hazard,))))
        before=started(source);movement=swim(before,1)
        self.assertTrue(movement.result.paused_water)
        state=PcMeleeStep(before,movement).state
        self.assertIs(battlefield_range(state.battlefield,'pc1','minion1'),RangedWeaponRange.SHORT)
        self.assertIsNotNone(pending_pc_water_route(state))
        from towr.domain.pc_water_route_models import execute_pc_water_continuation
        with self.assertRaises((ValueError,TypeError)):execute_pc_water_continuation(state,SequenceRandom(()))
        actual=resolve_pc_water_hazard(state,SequenceRandom((10,)*20))
        self.assertFalse(actual.result.avoided)
        state=PcMeleeStep(state,actual).state
        self.assertTrue(state.participant('pc1').injury.conditions.has(Condition.DRAINED))
        self.assertIsNone(expected_pc_water_hazard(state))
        resumed=resolve_pc_water_route(state,SequenceRandom(()))
        self.assertFalse(resumed.cancelled)
        after=PcMeleeStep(state,resumed).state
        self.assertIs(battlefield_range(after.battlefield,'pc1','minion1'),RangedWeaponRange.CLOSE)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc1',))
        self.assertEqual(after.round_state.active_turn.action_slots,())
        self.assertIsNone(pending_pc_water_route(after))
        self.assertEqual(after.participant('pc1').fate,before.participant('pc1').fate)
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(after,resumed)
        validate_pc_melee_state_source(pickle.loads(pickle.dumps(after)))

    def test_real_athletics_success_reaches_water_and_closes_distance_without_new_action(self):
        state=started(swimming_source())
        proof=swim(state,1)
        self.assertEqual(len(proof.result.water_tests),1)
        self.assertTrue(proof.result.water_tests[0].passed)
        self.assertFalse(proof.result.blocked)
        after=PcMeleeStep(state,proof).state
        self.assertTrue(actor_moved_this_turn(after,'pc1'))
        self.assertEqual(after.battlefield.spatial.placement_for('pc1').zone_id,
            state.battlefield.spatial.placement_for('minion1').zone_id)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc1',))
        self.assertEqual(after.round_state.active_turn.action_slots,())
        self.assertEqual(after.participant('pc1').fate,state.participant('pc1').fate)
        self.assertEqual(after.participant('pc1').weapon_inventory,state.participant('pc1').weapon_inventory)
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(after,proof)
        forged=deepcopy(proof);object.__setattr__(forged.result.water_tests[0],'passed',False)
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(state,forged)
        cold=pickle.loads(pickle.dumps(after));validate_pc_melee_state_source(cold)
        self.assertEqual(cold.battlefield,after.battlefield)

    def test_real_failed_swim_stays_at_gm_origin_and_spends_attempt_once(self):
        state=started(swimming_source())
        proof=swim(state,10)
        self.assertFalse(proof.result.water_tests[0].passed)
        self.assertTrue(proof.result.blocked)
        self.assertEqual(proof.result.completed_zone_ids,())
        after=PcMeleeStep(state,proof).state
        self.assertFalse(actor_moved_this_turn(after,'pc1'))
        self.assertEqual(after.battlefield.spatial.placement_for('pc1'),state.battlefield.spatial.placement_for('pc1'))
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc1',))
        self.assertEqual(after.round_state.active_turn.action_slots,())
        self.assertIsNone(expected_pc_battlefield_move(after))
        with self.assertRaises((ValueError,TypeError)):swim(after,10)
