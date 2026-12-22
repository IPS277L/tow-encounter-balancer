"""Trained animals have real bodies and owner abilities, GM1.1 VII134."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from towr.domain.pc_trained_pet_models import TrainedPet,TrainedPetKind,pc_pet,pet_zone
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event,initial_pc_melee_state
from towr.domain.pc_actor_models import pc_active_actor_ids,pc_attack_target_ids
from towr.domain.pc_battlefield_models import PcAirspaceSpec


class TrainedPetsTests(TestCase):
    def test_blunderbuss_staggers_actual_dog_once_then_defeats_it(self):
        from tests.integration.test_pc_battlefield_blunderbuss import scene,FirstMissesThenOnes
        from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof,PcBlunderbussProfileProof
        from towr.domain.condition_models import Condition
        source=scene()
        dog=TrainedPet('pc1',TrainedPetKind.DOG,'gm:dog')
        bird=TrainedPet('pc1',TrainedPetKind.HUNTING_BIRD,'gm:bird','arena:air:0')
        source=replace(source,battlefield=replace(source.battlefield,trained_pets=(dog,bird),airspace=PcAirspaceSpec()))
        result=run_native(self,source,FirstMissesThenOnes(12))
        steps=tuple(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcBlunderbussTargetProof
            and proof.request.target_id==dog.actor_id)
        self.assertEqual(len(steps),2)
        self.assertTrue(pc_pet(steps[0].state,dog.actor_id).snapshot.state.injury.conditions.has(Condition.STAGGERED))
        ack=next(proof for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcBlunderbussProfileProof
            and proof.target_id==dog.actor_id)
        self.assertIsNone(ack.decision)
        self.assertTrue(pc_pet(result.state,dog.actor_id).snapshot.state.injury.defeated)
        self.assertFalse(pc_pet(result.state,bird.actor_id).snapshot.state.injury.defeated)

    def test_dog_swims_independently_and_fails_without_stopping_master(self):
        from tests.integration.test_pc_water_movement import swimming_source,started,swim
        from tests.helpers import SequenceRandom
        from towr.domain.pc_portal_prayer_models import execute_pc_portal_movement
        from towr.domain.pc_melee_result_models import PcMeleeStep
        source=swimming_source()
        dog=TrainedPet('pc1',TrainedPetKind.DOG,'gm:dog')
        source=replace(source,battlefield=replace(source.battlefield,trained_pets=(dog,)))
        state=started(source)
        ready=swim(state,1)
        self.assertEqual(tuple(row.request.actor_id for row in ready.result.water_tests),('pc1',dog.actor_id))
        moved=PcMeleeStep(state,ready).state
        self.assertEqual(pet_zone(moved,pc_pet(moved,dog.actor_id)),
            moved.battlefield.spatial.placement_for('pc1').zone_id)
        master_test,dog_test=ready.result.water_tests
        failed=execute_pc_portal_movement(ready.request,SequenceRandom(
            (1,)*len(master_test.fate.result.test.trace.initial_values)+(10,)*3))
        self.assertTrue(failed.result.water_tests[0].passed)
        self.assertFalse(failed.result.water_tests[1].passed)
        moved=PcMeleeStep(state,failed).state
        self.assertEqual(pet_zone(moved,pc_pet(moved,dog.actor_id)),
            state.battlefield.spatial.placement_for('pc1').zone_id)
        self.assertNotEqual(pet_zone(moved,pc_pet(moved,dog.actor_id)),
            moved.battlefield.spatial.placement_for('pc1').zone_id)

    def test_wind_blast_causes_actual_bird_fall_and_grounded_position(self):
        from tests.integration.test_instant_formal_spells import command_for,scenario_for
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_falling_models import PcFallingProof
        from towr.domain.condition_models import Condition
        source=scenario_for(command_for(PcSpellId.WIND_BLAST,count=1))
        bird=TrainedPet('generated-npc:1',TrainedPetKind.HUNTING_BIRD,'gm:bird','arena:air:1')
        source=replace(source,battlefield=replace(source.battlefield,trained_pets=(bird,),airspace=PcAirspaceSpec()))
        result=run_native(self,source,Constant(1))
        fall,=tuple(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcFallingProof
            and proof.actor_id==bird.actor_id)
        proof=pc_melee_proof_event(fall.proof)
        self.assertEqual(proof.request.pet,pc_pet(fall.source,bird.actor_id))
        self.assertEqual((proof.request.avoidance_test.profile.base_dice,proof.request.avoidance_test.profile.threshold),(4,3))
        self.assertTrue(proof.request.previous_injury.conditions.has(Condition.PRONE))
        self.assertIsNone(proof.fate_decline)
        self.assertEqual(pet_zone(fall.state,pc_pet(fall.state,bird.actor_id)),'arena:zone:1')
        self.assertIsNone(pc_pet(fall.state,bird.actor_id).fall_source_index)

    def test_water_crossing_and_end_hazard_use_dogs_actual_position(self):
        from tests.integration.test_pc_water_movement import swimming_source
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        from towr.domain.water_scene_models import WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency
        from towr.domain.test_models import Skill
        from towr.domain.condition_models import Condition
        source=swimming_source()
        water=source.battlefield.water
        from tests.unit.test_talent_actor_source import npc
        source=replace(source,enemies=(replace(npc(),endurance=4).participant('minion1'),))
        zone=water.zones[0].zone_id
        dog=TrainedPet('pc1',TrainedPetKind.DOG,'gm:dog')
        crossing=WaterHazardFact('current','gm:current',zone,WaterHazardKind.OTHER_WATER,
            WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,
            Skill.ENDURANCE,5,False,(Condition.BLINDED,))
        standing=replace(crossing,id='standing',frequency=WaterHazardFrequency.END_OWN_TURN)
        source=replace(source,battlefield=replace(source.battlefield,
            trained_pets=(dog,),water=replace(water,hazards=(crossing,standing))))
        result=run_native(self,source,Constant(1))
        hazards=tuple(row for step in result.steps if type(row:=pc_melee_proof_event(step.proof)) is PcWaterHazardProof
            and row.actor_id==dog.actor_id)
        self.assertEqual(tuple(row.request.fact.id for row in hazards),('current','standing'))
        self.assertTrue(all(row.fate_decline is None and row.glorious is None for row in hazards))
        self.assertTrue(pc_pet(result.state,dog.actor_id).snapshot.state.injury.conditions.has(Condition.BLINDED))

    def test_separated_dog_does_not_inherit_masters_zone_entry(self):
        from tests.integration.test_pc_water_movement import swimming_source,started,swim
        from tests.helpers import SequenceRandom
        from towr.domain.pc_formal_spell_scene_models import PcFireZone
        from towr.domain.pc_improvised_spell_models import PettyHazard,PettyHazardTrigger
        from towr.domain.test_models import Skill
        from towr.domain.condition_models import Condition
        from towr.domain.pc_portal_prayer_models import execute_pc_portal_movement
        from towr.domain.pc_melee_result_models import PcMeleeStep
        source=swimming_source()
        from tests.unit.test_talent_actor_source import npc
        source=replace(source,enemies=(replace(npc(),endurance=4).participant('minion1'),))
        dog=TrainedPet('pc1',TrainedPetKind.DOG,'gm:dog')
        fire=PcFireZone('gm:fire',1,'gm:fire',PettyHazard(Skill.ENDURANCE,4,False,
            (Condition.BLINDED,),triggers=(PettyHazardTrigger.ENTRY,)))
        source=replace(source,battlefield=replace(source.battlefield,trained_pets=(dog,),fire_zones=(fire,)))
        state=started(source)
        ready=swim(state,1)
        passed=PcMeleeStep(state,ready).state
        self.assertEqual(pc_pet(passed,dog.actor_id).entries[-1][2],'arena:zone:1')
        failed=execute_pc_portal_movement(ready.request,SequenceRandom(
            (1,)*len(ready.result.water_tests[0].fate.result.test.trace.initial_values)+(10,)*3))
        after=PcMeleeStep(state,failed).state
        self.assertFalse(pc_pet(after,dog.actor_id).entries)
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_melee_runner import _Decisions,complete_pc_melee_step
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        def finish_exposures(current):
            victims=[]
            for _ in range(10):
                continuation=resolve_pc_reaction_step(current,Constant(1),_Decisions())
                if continuation is None:break
                if type(continuation)is PcPettyHazardExposure:victims.append(continuation.task.target_id)
                current=complete_pc_melee_step(current,continuation).state
            return victims
        self.assertIn(dog.actor_id,finish_exposures(passed))
        self.assertNotIn(dog.actor_id,finish_exposures(after))

    def test_dog_shares_owners_zone_and_blocks_retreat_no_turn(self):
        source=magic_battle('staff')
        pet=TrainedPet('pc',TrainedPetKind.DOG,'gm:dog')
        source=replace(source,battlefield=replace(source.battlefield,trained_pets=(pet,)))
        state=initial_pc_melee_state(source)
        self.assertEqual(pet_zone(state,pc_pet(state,pet.actor_id)),state.battlefield.spatial.placement_for('pc').zone_id)
        self.assertNotIn(pet.actor_id,pc_active_actor_ids(state))
        self.assertNotIn(pet.actor_id,pc_attack_target_ids(state,source.enemy_activation_order[0]))
        result=run_native(self,source,Constant(1))
        proof=next(event for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is PcAttackProof and event.request.actor_id=='pc')
        self.assertFalse(proof.request.kernel_request.can_target_leave_zone)
        self.assertEqual(result.state.pets,state.pets)

    def test_hunting_bird_actual_opposition_no_master_fate(self):
        from tests.integration.test_vanguard_native import scenario
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
        source=scenario()
        owner=source.enemy_activation_order[0]
        pet=TrainedPet(owner,TrainedPetKind.HUNTING_BIRD,'gm:bird','arena:air:2')
        source=replace(source,battlefield=replace(source.battlefield,airspace=PcAirspaceSpec(),trained_pets=(pet,)))
        rolls=ScriptedD10((2,)*4+(10,)*4)
        step=first_step(source,PcShortSizeHidingProof,rng=rolls)
        rolls.assert_exhausted()
        proof=pc_melee_proof_event(step.proof)
        selected=proof.request.selected_observer
        self.assertEqual(selected.hunting_bird.source,pet)
        self.assertEqual((selected.awareness_test.profile.base_dice,selected.awareness_test.profile.threshold),(4,4))
        self.assertEqual(proof.tests[-1][0],pet.actor_id)
        self.assertIsNone(proof.opposition_decline)
        self.assertIsNone(proof.opposition_glorious)

    def test_zone_area_exposes_dog_not_airborne_bird(self):
        from towr.domain.pc_weapon_area_models import weapon_area_target_ids
        from towr.domain.weapon_catalog import WeaponKind
        source=magic_battle('staff')
        dog=TrainedPet('pc',TrainedPetKind.DOG,'gm:dog')
        bird=TrainedPet('pc',TrainedPetKind.HUNTING_BIRD,'gm:bird','arena:air:0')
        source=replace(source,battlefield=replace(source.battlefield,airspace=PcAirspaceSpec(),trained_pets=(dog,bird)))
        state=initial_pc_melee_state(source)
        victims=weapon_area_target_ids(state,WeaponKind.BLASTING_CHARGE,'pc')
        self.assertIn(dog.actor_id,victims)
        self.assertNotIn(bird.actor_id,victims)

    def test_blast_resolves_actual_dog_endurance_and_defeat(self):
        from tests.integration.test_throwing_weapon_execution import battle,Threes
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source=battle('blasting_charge',rounds=1,distance='medium')
        owner=source.enemy_activation_order[0]
        pet=TrainedPet(owner,TrainedPetKind.DOG,'gm:dog')
        source=replace(source,battlefield=replace(source.battlefield,trained_pets=(pet,)))
        result=run_native(self,source,Threes())
        hazard,=tuple(event for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is PcWeaponHazardProof
            and event.request.actor_id==pet.actor_id)
        self.assertEqual((hazard.request.avoidance_test.profile.base_dice,hazard.request.avoidance_test.profile.threshold),(3,1))
        self.assertIsNone(hazard.fate_decline)
        self.assertTrue(pc_pet(result.state,pet.actor_id).snapshot.state.injury.defeated)
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Threes())

    def test_standing_zone_hazard_uses_pets_own_body_at_master_turn_end(self):
        from towr.domain.pc_formal_spell_scene_models import PcFireZone
        from towr.domain.pc_improvised_spell_models import PettyHazard,PettyHazardTrigger
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.test_models import Skill
        source=magic_battle('staff')
        dog=TrainedPet('pc',TrainedPetKind.DOG,'gm:dog')
        bird=TrainedPet('pc',TrainedPetKind.HUNTING_BIRD,'gm:bird','arena:air:0')
        fire=PcFireZone('gm:fire',0,'gm:fire',PettyHazard(Skill.ENDURANCE,4,True,
            triggers=(PettyHazardTrigger.TURN_END,),profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT))
        source=replace(source,battlefield=replace(source.battlefield,airspace=PcAirspaceSpec(),
            trained_pets=(dog,bird),fire_zones=(fire,)))
        result=run_native(self,source,Constant(1))
        victims=tuple(event.task.target_id for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is PcPettyHazardExposure)
        self.assertEqual(victims.count(dog.actor_id),1)
        self.assertNotIn(bird.actor_id,victims)
        self.assertTrue(pc_pet(result.state,dog.actor_id).snapshot.state.injury.defeated)

    def test_fireball_actual_splash_reaches_dog_with_master(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        source=magic_scenario(reason=3,willpower=10,pc_count=2,enemies=4,
            spells=(PcSpellId.FIREBALL,),lores=('battle_magic',))
        dog=TrainedPet('minion1',TrainedPetKind.DOG,'gm:dog')
        caster=source.party[0]
        source=replace(source,party=(replace(caster,pc=replace(caster.pc,toughness=10)),source.party[1]),
            facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,trained_pets=(dog,)))
        result=run_pc_melee_scenario(source,Constant(1))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIn(dog.actor_id,{row.target_id for row in cast.targets.targets})
        self.assertTrue(pc_pet(result.state,dog.actor_id).snapshot.state.injury.defeated)
