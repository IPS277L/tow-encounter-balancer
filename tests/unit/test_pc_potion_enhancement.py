from dataclasses import replace
from random import Random
import unittest

from tests.support.pc_potion_scenarios import enhancement_source
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.pc_melee_scripted import ScriptedD10
from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import _pc_test, PcAttackProof
from towr.domain.pc_potion_models import (PcPotionRecoverProof, pc_effective_definition,
    pc_enhancement_available, pc_potion_horizon)
from towr.domain.pc_shield_models import pc_shield_resilience
from towr.domain.pc_tactical_models import select_pc_tactic
from towr.domain.potion_models import ConsumableItem, ConsumableKind
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_trial


class PcPotionEnhancementTests(unittest.TestCase):
    def test_three_initial_enhancements_execute_native_recover_without_changing_source(self):
        for characteristic in ('weapon_skill', 'strength', 'toughness'):
            with self.subTest(characteristic=characteristic):
                source = enhancement_source(characteristic)
                result = run_pc_melee_scenario(source, Random(42))
                used = tuple(step for step in result.steps if type(step.proof) is PcPotionRecoverProof)
                self.assertEqual(len(used), 1)
                step = used[0]
                self.assertEqual(step.proof.after.enhancements, (characteristic,))
                self.assertEqual(step.proof.after.potions[0].quantity, 1)
                self.assertEqual(source.party[0].consumables[0].quantity, 2)
                self.assertIsNotNone(step.proof.result.slot.execution)
                self.assertIn('RULE-MAGIC-ITEM-007:enhancement-potion', step.proof.applied_rule_ids)
                current = pc_effective_definition(step.state, 'pc1')
                self.assertEqual(getattr(current, characteristic), getattr(source.party[0].pc, characteristic)+1)
                if characteristic == 'weapon_skill':
                    self.assertEqual(_pc_test(step.state,'pc1','check',Skill.MELEE).profile.base_dice, 2)
                    self.assertEqual(_pc_test(step.state,'pc1','check',Skill.MELEE).profile.maximum_dice, 4)
                if characteristic == 'toughness':
                    self.assertEqual(pc_shield_resilience(step.state,'pc1').total, 4)
                if characteristic == 'strength':
                    attack = next(s.proof for s in result.steps if type(s.proof) is PcAttackProof
                        and s.proof.request.actor_id == 'pc1')
                    # Check the actual execution's bound damage, not only a UI number.
                    self.assertEqual(attack.request.kernel_request.attack.impact_spec.damage.base, 4)

    def test_agility_after_actual_hand_drop_does_not_pick_up_the_weapon_for_free(self):
        source = enhancement_source('agility', rounds=3)
        # Miss; first NPC inflicts Shaking Grip8 and drops the left-hand Staff;
        # remaining NPCs miss. Round2 drinks, round3 retrieves the Staff.
        values = [10,1] + [1,1,1,10,8,1] + [10]*12 + [10]*21 + [10]*12
        rng = ScriptedD10(values)
        result = run_pc_melee_scenario(source, rng)
        rng.assert_exhausted()
        step = next(s for s in result.steps if type(s.proof) is PcPotionRecoverProof)
        self.assertIsNone(step.proof.before.weapon_hand)
        self.assertIsNone(step.proof.after.weapon_hand)
        self.assertEqual(step.proof.after.enhancements, ('agility',))
        self.assertEqual(_pc_test(step.state,'pc1','check',Skill.ATHLETICS).profile.base_dice, 4)
        self.assertIsNotNone(result.state.participant('pc1').weapon_hand)

    def test_real_trial_counts_are_complete_and_each_trial_gets_its_own_supply(self):
        request = PcMeleeSimulationRequest(enhancement_source(), 42, 2)
        first = run_pc_melee_trial(request,0)
        again = run_pc_melee_trial(request,0)
        self.assertEqual(first, again)
        self.assertEqual(tuple((item.actor_id,item.item_id,item.count) for item in first.potion_use_counts),
            (('pc1','enhancement',1),))
        self.assertEqual(request.scenario.party[0].consumables[0].quantity, 2)

    def test_drained_keeps_the_characteristic_change_and_does_not_turn_it_into_bonus_dice(self):
        state = tactical_snapshot(enhancement_source())
        member = state.party[0]
        state = replace(state,party=(replace(member,enhancements=('weapon_skill',),
            injury=replace(member.injury,conditions=member.injury.conditions.with_condition(Condition.DRAINED))),))
        request = _pc_test(state,'pc1','drained',Skill.MELEE)
        self.assertEqual(request.profile.base_dice, 2)
        self.assertEqual(request.profile.maximum_dice, 4)
        self.assertEqual(request.profile.threshold, 1)
        self.assertFalse(any(item.amount>0 for item in request.dice_modifiers))

    def test_new_characteristics_feed_actual_prepared_tests_and_full_pool_caps(self):
        from tests.support.pc_ranged_scenarios import make_pc_ranged_scenario
        source = make_pc_ranged_scenario(ballistic_skill=2,initiative=2)
        member = source.party[0]
        source = replace(source, party=(replace(member, pc=replace(member.pc,
            throwing=4,ballistic_skill=2,awareness=4,reason=2,willpower=4,recall=4,
            fellowship=2,leadership=4,charm=4)),))
        for characteristic, skills in (
                ('initiative', (Skill.AWARENESS, Skill.DEXTERITY)),
                ('reason', (Skill.RECALL, Skill.WILLPOWER)),
                ('fellowship', (Skill.CHARM, Skill.LEADERSHIP)),
                ('ballistic_skill', (Skill.SHOOTING, Skill.THROWING))):
            with self.subTest(characteristic=characteristic):
                state = tactical_snapshot(source)
                member = state.party[0]
                state = replace(state, party=(replace(member, enhancements=(characteristic,)),))
                for skill in skills:
                    profile = _pc_test(state, 'pc1', 'boosted:test', skill).profile
                    self.assertEqual((profile.base_dice, profile.maximum_dice, profile.threshold),(3,6,4))
                self.assertEqual(source.party[0].pc.ballistic_skill, 2)
                self.assertEqual(source.party[0].pc.ranged.ballistic_skill, 2)

    def test_ranged_only_bs_is_a_real_characteristic(self):
        from tests.support.pc_ranged_scenarios import make_pc_ranged_scenario
        source = make_pc_ranged_scenario(ballistic_skill=2)
        state = tactical_snapshot(source)
        self.assertTrue(pc_enhancement_available(source.party[0].pc,'ballistic_skill'))
        state = replace(state,party=(replace(state.party[0],enhancements=('ballistic_skill',)),))
        pc = pc_effective_definition(state,'pc1')
        self.assertIsNone(pc.ballistic_skill)
        self.assertEqual(pc.ranged.ballistic_skill, 3)

    def test_actual_sunset_expires_effect_and_allows_second_paid_use(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        source = enhancement_source(rounds=7)
        source = replace(source,facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(R.CLOSE,R.LONG,environment_boundaries=(
                PcEnvironmentBoundary('sunset','gm:sunset',4,EnvironmentMoment.SUNSET),)))
        self.assertEqual(pc_potion_horizon(tactical_snapshot(source)),2)
        class Misses:
            def randint(self,low,high):
                return high
        result = run_pc_melee_scenario(source,Misses())
        used = tuple(step for step in result.steps if type(step.proof) is PcPotionRecoverProof)
        self.assertEqual(tuple(step.source.round_state.round_number for step in used),(1,4))
        expiry = next(step for step in result.steps if step.source.round_state.round_number==3
            and step.state.round_state.round_number==4)
        self.assertEqual(expiry.source.participant('pc1').enhancements,('weapon_skill',))
        self.assertEqual(expiry.state.participant('pc1').enhancements,())
        self.assertEqual(expiry.state.participant('pc1').potions[0].quantity,1)
        self.assertEqual(result.state.participant('pc1').potions,())
        self.assertEqual(source.party[0].consumables[0].quantity,2)

    def test_actual_strength_enhancement_expires_and_restores_armour_burden(self):
        from towr.domain.armour_models import ArmourLoadout,BodyArmour
        from towr.domain.pc_elemental_weather_models import EnvironmentMoment,PcEnvironmentBoundary
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        source = enhancement_source('strength',rounds=7)
        member = source.party[0]
        source = replace(source,party=(replace(member,pc=replace(member.pc,strength=2,armour_bonus=2),
            armour=ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY)),),
            facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(R.CLOSE,R.LONG,environment_boundaries=(
                PcEnvironmentBoundary('sunset','gm:sunset',4,EnvironmentMoment.SUNSET),)))
        class Misses:
            def randint(self,low,high):
                return high
        result = run_pc_melee_scenario(source,Misses())
        uses = [step for step in result.steps if type(step.proof) is PcPotionRecoverProof]
        self.assertEqual(len(uses),2)
        for step in uses:
            self.assertTrue(step.proof.before.injury.conditions.has(Condition.BURDENED))
            self.assertFalse(step.proof.after.injury.conditions.has(Condition.BURDENED))
        expiry = next(step for step in result.steps if step.source.round_state.round_number==3
            and step.state.round_state.round_number==4)
        self.assertTrue(expiry.state.participant('pc1').injury.conditions.has(Condition.BURDENED))

    def test_reason_potion_is_actually_drunk_before_casting(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.attack_models import ResilienceProfile
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        source = magic_scenario(reason=1,willpower=5,rounds=3,spells=(PcSpellId.LIGHTNING_BLAST,))
        resilience = ResilienceProfile(6)
        enemies = tuple(replace(enemy,definition=replace(enemy.definition,resilience=resilience),
            state=replace(enemy.state,current_resilience=resilience)) for enemy in source.enemies)
        source = replace(source,enemies=enemies,party=(replace(source.party[0],consumables=(
            ConsumableItem('reason',ConsumableKind.ENHANCEMENT,1,'reason'),)),))
        class Misses:
            def randint(self,low,high):
                return high
        result = run_pc_melee_scenario(source,Misses())
        potion = next(step for step in result.steps if type(step.proof) is PcPotionRecoverProof)
        cast = next(step for step in result.steps if type(step.proof) is PcCastingTestProof)
        self.assertEqual(potion.source.round_state.round_number,1)
        self.assertEqual(cast.source.round_state.round_number,2)
        self.assertEqual(pc_effective_definition(cast.source,'pc1').reason,2)
        self.assertEqual(len(cast.proof.execution.casting.test.trace.initial_values),2)

    def test_actual_ranged_boost_for_shot_and_reload(self):
        from tests.unit.test_pc_ranged_advice import ranged_source
        from towr.domain.attack_models import ResilienceProfile
        from towr.domain.pc_ranged_models import PcRangedReloadProof
        class Misses:
            def randint(self,low,high):
                return high
        for characteristic in ('ballistic_skill','initiative'):
            with self.subTest(characteristic=characteristic):
                source = ranged_source(rounds=4,bs=1,initiative=1,dexterity=5)
                enemy = source.enemies[0]
                resilience = ResilienceProfile(7)
                source = replace(source,party=(replace(source.party[0],consumables=(
                    ConsumableItem('boost',ConsumableKind.ENHANCEMENT,1,characteristic),)),),
                    enemies=(replace(enemy,definition=replace(enemy.definition,resilience=resilience),
                        state=replace(enemy.state,current_resilience=resilience)),))
                result = run_pc_melee_scenario(source,Misses())
                use = next(step for step in result.steps if type(step.proof) is PcPotionRecoverProof)
                self.assertEqual(use.source.round_state.round_number,1)
                if characteristic == 'ballistic_skill':
                    shot = next(step.proof for step in result.steps if type(step.proof) is PcAttackProof
                        and step.proof.request.actor_id=='pc1')
                    profile = shot.request.kernel_request.attack.attacker_test.profile
                else:
                    reload = next(step.proof for step in result.steps if type(step.proof) is PcRangedReloadProof)
                    profile = reload.request.dexterity_test.profile
                self.assertEqual((profile.base_dice,profile.maximum_dice),(2,4))

    def test_fellowship_potion_feeds_actual_declared_distract(self):
        from tests.integration.test_distract_native import distract_battle
        from towr.domain.pc_distraction_models import PcDistractProof
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        source = distract_battle()
        member = source.party[0]
        source = replace(source,max_rounds=4,party=(replace(member,pc=replace(member.pc,
            weapon_skill=1,melee=1,fellowship=1),consumables=(
                ConsumableItem('fel',ConsumableKind.ENHANCEMENT,1,'fellowship'),)),),
            battlefield=replace(source.battlefield,distract_opportunities=(
                replace(source.battlefield.distract_opportunities[0],round_number=2),)))
        class Misses:
            def randint(self,low,high):
                return high
        result = run_pc_melee_scenario(source,Misses())
        use = next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcPotionRecoverProof)
        distract = next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcDistractProof)
        self.assertEqual(use.source.round_state.round_number,1)
        self.assertEqual(distract.source.round_state.round_number,2)
        proof = pc_melee_proof_event(distract.proof)
        profile = proof.execution.source_request.test.initiator.profile
        self.assertEqual((profile.base_dice,profile.maximum_dice),(2,4))

    def test_bilocation_self_recover_spends_one_shared_potion_for_both_bodies(self):
        from tests.integration.test_initial_bilocation_buffs import caster_source
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from towr.domain.pc_bilocation_models import PcBilocationTurn,BilocationBody
        from towr.domain.pc_bilocation_combat import PcBilocationChannelStart,PcBilocationChannelEnd
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        source = caster_source()
        source = with_spells(source,seed('pc'))
        body = source.battlefield.bilocations[0]
        member = source.party[0]
        source = replace(source,max_rounds=3,battlefield=replace(source.battlefield,bilocations=(
            replace(body,turns=tuple(PcBilocationTurn(i,BilocationBody.FIRST) for i in range(1,4))),)),
            party=(replace(member,pc=replace(member.pc,weapon_skill=1,melee=1),consumables=(
                ConsumableItem('shared',ConsumableKind.ENHANCEMENT,1,'weapon_skill'),)),))
        class Misses:
            def randint(self,low,high):
                return high
        result = run_pc_melee_scenario(source,Misses())
        uses = [step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcPotionRecoverProof]
        self.assertEqual(len(uses),1)
        use = uses[0]
        start = next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcBilocationChannelStart)
        end = next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcBilocationChannelEnd)
        self.assertLess(len(start.state.history),len(use.state.history))
        self.assertLess(len(use.state.history),len(end.state.history))
        self.assertEqual(end.state.participant('pc').potions,())
        self.assertEqual(pc_effective_definition(end.state,'pc').weapon_skill,2)

    def test_once_per_characteristic_across_item_ids_and_no_wasted_final_turn(self):
        source = enhancement_source()
        extra = ConsumableItem('second',ConsumableKind.ENHANCEMENT,3,'weapon_skill')
        source = replace(source,party=(replace(source.party[0],consumables=(*source.party[0].consumables,extra)),))
        result = run_pc_melee_scenario(source,Random(42))
        self.assertEqual(sum(type(s.proof) is PcPotionRecoverProof for s in result.steps),1)
        self.assertIsNone(select_pc_tactic(tactical_snapshot(enhancement_source(rounds=1))).potion)


if __name__ == '__main__':
    unittest.main()
