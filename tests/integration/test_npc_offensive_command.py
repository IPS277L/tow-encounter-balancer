"""Offensive command abilities through actual paid attacks (GM1.1 VII101/124/164)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_npc_psychology_native import support_actor, attacks, attack_rules
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.pc_npc_command_models import (FOR_THE_ORDER_RULE_ID,PASS_SENTENCE_RULE_ID,FIGHT_DIRTY_RULE_ID,
    offensive_command_test,pass_sentence_wound_modifiers)
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.test_models import DiceModifier,Skill,TestProfile,TestRequest


class OffensiveCommandTests(PcPreparedAssertions, TestCase):
    def test_for_order_actual_charge_and_ordinary_attack(self):
        for distance in ('short','close'):
            with self.subTest(distance=distance):
                source=magic_battle('sword',distance=distance,pc_ws=1,npc_ws=5)
                actor=source.enemy_activation_order[0]
                source=replace(source,enemies=(support_actor(source,for_the_order=True),),
                    battlefield=replace(source.battlefield,ambushing_side=source.enemies[0].state.side),
                    facts=replace(source.facts,no_ambush=False,can_leave_zone=True))
                result=run_native(self,source,Constant(10))
                step,=attacks(result,actor)
                self.assertEqual(step.proof.request.charge_movement is not None,distance=='short')
                self.assertEqual(FOR_THE_ORDER_RULE_ID in attack_rules(step),distance=='short')
                self.assert_same(source,factory=lambda _:Constant(10))

    def test_fight_dirty_replaces_actual_approved_outnumbering(self):
        for approved in (True,False):
            with self.subTest(approved=approved):
                source=magic_battle('sword',count=2)
                actor=source.enemy_activation_order[0]
                source=replace(source,enemies=(support_actor(source,fight_dirty=True),source.enemies[1]),
                    facts=replace(source.facts,outnumbering_bonus_approved=approved))
                result=run_native(self,source,Constant(10))
                step,=attacks(result,actor)
                self.assertEqual(FIGHT_DIRTY_RULE_ID in attack_rules(step),approved)
                self.assertFalse(any(mod.rule_id=='RULE-COMBAT-007:outnumbering' for mod in
                    step.proof.request.kernel_request.attack.attacker_test.dice_modifiers))

    def test_pass_sentence_bound_to_character_wound_and_profile(self):
        source=magic_battle('sword',npc_magic=True,pc_toughness=1)
        actor=source.enemy_activation_order[0]
        source=replace(source,enemies=(support_actor(source,pass_sentence=True),))
        result=run_native(self,source,Constant(10))
        step,=attacks(result,actor)
        self.assertIn(PASS_SENTENCE_RULE_ID,tuple(m.rule_id for m in step.proof.request.kernel_request.wound_dice_modifiers))
        self.assert_same(source,factory=lambda _:Constant(10))
        state=initial_pc_melee_state(source)
        self.assertEqual(pass_sentence_wound_modifiers(state,'pc'),())
        self.assertEqual(pass_sentence_wound_modifiers(state,actor)[0].amount,1)
