"""Real native Casting pays its Test once and commits its frozen outcome."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_magic_scenarios import magic_scenario
from towr.domain.pc_countercasting_models import PcCastingTestProof, PcCastingCommitProof
from towr.domain.pc_magic_models import PcMiscastRollProof
from towr.domain.pc_melee_models import PcFatePolicy, PcGloriousPolicy
from towr.domain.pc_melee_result_models import (
    PcMeleeStep, PcTurnEndProof, PcMeleeScenarioResult, PcMeleeOutcome, initial_pc_melee_state,
)
from towr.domain.pc_oath_models import oath_step_evidence
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import run_pc_melee_scenario, apply_pc_melee_step


class PrefixDice:
    def __init__(self, prefix): self.prefix=tuple(prefix); self.calls=0

    def randint(self,low,high):
        assert (low,high)==(1,10)
        index=self.calls; self.calls+=1
        return self.prefix[index] if index<len(self.prefix) else 10


def execute(source,prefix):
    result=run_pc_melee_scenario(source,PrefixDice(prefix))
    assert result.unsupported is None
    return result


class CastingWindowNativeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=execute(magic_scenario(reason=3,willpower=5,level=4,enemies=1),(1,1,1))

    def phases(self,result=None):
        result=self.result if result is None else result
        start,=(step for step in result.steps if type(step.proof) is PcCastingTestProof)
        commit,=(step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        return start,commit

    def test_actual_test_is_frozen_and_one_slot_executes_once(self):
        start,commit=self.phases()
        self.assertIsNotNone(start.state.casting_window)
        self.assertIsNone(commit.state.casting_window)
        self.assertEqual(start.proof.execution.casting.test.trace.initial_values,(1,1,1))
        self.assertEqual(start.proof.execution.casting,commit.proof.casting.execution.casting)
        self.assertTrue(start.state.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(commit.state.round_state,commit.source.round_state)
        self.assertEqual(commit.state.participant('pc1').injury,commit.source.participant('pc1').injury)
        self.assertEqual(commit.state.participant('pc1').fate,commit.source.participant('pc1').fate)
        self.assertEqual(self.result.executed_actions,2)  # One Casting and one NPC Attack.
        self.assertFalse(oath_step_evidence(commit.proof))
        self.assertTrue(oath_step_evidence(start.proof))

    def test_complete_native_journal_replays(self):
        current=initial_pc_melee_state(self.result.source)
        for step in self.result.steps: current=apply_pc_melee_step(current,step)
        self.assertEqual(current,self.result.state)

    def test_open_window_cannot_repeat_test_skip_commit_or_end_the_battle(self):
        start,commit=self.phases()
        with self.assertRaises(ValueError): PcMeleeStep(start.state,start.proof)
        with self.assertRaises(ValueError): PcMeleeStep(commit.state,commit.proof)
        ending=next(step for step in self.result.steps if type(step.proof) is PcTurnEndProof
                    and step.proof.result.completed_turn.actor_id=='pc1')
        with self.assertRaises(ValueError): PcMeleeStep(start.state,ending.proof)
        prefix=self.result.steps[:self.result.steps.index(start)+1]
        with self.assertRaises(ValueError):
            PcMeleeScenarioResult(self.result.source,prefix,PcMeleeOutcome.ROUND_LIMIT)

    def test_forged_raw_test_and_final_selection_are_rejected(self):
        start,commit=self.phases()
        forged=deepcopy(start.proof)
        object.__setattr__(forged.execution.casting,'latest_roll_successes',0)
        with self.assertRaises((TypeError,ValueError)): PcMeleeStep(start.source,forged)
        wrong=replace(commit.proof,casting=replace(commit.proof.casting,spell_id=None))
        with self.assertRaises(ValueError): PcMeleeStep(commit.source,wrong)
        from towr.domain.pc_magic_models import complete_pc_casting
        with self.assertRaises(ValueError):
            complete_pc_casting(start.source,start.proof.execution.casting.test,
                start.proof.fate_decline,start.proof.glorious,request_override=start.proof.request)

    def test_raw_nines_produce_one_miscast_after_commit(self):
        result=execute(magic_scenario(reason=3,willpower=5,level=1,enemies=1),(9,9,9,1,1,1))
        start,commit=self.phases(result)
        roll,=(step for step in result.steps if type(step.proof) is PcMiscastRollProof)
        self.assertEqual(start.state.participant('pc1').magic.miscast_dice,3)
        self.assertIsNone(start.state.magic_pending)
        self.assertEqual(roll.proof.request.pool_dice_count,3)
        self.assertLess(result.steps.index(commit),result.steps.index(roll))
        self.assertEqual(result.state.participant('pc1').magic.miscast_dice,0)

    def test_fate_glorious_is_paid_at_test_and_not_again_at_commit(self):
        source=magic_scenario(reason=2,willpower=5,level=4,enemies=1)
        member=replace(source.party[0],fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),minimum_remaining_spends=0,maximum_initial_successes=0))
        result=execute(replace(source,party=(member,)),(10,10,1,1))
        start,commit=self.phases(result)
        self.assertIsNotNone(start.proof.glorious)
        self.assertEqual(start.proof.execution.casting.test.trace.final_values,(1,1))
        self.assertEqual(start.state.participant('pc1').fate,start.proof.glorious.state)
        self.assertEqual(commit.state.participant('pc1').fate,start.proof.glorious.state)
