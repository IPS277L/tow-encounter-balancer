"""Actual mounted Monstrosity Attack modes (GM1.1 VII92,177/179/180)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import complete_pc_melee_step


def mounted_attacker_battle(*, pc=False, kind=CombatMount.WYVERN, distance='close', players=1):
    source = magic_battle('sword',rounds=1,distance=distance,players=players,
        pc_ws=10 if pc else 1,pc_strength=10 if pc else 1,npc_ws=1)
    facts = replace(source.facts,unmounted=False)
    rider = RiderKind.ORC_BOSS if kind is CombatMount.WYVERN else RiderKind.WOOD_ELF if kind is CombatMount.FOREST_DRAGON else RiderKind.HUMAN
    if pc:
        return replace(source,facts=facts,party=(replace(source.party[0],mount=kind,rider_kind=rider),*source.party[1:]))
    old = source.enemies[0]
    npc = replace(old.definition.generated_components,mount=kind,rider_kind=rider)
    return replace(source,facts=facts,enemies=(npc.participant(old.state.actor_id),))


def primary_and_strikes(result,actor):
    primary, = (step for step in result.steps if type(proof := pc_melee_proof_event(step.proof)) is PcAttackProof
        and proof.request.actor_id==actor)
    strikes = tuple(step for step in result.steps if type(proof := pc_melee_proof_event(step.proof)) is PcImmediateStrikeProof
        and type(proof.request.grant) is MonstrosityStrikeGrant and proof.request.actor_id==actor)
    return primary,strikes


class MountedMonsterAttackSeriesTests(PcPreparedAssertions, TestCase):
    def test_weak_rider_uses_all_actual_wyvern_attacks(self):
        source = mounted_attacker_battle()
        result = run_native(self,source,Constant(10))
        actor = source.enemy_activation_order[0]
        primary,(strike,) = primary_and_strikes(result,actor)
        first = pc_melee_proof_event(primary.proof)
        second = pc_melee_proof_event(strike.proof)
        self.assertEqual(first.mount_attack.ability.value,'rancid_bite')
        self.assertEqual(second.weapon_intent.mount_weapon.value,'venomous_tail')
        self.assertIs(second.weapon_intent.attack_skill,Skill.BRAWN)
        self.assertEqual(second.request.grant.mount_body_id,actor+':mount')
        self.assertEqual(first.request.kernel_request.attack.attacker_test.profile.base_dice,5)
        self.assertEqual(second.request.kernel_request.attack.attacker_test.profile.base_dice,6)
        self.assertEqual(second.request.grant.source_execution,first.execution.slot.execution)
        self.assertEqual(strike.state.round_state,strike.source.round_state)
        self.assertEqual(result.executed_actions,2)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(strike.state,second)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_strong_rider_mixes_own_attack_with_only_rancid_bite(self):
        source = mounted_attacker_battle(pc=True)
        result = run_native(self,source,Constant(10))
        primary,(strike,) = primary_and_strikes(result,'pc')
        first = pc_melee_proof_event(primary.proof)
        second = pc_melee_proof_event(strike.proof)
        self.assertIsNone(first.mount_attack)
        self.assertIsNotNone(first.weapon_intent.attack_use)
        self.assertEqual(second.weapon_intent.mount_weapon.value,'rancid_bite')
        self.assertIsNone(second.weapon_intent.attack_use)
        self.assertEqual(second.request.grant.source_execution,first.execution.slot.execution)
        self.assertEqual(strike.state.round_state,strike.source.round_state)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_wyvern_charge_grants_bonus_to_bite_and_not_tail(self):
        from towr.rules.charge_action_execution import CHARGE_MELEE_BONUS_RULE_ID
        from towr.domain.turn_models import CombatSide
        source = mounted_attacker_battle(distance='medium')
        source = replace(source,battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION),
            facts=replace(source.facts,all_opponents_close=False,no_ambush=False))
        result = run_native(self,source,Constant(10))
        actor = source.enemy_activation_order[0]
        primary,(strike,) = primary_and_strikes(result,actor)
        first = pc_melee_proof_event(primary.proof)
        second = pc_melee_proof_event(strike.proof)
        self.assertIsNotNone(first.request.charge_movement)
        self.assertEqual(first.mount_attack.ability.value,'rancid_bite')
        self.assertEqual(second.weapon_intent.mount_weapon.value,'venomous_tail')
        self.assertIn(CHARGE_MELEE_BONUS_RULE_ID,tuple(mod.rule_id for mod in
            first.request.kernel_request.attack.attacker_test.dice_modifiers))
        self.assertNotIn(CHARGE_MELEE_BONUS_RULE_ID,tuple(mod.rule_id for mod in
            second.request.kernel_request.attack.attacker_test.dice_modifiers))

    def test_forest_dragon_stomps_remaining_targets_in_same_action(self):
        source = mounted_attacker_battle(kind=CombatMount.FOREST_DRAGON,players=4)
        result = run_native(self,source,Constant(10))
        actor=source.enemy_activation_order[0]
        primary,strikes=primary_and_strikes(result,actor)
        first=pc_melee_proof_event(primary.proof)
        self.assertEqual(first.mount_attack.ability.value,'wicked_claws')
        self.assertEqual(first.request.target_id,'pc')
        self.assertEqual(tuple((pc_melee_proof_event(step.proof).weapon_intent.mount_weapon.value,
            pc_melee_proof_event(step.proof).request.target_id) for step in strikes),(
                ('serrated_maw','ally:1'),('stomp_attack','ally:2'),('stomp_attack','ally:3')))
        for step in strikes:
            proof=pc_melee_proof_event(step.proof)
            self.assertEqual(step.source.round_state,step.state.round_state)
            self.assertEqual(proof.request.grant.source_execution,first.execution.slot.execution)
