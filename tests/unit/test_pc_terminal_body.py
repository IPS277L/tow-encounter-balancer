"""C38 body queries from real paid Prayer and accepted terminal Wound sources.

The small carrier below is a pure anatomical query input, never a fabricated
native battle state or claim that an unimplemented combat action occurred.
"""
from copy import deepcopy
from dataclasses import dataclass,replace
from unittest import TestCase

from tests.unit.test_faith_morr_death import protection,fixed_wound
from tests.unit.test_faith_morr_medical import treatment
from towr.domain.faith_morr_death_models import (
    MorrFixedCharacterWound,append_morr_mortality,
)
from towr.domain.faith_morr_medical_models import MorrWoundTreatment
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_heavy_wound_models import (
    PcBodyFact,PcBodyFactKind,usable_hands,preferred_weapon_hand,usable_weapon_hand,
)
from towr.domain.pc_melee_models import PcWeaponHand,PcTwoHandedGrip
from towr.domain.pc_terminal_body_models import (
    validate_terminal_body,terminal_body_hands,terminal_body_allows_actions,
    terminal_body_allows_movement,terminal_body_conscious,
)
from towr.rules.wound_lifecycle_resolution import complete_fixed_character_wound_lifecycle


@dataclass(frozen=True,slots=True)
class QueryBody:
    actor_id:str
    injury:CharacterInjuryState
    terminal_body:tuple=()
    body_facts:tuple=()
    weapon_hand:PcWeaponHand|PcTwoHandedGrip|None=PcWeaponHand.LEFT


def terminal(total=24):
    completion=fixed_wound(total)
    ledger=append_morr_mortality(protection(),MorrFixedCharacterWound(completion))
    body=QueryBody('hero',ledger.state,ledger.terminal_wounds)
    validate_terminal_body(body)
    return body,ledger


class TerminalBodyTests(TestCase):
    def test_empty_source_preserves_existing_anatomy_and_permissions(self):
        body=QueryBody('hero',CharacterInjuryState())
        validate_terminal_body(body)
        self.assertEqual(terminal_body_hands(body),tuple(PcWeaponHand))
        self.assertEqual(usable_hands(body),tuple(PcWeaponHand))
        self.assertTrue(terminal_body_allows_actions(body))
        self.assertTrue(terminal_body_allows_movement(body))
        self.assertTrue(terminal_body_conscious(body))

    def test_all_four_actual_terminal_entries_retain_their_explicit_functional_outcomes(self):
        for total in (24,25,26,27):
            with self.subTest(total=total):
                body,ledger=terminal(total)
                expected=(PcWeaponHand.RIGHT,) if total==24 else ()
                self.assertEqual(usable_hands(body),expected)
                self.assertEqual(terminal_body_allows_actions(body),total==24)
                self.assertFalse(terminal_body_allows_movement(body))
                self.assertTrue(terminal_body_conscious(body))
                self.assertFalse(body.injury.dead)
                self.assertEqual(body.injury,ledger.state)
                self.assertEqual(body.body_facts,())

    def test_terminal_and_ordinary_anatomical_restrictions_intersect(self):
        earlier=fixed_wound(20)
        initial=protection(earlier.state)
        next_wound=fixed_wound(24,initial.state,'next',daily_wounds=earlier.daily_wounds,
            consumed=earlier.consumed_pending_ids)
        ledger=append_morr_mortality(initial,MorrFixedCharacterWound(next_wound))
        fact=PcBodyFact(PcBodyFactKind.LOST_ARM,1,PcWeaponHand.RIGHT)
        body=QueryBody('hero',ledger.state,ledger.terminal_wounds,(fact,))
        validate_terminal_body(body)
        self.assertEqual(terminal_body_hands(body),(PcWeaponHand.RIGHT,))
        self.assertEqual(usable_hands(body),())
        self.assertEqual(body.body_facts,(fact,))

    def test_weapon_hand_queries_cannot_select_a_terminally_unusable_hand(self):
        body,_=terminal()
        self.assertIsNone(usable_weapon_hand(body))
        self.assertIs(preferred_weapon_hand(body,PcWeaponHand.LEFT),PcWeaponHand.RIGHT)
        self.assertIsNone(usable_weapon_hand(replace(body,weapon_hand=PcTwoHandedGrip.BOTH)))

    def test_actual_later_terminal_harm_cannot_reset_an_earlier_restriction(self):
        body,ledger=terminal()
        previous=ledger.terminal_wounds[0].source.completion
        wound=fixed_wound(26,ledger.state,'later',daily_wounds=ledger.daily_wounds,
            consumed=previous.consumed_pending_ids)
        later=append_morr_mortality(ledger,MorrFixedCharacterWound(wound))
        body=replace(body,injury=later.state,terminal_body=later.terminal_wounds)
        validate_terminal_body(body)
        self.assertEqual(terminal_body_hands(body),())
        self.assertFalse(terminal_body_allows_actions(body))
        self.assertEqual(len(body.terminal_body),2)

    def test_actual_paid_treatment_does_not_regrow_the_lost_anatomy(self):
        body,ledger=terminal()
        _,treated=treatment(ledger.state,target='hero')
        later=append_morr_mortality(ledger,MorrWoundTreatment(treated))
        after=replace(body,injury=later.state,terminal_body=later.terminal_wounds)
        validate_terminal_body(after)
        self.assertTrue(after.injury.wounds[0].treated)
        self.assertFalse(after.injury.wounds[0].healed)
        self.assertEqual(usable_hands(after),(PcWeaponHand.RIGHT,))
        self.assertFalse(terminal_body_allows_movement(after))

    def test_current_healed_flag_is_not_a_query_source_of_regrown_anatomy(self):
        body,_=terminal()
        # Pure query contract: a changed ordinary flag does not rewrite the
        # accepted anatomy. This claims no available terminal-healing action;
        # Healing Potion still supports only Wounds1–23.
        wound=replace(body.injury.wounds[0],treated=True,healed=True)
        after=replace(body,injury=replace(body.injury,wounds=(wound,)))
        validate_terminal_body(after)
        self.assertEqual(usable_hands(after),(PcWeaponHand.RIGHT,))
        self.assertFalse(terminal_body_allows_movement(after))

    def test_foreign_actor_wrong_record_and_mutable_source_banks_are_rejected(self):
        body,_=terminal()
        for changed in (replace(body,actor_id='other'),replace(body,injury=fixed_wound(25).state),
                replace(body,terminal_body=list(body.terminal_body))):
            with self.subTest(changed=changed.actor_id),self.assertRaises((ValueError,TypeError)):
                validate_terminal_body(changed)

    def test_duplicate_and_aliased_actual_wound_applications_are_rejected(self):
        body,_=terminal();application=body.terminal_body[0]
        completion=complete_fixed_character_wound_lifecycle(replace(
            application.source.completion.source_request,id='alias:completion'))
        alias=replace(application,source=MorrFixedCharacterWound(completion))
        for bank in ((application,application),(application,alias)):
            with self.assertRaises((ValueError,TypeError)):
                validate_terminal_body(replace(body,terminal_body=bank))

    def test_cached_current_record_and_gm_fact_types_are_readmitted(self):
        body,_=terminal()
        bad=deepcopy(body);object.__setattr__(bad.injury.wounds[0],'treated',0)
        with self.assertRaises((ValueError,TypeError)):validate_terminal_body(bad)
        bad=deepcopy(body);object.__setattr__(bad.terminal_body[0].facts,'usable_hands',('right',))
        with self.assertRaises((ValueError,TypeError)):validate_terminal_body(bad)
