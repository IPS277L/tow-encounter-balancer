"""Leadership recipients from a real standard Recover, PG1.4 III76/V118.

These are K1 source/transition tests, not native tactic or C65 timing tests.
"""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.talent_sources import free_talent, paid_talent
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.hold_the_line_models import HoldLineTarget, HoldTheLineRequest, HoldTheLineResult
from towr.domain.magic_models import WizardMagicState
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverConditionRemovalChoice, RecoverConditionTarget,
    RecoverMode, RecoverStandardChoice,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_vow_models import initial_vow_conditions
from towr.domain.test_models import Skill, TestProfile, TestRequest
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest,
    CombatRoundState, CombatSide, CombatTurnParticipant, CombatTurnStartRequest,
)
from towr.rules.hold_the_line_resolution import resolve_hold_the_line
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import reserve_combat_action_slot, start_combat_turn


OWN = CombatSide.PLAYERS_AND_ALLIES
OPPOSITION = CombatSide.OPPOSITION
STAGGERED = ConditionState(frozenset((Condition.STAGGERED,)))
TALENT = paid_talent(TalentId.HOLD_THE_LINE)


def standard_recover(*, side=OWN, close_ally=False, actor_conditions=STAGGERED):
    other_side = OPPOSITION if side is OWN else OWN
    round_state = CombatRoundState(1, (
        CombatTurnParticipant('commander', side), CombatTurnParticipant('close', side),
        CombatTurnParticipant('one', side), CombatTurnParticipant('two', side),
        CombatTurnParticipant('three', side), CombatTurnParticipant('foreign', other_side),
    ), side_order=(side, other_side))
    round_state = start_combat_turn(CombatTurnStartRequest('turn', round_state, 'commander')).state
    round_state = reserve_combat_action_slot(CombatActionSlotRequest('slot', round_state, 'commander',
        CombatActionDeclaration(CombatActionKind.RECOVER), ActionSlotGrant.STANDARD)).state
    target = RecoverConditionTarget('close', STAGGERED, True) if close_ally else (
        RecoverConditionTarget('commander', actor_conditions, None)
        if actor_conditions.has(Condition.STAGGERED) else None)
    request = RecoverActionExecutionRequest('recover', round_state, 'commander', actor_conditions,
        False, 1, RecoverMode.STANDARD,
        RecoverStandardChoice(WizardMagicState(2), staggered_target=target))
    return execute_recover_action(request, SequenceRandom(()))


def request(*, side=OWN, targets=None, close_ally=False, actor_conditions=STAGGERED):
    recover = standard_recover(side=side, close_ally=close_ally, actor_conditions=actor_conditions)
    if targets is None:
        targets = tuple(HoldLineTarget(actor, STAGGERED, side, True, True)
            for actor in ('one', 'two', 'three'))
    return HoldTheLineRequest('command', 'commander', TALENT,
        TestRequest('leadership', TestProfile(4, 4)), targets,
        standard_recover=recover, actor_side=side)


class HoldTheLineTests(TestCase):
    def test_one_distinct_eligible_other_ally_per_success_for_both_sides(self):
        for side in (OWN, OPPOSITION):
            other_side = OPPOSITION if side is OWN else OWN
            protected = initial_vow_conditions(
                STAGGERED.with_condition(Condition.DRAINED), (free_talent(TalentId.GRAIL_VOW),))
            targets = (
                HoldLineTarget('commander', ConditionState(), side, True, True),
                HoldLineTarget('foreign', STAGGERED, other_side, True, True),
                HoldLineTarget('far', STAGGERED, side, False, True),
                HoldLineTarget('deaf', STAGGERED.with_condition(Condition.DEAFENED), side, True, True),
                HoldLineTarget('blocked-sound', STAGGERED, side, True, False),
                HoldLineTarget('gone', STAGGERED, side, True, True, present_and_alive=False),
                HoldLineTarget('ongoing', STAGGERED, side, True, True, removable=False),
                HoldLineTarget('one', protected, side, True, True),
                HoldLineTarget('two', STAGGERED, side, True, True),
                HoldLineTarget('three', STAGGERED, side, True, True),
            )
            with self.subTest(side=side):
                source = request(side=side, targets=targets)
                test = resolve_test(source.leadership_test, SequenceRandom((1, 2, 10, 10)))
                actual = resolve_hold_the_line(source, test)
                self.assertEqual(actual.affected_actor_ids, ('one', 'two'))
                self.assertTrue(actual.changes[0].conditions.has(Condition.DRAINED))
                self.assertEqual(actual.changes[0].conditions.immunities, protected.immunities)
                self.assertEqual(actual.changes[0].removed_conditions, (Condition.STAGGERED,))
                self.assertTrue(source.standard_recover.slot.closed)
                self.assertIs(actual.source_request.standard_recover, source.standard_recover)

    def test_zero_successes_preserve_clock_and_completed_standard_benefits(self):
        source = request()
        standard = deepcopy(source.standard_recover)
        final = resolve_test(source.leadership_test, SequenceRandom((10,) * 4))
        actual = resolve_hold_the_line(source, final)
        self.assertEqual(actual.changes, ())
        self.assertEqual(source.standard_recover, standard)
        self.assertEqual(source.standard_recover.resolution.miscast_dice_removed, 1)
        self.assertEqual(source.standard_recover.resolution.condition_changes[0].entity_id, 'commander')
        self.assertEqual(source.standard_recover.resolution.condition_changes[0].conditions, ConditionState())
        self.assertEqual(len(source.standard_recover.round_state.active_turn.action_slots), 1)

    def test_standard_close_removal_does_not_spend_a_leadership_success_again(self):
        source = request(close_ally=True, targets=(
            HoldLineTarget('close', ConditionState(), OWN, True, True),
            HoldLineTarget('one', STAGGERED, OWN, True, True),
        ))
        result = resolve_hold_the_line(source,
            resolve_test(source.leadership_test, SequenceRandom((1, 10, 10, 10))))
        self.assertEqual(result.affected_actor_ids, ('one',))
        self.assertEqual(source.standard_recover.resolution.condition_changes[0].entity_id, 'close')
        with self.assertRaisesRegex(ValueError, 'stale pre-Recover'):
            replace(source, targets=(replace(source.targets[0], conditions=STAGGERED),))

    def test_full_real_honour_outcome_uses_effective_successes_without_rewriting_dice(self):
        from tests.unit.test_honour_bound_outcome import granted
        source = request(targets=tuple(HoldLineTarget(actor, STAGGERED, OWN, True, True)
            for actor in ('one', 'two', 'three', 'four')))
        final, raw, _ = granted(source.leadership_test, [10] * 4, actor='commander')
        result = resolve_hold_the_line(source, final)
        self.assertEqual(final.trace, raw.trace)
        self.assertEqual(raw.successes, 0)
        self.assertEqual(len(result.changes), 4)

    def test_alternate_condition_recover_cannot_authorize_the_same_command(self):
        source = request(actor_conditions=ConditionState(frozenset((Condition.BROKEN,))))
        original = source.standard_recover.source_request
        alternate = replace(original, mode=RecoverMode.REMOVE_CONDITION,
            choice=RecoverConditionRemovalChoice(
                RecoverConditionTarget('commander', original.actor_conditions, None), Condition.BROKEN,
                TestRequest('refocus', TestProfile(4, 4)), Skill.WILLPOWER, True))
        execution = execute_recover_action(alternate, SequenceRandom((1,) * 4))
        with self.assertRaisesRegex(ValueError, 'wound treatment or a condition-removal'):
            replace(source, standard_recover=execution)

    def test_source_target_types_duplicates_borrowed_actor_and_changed_test_are_rejected(self):
        source = request()
        for changes in (dict(talent=paid_talent(TalentId.ARMOUR_BANE)),
                dict(actor_id='one'), dict(actor_side=OPPOSITION),
                dict(targets=(source.targets[0], source.targets[0])), dict(targets=list(source.targets))):
            with self.subTest(changes=changes), self.assertRaises((ValueError, TypeError)):
                replace(source, **changes)
        with self.assertRaises(TypeError):
            replace(source.targets[0], can_hear=1)
        final = resolve_test(source.leadership_test, SequenceRandom((1,) * 4))
        foreign = resolve_test(replace(source.leadership_test, id='foreign'), SequenceRandom((1,) * 4))
        with self.assertRaises(ValueError):
            resolve_hold_the_line(source, foreign)
        forged = deepcopy(final)
        object.__setattr__(forged.trace, 'successes', 1)
        with self.assertRaises(ValueError):
            resolve_hold_the_line(source, forged)
        forged_source = deepcopy(source)
        object.__setattr__(forged_source.targets[0], 'removable', 1)
        with self.assertRaises(TypeError):
            resolve_hold_the_line(forged_source, final)

    def test_retained_result_derives_changes_again_instead_of_trusting_cached_values(self):
        source = request()
        final = resolve_test(source.leadership_test, SequenceRandom((1, 10, 10, 10)))
        actual = resolve_hold_the_line(source, final)
        forged = deepcopy(actual)
        object.__setattr__(forged, 'changes', ())
        self.assertEqual(replace(forged).changes, actual.changes)
        self.assertEqual(HoldTheLineResult(deepcopy(source), deepcopy(final)), actual)
