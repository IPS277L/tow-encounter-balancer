"""Transferred physical weapons execute with their actual new NPC holder."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_miner_thief_native import thief_battle
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_combat_equipment_models import PcWeaponItem
from towr.domain.pc_magic_weapon_models import PcScarabChargeProof
from towr.domain.pc_melee_models import PcMeleeWeapon
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.pc_npc_catalog import PcBookNpcProfile, create_pc_book_npc
from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
from towr.domain.pc_thieving_blighter_models import (
    PcThievableItem, PcThievablePhysicalItem, ThievableItemKind, ThievablePhysicalKind,
    PcThievingBlighterTheftProof,
)
from towr.domain.weapon_inventory_models import WeaponItemLocation, weapon_unit_id


class TransferredNpcWeaponTests(PcPreparedAssertions, TestCase):
    def test_acquired_pistol_fires_and_reloads_with_same_physical_cycle(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_prebattle_people_models import PcPrebattlePickpocket
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee
        source=magic_battle('handgun',npc_magic=True,pc_weapon='pistol',rounds=5,distance='close',
            pc_toughness=12,npc_ws=1,npc_toughness=20)
        actor=source.enemy_activation_order[0]
        member=source.party[0]
        spare=PcWeaponItem('spare',PcMeleeWeapon.PISTOL,WeaponItemLocation.CARRIED,None,initially_loaded=True)
        member=replace(member,pc=replace(member.pc,awareness=1,strength=1,weapon_skill=1),
            combat_equipment=(*member.combat_equipment,spare))
        holder=source.enemies[0].definition.generated_components
        holder=replace(holder,initiative=5,dexterity=5,talent_facts=None,
            weapons=tuple(replace(weapon,initially_loaded=False) for weapon in holder.weapons))
        unit_id=weapon_unit_id('pc','spare',0)
        item=PcThievableItem('loot','pc',ThievableItemKind.TRAPPING,'gm:physical-pistol',
            PcThievablePhysicalItem(ThievablePhysicalKind.WEAPON,unit_id))
        scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift',actor,'pc',item.id,'gm:pickpocket'),))
        source=replace(source,party=(member,),enemies=(holder.participant(actor),),battlefield=scene,
            npc_ranged_policies=(pc_npc_ranged_policy_for_generated(holder,actor),))
        shots=[]

        class Reloaded(Exception):
            pass

        def observe(before,proof,after):
            if (type(proof) is PcAttackProof and proof.request.actor_id==actor
                    and proof.weapon_intent.attack_use.primary_item_id==unit_id):
                previous=before.enemy(actor).state.weapon_inventory.item(unit_id)
                current=after.enemy(actor).state.weapon_inventory.item(unit_id)
                self.assertTrue(previous.reload.loaded)
                self.assertFalse(current.reload.loaded)
                self.assertEqual(current.initial_actor_id,'pc')
                self.assertEqual(proof.request.kernel_request.attack.attacker_test.profile.base_dice,
                    holder.ranged.ballistic_skill)
                shots.append(current.reload)
            if type(proof) is PcNpcRangedReloadProof and proof.result.state.weapon_instance_id==unit_id:
                self.assertEqual(proof.result.previous_state,shots[-1])
                self.assertTrue(proof.result.state.loaded)
                self.assertEqual(after.enemy(actor).state.weapon_inventory.item(unit_id).reload,proof.result.state)
                self.assertEqual(proof.request.dexterity_test.profile.base_dice,holder.initiative)
                raise Reloaded

        with self.assertRaises(Reloaded):
            run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(2),on_transition=observe)
        self.assertEqual(len(shots),1)

    def test_incapacitated_net_thief_drops_exact_net_for_original_holder(self):
        from tests.integration.test_prebattle_people_native import people_scene
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_prebattle_people_models import PcPrebattlePickpocket
        from towr.domain.pc_thieving_blighter_models import PcStolenItemDropProof, PcStolenItemPickupProof
        from towr.domain.pc_weighted_net_models import PcNetLocation, weighted_net_item
        source=people_scene('streetwise','streetwise',rounds=3)
        actor=source.enemy_activation_order[0]
        member=source.party[0]
        spare=PcWeaponItem('net',PcMeleeWeapon.WEIGHTED_NET,WeaponItemLocation.CARRIED,None)
        member=replace(member,pc=replace(member.pc,ballistic_skill=3,throwing=3,
            awareness=1,weapon_skill=6,strength=5),combat_equipment=(*member.combat_equipment,spare),
            defeat_decisions=tuple(replace(decision,disposition=NpcDefeatDisposition.KNOCKED_OUT)
                for decision in member.defeat_decisions))
        thief=replace(source.enemies[0].definition.generated_components,initiative=5,dexterity=5,
            toughness=1,agility=1,athletics=2,defence=2)
        unit_id=weapon_unit_id('pc','net',0)
        item=PcThievableItem('loot','pc',ThievableItemKind.TRAPPING,'gm:physical-net',
            PcThievablePhysicalItem(ThievablePhysicalKind.WEAPON,unit_id))
        scene=replace(source.battlefield,thievable_items=(item,),prebattle_pickpockets=(
            PcPrebattlePickpocket('lift',actor,'pc',item.id,'gm:pickpocket'),))
        source=replace(source,party=(member,),enemies=(thief.participant(actor),source.enemies[1]),battlefield=scene)
        result=run_native(self,source,Constant(2))
        dropped,=(step for step in result.steps if type(step.proof) is PcStolenItemDropProof)
        ground=weighted_net_item(dropped.state,unit_id)
        self.assertEqual((ground.owner_id,ground.location),(actor,PcNetLocation.FREE))
        self.assertEqual(dropped.state.battlefield.spatial.placement_for(ground.marker_id).zone_id,
            ground.ground.zone_id)
        picked,=(step for step in result.steps if type(step.proof) is PcStolenItemPickupProof)
        net=weighted_net_item(picked.state,unit_id)
        self.assertEqual((net.owner_id,net.location),('pc',PcNetLocation.CARRIED))
        self.assertFalse(any(row.entity_id==ground.marker_id for row in picked.state.battlefield.spatial.placements))
        self.assert_same(source,factory=lambda _:Constant(2))

    def test_carried_net_theft_transfers_actual_net_bank(self):
        from towr.domain.pc_weighted_net_models import PcNetLocation, weighted_net_item
        source=thief_battle()
        actor=source.enemy_activation_order[0]
        member=source.party[0]
        spare=PcWeaponItem('net',PcMeleeWeapon.WEIGHTED_NET,WeaponItemLocation.CARRIED,None)
        member=replace(member,pc=replace(member.pc,ballistic_skill=3,throwing=3),
            combat_equipment=(*member.combat_equipment,spare))
        unit_id=weapon_unit_id('pc','net',0)
        item=PcThievableItem('coins','pc',ThievableItemKind.TRAPPING,'gm:physical-net',
            PcThievablePhysicalItem(ThievablePhysicalKind.WEAPON,unit_id))
        source=replace(source,party=(member,),battlefield=replace(source.battlefield,thievable_items=(item,)))
        result=run_native(self,source,Constant(2))
        theft,=(step for step in result.steps if type(step.proof) is PcThievingBlighterTheftProof)
        before=weighted_net_item(theft.source,unit_id)
        after=weighted_net_item(theft.state,unit_id)
        self.assertEqual((before.owner_id,before.location),('pc',PcNetLocation.CARRIED))
        self.assertEqual(after,replace(before,owner_id=actor))
        self.assertEqual(theft.state.enemy(actor).state.weapon_inventory.item(unit_id).initial_actor_id,'pc')
        self.assert_same(source,factory=lambda _:Constant(2))

    def test_foreign_firearm_uses_holders_confirmed_shooting_and_reload_profiles(self):
        from towr.domain.armour_models import ArmourLoadout
        from towr.domain.generated_npc_models import GeneratedNpc, GeneratedRangedFacts
        from towr.domain.pc_npc_weapon_inventory import npc_equipped_attack_profile
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_profile
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemSource, initial_weapon_inventory
        pistol=WeaponItemSource('weapon',WeaponKind.PISTOL,WeaponItemLocation.HELD,WeaponGrip.LEFT,
            initially_loaded=True)
        holder=GeneratedNpc(2,3,3,3,4,3,(pistol,),ArmourLoadout(),defence=3,
            initiative=4,awareness=3,dexterity=5,ranged=GeneratedRangedFacts(5,4,True,True,True))
        # Source item IDs can coincide; the full unit ID remains distinct.
        handgun=WeaponItemSource('weapon',WeaponKind.HANDGUN,WeaponItemLocation.CARRIED,None,
            initially_loaded=False)
        unit,=initial_weapon_inventory('pc',(handgun,)).items
        attack=npc_equipped_attack_profile(holder,unit.id,WeaponGrip.BOTH,foreign_item=unit)
        reload=pc_npc_ranged_profile(holder.participant('npc').definition,unit.kind,transferred_item=unit)
        self.assertEqual((attack.test_profile.base_dice,attack.test_profile.threshold),(5,4))
        self.assertEqual((reload.dexterity_profile.base_dice,reload.dexterity_profile.threshold),(4,5))
        self.assertEqual(reload.awareness_profile.base_dice,4)
        bow=WeaponItemSource('weapon',WeaponKind.SHORTBOW,WeaponItemLocation.HELD,WeaponGrip.BOTH)
        untrained=replace(holder,weapons=(bow,),ranged=GeneratedRangedFacts(5,4,True,None,None))
        with self.assertRaisesRegex(ValueError,'Blackpowder'):
            npc_equipped_attack_profile(untrained,unit.id,WeaponGrip.BOTH,foreign_item=unit)

    def test_scarab_knife_keeps_origin_and_uses_actual_holder(self):
        for printed in (False, True):
            with self.subTest(printed=printed):
                source=thief_battle()
                actor=source.enemy_activation_order[0]
                member=source.party[0]
                spare=PcWeaponItem('spare',PcMeleeWeapon.SCARAB_KNIFE,
                    WeaponItemLocation.CARRIED,None,initial_charges=3)
                member=replace(member,pc=replace(member.pc,toughness=3),
                    combat_equipment=(*member.combat_equipment,spare))
                unit_id=weapon_unit_id('pc','spare',0)
                item=PcThievableItem('coins','pc',ThievableItemKind.TRAPPING,'gm:physical-item',
                    PcThievablePhysicalItem(ThievablePhysicalKind.WEAPON,unit_id))
                enemies=(create_pc_book_npc(PcBookNpcProfile.HALFLING_THIEF_DAGGER,actor),) if printed else source.enemies
                source=replace(source,max_rounds=4,party=(member,),enemies=enemies,
                    battlefield=replace(source.battlefield,thievable_items=(item,)))
                result=run_native(self,source,Constant(2))
                theft,=(step for step in result.steps if type(step.proof) is PcThievingBlighterTheftProof)
                before=theft.source.participant('pc').weapon_inventory.item(unit_id)
                self.assertEqual(theft.state.enemy(actor).state.weapon_inventory.item(unit_id),before)
                with self.assertRaises(KeyError):
                    theft.state.participant('pc').weapon_inventory.item(unit_id)
                equipped=next(step.proof for step in result.steps if type(step.proof) is PcNpcWeaponEquipProof
                    and step.proof.transition.after.active_item_id==unit_id)
                self.assertEqual(equipped.transition.after.active.initial_actor_id,'pc')
                attack=next(step.proof for step in result.steps if type(step.proof) is PcAttackProof
                    and step.proof.request.actor_id==actor and step.proof.weapon_intent.attack_use.primary_item_id==unit_id)
                profile=attack.request.kernel_request.attack.attacker_test.profile
                self.assertEqual((profile.base_dice,profile.threshold),(2,3))
                charges=tuple(step.proof for step in result.steps if type(step.proof) is PcScarabChargeProof
                    and step.proof.actor_id==actor)
                self.assertEqual(len(charges),2)
                self.assertEqual(result.state.enemy(actor).state.weapon_inventory.item(unit_id).charges,5)
                self.assert_same(source,factory=lambda _:Constant(2))
