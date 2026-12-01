"""Prepared forecasts use the same physical enchantments and Faith as attacks."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_pc_initial_morr_prayer import allied_source
from tests.unit.test_pc_prayer_action import description
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_pc_faith_favour import prepared as morr
from towr.domain.armour_models import ArmourLoadout, BodyArmour
from towr.domain.attack_models import ResilienceProfile, effective_damage_modifiers, effective_ignores_armour
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import MORR_DAMAGE_RULE_ID
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
from towr.domain.pc_bash_weapon_models import select_bash_weapon
from towr.domain.pc_combat_equipment_models import PcWeaponItem, PcItemLocation
from towr.domain.pc_faith_favour_models import pc_faith_weapon_impact
from towr.domain.pc_melee_models import PcMeleeWeapon, PcWeaponHand
from towr.domain.pc_melee_result_models import prepare_pc_melee_state, PcMeleeStep
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof, pc_prayer_enchanted_item_ids
from towr.domain.pc_ranged_advice import pc_attack_value
from towr.domain.talent_models import DeityId
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_impact_preparation import prepare_weapon_impact
from towr.domain.weapon_inventory_models import WeaponItemSource, WeaponItemLocation, WeaponGrip


def blessed(prayer=PrayerId.WINTERS_BITE, *, npc=False):
    scene=allied_source() if npc else description(prayer)
    enemy=scene.enemies[0].definition.generated_components
    enemy=replace(enemy,armour=ArmourLoadout((BodyArmour.METEORIC_IRON,),BodyArmour.METEORIC_IRON))
    scene=replace(scene,enemies=(enemy.participant('minion1'),))
    if npc:
        priest=scene.npc_allies[0].definition.generated_components
        priest=replace(priest,talents=faith_talents(3,deity=DeityId.ULRIC),reason=4,willpower=4,endurance=4,
            weapons=(WeaponItemSource('sword',WeaponKind.SWORD,WeaponItemLocation.HELD,WeaponGrip.LEFT),
                WeaponItemSource('axe',WeaponKind.AXE,WeaponItemLocation.HELD,WeaponGrip.RIGHT)))
        scene=replace(scene,npc_allies=(priest.participant('ally',side=scene.npc_allies[0].state.side),))
        actor='ally'
    else:
        actor='pc'
        if prayer is PrayerId.WINTERS_BITE:
            pc=scene.party[0]
            pc=replace(pc,pc=replace(pc.pc,weapon=PcMeleeWeapon.SWORD),initial_weapon_hand=PcWeaponHand.LEFT,
                combat_equipment=(PcWeaponItem('sword',PcMeleeWeapon.SWORD,PcItemLocation.HELD,PcWeaponHand.LEFT),
                    PcWeaponItem('axe',PcMeleeWeapon.AXE,PcItemLocation.HELD,PcWeaponHand.RIGHT)))
            scene=replace(scene,party=(pc,))
    before=prepare_pc_melee_state(scene)
    inventory=before.enemy(actor).state.weapon_inventory if npc else before.participant(actor).weapon_inventory
    kind=WeaponKind.AXE if prayer is PrayerId.WINTERS_BITE else WeaponKind.SWORD
    item=next(row.id for row in inventory.items if row.kind is kind)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,prayer,(item,)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    after=PcMeleeStep(before,PcPrayerEffectProof(action,FaithWeaponPrayerSource(paid,paid.activation.weapon_use))).state
    return after,actor


def capture_impacts(rows):
    def compose(state,use,target,impact):
        actual=pc_faith_weapon_impact(state,use,target,impact)
        rows.append((state,use,target,actual))
        return actual
    return patch('towr.domain.pc_faith_favour_models.pc_faith_weapon_impact',side_effect=compose)


class FaithWeaponAdviceTests(TestCase):
    def assert_same_physical_impact(self,rows,actor):
        actual=tuple((state,use,target,impact) for state,use,target,impact in rows
            if use.actor_id==actor and use.kind is WeaponKind.SWORD and len(use.item_ids)==2)
        self.assertTrue(actual,'forecast must retain the blessed offhand physical contributor')
        for state,use,target,impact in actual:
            strength=(state.source.participant(actor).pc.strength if actor in state.source.pc_activation_order
                else state.enemy(actor).definition.generated_components.strength)
            prepared=prepare_weapon_impact(use,strength,impact.resilience,
                enchanted_item_ids=pc_prayer_enchanted_item_ids(state,use))
            self.assertEqual(impact,pc_faith_weapon_impact(state,use,target,prepared.impact_spec))
            self.assertFalse(impact.magical_source)
            self.assertEqual(sum(row.amount for row in effective_damage_modifiers(impact)),2)
            self.assertTrue(all(row.magical_source for row in impact.damage_modifiers))

    def test_player_forecast_and_candidate_score_share_blessed_contributor_provenance(self):
        state,actor=blessed();before=deepcopy(state);rows=[]
        with capture_impacts(rows),patch('towr.rules.test_resolution.resolve_test',side_effect=AssertionError('advice must not roll')):
            value,target=pc_attack_value(state,actor)
        self.assertEqual(target,'minion1');self.assertGreater(value,0)
        self.assert_same_physical_impact(rows,actor)
        self.assertEqual(state,before)

    def test_npc_candidate_score_and_forecast_share_blessed_contributor_provenance(self):
        from towr.domain.pc_npc_weapon_inventory import _utility
        state,actor=blessed(npc=True);rows=[];before=deepcopy(state)
        with capture_impacts(rows),patch('towr.rules.test_resolution.resolve_test',side_effect=AssertionError('advice must not roll')):
            value=_utility(state,actor)
        self.assertGreater(value,0)
        self.assert_same_physical_impact(rows,actor)
        self.assertEqual(state,before)

    def test_bash_candidate_pressure_keeps_the_same_enchantment_sources(self):
        state,actor=blessed();rows=[]
        with capture_impacts(rows):
            selected=select_bash_weapon(state,actor,'minion1')
        self.assertIsNotNone(selected)
        self.assert_same_physical_impact(rows,actor)

    def test_prayer_ignore_is_effective_against_ward_without_blessing_the_primary(self):
        state,actor=blessed(PrayerId.SWORD_OF_JUSTICE);rows=[]
        with capture_impacts(rows):value,target=pc_attack_value(state,actor)
        actual=tuple(impact for _,use,_,impact in rows if use.actor_id==actor)
        self.assertTrue(actual)
        for impact in actual:
            self.assertFalse(impact.magical_source)
            self.assertTrue(impact.armour_ignoring_magical_source)
            self.assertTrue(effective_ignores_armour(impact))
        self.assertGreater(value,0);self.assertEqual(target,'minion1')

    def test_morr_bonus_keeps_actual_creature_classification_and_does_not_enchant(self):
        state,use=morr(FaithCreatureFact('minion1',True))
        prepared=prepare_weapon_impact(use,3,ResilienceProfile(3,3,mundane_armour_ward=True))
        actual=pc_faith_weapon_impact(state,use,'minion1',prepared.impact_spec)
        self.assertEqual(tuple(row.rule_id for row in actual.damage_modifiers),(MORR_DAMAGE_RULE_ID,))
        self.assertFalse(actual.magical_source)
        unknown,use=morr()
        with self.assertRaisesRegex(ValueError,'actual target creature fact'):
            pc_faith_weapon_impact(unknown,use,'minion1',prepared.impact_spec)
