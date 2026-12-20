"""Platter fire protection retains the causal source of each physical body."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_bilocation_combat import hostile_weapon_scenario
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_throwing_weapon_execution import battle, Threes
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.pc_bilocation_combat import (PcBilocationAppearance, bilocation_body_targets,
    bilocation_body_view)
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.pc_extinguish_models import PcExtinguishProof
from towr.domain.pc_formal_spell_scene_models import PcFireZone
from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_platter_models import PlatterDiner, PlatterOfPeace, platter_fire_rating
from towr.domain.pc_weapon_area_models import ABLAZE_HAZARD_RULE_ID, PcWeaponHazardProof
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def fire_steps(result, actor):
    return tuple(step for step in result.steps if type(step.proof) is PcWeaponHazardProof
        and step.proof.request.actor_id == actor
        and step.proof.request.exposure.rule_id == ABLAZE_HAZARD_RULE_ID)


class PlatterFireTests(PcPreparedAssertions, TestCase):
    def test_inherited_ignition_and_extinguishing_stay_with_actual_bodies(self):
        base = hostile_weapon_scenario('oil_flask',rounds=2)
        igniter = base.enemy_activation_order[0]
        meal = PlatterOfPeace('meal','gm:dining',(PlatterDiner(igniter,2),
            PlatterDiner('pc1',2,body=BilocationBody.FIRST),
            PlatterDiner('pc1',2,body=BilocationBody.SECOND)))
        source = replace(base,facts=replace(base.facts,no_ambush=False),
            battlefield=replace(base.battlefield,ambushing_side=CombatSide.OPPOSITION,
                platter_of_peace=meal))
        result = run_pc_melee_scenario(source,Constant(1))
        appearance, = tuple(step for step in result.steps if type(step.proof) is PcBilocationAppearance)
        self.assertTrue(appearance.proof.bodies.first.conditions.has(Condition.ABLAZE))
        self.assertTrue(appearance.proof.bodies.second.conditions.has(Condition.ABLAZE))
        self.assertEqual(len(fire_steps(result,'pc1')),2)
        self.assertTrue(all(step.source.round_state.round_number == 1 for step in fire_steps(result,'pc1')))
        recovered, = tuple(step for step in result.steps if type(step.proof) is PcExtinguishProof)
        self.assertTrue(recovered.proof.result.resolution.removed)
        ratings = {}
        for placement, body in bilocation_body_targets(recovered.state,'pc1').items():
            conditions = bilocation_body_view(recovered.state,body).party[0].injury.conditions
            ratings[body.body_id] = (conditions.has(Condition.ABLAZE),
                platter_fire_rating(recovered.state,'pc1',conditions,body=body))
        self.assertEqual(sorted(ratings.values()),[(False,0),(True,0)])
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_environmental_fire_of_same_rating_is_not_cancelled(self):
        base = battle('oil_flask',rounds=2,distance='medium')
        igniter, target = base.pc_activation_order[0],base.enemy_activation_order[0]
        enemy = replace(base.enemies[0].definition.generated_components,endurance=4,toughness=10)
        meal = PlatterOfPeace('meal','gm:dining',(PlatterDiner(igniter,2),PlatterDiner(target,2)))
        # A separate environmental exposure applies ordinary Ablaze after
        # the oil hit, even though its aggregate rating remains two.
        fire = PcFireZone('fire',0,'gm:fire',PettyHazard(Skill.ENDURANCE,30,False,
            (Condition.ABLAZE,),(PettyHazardTrigger.ENTRY,PettyHazardTrigger.TURN_END)))
        source = replace(base,enemies=(enemy.participant(target),),
            battlefield=replace(base.battlefield,platter_of_peace=meal,fire_zones=(fire,)))
        result = run_pc_melee_scenario(source,Threes())
        repeated = tuple(step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.target_id == target
            and getattr(step.proof.result,'condition',None) is Condition.ABLAZE
            and step.proof.result.was_already_present)
        self.assertTrue(repeated)
        self.assertEqual(tuple(step.source.round_state.round_number for step in fire_steps(result,target)),(1,2))
        second = fire_steps(result,target)[1]
        self.assertEqual(second.proof.request.exposure.rating,2)
        self.assert_same(source,factory=lambda seed:Threes())

    def test_stronger_diner_ignition_leaves_independent_lower_magical_rating(self):
        from tests.integration.test_instant_formal_spells import scenario_for, command_for
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_initial_material_models import PcInitialBurningActor

        base = scenario_for(command_for(PcSpellId.SPONTANEOUS_COMBUSTION,count=1))
        actor, target = base.pc_activation_order[0],base.enemy_activation_order[0]
        npc = replace(base.enemies[0].definition.generated_components,athletics=2,endurance=4,toughness=10)
        meal = PlatterOfPeace('meal','gm:dining',(PlatterDiner(actor,2),PlatterDiner(target,2)))
        source = replace(base,max_rounds=2,enemies=(npc.participant(target),),
            battlefield=replace(base.battlefield,platter_of_peace=meal,
                initial_burning_actors=(PcInitialBurningActor(target,1,'gm:past'),)))
        dice = [1]*3 + [10]*2 + [1]*100
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first, second = fire_steps(result,target)
        self.assertEqual((first.proof.request.exposure.rating,second.proof.request.exposure.rating),(3,1))
        self.assertEqual(second.source.enemy(target).state.injury.conditions.magical_fire_hazard_rating,3)
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_inherited_ignition_survives_actual_reveal_without_new_harm(self):
        from towr.domain.pc_bilocation_combat import PcBilocationRevealProof, surviving_bilocation_target

        base = hostile_weapon_scenario('oil_flask',rounds=2)
        igniter = base.enemy_activation_order[0]
        member = replace(base.party[0],pc=replace(base.party[0].pc,endurance=1))
        meal = PlatterOfPeace('meal','gm:dining',(PlatterDiner(igniter,2),
            PlatterDiner('pc1',2,body=BilocationBody.FIRST),
            PlatterDiner('pc1',2,body=BilocationBody.SECOND)))
        source = replace(base,party=(member,),facts=replace(base.facts,no_ambush=False),
            battlefield=replace(base.battlefield,ambushing_side=CombatSide.OPPOSITION,
                platter_of_peace=meal))
        result = run_pc_melee_scenario(source,Constant(2))
        reveal, = tuple(step for step in result.steps if type(step.proof) is PcBilocationRevealProof)
        self.assertNotEqual(reveal.proof.impact.target.body_id,'pc1')
        self.assertTrue(all(step.source.round_state.round_number == 1 for step in fire_steps(result,'pc1')))
        survivor = surviving_bilocation_target(result.state,'pc1')
        self.assertEqual(survivor.body_id,'pc1')
        conditions = result.state.party[0].injury.conditions
        self.assertTrue(conditions.has(Condition.ABLAZE))
        self.assertEqual(platter_fire_rating(result.state,'pc1',conditions,body=survivor),0)
        self.assert_same(source,factory=lambda seed:Constant(2))
