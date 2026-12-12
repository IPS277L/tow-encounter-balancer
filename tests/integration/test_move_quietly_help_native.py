"""A paid Help action funds Stealth for one actual hiding attempt."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.talent_sources import free_talent, paid_talent_document
from tests.unit.test_talent_actor_source import npc
from towr.adapters._pc_melee_scenario_json import generated_components_document
from towr.adapters._talent_json import acquired_talents_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_move_quietly_help_models import move_quietly_help_test_id, selected_move_quietly_help
from towr.domain.pc_short_size_hiding import (
    PcShortSizeHidingProof, hidden_from_short_size, selected_short_size_hiding,
)
from towr.domain.pc_terrain_models import PcTerrainTraversalProof
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def assisted_request(*, vanguard):
    raw = request('sword')
    mover, = raw['party']
    helper = json.loads(json.dumps(mover))
    helper.update(actor_id='helper')
    helper['characteristics']['reason'] = 3
    helper['skills']['recall'] = 5
    mover['characteristics']['agility'] = 4
    mover['skills']['stealth'] = 5
    mover['resources']['fate'] = 0
    mover['talents'] = ([paid_talent_document(TalentId.VANGUARD)] if vanguard
        else acquired_talents_document((free_talent(TalentId.SHORT_SIZE),)))
    raw['party'].append(helper)
    raw['player_side_activation_order'] = ['helper','pc']
    raw['npc_count'] = {'minimum':1,'maximum':1}
    raw['search_space'].update(initiative=[2],awareness=[5],mount=[None])
    raw['scene'].update(range='long' if vanguard else 'close',
        move_quietly_help=[dict(helper_id='helper',mover_id='pc',round_number=1,
            skill='recall',gm_confirmation_id='gm:signal-opening')])
    if vanguard:
        raw['scene']['zone_features'] = [dict(index=2,cover=True)]
    else:
        raw['scene']['short_size_hiding'] = [dict(id='under-table',zone=0,
            larger_observer_id='generated-npc:1')]
    return raw


def compile_quiet(raw):
    command = parse_dynamic_encounter_request(json.dumps(raw))
    source = command.request.scenario((command.request.sample_npc(Random(1)),),'quiet-help')
    return parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario


class MoveQuietlyHelpTests(PcPreparedAssertions, TestCase):
    def test_paid_help_funds_only_stealth_and_movement_still_requires_a_win(self):
        for vanguard, succeeds in ((False,True),(True,True),(True,False)):
            with self.subTest(vanguard=vanguard,succeeds=succeeds):
                source = compile_quiet(assisted_request(vanguard=vanguard))
                extra = (1,1,1) if succeeds else (1,8,8)
                rng = ScriptedD10((1,1,1)+(8,)*4+extra+(1,1))
                step = first_step(source,PcShortSizeHidingProof,rng=rng)
                rng.assert_exhausted()
                proof = pc_melee_proof_event(step.proof)
                help_proof, = (event for entry in step.source.history
                    if type(event := pc_melee_proof_event(entry)) is PcHelpProof)
                test = proof.request.opposed_test.initiator
                self.assertEqual(help_proof.request.beneficiary_test_id,test.id)
                self.assertTrue(help_proof.execution.slot.executed)
                self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
                self.assertEqual(proof.result.opposed_test_result.initiator.effective_successes,3 if succeeds else 1)
                self.assertEqual(proof.result.opposed_test_result.opponent.effective_successes,2)
                self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID
                    for mod in proof.request.opposed_test.opponent.dice_modifiers))
                self.assertEqual(hidden_from_short_size(step.state,'pc','generated-npc:1'),succeeds)
                movement = proof.result.free_movement_result
                self.assertEqual(movement is not None,vanguard and succeeds)
                if movement is not None:
                    self.assertEqual(movement.traversed_zone_ids,('arena:zone:1','arena:zone:2'))
                else:
                    self.assertEqual(step.state.battlefield.spatial.placement_for('pc').zone_id,'arena:zone:0')
                self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
                permission = selected_short_size_hiding(step.source)
                other = replace(test,id=move_quietly_help_test_id(step.source,permission,'other'),dice_modifiers=())
                self.assertEqual(apply_skill_help(step.source,'pc',Skill.STEALTH,other,drained=False),other)
                drained = apply_skill_help(step.source,'pc',Skill.STEALTH,
                    replace(test,dice_modifiers=()),drained=True)
                self.assertEqual(drained.dice_modifiers,())

    def test_missing_covered_destination_cannot_schedule_help(self):
        raw = assisted_request(vanguard=True)
        raw['scene']['zone_features'][0]['index'] = 1
        state = tactical_snapshot(compile_quiet(raw),actor='helper')
        self.assertIsNone(selected_move_quietly_help(state))

    def test_paid_help_leaves_the_following_terrain_test_independent(self):
        raw = assisted_request(vanguard=True)
        raw['scene']['zone_features'][0]['difficult_terrain'] = True
        source = compile_quiet(raw)
        rng = ScriptedD10((1,)*3+(8,)*4+(1,)*5+(10,)*4)
        step = first_step(source,PcTerrainTraversalProof,rng=rng)
        rng.assert_exhausted()
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID
            for mod in step.proof.request.athletics_test.dice_modifiers))
        self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertFalse(hidden_from_short_size(step.state,'pc','generated-npc:1'))

    def test_pc_help_to_an_allied_npc_counts_as_the_pcs_action(self):
        raw = assisted_request(vanguard=False)
        ally = replace(npc(),agility=4,stealth=5,talents=(free_talent(TalentId.SHORT_SIZE),))
        raw['npc_allies'] = [{'actor_id':'ally','npc':generated_components_document(ally)}]
        raw['party'] = raw['party'][1:]
        raw['player_side_activation_order'] = ['helper','ally']
        raw['scene']['move_quietly_help'][0]['mover_id'] = 'ally'
        source = compile_quiet(raw)
        rolls = ScriptedD10((1,1,1)+(8,)*4+(1,)*3+(1,1))
        step = first_step(source,PcShortSizeHidingProof,rng=rolls)
        rolls.assert_exhausted()
        self.assertEqual(step.proof.actor_id,'ally')
        self.assertTrue(hidden_from_short_size(step.state,'ally','generated-npc:1'))
        self.assertIsNone(step.proof.glorious)
        record, = run_pc_melee_simulation(PcMeleeSimulationRequest(replace(source,max_rounds=1),42,1)).records
        count, = record.help_action_counts
        self.assertEqual((count.actor_id,count.count),('helper',1))

    def test_invalid_announcements_fail_at_admission(self):
        for changes in ({'helper_id':'pc'},{'helper_id':'generated-npc:1'},{'mover_id':'missing'},
                {'round_number':1000}):
            raw = assisted_request(vanguard=True)
            raw['scene']['move_quietly_help'][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))
        raw = assisted_request(vanguard=True)
        del raw['party'][0]['skills']['stealth']
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        raw = assisted_request(vanguard=True)
        raw['scene']['move_quietly_help'] *= 2
        with self.assertRaisesRegex(DynamicEncounterInputError,'one announcement'):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_dynamic_search_and_parallel_replay_keep_the_same_generated_manoeuvre(self):
        raw = request('sword')
        pc, = raw['party']
        pc['characteristics']['initiative'] = 2
        pc['skills']['awareness'] = 5
        pc['resources']['fate'] = 0
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        raw['search_space'].update(agility=[4],stealth=[5],mount=[None],allowed_talents=['vanguard'],
            reason=[3],recall=[5])
        raw['scene'].update(range='long',ambush='opposition',zone_features=[dict(index=0,cover=True)],
            move_quietly_help=[dict(helper_id='generated-npc:1',mover_id='generated-npc:2',
                round_number=1,skill='recall',gm_confirmation_id='gm:signal')])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(64):
            rng = Random(_seed(seed,'proposals',0))
            rng.randint(2,2)
            helper, mover = (command.request.sample_npc(rng) for _ in range(2))
            if (not any(row.id is TalentId.VANGUARD for row in helper.talents)
                    and any(row.id is TalentId.VANGUARD for row in mover.talents)):
                raw['search']['master_seed'] = str(seed)
                break
        else:
            self.fail('expected a proposal with Vanguard in the second slot')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario
        self.assertEqual(source.battlefield.move_quietly_help,command.request.battlefield.move_quietly_help)
        proof = first_step(source,PcShortSizeHidingProof,rng=ScriptedD10((1,)*10+(10,)*2)).proof
        self.assertEqual(proof.actor_id,'generated-npc:2')
        self.assertIsNone(proof.glorious)
        self.assertTrue(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in proof.request.opposed_test.initiator.dice_modifiers))
        self.assert_same(source)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(all(any(row.actor_id == 'generated-npc:1' and row.count == 1
            for row in trial.npc_help_action_counts) for trial in sequential.records))
