"""Component Hazard continuation using real Tests and unrolled obligations.

Prepared views isolate source/Condition queries. They are never represented as
native replay frames or as Martyr transfer/return proofs.
"""
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_falling import view
from tests.unit.test_pc_martyr_prayer import preparation
from tests.unit.test_wound_interception import Defer, NoRandom
from towr.domain.condition_models import (
    Condition, ConditionState, RepeatedConditionReplacement,
)
from towr.domain.hazard_condition_phase_models import HazardConditionPhase
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_falling_models import (
    PcFallingProof, expected_pc_falling_request, falling_hazard_request,
    falling_acknowledgement_source, _canonical_hazard as falling_canonical,
)
from towr.domain.pc_martyr_hazard_models import (
    _complete_hazard_tail, _original_hazard, prepare_pc_martyr_hazard_tail,
    validate_pc_martyr_hazard_interception,
)
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_weapon_area_models import (
    PcWeaponHazardRequest, PcWeaponHazardProof, weapon_hazard_resolution_request,
    weapon_hazard_completion, _canonical_hazard as weapon_canonical,
)
from towr.domain.resolution_models import HazardExposureRequest, TargetInjuryPolicy
from towr.domain.test_models import InlineProfile, Skill, TestRequest
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test


def falling():
    prepared = view()
    request = expected_pc_falling_request(prepared)
    test = resolve_test(request.avoidance_test, SequenceRandom([10, 10]))
    result = resolve_hazard(falling_hazard_request(request, test), NoRandom(), decisions=Defer())
    return PcFallingProof(request, test, result)


def authored_hazard(*, conditions=(), replacements=(), state=None):
    # A declared component Hazard input: it makes no claim to native Blast or
    # forced-movement scene admission, which remain separate owner checks.
    body = CharacterInjuryState() if state is None else state
    exposure = HazardExposureRequest('actual:hazard', 'actual:avoidance', 2,
        Skill.ENDURANCE, 'actual:causer-hazard', True, conditions,
        repeated_condition_replacements=replacements)
    test_request = TestRequest(exposure.test_id, InlineProfile(2, 5))
    test = resolve_test(test_request, SequenceRandom([1, 10]))
    request = PcWeaponHazardRequest('actual:weapon-hazard', 'actual:weapon-event', 'pc',
        exposure, test_request, body, body, TargetInjuryPolicy.PLAYER)
    result = resolve_hazard(weapon_hazard_resolution_request(request, test), NoRandom(), decisions=Defer())
    return PcWeaponHazardProof(request, test, result)


class MartyrHazardTailTests(TestCase):
    def test_falling_tail_keeps_real_causer_avoidance_and_has_no_original_wound(self):
        original = falling()
        marker = original.result.deferred_character_wound
        falling_canonical(original.request, original.test, original.result)
        # A current body is supplied by the actor owner after recipient work.
        current = replace(original.request.target_injury, conditions=ConditionState(
            frozenset({Condition.STAGGERED, Condition.DRAINED})))
        result = _complete_hazard_tail(original, marker, current)
        self.assertEqual(result.request_id, original.request.id)
        self.assertEqual((result.successes, result.rating, result.shortfall), (0, 2, 2))
        self.assertEqual(original.test.trace.initial_values, (10, 10))
        self.assertIsNone(result.character_wound)
        self.assertIsNone(result.pending_character_wound)
        self.assertIsNone(result.character_wound_completion)
        self.assertIsNone(result.profile_wound)
        self.assertIsNone(result.deferred_character_wound)
        self.assertIsNone(result.deferred_failure_exposure)
        self.assertEqual(result.follow_ups, ())
        self.assertEqual(result.state.wounds, current.wounds)
        self.assertTrue(result.state.conditions.has(Condition.STAGGERED))
        self.assertTrue(result.state.conditions.has(Condition.DRAINED))
        self.assertTrue(result.state.conditions.has(Condition.PRONE))
        application, = result.condition_applications
        self.assertEqual(application.source_rule_id, original.request.exposure.rule_id)
        self.assertEqual(application.request_id, result.request_id + ':failure-condition:0:prone')
        self.assertFalse(application.was_already_present)
        self.assertEqual(HazardConditionPhase(result).state, result.state)

    def test_weapon_tail_preserves_saved_order_and_future_stagger_price_on_original(self):
        original = authored_hazard(conditions=(Condition.BLINDED, Condition.STAGGERED, Condition.DEAFENED),
            state=CharacterInjuryState(conditions=ConditionState(frozenset({Condition.STAGGERED}))))
        marker = original.result.deferred_character_wound
        weapon_canonical(original.request, original.test, original.result)
        result = _complete_hazard_tail(original, marker, original.request.target_injury)
        phase = HazardConditionPhase(result)
        self.assertEqual(result.failure_conditions,
            (Condition.BLINDED, Condition.STAGGERED, Condition.DEAFENED))
        self.assertEqual(phase.application_index, 1)
        self.assertEqual(phase.deferred_conditions, (Condition.STAGGERED, Condition.DEAFENED))
        self.assertTrue(phase.state.conditions.has(Condition.BLINDED))
        self.assertTrue(phase.state.conditions.has(Condition.STAGGERED))
        self.assertFalse(phase.state.conditions.has(Condition.DEAFENED))
        self.assertTrue(result.condition_applications[1].was_already_present)
        self.assertEqual(marker.target_id, original.request.actor_id)
        self.assertEqual(result.applied_rule_ids, (original.request.exposure.rule_id,))

    def test_replacements_use_current_original_body_not_obligation_snapshot(self):
        replacement = RepeatedConditionReplacement(Condition.DRAINED, Condition.DEFENCELESS,
            'actual:repeat-drained')
        original = authored_hazard(conditions=(Condition.DRAINED,), replacements=(replacement,))
        current = replace(original.request.target_injury, conditions=ConditionState(frozenset({Condition.DRAINED})))
        result = _complete_hazard_tail(original, original.result.deferred_character_wound, current)
        self.assertEqual(result.failure_conditions, (Condition.DEFENCELESS,))
        self.assertTrue(result.state.conditions.has(Condition.DRAINED))
        self.assertTrue(result.state.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(result.condition_applications[0].source_rule_id, replacement.rule_id)
        self.assertEqual(result.applied_rule_ids, (original.request.exposure.rule_id, replacement.rule_id))

    def test_tail_rejects_repeated_completion_or_a_foreign_source(self):
        original = authored_hazard(conditions=(Condition.PRONE,))
        marker = original.result.deferred_character_wound
        result = _complete_hazard_tail(original, marker, original.request.target_injury)
        with self.assertRaises(ValueError):
            _complete_hazard_tail(replace(original, result=result), marker, result.state)
        foreign = replace(marker, source_request=replace(marker.source_request, target_id='other'))
        with self.assertRaises(ValueError):
            _complete_hazard_tail(original, foreign, original.request.target_injury)
        forged = replace(original, result=replace(original.result, shortfall=2))
        with self.assertRaises(ValueError):
            _complete_hazard_tail(forged, marker, original.request.target_injury)
        with self.assertRaises(TypeError):
            _complete_hazard_tail(original, marker, True)

    def test_actual_original_lookup_preserves_unique_obligation_identity(self):
        original = falling()
        marker = original.result.deferred_character_wound
        self.assertIs(_original_hazard((original,), marker), original)
        foreign = replace(marker, source_request=replace(marker.source_request, id='other-roll'))
        self.assertIsNone(_original_hazard((original,), foreign))
        with self.assertRaises(ValueError):
            _original_hazard((original, original), marker)

    def test_canonical_readers_reject_source_target_body_or_saved_exposure_changes(self):
        for original, canonical in ((falling(), falling_canonical), (authored_hazard(), weapon_canonical)):
            with self.subTest(family=type(original).__name__):
                marker = original.result.deferred_character_wound
                changed = replace(marker, source_request=replace(marker.source_request, target_id='other'))
                with self.assertRaises(ValueError):
                    canonical(original.request, original.test,
                        replace(original.result, deferred_character_wound=changed, follow_ups=(changed,)))
                with self.assertRaises(ValueError):
                    canonical(original.request, original.test,
                        replace(original.result, deferred_failure_exposure=None))
                changed = replace(original.result.state, conditions=ConditionState(frozenset({Condition.BROKEN})))
                with self.assertRaises(ValueError):
                    canonical(original.request, original.test, replace(original.result, state=changed))

    def test_paid_source_requires_marker_and_rejects_an_injected_marker_without_payment(self):
        before, action = preparation(target='pc')
        paid = PcPrayerEffectProof(action, prepare_pc_martyr(before, action))
        component = SimpleNamespace(source=before.source, battlefield=before.battlefield,
            faith_actors=before.faith_actors, history=(paid,))
        original = authored_hazard()
        validate_pc_martyr_hazard_interception(component, original.result)
        request = weapon_hazard_resolution_request(original.request, original.test)
        rolled = resolve_hazard(request, SequenceRandom([1]))
        with self.assertRaises(ValueError):
            validate_pc_martyr_hazard_interception(component, rolled)
        unpaid = SimpleNamespace(source=before.source, battlefield=before.battlefield,
            faith_actors=(), history=())
        with self.assertRaises(ValueError):
            validate_pc_martyr_hazard_interception(unpaid, original.result)
        validate_pc_martyr_hazard_interception(unpaid, rolled)

    def test_no_synthetic_falling_or_weapon_wound_completion_before_actual_return(self):
        fall, weapon = falling(), authored_hazard()
        component = SimpleNamespace(history=(fall, weapon))
        self.assertIsNone(falling_acknowledgement_source(component))
        self.assertIsNone(weapon_hazard_completion(component))
        with self.assertRaises(TypeError):
            prepare_pc_martyr_hazard_tail(component, object())
