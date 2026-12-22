"""Dragon Ogre's charged lightning on an actual Charge (GM1.1 VII148)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_brute_wound_bands import with_bands
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_quickening_storm_models import (PcQuickeningStormActivationProof,
    PcQuickeningStormCleanupProof, expected_quickening_storm_activation,
    quickening_storm_charged)
from towr.domain.pc_warped_form_models import PcWarpedFormEndProof, PcWarpedFormTargetProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


def storm_battle(kind='sword',*,players=2,rounds=1,distance=RangedWeaponRange.MEDIUM,**changes):
    source = with_bands(magic_battle(kind,players=players,rounds=rounds,**changes),
        BruteWoundSource('gm:quickening-storm',speed=MovementSpeed.FAST,quickening_storm=True),limit=4)
    return replace(source,battlefield=PcBattlefieldSpec(distance,RangedWeaponRange.LONG,
        ambushing_side=CombatSide.OPPOSITION),facts=replace(source.facts,all_opponents_close=False,no_ambush=False))


def steps_of(result,kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class QuickeningStormTests(PcPreparedAssertions, TestCase):
    def test_paid_charge_staggers_entire_zone_before_attack_and_clears_self_after_miss(self):
        source = storm_battle()
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(10))
        activation, = steps_of(result,PcQuickeningStormActivationProof)
        wave = pc_melee_proof_event(activation.proof)
        self.assertEqual(wave.target_ids,('pc','ally:1'))  # The second PC has Short range.
        self.assertTrue(quickening_storm_charged(activation.source,actor))
        self.assertFalse(quickening_storm_charged(activation.state,actor))
        self.assertIsNone(expected_quickening_storm_activation(activation.state))
        targets = steps_of(result,PcWarpedFormTargetProof)
        self.assertEqual(tuple(step.proof.request.target_id for step in targets),wave.target_ids)
        self.assertTrue(all(step.proof.result.state.conditions.has(Condition.STAGGERED) for step in targets))
        end, = steps_of(result,PcWarpedFormEndProof)
        attack = next(step for step in steps_of(result,PcAttackProof) if step.proof.request.actor_id==actor)
        cleanup, = steps_of(result,PcQuickeningStormCleanupProof)
        self.assertEqual(attack.proof.request.charge_movement,wave.charge)
        self.assertLess(result.steps.index(end),result.steps.index(attack))
        self.assertLess(result.steps.index(attack),result.steps.index(cleanup))
        self.assertTrue(cleanup.source.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(cleanup.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(cleanup.source.round_state,cleanup.state.round_state)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(activation.source,replace(wave,target_ids=('pc',)))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(activation.state,activation.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(attack.source,cleanup.proof)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_failed_long_charge_does_not_discharge(self):
        source = storm_battle(players=1,distance=RangedWeaponRange.LONG)
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(10))
        self.assertFalse(steps_of(result,PcQuickeningStormActivationProof))
        self.assertTrue(quickening_storm_charged(result.state,actor))

    def test_only_actual_magical_weapon_wound_after_discharge_recharges(self):
        from towr.domain.pc_melee_result_models import PcProfileWoundProof
        for kind, charged in (('sword',False),('sword_of_justice',True)):
            with self.subTest(kind=kind):
                source = storm_battle(kind,players=1,npc_toughness=1,npc_ws=1,pc_ws=8)
                actor = source.enemy_activation_order[0]
                result = run_native(self,source,Constant(1))
                ack, = steps_of(result,PcProfileWoundProof)
                self.assertGreater(ack.proof.source.current_wounds,ack.proof.source.previous_wounds)
                self.assertFalse(quickening_storm_charged(ack.source,actor))
                self.assertIs(quickening_storm_charged(ack.state,actor),charged)

    def test_lightning_blast_restores_next_charge_and_wave_wound_does_not_consume_extra_action(self):
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_magic_models import PcMagicEffectProof
        source = scenario_for(command_for(PcSpellId.LIGHTNING_BLAST,count=1))
        actor = source.enemy_activation_order[0]
        npc = replace(storm_battle().enemies[0].definition.generated_components,toughness=1,
            talents=(),weapon_skill=1,wound_limit=5)
        source = replace(source,max_rounds=2,enemies=(npc.participant(actor),),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION),
            facts=replace(source.facts,no_ambush=False))
        result = run_native(self,source,Constant(1))
        first,second = steps_of(result,PcQuickeningStormActivationProof)
        spell1,spell2 = steps_of(result,PcMagicEffectProof)
        self.assertEqual((first.source.round_state.round_number,second.source.round_state.round_number),(1,2))
        self.assertFalse(quickening_storm_charged(spell1.source,actor))
        self.assertTrue(quickening_storm_charged(spell1.state,actor))
        self.assertTrue(quickening_storm_charged(second.source,actor))
        self.assertFalse(quickening_storm_charged(second.state,actor))
        self.assertTrue(quickening_storm_charged(spell2.state,actor))
        first_target, second_target = steps_of(result,PcWarpedFormTargetProof)
        self.assertIsNone(first_target.proof.result.character_wound)
        self.assertIsNotNone(second_target.proof.result.character_wound)
        self.assertEqual(second_target.state.round_state,second_target.source.round_state)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_wave_defeat_of_charge_target_abandons_paid_slot_before_attack(self):
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.pc_quickening_storm_models import PcQuickeningStormChargeAbandonedProof
        from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
        source = storm_battle(players=1)
        actor = source.enemy_activation_order[0]
        npc = replace(source.enemies[0].definition.generated_components,injury_policy=TargetInjuryPolicy.MINION,
            brute_wounds=None,wound_limit=None)
        ailment = FaithAilment('storm-fever','gm:storm',FaithAilmentKind.DISEASE,
            frozenset((Condition.STAGGERED,)))
        context = FaithSceneContext('gm:storm',(),(),ailments=(FaithAilmentState('ally',(ailment,)),))
        source = replace(source,battlefield=replace(source.battlefield,faith_context=context),
            npc_allies=(npc.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'),npc_defeat_decisions=(
                MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)))
        result = run_native(self,source,Constant(10))
        activation, = steps_of(result,PcQuickeningStormActivationProof)
        ack, = steps_of(result,PcWarpedFormProfileProof)
        abandoned, = steps_of(result,PcQuickeningStormChargeAbandonedProof)
        wave = pc_melee_proof_event(activation.proof)
        proof = pc_melee_proof_event(abandoned.proof)
        self.assertEqual(wave.charge.target_id,'ally')
        self.assertTrue(pc_melee_proof_event(ack.proof).source.defeated)
        self.assertEqual(proof.activation_id,wave.activation_id)
        slot = abandoned.state.round_state.active_turn.action_slots[-1]
        self.assertTrue(slot.closed)
        self.assertFalse(slot.executed)
        self.assertEqual(slot.abandonment,proof.abandonment)
        self.assertFalse(steps_of(result,PcQuickeningStormCleanupProof))
        self.assertFalse(any(pc_melee_proof_event(step.proof).request.actor_id==actor
            for step in steps_of(result,PcAttackProof)))
        self.assertFalse(quickening_storm_charged(result.state,actor))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(abandoned.state,proof)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_wave_reaches_actual_attached_mount_in_victim_zone(self):
        from towr.domain.pc_mount_models import CombatMount
        source = storm_battle(players=1)
        source = replace(source,party=(replace(source.party[0],mount=CombatMount.HORSE),),
            facts=replace(source.facts,unmounted=False))
        result = run_native(self,source,Constant(10))
        activation, = steps_of(result,PcQuickeningStormActivationProof)
        self.assertEqual(pc_melee_proof_event(activation.proof).target_ids,('pc','pc:mount'))
        targets = steps_of(result,PcWarpedFormTargetProof)
        self.assertEqual(tuple(pc_melee_proof_event(step.proof).request.target_id for step in targets),
            ('pc','pc:mount'))

    def test_allied_brute_uses_the_same_paid_charge_and_clearance(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.resolution_models import TargetInjuryPolicy
        source = storm_battle(players=1)
        actor = source.enemy_activation_order[0]
        brute = source.enemies[0].definition.generated_components
        npc = replace(brute,injury_policy=TargetInjuryPolicy.MINION,brute_wounds=None,wound_limit=None)
        source = replace(source,battlefield=replace(source.battlefield,ambushing_side=CombatSide.PLAYERS_AND_ALLIES),
            enemies=(npc.participant(actor),),npc_allies=(brute.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'),player_side_activation_order=('ally','pc'),npc_defeat_decisions=(
                MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)))
        result = run_native(self,source,Constant(10))
        activation, = steps_of(result,PcQuickeningStormActivationProof)
        self.assertEqual(pc_melee_proof_event(activation.proof).actor_id,'ally')
        self.assertEqual(pc_melee_proof_event(activation.proof).target_ids,(actor,))
        cleanup, = steps_of(result,PcQuickeningStormCleanupProof)
        self.assertEqual(pc_melee_proof_event(cleanup.proof).actor_id,'ally')
        self.assertFalse(quickening_storm_charged(result.state,'ally'))
