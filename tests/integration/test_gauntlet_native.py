"""Actual Close-entry challenge, compelled combat and finite Gauntlet retrieval."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_battlefield_movement import Misses
from tests.support.magic_weapon_battles import magic_battle
from towr.domain.enchanted_item_models import EnchantedItems,GauntletChallenge,GauntletPickup
from towr.domain.pc_gauntlet_models import (
    GAUNTLET_RULE_ID,PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof,
    active_gauntlet_duels,expected_gauntlet_challenge,gauntlet_movement_keeps_close,
    gauntlet_pair_active,gauntlet_interference_test,
)
from towr.domain.pc_melee_result_models import PcAttackProof,PcMeleeStep,pc_melee_proof_event
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_give_ground_models import pc_give_ground_context
from towr.domain.test_models import TestQuality
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def events(result,kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


def npc_duel():
    source=magic_battle('sword_of_justice',npc_magic=True,count=2,rounds=2)
    enemy=source.enemies[0]
    npc=replace(enemy.definition.generated_components,enchanted_items=EnchantedItems(
        gauntlet=True,gauntlet_challenges=(GauntletChallenge('duel',1,'pc'),),
        gauntlet_pickups=(GauntletPickup('retrieve',2,enemy.state.actor_id),)))
    return replace(source,enemies=(npc.participant(enemy.state.actor_id),source.enemies[1]))


class GauntletNativeTests(TestCase):
    def test_paid_pickup_does_not_end_the_duel_or_remove_interference(self):
        source=npc_duel()
        result=run_pc_melee_scenario(source,Misses())
        challenge,=events(result,PcGauntletChallengeProof)
        pickup,=events(result,PcGauntletPickupProof)
        actor=source.enemy_activation_order[0]
        self.assertEqual(challenge.proof.actor_id,actor)
        self.assertEqual(challenge.proof.target_id,'pc')
        self.assertTrue(pickup.proof.result.slot.closed)
        self.assertEqual(pickup.proof.challenge_id,challenge.proof.id)
        self.assertTrue(gauntlet_pair_active(pickup.state,actor,'pc'))
        for step in events(result,PcAttackProof):
            modifiers=tuple(row.quality for row in step.proof.request.kernel_request.attack.attacker_test.quality_modifiers
                if row.rule_id==GAUNTLET_RULE_ID)
            if challenge.proof not in step.source.history:
                self.assertEqual(modifiers,())
            elif step.proof.request.actor_id in (actor,'pc'):
                self.assertEqual(modifiers,(TestQuality.GLORIOUS,))
            else:
                self.assertEqual(modifiers,(TestQuality.GRIM,))
        self.assertEqual(PcMeleeStep(challenge.source,challenge.proof).state,challenge.state)
        with self.assertRaises(ValueError):
            PcMeleeStep(challenge.source,replace(challenge.proof,zone_id='fake-zone'))
        with self.assertRaises(ValueError):
            PcMeleeStep(pickup.state,pickup.proof)

    def test_actual_entry_by_opponent_enables_reactive_declaration(self):
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
        source=npc_duel()
        source=replace(source,battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.SHORT),
            facts=replace(source.facts,all_opponents_close=False))
        result=run_pc_melee_scenario(source,Misses())
        step,=events(result,PcGauntletChallengeProof)
        self.assertIsNotNone(step.proof.entry_history_index)
        self.assertIs(type(step.source.history[step.proof.entry_history_index]),PcBattlefieldChargeProof)
        self.assertEqual(step.source.round_state.active_turn.actor_id,'pc')
        self.assertEqual(step.proof.actor_id,source.enemy_activation_order[0])

    def test_defeated_champion_ends_the_actual_duel(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.resolution_models import TargetInjuryPolicy
        source=magic_battle('sword_of_justice',rounds=3,pc_strength=7,npc_toughness=1,
            pc_ws=6,npc_ws=1)
        enemy=source.enemies[0]
        champion=replace(enemy.definition.generated_components,
            injury_policy=TargetInjuryPolicy.CHAMPION,endurance=2)
        source=replace(source,enemies=(champion.participant(enemy.state.actor_id),),
            party=(replace(source.party[0],enchanted_items=EnchantedItems(gauntlet=True,
                gauntlet_challenges=(GauntletChallenge('duel',1,enemy.state.actor_id),))),))
        result=run_pc_melee_scenario(source,PrefixDice((1,1,1,1,1,1)))
        self.assertIsNone(result.unsupported)
        challenge,=events(result,PcGauntletChallengeProof)
        ending,=events(result,PcGauntletEndProof)
        self.assertEqual(ending.proof.challenge_id,challenge.proof.id)
        self.assertEqual(ending.proof.defeated_body_ids,(enemy.state.actor_id,))
        self.assertFalse(active_gauntlet_duels(ending.state))
        with self.assertRaises(ValueError):
            PcMeleeStep(ending.source,replace(ending.proof,defeated_body_ids=('pc',)))

    def test_outside_wizard_rolls_the_actual_interfering_casting_grim(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.magic_weapon_battles import Threes
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        source=npc_duel()
        wizard_id=source.enemies[1].state.actor_id
        source=replace(source,enemies=(source.enemies[0],mage().participant(wizard_id)))
        result=run_pc_melee_scenario(source,Threes())
        self.assertIsNone(result.unsupported)
        casts=events(result,PcCastingTestProof)
        self.assertTrue(casts)
        for step in casts:
            self.assertEqual(step.proof.request.actor_id,wizard_id)
            self.assertIs(step.proof.execution.casting.test.trace.quality,TestQuality.GRIM)
            self.assertIn(GAUNTLET_RULE_ID,step.proof.execution.casting.test.trace.applied_rule_ids)

    def test_bilocation_requires_the_declared_actual_close_body(self):
        from tests.integration.test_initial_bilocation import seed,with_spells,unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        base=unmemorised(scenario(RangedWeaponRange.CLOSE))
        npc=npc_duel().enemies[0].definition.generated_components
        for body in (BilocationBody.FIRST,BilocationBody.SECOND):
            with self.subTest(body=body):
                wearer=replace(npc,enchanted_items=EnchantedItems(gauntlet=True,
                    gauntlet_challenges=(GauntletChallenge('duel',1,'pc1',target_body=body),)))
                source=with_spells(replace(base,enemies=(wearer.participant('minion1'),)),seed())
                result=run_pc_melee_scenario(source,Misses())
                self.assertIsNone(result.unsupported)
                challenges=events(result,PcGauntletChallengeProof)
                if body is BilocationBody.FIRST:
                    challenge,=challenges
                    self.assertEqual(challenge.proof.target_body_id,'pc1')
                else:
                    self.assertFalse(challenges)

    def test_arriving_wearer_can_challenge_from_the_actual_paid_close_entry(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        spec=offer.reinforcements[1]
        wearer=replace(spec.npc,enchanted_items=EnchantedItems(gauntlet=True,
            gauntlet_challenges=(GauntletChallenge('duel',1,'minion1'),)))
        spec=replace(spec,npc=wearer,arrival=replace(spec.arrival,close_actor_ids=('pc','minion1')))
        champion=replace(npc(),injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4).participant('minion1')
        source=replace(source,enemies=(champion,),battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        before=prepare_pc_melee_state(source)
        self.assertIsNone(expected_gauntlet_challenge(before))
        paid=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        proof=expected_gauntlet_challenge(paid)
        self.assertEqual(proof.actor_id,paid.reinforcements[0].source.actor_id)
        self.assertEqual(proof.entry_history_index,0)
        step=complete_pc_melee_step(paid,proof)
        self.assertEqual(len(active_gauntlet_duels(step.state)),1)

    def test_actual_close_cannot_be_broken_by_voluntary_route_or_give_ground(self):
        result=run_pc_melee_scenario(npc_duel(),Misses())
        first,=events(result,PcGauntletChallengeProof)
        state=first.state
        actor=first.proof.actor_id
        for mover,other in ((actor,'pc'),('pc',actor)):
            self.assertFalse(pc_give_ground_context(state,mover,other).can_leave)
            zone=state.battlefield.spatial.placement_for(mover).zone_id
            after=with_actor_placement(state.battlefield,mover,zone)
            self.assertFalse(gauntlet_movement_keeps_close(state,mover,after))
        outside=state.source.enemy_activation_order[1]
        attack=next(step.proof for step in events(result,PcAttackProof)
            if step.proof.request.actor_id==outside)
        test=attack.request.kernel_request.attack.attacker_test
        from towr.domain.test_models import TestRequest
        clean=TestRequest('unrelated',test.profile)
        self.assertEqual(gauntlet_interference_test(state,outside,(),clean),clean)
        self.assertEqual(gauntlet_interference_test(state,outside,(actor,),clean).quality_modifiers[0].quality,
            TestQuality.GRIM)
        self.assertEqual(gauntlet_interference_test(state,actor,('pc',),clean),clean)
