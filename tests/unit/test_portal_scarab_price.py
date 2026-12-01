"""Literal Portal price credit; no prepared snapshot is a native combat journal."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_portal_give_ground_price import price
from tests.unit.test_weapon_magic_lifecycle import inventory,character_wound
from tests.unit.test_k1_wound_lifecycle_resolution import completion_request,near_miss_request
from towr.domain.pc_magic_weapon_models import scarab_portal_price_charge
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.domain.weapon_use_models import build_weapon_use
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


class PortalScarabPriceTests(TestCase):
    def setUp(self):
        self.inventory=inventory(WeaponKind.SCARAB_KNIFE,charges=2)
        self.use=build_weapon_use('actor',self.inventory,self.inventory.active_item_id)

    def test_profile_price_credits_the_used_item_at_its_current_location(self):
        dropped=self.inventory.with_item(replace(self.inventory.items[0],
            location=WeaponItemLocation.DROPPED,grip=None))
        transition=scarab_portal_price_charge(self.use,dropped,price())
        self.assertEqual(transition.after_inventory.items[0].charges,3)
        self.assertIs(transition.after_inventory.items[0].location,WeaponItemLocation.DROPPED)
        self.assertEqual(transition.after_inventory.items[1],dropped.items[1])
        with self.assertRaises(ValueError):
            scarab_portal_price_charge(self.use,dropped,price(),character_wound())

    def test_character_price_waits_for_matching_acceptance_and_near_miss_credits_zero(self):
        actual=price(character=True)
        self.assertIsNone(scarab_portal_price_charge(self.use,self.inventory,actual))
        pending=actual.result.pending_character_wound
        for cancel,expected in ((False,3),(True,2)):
            with self.subTest(cancel=cancel):
                completion=complete_character_wound_lifecycle(completion_request(pending,
                    near_miss=near_miss_request(pending.source_request.wound.id) if cancel else None))
                transition=scarab_portal_price_charge(self.use,self.inventory,actual,completion)
                self.assertEqual(transition.after_inventory.items[0].charges,expected)
        with self.assertRaises(ValueError):
            scarab_portal_price_charge(self.use,self.inventory,actual,character_wound())

