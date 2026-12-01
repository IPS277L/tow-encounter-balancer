"""Hammer fire needs real NPC Hazard skills before a scene can run."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description,profile_priest_scene
from tests.integration.test_pc_initial_morr_prayer import source
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_melee_models import PcMeleeWeapon
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.talent_models import DeityId
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation


class HammerFireSceneSourceTests(TestCase):
    def test_actual_pc_hammer_prayer_requires_supplied_npc_endurance(self):
        valid=description(PrayerId.HAMMER_OF_SIGMAR)
        creature=replace(valid.enemies[0].definition.generated_components,endurance=None)
        with self.assertRaisesRegex(ValueError,'actual NPC Endurance'):
            replace(valid,enemies=(creature.participant('minion1'),))
        self.assertEqual(prepare_pc_melee_state(valid).enemy('minion1').definition.generated_components.endurance,4)

    def test_favour_only_or_no_hammer_does_not_require_an_unusable_fire_path(self):
        favour=source(held=True,rank=1,deity=DeityId.SIGMAR)
        member=replace(favour.party[0],pc=replace(favour.party[0].pc,weapon=PcMeleeWeapon.WARHAMMER))
        self.assertIsNone(prepare_pc_melee_state(replace(favour,party=(member,))).enemy('minion1').definition.generated_components.endurance)
        beacon=description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE)
        self.assertIsNone(prepare_pc_melee_state(beacon).enemy('minion1').definition.generated_components.endurance)

    def test_allied_npc_hammer_priest_requires_the_same_actual_enemy_skill(self):
        ordinary=profile_priest_scene(deity=DeityId.SIGMAR)
        ally=ordinary.npc_allies[0]
        hammer=WeaponItemSource('hammer',WeaponKind.WARHAMMER,WeaponItemLocation.CARRIED,None)
        priest=replace(ally.definition.generated_components,weapons=(hammer,))
        with self.assertRaisesRegex(ValueError,'actual NPC Endurance'):
            replace(ordinary,npc_allies=(priest.participant('ally',side=ally.state.side),))
