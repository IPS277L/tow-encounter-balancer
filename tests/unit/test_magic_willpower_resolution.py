"""Actual Rule-of-Nine rolls shared by all three Dispeller Willpower roles."""
from copy import deepcopy
from dataclasses import replace
import unittest

from tests.helpers import SequenceRandom
from towr.domain.magic_models import WizardMagicState,MiscastPoolOutcome
from towr.domain.magic_willpower_models import (MagicWillpowerPurpose,MagicWillpowerTestRequest,
    MagicWillpowerTestResult,guarded_magic_willpower_test)
from towr.domain.test_models import (TestProfile,TestRequest,TestResult,TestQuality,QualityModifier,
    DiceModifier,RerollLock)
from towr.rules.magic_willpower_resolution import resolve_magic_willpower_test,complete_magic_willpower_test
from towr.rules.test_resolution import resolve_test,RerollAllFailures,KeepAllFailures


def request(*,purpose=MagicWillpowerPurpose.COUNTERCASTING,quality=TestQuality.NORMAL,
        actor='reactor',level=2,state=WizardMagicState()):
    return MagicWillpowerTestRequest('magic:'+purpose.value,actor,purpose,
        TestRequest('willpower:'+purpose.value,TestProfile(3,5),quality_modifiers=(
            () if quality is TestQuality.NORMAL else (QualityModifier('scene:quality',quality),))),state,level)


class MagicalWillpowerTests(unittest.TestCase):
    def assert_exhausted(self,rng):
        with self.assertRaises(StopIteration):rng.randint(1,10)

    def test_all_three_roles_register_own_nines_without_creating_casting_progress(self):
        for purpose in MagicWillpowerPurpose:
            with self.subTest(purpose=purpose):
                source=request(purpose=purpose)
                rng=SequenceRandom([1,9,10]);result=resolve_magic_willpower_test(source,rng)
                self.assert_exhausted(rng)
                self.assertEqual(result.test.successes,1)
                self.assertEqual(result.miscast_dice_added,1)
                self.assertEqual(result.increase.target_id,'reactor')
                self.assertEqual(result.increase.source_id,source.test.id)
                self.assertEqual(result.state,WizardMagicState(miscast_dice=1))
                self.assertIsNone(result.roll_request)

    def test_glorious_locks_initial_nine_and_counts_nine_from_a_legal_reroll(self):
        source=request(quality=TestQuality.GLORIOUS,level=1)
        rng=SequenceRandom([9,10,8,2,9])
        result=resolve_magic_willpower_test(source,rng,decisions=RerollAllFailures());self.assert_exhausted(rng)
        self.assertEqual(result.test.trace.initial_values,(9,10,8))
        self.assertEqual(result.test.trace.final_values,(9,2,9))
        self.assertEqual(tuple(roll.index for roll in result.test.trace.rerolls),(1,2))
        self.assertEqual(result.miscast_dice_added,2)
        self.assertIs(result.pool_resolution.outcome,MiscastPoolOutcome.MISCAST_TRIGGERED)
        self.assertEqual(result.roll_request.pool_dice_count,2)
        self.assertEqual(result.state.miscast_dice,2)

    def test_optional_glorious_choices_remain_recorded_not_replaced(self):
        source=request(quality=TestQuality.GLORIOUS)
        result=resolve_magic_willpower_test(source,SequenceRandom([9,10,1]),decisions=KeepAllFailures())
        self.assertEqual(result.test.trace.rerolls,())
        self.assertEqual(complete_magic_willpower_test(source,result.test),result)

    def test_grim_counts_nine_produced_by_required_reroll(self):
        source=request(quality=TestQuality.GRIM)
        rng=SequenceRandom([1,9,10,9]);result=resolve_magic_willpower_test(source,rng);self.assert_exhausted(rng)
        self.assertEqual(result.test.trace.final_values,(9,9,10))
        self.assertEqual(result.miscast_dice_added,2)
        self.assertIsNone(result.roll_request)  # Equal to Level is still safe.

    def test_existing_casting_progress_lore_and_potency_are_preserved(self):
        initial=WizardMagicState(1,5,'elementalism',2)
        source=request(state=initial);before=deepcopy(source)
        result=resolve_magic_willpower_test(source,SequenceRandom([1,9,10]))
        self.assertEqual(result.state,WizardMagicState(2,5,'elementalism',2))
        self.assertEqual(source,before)
        self.assertIsNone(result.roll_request)

    def test_threshold_uses_entire_own_pool_without_cleanup_or_extra_rng(self):
        source=request(state=WizardMagicState(miscast_dice=2))
        rng=SequenceRandom([9,9,10]);result=resolve_magic_willpower_test(source,rng);self.assert_exhausted(rng)
        self.assertEqual(result.roll_request.pool_dice_count,4)
        self.assertEqual(result.roll_request.target_id,source.actor_id)
        self.assertEqual(result.state.miscast_dice,4)
        with self.assertRaises(ValueError):replace(source,state=result.state)

    def test_zero_wizard_level_has_no_safe_capacity(self):
        source=request(level=0)
        result=resolve_magic_willpower_test(source,SequenceRandom([9,1,10]))
        self.assertEqual(result.roll_request.pool_dice_count,1)
        self.assertEqual(result.state.casting_successes,0)

    def test_no_nines_does_not_create_a_pool_event_or_change_state(self):
        source=request(state=WizardMagicState(miscast_dice=1))
        result=resolve_magic_willpower_test(source,SequenceRandom([1,2,10]))
        self.assertEqual(result.miscast_dice_added,0)
        self.assertIsNone(result.increase);self.assertIsNone(result.pool_resolution)
        self.assertIs(result.state,source.state)

    def test_one_die_minimum_uses_book_threshold_and_still_registers_nine(self):
        source=request(level=0)
        source=replace(source,test=replace(source.test,dice_modifiers=(DiceModifier('scene:penalty',-8),)))
        result=resolve_magic_willpower_test(source,SequenceRandom([9]))
        self.assertTrue(result.test.trace.minimum_die_rule_applied)
        self.assertEqual(result.test.trace.threshold,1)
        self.assertEqual(result.test.successes,0)
        self.assertEqual(result.miscast_dice_added,1)

    def test_final_test_from_foreign_source_or_without_guard_is_rejected(self):
        source=request()
        for test in (replace(guarded_magic_willpower_test(source),id='foreign'),source.test):
            result=resolve_test(test,SequenceRandom([1,9,10]))
            with self.assertRaises(ValueError):complete_magic_willpower_test(source,result)

    def test_same_id_changed_profile_or_modifiers_cannot_substitute_a_final_test(self):
        source=request();guarded=guarded_magic_willpower_test(source)
        for test in (replace(guarded,profile=TestProfile(3,6)),
                replace(guarded,dice_modifiers=(DiceModifier('foreign:rule',-1),))):
            rng=SequenceRandom([1,9,10] if test.profile.base_dice+sum(m.amount for m in test.dice_modifiers)==3 else [1,9])
            result=resolve_test(test,rng)
            with self.assertRaises(ValueError):complete_magic_willpower_test(source,result)

    def test_equal_boolean_trace_counters_are_not_accepted_as_integers(self):
        source=request();actual=resolve_magic_willpower_test(source,SequenceRandom([9,10,10]))
        forged=TestResult(replace(actual.test.trace,successes=False))
        with self.assertRaises(TypeError):complete_magic_willpower_test(source,forged)

    def test_typed_source_and_nine_lock_ownership_are_required(self):
        source=request()
        for changes in (dict(purpose='countercasting'),dict(wizard_level=True),dict(wizard_level=5),
                dict(actor_id=' '),dict(state=WizardMagicState(miscast_dice=3))):
            with self.assertRaises((TypeError,ValueError)):replace(source,**changes)
        for lock in (RerollLock('foreign:nine',9),RerollLock('RULE-MAGIC-003:rule-of-nine',8)):
            with self.assertRaises(ValueError):replace(source,test=replace(source.test,reroll_locks=(lock,)))
        with self.assertRaises(TypeError):guarded_magic_willpower_test(source.test)

    def test_completion_is_pure_and_keeps_derived_result_fields_canonical(self):
        source=request();test=resolve_test(guarded_magic_willpower_test(source),SequenceRandom([1,9,10]))
        result=MagicWillpowerTestResult(source,test)
        self.assertEqual(replace(result),result)
        with self.assertRaises(ValueError):replace(result,miscast_dice_added=0)
        self.assertIn('RULE-MAGIC-003:rule-of-nine',result.applied_rule_ids)


if __name__=='__main__':unittest.main()
