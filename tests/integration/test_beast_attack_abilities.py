"""Composed NPC attack modifiers and actual voluntary Staggered price."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import run_native
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
from towr.domain.test_models import Skill, TestQuality
from towr.domain.turn_models import CombatSide


def battle(*,distance='close',**flags):
    from tests.support.pc_tactics_fixtures import automatic_source
    from tests.unit.test_talent_actor_source import npc
    from towr.domain.pc_battlefield_models import PcBattlefieldSpec
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
    source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,strength=1,toughness=20))
    old=source.enemies[0]
    creature=replace(npc(),weapon_skill=5,toughness=20,brawn=5,
        support=NpcSupportSource('gm:beast',**flags))
    from towr.domain.faith_scene_models import FaithSceneContext
    from towr.domain.minion_defeat_models import NpcDefeatDisposition
    context=(FaithSceneContext('gm:nearby',(),(),nearby_profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        if flags.get('charging_bull') else None)
    return replace(source,party=(member,),enemies=(creature.participant(old.state.actor_id),),
        facts=replace(source.facts,no_ambush=False,all_opponents_close=distance=='close',can_leave_zone=True),
        battlefield=PcBattlefieldSpec(R(distance),R.LONG,ambushing_side=CombatSide.OPPOSITION,faith_context=context))


class BeastAttackTests(TestCase):
    def test_paid_blood_rage_with_and_without_charge(self):
        for distance in ('close','medium'):
            with self.subTest(distance=distance):
                source=battle(distance=distance,blood_rage=True)
                actor=source.enemy_activation_order[0]
                result=run_native(self,source,Constant(1))
                rage,=tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcNpcBloodRageProof)
                self.assertEqual(rage.source.round_state,rage.state.round_state)
                self.assertTrue(rage.state.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
                step=next(step for step in result.steps if type(proof:=pc_melee_proof_event(step.proof)) is PcAttackProof
                    and proof.request.actor_id==actor)
                proof=pc_melee_proof_event(step.proof)
                self.assertEqual(proof.request.charge_movement is not None,distance=='medium')
                self.assertTrue(any(row.rule_id=='RULE-PROFILE-BEASTMEN-003:blood-rage' and row.amount==1
                    for row in proof.request.kernel_request.attack.attacker_test.dice_modifiers))

    def test_foe_render_glorious_from_actual_price(self):
        source=battle(foe_render=True)
        actor=source.enemy_activation_order[0]
        step=first_step(source,PcAttackProof,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
        attack=pc_melee_proof_event(step.proof).request.kernel_request.attack
        self.assertIn(TestQuality.GLORIOUS,tuple(row.quality for row in attack.attacker_test.quality_modifiers))
        self.assertTrue(step.source.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))

    def test_primal_modifiers_use_actual_skill_and_condition(self):
        from towr.domain.pc_npc_ability_models import pc_npc_attack_modifiers,pc_npc_outnumbering_modifier
        definition=battle(primal_rage=True,primal_spite=True,craven_opportunist=True).enemies[0].definition
        staggered=ConditionState().with_condition(Condition.STAGGERED)
        result=pc_npc_attack_modifiers(definition,staggered,target_conditions=staggered,
            attacker_wounds=0,skill=Skill.MELEE)
        self.assertEqual(sum(row.amount for row in result),2)
        result=pc_npc_attack_modifiers(definition,staggered,target_conditions=staggered,
            attacker_wounds=0,skill=Skill.SHOOTING)
        self.assertEqual(sum(row.amount for row in result),1)
        self.assertFalse(pc_npc_attack_modifiers(definition,staggered,target_conditions=ConditionState(),
            attacker_wounds=0,skill=Skill.SHOOTING))
        self.assertEqual(pc_npc_outnumbering_modifier(definition).amount,2)

    def test_devour_wound_modifier_is_one_before_actual_wound(self):
        from towr.domain.pc_npc_ability_models import pc_npc_wound_dice_modifiers
        from towr.domain.injury_models import ProfileInjuryState
        definition=battle(devour_the_fallen=True).enemies[0].definition
        target=ProfileInjuryState(0,3)
        self.assertFalse(pc_npc_wound_dice_modifiers(definition,target))
        staggered=ConditionState().with_condition(Condition.STAGGERED).with_condition(Condition.PRONE)
        modifiers=pc_npc_wound_dice_modifiers(definition,replace(target,wounds=1,conditions=staggered))
        self.assertEqual(tuple(row.amount for row in modifiers),(1,))

    def test_drunken_rampage_applies_one_real_stagger_before_attack(self):
        from towr.domain.pc_drunken_rampage_models import PcDrunkenRampageProof
        from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
        source=battle(distance='medium',drunken_rampage=True)
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        rampage,=tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcDrunkenRampageProof)
        price,=tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcWarpedFormTargetProof)
        attack=next(step for step in result.steps if type(row:=pc_melee_proof_event(step.proof)) is PcAttackProof
            and row.request.actor_id==actor)
        self.assertEqual(rampage.source.round_state,rampage.state.round_state)
        self.assertEqual(pc_melee_proof_event(rampage.proof).target_ids,('pc1',))
        self.assertTrue(price.state.participant('pc1').injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(price.state.participant('pc1').injury.wounds)
        self.assertLess(result.steps.index(price),result.steps.index(attack))

    def test_charging_bull_success_and_failure_paid_opposed_skill(self):
        from towr.domain.pc_charging_bull_models import ChargingBullDeclaration,PcChargingBullProof
        from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
        from towr.domain.injury_models import injury_wound_count
        source=battle(distance='medium',charging_bull=True)
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,
            charging_bulls=(ChargingBullDeclaration(actor,1,'arena:zone:0','gm:rampage'),)))
        for success in (True,False):
            with self.subTest(success=success):
                class Dice:
                    count=0
                    def randint(self,a,b):
                        self.count+=1
                        return (1 if success else 10) if self.count<=4 else (10 if success else 1)
                step=first_step(source,PcWarpedFormTargetProof,rng=Dice())
                activation,=tuple(event for row in step.source.history if type(event:=pc_melee_proof_event(row)) is PcChargingBullProof)
                self.assertEqual(activation.execution.test_result.winner.value,'initiator' if success else 'opponent')
                self.assertTrue(activation.execution.slot.executed)
                self.assertIs(activation.opposition_skill,Skill.ENDURANCE)
                self.assertEqual(step.proof.request.target_id,'pc1' if success else actor)
                self.assertEqual(injury_wound_count(step.proof.result.state),0)
                self.assertTrue(step.proof.result.state.conditions.has(Condition.STAGGERED))

    def test_charging_bull_current_json_replay_and_area(self):
        from towr.domain.pc_charging_bull_models import ChargingBullDeclaration,PcChargingBullProof
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        source=battle(charging_bull=True)
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,
            charging_bulls=(ChargingBullDeclaration(actor,1,'arena:zone:0','gm:rampage'),)))
        class Dice:
            count=0
            def randint(self,a,b):
                self.count+=1
                return 1 if self.count<=4 else 10
        result=run_native(self,source,Dice())
        activation,=tuple(event for row in result.steps if type(event:=pc_melee_proof_event(row.proof)) is PcChargingBullProof)
        self.assertEqual(activation.target_ids,('pc1',))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Dice())

    def test_charging_bull_failed_while_already_staggered_defeats_actor_through_actual_wave(self):
        from towr.domain.pc_charging_bull_models import ChargingBullDeclaration
        from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
        from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from tests.unit.test_ingestion_models import exposure
        source=battle(charging_bull=True)
        actor=source.enemy_activation_order[0]
        component=replace(source.enemies[0].definition.generated_components,endurance=3)
        source=replace(source,enemies=(component.participant(actor),),battlefield=replace(source.battlefield,
            charging_bulls=(ChargingBullDeclaration(actor,1,'arena:zone:0','gm:rampage'),),
            toxin_exposures=(exposure(target=actor,anchor_actor_id=actor,
                failure_conditions=(Condition.STAGGERED,),profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT),)))
        exposed=first_step(source,PcHazardStaggerProof,rng=Constant(10))
        self.assertTrue(pc_actor_injury(exposed.state,actor).conditions.has(Condition.STAGGERED))
        class Dice:
            count=0
            def randint(self,a,b):
                self.count+=1
                return 10 if self.count<=4 else 1
        defeated=first_step(source,PcWarpedFormProfileProof,before=exposed.state,rng=Dice())
        proof=pc_melee_proof_event(defeated.proof)
        self.assertEqual(proof.defeat_source.disposition,NpcDefeatDisposition.KNOCKED_OUT)
        self.assertTrue(pc_actor_injury(defeated.state,actor).defeated)
        self.assertIsNone(defeated.state.round_state.active_turn)
