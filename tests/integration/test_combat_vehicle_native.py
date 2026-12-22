"""PG1.4 V124–126 and GM1.1 VII160 combat vehicles and actual crew."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_swarm_native import swarms
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_vehicle_models import (
    PcCombatVehicleSource,CombatVehicleKind,PcVehicleAttack,PcVehicleDrive,VehicleDriveMode,
    PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,VehicleFaultKind,PcVehicleLuggageFact,
    vehicle_profile,vehicle_state,
)
from towr.domain.pc_melee_result_models import PcMeleeOutcome,PcAttackProof,initial_pc_melee_state,pc_melee_proof_event
from towr.domain.pc_swarm_models import actor_swarm_spreads
from towr.domain.swarm_models import SwarmDefeatKind
from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.domain.condition_models import Condition
from towr.engine.pc_melee_runner import complete_pc_melee_step


class Dice:
    def __init__(self,values):self.values=list(values)
    def randint(self,low,high):
        if high!=10:return low
        return self.values.pop(0) if self.values else 1


def steps(result,kind):return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


def pump_battle(*,faults=0,ram=False,weapon='sword'):
    source=swarms(magic_battle(weapon,distance='medium' if ram else 'short',pc_strength=7,
        pc_toughness=3 if ram else 20,pc_ws=1 if ram else 4),threshold=6)
    actor=source.enemy_activation_order[0]
    npc=replace(source.enemies[0].definition.generated_components,initiative=3,dexterity=3)
    source=replace(source,enemies=(npc.participant(actor),))
    vehicle=PcCombatVehicleSource('pump','gm:pump',CombatVehicleKind.PUMP_WAGON,actor,initial_faults=faults)
    return replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
        vehicle_attacks=() if ram else (PcVehicleAttack('target','pc','pump',1),),
        vehicle_drives=(PcVehicleDrive('ram','pump',1,actor,0,VehicleDriveMode.RAM,target_id='pc'),) if ram else (),
        ambushing_side=CombatSide.OPPOSITION if ram else None),facts=replace(source.facts,no_ambush=not ram))


def cart_battle(*,faults=0,attack=True):
    source=magic_battle('sword',players=2,count=1,pc_ws=1,npc_ws=1,pc_toughness=3)
    actor=source.enemy_activation_order[0]
    npc=replace(source.enemies[0].definition.generated_components,strength=9,initiative=3,dexterity=3)
    source=replace(source,enemies=(npc.participant(actor),))
    vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,'pc',('ally:1',),1,1,
        initial_faults=faults)
    return replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
        vehicle_attacks=(PcVehicleAttack('target',actor,'cart',1),) if attack else (),
        ambushing_side=CombatSide.OPPOSITION if attack else None),facts=replace(source.facts,no_ambush=not attack))


class CombatVehicleNativeTests(PcPreparedAssertions, TestCase):
    def test_traction_animal_own_attack_and_recover_not_driver_fate(self):
        from towr.domain.pc_vehicle_models import VehicleTractionAnimal,PcVehicleAnimalAttack,PcVehicleTractionRecovery,PcVehicleTractionStaggerProof,PcVehicleTractionRecoveryProof
        from towr.domain.pc_mount_models import CombatMount
        source=cart_battle(attack=False)
        member=source.party[0]
        vehicle=replace(source.battlefield.combat_vehicles[0],traction_animals=(VehicleTractionAnimal('horse',CombatMount.HORSE),))
        source=replace(source,max_rounds=2,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
            vehicle_animal_attacks=(PcVehicleAnimalAttack('hooves','cart',1,'pc','horse',source.enemy_activation_order[0],'gm:attack'),),
            vehicle_traction_recoveries=(PcVehicleTractionRecovery('settle','cart',2,'pc','horse','gm:recover'),)))
        result=run_native(self,source,Constant(10))
        attack=next(step for step in steps(result,PcAttackProof) if step.proof.weapon_intent.vehicle_animal is not None)
        self.assertEqual(attack.proof.request.kernel_request.attack.attacker_test.profile.base_dice,3)
        self.assertIsNone(attack.proof.glorious)
        self.assertEqual(attack.proof.request.kernel_request.attack.impact_spec.damage.base,3)
        stagger,=steps(result,PcVehicleTractionStaggerProof)
        self.assertEqual(stagger.proof.after.staggered_traction_ids,('horse',))
        self.assertFalse(stagger.state.participant('pc').injury.conditions.has(Condition.STAGGERED))
        recovered,=steps(result,PcVehicleTractionRecoveryProof)
        self.assertFalse(recovered.proof.after.staggered_traction_ids)
        self.assertEqual(recovered.proof.receipt.declaration.kind.value,'recover')
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_skittish_actual_leadership_stops_attempt_and_fault_loses_named_animal(self):
        from towr.domain.pc_vehicle_models import VehicleTractionAnimal,PcVehicleSkittish,PcVehicleTractionLoss,PcVehicleTractionControlProof
        from towr.domain.pc_mount_models import CombatMount
        source=cart_battle(attack=False)
        member=source.party[0]
        member=replace(member,pc=replace(member.pc,fellowship=3,leadership=4,initiative=3,dexterity=4))
        vehicle=replace(source.battlefield.combat_vehicles[0],traction_animals=(VehicleTractionAnimal('horse',CombatMount.HORSE),))
        source=replace(source,party=(member,source.party[1]),battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
            vehicle_drives=(PcVehicleDrive('drive','cart',1,'pc',-1,VehicleDriveMode.FREE),),
            vehicle_skittish=(PcVehicleSkittish('fear','cart',1,'pc',('horse',),'gm:frightened'),)))
        result=run_native(self,source,Constant(10))
        control,=steps(result,PcVehicleTractionControlProof)
        self.assertEqual(control.proof.test.profile.base_dice,3)
        self.assertFalse(control.proof.result.succeeded)
        drive,=steps(result,PcVehicleDriveProof)
        self.assertEqual(drive.proof.before.zone_id,drive.proof.after.zone_id)
        self.assertIn('pc',drive.state.battlefield.spatial.free_move_used_entity_ids)
        source=cart_battle()
        source=replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
            vehicle_traction_losses=(PcVehicleTractionLoss('cart',1,'horse','gm:animal-breaks-free'),)))
        fault,=steps(run_native(self,source,Dice((1,10,10,10))),PcVehicleFaultProof)
        self.assertEqual(fault.proof.after.lost_traction_ids,('horse',))
        self.assertEqual(fault.proof.after.speed_loss,1)
        self.assertEqual(fault.proof.after.speed.value,'slow')

    def test_traction_glamourweave_actual_animal_then_awareness_recover(self):
        from towr.domain.pc_vehicle_models import VehicleTractionAnimal,PcVehicleAnimalAttack,PcVehicleTractionRecovery,PcVehicleTractionExposureProof,PcVehicleTractionRecoveryProof
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.talisman_models import TalismanKind,TalismanSource
        source=cart_battle(attack=False)
        target=source.enemy_activation_order[0]
        npc=replace(source.enemies[0].definition.generated_components,talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        vehicle=replace(source.battlefield.combat_vehicles[0],traction_animals=(VehicleTractionAnimal('horse',CombatMount.HORSE),))
        source=replace(source,enemies=(npc.participant(target),),max_rounds=2,battlefield=replace(source.battlefield,
            combat_vehicles=(vehicle,),vehicle_animal_attacks=(PcVehicleAnimalAttack('hooves','cart',1,'pc','horse',target,'gm:attack'),),
            vehicle_traction_recoveries=(PcVehicleTractionRecovery('sight','cart',2,'pc','horse','gm:recover',Condition.BLINDED),)))
        result=run_native(self,source,Constant(2))
        exposure,=steps(result,PcVehicleTractionExposureProof)
        self.assertEqual(exposure.proof.after.blinded_traction_ids,('horse',))
        self.assertFalse(exposure.state.participant('pc').injury.conditions.has(Condition.BLINDED))
        recover,=steps(result,PcVehicleTractionRecoveryProof)
        self.assertEqual(recover.proof.test.profile.base_dice,3)
        self.assertTrue(recover.proof.result.succeeded)
        self.assertFalse(recover.proof.after.blinded_traction_ids)

    def test_paid_control_uses_driver_fate_but_failed_route_counts_once(self):
        from towr.domain.pc_vehicle_models import VehicleTractionAnimal,PcVehicleSkittish,PcVehicleTractionControlProof
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        source=magic_battle('sword',players=1,count=1,distance='long',pc_ws=1,npc_ws=1,fate=1)
        member=source.party[0]
        member=replace(member,pc=replace(member.pc,fellowship=3,leadership=4,initiative=3,dexterity=4),
            fate_policy=PcFatePolicy.CONFIGURED,glorious_policy=PcGloriousPolicy((Skill.LEADERSHIP,),0,0))
        vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,'pc',(),1,1,
            traction_animals=(VehicleTractionAnimal('horse',CombatMount.HORSE),))
        source=replace(source,party=(member,),battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
            vehicle_drives=(PcVehicleDrive('drive','cart',1,'pc',2,VehicleDriveMode.RAM,target_id=source.enemy_activation_order[0],intermediate_zone=1),),
            vehicle_skittish=(PcVehicleSkittish('fear','cart',1,'pc',('horse',),'gm:frightened'),)))
        result=run_native(self,source,Constant(10))
        control,=steps(result,PcVehicleTractionControlProof)
        self.assertIsNotNone(control.proof.glorious)
        self.assertFalse(control.proof.result.succeeded)
        drive,=steps(result,PcVehicleDriveProof)
        self.assertIsNotNone(drive.proof.receipt)
        self.assertEqual(drive.proof.before.zone_id,drive.proof.after.zone_id)
        self.assertIsNone(drive.proof.charge)
        self.assertEqual(result.executed_actions,2)

    def test_npc_driver_actual_traction_target_pc_protection_uses_fate(self):
        from towr.domain.pc_vehicle_models import VehicleTractionAnimal,PcVehicleAnimalAttack
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        source=magic_battle('sword',rounds=1,distance='close',pc_ws=1,npc_ws=1,fate=1)
        actor=source.enemy_activation_order[0]
        member=replace(source.party[0],fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.DEFENCE,Skill.ATHLETICS),0,0))
        vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,actor,(),1,1,
            traction_animals=(VehicleTractionAnimal('horse',CombatMount.HORSE),))
        source=replace(source,party=(member,),battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
            vehicle_animal_attacks=(PcVehicleAnimalAttack('hooves','cart',1,actor,'horse','pc','gm:attack'),)))
        result=run_native(self,source,Constant(10))
        attack=next(step for step in steps(result,PcAttackProof) if step.proof.weapon_intent.vehicle_animal is not None)
        self.assertIsNotNone(attack.proof.glorious)
        self.assertEqual(attack.proof.glorious.previous_state.actor_id,'pc')
        self.assertEqual(attack.proof.request.kernel_request.attack.attacker_test.profile.base_dice,3)


    def test_driver_leaves_and_boarding_real_passenger_then_new_driver(self):
        from towr.domain.pc_vehicle_models import PcVehicleBoarding,PcVehicleBoardingProof,VehicleBoardingMode
        from towr.domain.pc_vehicle_models import actor_combat_vehicle
        source=magic_battle('sword',players=3,count=1,rounds=2,distance='long',pc_ws=1,npc_ws=1)
        party=tuple(replace(member,pc=replace(member.pc,initiative=3,dexterity=4)) for member in source.party)
        vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,'pc',('ally:1',),1,1)
        scene=replace(source.battlefield,combat_vehicles=(vehicle,),vehicle_boardings=(
            PcVehicleBoarding('leave','cart',1,'pc',VehicleBoardingMode.LEAVE,'gm:step-down'),
            PcVehicleBoarding('board','cart',1,'ally:2',VehicleBoardingMode.BOARD,'gm:step-up')),
            vehicle_drives=(PcVehicleDrive('drive','cart',2,'ally:2',-1,VehicleDriveMode.FREE),))
        source=replace(source,party=party,battlefield=scene)
        result=run_native(self,source,Constant(10))
        left,board=(step for step in steps(result,PcVehicleBoardingProof))
        self.assertIsNone(left.proof.receipt)
        self.assertIn('pc',left.state.battlefield.spatial.free_move_used_entity_ids)
        self.assertIsNone(left.proof.after.driver_id)
        self.assertIsNone(actor_combat_vehicle(left.state,'pc'))
        self.assertEqual(board.proof.after.occupant_ids,('ally:1','ally:2'))
        self.assertIsNotNone(board.proof.receipt)
        self.assertEqual(board.proof.result.slot.declaration.kind.value,'recover')
        drive,=steps(result,PcVehicleDriveProof)
        self.assertEqual(drive.proof.after.driver_id,'ally:2')
        self.assertEqual(drive.proof.after.occupant_ids,('ally:1','ally:2'))
        for actor in drive.proof.after.occupant_ids:
            self.assertEqual(drive.state.battlefield.spatial.placement_for(actor).zone_id,drive.proof.after.zone_id)
        self.assertNotEqual(drive.state.battlefield.spatial.placement_for('pc').zone_id,drive.proof.after.zone_id)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_chassis_douse_paid_recover_prevents_its_periodic_fault(self):
        from towr.domain.pc_vehicle_models import PcVehicleDouse,PcVehicleDouseProof,PcVehicleFireProof
        source=cart_battle(attack=False)
        vehicle=replace(source.battlefield.combat_vehicles[0],initial_ablaze_rating=2)
        source=replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
            vehicle_douses=(PcVehicleDouse('douse','cart',1,'pc','gm:water-bucket'),)))
        result=run_native(self,source,Constant(10))
        douse,=steps(result,PcVehicleDouseProof)
        self.assertEqual(douse.proof.receipt.declaration.kind.value,'recover')
        self.assertEqual(douse.proof.before.ablaze_rating,2)
        self.assertEqual(douse.proof.after.ablaze_rating,0)
        self.assertEqual(douse.proof.after.faults,0)
        self.assertFalse(steps(result,PcVehicleFireProof))
        with self.assertRaises(ValueError):complete_pc_melee_step(douse.state,douse.proof)

    def test_pump_wagon_crew_leaves_then_reboards_actual_swarm(self):
        from towr.domain.pc_vehicle_models import PcVehicleBoarding,PcVehicleBoardingProof,VehicleBoardingMode
        source=pump_battle()
        actor=source.enemy_activation_order[0]
        source=replace(source,max_rounds=2,battlefield=replace(source.battlefield,vehicle_attacks=(),vehicle_boardings=(
            PcVehicleBoarding('leave','pump',1,actor,VehicleBoardingMode.LEAVE,'gm:leave'),
            PcVehicleBoarding('board','pump',2,actor,VehicleBoardingMode.BOARD,'gm:board'))))
        result=run_native(self,source,Constant(10))
        departed,boarded=steps(result,PcVehicleBoardingProof)
        self.assertTrue(actor_swarm_spreads(departed.state,actor))
        self.assertFalse(actor_swarm_spreads(boarded.state,actor))
        self.assertFalse(boarded.state.enemy(actor).state.injury.conditions.conditions)

    def test_full_wagon_declines_board_and_nonexistent_water_does_not_extinguish(self):
        from towr.domain.pc_vehicle_models import PcVehicleBoarding,PcVehicleBoardingProof,VehicleBoardingMode,PcVehicleFireProof,PcVehicleDouse,PcVehicleDouseProof
        source=magic_battle('sword',players=3,count=1,rounds=1,distance='long',pc_ws=1,npc_ws=1)
        vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.LIGHT_CHARIOT,'pc',('ally:1',),2,2,initial_ablaze_rating=2)
        party=tuple(replace(member,pc=replace(member.pc,initiative=3,dexterity=4)) for member in source.party)
        scene=replace(source.battlefield,combat_vehicles=(vehicle,),vehicle_boardings=(
            PcVehicleBoarding('board','cart',1,'ally:2',VehicleBoardingMode.BOARD,'gm:board'),),
            vehicle_douses=(PcVehicleDouse('douse','cart',1,source.enemy_activation_order[0],'gm:water'),))
        result=run_native(self,replace(source,party=party,battlefield=scene),Constant(10))
        self.assertFalse(steps(result,PcVehicleBoardingProof))
        self.assertFalse(steps(result,PcVehicleDouseProof))
        fire,=steps(result,PcVehicleFireProof)
        self.assertEqual(fire.proof.after.faults,1)

    def test_pump_wagon_wreck_defeats_actual_swarm_without_wound_or_fault_table(self):
        source=pump_battle(faults=3)
        actor=source.enemy_activation_order[0]
        state=initial_pc_melee_state(source)
        self.assertFalse(actor_swarm_spreads(state,actor))
        self.assertEqual(vehicle_profile(CombatVehicleKind.PUMP_WAGON).ram_damage,5)
        result=run_native(self,source,Constant(1))
        attack,=steps(result,PcVehicleAttackProof)
        fault,=steps(result,PcVehicleFaultProof)
        self.assertTrue(attack.proof.fault)
        self.assertGreater(attack.proof.damage,6)
        self.assertEqual(fault.proof.kind,VehicleFaultKind.WRECK)
        self.assertIsNone(fault.proof.die)
        self.assertEqual(result.executed_actions,1)
        injury=result.state.enemy(actor).state.injury
        self.assertEqual(injury.wounds,0)
        self.assertEqual(injury.defeat_cause.kind,SwarmDefeatKind.VEHICLE_WRECK)
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assert_same(source,factory=lambda _:Constant(1))
        with self.assertRaises(ValueError):complete_pc_melee_step(fault.state,fault.proof)

    def test_ram_is_genuine_charge_and_dexterity_attack_without_melee_bonus(self):
        source=pump_battle(ram=True)
        result=run_native(self,source,Constant(1))
        drive,=steps(result,PcVehicleDriveProof)
        attack=next(step.proof for step in steps(result,PcAttackProof) if step.proof.request.actor_id==source.enemy_activation_order[0])
        self.assertEqual(attack.request.charge_movement,drive.proof.charge)
        self.assertIs(attack.weapon_intent.attack_skill,Skill.DEXTERITY)
        self.assertEqual(attack.weapon_intent.vehicle_ram,'pump')
        self.assertIsNone(attack.weapon_intent.attack_use)
        self.assertEqual(attack.request.kernel_request.attack.impact_spec.damage.base,5)
        self.assertNotIn('RULE-COMBAT-009:charge-melee-bonus',attack.execution.resolution.attack.attacker_test.trace.applied_rule_ids)
        self.assertIsNone(drive.proof.receipt)
        self.assertEqual(result.executed_actions,2)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_fault_table_each_row_and_real_luggage_drop(self):
        source=cart_battle()
        weapon=initial_pc_weapon_inventory(source.party[0]).active
        source=replace(source,battlefield=replace(source.battlefield,vehicle_luggage=(PcVehicleLuggageFact('cart',1,'pc',weapon.id),)))
        for die,kind in ((1,VehicleFaultKind.SCRATCHED),(4,VehicleFaultKind.ROUGH_RIDE),(6,VehicleFaultKind.LOST_LUGGAGE),
                (8,VehicleFaultKind.FALLEN_PASSENGER),(10,VehicleFaultKind.LOCOMOTIVE_FAILURE)):
            with self.subTest(die=die):
                result=run_native(self,source,Dice((1,die,10,10,10,10)))
                fault,=steps(result,PcVehicleFaultProof)
                self.assertEqual(fault.proof.kind,kind)
                self.assertEqual(fault.proof.die,die)
                if die==4:
                    self.assertEqual(tuple(actor for actor,_,_ in fault.proof.tests),('pc','ally:1'))
                    self.assertTrue(fault.state.participant('pc').injury.conditions.has(Condition.STAGGERED))
                elif die==6:
                    self.assertEqual(fault.proof.dropped_weapon.weapon_id,weapon.id)
                    self.assertIs(fault.state.participant('pc').weapon_inventory.item(weapon.id).location,WeaponItemLocation.DROPPED)
                elif die==8:
                    self.assertEqual(fault.proof.fallen_actor_id,'pc')
                    self.assertTrue(fault.state.participant('pc').injury.conditions.has(Condition.PRONE))
                    self.assertIsNone(fault.proof.after.driver_id)
                elif die==10:
                    self.assertEqual(fault.proof.after.speed_loss,1)
                    self.assertEqual(fault.proof.after.speed.value,'slow')

    def test_missing_traction_reduces_speed_and_enclosed_carriage_covers_passengers(self):
        from towr.domain.pc_vehicle_models import vehicle_passenger_blocks_ranged
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
        source=cart_battle(attack=False)
        vehicle=replace(source.battlefield.combat_vehicles[0],kind=CombatVehicleKind.STAGECOACH,traction_required=3,traction_present=1)
        source=replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,)))
        state=initial_pc_melee_state(source)
        self.assertEqual(vehicle_state(state,'cart').speed.value,'slow')
        actor=source.enemy_activation_order[0]
        self.assertTrue(vehicle_passenger_blocks_ranged(state,actor,'ally:1'))
        self.assertFalse(vehicle_passenger_blocks_ranged(state,actor,'pc'))

    def test_paid_difficult_terrain_control_moves_every_actual_passenger_or_stops(self):
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        source=cart_battle(attack=False)
        source=replace(source,party=tuple(replace(row,pc=replace(row.pc,initiative=3,dexterity=4)) for row in source.party))
        drive=PcVehicleDrive('drive','cart',1,'pc',1,VehicleDriveMode.MANOEUVRE)
        source=replace(source,battlefield=replace(source.battlefield,vehicle_drives=(drive,),zone_features=(PcZoneFeatures(1,difficult_terrain=True),)))
        for die,destination in ((1,'arena:zone:1'),(10,'arena:zone:0')):
            with self.subTest(die=die):
                result=run_native(self,source,Constant(die))
                step,=steps(result,PcVehicleDriveProof)
                self.assertEqual(step.proof.test.profile.skill,4)
                self.assertEqual(step.proof.result.succeeded,die==1)
                self.assertIsNotNone(step.proof.receipt)
                self.assertEqual(step.proof.after.zone_id,destination)
                self.assertEqual(tuple(step.state.battlefield.spatial.placement_for(actor).zone_id for actor in source.pc_activation_order),
                    (destination,destination))

    def test_ranged_attack_drops_no_fake_target_and_spends_loaded_pistol(self):
        source=pump_battle(faults=3,weapon='pistol')
        result=run_native(self,source,Constant(1))
        attack,=steps(result,PcVehicleAttackProof)
        self.assertTrue(attack.proof.previous_reload.loaded)
        self.assertFalse(attack.proof.reload.loaded)
        self.assertFalse(attack.state.participant('pc').ranged.loaded)
        self.assertEqual(result.executed_actions,1)

    def test_free_move_and_wreck_at_speed_resolve_real_occupant_hazards(self):
        from towr.domain.generated_npc_models import GeneratedRangedFacts
        from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponGrip
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source=cart_battle(faults=2,attack=True)
        actor=source.enemy_activation_order[0]
        npc=replace(source.enemies[0].definition.generated_components,weapons=(
            WeaponItemSource('pistol',WeaponKind.PISTOL,WeaponItemLocation.HELD,WeaponGrip.RIGHT,initially_loaded=True),),
            ranged=GeneratedRangedFacts(5,5,True,True,True))
        source=replace(source,enemies=(npc.participant(actor),),npc_ranged_policies=(pc_npc_ranged_policy_for_generated(npc,actor),),
            party=tuple(replace(row,pc=replace(row.pc,initiative=3,dexterity=4)) for row in source.party),
            battlefield=replace(source.battlefield,ambushing_side=None,vehicle_drives=(PcVehicleDrive('free','cart',1,'pc',1,VehicleDriveMode.FREE),)),
            facts=replace(source.facts,no_ambush=True))
        result=run_native(self,source,Constant(1))
        drive,=steps(result,PcVehicleDriveProof)
        self.assertIsNone(drive.proof.receipt)
        self.assertIsNone(drive.proof.test)
        fault,=steps(result,PcVehicleFaultProof)
        self.assertEqual(fault.proof.kind,VehicleFaultKind.WRECK)
        self.assertEqual(fault.proof.hazard_actor_ids,source.pc_activation_order)
        hazards=tuple(step.proof for step in steps(result,PcWeaponHazardProof))
        self.assertEqual(tuple(proof.request.actor_id for proof in hazards),source.pc_activation_order)
        self.assertTrue(all(proof.request.exposure.rating==2 and proof.result.avoided for proof in hazards))

    def test_throwing_damage_and_area_weapons_have_actual_finite_expenditure(self):
        from tests.integration.test_throwing_weapon_execution import battle
        from towr.domain.pc_vehicle_models import PcVehicleFireProof
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponAreaConditionProof
        for kind in ('throwing_spear','oil_flask','blasting_charge'):
            with self.subTest(kind=kind):
                source=battle(kind,rounds=1,distance='medium')
                actor=source.enemy_activation_order[0]
                vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,actor,traction_required=1,traction_present=1)
                source=replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),vehicle_attacks=(PcVehicleAttack('target','pc','cart',1),)))
                result=run_native(self,source,Constant(1))
                attack,=steps(result,PcVehicleAttackProof)
                unit=attack.state.participant('pc').weapon_inventory.item(attack.proof.weapon_id)
                if kind=='throwing_spear':
                    self.assertTrue(attack.proof.fault)
                    self.assertIs(unit.location,WeaponItemLocation.DROPPED)
                    self.assertEqual(attack.proof.dropped_weapon.ground.zone_id,'arena:zone:1')
                elif kind=='oil_flask':
                    self.assertFalse(attack.proof.fault)
                    self.assertEqual(attack.proof.after.ablaze_rating,2)
                    self.assertIs(unit.location,WeaponItemLocation.SPENT)
                    self.assertTrue(steps(result,PcWeaponAreaConditionProof))
                    fire,=steps(result,PcVehicleFireProof)
                    self.assertEqual(fire.proof.after.faults,1)
                else:
                    self.assertTrue(attack.proof.fault)
                    self.assertIs(unit.location,WeaponItemLocation.SPENT)
                    self.assertTrue(steps(result,PcWeaponHazardProof))

    def test_shared_meal_prevents_attacking_vehicle_with_protected_crew(self):
        from tests.integration.test_platter_native import with_meal
        source=pump_battle(faults=3)
        source=with_meal(source,(*source.pc_activation_order,*source.enemy_activation_order))
        result=run_native(self,source,Constant(1))
        self.assertFalse(steps(result,PcVehicleAttackProof))
        self.assertEqual(vehicle_state(result.state,'pump').faults,3)
