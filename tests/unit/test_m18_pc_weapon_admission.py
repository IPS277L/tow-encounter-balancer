"""New weapons keep the same single-weapon source and generation boundary."""
from copy import deepcopy
from dataclasses import replace
from enum import Enum
from fractions import Fraction
import json
from pathlib import Path
from random import Random
import unittest

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_weapon_scenarios import varied_weapon_source
from towr.application.pc_melee_balance_models import (
    PcMeleeBalanceRequest,PcMeleeCompositionGroup,project_pc_melee_candidate,
)
from towr.balance.ranged_assessment_models import ObjectiveRateWindow
from towr.domain.pc_melee_models import PcMeleeWeapon, PcWeaponHand, PcTwoHandedGrip, PC_EXECUTABLE_WEAPONS
from towr.domain.weapon_catalog import NPC_ONLY_WEAPON_KINDS
from towr.domain.pc_weapon_models import pc_weapon_requires_two_hands,pc_weapon_supports_variable_grip
from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest


def weapon_sources():
    """Keep the original authored grip cases and supply all newer full sources."""
    source=make_pc_melee_scenario()
    from tests.support.magic_weapon_battles import magic_battle
    from tests.integration.test_throwing_weapon_execution import battle
    from towr.domain.pc_melee_models import PC_THROWING_WEAPONS, PcRepeaterBonusPolicy
    from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
    for weapon in PC_EXECUTABLE_WEAPONS:
        if weapon in (*MAGIC_WEAPON_KINDS,PcMeleeWeapon.OGRE_PISTOL):
            yield magic_battle(weapon.value,distance='short' if weapon is PcMeleeWeapon.DRAGON_BOW else 'close'),weapon
        elif weapon in (PcMeleeWeapon.UNARMED,PcMeleeWeapon.KNUCKLEDUSTERS):
            raw=json.loads(Path('docs/examples/dynamic/brawn.request.json').read_text(encoding='utf-8'))
            if weapon is PcMeleeWeapon.KNUCKLEDUSTERS:
                raw['party'][0]['equipment']['weapons']=[dict(id='knuckles',weapon=weapon.value,location='right_hand')]
            command=parse_dynamic_encounter_request(json.dumps(raw))
            yield command.request.scenario((command.request.space.sample(Random(1)),),'full:brawn'),weapon
        elif weapon is PcMeleeWeapon.WEIGHTED_NET:
            from tests.unit.test_pc_weighted_net import source as weighted_net_source
            yield weighted_net_source(),weapon
        elif weapon in PC_THROWING_WEAPONS:
            yield battle(weapon.value,rounds=1),weapon
        elif weapon is PcMeleeWeapon.HOCHLAND_LONG_RIFLE:
            from tests.support.pc_hochland_scenarios import make_pc_hochland_scenario
            yield make_pc_hochland_scenario(),weapon
        elif weapon is PcMeleeWeapon.BLUNDERBUSS:
            from tests.support.pc_blunderbuss_scenarios import make_pc_blunderbuss_scenario
            yield make_pc_blunderbuss_scenario(),weapon
        elif weapon is PcMeleeWeapon.SLING:
            from tests.support.pc_sling_scenarios import make_pc_sling_scenario
            yield make_pc_sling_scenario(),weapon
        elif weapon.value in ('handgun','repeater_handgun'):
            from tests.support.pc_handgun_scenarios import make_pc_handgun_scenario
            mode=PcRepeaterBonusPolicy.WHEN_AVAILABLE if weapon is PcMeleeWeapon.REPEATER_HANDGUN else None
            yield make_pc_handgun_scenario(weapon=weapon,repeater_bonus_policy=mode),weapon
        elif weapon.value in ('crossbow','repeater_crossbow'):
            from tests.support.pc_crossbow_scenarios import make_pc_crossbow_scenario
            mode=PcRepeaterBonusPolicy.WHEN_AVAILABLE if weapon is PcMeleeWeapon.REPEATER_CROSSBOW else None
            yield make_pc_crossbow_scenario(weapon=weapon,repeater_bonus_policy=mode),weapon
        elif weapon.value in ('shortbow','warbow','longbow'):
            from tests.support.pc_bow_scenarios import make_pc_bow_scenario
            yield make_pc_bow_scenario(weapon=weapon),weapon
        elif weapon.value in ('pistol','repeater_handbow','repeater_pistol'):
            from tests.support.pc_ranged_scenarios import make_pc_ranged_scenario
            yield make_pc_ranged_scenario(weapon=weapon,**({'repeater_bonus_policy':None} if weapon is PcMeleeWeapon.PISTOL else {})),weapon
        else:
            grips = ((PcWeaponHand.LEFT,PcWeaponHand.RIGHT,PcTwoHandedGrip.BOTH)
                if pc_weapon_supports_variable_grip(weapon) else
                (PcTwoHandedGrip.BOTH,) if pc_weapon_requires_two_hands(weapon) else
                (PcWeaponHand.LEFT,PcWeaponHand.RIGHT))
            for grip in grips:
                member=replace(source.party[0],pc=replace(source.party[0].pc,weapon=weapon),initial_weapon_hand=grip)
                yield replace(source,party=(member,)),weapon


class PcWeaponAdmissionTests(unittest.TestCase):
    def test_current_typed_weapons_share_single_weapon_input_with_correlated_grip(self):
        self.assertEqual(len(PC_EXECUTABLE_WEAPONS),50)
        self.assertEqual(set(PC_EXECUTABLE_WEAPONS),set(PcMeleeWeapon)-NPC_ONLY_WEAPON_KINDS)
        seen=set()
        for source,weapon in weapon_sources():
            with self.subTest(weapon=weapon,grip=source.party[0].initial_weapon_hand):
                request=PcMeleeSimulationRequest(source,42,1)
                member=request.scenario.party[0]
                self.assertIs(member.pc.weapon,weapon)
                grip=member.initial_weapon_hand
                if weapon is PcMeleeWeapon.UNARMED:
                    self.assertIsNone(grip)
                    self.assertEqual(member.combat_equipment,())
                elif pc_weapon_requires_two_hands(weapon):
                    self.assertIs(grip,PcTwoHandedGrip.BOTH)
                elif pc_weapon_supports_variable_grip(weapon):
                    self.assertIn(type(grip),(PcWeaponHand,PcTwoHandedGrip))
                else:
                    self.assertIs(type(grip),PcWeaponHand)
                seen.add(weapon)
        self.assertEqual(seen,set(PC_EXECUTABLE_WEAPONS))

    def test_catalogue_entries_without_required_sources_are_refused_before_trial(self):
        source=make_pc_melee_scenario()
        from towr.domain.pc_melee_models import PC_RANGED_WEAPONS,PC_THROWING_WEAPONS
        missing_sources=(*PC_RANGED_WEAPONS,*PC_THROWING_WEAPONS,PcMeleeWeapon.UNARMED,
            PcMeleeWeapon.KNUCKLEDUSTERS,PcMeleeWeapon.GROTARGGS_HAMMER,*NPC_ONLY_WEAPON_KINDS)
        for weapon in missing_sources:
            with self.subTest(weapon=weapon):
                with self.assertRaises((TypeError,ValueError)):
                    replace(source.party[0].pc,weapon=weapon)
                forged=deepcopy(source)
                object.__setattr__(forged.party[0].pc,'weapon',weapon)
                with self.assertRaises((TypeError,ValueError)):
                    PcMeleeSimulationRequest(forged,42,1)

    def test_book_npc_weapons_are_not_pc_carried_equipment(self):
        from towr.domain.pc_combat_equipment_models import PcWeaponItem, PcItemLocation
        from towr.domain.pc_melee_models import PcBackupWeaponPolicy
        member=make_pc_melee_scenario().party[0]
        primary=PcWeaponItem('primary',member.pc.weapon,PcItemLocation.HELD,member.initial_weapon_hand)
        for weapon in NPC_ONLY_WEAPON_KINDS:
            with self.subTest(weapon=weapon),self.assertRaises(ValueError):
                replace(member,combat_equipment=(primary,
                    PcWeaponItem('npc-only',weapon,PcItemLocation.CARRIED,None)))
            with self.subTest(backup=weapon),self.assertRaises(ValueError):
                PcBackupWeaponPolicy(weapon,PcWeaponHand.RIGHT)

    def test_cached_weapon_enum_alias_and_raw_strings_are_refused_before_trial(self):
        source=varied_weapon_source()
        alias=Enum('ForeignWeapon',{'AXE':'axe'},type=str).AXE
        for value in ('axe',alias,None,True):
            with self.assertRaises(TypeError):
                replace(source.party[0].pc,weapon=value)
        forged=deepcopy(source)
        object.__setattr__(forged.party[0].pc,'weapon',alias)
        self.assertEqual(forged,source)
        with self.assertRaises(TypeError):
            PcMeleeSimulationRequest(forged,42,1)

    def test_generation_fixes_each_weapon_with_fate_and_support_policy(self):
        source=varied_weapon_source()
        request=PcMeleeBalanceRequest(source,(
            PcMeleeCompositionGroup('minions',('minion1',),0,1),
            PcMeleeCompositionGroup('brutes',('brute1',),1,1)),source.facts,42,1,2,2,
            ObjectiveRateWindow(Fraction(0),Fraction(1,2),Fraction(1)),2)
        candidate=project_pc_melee_candidate(request,(0,1)).scenario
        self.assertEqual(candidate.enemy_activation_order,('brute1',))
        for actual,original in zip(candidate.party,source.party,strict=True):
            self.assertEqual(actual.pc,original.pc)
            self.assertEqual(actual.fate,original.fate)
            self.assertEqual(actual.policy,original.policy)
            self.assertEqual(actual.ally_recover_policy,original.ally_recover_policy)


if __name__=='__main__':
    unittest.main()
