"""Mounted Goblin and Orc abilities, actual animals and Charge consequences."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from towr.domain.pc_mount_models import (CombatMount,RiderKind,HORSE_NOBLE_STEED_RULE_ID,
    GIANT_BOAR_RIDER_RULE_ID,GIANT_SPIDER_RIDER_RULE_ID,pc_mount_speed)
from towr.domain.pc_mount_companion_sources import mount_companion_profile
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event,initial_pc_melee_state
from towr.domain.movement_models import MovementSpeed
from towr.domain.condition_models import Condition
from towr.domain.turn_models import CombatSide


def battle(kind,*,distance='medium',weak=False):
    source=magic_battle('sword',distance=distance,pc_strength=1,npc_ws=1 if weak else 6)
    old=source.enemies[0]
    npc=replace(old.definition.generated_components,mount=kind,
        rider_kind=RiderKind.ORC if kind is CombatMount.GIANT_BOAR else RiderKind.GOBLIN,
        strength=1 if weak else 6)
    return replace(source,enemies=(npc.participant(old.state.actor_id),),
        facts=replace(source.facts,unmounted=False,no_ambush=False),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


class GreenskinMountTests(TestCase):
    def test_exact_profiles_and_actual_rider_benefits(self):
        for kind,name,bonus,resilience in (
                (CombatMount.GIANT_WOLF,'clamping_jaws',1,3),
                (CombatMount.GIANT_SPIDER,'poisonous_fangs',1,3),
                (CombatMount.GIANT_BOAR,'goring_tusks',2,5)):
            with self.subTest(kind=kind):
                source=battle(kind)
                actor=source.enemy_activation_order[0]
                state=initial_pc_melee_state(source)
                animal=mount_companion_profile(kind)
                self.assertEqual(animal.definition.attacks[0].id,name)
                self.assertEqual(animal.definition.resilience.total,resilience)
                self.assertEqual(state.enemy(actor).state.current_resilience.total,20+bonus)
                self.assertIs(pc_mount_speed(state,actor,MovementSpeed.NORMAL),MovementSpeed.FAST)

    def test_wolf_rider_forbids_retreat_on_melee_without_horse_prone(self):
        source=battle(CombatMount.GIANT_WOLF)
        actor=source.enemy_activation_order[0]
        step=first_step(source,PcAttackProof,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
        proof=pc_melee_proof_event(step.proof)
        self.assertIsNotNone(proof.request.charge_movement)
        self.assertIsNone(proof.mount_attack)
        self.assertFalse(proof.request.kernel_request.can_target_leave_zone)
        self.assertNotIn(HORSE_NOBLE_STEED_RULE_ID,proof.execution.resolution.applied_secondary_rule_ids)

    def test_spider_rider_hit_drains_on_charge_without_horse_prone(self):
        source=battle(CombatMount.GIANT_SPIDER)
        actor=source.enemy_activation_order[0]
        step=first_step(source,PcAttackProof,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
        proof=pc_melee_proof_event(step.proof)
        self.assertIsNone(proof.mount_attack)
        self.assertIn(GIANT_SPIDER_RIDER_RULE_ID,proof.execution.resolution.applied_secondary_rule_ids)
        self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertNotIn(HORSE_NOBLE_STEED_RULE_ID,proof.execution.resolution.applied_secondary_rule_ids)

    def test_boar_rider_charge_gives_own_test_and_damage_modifiers(self):
        source=battle(CombatMount.GIANT_BOAR)
        actor=source.enemy_activation_order[0]
        step=first_step(source,PcAttackProof,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
        proof=pc_melee_proof_event(step.proof)
        attack=proof.request.kernel_request.attack
        self.assertIsNone(proof.mount_attack)
        self.assertIsNotNone(proof.request.charge_movement)
        self.assertEqual([row.amount for row in attack.attacker_test.dice_modifiers
            if row.rule_id==GIANT_BOAR_RIDER_RULE_ID],[1])
        self.assertEqual([row.amount for row in attack.impact_spec.damage_modifiers
            if row.rule_id==GIANT_BOAR_RIDER_RULE_ID],[1])
        self.assertNotIn(HORSE_NOBLE_STEED_RULE_ID,proof.execution.resolution.applied_secondary_rule_ids)

    def test_native_roundtrip_for_each_rider(self):
        from tests.support.magic_weapon_battles import run_native
        for kind in (CombatMount.GIANT_WOLF,CombatMount.GIANT_SPIDER,CombatMount.GIANT_BOAR):
            with self.subTest(kind=kind):
                result=run_native(self,battle(kind),Constant(1))
                self.assertIsNone(result.unsupported)

    def test_companion_primary_uses_actual_natural_weapon(self):
        from towr.domain.pc_mount_attack_models import PcMountAttackAbility
        from towr.domain.pc_mount_models import GIANT_BOAR_TUSKS_RULE_ID
        for kind,ability in ((CombatMount.GIANT_WOLF,PcMountAttackAbility.CLAMPING_JAWS),
                (CombatMount.GIANT_SPIDER,PcMountAttackAbility.POISONOUS_FANGS),
                (CombatMount.GIANT_BOAR,PcMountAttackAbility.GORING_TUSKS)):
            with self.subTest(kind=kind):
                source=battle(kind,weak=True,distance='close')
                actor=source.enemy_activation_order[0]
                step=first_step(source,PcAttackProof,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
                proof=pc_melee_proof_event(step.proof)
                self.assertIs(proof.mount_attack.ability,ability)
                if kind is CombatMount.GIANT_WOLF:
                    self.assertFalse(proof.request.kernel_request.can_target_leave_zone)
                if kind is CombatMount.GIANT_SPIDER:
                    self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.DRAINED))
                self.assertFalse(any(row.rule_id==GIANT_BOAR_TUSKS_RULE_ID for row in
                    proof.request.kernel_request.attack.attacker_test.dice_modifiers))

    def test_scitter_scatter_ignores_only_declared_terrain_causes(self):
        from towr.domain.pc_taal_priest_models import PcWildernessZone
        from towr.domain.pc_scene_feature_models import PcZoneFeatures,difficult_terrain_crossed
        for kind in (CombatMount.GIANT_SPIDER,CombatMount.GIANT_WOLF):
            source=battle(kind)
            actor=source.enemy_activation_order[0]
            row=PcWildernessZone(1,'gm:terrain',True,woodland=True,vegetation=True,
                woodland_difficult_terrain=True,ruins_difficult_terrain=True,vertical_difficult_terrain=True)
            source=replace(source,battlefield=replace(source.battlefield,wilderness_zones=(row,)))
            state=initial_pc_melee_state(source)
            initial=state.battlefield
            zone=initial.spatial.placement_for(actor).zone_id
            self.assertEqual(difficult_terrain_crossed(state,actor,initial,(),moved=True),
                () if kind is CombatMount.GIANT_SPIDER else (zone,))
            source=replace(source,battlefield=replace(source.battlefield,
                zone_features=(PcZoneFeatures(1,difficult_terrain=True),)))
            state=initial_pc_melee_state(source)
            self.assertEqual(difficult_terrain_crossed(state,actor,state.battlefield,(),moved=True),(zone,))
