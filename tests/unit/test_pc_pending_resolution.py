"""One pending proof from actual native prefixes, without applying it early."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10,heavy_prefix,run_first_wound
from towr.domain.injury_models import WoundConsequence
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcWoundCompletionProof,PcHandDropProof,PcBodyConsequenceProof,
    initial_pc_melee_state,
)
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.engine.pc_test_execution import PcCombatDecisions


class NoDice:
    def randint(self,*args):
        raise AssertionError('this mandatory continuation must not draw a die')


def heavy_result(total):
    rng=ScriptedD10(heavy_prefix(total))
    result=run_pc_melee_scenario(make_pc_melee_scenario(enemy_count=3,max_rounds=1),rng)
    rng.assert_exhausted()
    return result


class PendingResolutionTests(TestCase):
    def test_empty_pending_returns_none_without_rng_or_source_mutation(self):
        state=initial_pc_melee_state(make_pc_melee_scenario())
        snapshot=deepcopy(state)
        self.assertIsNone(resolve_pending_pc_step(state,NoDice(),PcCombatDecisions()))
        self.assertEqual(state,snapshot)
        self.assertEqual(state.history,())

    def test_recorded_wound_completion_is_returned_unapplied_and_owner_rejects_reuse(self):
        result=run_first_wound(3)
        step=next(step for step in result.steps if type(step.proof) is PcWoundCompletionProof)
        before=step.source;snapshot=deepcopy(before);history=before.history
        proof=resolve_pending_pc_step(before,NoDice(),PcCombatDecisions())
        self.assertEqual(proof,step.proof)
        self.assertEqual(before,snapshot)
        self.assertIs(before.history,history)
        self.assertIsNotNone(before.pending_wound)
        applied=PcMeleeStep(before,proof)
        self.assertEqual(applied.state,step.state)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(applied.state,proof)

    def test_actual_two_side_hand_drop_uses_the_supplied_rng_and_single_side_finger_needs_none(self):
        result=heavy_result(12)
        drop=next(step for step in result.steps if type(step.proof) is PcHandDropProof)
        snapshot=deepcopy(drop.source)
        rng=ScriptedD10((1,))
        proof=resolve_pending_pc_step(drop.source,rng,PcCombatDecisions())
        rng.assert_exhausted()
        self.assertEqual(proof,drop.proof)
        self.assertEqual(PcMeleeStep(drop.source,proof).state,drop.state)
        fresh=ScriptedD10((10,))
        alternative=resolve_pending_pc_step(drop.source,fresh,PcCombatDecisions())
        fresh.assert_exhausted()
        self.assertEqual(alternative,replace(drop.proof,die=10,hand=PcWeaponHand.RIGHT))
        self.assertIs(alternative.hand,PcWeaponHand.RIGHT)
        self.assertNotEqual(alternative,proof)
        PcMeleeStep(drop.source,alternative) # The ordinary owner admits the independently resolved side.
        self.assertEqual(drop.source,snapshot)
        finger=next(step for step in result.steps if type(step.proof) is PcBodyConsequenceProof
            and step.proof.source.consequence is WoundConsequence.LOSE_RANDOM_FINGER)
        proof=resolve_pending_pc_step(finger.source,NoDice(),PcCombatDecisions())
        self.assertEqual(proof,finger.proof)
        self.assertIsNone(proof.die)
        self.assertEqual(PcMeleeStep(finger.source,proof).state,finger.state)

    def test_actual_teeth_consequence_draws_exactly_one_fresh_die_and_preserves_prior_history(self):
        result=heavy_result(11)
        step=next(step for step in result.steps if type(step.proof) is PcBodyConsequenceProof
            and step.proof.source.consequence is WoundConsequence.LOSE_D10_TEETH)
        snapshot=deepcopy(step.source)
        rng=ScriptedD10((7,))
        proof=resolve_pending_pc_step(step.source,rng,PcCombatDecisions())
        rng.assert_exhausted()
        self.assertEqual(proof,step.proof)
        self.assertEqual(proof.die,7)
        self.assertEqual(proof.count,7)
        self.assertEqual(step.source,snapshot)
        self.assertEqual(PcMeleeStep(step.source,proof).state,step.state)

    def test_unknown_pending_payload_raises_at_the_pure_boundary(self):
        state=initial_pc_melee_state(make_pc_melee_scenario())
        snapshot=deepcopy(state)
        class MalformedPendingInput:
            # Deliberately malformed pure input; never construct or admit a
            # fictional PcMeleeState or append it to the native history.
            pending=(object(),)
            pending_actor_id='pc'
            def __getattr__(self,name):return getattr(state,name)
        with self.assertRaisesRegex(ValueError,'unexpected mandatory PC continuation'):
            resolve_pending_pc_step(MalformedPendingInput(),NoDice(),PcCombatDecisions())
        self.assertEqual(state,snapshot)
