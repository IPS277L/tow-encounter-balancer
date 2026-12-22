"""Actual Orc Boss war cry and paid Furious Charge source (GM1.1 VII164/180)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_mounted_monster_attack_series import mounted_attacker_battle
from tests.support.magic_weapon_battles import magic_battle, run_native
from towr.domain.attack_models import AttackOutcome
from towr.domain.condition_models import Condition
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event, build_pc_melee_attack
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_waaagh_models import (
    PcWaaaghProof, WAAAGH_RULE_ID, WYVERN_WAAAGH_RULE_ID, build_furious_charge_slot,
    waaagh_attack_test,
)
from towr.domain.turn_models import CombatSide
from towr.domain.test_models import InlineProfile, Skill, TestRequest, TestQuality
from towr.engine.pc_melee_runner import complete_pc_melee_step
from towr.rules.attack_action_execution import _validate_attack_action_slot
from towr.rules.charge_action_execution import CHARGE_MELEE_BONUS_RULE_ID
from towr.rules.turn_resolution import reserve_combat_action_slot


def boss_battle(*, players=2, rounds=1, distance='medium', orc=True):
    original = magic_battle('sword',players=players,rounds=rounds,npc_ws=5,pc_ws=1,distance=distance)
    old, = original.enemies
    npc = replace(old.definition.generated_components,
        support=NpcSupportSource('gm:boss',orc=orc,waaagh=True,furious_charge=True))
    return replace(original,enemies=(npc.participant(old.state.actor_id),),
        battlefield=replace(original.battlefield,ambushing_side=CombatSide.OPPOSITION),
        facts=replace(original.facts,no_ambush=False,all_opponents_close=distance=='close'))


def steps(result, kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class WaaaghNativeTests(TestCase):
    def test_once_per_battle_in_actual_committed_attack_and_no_invented_close(self):
        source = boss_battle(rounds=2)
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        cry, = steps(result,PcWaaaghProof)
        first, second = tuple(step for step in steps(result,PcAttackProof) if step.proof.request.actor_id==actor)
        self.assertEqual(cry.state.round_state,cry.source.round_state)
        self.assertEqual(cry.proof.attack_intent,first.proof.weapon_intent)
        self.assertIn(WAAAGH_RULE_ID,tuple(row.rule_id for row in first.proof.request.kernel_request.attack.attacker_test.quality_modifiers))
        self.assertNotIn(WAAAGH_RULE_ID,tuple(row.rule_id for row in second.proof.request.kernel_request.attack.attacker_test.quality_modifiers))
        self.assertTrue(first.proof.request.charge_movement is not None)
        self.assertIs(first.proof.execution.resolution.attack.outcome,AttackOutcome.HIT)
        self.assertIsNone(build_furious_charge_slot(first.state))  # Other enemy remains Short, even in same Zone.
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(cry.source,replace(cry.proof,zone_id='forged'))
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(cry.state,cry.proof)

    def test_actual_successful_charge_receipt_grants_only_different_close_in_proposed_geometry(self):
        source = boss_battle()
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        first, = tuple(step for step in steps(result,PcAttackProof) if step.proof.request.actor_id==actor)
        self.assertIsNone(build_furious_charge_slot(first.state))
        # A proposed physical geometry is not a fabricated live frame or an
        # alleged new journal action. It lets us isolate the Close rule with
        # the actual first paid Charge, Hit and unchanged action receipt.
        field = replace(first.state.battlefield,close_pairs=(*first.state.battlefield.close_pairs,(actor,'ally:1')))
        view = MorrPhysicalView(first.state,{'battlefield':field})
        request = build_furious_charge_slot(view)
        grant = request.furious_charge
        self.assertEqual(grant.successful_attack_id,first.proof.request.id)
        self.assertEqual(grant.first_execution,first.proof.execution.slot.execution)
        self.assertEqual((grant.first_target_id,grant.target_id),('pc','ally:1'))
        reserved = reserve_combat_action_slot(request)
        proposed = MorrPhysicalView(view,{'round_state':reserved.state})
        attack, _ = build_pc_melee_attack(proposed)
        self.assertEqual(attack.target_id,'ally:1')
        self.assertIsNone(attack.charge_movement)
        self.assertNotIn(CHARGE_MELEE_BONUS_RULE_ID,tuple(mod.rule_id for mod in attack.kernel_request.attack.attacker_test.dice_modifiers))
        self.assertIn(WAAAGH_RULE_ID,tuple(mod.rule_id for mod in attack.kernel_request.attack.attacker_test.quality_modifiers))
        _validate_attack_action_slot(attack)
        self.assertIsNone(build_furious_charge_slot(proposed))
        with self.assertRaises(ValueError):
            replace(grant,target_id=grant.first_target_id)
        # A miss in the same legal proposed geometry grants no extra slot.
        missed = run_native(self,source,Constant(10))
        failed, = tuple(step for step in steps(missed,PcAttackProof) if step.proof.request.actor_id==actor)
        field = replace(failed.state.battlefield,close_pairs=(*failed.state.battlefield.close_pairs,(actor,'ally:1')))
        self.assertIsNone(build_furious_charge_slot(MorrPhysicalView(failed.state,{'battlefield':field})))

    def test_wyvern_primary_and_tail_or_rider_bite_both_use_real_war_cry(self):
        for pc in (True,False):
            with self.subTest(pc=pc):
                source = mounted_attacker_battle(pc=pc)
                actor = 'pc' if pc else source.enemy_activation_order[0]
                result = run_native(self,source,Constant(10))
                cry, = steps(result,PcWaaaghProof)
                self.assertEqual(cry.proof.actor_id,actor)
                primary, = tuple(step for step in steps(result,PcAttackProof) if step.proof.request.actor_id==actor)
                follow, = tuple(step for step in steps(result,PcImmediateStrikeProof) if step.proof.request.actor_id==actor)
                primary_quality = primary.proof.request.kernel_request.attack.attacker_test.quality_modifiers
                self.assertEqual(primary_quality[0].rule_id,WAAAGH_RULE_ID if pc else WYVERN_WAAAGH_RULE_ID)
                follow_quality = follow.proof.request.kernel_request.attack.attacker_test.quality_modifiers
                self.assertEqual(follow_quality[0].rule_id,WYVERN_WAAAGH_RULE_ID)
                self.assertEqual(primary_quality[0].quality,TestQuality.GLORIOUS)
                self.assertEqual(follow_quality[0].quality,TestQuality.GLORIOUS)
                self.assertEqual(result.executed_actions,2)

    def test_glamourweave_exposure_retains_committed_attack_through_cry(self):
        from towr.domain.talisman_models import TalismanKind,TalismanSource
        source = boss_battle(players=1)
        source = replace(source,party=(replace(source.party[0],talisman=TalismanSource(TalismanKind.GLAMOURWEAVE)),))
        result = run_native(self,source,Constant(1))
        exposure, = steps(result,PcGlamourweaveProof)
        cry, = steps(result,PcWaaaghProof)
        attack = next(step for step in steps(result,PcAttackProof) if step.proof.request.actor_id==cry.proof.actor_id)
        self.assertLess(result.steps.index(exposure),result.steps.index(cry))
        self.assertLess(result.steps.index(cry),result.steps.index(attack))
        self.assertEqual((exposure.proof.intent,cry.proof.attack_intent),(attack.proof.weapon_intent,)*2)
        qualities = attack.proof.request.kernel_request.attack.attacker_test.quality_modifiers
        self.assertTrue(any(row.quality is TestQuality.GLORIOUS for row in qualities))
        self.assertTrue(any(row.quality is TestQuality.GRIM for row in qualities))

    def test_confirmed_orc_same_zone_only_non_drained_melee_brawn_receive_quality(self):
        original = magic_battle('staff',count=2,players=1,rounds=1,distance='close',npc_ws=5,pc_ws=1)
        bosses = tuple(replace(row.definition.generated_components,
            support=NpcSupportSource('gm:orc',orc=True,waaagh=index==0)).participant(row.state.actor_id)
            for index,row in enumerate(original.enemies))
        source = replace(original,enemies=bosses,
            battlefield=replace(original.battlefield,ambushing_side=CombatSide.OPPOSITION),
            facts=replace(original.facts,no_ambush=False))
        result = run_native(self,source,Constant(10))
        cry, = steps(result,PcWaaaghProof)
        actor=source.enemy_activation_order[1]
        state=cry.state
        test = TestRequest('test:real-orc',InlineProfile(3,3))
        self.assertIn(WAAAGH_RULE_ID,tuple(row.rule_id for row in waaagh_attack_test(state,actor,test,Skill.BRAWN).quality_modifiers))
        self.assertEqual(waaagh_attack_test(state,actor,test,Skill.SHOOTING),test)
        self.assertEqual(waaagh_attack_test(state,'pc',test,Skill.MELEE),test)
        self.assertEqual(waaagh_attack_test(result.state,actor,test,Skill.MELEE),test)
        # Proposed physical facts check scope without forging native evidence.
        enemy=state.enemy(actor)
        from towr.domain.pc_battlefield_models import with_actor_placement
        other_zone=next(zone for zone in state.battlefield.spatial.graph.zone_ids if zone!=cry.proof.zone_id)
        shifted=with_actor_placement(state.battlefield,actor,other_zone,close_to_ids=())
        self.assertEqual(waaagh_attack_test(MorrPhysicalView(state,{'battlefield':shifted}),actor,test,Skill.MELEE),test)
        drained=replace(enemy,state=replace(enemy.state,injury=replace(enemy.state.injury,
            conditions=enemy.state.injury.conditions.with_condition(Condition.DRAINED))))
        view=MorrPhysicalView(state,{'enemies':tuple(drained if row.state.actor_id==actor else row for row in state.enemies)})
        self.assertEqual(waaagh_attack_test(view,actor,test,Skill.MELEE),test)

    def test_actual_lost_voice_prevents_boss_cry(self):
        from tests.support.talent_sources import paid_talent
        from towr.domain.talent_catalog import TalentId
        from towr.domain.pc_magic_source_models import PcWizardProfile
        from towr.domain.pc_seance_models import PcInitialStolenVoice
        source=boss_battle(players=1)
        old, = source.enemies
        actor=old.state.actor_id
        npc=replace(old.definition.generated_components,reason=3,willpower=5,
            talents=(paid_talent(TalentId.WIZARD),),wizard=PcWizardProfile('human',1,('necromancy',),(),True))
        source=replace(source,enemies=(npc.participant(actor),),battlefield=replace(source.battlefield,
            initial_stolen_voices=(PcInitialStolenVoice('prior:voice',actor,'gm:voice'),)))
        result=run_native(self,source,Constant(1))
        self.assertFalse(steps(result,PcWaaaghProof))
        attack,=tuple(step for step in steps(result,PcAttackProof) if pc_melee_proof_event(step.proof).request.actor_id==actor)
        self.assertNotIn(WAAAGH_RULE_ID,tuple(row.rule_id for row in pc_melee_proof_event(attack.proof).request.kernel_request.attack.attacker_test.quality_modifiers))
