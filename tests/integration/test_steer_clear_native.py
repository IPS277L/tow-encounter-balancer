"""Steer Clear uses the actual control roll and removes one passenger's Condition."""
import json
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.support.magic_weapon_fixtures import request, native
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import free_talent, paid_talent_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_chariot_models import PcChariotControlProof
from towr.domain.pc_longbeard_models import LONGBEARD_RECOVERY_RULE_ID
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_steer_clear_models import PcSteerClearProof
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import Skill


def chariot_request(*,second_passenger=False):
    raw = request('staff')
    driver = raw['party'][0]
    driver['characteristics']['initiative'] = 4
    driver['skills']['dexterity'] = 5
    driver['resources']['fate'] = 0
    driver['talents'] = [paid_talent_document(TalentId.STEER_CLEAR)]
    passenger = deepcopy(driver)
    passenger['actor_id'] = 'passenger'
    passenger['talents'] = []
    raw['party'].append(passenger)
    raw['scene'].update(range='long',zone_features=[{'index':1,'difficult_terrain':True}],
        chariot_crossings=[dict(id='chariot',driver_id='pc',passenger_ids=['passenger'],
            traction_confirmed=True,round_number=1,from_zone=0,to_zone=1)])
    if second_passenger:
        raw['party'].append(dict(deepcopy(passenger),actor_id='second-passenger'))
        raw['scene']['chariot_crossings'][0]['passenger_ids'].append('second-passenger')
    raw['npc_count'] = dict(minimum=1,maximum=1)
    raw['search_space']['mount'] = [None]
    return raw


def chariot_scene(*,second_passenger=False):
    command = parse_dynamic_encounter_request(json.dumps(chariot_request(second_passenger=second_passenger)))
    source = command.request.scenario((command.request.sample_npc(Random(1)),),'chariot')
    return parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario


class NativeSteerClearTests(TestCase):
    def test_chariot_does_not_fit_a_short_size_passage(self):
        raw = chariot_request()
        raw['scene']['short_size_passages'] = [dict(first_zone=0,second_zone=1)]
        with self.assertRaisesRegex(DynamicEncounterInputError,'chariot cannot use a Short Size passage'):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_driver_moves_real_passenger_on_success_and_cannot_repeat_the_roll(self):
        for succeeds in (False,True):
            with self.subTest(succeeds=succeeds):
                rolls = ScriptedD10(((2 if succeeds else 10),)*4)
                step = first_step(chariot_scene(),PcChariotControlProof,rng=rolls)
                rolls.assert_exhausted()
                moved = step.state.battlefield
                place = moved.spatial.placement_for
                self.assertEqual(step.proof.result.succeeded,succeeds)
                self.assertEqual(place('pc').zone_id,place('passenger').zone_id)
                self.assertEqual(place('pc').zone_id.rsplit(':',1)[1],'1' if succeeds else '0')
                self.assertEqual(place('generated-npc:1'),step.source.battlefield.spatial.placement_for('generated-npc:1'))
                self.assertTrue(step.state.round_state.active_turn.action_slots[0].closed)
                with self.assertRaises(ValueError):
                    PcMeleeStep(step.state,step.proof)

    def test_successful_driving_removes_staggered_from_one_actual_passenger(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.ingestion_models import ToxinExposurePhase
        source = chariot_scene(second_passenger=True)
        driver, *passengers = source.party
        driver = replace(driver, talents=(*driver.talents, free_talent(TalentId.LONGBEARD)),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))
        fact = replace(exposure(target='passenger',phase=ToxinExposurePhase.BEFORE_TURN),
            anchor_actor_id='pc',failure_conditions=(Condition.STAGGERED,))
        second = replace(fact,id='second-dose',target_id='second-passenger')
        source = replace(source, party=(driver,*passengers),
            battlefield=replace(source.battlefield,toxin_exposures=(fact,second)))
        toughness = source.party[1].pc.toughness + source.party[2].pc.toughness
        rolls = ScriptedD10((10,)*toughness+(2,)*4)
        step = first_step(source,PcSteerClearProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        control = next(event for event in map(pc_melee_proof_event,step.source.history)
            if type(event) is PcChariotControlProof)
        self.assertNotIn(LONGBEARD_RECOVERY_RULE_ID, control.result.trace.applied_rule_ids)
        self.assertEqual(proof.passenger_id,'passenger')
        self.assertIs(proof.skill,Skill.DEXTERITY)
        self.assertTrue(step.source.participant('passenger').injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(step.state.participant('passenger').injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(step.state.participant('second-passenger').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(step.state.round_state,step.source.round_state)
        with self.assertRaises(ValueError):
            PcMeleeStep(step.state,replace(proof,passenger_id='second-passenger'))

    def test_mounted_terrain_charge_clears_rider_after_real_athletics(self):
        from tests.integration.test_pc_mounted_battlefield import scene as mounted_scene
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        source = mounted_scene()
        member = source.party[0]
        member = replace(member,talents=(free_talent(TalentId.STEER_CLEAR),free_talent(TalentId.LONGBEARD)),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))
        fact = exposure(target=member.actor_id,failure_conditions=(Condition.STAGGERED,))
        scene = replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM,toxin_exposures=(fact,),
            zone_features=(PcZoneFeatures(1,difficult_terrain=True),))
        source = replace(source,party=(member,),battlefield=scene)
        rolls = ScriptedD10((10,)*member.pc.toughness+(1,)*25)
        step = first_step(source,PcSteerClearProof,rng=rolls)
        proof = pc_melee_proof_event(step.proof)
        from towr.domain.pc_steer_clear_models import _control_tests
        turn = step.source.round_state.active_turn
        control = next(test for event in map(pc_melee_proof_event,step.source.history)
            for test in _control_tests(step.source,event,member.actor_id,turn)
            if test is not None and test.trace.request_id == proof.test_id)
        self.assertNotIn(LONGBEARD_RECOVERY_RULE_ID, control.trace.applied_rule_ids)
        self.assertIs(proof.skill,Skill.ATHLETICS)
        self.assertEqual(proof.passenger_id,member.actor_id)
        self.assertFalse(step.state.participant(member.actor_id).injury.conditions.has(Condition.STAGGERED))

    def test_chariot_does_not_clear_staggered_on_failed_driving(self):
        from tests.unit.test_ingestion_models import exposure
        source = chariot_scene()
        fact = exposure(target='passenger',anchor_actor_id='pc',failure_conditions=(Condition.STAGGERED,))
        source = replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        rolls = ScriptedD10((10,)*(source.party[1].pc.toughness+4))
        step = first_step(source,PcChariotControlProof,rng=rolls)
        self.assertFalse(step.proof.result.succeeded)
        self.assertTrue(step.state.participant('passenger').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(step.state.battlefield.spatial.placements,step.source.battlefield.spatial.placements)

    def test_prepared_and_spawned_chariot_execute_the_same_battle(self):
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_process import PcMeleeProcessSession
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        trial = PcMeleeSimulationRequest(chariot_scene(),42,2)
        ordinary = run_pc_melee_simulation(trial)
        with PcMeleeProcessSession(workers=2,batch_size=1) as session:
            workers = session.run(trial)
        self.assertEqual(ordinary,workers)

    def test_generated_driver_on_opposing_side_executes_control_and_search_exports_replay(self):
        raw = chariot_request()
        raw.update(max_rounds=1,npc_count=dict(minimum=2,maximum=2))
        raw['targets']['started_rounds']['numerator'] = 1
        raw['scene']['ambush'] = 'opposition'
        crossing = raw['scene']['chariot_crossings'][0]
        crossing.update(driver_id='generated-npc:1',passenger_ids=['generated-npc:2'],from_zone=2)
        raw['search_space'].update(initiative=[4],dexterity=[5],allowed_talents=['steer_clear'])
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        battle = execute_dynamic_encounter(command)
        result = json.loads(encode_dynamic_encounter_result(command,battle))
        replay = result['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['chariot_crossings'],[crossing])
        source = parse_pc_melee_simulation_request(json.dumps(replay)).request.scenario
        step = first_step(source,PcChariotControlProof,rng=ScriptedD10((2,)*4))
        self.assertEqual(step.proof.actor_id,'generated-npc:1')
        self.assertIsNone(step.proof.glorious)
        self.assertIsNone(step.proof.decline)
        self.assertTrue(step.proof.result.succeeded)
        placement = step.state.battlefield.spatial.placement_for
        self.assertEqual(placement('generated-npc:1').zone_id,placement('generated-npc:2').zone_id)
