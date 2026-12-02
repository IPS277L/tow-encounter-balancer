"""A future Wounds Table roll is deferred without a forged roll or body."""
from copy import copy
from dataclasses import replace
import unittest

from tests.helpers import SequenceRandom
from towr.domain.attack_models import (
    ConditionImpactSpec, ConditionOnGiveGroundOrWoundSpec, ConditionOnHitSpec,
    NearbyTargetsStaggerSpec, ProneBeforeGiveGroundSpec,
)
from towr.domain.condition_models import Condition, ConditionState, StaggerChoice
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundRequest, FixedWoundSelection,
    ProfileInjuryState, WoundDiceModifier, WoundEntryId, WoundNegationOption,
)
from towr.domain.resolution_models import (
    HazardResolutionRequest, NearbyTargetsStaggerRequest, StaggerImpactRequest,
    TargetInjuryPolicy,
)
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest, CharacterWoundLifecycleRollResult,
)
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.kernel import resolve_kernel_attack
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle
from tests.unit.test_k1_hazard_resolution import avoidance_test, exposure, old_wound
from tests.unit.test_k1_kernel import kernel_request


class NoRandom:
    def randint(self, *_):
        raise AssertionError("a deferred obligation cannot consume Wound RNG")


class Defer:
    def __init__(self, value=True):
        self.value = value
        self.requests = []
        self.stagger_requests = []

    def defer_character_wound(self, *, request):
        self.requests.append(request)
        return self.value

    def choose_repeated_stagger(self, *, request, **_):
        self.stagger_requests.append(request)
        return StaggerChoice.SUFFER_WOUND

    def choose_wound_negation(self, **_):
        return None


def source():
    return CharacterWoundLifecycleRollRequest(
        "actual:wound-lifecycle", "victim",
        CharacterWoundRequest("actual:wound", CharacterInjuryState(
            wounds=(old_wound(),),
            conditions=ConditionState(frozenset({Condition.STAGGERED}))),
            dice_modifiers=(WoundDiceModifier("own-hardy", -1),),
            negation_options=(WoundNegationOption("own-ward"),), base_dice=2))


class WoundInterceptionTests(unittest.TestCase):
    def assert_deferred_body(self, result, state):
        self.assertIsNone(result.character_wound)
        self.assertIsNone(result.wound_effect)
        self.assertIsNone(result.profile_wound)
        self.assertIsNone(result.pending_character_wound)
        marker = result.deferred_character_wound
        self.assertIs(type(marker), DeferredCharacterWound)
        self.assertIs(result.follow_ups[0], marker)
        self.assertEqual(marker.source_request.wound.state, state)
        self.assertFalse(hasattr(marker, "wound_result"))
        return marker

    def test_deferral_is_before_rng_and_retains_exact_unrolled_preparation(self):
        request = source()
        decisions = Defer()
        result = roll_character_wound_lifecycle(request, NoRandom(), decisions=decisions)
        self.assertIs(type(result), DeferredCharacterWound)
        self.assertIs(result.source_request, request)
        self.assertEqual(decisions.requests, [request])
        self.assertEqual(result.id, request.id + ":martyr")
        self.assertEqual(result.request_id, result.id)
        self.assertEqual(result.target_id, "victim")
        self.assertEqual(result.interception_rule_id, "RULE-FAITH-003:martyr-transfer")
        self.assertFalse(hasattr(result, "wound_result"))
        self.assertTrue(request.wound.state.conditions.has(Condition.STAGGERED))

    def test_false_or_absent_hook_retains_ordinary_roll_and_rng(self):
        prepared = source()
        request = replace(prepared, wound=replace(prepared.wound, negation_options=()))
        ordinary = roll_character_wound_lifecycle(request, SequenceRandom([3, 4]))
        decisions = Defer(False)
        result = roll_character_wound_lifecycle(request, SequenceRandom([3, 4]), decisions=decisions)
        self.assertIs(type(result), CharacterWoundLifecycleRollResult)
        self.assertEqual(result, ordinary)
        self.assertEqual(decisions.requests, [request])
        self.assertEqual(result.wound_result.table_roll.values, (3, 4))

    def test_hook_rejects_non_bool_before_rng(self):
        for value in (None, 0, 1, "true", (), object()):
            with self.subTest(value=value), self.assertRaises(TypeError):
                roll_character_wound_lifecycle(source(), NoRandom(), decisions=Defer(value))

    def test_fixed_wound_never_calls_hook_and_marker_rejects_it(self):
        request = source()
        fixed = replace(request, wound=replace(request.wound, fixed_entry=FixedWoundSelection(
            WoundEntryId.DECAPITATION, 27, "actual-fixed-entry")))
        decisions = Defer()
        result = roll_character_wound_lifecycle(fixed, NoRandom(), decisions=decisions)
        self.assertIs(type(result), CharacterWoundLifecycleRollResult)
        self.assertEqual(decisions.requests, [])
        self.assertEqual(result.wound_result.table_roll.values, ())
        with self.assertRaises(ValueError):
            DeferredCharacterWound(fixed)

    def test_marker_rejects_foreign_or_noncanonical_sources(self):
        with self.assertRaises(TypeError):
            DeferredCharacterWound(source().wound)
        with self.assertRaises(ValueError):
            DeferredCharacterWound(replace(source(), rule_id="foreign-lifecycle"))
        bad = copy(source())
        bad_wound = copy(bad.wound)
        object.__setattr__(bad_wound, "negation_options", list(bad_wound.negation_options))
        object.__setattr__(bad, "wound", bad_wound)
        with self.assertRaises(TypeError):
            DeferredCharacterWound(bad)
        bad = copy(source())
        bad_wound = copy(bad.wound)
        object.__setattr__(bad_wound, "base_dice", True)
        object.__setattr__(bad, "wound", bad_wound)
        with self.assertRaises(TypeError):
            DeferredCharacterWound(bad)

    def test_k1_hit_keeps_real_test_conditions_and_original_follow_up_tail(self):
        state = CharacterInjuryState(conditions=ConditionState(frozenset({Condition.STAGGERED})))
        request = kernel_request(policy=TargetInjuryPolicy.PLAYER, state=state, base_damage=5)
        on_wound = ConditionOnGiveGroundOrWoundSpec(Condition.BROKEN, "on-accepted-wound")
        request = replace(request, attack=replace(request.attack, secondary_effects=(
            ProneBeforeGiveGroundSpec("actual-pre-impact"),
            ConditionOnHitSpec(Condition.DRAINED, "actual-on-hit"),
            on_wound, NearbyTargetsStaggerSpec("actual-nearby"))))
        decisions = Defer()
        result = resolve_kernel_attack(request, SequenceRandom([1, 10, 10]), decisions=decisions)
        before_wound = replace(state, conditions=state.conditions.with_condition(Condition.PRONE))
        marker = self.assert_deferred_body(result, before_wound)
        self.assertEqual(result.attack.attacker_test.trace.request_id, request.attack.attacker_test.id)
        self.assertEqual(result.attack.attacker_test.trace.initial_values, (1, 10, 10))
        self.assertEqual(result.target_state.wounds, ())
        self.assertTrue(result.target_state.conditions.has(Condition.STAGGERED))
        self.assertTrue(result.target_state.conditions.has(Condition.PRONE))
        self.assertTrue(result.target_state.conditions.has(Condition.DRAINED))
        self.assertFalse(result.target_state.conditions.has(Condition.BROKEN))
        self.assertEqual(result.deferred_wound_conditions, (on_wound,))
        self.assertEqual(decisions.requests, [marker.source_request])
        self.assertIs(type(result.follow_ups[1]), NearbyTargetsStaggerRequest)
        self.assertEqual(result.follow_ups[1].resolution_id, request.id)

    def test_k1_repeated_stagger_keeps_actual_choice_and_forwards_marker(self):
        state = CharacterInjuryState(conditions=ConditionState(frozenset({Condition.STAGGERED})))
        request = kernel_request(policy=TargetInjuryPolicy.CHAMPION, state=state)
        decisions = Defer()
        result = resolve_kernel_attack(request, SequenceRandom([1, 10, 10]), decisions=decisions)
        self.assert_deferred_body(result, state)
        self.assertEqual(result.target_state, state)
        self.assertIs(result.stagger.selected_choice, StaggerChoice.SUFFER_WOUND)
        self.assertTrue(result.stagger.wound_requested)
        self.assertEqual(decisions.stagger_requests[0].id, request.id + ":stagger")

    def test_k1_condition_stagger_wrapper_preserves_application_and_marker(self):
        state = CharacterInjuryState(conditions=ConditionState(frozenset({Condition.STAGGERED})))
        request = kernel_request(policy=TargetInjuryPolicy.PLAYER, state=state,
            impact_spec=ConditionImpactSpec(Condition.STAGGERED, "actual-condition-impact"))
        result = resolve_kernel_attack(request, SequenceRandom([1, 10, 10]), decisions=Defer())
        self.assert_deferred_body(result, state)
        self.assertIsNotNone(result.replacement_impact)
        self.assertEqual(result.condition_applications[0].source_rule_id, "actual-condition-impact")
        self.assertIs(result.stagger.selected_choice, StaggerChoice.SUFFER_WOUND)

    def test_direct_stagger_preserves_chosen_source_and_deferred_conditions(self):
        state = CharacterInjuryState(conditions=ConditionState(frozenset({Condition.STAGGERED})))
        effect = ConditionOnGiveGroundOrWoundSpec(Condition.BROKEN, "own-wound-condition")
        request = StaggerImpactRequest("actual-stagger", "victim", TargetInjuryPolicy.PLAYER,
            state, False, False, give_ground_or_wound_effects=(effect,))
        result = resolve_stagger_impact(request, NoRandom(), decisions=Defer())
        self.assert_deferred_body(result, state)
        self.assertEqual(result.state, state)
        self.assertIs(result.stagger.selected_choice, StaggerChoice.SUFFER_WOUND)
        self.assertEqual(result.deferred_wound_conditions, (effect,))

    def test_no_hook_for_miss_first_stagger_or_profile_wound(self):
        for values, policy, state, damage in (
                ([10, 10, 10], TargetInjuryPolicy.PLAYER, CharacterInjuryState(), 5),
                ([1, 10, 10], TargetInjuryPolicy.PLAYER, CharacterInjuryState(), 3),
                ([1, 10, 10], TargetInjuryPolicy.BRUTE, ProfileInjuryState(0, 3), 5)):
            with self.subTest(policy=policy, values=values):
                decisions = Defer()
                result = resolve_kernel_attack(kernel_request(policy=policy, state=state,
                    base_damage=damage), SequenceRandom(values), decisions=decisions)
                self.assertEqual(decisions.requests, [])
                self.assertIsNone(result.deferred_character_wound)

    def test_hazard_preserves_real_avoidance_and_defers_wound_then_failure_conditions(self):
        hazard = exposure(rating=3, failure_conditions=(Condition.PRONE,))
        avoided = avoidance_test(hazard, [1, 10])
        state = source().wound.state
        request = HazardResolutionRequest("actual-hazard", "victim", hazard, avoided,
            TargetInjuryPolicy.PLAYER, state,
            wound_dice_modifiers=source().wound.dice_modifiers,
            wound_negation_options=source().wound.negation_options)
        decisions = Defer()
        result = resolve_hazard(request, NoRandom(), decisions=decisions)
        marker = self.assert_deferred_body(result, state)
        self.assertEqual(result.state, state)
        self.assertEqual((result.successes, result.rating, result.shortfall), (1, 3, 2))
        self.assertFalse(result.avoided)
        self.assertEqual(marker.source_request.wound.base_dice, 2)
        self.assertEqual(marker.source_request.wound.dice_modifiers, request.wound_dice_modifiers)
        self.assertEqual(marker.source_request.wound.negation_options, request.wound_negation_options)
        self.assertEqual(result.failure_conditions, ())
        self.assertEqual(result.condition_applications, ())
        self.assertIs(result.deferred_failure_exposure, hazard)
        self.assertIs(request.avoidance_test, avoided)

    def test_avoided_and_condition_only_hazard_do_not_offer_interception(self):
        for rating, inflicts, values in ((1, True, [1]), (1, False, [10])):
            with self.subTest(inflicts=inflicts):
                hazard = exposure(rating=rating, inflicts_wound=inflicts,
                    failure_conditions=(Condition.PRONE,))
                decisions = Defer()
                result = resolve_hazard(HazardResolutionRequest("actual-hazard", "victim", hazard,
                    avoidance_test(hazard, values), TargetInjuryPolicy.PLAYER, CharacterInjuryState()),
                    NoRandom(), decisions=decisions)
                self.assertEqual(decisions.requests, [])
                self.assertIsNone(result.deferred_character_wound)
                self.assertEqual(result.state.conditions.has(Condition.PRONE), not inflicts)


if __name__ == "__main__":
    unittest.main()
