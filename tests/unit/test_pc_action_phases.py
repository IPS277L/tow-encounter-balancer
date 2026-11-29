"""Action phases return real proofs; the native owner alone applies them."""
from copy import deepcopy
from unittest import TestCase

from tests.support.pc_heavy_scenarios import critical_death_rng,critical_encounter_source
from tests.support.pc_melee_scripted import ScriptedD10,run_player_victory
from towr.domain.pc_melee_result_models import PcAttackProof,PcIncapacitatedTurnEndProof,PcMeleeStep
from towr.domain.turn_models import CombatActionSlotResult
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_action_preparation import ActionPreparationOutcome,prepare_pc_action
from towr.engine.pc_melee_runner import apply_pc_melee_step,run_pc_melee_scenario
from towr.engine.pc_test_execution import PcCombatDecisions
from towr.engine.pc_turn_completion import resolve_pc_turn_end


class NoDice:
    def __init__(self):self.calls=0
    def randint(self,low,high):
        self.calls+=1
        raise AssertionError('wrong-phase execution must fail before consuming RNG')


def victory_phases():
    result=run_player_victory()
    reservation=next(step for step in result.steps if type(step.proof) is CombatActionSlotResult)
    attack=next(step for step in result.steps if type(step.proof) is PcAttackProof)
    return result,reservation,attack


class PcActionPhaseTests(TestCase):
    def test_preparation_returns_the_actual_reservation_without_changing_its_source(self):
        _,reservation,_=victory_phases()
        source=reservation.source;unchanged=deepcopy(source)
        proof=prepare_pc_action(source)
        self.assertEqual(proof,reservation.proof)
        self.assertEqual(source,unchanged)
        self.assertEqual(source.history,unchanged.history)
        self.assertEqual(PcMeleeStep(source,proof).state,reservation.state)

    def test_reserved_attack_preserves_literal_rng_proof_and_once_only_owner_application(self):
        _,_,attack=victory_phases()
        source=attack.source;unchanged=deepcopy(source)
        rng=ScriptedD10([1,1,1,10,10])
        proof=resolve_reserved_pc_step(source,rng,PcCombatDecisions())
        rng.assert_exhausted()
        self.assertEqual(proof,attack.proof)
        self.assertEqual(source,unchanged)
        self.assertEqual(source.history,unchanged.history)
        step=PcMeleeStep(source,proof)
        self.assertEqual(step.state,attack.state)
        self.assertEqual(apply_pc_melee_step(source,step),attack.state)
        with self.assertRaises(ValueError):apply_pc_melee_step(step.state,step)

    def test_preparation_rejects_missing_turn_reserved_slot_and_executed_slot(self):
        result,_,attack=victory_phases()
        for source in (result.steps[0].source,attack.source,attack.state):
            with self.subTest(history_length=len(source.history)),self.assertRaises(ValueError):
                prepare_pc_action(source)

    def test_execution_rejects_wrong_phases_before_any_rng_or_source_change(self):
        result,reservation,attack=victory_phases()
        for source in (result.steps[0].source,reservation.source,attack.state):
            unchanged=deepcopy(source);rng=NoDice()
            with self.subTest(history_length=len(source.history)),self.assertRaises(ValueError):
                resolve_reserved_pc_step(source,rng,PcCombatDecisions())
            self.assertEqual(rng.calls,0)
            self.assertEqual(source,unchanged)

    def test_actual_actionless_incapacity_source_requests_end_without_reserving_an_action(self):
        rng=critical_death_rng(0)
        result=run_pc_melee_scenario(critical_encounter_source(),rng)
        rng.assert_exhausted()
        step=next(step for step in result.steps if type(step.proof) is PcIncapacitatedTurnEndProof)
        source=step.source;unchanged=deepcopy(source)
        self.assertEqual(source.round_state.active_turn.action_slots,())
        self.assertIs(prepare_pc_action(source),ActionPreparationOutcome.END_TURN)
        end_rng=ScriptedD10([10,10,10,10])
        proof=resolve_pc_turn_end(source,end_rng,PcCombatDecisions())
        end_rng.assert_exhausted()
        self.assertEqual(proof,step.proof)
        self.assertEqual(source,unchanged)
        self.assertEqual(source.history,unchanged.history)
        self.assertEqual(PcMeleeStep(source,proof).state,step.state)

    def test_turn_completion_rejects_missing_turn_before_any_rng_or_source_change(self):
        result,_,_=victory_phases()
        source=result.steps[0].source;unchanged=deepcopy(source);rng=NoDice()
        with self.assertRaisesRegex(ValueError,'active turn'):
            resolve_pc_turn_end(source,rng,PcCombatDecisions())
        self.assertEqual(rng.calls,0)
        self.assertEqual(source,unchanged)
