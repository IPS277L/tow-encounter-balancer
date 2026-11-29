"""Shared finite choices retain physical sources and reject invalid members."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from towr.application.dynamic_encounter import NpcSearchSpace
from towr.application.generated_component_compatibility import (
    contains_generated_components,initial_inventory_pose,initial_weapon_grips,
)
from towr.domain.armour_models import ShieldKind
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource


class GeneratedComponentCompatibilityTests(TestCase):
    def test_shield_pose_selects_an_available_hand_without_losing_carried_item_readiness(self):
        space=NpcSearchSpace(allowed_talents=())
        glaive=WeaponItemSource('glaive',WeaponKind.GLAIVE,WeaponItemLocation.HELD,WeaponGrip.BOTH)
        sword=WeaponItemSource('sword',WeaponKind.SWORD,WeaponItemLocation.CARRIED,None)
        pistol=WeaponItemSource('pistol',WeaponKind.PISTOL,WeaponItemLocation.CARRIED,None,initially_loaded=False)
        self.assertEqual(initial_weapon_grips(space,GeneratedWeapon.GLAIVE,ShieldKind.SHIELD),())
        posed=initial_inventory_pose(space,(glaive,sword,pistol),ShieldKind.SHIELD)
        self.assertEqual(posed[0],replace(sword,initial_location=WeaponItemLocation.HELD,initial_grip=WeaponGrip.LEFT))
        self.assertEqual(posed[1],replace(glaive,initial_location=WeaponItemLocation.CARRIED,initial_grip=None))
        self.assertEqual(posed[2],pistol)
        self.assertIs(pistol.initially_loaded,False)

    def test_membership_readmits_nested_types_and_mutation_does_not_repair_an_invalid_source(self):
        space=NpcSearchSpace(weapon_count=(1,),weapon=(GeneratedWeapon.STAFF,),
            weapon_skill=(1,),armour=(None,),shield=(None,),allowed_talents=())
        member=space.sample(Random(42));original=deepcopy(member)
        bad=deepcopy(member)
        object.__setattr__(bad,'weapon_skill',True)
        self.assertEqual(bad,member)
        self.assertFalse(contains_generated_components(space,bad))
        self.assertFalse(space.contains(bad))
        rng=Random(7);before=rng.getstate()
        with self.assertRaisesRegex(ValueError,'admitted member'):
            space.mutate(bad,rng)
        self.assertEqual(rng.getstate(),before)
        self.assertEqual(member,original)

    def test_sample_mutation_and_numeric_resampling_share_the_same_finite_membership(self):
        space=NpcSearchSpace(weapon=(GeneratedWeapon.STAFF,GeneratedWeapon.SWORD,GeneratedWeapon.PISTOL),
            weapon_count=(1,2),armour=(None,),shield=(None,ShieldKind.SHIELD),allowed_talents=())
        rng=Random(42)
        for _ in range(3):
            member=space.sample(rng)
            self.assertTrue(contains_generated_components(space,member))
            mutated=space.mutate(member,rng)
            self.assertTrue(contains_generated_components(space,mutated))
            sampled=space.resample_numeric((mutated,),rng,bias=.5).composition[0]
            self.assertTrue(contains_generated_components(space,sampled))
            self.assertEqual(sampled.weapons,mutated.weapons)
            self.assertEqual(sampled.armour,mutated.armour)
