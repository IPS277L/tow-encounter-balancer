"""Ordinary Help, Lore dice and Polymath meet on a single paid Insight Test."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_investigation_talents_native import compile_lore, lore_request, with_conditions
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.talent_sources import paid_talent_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_insight_help_models import selected_insight_help
from towr.domain.pc_investigation_models import (
    LORE_DICE_RULE_ID, POLYMATH_RULE_ID, PcInvestigationProof, investigation_test_id,
)
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill, TestQuality
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def assisted_request(*, exchange=False, thirst=True):
    raw = lore_request(exchange=exchange, thirst=thirst)
    helper = json.loads(json.dumps(raw['party'][0]))
    helper.update(actor_id='helper', talents=[], talent_facts={})
    helper['characteristics']['reason'] = 3
    raw['party'].append(helper)
    raw['player_side_activation_order'] = ['helper', 'pc']
    raw['scene']['insight_help'] = [dict(helper_id='helper', opportunity_id='trace',
        skill='recall', gm_confirmation_id='gm:compare-the-tracks')]
    return raw


def insight_step(source, rng):
    return first_step(source, PcInvestigationProof, rng=rng, matches=lambda event: event.test is not None)


class InsightHelpTests(PcPreparedAssertions, TestCase):
    def test_paid_help_respects_the_pool_cap_and_the_exchange_of_only_lore_dice(self):
        for exchange, dice in ((False, 8), (True, 7)):
            with self.subTest(exchange=exchange):
                source = compile_lore(assisted_request(exchange=exchange))
                rng = ScriptedD10((2,) * (3 + dice))
                step = insight_step(source, rng)
                rng.assert_exhausted()
                help_proof, = (proof for entry in step.source.history
                    if type(proof := pc_melee_proof_event(entry)) is PcHelpProof)
                proof = pc_melee_proof_event(step.proof)
                self.assertEqual(help_proof.request.beneficiary_test_id, proof.test.id)
                self.assertTrue(help_proof.execution.slot.executed)
                self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
                self.assertTrue(proof.discovered)
                self.assertEqual(proof.result.trace.rolled_dice, dice)
                self.assertEqual(tuple(mod.amount for mod in proof.test.dice_modifiers
                    if mod.rule_id == HELP_BONUS_RULE_ID), (3,))
                self.assertEqual(tuple(mod.rule_id for mod in proof.test.dice_modifiers
                    if mod.rule_id.startswith(LORE_DICE_RULE_ID)), () if exchange else (
                        LORE_DICE_RULE_ID+':anatomy', LORE_DICE_RULE_ID+':local_history'))
                self.assertEqual(tuple(mod.rule_id for mod in proof.test.quality_modifiers),
                    (POLYMATH_RULE_ID,) if exchange else ())
                self.assertEqual(PcMeleeStep(step.source, step.proof).state, step.state)
                if exchange:
                    forged_test = replace(proof.test, dice_modifiers=())
                    with self.assertRaises(ValueError):
                        PcMeleeStep(step.source, replace(proof, test=forged_test))
                for change in (dict(zone=1), dict(round_number=2), dict(id='another')):
                    other = replace(proof.opportunity, **change)
                    unfunded = replace(proof.test, id=investigation_test_id(step.source, other), dice_modifiers=())
                    self.assertEqual(apply_skill_help(step.source, 'pc', Skill.RECALL, unfunded, drained=False),
                        unfunded)

    def test_help_obeys_the_same_insight_exception_to_drained_as_the_actual_test(self):
        for thirst, dice in ((False, 3), (True, 7)):
            with self.subTest(thirst=thirst):
                source = with_conditions(compile_lore(assisted_request(exchange=True, thirst=thirst)),
                    (Condition.DRAINED, Condition.DISTRACTED))
                rolls = (2,) * 3 + (10,) * source.party[0].pc.toughness + (2,) * dice
                rng = ScriptedD10(rolls)
                step = insight_step(source, rng)
                rng.assert_exhausted()
                proof = pc_melee_proof_event(step.proof)
                self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.DRAINED))
                self.assertEqual(proof.result.trace.rolled_dice, dice)
                self.assertEqual(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in proof.test.dice_modifiers), thirst)
                self.assertEqual(any(mod.rule_id == POLYMATH_RULE_ID and mod.quality is TestQuality.GLORIOUS
                    for mod in proof.test.quality_modifiers), thirst)

    def test_help_does_not_spend_its_action_for_an_insight_in_another_zone(self):
        raw = assisted_request()
        offer, = raw['scene']['investigation_opportunities']
        offer['zone'] = -3
        state = tactical_snapshot(compile_lore(raw), actor='helper')
        self.assertIsNone(selected_insight_help(state))

    def test_paid_help_remains_separate_from_a_clue_and_uses_the_actual_turn_order(self):
        raw = assisted_request()
        raw['scene']['investigation_opportunities'].append(dict(id='clue', actor_id='pc',
            round_number=1, kind='clue', zone=0))
        source = compile_lore(raw)
        clue = first_step(source, PcInvestigationProof, rng=ScriptedD10((2,) * 3))
        self.assertIsNone(clue.proof.test)
        self.assertEqual(clue.source.round_state, clue.state.round_state)
        step = insight_step(source, ScriptedD10((2,) * 11))
        self.assertEqual(step.proof.result.trace.rolled_dice, 8)

        raw['player_side_activation_order'].reverse()
        later = insight_step(compile_lore(raw), ScriptedD10((2,) * 6))
        self.assertEqual(later.proof.result.trace.rolled_dice, 6)
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in later.proof.test.dice_modifiers))

    def test_zero_success_help_can_remove_the_helpers_staggered(self):
        from tests.unit.test_ingestion_models import exposure
        raw = assisted_request()
        helper = raw['party'][1]
        helper['characteristics']['fellowship'] = 4
        helper['talents'] = [paid_talent_document(TalentId.ALLIES_IN_ARMS)]
        source = compile_lore(raw)
        stagger = exposure(target='helper', anchor_actor_id='helper',
            failure_conditions=(Condition.STAGGERED,))
        source = replace(source, battlefield=replace(source.battlefield, toxin_exposures=(stagger,)))
        helper = source.participant('helper')
        rng = ScriptedD10((10,) * (helper.pc.toughness + helper.pc.reason))
        helped = first_step(source, PcHelpProof, rng=rng)
        rng.assert_exhausted()
        self.assertEqual(helped.proof.execution.bonus.bonus_dice, 0)
        self.assertEqual(helped.proof.allies_in_arms.target_id, 'helper')
        self.assertTrue(helped.source.participant('helper').injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(helped.state.participant('helper').injury.conditions.has(Condition.STAGGERED))

    def test_help_rejects_incidental_checks_and_unavailable_helpers_at_admission(self):
        for change in ('clue', 'free-insight', 'lore-test', 'wrong-side', 'missing', 'self',
                'duplicate', 'another-help', 'missing-skill'):
            with self.subTest(change=change):
                raw = assisted_request()
                offer, = raw['scene']['investigation_opportunities']
                help_row, = raw['scene']['insight_help']
                if change in ('clue', 'free-insight'):
                    del offer['skill']
                    offer['applicable_lore_ids'] = []
                    if change == 'clue':
                        offer['kind'] = 'clue'
                elif change == 'lore-test':
                    offer['kind'] = 'lore_test'
                elif change in ('wrong-side', 'self', 'missing'):
                    help_row['helper_id'] = {
                        'wrong-side':'generated-npc:1', 'self':'pc', 'missing':'elsewhere'}[change]
                elif change == 'duplicate':
                    raw['scene']['insight_help'].append(help_row)
                elif change == 'another-help':
                    raw['scene']['aim_help'] = [dict(helper_id='helper', aimer_id='pc',
                        weapon_source_id='bow', target_id='generated-npc:1', round_number=1,
                        skill='awareness', gm_confirmation_id='gm:spot')]
                else:
                    del raw['party'][1]['skills']['recall']
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(raw))

    def test_generated_help_and_insight_survive_the_search_and_replay(self):
        raw = lore_request()
        raw['npc_count'] = {'minimum':2, 'maximum':2}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search'].update(max_candidates=1, exploration_trials=2, finalist_trials=2,
            top_k=1, max_total_trials=4)
        raw['scene'].update(ambush='opposition', insight_help=[dict(helper_id='generated-npc:1',
            opportunity_id='trace', skill='awareness', gm_confirmation_id='gm:point-to-a-track')])
        raw['scene']['investigation_opportunities'][0].update(actor_id='generated-npc:2', zone=1)
        raw['search_space'].update(allowed_lore_sets=[[{'id':'anatomy'}, {'id':'local_history'}]],
            reason=[4], recall=[4], initiative=[3], awareness=[5])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario
        self.assertEqual(source.battlefield.insight_help, command.request.battlefield.insight_help)
        step = insight_step(source, ScriptedD10((2,) * 11))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id, 'generated-npc:2')
        self.assertTrue(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in proof.test.dice_modifiers))
        self.assertIsNone(proof.decline)
        self.assertIsNone(proof.glorious)
        self.assert_same(source)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request, workers=2, batch_size=1))
        self.assertTrue(all(any(row.actor_id == 'generated-npc:1' and row.count == 1
            for row in trial.npc_help_action_counts) for trial in sequential.records))
