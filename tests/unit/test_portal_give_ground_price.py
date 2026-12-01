"""Literal original-impact price rules; these tests admit no native movement."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_k1_wound_lifecycle_resolution import completion_request, near_miss_request
from towr.domain.condition_models import Condition, ConditionState, StaggerChoice
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.pc_bestigor_models import PcBestigorPortalPriceGloriousSource
from towr.domain.pc_npc_distraction_models import PcNpcPortalPriceDistractionSource
from towr.domain.pc_portal_give_ground_models import RefusedGiveGroundPrice
from towr.domain.resolution_models import StaggerImpactRequest, TargetInjuryPolicy
from towr.rules.stagger_impact_resolution import resolve_stagger_impact, apply_stagger_character_wound_completion
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


class Choice:
    def __init__(self, value): self.value = value
    def choose_repeated_stagger(self, **kwargs): return self.value


def price(*, character=False, target='hero'):
    conditions = ConditionState(frozenset((Condition.STAGGERED,)))
    body = CharacterInjuryState(conditions=conditions) if character else ProfileInjuryState(0, 3, conditions)
    original = StaggerImpactRequest('original:impact', target,
        TargetInjuryPolicy.PLAYER if character else TargetInjuryPolicy.BRUTE, body, True, False)
    selected = resolve_stagger_impact(original, SequenceRandom(()), decisions=Choice(StaggerChoice.GIVE_GROUND))
    request = replace(original, id='original:impact:refused-price', can_target_leave_zone=False)
    result = resolve_stagger_impact(request, SequenceRandom((1,)) if character else SequenceRandom(()),
        decisions=Choice(StaggerChoice.SUFFER_WOUND))
    return RefusedGiveGroundPrice(original, selected.stagger, request, result)


class RefusedGiveGroundPriceTests(TestCase):
    def test_literal_price_source_is_ordered_but_cannot_replace_the_actual_native_ack_history(self):
        from tests.support.pc_book_npc_scenarios import book_pc_scenario
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_npc_distraction_models import ordered_npc_distractions, validate_pc_npc_distractions
        source=book_pc_scenario(brewguards=1,footpads=0,townsfolk=0,pc_count=1)
        target='brewguard1'
        actual=price(target=target)
        cause=PcNpcPortalPriceDistractionSource(target,'pc1',actual.request.id,
            actual.result.profile_wound.state_change)
        self.assertEqual(ordered_npc_distractions(source,(cause,)),(cause,))
        for forged in (replace(cause,focus_actor_id='absent'),replace(cause,actor_id='absent')):
            with self.subTest(forged=forged),self.assertRaises(ValueError):
                ordered_npc_distractions(source,(forged,))
        # A true K1 W1 and these scalar source IDs still are not a paid Portal
        # retreat/ACK. The full bank owner must reject that fabricated history.
        from copy import copy
        before=initial_pc_melee_state(source)
        forged=copy(before)
        object.__setattr__(forged,'npc_distractions',(cause,))
        with self.assertRaisesRegex(ValueError,'actual Wound/expiry history'):
            validate_pc_npc_distractions(forged)

    def test_profile_wound_and_both_printed_w1_entitlements_use_the_real_price_id(self):
        actual = price()
        wound = actual.result.profile_wound
        self.assertEqual(wound.wounds_inflicted, 1)
        self.assertEqual(wound.state_change.current_wounds, 1)
        focus = PcNpcPortalPriceDistractionSource('hero', 'actual:inflictor', actual.request.id, wound.state_change)
        glorious = PcBestigorPortalPriceGloriousSource('hero', actual.request.id, wound.state_change)
        self.assertEqual(focus.focus_actor_id, 'actual:inflictor')
        self.assertEqual(focus.price_id, glorious.price_id)
        for change in (replace(wound.state_change, previous_wounds=1, current_wounds=2),
                replace(wound.state_change, current_wounds=0)):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(focus, profile_change=change)
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(glorious, profile_change=change)

    def test_character_price_has_a_real_near_miss_and_exact_daily_registration(self):
        actual = price(character=True)
        pending = actual.result.pending_character_wound
        self.assertEqual(pending.source_request.wound.id, actual.request.id + ':wound')
        accepted = complete_character_wound_lifecycle(completion_request(pending))
        committed = apply_stagger_character_wound_completion(actual.result, accepted)
        self.assertEqual(len(committed.state.wounds), 1)
        self.assertEqual(len(accepted.daily_wounds.receipts), 1)
        avoided = complete_character_wound_lifecycle(completion_request(pending,
            near_miss=near_miss_request(pending.source_request.wound.id)))
        committed = apply_stagger_character_wound_completion(actual.result, avoided)
        self.assertEqual(committed.state, actual.request.target_state)
        self.assertEqual(avoided.fate_burn.state.rating, 0)
        self.assertFalse(avoided.daily_wounds.receipts)

    def test_changed_original_choice_target_effects_and_reused_identity_are_not_a_price(self):
        actual = price()
        with self.assertRaises(ValueError):
            replace(actual, request=replace(actual.request, id=actual.original.id))
        with self.assertRaises(ValueError):
            replace(actual, request=replace(actual.request, target_id='foreign'))
        with self.assertRaises((ValueError, TypeError)):
            replace(actual, selected_stagger=replace(actual.selected_stagger, gave_ground=False))
        fresh = replace(actual.original, target_state=replace(actual.original.target_state, conditions=ConditionState()))
        with self.assertRaises(ValueError): replace(actual, original=fresh)
