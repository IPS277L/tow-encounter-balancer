from dataclasses import FrozenInstanceError, replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_k1_hazard_resolution import avoidance_test, complete_pending_hazard, exposure
from towr.domain.condition_models import (
    Condition, ConditionApplicationRequest, ConditionState, EffectClassification, EffectImmunity, StaggerChoice,
)
from towr.domain.hazard_condition_phase_models import HazardConditionPhase
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.resolution_models import HazardResolutionRequest, StaggerImpactRequest, TargetInjuryPolicy
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.rules.hazard_resolution import _apply_failure_conditions, resolve_hazard
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


def failed_hazard(conditions, *, initial=(), profile=False, wound=False):
    source = exposure(rating=1, inflicts_wound=wound, failure_conditions=conditions)
    injury = (ProfileInjuryState(0, 5, ConditionState(frozenset(initial))) if profile
              else CharacterInjuryState(conditions=ConditionState(frozenset(initial))))
    request = HazardResolutionRequest('hazard', 'target', source, avoidance_test(source, [10]),
        TargetInjuryPolicy.BRUTE if profile else TargetInjuryPolicy.PLAYER, injury)
    return resolve_hazard(request, SequenceRandom([3] if wound and not profile else []))


class HazardConditionPhaseTests(TestCase):
    def test_champion_repeated_price_keeps_its_table_wound_and_has_no_fate(self):
        from towr.domain.injury_models import CharacterWoundType
        from towr.domain.infection_models import DailyWoundState
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleCompletionRequest
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        source=exposure(rating=1,inflicts_wound=False,
            failure_conditions=(Condition.STAGGERED,Condition.BLINDED))
        injury=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.STAGGERED,Condition.PRONE))))
        hazard=resolve_hazard(HazardResolutionRequest('hazard','target',source,avoidance_test(source,[10]),
            TargetInjuryPolicy.CHAMPION,injury),SequenceRandom(()))
        phase=HazardConditionPhase(hazard)
        price=resolve_stagger_impact(StaggerImpactRequest('hazard:price','target',TargetInjuryPolicy.CHAMPION,
            phase.state,False,False),SequenceRandom((1,)))
        pending=price.pending_character_wound
        self.assertIs(pending.source_request.wound.subject_type,CharacterWoundType.CHAMPION)
        completion=complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest(
            'hazard:price:complete',pending,price.state,DailyWoundState('day','target'),
            daily_registration_id='hazard:price:daily'))
        self.assertIsNone(completion.fate_burn)
        self.assertEqual(len(completion.state.wounds),1)
        self.assertFalse(completion.state.conditions.has(Condition.STAGGERED))
        self.assertFalse(completion.state.conditions.has(Condition.BLINDED))
        after,_,_=_apply_failure_conditions('hazard:tail',completion.state,phase.deferred_conditions[1:],(),
            'RULE-HAZARD:test',EffectClassification.UNCLASSIFIED)
        self.assertEqual(after.wounds,completion.state.wounds)
        self.assertTrue(after.conditions.has(Condition.BLINDED))

    def test_fresh_stagger_waits_before_prone_without_mutating_the_complete_result(self):
        result = failed_hazard((Condition.STAGGERED, Condition.PRONE), initial=(Condition.DRAINED,))
        original = replace(result)
        phase = HazardConditionPhase(result)
        self.assertIs(phase.result, result)
        self.assertEqual(phase.state.conditions, ConditionState(frozenset({Condition.DRAINED})))
        self.assertEqual(phase.deferred_conditions, (Condition.STAGGERED, Condition.PRONE))
        self.assertEqual(phase.application_index, 0)
        self.assertEqual(result, original)
        self.assertTrue(result.state.conditions.has(Condition.PRONE))
        with self.assertRaises(FrozenInstanceError):
            phase.application_index = 1

    def test_repeated_stagger_keeps_its_actual_existing_cause(self):
        result = failed_hazard((Condition.STAGGERED, Condition.PRONE),
            initial=(Condition.STAGGERED, Condition.DRAINED), profile=True)
        phase = HazardConditionPhase(result)
        self.assertTrue(phase.state.conditions.has(Condition.STAGGERED))
        self.assertFalse(phase.state.conditions.has(Condition.PRONE))
        self.assertEqual((phase.state.wounds, phase.state.wound_limit, phase.state.defeated), (0, 5, False))

    def test_actual_prefix_prone_is_preserved_but_later_conditions_are_deferred(self):
        result = failed_hazard((Condition.PRONE, Condition.STAGGERED, Condition.BLINDED), profile=True)
        phase = HazardConditionPhase(result)
        self.assertEqual(phase.application_index, 1)
        self.assertEqual(phase.state.conditions, ConditionState(frozenset({Condition.PRONE})))
        self.assertEqual(phase.deferred_conditions, (Condition.STAGGERED, Condition.BLINDED))

    def test_profile_wound_finishes_first_and_its_health_is_untouched(self):
        result = failed_hazard((Condition.STAGGERED, Condition.PRONE),
            initial=(Condition.STAGGERED,), profile=True, wound=True)
        phase = HazardConditionPhase(result)
        self.assertEqual(phase.state, result.profile_wound.state)
        self.assertEqual(phase.state.wounds, 1)
        self.assertFalse(phase.state.conditions.has(Condition.STAGGERED))
        self.assertFalse(result.condition_applications[0].was_already_present)

    def test_pending_character_wound_defers_to_the_existing_wound_owner(self):
        result = failed_hazard((Condition.STAGGERED, Condition.PRONE), wound=True)
        self.assertIsNotNone(result.pending_character_wound)
        phase = HazardConditionPhase(result)
        self.assertIs(phase.state, result.state)
        self.assertEqual(phase.deferred_conditions, ())
        self.assertIsNone(phase.application_index)

    def test_completed_character_wound_and_effects_are_preserved_before_conditions(self):
        result = complete_pending_hazard(failed_hazard((Condition.STAGGERED, Condition.PRONE), wound=True))
        phase = HazardConditionPhase(result)
        self.assertEqual(phase.state, result.character_wound_completion.state)
        self.assertEqual(len(phase.state.wounds), 1)
        self.assertEqual(phase.state.active_wound_effects, result.state.active_wound_effects)

    def test_avoided_and_no_stagger_results_pass_through(self):
        failed = failed_hazard((Condition.PRONE,))
        source = exposure(rating=1, failure_conditions=(Condition.STAGGERED,))
        avoided = resolve_hazard(HazardResolutionRequest('avoided', 'target', source,
            avoidance_test(source, [1]), TargetInjuryPolicy.PLAYER, CharacterInjuryState()), SequenceRandom([]))
        for result in (failed, avoided):
            with self.subTest(avoided=result.avoided):
                phase = HazardConditionPhase(result)
                self.assertIs(phase.state, result.state)
                self.assertEqual(phase.deferred_conditions, ())
                self.assertIsNone(phase.application_index)

    def test_actual_suppressed_stagger_does_not_stop_later_conditions(self):
        result = failed_hazard((Condition.STAGGERED, Condition.PRONE))
        immunity = EffectImmunity(EffectClassification.PSYCHOLOGICAL, 'actual:immunity')
        blocked = resolve_condition_application(ConditionApplicationRequest(
            'hazard:failure-condition:0:staggered', ConditionState(), Condition.STAGGERED,
            'RULE-HAZARD:test', EffectClassification.PSYCHOLOGICAL, (immunity,)))
        prone = resolve_condition_application(ConditionApplicationRequest(
            'hazard:failure-condition:1:prone', blocked.state, Condition.PRONE, 'RULE-HAZARD:test'))
        recorded = replace(result, state=replace(result.state, conditions=prone.state),
            condition_applications=(blocked, prone), applied_rule_ids=('RULE-HAZARD:test', immunity.rule_id))
        phase = HazardConditionPhase(recorded)
        self.assertIs(phase.state, recorded.state)
        self.assertEqual(phase.deferred_conditions, ())
        self.assertIsNone(phase.application_index)

    def test_source_order_flags_chain_and_final_snapshot_are_checked(self):
        result = failed_hazard((Condition.STAGGERED, Condition.PRONE))
        first, second = result.condition_applications
        wrong_chain = replace(second, state=second.state.with_condition(Condition.BLINDED))
        invalid = (
            replace(result, condition_applications=(second, first)),
            replace(result, condition_applications=(replace(first, request_id='unrelated'), second)),
            replace(result, condition_applications=(replace(first, blocked=1), second)),
            replace(result, condition_applications=(first, wrong_chain),
                state=replace(result.state, conditions=wrong_chain.state)),
            replace(result, state=replace(result.state, conditions=first.state)),
            replace(result, failure_conditions=list(result.failure_conditions)),
        )
        for malformed in invalid:
            with self.subTest(result=malformed), self.assertRaises((TypeError, ValueError)):
                HazardConditionPhase(malformed)
        with self.assertRaises(TypeError):
            HazardConditionPhase(result.state)

    def test_completed_wound_body_cannot_be_replaced_by_a_different_health_snapshot(self):
        result = failed_hazard((Condition.STAGGERED,), profile=True, wound=True)
        with self.assertRaises(ValueError):
            HazardConditionPhase(replace(result, state=replace(result.state, wounds=2)))

    def test_prefix_then_real_stagger_wound_then_tail_uses_the_actual_new_body(self):
        result = failed_hazard((Condition.STAGGERED, Condition.PRONE),
            initial=(Condition.STAGGERED,), profile=True)
        phase = HazardConditionPhase(result)

        class Decisions:
            def choose_repeated_stagger(self, **kwargs):
                return StaggerChoice.SUFFER_WOUND

            def choose_profile_wound_negation(self, **kwargs):
                return None

        impact = resolve_stagger_impact(StaggerImpactRequest('actual:hazard-stagger', 'target',
            TargetInjuryPolicy.BRUTE, phase.state, False, False), SequenceRandom([]), decisions=Decisions())
        self.assertEqual(impact.state.wounds, 1)
        self.assertFalse(impact.state.conditions.has(Condition.STAGGERED))
        self.assertFalse(impact.state.conditions.has(Condition.PRONE))
        after, _, _ = _apply_failure_conditions('actual:hazard-tail', impact.state,
            phase.deferred_conditions[1:], (), 'RULE-HAZARD:test', EffectClassification.UNCLASSIFIED)
        self.assertEqual(after.wounds, 1)
        self.assertTrue(after.conditions.has(Condition.PRONE))
        self.assertFalse(after.conditions.has(Condition.STAGGERED))
        self.assertEqual(result.state.wounds, 0)
