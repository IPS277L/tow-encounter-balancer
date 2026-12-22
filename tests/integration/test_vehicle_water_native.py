"""Confirmed dry routes through mixed water Zones, PG V114–116/124–125."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_combat_vehicle_native import steps
from tests.integration.test_pc_morr_combat import commit
from tests.integration.test_pc_portal_manoeuvres import NoRoll
from tests.integration.test_pc_water_movement import swimming_source, started, swim
from tests.integration.test_vehicle_portal_native import vehicle_scene, paid_drive
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import pc_melee_proof_event, validate_pc_melee_state_source
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_vehicle_models import (
    PcCombatVehicleSource, CombatVehicleKind, PcVehicleDrive, VehicleDriveMode,
    PcVehicleDriveProof, PcVehicleBoarding, PcVehicleBoardingProof, VehicleBoardingMode,
    execute_vehicle_free_move,
)
from towr.domain.pc_water_hazard_models import PcWaterHazardProof
from towr.domain.pc_water_movement_models import dry_water_position
from towr.domain.test_models import Skill
from towr.domain.water_scene_models import (
    WaterScene, WaterZoneFact, WaterPassageFact, WaterHazardFact, WaterHazardKind,
    WaterHazardScope, WaterHazardFrequency,
)
from towr.engine.pc_melee_runner import _Decisions


def bridge(first='arena:zone:0', last='arena:zone:-1', *, dry=True, initial=()):
    zone=WaterZoneFact('river','gm:river',last,True,initial)
    passage=WaterPassageFact('bridge','gm:bridge',first,last,last,not dry,dry=dry)
    hazards=tuple(WaterHazardFact(f'river:{frequency.value}','gm:river',last,
        WaterHazardKind.OTHER_WATER,WaterHazardScope.SURFACE_AND_IMMERSION,
        frequency,Skill.ENDURANCE,1,False,(Condition.DRAINED,)) for frequency in WaterHazardFrequency)
    return WaterScene((zone,),(passage,),hazards)


class VehicleWaterNativeTests(TestCase):
    def test_driver_and_passenger_use_bridge_without_water_hazards(self):
        from towr.domain.pc_trained_pet_models import TrainedPet, TrainedPetKind, pc_pet
        source=magic_battle('sword',players=2,count=1,rounds=1,distance='long',pc_ws=1,npc_ws=1)
        source=replace(source,party=tuple(replace(member,pc=replace(member.pc,initiative=3,dexterity=4)) for member in source.party))
        vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,'pc',('ally:1',),1,1)
        drive=PcVehicleDrive('drive','cart',1,'pc',-1,VehicleDriveMode.FREE)
        dog=TrainedPet('pc',TrainedPetKind.DOG,'gm:dog')
        source=replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),vehicle_drives=(drive,),water=bridge(),trained_pets=(dog,)))
        result=run_native(self,source,Constant(10))
        step,=steps(result,PcVehicleDriveProof)
        self.assertEqual(pc_melee_proof_event(step.proof).traversed_zone_ids,('arena:zone:-1',))
        self.assertEqual(set(step.state.battlefield.dry_water_positions),{('pc','arena:zone:-1'),('ally:1','arena:zone:-1')})
        self.assertFalse(steps(result,PcWaterHazardProof))
        pet=pc_pet(step.state,dog.actor_id)
        self.assertEqual(pet.zone_id,'arena:zone:-1')
        self.assertTrue(pet.dry_position)
        self.assertEqual(pet.dry_entries,pet.entries)
        validate_pc_melee_state_source(replace(step.state))
        blocked=replace(source,battlefield=replace(source.battlefield,water=bridge(dry=False)))
        self.assertFalse(steps(run_native(self,blocked,Constant(10)),PcVehicleDriveProof))

    def test_bridge_and_portal_resolve_as_one_collective_route(self):
        from tests.integration.test_pet_portal_native import with_dog
        from towr.domain.pc_trained_pet_models import dog_close_to_owner
        from towr.domain.faith_undead_prayer_models import PortalSide
        for mount in (CombatMount.HORSE,CombatMount.SKELETAL_STEED):
            with self.subTest(mount=mount):
                source=with_dog(vehicle_scene(mount=mount,undead=None),'passenger')
                source=replace(source,battlefield=replace(source.battlefield,water=bridge(last='arena:zone:1')))
                before=paid_drive(source)
                proof=execute_vehicle_free_move(before,NoRoll(),_Decisions())
                after=commit(before,proof)
                self.assertEqual(proof.portal.blocked,mount is CombatMount.SKELETAL_STEED)
                self.assertEqual(dry_water_position(after,'pc'),True)
                self.assertEqual(set(after.battlefield.dry_water_positions),set() if proof.portal.blocked else
                    {('pc','arena:zone:1'),('passenger','arena:zone:1')})
                self.assertFalse(proof.portal.water_tests)
                self.assertFalse(proof.portal.paused_water)
                dog=after.pets[0]
                self.assertEqual(dog.zone_id,after.battlefield.spatial.placement_for('passenger').zone_id)
                self.assertEqual(dog.portal_sides[0].side,PortalSide.FIRST if proof.portal.blocked else PortalSide.SECOND)
                self.assertEqual(dog.dry_entries,dog.entries)
                self.assertTrue(dog_close_to_owner(after,dog))

    def test_boarding_requires_actual_dry_contact_and_empty_chassis_retains_location(self):
        source=magic_battle('sword',players=2,count=1,rounds=1,distance='long',pc_ws=1,npc_ws=1)
        vehicle=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,'pc',(),1,1)
        offers=(PcVehicleBoarding('leave','cart',1,'pc',VehicleBoardingMode.LEAVE,'gm:leave'),
                PcVehicleBoarding('board','cart',1,'ally:1',VehicleBoardingMode.BOARD,'gm:board'))
        for dry in (('pc','ally:1'),('pc',)):
            with self.subTest(dry=dry):
                water=bridge(first='arena:zone:-1',last='arena:zone:0',initial=dry)
                variant=replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),vehicle_boardings=offers,water=water))
                result=run_native(self,variant,Constant(10))
                events=tuple(pc_melee_proof_event(row.proof) for row in steps(result,PcVehicleBoardingProof))
                self.assertEqual(tuple(row.offer.id for row in events),('leave','board') if 'ally:1' in dry else ('leave',))
                self.assertTrue(events[0].after.dry_position)
                self.assertEqual(events[0].after.occupant_ids,())

    def test_pedestrian_dry_passage_uses_normal_movement(self):
        from towr.domain.pc_trained_pet_models import TrainedPet, TrainedPetKind, pc_pet
        source=swimming_source()
        original=source.battlefield.water
        entry=original.passages[0]
        water=replace(original,passages=(replace(entry,swimmable=False,swimming_test=None,dry=True),))
        dog=TrainedPet('pc1',TrainedPetKind.DOG,'gm:dog')
        source=replace(source,battlefield=replace(source.battlefield,water=water,trained_pets=(dog,)))
        before=started(source)
        proof=swim(before,1)
        after=commit(before,proof)
        self.assertEqual(proof.result.water_tests,())
        self.assertIn(('pc1',entry.destination_zone_id),after.battlefield.dry_water_positions)
        self.assertFalse(proof.result.paused_water)
        self.assertTrue(pc_pet(after,dog.actor_id).dry_position)
        self.assertEqual(pc_pet(after,dog.actor_id).dry_entries,pc_pet(after,dog.actor_id).entries)
        validate_pc_melee_state_source(replace(after))

    def test_dynamic_generated_driver_uses_confirmed_bridge_in_replay(self):
        import json
        from tests.integration.test_generated_talents_json import talent_request
        from towr.adapters._water_scene_json import water_scene_document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        raw=talent_request()
        raw['search_space'].update(allowed_talents=[],mount=[None],initiative=[3],dexterity=[4])
        raw['scene']['range']='medium'
        actor='generated-npc:1'
        raw['scene']['combat_vehicles']=[dict(id='cart',kind='trade_cart',gm_confirmation_id='gm:cart',driver_id=actor,
            traction_required=1,traction_present=1)]
        raw['scene']['vehicle_drives']=[dict(id='drive',vehicle_id='cart',round_number=1,driver_id=actor,
            destination_zone=2,mode='free')]
        raw['scene']['water']=water_scene_document(bridge('arena:zone:1','arena:zone:2'))
        command=parse_dynamic_encounter_request(json.dumps(raw))
        result=execute_dynamic_encounter(command)
        document=json.loads(encode_dynamic_encounter_result(command,result))
        replay=parse_pc_melee_simulation_request(json.dumps(document['explored'][0]['replay'])).request
        drives=[]
        def observe(prior,event,current):
            event=pc_melee_proof_event(event)
            if type(event) is PcVehicleDriveProof:drives.append(event)
        replayed=run_prepared_pc_melee(prepare_pc_melee_scenario(replay.scenario),Constant(10),on_transition=observe)
        try:
            self.assertIsNone(replayed.unsupported)
            drive,=drives
            self.assertIn((actor,'arena:zone:2'),drive.battlefield_after.dry_water_positions)
        finally:
            replayed.close()
        raw['execution']=dict(mode='process',workers=1)
        self.assertEqual(execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw))),result)
