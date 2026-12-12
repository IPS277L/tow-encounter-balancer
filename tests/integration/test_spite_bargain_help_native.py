"""Ordinary Help for an actual attempt to Persuade a spite."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.talent_sources import paid_talent, paid_talent_document
from tests.unit.test_talent_actor_source import npc
from towr.adapters._pc_melee_scenario_json import generated_components_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_arcane_observation_models import ArcaneObservationKind
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_investigation_models import PcInvestigationProof
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_spite_bargain_help_models import selected_spite_bargain_help, spite_bargain_test_id
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import Skill
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def bargain_request(*, paid=True):
    raw = request('sword')
    member, = raw['party']
    helper = json.loads(json.dumps(member))
    helper.update(actor_id='helper')
    helper['characteristics']['reason'] = 3
    helper['skills']['recall'] = 5
    member['characteristics'].update(fellowship=3, initiative=3)
    member['skills'].update(charm=5, awareness=5)
    member['resources']['fate'] = 0
    member['talents'] = [paid_talent_document(TalentId.SPITESEER)]
    member['talent_facts'] = {'origin':'wood_elf'}
    raw['party'].append(helper)
    raw['player_side_activation_order'] = ['helper','pc']
    raw['npc_count'] = {'minimum':1,'maximum':1}
    raw['scene'].update(range='close',
        spites=[{'id':'spirit','zone':0,'willpower':{'characteristic':2,'skill':5}}],
        arcane_observations=[{'id':'bargain','actor_id':'pc','round_number':1,
            'kind':'bargain','target_id':'spirit','gm_confirmation_id':'gm:terms','skill':'charm',
            'bargain':{'reason':'guard its home','payment':'a coin','help':'find the lost key',
                'payment_confirmed':paid,'opposed':True,'difficulty':-1}}],
        spite_bargain_help=[{'helper_id':'helper','opportunity_id':'bargain','skill':'recall',
            'gm_confirmation_id':'gm:remember-its-custom'}])
    return raw


def compile_bargain(raw):
    command = parse_dynamic_encounter_request(json.dumps(raw))
    npc = command.request.sample_npc(Random(7))
    scenario = command.request.scenario((npc,), 'spite-bargain')
    return parse_pc_melee_simulation_request(json.dumps(native(scenario))).request.scenario


def first_bargain(source, rng):
    return first_step(source, PcInvestigationProof, rng=rng, matches=lambda event:
        getattr(event.opportunity, 'kind', None) is ArcaneObservationKind.BARGAIN)


class SpiteBargainHelpTests(PcPreparedAssertions, TestCase):
    def test_paid_help_changes_the_initiator_but_spite_payment_is_still_required(self):
        for paid in (False, True):
            with self.subTest(paid=paid):
                source = compile_bargain(bargain_request(paid=paid))
                rng = ScriptedD10((1,1,1, 8,8,1,1,1, 1,1))
                step = first_bargain(source,rng)
                rng.assert_exhausted()
                proof = pc_melee_proof_event(step.proof)
                help_proof, = (event for entry in step.source.history
                    if type(event := pc_melee_proof_event(entry)) is PcHelpProof)
                self.assertTrue(help_proof.execution.slot.executed)
                self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
                self.assertEqual(help_proof.request.beneficiary_test_id,proof.test.id)
                self.assertIs(help_proof.request.help_skill,Skill.RECALL)
                self.assertIs(help_proof.request.beneficiary_skill,Skill.CHARM)
                self.assertEqual(proof.result.effective_successes,3)
                self.assertEqual(proof.opposition.effective_successes,2)
                self.assertEqual(proof.opposition.trace.regular_dice_delta,0)
                self.assertTrue(proof.discovered)
                self.assertEqual(proof.secured_help,'find the lost key' if paid else None)
                self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
                other = replace(proof.opportunity,target_id='another-spirit')
                new_test = replace(proof.test,id=spite_bargain_test_id(step.source,other),dice_modifiers=())
                self.assertEqual(apply_skill_help(step.source,'pc',Skill.CHARM,new_test,drained=False),new_test)
                with self.assertRaises(ValueError):
                    PcMeleeStep(step.source,replace(proof,test=replace(proof.test,dice_modifiers=())))

    def test_drained_ignores_help_but_keeps_the_bargain_difficulty(self):
        from tests.integration.test_investigation_talents_native import with_conditions
        source = with_conditions(compile_bargain(bargain_request()),(Condition.DRAINED,))
        rng = ScriptedD10((1,)*3 + (10,)*source.participant('pc').pc.toughness + (1,1,1,1))
        step = first_bargain(source,rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.result.trace.rolled_dice, 2)
        self.assertEqual(tuple(mod.amount for mod in proof.test.dice_modifiers),(-1,))

    def test_paid_help_and_paid_price_still_require_a_win(self):
        source = compile_bargain(bargain_request())
        rng = ScriptedD10((1,1,1, 1,8,8,8,8, 1,1))
        step = first_bargain(source,rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.opportunity.bargain.payment_confirmed)
        self.assertFalse(proof.discovered)
        self.assertIsNone(proof.secured_help)

    def test_pc_help_to_an_allied_npc_uses_the_declared_bargain(self):
        raw = bargain_request()
        ally = replace(npc(),fellowship=3,charm=5,talents=(paid_talent(TalentId.SPITESEER),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.WOOD_ELF))
        raw['npc_allies'] = [{'actor_id':'ally','npc':generated_components_document(ally)}]
        raw['party'] = raw['party'][1:]
        raw['player_side_activation_order'] = ['helper','ally']
        raw['scene']['arcane_observations'][0]['actor_id'] = 'ally'
        source = compile_bargain(raw)
        rng = ScriptedD10((1,)*8+(10,)*2)
        step = first_bargain(source,rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'ally')
        self.assertEqual(proof.result.trace.rolled_dice,5)
        self.assertEqual(proof.secured_help,'find the lost key')
        self.assertIsNone(proof.glorious)

    def test_unknown_distant_and_unselected_bargains_do_not_take_a_help_action(self):
        for change in ('illusion','distance','no-talent','first-choice'):
            with self.subTest(change=change):
                raw = bargain_request()
                scene = raw['scene']
                if change == 'illusion':
                    scene['spites'][0]['illusory_concealment'] = True
                elif change == 'distance':
                    scene['spites'][0]['zone'] = 2
                elif change == 'no-talent':
                    raw['party'][0]['talents'] = []
                else:
                    scene['arcane_observations'].insert(0,dict(scene['arcane_observations'][0],id='first'))
                state = tactical_snapshot(compile_bargain(raw),actor='helper')
                self.assertIsNone(selected_spite_bargain_help(state))

    def test_invalid_announcements_fail_at_admission(self):
        for change in ('other-side','self','missing-helper','missing-bargain','duplicate','notice'):
            with self.subTest(change=change):
                raw = bargain_request()
                scene = raw['scene']
                row, = scene['spite_bargain_help']
                if change in ('other-side','self','missing-helper'):
                    row['helper_id'] = {'other-side':'generated-npc:1','self':'pc','missing-helper':'unknown'}[change]
                elif change == 'missing-bargain':
                    row['opportunity_id'] = 'unknown'
                elif change == 'duplicate':
                    scene['spite_bargain_help'].append(row)
                else:
                    scene['arcane_observations'] = [dict(id='bargain', actor_id='pc',round_number=1,
                        kind='spite',target_id='spirit',gm_confirmation_id='gm:notice')]
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(raw))

    def test_generated_helper_and_speaker_survive_search_and_parallel_replay(self):
        raw = bargain_request()
        raw['party'].pop()
        del raw['player_side_activation_order']
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        scene = raw['scene']
        scene['ambush'] = 'opposition'
        scene['spite_bargain_help'][0]['helper_id'] = 'generated-npc:1'
        scene['arcane_observations'][0].update(actor_id='generated-npc:2',skill='leadership')
        raw['search_space'].update(allowed_origins=['wood_elf'],allowed_talents=['spiteseer'],
            fellowship=[3],leadership=[5],reason=[3],recall=[5])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(64):
            rng = Random(_seed(seed,'proposals',0))
            rng.randint(2,2)
            command.request.sample_npc(rng)
            speaker = command.request.sample_npc(rng)
            if any(row.id is TalentId.SPITESEER for row in speaker.talents):
                raw['search']['master_seed'] = str(seed)
                break
        else:
            self.fail('expected a proposal with Spiteseer on the second opponent')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command,result))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario
        self.assertEqual(source.battlefield.spite_bargain_help,command.request.battlefield.spite_bargain_help)
        step = first_bargain(source,ScriptedD10((1,)*8+(10,)*2))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'generated-npc:2')
        self.assertTrue(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in proof.test.dice_modifiers))
        self.assertEqual(proof.secured_help,'find the lost key')
        self.assertIsNone(proof.glorious)
        self.assert_same(source)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(all(any(row.actor_id == 'generated-npc:1' and row.count == 1
            for row in trial.npc_help_action_counts) for trial in sequential.records))
