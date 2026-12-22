"""Actual custody loss for stowed weapons and tools (GM1.1 VII103)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_miner_thief_native import thief_battle
from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_prebattle_people_native import people_scene
from tests.support.magic_weapon_battles import run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.pc_combat_equipment_models import PcWeaponItem
from towr.domain.pc_melee_models import PcMeleeWeapon
from towr.domain.pc_prebattle_people_models import PcPrebattlePickpocket,PcPrebattlePeopleProof
from towr.domain.pc_thieving_blighter_models import (PcThievableItem,PcThievablePhysicalItem,
    ThievableItemKind,ThievablePhysicalKind,PcThievingBlighterTheftProof,thievable_item_owner)
from towr.domain.pc_weapon_inventory import pc_weapon_inventory_view
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind,tool_item_id
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponItemSource,weapon_unit_id
from towr.engine.pc_melee_runner import complete_pc_melee_step


def physical(item_id,owner,kind,unit):
    return PcThievableItem(item_id,owner,ThievableItemKind.TRAPPING,'gm:physical-item',
        PcThievablePhysicalItem(kind,unit))


class PhysicalTheftTests(PcPreparedAssertions, TestCase):
    def test_paid_move_quietly_steals_actual_carried_pc_magic_weapon(self):
        source=thief_battle()
        member=source.party[0]
        spare=PcWeaponItem('spare',PcMeleeWeapon.SCARAB_KNIFE,WeaponItemLocation.CARRIED,None,initial_charges=3)
        member=replace(member,combat_equipment=(*member.combat_equipment,spare))
        identifier=weapon_unit_id('pc','spare',0)
        item=physical('coins','pc',ThievablePhysicalKind.WEAPON,identifier)
        source=replace(source,party=(member,),battlefield=replace(source.battlefield,thievable_items=(item,)))
        result=run_native(self,source,Constant(2))
        theft,=(step for step in result.steps if type(step.proof) is PcThievingBlighterTheftProof)
        before=theft.source.participant('pc').weapon_inventory.item(identifier)
        after=theft.state.enemy(source.enemy_activation_order[0]).state.weapon_inventory.item(identifier)
        self.assertEqual(after,replace(before,location=WeaponItemLocation.CARRIED))
        self.assertEqual(after.charges,3)
        self.assertEqual(theft.proof.physical_receipt.recipient_after.item(identifier),after)
        self.assertEqual(thievable_item_owner(theft.state,item.id),source.enemy_activation_order[0])
        self.assertIsNone(pc_weapon_inventory_view(theft.state,'pc',identifier,future_turn=True))
        self.assertTrue(theft.source.participant('pc').injury.conditions.has(Condition.BURDENED))
        self.assertFalse(theft.state.participant('pc').injury.conditions.has(Condition.BURDENED))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(theft.source,replace(theft.proof,physical_receipt=None))
        member=theft.state.participant('pc')
        returned=replace(member,weapon_inventory=replace(member.weapon_inventory,items=(*member.weapon_inventory.items,before)))
        with self.assertRaises(ValueError):
            replace(theft.state,party=(returned,))
        self.assert_same(source,factory=lambda _:Constant(2))

    def test_prebattle_pickpocket_can_steal_npc_weapon_and_tool(self):
        source=people_scene('streetwise')
        owner=source.enemy_activation_order[0]
        npc=source.enemies[0].definition.generated_components
        spare=WeaponItemSource('spare',WeaponKind.DAGGER,WeaponItemLocation.CARRIED,None)
        kit=ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None)
        npc=replace(npc,weapons=(*npc.weapons,spare),tools=(kit,))
        weapon=physical('weapon',owner,ThievablePhysicalKind.WEAPON,weapon_unit_id(owner,'spare',0))
        tool=physical('tool',owner,ThievablePhysicalKind.TOOL,tool_item_id(owner,'kit'))
        scene=replace(source.battlefield,thievable_items=(weapon,tool),prebattle_pickpockets=(
            PcPrebattlePickpocket('first','pc',owner,weapon.id,'gm:pick-weapon'),
            PcPrebattlePickpocket('second','pc',owner,tool.id,'gm:pick-tool')))
        source=replace(source,enemies=(npc.participant(owner),),battlefield=scene)
        result=run_native(self,source,Constant(2))
        first,second=(step for step in result.steps if type(step.proof) is PcPrebattlePeopleProof)
        self.assertTrue(first.proof.successful and second.proof.successful)
        self.assertEqual(first.state.participant('pc').weapon_inventory.item(weapon.physical.unit_id).location,WeaponItemLocation.CARRIED)
        self.assertNotIn(weapon.physical.unit_id,{unit.id for unit in first.state.enemy(owner).state.weapon_inventory.items})
        self.assertEqual(second.state.participant('pc').tool_inventory.item(tool.physical.unit_id).location,WeaponItemLocation.CARRIED)
        self.assertNotIn(tool.physical.unit_id,{unit.id for unit in second.state.enemy(owner).state.tool_inventory.items})
        self.assertEqual(thievable_item_owner(result.state,weapon.id),'pc')
        self.assertEqual(thievable_item_owner(result.state,tool.id),'pc')
        self.assert_same(source,factory=lambda _:Constant(2))

    def test_incapacitated_thief_drops_and_original_owner_picks_up(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.iron_gut_models import IngestionKind
        from towr.domain.pc_thieving_blighter_models import PcStolenItemDropProof,PcStolenItemPickupProof
        source=people_scene('streetwise','streetwise',rounds=2)
        thief,other=source.enemy_activation_order
        member=source.party[0]
        spare=PcWeaponItem('spare',PcMeleeWeapon.SCARAB_KNIFE,WeaponItemLocation.CARRIED,None,initial_charges=3)
        member=replace(member,combat_equipment=(*member.combat_equipment,spare),
            pc=replace(member.pc,initiative=1,awareness=1))
        npc=source.enemy(thief).definition.generated_components
        npc=replace(npc,initiative=5,dexterity=5)
        identifier=weapon_unit_id('pc','spare',0)
        item=physical('loot','pc',ThievablePhysicalKind.WEAPON,identifier)
        scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift',thief,'pc',item.id,'gm:pick'),),
            toxin_exposures=(exposure('collapse',target=thief,anchor_actor_id='pc',kind=IngestionKind.OTHER_POISON,
                failure_conditions=(Condition.DEFENCELESS,),rating=20),))
        source=replace(source,party=(member,),enemies=(npc.participant(thief),source.enemy(other)),battlefield=scene)
        class Dice:
            def __init__(self):self.calls=0
            def randint(self,low,high):
                self.calls+=1
                return 1 if self.calls<=5 else 10
        result=run_native(self,source,Dice())
        theft,=tuple(step for step in result.steps if type(step.proof) is PcPrebattlePeopleProof)
        self.assertTrue(theft.proof.successful,theft.proof.opposed_result)
        self.assertTrue(any(type(step.proof) is PcStolenItemDropProof for step in result.steps),
            tuple(type(step.proof).__name__ for step in result.steps))
        drop,=tuple(step for step in result.steps if type(step.proof) is PcStolenItemDropProof)
        pickup,=tuple(step for step in result.steps if type(step.proof) is PcStolenItemPickupProof)
        self.assertEqual(drop.proof.after.item(identifier).location,WeaponItemLocation.DROPPED)
        self.assertEqual(drop.proof.ground.ground.zone_id,drop.source.battlefield.spatial.placement_for(thief).zone_id)
        self.assertEqual(pickup.proof.receipt.recipient_after.item(identifier).charges,3)
        self.assertEqual(thievable_item_owner(pickup.state,item.id),'pc')
        self.assertIsNotNone(pickup.proof.result)
        self.assertFalse(any(row.weapon_id==identifier for row in pickup.state.briarroot_dropped_weapons))
        self.assert_same(source,factory=lambda _:Dice())

    def test_fleeing_thief_keeps_stolen_carried_weapon(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.npc_support_models import NpcSupportSource
        from towr.domain.pc_thieving_blighter_models import PcStolenItemDropProof
        from towr.domain.pc_melee_result_models import PcMinionStaggerDefeatProof
        source=magic_battle('sword',players=2,rounds=1,pc_ws=6,pc_strength=1,npc_ws=1,npc_toughness=20)
        actor=source.enemy_activation_order[0]
        member=source.party[0]
        spare=PcWeaponItem('spare',PcMeleeWeapon.DAGGER,WeaponItemLocation.CARRIED,None)
        member=replace(member,combat_equipment=(*member.combat_equipment,spare),
            pc=replace(member.pc,initiative=1,awareness=1))
        npc=replace(source.enemy(actor).definition.generated_components,initiative=5,dexterity=5,
            support=NpcSupportSource('gm:goblin-warrior',goblin=True,dirty_coward=True))
        identifier=weapon_unit_id('pc','spare',0)
        item=physical('loot','pc',ThievablePhysicalKind.WEAPON,identifier)
        scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift',actor,'pc',item.id,'gm:pick'),))
        source=replace(source,party=(member,*source.party[1:]),enemies=(npc.participant(actor),),battlefield=scene)
        result=run_native(self,source,Constant(1))
        self.assertTrue(any(type(step.proof) is PcMinionStaggerDefeatProof for step in result.steps))
        self.assertFalse(any(type(step.proof) is PcStolenItemDropProof for step in result.steps))
        self.assertEqual(thievable_item_owner(result.state,item.id),actor)
        self.assertEqual(result.state.enemy(actor).state.weapon_inventory.item(identifier).location,WeaponItemLocation.CARRIED)

    def test_material_identity_follows_actual_stolen_weapon(self):
        from tests.integration.test_distract_native import first_step
        from towr.domain.pc_rust_models import PcRustObject,RustObjectKind,_current_zones
        from towr.domain.pc_thieving_blighter_models import physical_weapon_custodian
        source=people_scene('streetwise')
        owner=source.enemy_activation_order[0]
        npc=source.enemy(owner).definition.generated_components
        npc=replace(npc,weapons=(*npc.weapons,WeaponItemSource('spare',WeaponKind.DAGGER,WeaponItemLocation.CARRIED,None)))
        unit_id=weapon_unit_id(owner,'spare',0)
        loot=physical('loot',owner,ThievablePhysicalKind.WEAPON,unit_id)
        rust=PcRustObject('rust:blade',RustObjectKind.WEAPON,'gm:rust',owner_id=owner,weapon_source_id='spare')
        scene=replace(source.battlefield,thievable_items=(loot,),rust_objects=(rust,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift','pc',owner,loot.id,'gm:pick'),))
        source=replace(source,enemies=(npc.participant(owner),),battlefield=scene)
        step=first_step(source,PcPrebattlePeopleProof,rng=Constant(2))
        self.assertTrue(step.proof.successful)
        self.assertEqual(physical_weapon_custodian(step.state,owner,unit_id),'pc')
        self.assertEqual(_current_zones(step.state,rust),(step.state.battlefield.spatial.placement_for('pc').zone_id,))
        from towr.domain.pc_smash_models import PcSmashObject,PcSmashThreshold,PcSmashDamage,_current_holder
        target=PcSmashObject('smash:blade',owner,True,'gm:touch',(PcSmashThreshold(1,PcSmashDamage.DESTROYED),),
            mundane_confirmed=True,size_or_part_confirmed=True,owner_id=owner,weapon_source_id='spare')
        self.assertEqual(_current_holder(step.state,target),'pc')

    def test_initially_held_weapon_is_not_available_for_prebattle_theft(self):
        source=people_scene('streetwise')
        owner=source.enemy_activation_order[0]
        npc=source.enemies[0].definition.generated_components
        unit=weapon_unit_id(owner,npc.weapons[0].id,0)
        item=physical('weapon',owner,ThievablePhysicalKind.WEAPON,unit)
        source=replace(source,battlefield=replace(source.battlefield,thievable_items=(item,),
            prebattle_pickpockets=(PcPrebattlePickpocket('first','pc',owner,item.id,'gm:pick-weapon'),)))
        result=run_native(self,source,Constant(2))
        self.assertFalse(any(type(step.proof) is PcPrebattlePeopleProof for step in result.steps))
        self.assertEqual(thievable_item_owner(result.state,item.id),owner)

    def test_wrong_and_duplicate_source_bindings_rejected(self):
        source=people_scene('streetwise')
        owner=source.enemy_activation_order[0]
        unit=weapon_unit_id(owner,source.enemies[0].definition.generated_components.weapons[0].id,0)
        item=physical('loot',owner,ThievablePhysicalKind.WEAPON,unit)
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        for invalid in ((item,replace(item,id='duplicate')), (replace(item,physical=replace(item.physical,kind=ThievablePhysicalKind.TOOL)),)):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                initial_pc_melee_state(replace(source,battlefield=replace(source.battlefield,thievable_items=invalid)))

    def test_subsequent_custodian_can_lose_item_back_to_original_owner(self):
        source=people_scene('streetwise')
        owner=source.enemy_activation_order[0]
        npc=source.enemies[0].definition.generated_components
        npc=replace(npc,weapons=(*npc.weapons,WeaponItemSource('spare',WeaponKind.DAGGER,WeaponItemLocation.CARRIED,None)),
            initiative=2,dexterity=5)
        member=source.party[0]
        # Both tests have a strong initiator; each opponent's Awareness is poor.
        member=replace(member,pc=replace(member.pc,initiative=3,awareness=1))
        item=physical('weapon',owner,ThievablePhysicalKind.WEAPON,weapon_unit_id(owner,'spare',0))
        scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('first','pc',owner,item.id,'gm:pick-weapon'),
            PcPrebattlePickpocket('return',owner,'pc',item.id,'gm:return-weapon')))
        source=replace(source,party=(member,),enemies=(npc.participant(owner),),battlefield=scene)
        class TheftRolls:
            def __init__(self):self.dice=iter((1,1,1,10,10,10,1,1,10,10,10))
            def randint(self,low,high):return next(self.dice,2)
        result=run_native(self,source,TheftRolls())
        first,second=(step for step in result.steps if type(step.proof) is PcPrebattlePeopleProof)
        self.assertTrue(first.proof.successful and second.proof.successful,(first.proof.opposed_result,second.proof.opposed_result))
        self.assertEqual(second.state.enemy(owner).state.weapon_inventory.item(item.physical.unit_id).location,WeaponItemLocation.CARRIED)
        self.assertEqual(thievable_item_owner(second.state,item.id),owner)

