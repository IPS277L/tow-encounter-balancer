"""A physical Prayer enchantment never changes another weapon's provenance."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from towr.domain.attack_models import ResilienceProfile,effective_damage_modifiers
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,pc_prayer_enchanted_item_ids,pc_prayer_weapon_impact
from towr.domain.weapon_use_models import build_weapon_use
from towr.domain.weapon_impact_preparation import prepare_weapon_impact


def blessed_pair():
    source=description(PrayerId.WINTERS_BITE);pc=source.party[0]
    pc=replace(pc,pc=replace(pc.pc,weapon=PcMeleeWeapon.SWORD),initial_weapon_hand=PcWeaponHand.LEFT,
        combat_equipment=(PcWeaponItem('sword',PcMeleeWeapon.SWORD,PcItemLocation.HELD,PcWeaponHand.LEFT),
            PcWeaponItem('axe',PcMeleeWeapon.AXE,PcItemLocation.HELD,PcWeaponHand.RIGHT)))
    before=prepare_pc_melee_state(replace(source,party=(pc,)))
    axe=next(row.id for row in before.participant('pc').weapon_inventory.items if row.kind is PcMeleeWeapon.AXE)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.WINTERS_BITE,(axe,)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    return PcMeleeStep(before,PcPrayerEffectProof(action,FaithWeaponPrayerSource(paid,paid.activation.weapon_use))).state


class PrayerWeaponEnchantmentTests(TestCase):
    def test_blessed_contributor_retains_its_own_trait_against_ward_without_enchanting_the_primary(self):
        state=blessed_pair();inventory=state.participant('pc').weapon_inventory
        sword=next(row.id for row in inventory.items if row.kind is PcMeleeWeapon.SWORD)
        axe=next(row.id for row in inventory.items if row.kind is PcMeleeWeapon.AXE)
        ward=ResilienceProfile(3,3,mundane_armour_ward=True)
        for primary,secondary,magical in ((sword,axe,False),(axe,sword,True)):
            with self.subTest(primary=primary):
                use=build_weapon_use('pc',inventory,primary,(secondary,))
                enchanted=pc_prayer_enchanted_item_ids(state,use)
                self.assertEqual(enchanted,(axe,))
                prepared=prepare_weapon_impact(use,3,ward,enchanted_item_ids=enchanted)
                actual=pc_prayer_weapon_impact(state,use,prepared.impact_spec)
                self.assertIs(actual.magical_source,magical)
                self.assertEqual(sum(row.amount for row in effective_damage_modifiers(actual)),2)
                self.assertTrue(all(row.magical_source for row in actual.damage_modifiers))
                self.assertEqual(tuple(row.item_id for row in prepared.damage.contributions),(axe,))

    def test_enchantment_input_requires_distinct_actual_held_contributors(self):
        state=blessed_pair();inventory=state.participant('pc').weapon_inventory
        use=build_weapon_use('pc',inventory,inventory.active_item_id)
        for ids in (['not-immutable'],('absent',),(True,),(use.primary_item_id,use.primary_item_id)):
            with self.subTest(ids=ids),self.assertRaises((TypeError,ValueError)):
                prepare_weapon_impact(use,3,ResilienceProfile(3),enchanted_item_ids=ids)
