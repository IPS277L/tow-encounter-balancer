"""Actual injury prices neither heal a protected body nor consume its cause."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_morr_recover_prices import wounded
from tests.unit.test_faith_morr_death import released
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind as K
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.weapon_inventory_models import WeaponGrip as G


class MorrBodyUseTests(TestCase):
    def test_free_movement_preserves_the_distinct_gm_action_and_movement_permissions(self):
        from tests.unit.test_faith_morr_death import protection,fixed_wound
        from towr.domain.faith_morr_death_models import MorrFixedCharacterWound
        initial=protection()
        initial=replace(initial,terminal_wound_facts=tuple(replace(fact,
            voluntary_actions_allowed=False,voluntary_movement_allowed=True)
            for fact in initial.terminal_wound_facts))
        protected=append_morr_mortality(initial,MorrFixedCharacterWound(fixed_wound(24)))
        moved=append_morr_mortality(protected,MorrBodyUse('move','hero',protected.state,K.MOVEMENT,()))
        self.assertEqual(moved.state.wounds,protected.state.wounds)
        self.assertFalse(moved.dead)
        with self.assertRaisesRegex(ValueError,'prohibit this voluntary action'):
            append_morr_mortality(protected,MorrBodyUse('run','hero',protected.state,K.MANOEUVRE,()))

    def test_attack_and_incidental_equipment_pay_non_recover_price_but_protection_does_not(self):
        ledger=wounded(14)
        for kind in K:
            with self.subTest(kind=kind):
                receipt=MorrBodyUse('use:'+kind.value,'hero',ledger.state,kind,())
                after=append_morr_mortality(ledger,receipt)
                self.assertEqual(after.state.conditions.has(Condition.CRITICALLY_INJURED),
                    kind not in (K.PROTECTION,K.MEDICAL_RECOVER))
                self.assertEqual(after.state.wounds,ledger.state.wounds)
                self.assertEqual(after.daily_wounds,ledger.daily_wounds)
                self.assertTrue(after.current_contact.active)

    def test_injured_hand_is_paid_for_actual_attack_protection_and_equipment_only(self):
        ledger=wounded(12)
        fact=PcBodyFact(PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.LEFT)
        for kind in K:
            for hands in ((),(G.RIGHT,),(G.LEFT,),(G.LEFT,G.RIGHT)):
                with self.subTest(kind=kind,hands=hands):
                    receipt=MorrBodyUse('use','hero',ledger.state,kind,hands,(fact,))
                    after=append_morr_mortality(ledger,receipt)
                    self.assertEqual(after.state.conditions.has(Condition.CRITICALLY_INJURED),G.LEFT in hands)
                    self.assertEqual(after.state.wounds,ledger.state.wounds)

    def test_zero_hand_attack_keeps_mortal_cause_until_actual_release(self):
        ledger=wounded(24)
        after=append_morr_mortality(ledger,MorrBodyUse('attack','hero',ledger.state,K.ATTACK,()))
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertEqual(after.terminal_wounds,ledger.terminal_wounds)
        self.assertFalse(after.dead)
        self.assertTrue(append_morr_mortality(after,released(after.current_contact)).dead)

    def test_lost_terminal_hand_and_prohibited_action_are_not_replaced_with_generic_prices(self):
        ledger=wounded(24)
        missing=next(hand for hand in (G.LEFT,G.RIGHT) if hand not in ledger.terminal_wounds[0].facts.usable_hands)
        with self.assertRaisesRegex(ValueError,'lost in its actual terminal'):
            append_morr_mortality(ledger,MorrBodyUse('bad','hero',ledger.state,K.PROTECTION,(missing,)))

    def test_complete_body_and_once_only_identity_remain_required(self):
        ledger=wounded(14)
        receipt=MorrBodyUse('price','hero',ledger.state,K.ATTACK,())
        after=append_morr_mortality(ledger,receipt)
        with self.assertRaises(ValueError):append_morr_mortality(after,receipt)
        with self.assertRaises(ValueError):append_morr_mortality(ledger,replace(receipt,target_id='other'))
        with self.assertRaises(TypeError):replace(receipt,used_hands=(G.BOTH,))
        with self.assertRaises(TypeError):replace(receipt,used_hands=(G.LEFT,G.LEFT))
        forged=deepcopy(receipt)
        object.__setattr__(forged.previous_state,'dead',0)
        with self.assertRaises(TypeError):replace(forged)
