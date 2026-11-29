"""Round control sees actual completed consequences, never unfinished Wounds."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import (
    ScriptedD10,first_wound_script,heavy_prefix,run_first_wound,run_player_victory,
)
from towr.domain.pc_melee_result_models import PcMeleeOutcome,PcMeleeStep,PcWoundCompletionProof
from towr.domain.turn_models import CombatTurnStartResult
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_phase_results import PcEncounterStop
from towr.engine.pc_round_execution import resolve_pc_round_step
from towr.engine.pc_test_execution import PcCombatDecisions


class NoDice:
    def __init__(self):self.calls=0
    def randint(self,low,high):
        self.calls+=1
        raise AssertionError('round control must not consume RNG here')


class PcControlPhaseTests(TestCase):
    def test_initial_round_returns_actual_turn_start_without_mutation_or_rng(self):
        result=run_player_victory()
        step=result.steps[0]
        self.assertIs(type(step.proof),CombatTurnStartResult)
        source=step.source;unchanged=deepcopy(source);rng=NoDice()
        proof=resolve_pc_round_step(source,rng,PcCombatDecisions())
        self.assertEqual(proof,step.proof)
        self.assertEqual(PcMeleeStep(source,proof).state,step.state)
        self.assertEqual(source,unchanged)
        self.assertEqual(rng.calls,0)

    def test_actual_round_limit_returns_only_stop_without_an_extra_action(self):
        result=run_first_wound(1)
        source=result.state;unchanged=deepcopy(source);rng=NoDice()
        self.assertIs(result.outcome,PcMeleeOutcome.ROUND_LIMIT)
        self.assertTrue(source.round_state.round_complete)
        stop=resolve_pc_round_step(source,rng,PcCombatDecisions())
        self.assertEqual(stop,PcEncounterStop(PcMeleeOutcome.ROUND_LIMIT))
        self.assertEqual(source,unchanged)
        self.assertEqual(rng.calls,0)

    def test_actual_victory_returns_only_stop_without_an_extra_action(self):
        result=run_player_victory()
        source=result.state;unchanged=deepcopy(source);rng=NoDice()
        stop=resolve_pc_round_step(source,rng,PcCombatDecisions())
        self.assertEqual(stop,PcEncounterStop(PcMeleeOutcome.OBJECTIVE_ACHIEVED))
        self.assertEqual(source,unchanged)
        self.assertEqual(rng.calls,0)

    def test_early_stop_cannot_bypass_ordinary_result_admission(self):
        scenario=make_pc_melee_scenario();unchanged=deepcopy(scenario);rng=NoDice()
        with patch('towr.engine.pc_melee_runner.resolve_pc_reaction_step',
                   return_value=PcEncounterStop(PcMeleeOutcome.OBJECTIVE_ACHIEVED)):
            with self.assertRaisesRegex(ValueError,'cannot finish without an executed action'):
                run_pc_melee_scenario(scenario,rng)
        self.assertEqual(scenario,unchanged)
        self.assertEqual(rng.calls,0)

    def test_runner_resolves_pending_wounds_before_considering_terminal_control(self):
        cases=((make_pc_melee_scenario(enemy_count=3,max_rounds=1),heavy_prefix(24),
                PcMeleeOutcome.PARTY_DEFEATED),
               (make_pc_melee_scenario(max_rounds=1),first_wound_script(4),
                PcMeleeOutcome.ROUND_LIMIT))
        for scenario,values,outcome in cases:
            with self.subTest(outcome=outcome):
                def admitted_round(source,rng,decisions):
                    self.assertIsNone(source.pending_wound)
                    self.assertFalse(source.pending)
                    return resolve_pc_round_step(source,rng,decisions)
                rng=ScriptedD10(values)
                with patch('towr.engine.pc_melee_runner.resolve_pc_round_step',
                           side_effect=admitted_round) as round_phase:
                    result=run_pc_melee_scenario(scenario,rng)
                rng.assert_exhausted()
                self.assertGreater(round_phase.call_count,0)
                self.assertIs(result.outcome,outcome)
                self.assertTrue(any(type(step.proof) is PcWoundCompletionProof for step in result.steps))
                self.assertIsNone(result.state.pending_wound)
                self.assertFalse(result.state.pending)
                if outcome is PcMeleeOutcome.PARTY_DEFEATED:
                    self.assertTrue(any(step.state.pending_wound is not None
                                        and not step.state.live_party for step in result.steps))
