"""Rough Shove, the actual paid follow-up and Mighty Throw (GM1.1 VII103)."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.monstrosity_models import MonstrosityNaturalAttack
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_natural_combat_models import NpcNaturalCombatSource
from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID,OGRE_THROW_RULE_ID
from towr.domain.pc_ogre_combat_models import OgreChargeGrant
from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_proof_event
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide


def battle(*,distance='medium'):
    source=magic_battle('staff',npc_magic=True,count=1,distance=distance,pc_strength=1,pc_ws=1)
    actor=source.enemy_activation_order[0]
    npc=source.enemies[0].definition.generated_components
    npc=replace(npc,weapon_skill=3,melee=4,strength=5,toughness=5,brawn=4,
        injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3,brute_wounds=BruteWoundSource('gm:ogre',
            speed=MovementSpeed.FAST,wounded_speed=MovementSpeed.NORMAL),
        natural_combat=NpcNaturalCombatSource('gm:ogre',(MonstrosityNaturalAttack('rough_shove',Skill.BRAWN,0,
            rough_shove=True),),MovementSpeed.FAST,1,usable_hands=True,fearsome=True))
    return replace(source,enemies=(npc.participant(actor),),facts=replace(source.facts,no_ambush=False),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


class OgreCombatTests(TestCase):
    def test_paid_charge_shove_prone_then_other_weapon_same_target(self):
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        source=battle()
        actor=source.enemy_activation_order[0]
        result=run_pc_melee_scenario(source,Constant(1))
        first,second=tuple(event for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is PcAttackProof
            and event.request.actor_id==actor)
        self.assertEqual(first.request.kernel_request.attack.impact_spec.rule_id,OGRE_SHOVE_RULE_ID)
        self.assertIsNotNone(first.request.charge_movement)
        self.assertTrue(first.execution.resolution.target_state.conditions.has(Condition.PRONE))
        self.assertFalse(first.execution.resolution.target_state.wounds)
        self.assertIs(type(second.execution.slot.furious_charge),OgreChargeGrant)
        self.assertIsNotNone(second.weapon_intent.attack_use.primary)
        self.assertIsNone(second.request.charge_movement)
        self.assertEqual(first.request.target_id,second.request.target_id)

    def test_mighty_throw_actual_prior_stagger_wound_prone_and_route(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
        from towr.domain.pc_giant_models import PcGiantThrowProof
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.ogre_models import OgreThrowDeclaration
        source=battle(distance='close')
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,
            toxin_exposures=(exposure(target='pc',anchor_actor_id=actor,failure_conditions=(Condition.STAGGERED,)),),
            ogre_throws=(OgreThrowDeclaration(actor,1,'arena:zone:2','gm:throw'),)))
        exposed=first_step(source,PcHazardStaggerProof,rng=Constant(10))
        self.assertTrue(pc_actor_injury(exposed.state,'pc').conditions.has(Condition.STAGGERED))
        step=first_step(source,PcAttackProof,before=exposed.state,rng=Constant(1),matches=lambda row:row.request.actor_id==actor)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.request.kernel_request.attack.impact_spec.rule_id,OGRE_THROW_RULE_ID)
        self.assertTrue(proof.execution.resolution.target_state.conditions.has(Condition.PRONE))
        self.assertIsNotNone(proof.execution.resolution.character_wound)
        thrown=first_step(source,PcGiantThrowProof,before=step.state,rng=Constant(1))
        proof=pc_melee_proof_event(thrown.proof)
        self.assertEqual(proof.rule_id,OGRE_THROW_RULE_ID)
        self.assertIsNone(proof.on_top_actor_id)
        self.assertEqual(thrown.state.battlefield.spatial.placement_for('pc').zone_id,'arena:zone:2')

        # A complete run uses actual first-roll failures for the declared
        # exposure and successes thereafter; reference and prepared agree.
        from tests.support.magic_weapon_battles import run_native
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        class Dice:
            count=0
            def randint(self,a,b):
                self.count+=1
                return 10 if self.count<=source.party[0].pc.toughness else 1
        result=run_native(self,source,Dice())
        self.assertTrue(any(type(pc_melee_proof_event(step.proof)) is PcGiantThrowProof for step in result.steps))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Dice())

    def test_native_json_replay_and_prepared(self):
        from tests.support.magic_weapon_battles import run_native
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        source=battle()
        result=run_native(self,source,Constant(1))
        self.assertTrue(any(type(event.execution.slot.furious_charge) is OgreChargeGrant for step in result.steps
            if type(event:=pc_melee_proof_event(step.proof)) is PcAttackProof))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))

    def test_complete_book_ogre_loadouts(self):
        from towr.domain.book_natural_creature_sources import imperial_ogre_creature_source
        from towr.domain.pc_reinforcement_arrival_models import validate_reinforcement_creature_execution_source
        from tests.unit.test_faith_reinforcement_json import spec,parse,validator
        from towr.adapters._faith_reinforcement_json import reinforcements_document
        for pistol in (False,True):
            card=imperial_ogre_creature_source('gm:ogre',pistol=pistol)
            validate_reinforcement_creature_execution_source(card)
            equipped,shove=card.definition.attacks
            self.assertEqual((equipped.test_profile.base_dice,equipped.test_profile.threshold,equipped.damage.base),
                (3,2,5) if pistol else (2,4,8))
            self.assertEqual((shove.skill,shove.test_profile.base_dice,shove.test_profile.threshold),(Skill.BRAWN,5,4))
            self.assertEqual(card.definition.resilience.total,6)
            specs=(spec(identifier='ogre',npc=card),)
            wire=reinforcements_document(specs)
            validator().validate(wire)
            self.assertEqual(parse(wire),specs)

    def test_mighty_throw_mounted_rider_dismounts_before_actual_route(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
        from towr.domain.pc_giant_models import PcGiantThrowProof
        from towr.domain.pc_mount_models import CombatMount,pc_is_mounted
        from towr.domain.ogre_models import OgreThrowDeclaration
        source=battle(distance='close')
        actor=source.enemy_activation_order[0]
        source=replace(source,party=(replace(source.party[0],mount=CombatMount.HORSE),),
            facts=replace(source.facts,unmounted=False),battlefield=replace(source.battlefield,
                toxin_exposures=(exposure(target='pc',anchor_actor_id=actor,failure_conditions=(Condition.STAGGERED,)),),
                ogre_throws=(OgreThrowDeclaration(actor,1,'arena:zone:2','gm:throw'),)))
        exposed=first_step(source,PcHazardStaggerProof,rng=Constant(10))
        thrown=first_step(source,PcGiantThrowProof,before=exposed.state,rng=Constant(1))
        self.assertFalse(pc_is_mounted(thrown.source,'pc'))
        self.assertEqual(thrown.state.battlefield.spatial.placement_for('pc').zone_id,'arena:zone:2')
