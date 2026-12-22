"""Actual opposed Swallow Whole and trapped physical body's own turn (GM VII153)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_monstrosity_attack_series import series_battle
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import run_native
from towr.domain.gullet_models import GULLET_HAZARD_RULE_ID,GULLET_INTERNAL_RULE_ID
from towr.domain.monstrosity_models import MonstrosityNaturalAttack
from towr.domain.pc_gullet_models import PcGulletCaptureProof,PcGulletReleaseProof,gullet_containment,gullet_target_allowed
from towr.domain.pc_melee_result_models import PcAttackProof,PcProfileWoundProof,pc_melee_proof_event
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
from towr.domain.test_models import Skill,TestQuality
from towr.domain.turn_models import CombatSide


def battle(*,strength=1,toughness=3,players=1):
    source=series_battle(MonstrosityNaturalAttack('swallow',Skill.MELEE,0,swallow_whole=True),
        npc_ws=8,pc_strength=strength,players=players)
    old=source.enemies[0]
    monster=replace(old.definition.generated_components,weapons=(),melee=5,toughness=toughness)
    return replace(source,enemies=(monster.participant(old.state.actor_id),),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION),
        facts=replace(source.facts,no_ambush=False))


def event(step):
    return pc_melee_proof_event(step.proof)


def bilocated(source, actor='pc', *, physical='second', zone='arena:zone:0'):
    from tests.support.pc_magic_scenarios import magic_scenario
    from tests.integration.test_initial_battle_spells import with_spells
    from tests.integration.test_initial_bilocation import seed
    from towr.domain.pc_bilocation_models import PcBilocation,PcBilocationTurn,BilocationBody
    mage=magic_scenario(lores=('illusion',),spells=()).party[0]
    party=tuple(replace(member,wizard=mage.wizard,talents=mage.talents,
        pc=replace(member.pc,reason=3,willpower=5)) if member.actor_id==actor else member
        for member in source.party)
    fact=PcBilocation(actor,zone,'gm:copy',tuple(PcBilocationTurn(number,BilocationBody(physical))
        for number in range(1,source.max_rounds+1)))
    return with_spells(replace(source,party=party,
        facts=replace(source.facts,daylight_confirmed=True),
        battlefield=replace(source.battlefield,bilocations=(fact,))),seed(actor))


class GulletNativeTests(TestCase):
    def test_digest_before_actual_inward_attack_and_release_on_accepted_wound(self):
        source=battle(strength=20)
        result=run_native(self,source,Constant(1))
        capture_step=next(row for row in result.steps if type(event(row)) is PcGulletCaptureProof)
        capture=event(capture_step)
        first=next(row for row in result.steps if type(event(row)) is PcAttackProof)
        self.assertEqual(capture.attack_id,event(first).request.id)
        self.assertEqual(capture_step.state.round_state,capture_step.source.round_state)
        self.assertIsNotNone(gullet_containment(capture_step.state,'pc'))
        hazard=next(row for row in result.steps if type(event(row)) is PcWeaponHazardProof)
        self.assertEqual(event(hazard).request.exposure.rule_id,GULLET_HAZARD_RULE_ID)
        self.assertEqual(event(hazard).request.exposure.rating,4)
        self.assertEqual(event(hazard).request.exposure.avoidance_skill,Skill.ENDURANCE)
        self.assertFalse(hazard.source.round_state.active_turn.action_slots)
        inward=next(row for row in result.steps if type(event(row)) is PcAttackProof
            and event(row).request.actor_id=='pc')
        proof=event(inward)
        attack=proof.request.kernel_request.attack
        self.assertIsNone(attack.defender_test)
        self.assertTrue(attack.impact_spec.ignores_armour)
        self.assertIs(proof.execution.resolution.attack.attacker_test.trace.quality,TestQuality.GRIM)
        self.assertIn(GULLET_INTERNAL_RULE_ID,proof.execution.resolution.attack.attacker_test.trace.applied_rule_ids)
        ack=next(row for row in result.steps if type(event(row)) is PcProfileWoundProof)
        released=next(row for row in result.steps if type(event(row)) is PcGulletReleaseProof)
        self.assertEqual(event(released).source_id,proof.request.id)
        self.assertLess(result.steps.index(ack),result.steps.index(released))
        self.assertIsNone(gullet_containment(released.state,'pc'))
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(capture_step.state,capture)
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(released.state,event(released))

    def test_nonwounding_internal_attack_does_not_release(self):
        source=battle(toughness=20)
        result=run_native(self,source,Constant(1))
        self.assertFalse(any(type(event(row)) is PcGulletReleaseProof for row in result.steps))
        self.assertIsNotNone(gullet_containment(result.state,'pc'))
        self.assertFalse(gullet_target_allowed(result.state,source.enemy_activation_order[0],'pc'))
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        actor='pc';field=result.state.battlefield
        origin=field.spatial.placement_for(actor).zone_id
        self.assertFalse(battlefield_path_available(result.state,actor,(field.spatial.graph.adjacent_zone_ids(origin)[0],)))

    def test_missed_swallow_does_not_create_captive(self):
        source=battle()
        result=run_native(self,source,Constant(10))
        self.assertFalse(any(type(event(row)) in (PcGulletCaptureProof,PcGulletReleaseProof) for row in result.steps))
        self.assertFalse(any(type(event(row)) is PcWeaponHazardProof and event(row).request.exposure.rule_id==GULLET_HAZARD_RULE_ID
            for row in result.steps))

    def test_prepared_keeps_capture_and_release_and_clock(self):
        source=battle(strength=20)
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        observed=[]
        def observer(before,proof,after):
            proof=pc_melee_proof_event(proof)
            if type(proof) in (PcGulletCaptureProof,PcGulletReleaseProof):
                observed.append((type(proof),after.round_state,len(after.history),gullet_containment(after,'pc')))
        result=run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(1),on_transition=observer)
        try:
            self.assertEqual([row[0] for row in observed],[PcGulletCaptureProof,PcGulletReleaseProof])
            self.assertIsNotNone(observed[0][3])
            self.assertIsNone(observed[1][3])
            self.assertEqual(result.executed_actions,2)
        finally:
            result.close()

    def test_swallow_dismounts_actual_rider_without_fictitious_prone(self):
        from towr.domain.pc_mount_models import CombatMount,PcDismountProof,pc_is_mounted
        from towr.domain.condition_models import Condition
        from towr.domain.pc_actor_models import pc_companion
        source=battle()
        rider=source.party[0]
        source=replace(source,party=(replace(rider,mount=CombatMount.HORSE),),facts=replace(source.facts,unmounted=False))
        result=run_native(self,source,Constant(1))
        capture=next(row for row in result.steps if type(event(row)) is PcGulletCaptureProof)
        dismount=next(row for row in result.steps if type(event(row)) is PcDismountProof)
        self.assertEqual(event(dismount).gullet_attack_id,event(capture).attack_id)
        self.assertLess(result.steps.index(dismount),result.steps.index(capture))
        self.assertFalse(pc_is_mounted(capture.state,'pc'))
        self.assertFalse(capture.state.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertFalse(pc_companion(capture.state,'pc:mount').snapshot.state.injury.defeated)
        self.assertIsNone(gullet_containment(capture.state,'pc:mount'))
        self.assertIsNotNone(gullet_containment(capture.state,'pc'))

    def test_external_area_excludes_actual_captive_and_inward_area_only_hits_host(self):
        from towr.domain.pc_weapon_area_models import weapon_area_target_ids
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.pc_trained_pet_models import physical_area_targets
        from towr.domain.pc_actor_models import pc_active_actor_ids
        source=battle(toughness=20,players=2)
        result=run_native(self,source,Constant(1))
        captured=next(row for row in result.steps if type(event(row)) is PcGulletCaptureProof)
        state=captured.state;captor=event(captured).captor_id;target=event(captured).actor_id
        self.assertNotIn(target,weapon_area_target_ids(state,WeaponKind.BLASTING_CHARGE,captor,origin='ally:1'))
        self.assertNotIn(target,physical_area_targets(state,pc_active_actor_ids(state)))
        self.assertEqual(weapon_area_target_ids(state,WeaponKind.BLASTING_CHARGE,captor,origin=target),(captor,))

    def test_digest_captured_first_body_then_free_second_body_attacks(self):
        from towr.domain.pc_bilocation_combat import bilocation_body_targets,PcBilocationChannelEnd
        source=bilocated(battle(strength=20,toughness=3))
        result=run_native(self,source,Constant(1))
        capture=next(row for row in result.steps if type(event(row)) is PcGulletCaptureProof)
        body=event(capture).body
        self.assertEqual(body.body_id,'pc')
        hazard=next(row for row in result.steps if type(event(row)) is PcWeaponHazardProof
            and event(row).request.exposure.rule_id==GULLET_HAZARD_RULE_ID)
        self.assertEqual(event(hazard).request.bilocation_target,body)
        self.assertFalse(hazard.source.round_state.active_turn.action_slots)
        end=next(row for row in result.steps if type(event(row)) is PcBilocationChannelEnd)
        self.assertLess(result.steps.index(hazard),result.steps.index(end))
        targets=bilocation_body_targets(end.state,'pc')
        self.assertNotEqual(targets['pc'],body)
        self.assertIsNone(gullet_containment(end.state,'pc'))
        self.assertIsNotNone(gullet_containment(end.state,next(p for p,b in targets.items() if b==body)))
        self.assertFalse(any(type(event(row)) is PcGulletReleaseProof and event(row).reason=='accepted_wound'
            for row in result.steps))

    def test_external_fire_never_exposes_captive_but_exposes_host(self):
        from towr.domain.pc_formal_spell_scene_models import PcFireZone
        from towr.domain.pc_improvised_spell_models import PettyHazard,PettyHazardTrigger
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        source=battle(toughness=20,players=2)
        from towr.domain.condition_models import Condition
        fire=PcFireZone('furnace',0,'gm:furnace',PettyHazard(Skill.ENDURANCE,1,False,
            failure_conditions=(Condition.PRONE,),triggers=(PettyHazardTrigger.TURN_END,)))
        source=replace(source,battlefield=replace(source.battlefield,fire_zones=(fire,)))
        result=run_native(self,source,Constant(1))
        capture=next(event(step) for step in result.steps if type(event(step)) is PcGulletCaptureProof)
        exposure_ids=tuple(event(step).task.target_id for step in result.steps
            if type(event(step)) is PcPettyHazardExposure)
        self.assertIn(capture.captor_id,exposure_ids)
        self.assertNotIn(capture.actor_id,exposure_ids)
        self.assertIn('ally:1',exposure_ids)

    def test_swallow_removes_actual_vehicle_driver_before_capture(self):
        from towr.domain.pc_vehicle_models import PcCombatVehicleSource,CombatVehicleKind,PcVehicleDepartureProof,actor_combat_vehicle
        source=battle(toughness=20,players=2)
        party=tuple(replace(member,pc=replace(member.pc,initiative=3,dexterity=4)) for member in source.party)
        cart=PcCombatVehicleSource('cart','gm:cart',CombatVehicleKind.TRADE_CART,'pc',('ally:1',),1,1)
        source=replace(source,party=party,battlefield=replace(source.battlefield,combat_vehicles=(cart,)))
        result=run_native(self,source,Constant(1))
        capture=next(step for step in result.steps if type(event(step)) is PcGulletCaptureProof)
        exit=next(step for step in result.steps if type(event(step)) is PcVehicleDepartureProof)
        self.assertEqual(event(exit).actor_id,event(capture).actor_id)
        self.assertLess(result.steps.index(exit),result.steps.index(capture))
        self.assertIsNone(actor_combat_vehicle(capture.state,event(capture).actor_id))

    def test_digest_both_actual_captured_bodies_once_each_on_later_turn(self):
        source=bilocated(replace(battle(toughness=20),max_rounds=2))
        result=run_native(self,source,Constant(1))
        hazards=[event(step).request for step in result.steps if type(event(step)) is PcWeaponHazardProof
            and event(step).request.exposure.rule_id==GULLET_HAZARD_RULE_ID]
        self.assertEqual(len(hazards),3)
        self.assertEqual(hazards[0].bilocation_target,hazards[1].bilocation_target)
        self.assertNotEqual(hazards[1].bilocation_target,hazards[2].bilocation_target)
        self.assertNotEqual(hazards[1].event_id,hazards[2].event_id)
