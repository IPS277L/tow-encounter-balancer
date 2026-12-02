"""C39 Profile item projection from real initial generated sources.

These tests isolate the physical calculation with explicit usable hands.
Only initial native frames and narrow read-only proposed views are used;
the actual paid return and its history belong to native integration tests.
"""
from dataclasses import replace
from unittest import TestCase

from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from towr.domain.armour_models import ArmourLoadout,BodyArmour,ShieldKind
from towr.domain.condition_models import Condition
from towr.domain.generated_npc_models import GeneratedNpc,GeneratedRangedFacts,GeneratedWeapon
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_miracle_equipment_models import _project_profile_equipment
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
from towr.domain.pc_npc_shield_models import NpcShieldLocation
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import (
    WeaponGrip as G,WeaponItemLocation as L,WeaponItemSource,
)


def generated(*,shield=False,loaded=True):
    return GeneratedNpc(3,3,3,3,4,4,
        initial_generated_weapons(GeneratedWeapon.PISTOL,initially_loaded=loaded),
        ArmourLoadout(shield=ShieldKind.SHIELD if shield else None),defence=4,
        ranged=GeneratedRangedFacts(3,4,True,True,True),initiative=3,dexterity=4)


def initial(component):
    source=replace(make_pc_melee_scenario(),enemies=(component.participant('minion1'),),
        npc_ranged_policies=(pc_npc_ranged_policy_for_generated(component,'minion1'),))
    return initial_pc_melee_state(source)


def project(state,hands):
    before=state.enemy('minion1')
    equipment=_project_profile_equipment(state,'minion1',before.state.injury,hands)
    return equipment,MorrPhysicalView(state,equipment.state_updates).enemy('minion1')


class ReturnedProfileEquipmentTests(TestCase):
    def assert_same_unit_source_and_resources(self,before,after):
        old=before.state.weapon_inventory.items[0]
        current=after.state.weapon_inventory.items[0]
        self.assertIs(current.source,old.source)
        self.assertEqual(current.reload,old.reload)
        self.assertIs(type(current.reload),type(old.reload))
        self.assertEqual(current.charges,old.charges)
        self.assertEqual(replace(current,location=old.location,grip=old.grip),old)

    def test_left_usable_hand_keeps_pistol_and_drops_only_actual_right_shield(self):
        state=initial(generated(shield=True))
        before=state.enemy('minion1')
        equipment,after=project(state,(G.LEFT,))
        self.assert_same_unit_source_and_resources(before,after)
        self.assertIs(after.state.weapon_inventory.items[0].location,L.HELD)
        self.assertEqual(equipment.weapon_drops,())
        self.assertEqual(equipment.tool_drops,())
        shield=equipment.state_updates['npc_shields'][0]
        self.assertEqual(shield.item_id,state.npc_shields[0].item_id)
        self.assertIs(shield.location,NpcShieldLocation.DROPPED)
        self.assertEqual(shield.ground.zone_id,state.source.facts.zone_id)
        self.assertFalse(after.state.holds_shield)
        self.assertTrue(after.state.wields_weapon)
        self.assertEqual(after.state.current_resilience.total,before.state.current_resilience.total-1)
        self.assertEqual(equipment.member_updates,{})
        self.assertIs(state.enemy('minion1'),before)
        self.assertIs(state.npc_shields[0].location,NpcShieldLocation.HELD)

    def test_right_usable_hand_drops_pistol_with_real_ground_and_keeps_shield(self):
        state=initial(generated(shield=True))
        before=state.enemy('minion1')
        equipment,after=project(state,(G.RIGHT,))
        self.assert_same_unit_source_and_resources(before,after)
        self.assertIs(after.state.weapon_inventory.items[0].location,L.DROPPED)
        self.assertEqual(len(equipment.weapon_drops),1)
        ground=equipment.weapon_drops[0]
        self.assertEqual((ground.owner_id,ground.weapon_id),('minion1',before.state.weapon_inventory.items[0].id))
        self.assertEqual(ground.available_attack_ids,before.state.available_attack_ids)
        self.assertEqual(ground.ground.zone_id,state.source.facts.zone_id)
        self.assertEqual(equipment.state_updates['briarroot_dropped_weapons'],(ground,))
        self.assertNotIn('npc_shields',equipment.state_updates)
        self.assertTrue(after.state.holds_shield)
        self.assertFalse(after.state.wields_weapon)
        self.assertEqual(after.state.current_resilience,before.state.current_resilience)
        self.assertTrue(set(after.state.available_attack_ids)<set(before.state.available_attack_ids))

    def test_no_usable_hands_drop_both_items_without_loading_an_unloaded_pistol(self):
        state=initial(generated(shield=True,loaded=False))
        before=state.enemy('minion1')
        equipment,after=project(state,())
        self.assert_same_unit_source_and_resources(before,after)
        self.assertIs(after.state.weapon_inventory.items[0].location,L.DROPPED)
        self.assertEqual(len(equipment.weapon_drops),1)
        self.assertIs(equipment.state_updates['npc_shields'][0].location,NpcShieldLocation.DROPPED)
        self.assertIsNone(after.state.weapon_inventory.shield_hand)
        self.assertFalse(after.state.wields_weapon)
        self.assertFalse(after.state.holds_shield)
        self.assertEqual(after.state.current_resilience.total,before.state.current_resilience.total-1)
        self.assertEqual(after.state.injury,before.state.injury)
        self.assertEqual(state.history,())

    def test_unusable_tool_hand_drops_its_actual_source_to_ground_without_affecting_pistol(self):
        tool=ToolItemSource('flute',ToolKind.MUSICIANS_GEAR,1,L.HELD,G.RIGHT,'Flute')
        state=initial(replace(generated(),tools=(tool,)))
        before=state.enemy('minion1')
        equipment,after=project(state,(G.LEFT,))
        self.assertEqual(len(equipment.tool_drops),1)
        receipt=equipment.tool_drops[0]
        self.assertEqual(receipt.before,before.state.tool_inventory)
        self.assertEqual(receipt.after,after.state.tool_inventory)
        old=before.state.tool_inventory.items[0]
        dropped=after.state.tool_inventory.items[0]
        self.assertEqual(dropped.id,old.id)
        self.assertIs(dropped.source,old.source)
        self.assertIs(dropped.location,L.DROPPED)
        self.assertIsNone(dropped.grip)
        self.assertEqual(dropped.dropped_zone_id,state.source.facts.zone_id)
        self.assertEqual(after.state.weapon_inventory,before.state.weapon_inventory)
        self.assertEqual(equipment.weapon_drops,())
        self.assertEqual(after.state.injury,before.state.injury)
        self.assertEqual(after.state.current_resilience,before.state.current_resilience)

    def test_lost_held_weapon_removes_only_actual_carrying_burden_and_keeps_reserve(self):
        component=generated()
        reserve=WeaponItemSource('reserve',WeaponKind.DAGGER,L.CARRIED,None)
        state=initial(replace(component,strength=1,weapons=(*component.weapons,reserve)))
        before=state.enemy('minion1')
        self.assertTrue(before.state.injury.conditions.has(Condition.BURDENED))
        equipment,after=project(state,(G.RIGHT,))
        self.assertFalse(after.state.injury.conditions.has(Condition.BURDENED))
        self.assertEqual(after.state.injury.wounds,before.state.injury.wounds)
        self.assertEqual(after.state.weapon_inventory.items[1],before.state.weapon_inventory.items[1])
        self.assertIs(after.state.weapon_inventory.items[1].location,L.CARRIED)
        self.assertEqual(len(equipment.weapon_drops),1)
        self.assert_same_unit_source_and_resources(before,after)

    def test_independent_armour_burden_survives_the_same_carrying_reduction(self):
        component=generated()
        reserve=WeaponItemSource('reserve',WeaponKind.DAGGER,L.CARRIED,None)
        armour=ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY)
        state=initial(replace(component,strength=1,weapons=(*component.weapons,reserve),armour=armour))
        before=state.enemy('minion1')
        equipment,after=project(state,(G.RIGHT,))
        self.assertTrue(before.state.injury.conditions.has(Condition.BURDENED))
        self.assertTrue(after.state.injury.conditions.has(Condition.BURDENED))
        self.assertEqual(after.state.weapon_inventory.items[1],before.state.weapon_inventory.items[1])
        self.assertEqual(after.state.current_resilience,before.state.current_resilience)
        self.assertEqual(after.definition,before.definition)
        self.assertEqual(len(equipment.weapon_drops),1)
        self.assert_same_unit_source_and_resources(before,after)
