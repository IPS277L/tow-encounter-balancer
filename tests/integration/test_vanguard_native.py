"""Actual Vanguard routes spend the existing Manoeuvre and free move."""
import json
from unittest import TestCase

from tests.support.magic_weapon_fixtures import request, native
from tests.support.talent_sources import paid_talent_document
from tests.support.pc_melee_scripted import ScriptedD10
from tests.integration.test_distract_native import first_step
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldCarefulProof
from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof, hidden_from_short_size
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_vanguard_models import VANGUARD_RULE_ID
from random import Random


def scenario(*, careful=False, talent=True):
    raw = request('dragon_bow' if careful else 'staff')
    raw['party'][0]['characteristics'].update(agility=4 if talent else 2)
    raw['party'][0]['resources']['fate'] = 0
    raw['party'][0]['skills'].update(stealth=5,athletics=1)
    raw['npc_count'] = dict(minimum=1,maximum=1)
    raw['search_space'].update(weapon=['staff'],mount=[None],awareness=[2],initiative=[2])
    if talent:
        raw['party'][0]['talents'] = [paid_talent_document(TalentId.VANGUARD)]
    raw['scene'].update(range='extreme' if careful else 'long',
        two_handed_max_range='short' if careful else 'long',
        zone_features=[dict(index=1,difficult_terrain=True)] if careful else [dict(index=2,cover=True)])
    command = parse_dynamic_encounter_request(json.dumps(raw))
    source = command.request.scenario((command.request.sample_npc(Random(1)),),'vanguard')
    return parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario


class NativeVanguardTests(TestCase):
    def test_move_carefully_gets_one_extra_zone_without_a_terrain_roll(self):
        step = first_step(scenario(careful=True),PcBattlefieldCarefulProof,rng=ScriptedD10(()))
        self.assertEqual(step.proof.actor_id,'pc')
        self.assertEqual(len(step.proof.result.traversed_zone_ids),2)
        self.assertIn(VANGUARD_RULE_ID,step.proof.result.applied_rule_ids)
        self.assertEqual(step.state.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertTrue(step.state.round_state.active_turn.action_slots[-1].closed)
        ordinary = first_step(scenario(careful=True,talent=False),PcBattlefieldCarefulProof,rng=ScriptedD10(()))
        self.assertEqual(len(ordinary.proof.result.traversed_zone_ids),1)

    def test_move_quietly_moves_only_after_the_actual_winning_test(self):
        for succeeds in (False,True):
            with self.subTest(succeeds=succeeds):
                rolls = ScriptedD10(((2 if succeeds else 10),)*4+(10,10))
                step = first_step(scenario(),PcShortSizeHidingProof,rng=rolls)
                rolls.assert_exhausted()
                movement = step.proof.result.free_movement_result
                self.assertEqual(movement is not None,succeeds)
                self.assertEqual(hidden_from_short_size(step.state,'pc','generated-npc:1'),succeeds)
                expected = step.source.battlefield.spatial.placement_for('pc').zone_id
                if succeeds:
                    self.assertEqual(len(movement.traversed_zone_ids),2)
                    expected = movement.destination_zone_id
                self.assertEqual(step.state.battlefield.spatial.placement_for('pc').zone_id,expected)

    def test_quiet_terrain_keeps_the_athletics_test_and_failed_crossing_reveals(self):
        from dataclasses import replace
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof
        from towr.domain.condition_models import Condition
        source = scenario()
        cover = replace(source.battlefield.zone_features[0],difficult_terrain=True)
        source = replace(source,battlefield=replace(source.battlefield,zone_features=(cover,)))
        rolls = ScriptedD10((2,)*4+(10,)*7)
        step = first_step(source,PcTerrainTraversalProof,rng=rolls)
        rolls.assert_exhausted()
        self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertFalse(hidden_from_short_size(step.state,'pc','generated-npc:1'))
        self.assertEqual(step.source.round_state,step.state.round_state)

    def test_generated_vanguard_uses_its_own_stealth_and_pc_awareness(self):
        raw = request('staff')
        raw['party'][0]['characteristics']['initiative'] = 2
        raw['party'][0]['skills']['awareness'] = 2
        raw['party'][0]['resources']['fate'] = 0
        raw['npc_count'] = dict(minimum=1,maximum=1)
        raw['search_space'].update(agility=[4],stealth=[5],mount=[None],allowed_talents=['vanguard'])
        raw['scene'].update(range='long',ambush='opposition',zone_features=[dict(index=0,cover=True)])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(42)
        opponent = next(row for row in (command.request.sample_npc(rng) for _ in range(24))
            if any(t.id is TalentId.VANGUARD for t in row.talents))
        source = command.request.scenario((opponent,),'vanguard:opposition')
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        rolls = ScriptedD10((2,)*4+(10,10))
        step = first_step(source,PcShortSizeHidingProof,rng=rolls)
        rolls.assert_exhausted()
        self.assertEqual(step.proof.actor_id,'generated-npc:1')
        self.assertEqual(step.proof.request.selected_observer.entity_id,'pc')
        self.assertIsNone(step.proof.glorious)
        self.assertIsNone(step.proof.decline)
        self.assertTrue(hidden_from_short_size(step.state,'generated-npc:1','pc'))
