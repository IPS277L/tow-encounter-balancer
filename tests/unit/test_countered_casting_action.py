from dataclasses import replace
import unittest

from tests.helpers import SequenceRandom
from tests.unit.test_k1_casting_action_execution import (
    casting_request, execution_request, reserve_action, spell_improvise, started_turn,
)
from towr.domain.action_execution_models import (
    CastingActionMiscastPreparationRequest, CastingActionPostTestRequest,
)
from towr.domain.dispeller_countercasting_models import (
    DispellerCountercastingReaction, DispellerCountercastingRequest,
)
from towr.domain.fate_models import FateGloriousSpendRequest, FateSessionState
from towr.domain.magic_models import (
    CastingChoice, CastingDecisionRequest, CastingSpellSelection, MiscastPreparationRequest,
    MiscastPoolOutcome, WizardMagicState,
)
from towr.domain.magic_willpower_models import MagicWillpowerPurpose, MagicWillpowerTestRequest
from towr.domain.test_models import DiceModifier, OpposedSide, TestProfile, TestRequest, TieBreak
from towr.rules.casting_action_execution import (
    _complete_casting_attempt_after_test, execute_casting_attempt,
    prepare_casting_action_miscast, resolve_casting_action_post_test,
)
from towr.rules.casting_test_resolution import _complete_casting_test, resolve_casting_test
from towr.rules.dispeller_countercasting_resolution import resolve_dispeller_countercasting
from towr.rules.fate_resolution import spend_fate_for_glorious
from towr.rules.magic_willpower_resolution import resolve_magic_willpower_test
from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
from towr.rules.test_resolution import RerollAllFailures, complete_test, roll_test_initial


def action_source(state=WizardMagicState()):
    clock = reserve_action(started_turn(), spell_improvise())
    return execution_request(clock, casting=casting_request(state=state))


def counter_receipt(source, raw, values=(1,), *, level=2, reactor_level=4, round_number=1):
    magical = resolve_magic_willpower_test(MagicWillpowerTestRequest('reactor:magic', 'enemy',
        MagicWillpowerPurpose.COUNTERCASTING,
        TestRequest('reactor:test', TestProfile(len(values), 5)), WizardMagicState(), reactor_level),
        SequenceRandom(values))
    reaction = DispellerCountercastingReaction('reaction', magical, True, True,
        TieBreak('RULE-TEST-003:initiator', OpposedSide.INITIATOR))
    return resolve_dispeller_countercasting(DispellerCountercastingRequest('counter:window', 'battle',
        round_number, source, raw, level, (reaction,)))


def countered(values=(1, 2, 10), reactor=(1,), *, state=WizardMagicState(), level=2, reactor_level=4):
    source = action_source(state)
    raw = resolve_casting_test(source.casting_request, SequenceRandom(values))
    counter = counter_receipt(source.casting_request, raw, reactor, level=level, reactor_level=reactor_level)
    execution = _complete_casting_attempt_after_test(source, raw, countercasting=counter)
    return source, raw, counter, execution


def post_request(execution, *, cast=False, cv=1, level=2):
    state = execution.countercasting.state
    selected = CastingSpellSelection('RULE-SPELL:example', 'lore:beasts', cv) if cast else None
    decision = None if state.miscast_dice > level else CastingDecisionRequest('decision', 'wizard',
        state, level, CastingChoice.CAST if cast else CastingChoice.WAIT, selected)
    return CastingActionPostTestRequest('post', execution, level, decision)


class CounteredCastingActionTests(unittest.TestCase):
    def test_actual_spell_action_keeps_raw_result_and_uses_net_cv_with_raw_potency(self):
        source, raw, counter, execution = countered()
        post = resolve_casting_action_post_test(post_request(execution, cast=True))
        self.assertIs(execution.casting, raw)
        self.assertIs(execution.source_request, source)
        self.assertEqual(raw.latest_roll_successes, 2)
        self.assertEqual(counter.contribution, 1)
        self.assertEqual(post.decision.previous_casting_successes, 1)
        self.assertEqual(post.decision.base_potency, 2)
        self.assertEqual(post.decision.follow_ups[0].base_potency, 2)
        self.assertTrue(execution.slot.executed)
        self.assertEqual(execution.state.active_turn.action_slots[0], execution.slot)

    def test_wait_retains_suppressed_net_progress_and_raw_latest(self):
        _, _, _, execution = countered(reactor=(1, 2, 3))
        result = resolve_casting_action_post_test(post_request(execution))
        self.assertEqual(result.state.casting_successes, 0)
        self.assertEqual(result.state.latest_casting_roll_successes, 2)
        self.assertEqual(result.state.miscast_dice, 1)
        self.assertEqual(result.miscast_pool.dice_added, 1)

    def test_previously_accumulated_cv_can_cast_despite_zero_new_contribution(self):
        state = WizardMagicState(casting_successes=3, casting_lore_id='lore:beasts', latest_casting_roll_successes=3)
        _, _, _, execution = countered(reactor=(1, 2, 3), state=state)
        result = resolve_casting_action_post_test(post_request(execution, cast=True, cv=3))
        self.assertEqual(result.decision.previous_casting_successes, 3)
        self.assertEqual(result.decision.base_potency, 2)

    def test_positive_caster_tie_adds_one_progress(self):
        _, _, _, execution = countered(reactor=(1, 2))
        result = resolve_casting_action_post_test(post_request(execution))
        self.assertEqual(result.state.casting_successes, 1)
        self.assertEqual(result.state.miscast_dice, 0)

    def test_actual_caster_nine_is_counted_once_and_reactor_nine_stays_own(self):
        _, raw, counter, execution = countered(values=(1, 9, 10), reactor=(9,))
        result = resolve_casting_action_post_test(post_request(execution))
        self.assertEqual(raw.miscast_dice_added, 1)
        self.assertEqual(result.state.miscast_dice, 1)
        self.assertEqual(counter.reactor_receipts[0].state.miscast_dice, 1)
        self.assertEqual(result.miscast_pool.previous_miscast_dice, 0)

    def test_raw_nine_and_extra_die_trigger_real_caster_miscast_with_net_state(self):
        state = WizardMagicState(miscast_dice=1, casting_successes=3,
            casting_lore_id='lore:beasts', latest_casting_roll_successes=3)
        _, _, counter, execution = countered(values=(1, 9, 10), reactor=(1, 2), state=state)
        result = resolve_casting_action_post_test(post_request(execution))
        self.assertEqual(result.miscast_pool.outcome, MiscastPoolOutcome.MISCAST_TRIGGERED)
        self.assertEqual(result.state.miscast_dice, 3)
        self.assertEqual(result.state.casting_successes, 3)
        self.assertEqual(result.state.latest_casting_roll_successes, 1)
        self.assertEqual(result.miscast_pool.roll_request.source_resolution_id,
            counter.steps[-1].caster_increase.resolution_id)
        prepared = prepare_casting_action_miscast(CastingActionMiscastPreparationRequest('prepare-action', result,
            MiscastPreparationRequest('prepare', result.miscast_pool.roll_request, result.state,
                CastingSpellSelection('RULE-SPELL:example', 'lore:beasts', 3))))
        spell, roll = prepared.preparation.follow_ups
        self.assertEqual(spell.base_potency, 1)
        self.assertEqual(roll.pool_dice_count, 3)
        self.assertEqual(roll.bonus_dice, 1)
        self.assertEqual(prepared.state.casting_successes, 0)

    def test_raw_nines_trigger_miscast_without_running_any_reactor(self):
        source = action_source()
        raw = resolve_casting_test(source.casting_request, SequenceRandom((9, 9, 10)))
        counter = resolve_dispeller_countercasting(DispellerCountercastingRequest('window', 'battle', 1,
            source.casting_request, raw, 1))
        execution = _complete_casting_attempt_after_test(source, raw, countercasting=counter)
        result = resolve_casting_action_post_test(CastingActionPostTestRequest('post', execution, 1))
        self.assertEqual(result.state.miscast_dice, 2)
        self.assertEqual(result.miscast_pool.roll_request.pool_dice_count, 2)

    def test_c28_reactor_miscast_remains_explicit_after_initiator_post_test(self):
        _, _, counter, execution = countered(reactor=(9,), reactor_level=0)
        self.assertEqual(counter.pending_miscasts[0].target_id, 'enemy')
        result=resolve_casting_action_post_test(post_request(execution))
        self.assertEqual(result.reactor_miscast_requests,counter.pending_miscasts)
        self.assertEqual(result.reactor_miscast_requests[0].pool_dice_count,1)
        self.assertEqual(result.execution.countercasting.reactor_receipts[0].state.miscast_dice,1)
        self.assertEqual(result.state.miscast_dice,0)

    def test_c28_initial_overflow_and_comparison_extra_die_are_one_caster_miscast(self):
        _,raw,counter,execution=countered(values=(9,9,10),reactor=(1,9,9),level=1,reactor_level=1)
        result=resolve_casting_action_post_test(CastingActionPostTestRequest('post',execution,1))
        self.assertEqual(raw.miscast_dice_added,2)
        self.assertEqual(tuple(increase.amount for increase in counter.caster_follow_ups),(2,1))
        self.assertEqual(tuple(roll.target_id for roll in counter.pending_miscasts),('wizard','enemy'))
        self.assertEqual(result.state.miscast_dice,3)
        self.assertEqual(result.miscast_pool.roll_request.pool_dice_count,3)
        self.assertEqual(result.reactor_miscast_requests[0].pool_dice_count,2)
        self.assertEqual(replace(result),result)

    def test_c28_desperate_spell_precedes_both_requests_and_only_caster_gets_bonus(self):
        _,_,counter,execution=countered(values=(1,9,9),reactor=(9,9),level=1,reactor_level=1)
        result=resolve_casting_action_post_test(CastingActionPostTestRequest('post',execution,1))
        prepared=prepare_casting_action_miscast(CastingActionMiscastPreparationRequest('prepare-action',result,
            MiscastPreparationRequest('prepare',result.miscast_pool.roll_request,result.state,
                CastingSpellSelection('RULE-SPELL:example','lore:beasts',1))))
        spell,roll=prepared.preparation.follow_ups
        self.assertEqual(spell.base_potency,1)
        self.assertEqual((roll.target_id,roll.pool_dice_count,roll.bonus_dice),('wizard',2,1))
        reactor,=prepared.post_test.reactor_miscast_requests
        self.assertEqual((reactor.target_id,reactor.pool_dice_count,reactor.bonus_dice),('enemy',2,0))
        self.assertEqual(tuple(roll.target_id for roll in counter.pending_miscasts),('wizard','enemy'))

    def test_nonmatching_round_level_actor_and_casting_source_are_rejected(self):
        source, raw, counter, execution = countered()
        other_round = replace(counter, source=replace(counter.source, round_number=2))
        with self.assertRaises(ValueError):
            _complete_casting_attempt_after_test(source, raw, countercasting=other_round)
        with self.assertRaises(ValueError):
            replace(execution, source_request=replace(source, id='other'))
        with self.assertRaises(ValueError):
            CastingActionPostTestRequest('post', execution, 3)
        with self.assertRaises(ValueError):
            replace(execution, source_request=replace(source,
                casting_request=replace(source.casting_request, state=WizardMagicState(miscast_dice=1))))

    def test_foreign_modifiers_are_not_authorized_by_matching_test_ids(self):
        base = action_source()
        foreign = replace(base.casting_request, test=replace(base.casting_request.test,
            dice_modifiers=(DiceModifier('foreign:bonus', 1),)))
        raw = resolve_casting_test(foreign, SequenceRandom((1, 2, 3, 10)))
        counter = counter_receipt(foreign, raw)
        with self.assertRaisesRegex(ValueError, 'final funded Casting source'):
            _complete_casting_attempt_after_test(base, raw, countercasting=counter)

    def test_forged_counter_receipt_and_nested_pool_are_rejected(self):
        _, _, counter, execution = countered(values=(1, 9, 10), reactor=(9,))
        object.__setattr__(counter, 'state', replace(counter.state, miscast_dice=0))
        with self.assertRaises(ValueError):
            replace(execution)
        _, _, _, execution = countered(values=(1, 9, 10), reactor=(9,))
        result = resolve_casting_action_post_test(post_request(execution))
        with self.assertRaises(ValueError):
            replace(result, miscast_pool=replace(result.miscast_pool, dice_added=2))
        with self.assertRaises(ValueError):
            replace(result, miscast_pool=None)

    def test_forged_decision_cannot_use_raw_cv_or_lower_potency(self):
        _, raw, _, execution = countered()
        wrong = CastingDecisionRequest('wrong', 'wizard', raw.state, 2, CastingChoice.CAST,
            CastingSpellSelection('RULE-SPELL:example', 'lore:beasts', 2))
        with self.assertRaises(ValueError):
            resolve_casting_action_post_test(CastingActionPostTestRequest('post', execution, 2, wrong))
        result = resolve_casting_action_post_test(post_request(execution, cast=True))
        bad_spell = replace(result.decision.follow_ups[0], base_potency=1)
        with self.assertRaises(ValueError):
            replace(result, decision=replace(result.decision, base_potency=1, follow_ups=(bad_spell,)))

    def test_countered_wrapper_requires_full_action_source(self):
        _, _, _, execution = countered()
        with self.assertRaises(TypeError):
            replace(execution, source_request=None)
        with self.assertRaises(ValueError):
            replace(execution, countercasting=None)

    def test_none_path_remains_a_real_unopposed_casting_action(self):
        source = action_source()
        execution = execute_casting_attempt(source, SequenceRandom((1, 2, 10)))
        self.assertIsNone(execution.countercasting)
        self.assertIsNone(execution.source_request)
        decision = CastingDecisionRequest('wait', 'wizard', execution.casting.state, 2, CastingChoice.WAIT)
        result = resolve_casting_action_post_test(CastingActionPostTestRequest('post', execution, 2, decision))
        self.assertEqual(result.state.casting_successes, 2)

    def test_actual_after_roll_fate_spend_closes_funded_source_without_rerolling_pool(self):
        base, raw, counter, spend = self.funded_counter()
        execution = _complete_casting_attempt_after_test(base, raw, countercasting=counter, fate_glorious=spend)
        post = resolve_casting_action_post_test(post_request(execution))
        self.assertEqual(raw.test.trace.initial_values, (1, 9, 10))
        self.assertEqual(raw.test.trace.final_values, (1, 9, 2))
        self.assertEqual(post.state.casting_successes, 1)
        self.assertEqual(post.state.latest_casting_roll_successes, 2)
        self.assertEqual(post.state.miscast_dice, 1)
        with self.assertRaises(ValueError):
            _complete_casting_attempt_after_test(base, raw, countercasting=counter)

    def test_fate_spend_cannot_reference_foreign_actor_or_initial_dice(self):
        base, raw, counter, spend = self.funded_counter()
        foreign = spend_fate_for_glorious(replace(spend.source_request,
            state=FateSessionState('session', 'enemy', 1, 1)))
        with self.assertRaises(ValueError):
            _complete_casting_attempt_after_test(base, raw, countercasting=counter, fate_glorious=foreign)
        changed_roll = replace(spend.source_request.initial_roll, initial_values=(1, 10, 10))
        foreign = spend_fate_for_glorious(replace(spend.source_request, initial_roll=changed_roll))
        with self.assertRaisesRegex(ValueError, 'pre-Fate initial roll'):
            _complete_casting_attempt_after_test(base, raw, countercasting=counter, fate_glorious=foreign)

    @staticmethod
    def funded_counter():
        base = action_source()
        original = base.casting_request
        guarded = replace(original.test, reroll_locks=(rule_of_nine_reroll_lock(),))
        initial = roll_test_initial(guarded, SequenceRandom((1, 9, 10)))
        spend = spend_fate_for_glorious(FateGloriousSpendRequest('fate', FateSessionState('session', 'wizard', 1, 1),
            guarded, initial))
        actual = complete_test(initial, SequenceRandom((2,)), request=spend.test, decisions=RerollAllFailures())
        final_source = replace(original, test=replace(spend.test, reroll_locks=original.test.reroll_locks))
        raw = _complete_casting_test(final_source, actual)
        counter = counter_receipt(final_source, raw)
        return base, raw, counter, spend


if __name__ == '__main__':
    unittest.main()
