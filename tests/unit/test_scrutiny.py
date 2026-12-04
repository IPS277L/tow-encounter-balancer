"""Scrutinise uses actual Tests and confirmed answers, never invented motives."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import free_talent
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.scrutiny_models import (
    INTENSE_SCRUTINY_QUESTIONS, ORDINARY_SCRUTINY_QUESTIONS,
    ScrutinyAnswer, ScrutinyComparison, ScrutinyDisclosure, ScrutinyOpportunity,
    ScrutinyQuestion as Q, ScrutinyRequest, ScrutinySource,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import (
    BasicOutcome, OpposedOutcome, OpposedSide, Skill, TestProfile, TestRequest, TieBreak,
)
from towr.rules.scrutiny_resolution import resolve_scrutiny_comparison, resolve_scrutiny
from towr.rules.test_resolution import resolve_test


def opportunity(*, opposed=False, enhanced=True, skill=Skill.AWARENESS):
    questions = tuple(Q) if enhanced else tuple(q for q in Q if q in ORDINARY_SCRUTINY_QUESTIONS)
    answers = tuple(ScrutinyAnswer(question, False if question is Q.TRUTHFUL else 'actual:' + question.value,
        'gm:answer:' + question.value) for question in questions)
    return ScrutinyOpportunity('opportunity', 'gm:closely-inspect', 'subject', True, skill,
        opposed, answers, questions, ScrutinyDisclosure.NOTICES_INTEREST)


def request(*, opposed=False, enhanced=True, target_conditions=None):
    conditions = target_conditions or ConditionState()
    return ScrutinyRequest('scrutinise', 'observer', free_talent(TalentId.INTENSE_SCRUTINY)
        if enhanced else None, opportunity(opposed=opposed, enhanced=enhanced),
        TestRequest('scrutinise:observer', TestProfile(3, 5)),
        TestRequest('scrutinise:subject', TestProfile(2, 4))
            if opposed and not conditions.has(Condition.DEFENCELESS) else None,
        target_conditions=conditions)


def complete(source, actor_values, opponent_values=()):
    rng = ScriptedD10((*actor_values, *opponent_values))
    actor = resolve_test(source.actor_test, rng)
    opponent = None if source.opposition_test is None else resolve_test(source.opposition_test, rng)
    result = resolve_scrutiny_comparison(source, actor, opponent)
    rng.assert_exhausted()
    return result


class ScrutinyTests(TestCase):
    def test_multiple_enhanced_questions_use_actor_successes_not_opposed_margin(self):
        source = request(opposed=True)
        source = replace(source, opportunity=replace(source.opportunity,
            question_priority=(Q.TRUTHFUL, Q.EMOTION, Q.DESIRE, Q.EXPECT_NEXT)))
        comparison = complete(source, (1, 1, 1), (1, 1))
        result = resolve_scrutiny(source, comparison.actor_test, comparison.opposition_test)
        self.assertEqual(comparison.comparison.success_margin, 1)
        self.assertEqual(tuple(row.question for row in result.revealed_answers),
            (Q.TRUTHFUL, Q.EMOTION, Q.DESIRE))
        self.assertIs(result.revealed_answers[0].value, False)
        self.assertIs(result.comparison.disclosure, ScrutinyDisclosure.NOTICES_INTEREST)
        failed = complete(source, (8, 8, 8), (1, 1))
        self.assertEqual(resolve_scrutiny(source, failed.actor_test, failed.opposition_test).revealed_answers, ())

    def test_declared_windows_and_typed_future_target_do_not_create_a_body(self):
        from towr.domain.faith_miracle_patient_models import MiraclePatientSource, MiraclePatientKind
        body = MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT, False,
            owner_id='owner', offer_id='offer', reinforcement_id='body')
        source = replace(opportunity(), target_id=None, target_source=body)
        self.assertIs(source.patient_source, body)
        self.assertEqual(ScrutinySource('gm:scene', (source,)).opportunities, (source,))
        with self.assertRaises(ValueError):
            replace(request(), opportunity=source)
        for change in (dict(round_number=True), dict(target_wounds=-1), dict(hearing_required=1),
                dict(target_condition_snapshot=(Condition.DRAINED,) * 2)):
            with self.subTest(change=change), self.assertRaises(TypeError):
                replace(opportunity(), **change)

    def test_all_ten_questions_retain_exact_truthful_gm_answers(self):
        source = request()
        self.assertEqual(len(ORDINARY_SCRUTINY_QUESTIONS), 4)
        self.assertEqual(len(INTENSE_SCRUTINY_QUESTIONS), 6)
        self.assertEqual(len(source.opportunity.answers), 10)
        self.assertIs(next(row.value for row in source.opportunity.answers if row.question is Q.TRUTHFUL), False)
        result = complete(source, (1, 1, 1))
        self.assertTrue(result.won)
        self.assertIs(result.consequence, BasicOutcome.TOTAL_SUCCESS)
        self.assertIsNone(result.disclosure)
        self.assertEqual(result.source_request.opportunity.answers, source.opportunity.answers)
        # Question count is deliberately not selected before the C65C decision.
        self.assertFalse(hasattr(result, 'revealed_answers'))

    def test_base_scrutinise_has_ordinary_questions_without_invented_talent(self):
        source = request(enhanced=False)
        self.assertIsNone(source.talent)
        self.assertTrue(complete(source, (1, 1, 8)).won)
        with self.assertRaises(ValueError):
            replace(request(), talent=None)
        with self.assertRaises(TypeError):
            replace(request(), talent=free_talent(TalentId.GOLDEN_VOICE))

    def test_actual_successful_marginal_basic_result_emits_only_declared_disclosure(self):
        result = complete(request(), (1, 8, 8))
        self.assertIs(result.consequence, BasicOutcome.MARGINAL_SUCCESS)
        self.assertIs(result.disclosure, ScrutinyDisclosure.NOTICES_INTEREST)
        quiet = replace(request(), opportunity=replace(opportunity(), complication_disclosure=None))
        self.assertIsNone(complete(quiet, (1, 8, 8)).disclosure)
        failed = complete(request(), (8, 8, 8))
        self.assertFalse(failed.won)
        self.assertIsNone(failed.disclosure)

    def test_opposed_winner_tie_and_zero_zero_use_actual_retained_tests(self):
        source = request(opposed=True)
        tied = complete(source, (1, 8, 8), (1, 8))
        self.assertTrue(tied.won)
        self.assertTrue(tied.comparison.tie_break_applied)
        self.assertIs(tied.disclosure, ScrutinyDisclosure.NOTICES_INTEREST)
        both_fail = complete(source, (8, 8, 8), (8, 8))
        self.assertIs(both_fail.comparison.outcome, OpposedOutcome.BOTH_FAIL)
        self.assertFalse(both_fail.won)
        self.assertIsNone(both_fail.disclosure)
        lost = complete(source, (1, 8, 8), (1, 1))
        self.assertFalse(lost.won)
        self.assertIsNone(lost.disclosure)
        opponent_tie = replace(source, tie_break=TieBreak('actual:tie-source', OpposedSide.OPPONENT))
        self.assertFalse(complete(opponent_tie, (1, 8, 8), (1, 8)).won)

    def test_defenceless_suppresses_actual_opposition_without_rewriting_gm_premise(self):
        source = request(opposed=True,
            target_conditions=ConditionState(frozenset((Condition.DEFENCELESS,))))
        self.assertTrue(source.opportunity.opposed)
        self.assertIsNone(source.opposition_test)
        result = complete(source, (1, 8, 8))
        self.assertTrue(result.won)
        self.assertIsNone(result.comparison)
        with self.assertRaises(ValueError):
            replace(source, opposition_test=request(opposed=True).opposition_test)
        with self.assertRaises(ValueError):
            replace(source, target_conditions=ConditionState())

    def test_missing_inspection_unknown_answer_duplicates_and_scalar_poison_fail(self):
        source = opportunity()
        for change in (dict(answers=source.answers + (source.answers[0],)),
                dict(question_priority=(Q.TRUTHFUL,) * 2),
                dict(answers=source.answers[:-1]), dict(skill=Skill.SHOOTING),
                dict(opposed=1), dict(closely_inspect_confirmed=1)):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(source, **change)
        with self.assertRaises(ValueError):
            replace(request(), opportunity=replace(source, closely_inspect_confirmed=False))
        with self.assertRaises(ValueError):
            replace(request(), actor_id=source.target_id)
        for question, value in ((Q.TRUTHFUL, 0), (Q.DESIRE, False), (Q.EMOTION, ''), (Q.FEAR, 1)):
            with self.subTest(question=question), self.assertRaises(TypeError):
                ScrutinyAnswer(question, value, 'gm:truth')

    def test_other_test_traces_and_cached_success_changes_cannot_be_substituted(self):
        source = request(opposed=True)
        result = complete(source, (1, 1, 1), (1, 8))
        with self.assertRaises(ValueError):
            resolve_scrutiny_comparison(source, result.opposition_test, result.actor_test)
        forged = deepcopy(result.actor_test)
        object.__setattr__(forged.trace, 'successes', 1)
        with self.assertRaises(ValueError):
            resolve_scrutiny_comparison(source, forged, result.opposition_test)
        forged_bool = deepcopy(result.actor_test)
        object.__setattr__(forged_bool.trace, 'successes', True)
        with self.assertRaises(TypeError):
            resolve_scrutiny_comparison(source, forged_bool, result.opposition_test)
        with self.assertRaises(ValueError):
            resolve_scrutiny_comparison(request(), result.actor_test, result.opposition_test)
        self.assertEqual(replace(deepcopy(result)), result)
        self.assertIs(type(result), ScrutinyComparison)
