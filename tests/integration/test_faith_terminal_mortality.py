"""C38 facts remain attached to real Wounds, contact and functional limits."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.faith_terminal_facts import terminal_facts
from tests.unit.test_faith_morr_death import protection,fatal_wound,fixed_wound,released,potion_recover
from towr.domain.faith_morr_death_models import (
    MorrCharacterWound,MorrFixedCharacterWound,MorrTerminalWoundApplication,MorrPotionHealing,
    append_morr_mortality,
)
from towr.domain.faith_terminal_wound_models import MorrTorsoOutcome
from towr.domain.weapon_inventory_models import WeaponGrip


class TerminalMorrIntegrationTests(TestCase):
    def test_missing_or_unrelated_gm_facts_cannot_leave_a_terminal_body_unchanged(self):
        receipt=MorrCharacterWound(fatal_wound())
        for facts in ((),terminal_facts('hero')[1:]):
            with self.subTest(facts=facts),self.assertRaisesRegex(ValueError,'GM physical facts'):
                append_morr_mortality(protection(terminal_wound_facts=facts),receipt)
        with self.assertRaisesRegex(ValueError,'another actual target'):
            protection(terminal_wound_facts=terminal_facts('someone_else'))

    def test_actual_terminal_entries_retain_injury_and_explicit_function_without_extra_dice(self):
        for total in (24,25,26,27):
            with self.subTest(total=total):
                receipt=MorrCharacterWound(fatal_wound(total))
                ledger=append_morr_mortality(protection(),receipt)
                self.assertFalse(ledger.dead)
                self.assertEqual(ledger.state.wounds,receipt.state.wounds)
                self.assertEqual(ledger.state.active_wound_effects,receipt.state.active_wound_effects)
                self.assertEqual(ledger.terminal_wounds,(MorrTerminalWoundApplication(receipt,terminal_facts('hero')[total-24]),))
                self.assertTrue(ledger.terminal_allows_consciousness)
                self.assertFalse(ledger.terminal_allows_voluntary_movement)
                self.assertEqual(ledger.terminal_usable_hands,(WeaponGrip.RIGHT,) if total==24 else ())
                self.assertEqual(ledger.terminal_allows_voluntary_actions,total==24)
                self.assertEqual(ledger.terminal_wounds[0].facts.head_severed,total==27)
                self.assertEqual(ledger.daily_wounds,receipt.completion.daily_wounds)
                ended=append_morr_mortality(ledger,released(ledger.current_contact))
                self.assertTrue(ended.dead)
                self.assertEqual(ended.terminal_wounds,ledger.terminal_wounds)

    def test_fixed_entry_has_the_same_explicit_anatomy_without_fake_rolls(self):
        receipt=MorrFixedCharacterWound(fixed_wound(27))
        ledger=append_morr_mortality(protection(),receipt)
        self.assertTrue(ledger.terminal_wounds[0].facts.head_severed)
        self.assertEqual(ledger.terminal_usable_hands,())
        self.assertEqual(ledger.state.wounds[0].roll_values,())

    def test_unconscious_patient_does_not_invent_unconsciousness_of_the_priest(self):
        facts=tuple(replace(fact,conscious=False,usable_hands=(),voluntary_actions_allowed=False,
            voluntary_movement_allowed=False) for fact in terminal_facts('hero'))
        ledger=append_morr_mortality(protection(terminal_wound_facts=facts),MorrCharacterWound(fatal_wound()))
        self.assertFalse(ledger.terminal_allows_consciousness)
        self.assertFalse(ledger.terminal_allows_voluntary_actions)
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)

    def test_crushed_bones_do_not_automatically_mean_total_body_destruction(self):
        ordinary=terminal_facts('hero')
        bones=replace(ordinary[1],torso=MorrTorsoOutcome.CRUSHED_BONES)
        ledger=append_morr_mortality(protection(terminal_wound_facts=(bones,)),MorrCharacterWound(fatal_wound(25)))
        self.assertFalse(ledger.dead)
        self.assertFalse(ledger.body_destroyed)
        destroyed=replace(bones,conscious=False,body_destroyed=True)
        gone=append_morr_mortality(protection(terminal_wound_facts=(destroyed,)),MorrCharacterWound(fatal_wound(25)))
        self.assertTrue(gone.dead)
        self.assertTrue(gone.body_destroyed)
        self.assertFalse(gone.current_contact.active)
        # C37 does not turn this GM outcome into PG159's reanimation ban.
        self.assertFalse(gone.reanimation_forbidden)

    def test_a_later_terminal_wound_does_not_restore_a_previously_lost_hand(self):
        first=MorrCharacterWound(fatal_wound(24))
        ledger=append_morr_mortality(protection(),first)
        second=MorrCharacterWound(fatal_wound(26,ledger.state,'second',daily_wounds=ledger.daily_wounds))
        ledger=append_morr_mortality(ledger,second)
        self.assertEqual(ledger.terminal_usable_hands,())
        self.assertFalse(ledger.terminal_allows_voluntary_actions)
        self.assertEqual(len(ledger.terminal_wounds),2)

    def test_a_declared_incapable_patient_cannot_pay_a_voluntary_potion_recover(self):
        first=MorrCharacterWound(fatal_wound(24))
        facts=tuple(replace(fact,voluntary_actions_allowed=False) for fact in terminal_facts('hero'))
        ledger=append_morr_mortality(protection(terminal_wound_facts=facts),first)
        second=MorrCharacterWound(fatal_wound(22,ledger.state,'second',daily_wounds=ledger.daily_wounds))
        ledger=append_morr_mortality(ledger,second)
        with self.assertRaisesRegex(ValueError,'prohibit this voluntary action'):
            append_morr_mortality(ledger,MorrPotionHealing(potion_recover(ledger.state,2)))

    def test_rebased_or_forged_sources_cannot_suppress_the_actual_terminal_consequence(self):
        receipt=MorrCharacterWound(fatal_wound())
        ledger=append_morr_mortality(protection(),receipt)
        with self.assertRaisesRegex(ValueError,'preceding actual protection'):
            protection(ledger.state)
        with self.assertRaisesRegex(ValueError,'cannot repeat'):
            protection(terminal_wound_facts=(terminal_facts('hero')[0],)*2)
        source=deepcopy(terminal_facts('hero')[0])
        object.__setattr__(source,'usable_hands',(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        with self.assertRaises(ValueError):protection(terminal_wound_facts=(source,))
        with self.assertRaisesRegex(ValueError,'actual target or Wounds Table'):
            MorrTerminalWoundApplication(receipt,terminal_facts('hero')[1])
