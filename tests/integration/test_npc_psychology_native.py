"""Confirmed NPC psychology sources, GM1.1 VII98/107/108/122."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_distract_native import distract_battle, first_step
from tests.integration.test_group_distract_native import battle as group_battle
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition, ConditionApplicationRequest, EffectClassification
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_distraction_models import PcDistractProof
from towr.domain.pc_group_distraction_models import PcGroupDistractProof
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_npc_psychology_models import (HEARD_IT_ALL_BEFORE_RULE_ID, LOOK_OUT_SIR_RULE_ID,
    LADYS_GRACE_RULE_ID, MARTIAL_PROWESS_RULE_ID, PARAGONS_RULE_ID)
from towr.domain.talent_catalog import TalentStatusTier
from towr.domain.talent_models import TalentOwnerFacts
from towr.rules.condition_effect_resolution import resolve_condition_application


def support_actor(source,index=0,**abilities):
    row = source.enemies[index]
    npc = replace(row.definition.generated_components,support=NpcSupportSource('gm:psychology',**abilities))
    return npc.participant(row.state.actor_id)


def attacks(result,actor):
    return tuple(step for step in result.steps if type(proof := pc_melee_proof_event(step.proof)) is PcAttackProof
        and proof.request.actor_id==actor)


def attack_rules(step):
    return tuple(row.rule_id for row in pc_melee_proof_event(step.proof).request.kernel_request.attack.attacker_test.quality_modifiers)


class NpcPsychologyTests(PcPreparedAssertions, TestCase):
    def test_ladys_grace_only_before_actual_own_first_turn(self):
        source = magic_battle('sword',rounds=2,players=1)
        actor = source.enemy_activation_order[0]
        source = replace(source,enemies=(support_actor(source,ladys_grace=True),))
        result = run_native(self,source,Constant(10))
        first,second = attacks(result,'pc')
        self.assertIn(LADYS_GRACE_RULE_ID,attack_rules(first))
        self.assertNotIn(LADYS_GRACE_RULE_ID,attack_rules(second))
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_look_out_sir_needs_lower_actual_status_and_actual_close(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
        for status,expected in ((TalentStatusTier.SILVER,True),(TalentStatusTier.GOLD,False),(None,False)):
            with self.subTest(status=status):
                source = magic_battle('sword',count=2)
                original, guard = source.enemies
                noble = replace(original.definition.generated_components,
                    talent_facts=TalentOwnerFacts(status=TalentStatusTier.GOLD),
                    support=NpcSupportSource('gm:noble',look_out_sir=True)).participant(original.state.actor_id)
                bodyguard = replace(guard.definition.generated_components,
                    talent_facts=None if status is None else TalentOwnerFacts(status=status)).participant(guard.state.actor_id)
                source = replace(source,enemies=(noble,bodyguard),battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG))
                result = run_native(self,source,Constant(10))
                first, = attacks(result,'pc')
                self.assertEqual(pc_melee_proof_event(first.proof).request.target_id,noble.state.actor_id)
                self.assertIs(LOOK_OUT_SIR_RULE_ID in attack_rules(first),expected)

    def test_martial_prowess_one_defence_die_for_unengaged_rank(self):
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec,with_actor_placement
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_generated_equipment import npc_protection_test
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
        from towr.domain.test_models import Skill
        source = magic_battle('sword',count=3)
        source = replace(source,enemies=tuple(support_actor(source,index,martial_prowess=True) for index in range(3)),
            battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG))
        front,*back = source.enemy_activation_order
        state = tactical_snapshot(source,'pc')
        def modifiers(state,skill):
            _,test = npc_protection_test(state,front,'pc','defend',attack_skill=skill)
            return tuple(row for row in test.dice_modifiers if row.rule_id==MARTIAL_PROWESS_RULE_ID)
        self.assertFalse(modifiers(state,Skill.MELEE))
        spatial = state.battlefield
        zone = spatial.spatial.placement_for(front).zone_id
        for actor in back:
            spatial = with_actor_placement(spatial,actor,zone)
        view = MorrPhysicalView(state,{'battlefield':spatial})
        self.assertEqual(tuple(row.amount for row in modifiers(view,Skill.MELEE)),(1,))
        self.assertFalse(modifiers(view,Skill.SHOOTING))

    def test_paragons_and_unbreakable_are_actual_specific_immunities(self):
        from towr.domain.pc_flagellant_policy_models import UNBREAKABLE_RULE_ID
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        for source_flags,conditions,rule_id in (({'paragons':True},(Condition.BROKEN,Condition.DISTRACTED),PARAGONS_RULE_ID),
                ({'unbreakable':True},(Condition.BROKEN,),UNBREAKABLE_RULE_ID)):
            with self.subTest(source_flags=source_flags):
                source = magic_battle('sword')
                enemy = support_actor(source,**source_flags)
                source = replace(source,enemies=(enemy,))
                state = initial_pc_melee_state(source)
                current = state.enemy(enemy.state.actor_id).state.injury.conditions
                self.assertEqual(frozenset(imm.condition for imm in current.immunities),frozenset(conditions))
                for condition in (Condition.BROKEN,Condition.DISTRACTED,Condition.STAGGERED):
                    effect = resolve_condition_application(ConditionApplicationRequest('test:symptom',current,
                        condition,'gm:physical',EffectClassification.UNCLASSIFIED))
                    self.assertEqual(effect.blocked,condition in conditions)
                    if effect.blocked:
                        self.assertEqual(effect.blocked_by_rule_id,rule_id)
                self.assert_same(source,factory=lambda _:Constant(10))

    def test_heard_it_all_before_grim_only_without_actual_bribe(self):
        for bribed in (False,True):
            with self.subTest(bribed=bribed):
                source = distract_battle()
                offer, = source.battlefield.distract_opportunities
                source = replace(source,enemies=(support_actor(source,heard_it_all_before=True),),
                    battlefield=replace(source.battlefield,distract_opportunities=(replace(offer,bribe_confirmed=bribed),)))
                step = first_step(source,PcDistractProof)
                test = pc_melee_proof_event(step.proof).execution.source_request.test.initiator
                self.assertEqual(HEARD_IT_ALL_BEFORE_RULE_ID in tuple(row.rule_id for row in test.quality_modifiers),not bribed)

    def test_heard_it_all_before_one_group_quality_and_per_recipient_bribe(self):
        source = group_battle(targets=(1,1))
        group, = source.battlefield.distract_opportunities
        source = replace(source,enemies=(support_actor(source,heard_it_all_before=True),source.enemies[1]))
        for bribed in (False,True):
            with self.subTest(bribed=bribed):
                changed=replace(group,audience=(replace(group.audience[0],bribe_confirmed=bribed),group.audience[1]))
                prepared=replace(source,battlefield=replace(source.battlefield,distract_opportunities=(changed,)))
                step = first_step(prepared,PcGroupDistractProof)
                proof = pc_melee_proof_event(step.proof)
                test = proof.execution.source_request.test
                self.assertEqual(HEARD_IT_ALL_BEFORE_RULE_ID in tuple(row.rule_id for row in test.quality_modifiers),not bribed)
                self.assertEqual(proof.effects[0].offer.bribe_confirmed,bribed)


    def test_paragons_blocks_stupidity_and_its_test_penalty_at_start(self):
        from tests.integration.test_brute_wound_bands import with_bands
        from towr.domain.brute_wound_models import BruteWoundSource
        from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof, active_stupidity
        from towr.domain.npc_effect_models import TrollStupidityOutcome
        source = with_bands(magic_battle('sword',npc_toughness=20),BruteWoundSource('gm:troll',stupidity=True))
        source = replace(source,enemies=(support_actor(source,paragons=True),))
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(10))
        start, = tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcTrollStupidityProof)
        proof = pc_melee_proof_event(start.proof)
        self.assertIs(proof.result.outcome,TrollStupidityOutcome.IMMUNE)
        self.assertTrue(proof.result.condition_application.blocked)
        self.assertEqual(proof.result.condition_application.blocked_by_rule_id,PARAGONS_RULE_ID)
        self.assertFalse(start.state.enemy(actor).state.injury.conditions.has(Condition.DISTRACTED))
        self.assertFalse(active_stupidity(start.state,actor))
        attack, = attacks(result,actor)
        self.assertFalse(any(mod.rule_id.endswith(':troll-stupidity') for mod in
            pc_melee_proof_event(attack.proof).request.kernel_request.attack.attacker_test.dice_modifiers))
        self.assert_same(source,factory=lambda _:Constant(10))
