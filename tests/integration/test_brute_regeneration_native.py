"""Actual Brute Regeneration and Warped Form (GM1.1 VII182/187)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_initial_item_spells import prepared_sword, prior_item, SWORD, with_spells
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.brute_wound_models import BruteRegenerationKind, BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.npc_effect_models import TrollRegenerationOutcome
from towr.domain.pc_monster_regeneration_models import PcTrollRegenerationProof, regeneration_bank
from towr.domain.pc_warped_form_models import PcWarpedFormActivationProof, PcWarpedFormTargetProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


def mixed_wounds_source(kind):
    source = prepared_sword()
    old = source.enemies[0]
    npc = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.BRUTE,
        wound_limit=5, toughness=1, talents=(),
        brute_wounds=BruteWoundSource('gm:brute', regeneration=kind))
    member = source.party[0]
    source = replace(source, enemies=(npc.participant(old.state.actor_id),), max_rounds=2,
        party=(replace(member, pc=replace(member.pc,strength=10)),))
    return with_spells(source, prior_item(SWORD, 'pc', remaining=1,
        weapon_source_item_id=member.combat_equipment[0].id))


def dice():
    # One burning hit, successful extinguishing, one ordinary hit, then
    # a successful weak NPC attack against a failing defence.
    return PrefixDice((1,)*6)


def steps(result, kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class BruteRegenerationTests(PcPreparedAssertions, TestCase):
    def test_troll_cannot_heal_fire_and_removes_only_nonfire_after_second_wound(self):
        source = mixed_wounds_source(BruteRegenerationKind.TROLL)
        actor = source.enemies[0].state.actor_id
        result = run_native(self, source, dice())
        first, second = steps(result, PcTrollRegenerationProof)
        self.assertIs(pc_melee_proof_event(first.proof).result.outcome,
            TrollRegenerationOutcome.UNAVAILABLE_FIRE_WOUNDS)
        self.assertEqual(tuple(w.fire for w in regeneration_bank(second.source,actor).wounds),(True,False))
        self.assertIs(pc_melee_proof_event(second.proof).result.outcome,TrollRegenerationOutcome.HEALED)
        self.assertEqual(tuple(w.fire for w in regeneration_bank(second.state,actor).wounds),(True,))
        self.assertTrue(second.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.state,pc_melee_proof_event(second.proof))
        following = result.steps[result.steps.index(second)+1]
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,pc_melee_proof_event(following.proof))
        self.assert_same(source, factory=lambda _:dice())

    def test_warped_form_uses_only_nonfire_wound_and_waves_in_actual_close(self):
        source = mixed_wounds_source(BruteRegenerationKind.WARPED_FORM)
        actor = source.enemies[0].state.actor_id
        result = run_native(self, source, dice())
        activation, = steps(result,PcWarpedFormActivationProof)
        proof = pc_melee_proof_event(activation.proof)
        self.assertEqual(activation.source.round_state.round_number,2)
        self.assertEqual(proof.target_ids,('pc',))
        self.assertEqual(tuple(w.fire for w in regeneration_bank(activation.source,actor).wounds),(True,False))
        self.assertEqual(tuple(w.fire for w in regeneration_bank(activation.state,actor).wounds),(True,))
        self.assertTrue(activation.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        wave, = steps(result,PcWarpedFormTargetProof)
        self.assertEqual(pc_melee_proof_event(wave.proof).request.target_id,'pc')
        self.assert_same(source, factory=lambda _:dice())

    def test_warped_form_reaches_actual_attached_mount(self):
        from towr.domain.pc_mount_models import CombatMount
        source = magic_battle('sword',pc_strength=10,npc_toughness=1)
        npc = replace(source.enemies[0].definition.generated_components,injury_policy=TargetInjuryPolicy.BRUTE,
            wound_limit=3,brute_wounds=BruteWoundSource('gm:wave',regeneration=BruteRegenerationKind.WARPED_FORM))
        source = replace(source,enemies=(npc.participant(source.enemy_activation_order[0]),),
            party=(replace(source.party[0],mount=CombatMount.HORSE),),
            facts=replace(source.facts,unmounted=False))
        result = run_native(self,source,PrefixDice((1,)*10))
        activation, = steps(result,PcWarpedFormActivationProof)
        self.assertEqual(pc_melee_proof_event(activation.proof).target_ids,('pc','pc:mount'))
        targets = steps(result,PcWarpedFormTargetProof)
        self.assertEqual(tuple(pc_melee_proof_event(row.proof).request.target_id for row in targets),('pc','pc:mount'))
        self.assert_same(source,factory=lambda _:PrefixDice((1,)*10))

    def test_warped_form_reaches_two_frozen_bilocation_bodies(self):
        from tests.integration.test_initial_bilocation_buffs import caster_source
        from tests.integration.test_initial_bilocation import seed
        from towr.domain.pc_bilocation_combat import PcBilocationRevealProof
        source = caster_source()
        member = source.party[0]
        npc = replace(magic_battle('sword',npc_toughness=1).enemies[0].definition.generated_components,
            injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3,strength=1,brute_wounds=BruteWoundSource('gm:wave',regeneration=BruteRegenerationKind.WARPED_FORM))
        source = replace(source,enemies=(npc.participant(source.enemy_activation_order[0]),),max_rounds=1,
            party=(replace(member,pc=replace(member.pc,strength=10,toughness=20,weapon_skill=4)),))
        source = with_spells(source,seed(member.actor_id))
        result = run_native(self,source,PrefixDice((1,)*11))
        activation, = steps(result,PcWarpedFormActivationProof)
        proof = pc_melee_proof_event(activation.proof)
        self.assertEqual(len(proof.body_targets),2)
        targets = steps(result,PcWarpedFormTargetProof)
        self.assertEqual(len(targets),2)
        first, second = (pc_melee_proof_event(row.proof) for row in targets)
        reveal, = steps(result,PcBilocationRevealProof)
        self.assertEqual(first.request.bilocation_target,proof.body_targets[0][1])
        self.assertEqual(pc_melee_proof_event(reveal.proof).impact.target,first.request.bilocation_target)
        self.assertEqual(second.request.id,proof.activation_id+':target:'+proof.body_targets[1][0])
        self.assertIsNone(second.request.bilocation_target)
        self.assertFalse(second.request.target_state.conditions.has(Condition.STAGGERED))
        self.assertTrue(second.result.state.conditions.has(Condition.STAGGERED))
        self.assert_same(source,factory=lambda _:PrefixDice((1,)*11))

    def test_allied_brute_uses_same_actual_wound_and_own_end_phase(self):
        for kind, proof_type in ((BruteRegenerationKind.TROLL,PcTrollRegenerationProof),
                (BruteRegenerationKind.WARPED_FORM,PcWarpedFormActivationProof)):
            with self.subTest(kind=kind):
                source = magic_battle('sword',rounds=2,npc_toughness=20)
                old = source.enemies[0]
                npc, actor = old.definition.generated_components, old.state.actor_id
                brute = replace(npc,injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=2,toughness=1,
                    brute_wounds=BruteWoundSource('gm:ally',regeneration=kind))
                source = replace(source,enemies=(replace(npc,strength=10).participant(actor),),
                    npc_allies=(brute.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
                    enemy_target_priority=('ally','pc'),npc_defeat_decisions=(
                        MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                        MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)))
                result = run_native(self,source,Constant(1))
                healed, = steps(result,proof_type)
                self.assertEqual(pc_melee_proof_event(healed.proof).actor_id,'ally')
                self.assertEqual(healed.state.enemy('ally').state.injury.wounds,0)
                self.assertTrue(healed.state.enemy('ally').state.injury.conditions.has(Condition.STAGGERED))
                self.assertEqual(regeneration_bank(healed.state,'ally').wounds,())
                self.assert_same(source,factory=lambda _:Constant(1))
