from dataclasses import replace
import unittest

from tests.helpers import SequenceRandom
from towr.domain.dispeller_countercasting_models import (
    DispellerCountercastingReaction, DispellerCountercastingRequest,
    DispellerCountercastingResult, DispellerCountercastingProjection,
)
from towr.domain.magic_models import CastingTestRequest, WizardMagicState
from towr.domain.magic_willpower_models import MagicWillpowerPurpose, MagicWillpowerTestRequest
from towr.domain.test_models import OpposedSide, TestProfile, TestRequest, TieBreak
from towr.rules.casting_test_resolution import resolve_casting_test
from towr.rules.dispeller_countercasting_resolution import resolve_dispeller_countercasting
from towr.rules.magic_willpower_resolution import resolve_magic_willpower_test


def casting(values=(1, 2, 3), *, prefix='cast', state=WizardMagicState()):
    source = CastingTestRequest(prefix + ':source', 'caster', 'magic:lore',
        TestRequest(prefix + ':test', TestProfile(len(values), 5)), state)
    return source, resolve_casting_test(source, SequenceRandom(values))


def reaction(actor='reactor', values=(1,), *, prefix=None, level=4,
        state=WizardMagicState(), winner=OpposedSide.INITIATOR):
    prefix = prefix or actor
    source = MagicWillpowerTestRequest(prefix + ':magic', actor,
        MagicWillpowerPurpose.COUNTERCASTING,
        TestRequest(prefix + ':test', TestProfile(len(values), 5)), state, level)
    receipt = resolve_magic_willpower_test(source, SequenceRandom(values))
    return DispellerCountercastingReaction(prefix + ':reaction', receipt, True, True,
        TieBreak('RULE-TEST-003:initiator', winner))


def request(*reactions, prefix='window', round_number=1, previous=(), values=(1, 2, 3),
        state=WizardMagicState(), level=4):
    cast_source, cast_result = casting(values, prefix=prefix + ':cast', state=state)
    return DispellerCountercastingRequest(prefix, 'battle', round_number,
        cast_source, cast_result, level, tuple(reactions), previous)


class DispellerCountercastingTests(unittest.TestCase):
    def test_native_arithmetic_keeps_overflow_source_without_claiming_native_settlement(self):
        source=request(reaction('first',(9,),level=0),reaction('second',(1,)))
        with self.assertRaises(ValueError): DispellerCountercastingResult(source)
        result=DispellerCountercastingProjection(source)
        self.assertEqual(result.contribution,2)
        self.assertEqual(result.reactor_receipts[0],source.reactions[0].willpower)
        self.assertIsNotNone(result.reactor_receipts[0].roll_request)
        self.assertEqual(len(result.pending_miscasts),1)

    def test_native_arithmetic_cannot_resume_a_casting_attempt_ended_by_caster_overflow(self):
        source=request(reaction('first',(1,)),reaction('second',(1,)),values=(9,9,9),level=1)
        with self.assertRaises(ValueError): DispellerCountercastingProjection(source)

    def test_preserves_raw_casting_test_potency_and_previous_progress(self):
        before = WizardMagicState(casting_successes=2, casting_lore_id='magic:lore',
            latest_casting_roll_successes=2)
        source = request(reaction(values=(1, 2, 3, 4)), state=before)
        result = resolve_dispeller_countercasting(source)
        self.assertEqual(result.contribution, 0)
        self.assertEqual(result.state.casting_successes, 2)
        self.assertEqual(result.state.latest_casting_roll_successes, 3)
        self.assertEqual(result.raw_potency, 3)
        self.assertIs(result.source.casting_result.test, source.casting_result.test)
        self.assertEqual(result.caster_follow_ups[0].amount, 1)
        self.assertEqual(result.caster_follow_ups[0].target_id, 'caster')

    def test_sequential_reactors_compare_against_remaining_contribution(self):
        source = request(reaction('first', (1,)), reaction('second', (1, 2, 3)),
            reaction('third', (1,)))
        result = resolve_dispeller_countercasting(source)
        self.assertEqual(tuple(step.previous_contribution for step in result.steps), (3, 2, 0))
        self.assertEqual(tuple(step.contribution for step in result.steps), (2, 0, 0))
        self.assertEqual(len(result.caster_follow_ups), 2)
        self.assertEqual(result.state.miscast_dice, 2)
        self.assertEqual(result.used_actor_rounds, (('first', 1), ('second', 1), ('third', 1)))

    def test_positive_tie_with_initiator_winner_gives_one_progress(self):
        result = resolve_dispeller_countercasting(request(reaction(values=(1, 2, 3))))
        self.assertEqual(result.contribution, 1)
        self.assertTrue(result.steps[0].tie_break_applied)
        self.assertEqual(result.caster_follow_ups, ())

    def test_explicit_opponent_tie_winner_gives_zero_progress(self):
        result = resolve_dispeller_countercasting(request(
            reaction(values=(1, 2, 3), winner=OpposedSide.OPPONENT)))
        self.assertEqual(result.contribution, 0)
        self.assertEqual(result.caster_follow_ups, ())

    def test_tie_does_not_count_ones(self):
        result = resolve_dispeller_countercasting(request(
            reaction(values=(1, 1), winner=OpposedSide.INITIATOR), values=(4, 4)))
        self.assertEqual(result.contribution, 1)

    def test_zero_zero_has_no_tie_or_progress(self):
        result = resolve_dispeller_countercasting(request(reaction(values=(10,)), values=(10,)))
        self.assertEqual(result.contribution, 0)
        self.assertFalse(result.steps[0].tie_break_applied)
        self.assertEqual(result.caster_follow_ups, ())

    def test_zero_reactor_successes_preserve_positive_contribution(self):
        result = resolve_dispeller_countercasting(request(reaction(values=(10,))))
        self.assertEqual(result.contribution, 3)

    def test_initial_and_reactor_nines_belong_to_their_respective_pools(self):
        result = resolve_dispeller_countercasting(request(reaction(values=(1, 9)), values=(1, 9)))
        self.assertEqual(result.state.miscast_dice, 1)
        self.assertEqual(result.caster_follow_ups[0].target_id, 'caster')
        self.assertEqual(result.reactor_receipts[0].state.miscast_dice, 1)
        self.assertEqual(result.reactor_receipts[0].increase.target_id, 'reactor')
        self.assertEqual(result.pending_miscasts, ())

    def test_lawful_level_zero_reactor_returns_real_miscast_request(self):
        result = resolve_dispeller_countercasting(request(reaction(values=(9,), level=0)))
        self.assertEqual(len(result.pending_miscasts), 1)
        self.assertEqual(result.pending_miscasts[0].target_id, 'reactor')
        self.assertEqual(result.pending_miscasts[0].pool_dice_count, 1)

    def test_extra_caster_die_can_trigger_miscast(self):
        state = WizardMagicState(miscast_dice=1)
        result = resolve_dispeller_countercasting(request(reaction(values=(1, 2, 3, 4)),
            state=state, level=1))
        self.assertEqual(result.state.miscast_dice, 2)
        self.assertEqual(result.pending_miscasts[0].target_id, 'caster')
        self.assertEqual(result.pending_miscasts[0].pool_dice_count, 2)

    def test_no_later_reactor_before_either_mandatory_miscast_finishes(self):
        for source in (
            request(reaction('first', (9,), level=0), reaction('next')),
            request(reaction('first', (1, 2, 3, 4)), reaction('next'),
                state=WizardMagicState(miscast_dice=1), level=1),
            request(reaction('first'), reaction('next'), values=(9, 9), level=1),
        ):
            with self.subTest(source=source.id), self.assertRaises(ValueError):
                resolve_dispeller_countercasting(source)

    def test_original_casting_miscast_can_be_returned_without_reactions(self):
        result = resolve_dispeller_countercasting(request(values=(9, 9), level=1))
        self.assertEqual(result.steps, ())
        self.assertEqual(result.pending_miscasts[0].pool_dice_count, 2)

    def test_initial_overflow_allows_first_opposed_exchange_and_preserves_raw_potency(self):
        before = WizardMagicState(casting_successes=3, casting_lore_id='magic:lore',
            latest_casting_roll_successes=3)
        source = request(reaction(values=(10,)), values=(1, 9, 9), level=1, state=before)
        result = resolve_dispeller_countercasting(source)
        self.assertEqual(len(result.steps), 1)
        self.assertEqual(result.contribution, 1)
        self.assertEqual(result.state.casting_successes, 4)
        self.assertEqual(result.state.latest_casting_roll_successes, 1)
        self.assertIs(result.source.casting_result.test, source.casting_result.test)
        self.assertEqual(result.used_actor_rounds, (('reactor', 1),))
        self.assertEqual(len(result.pending_miscasts), 1)
        self.assertEqual(result.pending_miscasts[0].target_id, 'caster')
        self.assertEqual(result.pending_miscasts[0].pool_dice_count, 2)

    def test_initial_overflow_and_first_extra_die_emit_one_final_caster_miscast_then_reactor(self):
        result = resolve_dispeller_countercasting(request(
            reaction(values=(1, 2, 9), level=0), values=(1, 9, 9), level=1))
        self.assertEqual(result.state.miscast_dice, 3)
        self.assertEqual(result.casting_pool_resolution.roll_request.pool_dice_count, 2)
        self.assertEqual(result.steps[0].caster_pool_resolution.roll_request.pool_dice_count, 3)
        self.assertEqual(tuple(roll.target_id for roll in result.pending_miscasts), ('caster', 'reactor'))
        self.assertEqual(tuple(roll.pool_dice_count for roll in result.pending_miscasts), (3, 1))
        self.assertEqual(result.pending_miscasts[0].source_resolution_id,
            result.source.id + ':first-opposed-exchange:increase')
        self.assertEqual(result.steps[0].caster_pool_resolution.previous_miscast_dice, 0)
        self.assertEqual(result.steps[0].caster_pool_resolution.dice_added, 3)
        self.assertEqual(tuple(increase.amount for increase in result.caster_follow_ups), (2, 1))
        self.assertEqual(result.caster_follow_ups[0].source_id, result.source.casting_source.test.id)
        self.assertEqual(result.caster_follow_ups[1].source_id,
            result.steps[0].reaction.willpower.source.test.id)
        self.assertNotIn(result.casting_pool_resolution.roll_request, result.pending_miscasts)
        self.assertEqual(result.contribution, 0)
        self.assertEqual(result.raw_potency, 1)

    def test_initial_overflow_positive_tie_still_gives_one_cv_progress(self):
        result = resolve_dispeller_countercasting(request(reaction(values=(1,)),
            values=(1, 9, 9), level=1))
        self.assertEqual(result.contribution, 1)
        self.assertEqual(result.raw_potency, 1)
        self.assertIsNone(result.steps[0].caster_increase)
        self.assertEqual(len(result.pending_miscasts), 1)
        self.assertEqual(result.pending_miscasts[0].pool_dice_count, 2)

    def test_atomic_initial_exchange_keeps_the_preexisting_safe_pool(self):
        result = resolve_dispeller_countercasting(request(reaction(values=(1, 2)),
            values=(1, 9), level=1, state=WizardMagicState(miscast_dice=1)))
        pool = result.steps[0].caster_pool_resolution
        self.assertEqual(pool.previous_miscast_dice, 1)
        self.assertEqual(pool.dice_added, 2)
        self.assertEqual(pool.state.miscast_dice, 3)
        self.assertEqual(tuple(increase.amount for increase in result.caster_follow_ups), (1, 1))
        self.assertEqual(len(result.pending_miscasts), 1)
        self.assertEqual(result.pending_miscasts[0].pool_dice_count, 3)

    def test_initial_overflow_remains_a_barrier_without_new_die_from_first_reactor(self):
        source = request(reaction('first', (10,)), reaction('next', (10,)),
            values=(1, 9, 9), level=1)
        with self.assertRaisesRegex(ValueError, 'mandatory Miscast'):
            resolve_dispeller_countercasting(source)

    def test_comparison_overflow_also_orders_caster_before_reactor(self):
        result = resolve_dispeller_countercasting(request(
            reaction(values=(1, 2, 3, 4, 9), level=0), state=WizardMagicState(miscast_dice=1), level=1))
        self.assertEqual(tuple(roll.target_id for roll in result.pending_miscasts), ('caster', 'reactor'))
        self.assertEqual(tuple(roll.pool_dice_count for roll in result.pending_miscasts), (2, 1))

    def test_prefix_extension_has_same_original_receipt_and_unchanged_first_step(self):
        source = request(reaction('first', (1,)))
        first = resolve_dispeller_countercasting(source)
        extended = resolve_dispeller_countercasting(replace(source,
            reactions=(*source.reactions, reaction('next', (1,)))))
        self.assertEqual(extended.steps[:1], first.steps)
        self.assertEqual(extended.contribution, 1)
        self.assertIs(extended.source.casting_result, first.source.casting_result)

    def test_once_round_survives_other_casting_windows(self):
        first = resolve_dispeller_countercasting(request(reaction()))
        with self.assertRaises(ValueError):
            request(reaction(prefix='again'), prefix='next', previous=(first,))
        later = resolve_dispeller_countercasting(request(reaction(prefix='later'), prefix='next',
            previous=(first,), round_number=2))
        self.assertEqual(later.used_actor_rounds, (('reactor', 2),))

    def test_same_actor_cannot_react_twice_in_one_window(self):
        with self.assertRaises(ValueError):
            request(reaction(prefix='first'), reaction(prefix='second'))

    def test_same_casting_window_cannot_replay_as_a_new_window(self):
        source = request(reaction())
        result = resolve_dispeller_countercasting(source)
        with self.assertRaises(ValueError):
            replace(source, id='another', reactions=(), previous_windows=(result,))

    def test_history_rejects_foreign_future_duplicate_and_missing_prefix(self):
        first = resolve_dispeller_countercasting(request(prefix='first'))
        second = resolve_dispeller_countercasting(request(prefix='second', previous=(first,)))
        for change in (
            dict(battle_id='foreign'), dict(round_number=0),
            dict(previous_windows=(first, first)), dict(previous_windows=(second,)),
            dict(previous_windows=[first]), dict(round_number=True),
        ):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(request(prefix='third', previous=(first, second)), **change)

    def test_out_of_range_or_non_enemy_completed_tests_are_rejected(self):
        base = reaction()
        for change in (dict(caster_in_long_range=False), dict(enemy_confirmed=False),
                dict(caster_in_long_range=1), dict(enemy_confirmed=1)):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(base, **change)

    def test_cannot_reuse_maintaining_test_or_countercast_self(self):
        base = reaction()
        maintaining = replace(base.willpower.source, purpose=MagicWillpowerPurpose.MAINTAINING)
        with self.assertRaises(ValueError):
            replace(base, willpower=replace(base.willpower, source=maintaining))
        with self.assertRaises(ValueError):
            request(reaction('caster'))

    def test_duplicate_source_ids_are_rejected(self):
        base = reaction()
        with self.assertRaises(ValueError):
            request(replace(base, id=base.willpower.source.test.id))

    def test_changed_casting_source_or_derived_result_is_rejected(self):
        base = request(reaction())
        bad = replace(base.casting_result, previous_casting_successes=10)
        with self.assertRaises(ValueError):
            replace(base, casting_result=bad)
        with self.assertRaises(TypeError):
            replace(base, casting_result=replace(base.casting_result, miscast_dice_added=False))
        wrong = replace(base.casting_source,
            test=replace(base.casting_source.test, profile=TestProfile(3, 4)))
        with self.assertRaises(ValueError):
            replace(base, casting_source=wrong)

    def test_forged_magic_receipt_and_history_result_are_rejected(self):
        base = reaction()
        forged = replace(base.willpower)
        object.__setattr__(forged, 'miscast_dice_added', 7)
        with self.assertRaises(ValueError):
            replace(base, willpower=forged)
        previous = resolve_dispeller_countercasting(request())
        object.__setattr__(previous, 'contribution', 99)
        with self.assertRaises(ValueError):
            request(prefix='later', previous=(previous,))

    def test_lists_and_forged_result_constructor_are_rejected(self):
        with self.assertRaises(TypeError):
            replace(request(), reactions=[reaction()])
        with self.assertRaises(TypeError):
            DispellerCountercastingResult(request(), contribution=100)

    def test_forged_history_cannot_reuse_actor_between_two_past_windows(self):
        first = resolve_dispeller_countercasting(request(reaction(), prefix='first'))
        second = resolve_dispeller_countercasting(request(reaction(prefix='again'), prefix='second'))
        # Manufacture an impossible prefix while retaining otherwise genuine
        # Test receipts and all arithmetic caches, bypassing the constructor.
        object.__setattr__(second.source, 'previous_windows', (first,))
        with self.assertRaises(ValueError):
            request(prefix='third', previous=(first, second))

    def test_bool_cannot_forge_one_in_canonical_history_caches(self):
        previous = resolve_dispeller_countercasting(request(values=(1,), prefix='first'))
        object.__setattr__(previous, 'contribution', True)
        with self.assertRaises(ValueError):
            request(prefix='next', previous=(previous,))


if __name__ == '__main__':
    unittest.main()
