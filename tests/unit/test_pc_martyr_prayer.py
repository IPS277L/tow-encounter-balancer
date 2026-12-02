"""Martyr activation/payment sources, independently of native Wound routing."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_ongoing_prayers import source as paid_source,breached,battlefield
from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerDuration,PrayerId
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_martyr_prayer_models import (
    PcMartyrPrayerEffect,prepare_pc_martyr,validate_pc_martyr_effect,pc_active_martyr_sources,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


def preparation(*,target='minion1',distance=RangedWeaponRange.CLOSE):
    base=description(PrayerId.MARTYR)
    base=replace(base,battlefield=replace(base.battlefield,initial_range=distance),
        facts=replace(base.facts,all_opponents_close=distance is RangedWeaponRange.CLOSE))
    before=prepare_pc_melee_state(base)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.MARTYR,(target,)))
    return before,action


class PcMartyrPrayerTests(TestCase):
    def test_native_bank_retains_real_payment_and_current_owner_observance(self):
        from tests.integration.test_pc_faith_journal import judgement
        from towr.domain.faith_observance_models import FaithObservanceKind
        from towr.domain.pc_melee_result_models import PcMeleeStep
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        before,action=preparation()
        proof=PcPrayerEffectProof(action,prepare_pc_martyr(before,action))
        paid=PcMeleeStep(before,proof).state
        bank=pc_active_martyr_sources(paid)
        self.assertEqual(len(bank),1)
        self.assertEqual(bank[0],proof.effect.source)
        self.assertEqual(bank[0].payment,action.prayer)
        self.assertEqual(paid.history,(proof,))
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(paid,proof)
        disabled=PcMeleeStep(paid,judgement(paid,FaithObservanceKind.BREACH)).state
        self.assertEqual(pc_active_martyr_sources(disabled),())
        restored=PcMeleeStep(disabled,judgement(disabled,FaithObservanceKind.AMENDS,'gm:amends')).state
        current=pc_active_martyr_sources(restored)
        self.assertEqual(len(current),1)
        self.assertEqual(current[0].payment,action.prayer)
        self.assertEqual(current[0].activation_battlefield,before.battlefield)
        self.assertEqual(current[0].observance,restored.faith_actors[0].observance)
        self.assertNotEqual(current[0].observance,bank[0].observance)
        self.assertEqual(pc_active_martyr_sources(replace(deepcopy(restored))),current)

    def test_paid_native_activation_accepts_actual_enemy_without_touch_or_test(self):
        before,action=preparation()
        effect=prepare_pc_martyr(before,action)
        validate_pc_martyr_effect(before,action,effect)
        self.assertEqual(effect.source.payment,action.prayer)
        self.assertEqual(effect.source.activation.target_ids,('minion1',))
        self.assertEqual(effect.source.activation.duration,PrayerDuration.END_OF_BATTLE)
        self.assertIs(effect.source.activation_battlefield,before.battlefield)
        self.assertIsNone(action.source_request.touch_hand)
        self.assertIsNone(action.source_request.morr_contact)
        self.assertFalse(hasattr(effect,'test'))
        self.assertEqual(before.history,())
        self.assertEqual(pc_active_martyr_sources(before),())

    def test_exact_activation_range_includes_long_and_rejects_extreme(self):
        for distance in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG):
            with self.subTest(distance=distance):
                before,action=preparation(distance=distance)
                self.assertEqual(prepare_pc_martyr(before,action).source.activation.target_ids,('minion1',))
        before,action=preparation(distance=RangedWeaponRange.EXTREME)
        with self.assertRaisesRegex(ValueError,'Long Range'):
            prepare_pc_martyr(before,action)

    def test_component_retains_frozen_geometry_and_one_paid_source(self):
        paid=paid_source(PrayerId.MARTYR,targets=('npc',))
        effect=PcMartyrPrayerEffect(paid)
        self.assertIs(effect.source,paid)
        moved=with_actor_placement(battlefield(),'npc','d')
        with self.assertRaisesRegex(ValueError,'Long Range'):
            replace(effect,source=replace(paid,activation_battlefield=moved))
        # Current movement does not rewrite the frozen activation source.
        self.assertEqual(effect.source.activation_battlefield.spatial.placement_for('npc').zone_id,'c')

    def test_foreign_prayer_disabled_payment_unknown_target_and_cache_are_rejected(self):
        paid=paid_source(PrayerId.MARTYR,targets=('npc',))
        with self.assertRaises(ValueError):PcMartyrPrayerEffect(paid_source(PrayerId.WATERWALK))
        with self.assertRaises(ValueError):PcMartyrPrayerEffect(breached(paid))
        with self.assertRaises(ValueError):PcMartyrPrayerEffect(paid_source(PrayerId.MARTYR,targets=('unknown',)))
        forged=deepcopy(paid)
        object.__setattr__(forged.payment,'prayers',())
        with self.assertRaises(ValueError):PcMartyrPrayerEffect(forged)
        before,action=preparation(target='absent')
        with self.assertRaises(ValueError):prepare_pc_martyr(before,action)

    def test_payment_cannot_borrow_a_different_real_before_or_target(self):
        before,action=preparation()
        other,_=preparation(distance=RangedWeaponRange.LONG)
        with self.assertRaisesRegex(ValueError,'before frame'):
            prepare_pc_martyr(other,action)
        effect=prepare_pc_martyr(before,action)
        before_self,action_self=preparation(target='pc')
        own=prepare_pc_martyr(before_self,action_self)
        with self.assertRaises(ValueError):validate_pc_martyr_effect(before,action,own)
        with self.assertRaises(TypeError):validate_pc_martyr_effect(before,action,object())
        self.assertEqual(effect.source.activation.actor_id,'pc')
