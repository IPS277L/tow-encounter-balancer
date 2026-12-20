"""Actual shared meal protects its diners and ends at the declared round."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_hail_arrow_native import hail_source,shots
from tests.support.magic_weapon_battles import magic_battle
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.attack_models import AttackOutcome
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_magic_models import spell_plan
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, prepare_pc_melee_state
from towr.domain.pc_platter_models import (
    PLATTER_RULE_ID, PlatterOfPeace, PlatterDiner, PlatterEndReason,
    platter_prevents_violence,
)
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def with_meal(source,ids,*,end=None,reason=None):
    meal = PlatterOfPeace('meal','gm:dining',tuple(PlatterDiner(actor) for actor in ids),end,reason)
    return replace(source,battlefield=replace(source.battlefield,platter_of_peace=meal))


class PlatterNativeTests(PcPreparedAssertions, TestCase):
    def test_both_sides_automatically_fail_until_meal_ends(self):
        original=magic_battle('staff',rounds=2)
        source=with_meal(original,(*original.pc_activation_order,*original.enemy_activation_order),
            end=2,reason=PlatterEndReason.REMOVED)
        result=run_pc_melee_scenario(source,Constant(1))
        attempts=tuple(step for step in result.steps if type(step.proof) is PcAttackProof)
        first_round=tuple(step for step in attempts if step.source.round_state.round_number==1)
        self.assertEqual({step.proof.request.actor_id for step in first_round},
            set((*source.pc_activation_order,*source.enemy_activation_order)))
        for step in first_round:
            attack=step.proof.execution.resolution.attack
            self.assertIs(attack.outcome,AttackOutcome.MISS)
            self.assertIn(PLATTER_RULE_ID,attack.attacker_test.trace.applied_rule_ids)
            self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
            request=step.proof.request
            kernel=request.kernel_request
            invalid=replace(request,kernel_request=replace(kernel,attack=replace(kernel.attack,
                attacker_test=replace(kernel.attack.attacker_test,automatic_failure_rule_id=None))))
            with self.assertRaises((ValueError,TypeError)):
                PcMeleeStep(step.source,replace(step.proof,request=invalid))
        self.assertTrue(any(step.source.round_state.round_number==2 and
            step.proof.request.kernel_request.attack.attacker_test.automatic_failure_rule_id is None
            for step in attempts))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_hail_arrow_hits_outsider_without_harming_other_diner(self):
        original=hail_source(players=2,count=1,distance='short',npc_toughness=3,pc_toughness=3)
        source=with_meal(original,original.pc_activation_order)
        result=run_pc_melee_scenario(source,Constant(3))
        shot,=shots(result)
        self.assertEqual(shot.proof.hail_arrow.target_ids,original.enemy_activation_order)
        self.assertEqual(result.state.participant(source.party[1].actor_id).daily_wounds.wound_count,0)
        self.assert_same(source,factory=lambda seed:Constant(3))

    def test_hostile_spell_plan_excludes_diner_and_allows_outsider(self):
        from tests.integration.test_c26_npc_magic_native import mage
        original=magic_battle('staff',players=2,count=1,distance='short')
        enemy=original.enemy_activation_order[0]
        source=with_meal(replace(original,enemies=(mage().participant(enemy),)),
            (enemy,original.pc_activation_order[0]))
        state=prepare_pc_melee_state(source)
        choice=spell_plan(state,enemy,3,only_spell=PcSpellId.LIGHTNING_BLAST,
            lore_id='elementalism',target_priority=(original.pc_activation_order[0],))
        self.assertIsNone(choice.spell)
        choice=spell_plan(state,enemy,3,only_spell=PcSpellId.LIGHTNING_BLAST,
            lore_id='elementalism',target_priority=(original.pc_activation_order[1],))
        self.assertEqual(choice.targets,(original.pc_activation_order[1],))
        result=run_pc_melee_scenario(source,Constant(1))
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        casts=tuple(cast for cast in completed_casting_proofs(result.state.history) if cast.targets is not None)
        self.assertTrue(casts)
        self.assertTrue(all(original.pc_activation_order[0] not in
            tuple(effect.target_id for effect in cast.targets.follow_ups) for cast in casts))

    def test_fireball_area_freezes_only_unprotected_targets(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        original=magic_battle('staff',players=2,count=1,distance='short',pc_toughness=3)
        enemy=original.enemy_activation_order[0]
        wizard=mage()
        wizard=replace(wizard,reason=8,willpower=10,wizard=replace(wizard.wizard,
            lores=('battle_magic',),memorised_spells=(PcSpellId.FIREBALL,)))
        from towr.domain.turn_models import CombatSide
        original=replace(original,facts=replace(original.facts,no_ambush=False),
            battlefield=replace(original.battlefield,ambushing_side=CombatSide.OPPOSITION))
        source=with_meal(replace(original,enemies=(wizard.participant(enemy),)),
            (enemy,original.pc_activation_order[0]))
        result=run_pc_melee_scenario(source,Constant(1))
        casts=tuple(cast for cast in completed_casting_proofs(result.state.history)
            if cast.spell_id is PcSpellId.FIREBALL)
        self.assertTrue(casts)
        self.assertNotIn(original.pc_activation_order[0],tuple(
            effect.target_id for cast in casts for effect in cast.targets.follow_ups))
        self.assertIn(original.pc_activation_order[1],tuple(
            effect.target_id for cast in casts for effect in cast.targets.follow_ups))

    def test_existing_oil_ignition_from_diner_cannot_harm_new_diner(self):
        from tests.integration.test_throwing_weapon_execution import battle,Threes
        from towr.domain.condition_models import Condition
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,ABLAZE_HAZARD_RULE_ID
        from towr.domain.pc_platter_models import platter_fire_rating
        original=battle('oil_flask',rounds=2,distance='medium')
        enemy=replace(original.enemies[0].definition.generated_components,
            endurance=4,toughness=10)
        original=replace(original,enemies=(enemy.participant(original.enemy_activation_order[0]),))
        actor=original.pc_activation_order[0]
        target=original.enemy_activation_order[0]
        meal=PlatterOfPeace('meal','gm:dining',(PlatterDiner(actor,2),PlatterDiner(target,2)))
        source=replace(original,battlefield=replace(original.battlefield,platter_of_peace=meal))
        result=run_pc_melee_scenario(source,Threes())
        checks=tuple(step for step in result.steps if type(step.proof) is PcWeaponHazardProof
            and step.proof.request.exposure.rule_id==ABLAZE_HAZARD_RULE_ID)
        self.assertTrue(checks)
        self.assertTrue(all(step.source.round_state.round_number==1 for step in checks))
        burning=next(step.state for step in result.steps if step.state.round_state.round_number==2
            and step.state.enemy(target).state.injury.conditions.has(Condition.ABLAZE))
        self.assertEqual(platter_fire_rating(burning,target,burning.enemy(target).state.injury.conditions),0)

    def test_prayer_blazing_sun_excludes_protected_diner(self):
        from tests.integration.test_pc_blazing_prayer import two_player_suns,flash
        from towr.domain.condition_models import Condition
        source=with_meal(two_player_suns(),('pc','second'))
        state=flash(prepare_pc_melee_state(source),'pc')
        self.assertFalse(state.participant('second').injury.conditions.has(Condition.BLINDED))
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))

    def test_only_declared_bilocation_diner_is_protected_from_area_harm(self):
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_spatial_spells import unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario,steps
        from towr.domain.pc_bilocation_combat import PcBilocationRevealProof
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.enchanted_item_models import EnchantedItems,HailArrowUse
        base=unmemorised(scenario(RangedWeaponRange.MEDIUM,damage=1))
        ranged=hail_source(npc=True,count=1)
        npc=ranged.enemies[0].definition.generated_components
        npc=replace(npc,enchanted_items=EnchantedItems(hail_arrows=(
            HailArrowUse('arrow',1,npc.weapons[0].id,'pc1',target_body=BilocationBody.SECOND),)))
        member=replace(base.party[0],pc=replace(base.party[0].pc,toughness=3))
        field=replace(base.battlefield,bilocations=(replace(base.battlefield.bilocations[0],
            second_zone_id='arena:zone:0'),),
            platter_of_peace=PlatterOfPeace('meal','gm:dining',(
                PlatterDiner('pc1',body=BilocationBody.FIRST),PlatterDiner('minion1'))))
        source=with_spells(replace(base,party=(member,),enemies=(npc.participant('minion1'),),
            npc_ranged_policies=(replace(ranged.npc_ranged_policies[0],actor_id='minion1'),),
            battlefield=field),seed())
        result=run_pc_melee_scenario(source,Constant(3))
        step,=shots(result)
        self.assertEqual(step.proof.hail_arrow.target_ids,(step.proof.request.target_id,))
        reveal,=steps(result,PcBilocationRevealProof)
        self.assertNotEqual(reveal.proof.impact.target.body_id,'pc1')
        self.assertEqual(result.state.participant('pc1').daily_wounds.wound_count,0)
