"""One paid Cooler Heads Prevail action and actual Distracted sources (GM1.1 VII104)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_cooler_heads_models import CoolerHeadsUse, PcCoolerHeadsActionProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof, active_stupidity
from towr.domain.npc_effect_models import TrollStupidityOutcome
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


def cooler_heads_battle(*, leadership=4, explicit=False, rounds=1):
    source = magic_battle('sword',rounds=rounds,count=1)
    original = source.enemies[0]
    npc = original.definition.generated_components
    speaker = replace(npc,fellowship=4,leadership=leadership,support=NpcSupportSource('gm:brewguard',cooler_heads=True))
    troll = replace(npc,injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=4,
        brute_wounds=BruteWoundSource('gm:troll',stupidity=True))
    actor = original.state.actor_id
    allies=(speaker.participant('guard',side=CombatSide.PLAYERS_AND_ALLIES),
        troll.participant('troll1',side=CombatSide.PLAYERS_AND_ALLIES),
        troll.participant('troll2',side=CombatSide.PLAYERS_AND_ALLIES))
    decisions=tuple(decision for ally in allies for decision in (
        MinionDefeatDecision(ally.state.actor_id,actor,NpcDefeatDisposition.KNOCKED_OUT,True),
        MinionDefeatDecision(actor,ally.state.actor_id,NpcDefeatDisposition.KNOCKED_OUT,True)))
    use = (CoolerHeadsUse('order','gm:order','guard',1,('troll2','troll1')),) if explicit else ()
    return replace(source,npc_allies=allies,player_side_activation_order=('guard','troll1','troll2','pc'),
        enemy_target_priority=('guard','troll1','troll2','pc'),npc_defeat_decisions=decisions,
        battlefield=replace(source.battlefield,cooler_heads_uses=use))


def events(result,kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class CoolerHeadsTests(PcPreparedAssertions, TestCase):
    def test_paid_leadership_removes_stupidity_from_actual_two_trolls(self):
        source = cooler_heads_battle(explicit=True)
        result = run_native(self,source,Constant(1))
        action, = events(result,PcCoolerHeadsActionProof)
        proof = pc_melee_proof_event(action.proof)
        self.assertEqual(proof.target_ids,('troll2','troll1'))
        self.assertEqual(proof.execution.test_result.effective_successes,4)
        self.assertTrue(proof.execution.slot.executed)
        for target in proof.target_ids:
            self.assertTrue(action.source.enemy(target).state.injury.conditions.has(Condition.DISTRACTED))
            self.assertFalse(action.state.enemy(target).state.injury.conditions.has(Condition.DISTRACTED))
            self.assertEqual(action.source.enemy(target).state.injury.wounds,0)
        suppressions = [pc_melee_proof_event(step.proof) for step in events(result,PcTrollStupidityProof)
            if pc_melee_proof_event(step.proof).result.outcome is TrollStupidityOutcome.REMOVED_BY_LEADERSHIP]
        self.assertEqual({proof.actor_id for proof in suppressions},{'troll1','troll2'})
        self.assertFalse(active_stupidity(result.state,'troll1'))
        self.assertFalse(active_stupidity(result.state,'troll2'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(action.state,proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(action.source,replace(proof,effects=tuple(reversed(proof.effects))))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_failed_leadership_spends_action_and_keeps_stupidity(self):
        source = cooler_heads_battle()
        result = run_native(self,source,Constant(10))
        action, = events(result,PcCoolerHeadsActionProof)
        proof = pc_melee_proof_event(action.proof)
        self.assertEqual(proof.execution.test_result.effective_successes,0)
        self.assertEqual(proof.target_ids,())
        self.assertTrue(proof.execution.slot.executed)
        self.assertTrue(active_stupidity(result.state,'troll1'))
        self.assertTrue(active_stupidity(result.state,'troll2'))

    def test_one_success_removes_only_first_declared_target(self):
        from tests.integration.test_casting_window_native import PrefixDice
        source = cooler_heads_battle(explicit=True)
        result = run_native(self,source,PrefixDice((1,10,10,10)))
        action, = events(result,PcCoolerHeadsActionProof)
        proof = pc_melee_proof_event(action.proof)
        self.assertEqual(proof.execution.test_result.effective_successes,1)
        self.assertEqual(proof.target_ids,('troll2',))
        self.assertFalse(active_stupidity(result.state,'troll2'))
        self.assertTrue(active_stupidity(result.state,'troll1'))


def bilocated_cooler_heads(*,body_choices,leadership_dice=4,second_zone=1):
    from tests.integration.test_initial_bilocation import seed
    from tests.integration.test_initial_battle_spells import with_spells
    from tests.integration.test_initial_spatial_spells import unmemorised
    from tests.integration.test_pc_bilocation_combat import scenario
    from tests.integration.test_c26_npc_magic_native import mage
    from towr.domain.pc_formal_spell_scene_models import PcFireZone
    from towr.domain.pc_improvised_spell_models import PettyHazard,PettyHazardTrigger
    from towr.domain.pc_cooler_heads_models import CoolerHeadsBodyTarget
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.test_models import Skill
    source=unmemorised(scenario(RangedWeaponRange.MEDIUM,damage=1))
    member,=source.party
    member=replace(member,pc=replace(member.pc,endurance=1))
    enemy=replace(mage(champion=True),wizard=None,talents=()).participant('minion1')
    guard=replace(mage(),wizard=None,talents=(),fellowship=leadership_dice,leadership=4,endurance=2,
        support=NpcSupportSource('gm:guard',cooler_heads=True)).participant('guard',side=CombatSide.PLAYERS_AND_ALLIES)
    source=replace(source,party=(member,),enemies=(enemy,),npc_allies=(guard,),
        player_side_activation_order=('pc1','guard'),enemy_target_priority=('pc1','guard'),
        npc_defeat_decisions=(MinionDefeatDecision('minion1','guard',NpcDefeatDisposition.KNOCKED_OUT,True),))
    fact,=source.battlefield.bilocations
    hazard=PettyHazard(Skill.ENDURANCE,15,False,(Condition.DISTRACTED,),triggers=(PettyHazardTrigger.TURN_END,))
    use=() if body_choices is None else (CoolerHeadsUse('cool','gm:cool','guard',1,('pc1',),
        tuple(CoolerHeadsBodyTarget('pc1',body) for body in body_choices)),)
    source=replace(source,battlefield=replace(source.battlefield,bilocations=(replace(fact,
        second_zone_id=f'arena:zone:{second_zone}'),),fire_zones=tuple(
            PcFireZone(f'gm:dust:{zone}',zone,'gm:dust',hazard) for zone in (0,second_zone)),cooler_heads_uses=use))
    return with_spells(source,seed())


class CoolerHeadsBilocationTests(PcPreparedAssertions, TestCase):
    def test_explicit_parked_body_removes_only_that_recipient(self):
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_bilocation_combat import bilocation_body_targets,bilocation_body_view
        from towr.domain.pc_actor_models import pc_actor_injury
        source=bilocated_cooler_heads(body_choices=(BilocationBody.SECOND,))
        result=run_native(self,source,Constant(1))
        action,=events(result,PcCoolerHeadsActionProof)
        proof=pc_melee_proof_event(action.proof)
        effect,=proof.effects
        self.assertNotEqual(effect.target.body.body_id,'pc1')
        self.assertTrue(effect.previous_injury.conditions.has(Condition.DISTRACTED))
        self.assertFalse(effect.injury.conditions.has(Condition.DISTRACTED))
        conditions={body.body_id:pc_actor_injury(bilocation_body_view(action.state,body),'pc1').conditions
            for body in bilocation_body_targets(action.state,'pc1').values()}
        self.assertTrue(conditions['pc1'].has(Condition.DISTRACTED))
        self.assertFalse(conditions[effect.target.body.body_id].has(Condition.DISTRACTED))
        self.assertEqual(action.state.battlefield,action.source.battlefield)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_one_success_per_body_in_explicit_order(self):
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_bilocation_combat import bilocation_body_targets,bilocation_body_view
        from towr.domain.pc_actor_models import pc_actor_injury
        source=bilocated_cooler_heads(body_choices=(BilocationBody.SECOND,BilocationBody.FIRST),leadership_dice=1)
        result=run_native(self,source,Constant(1))
        action,=events(result,PcCoolerHeadsActionProof)
        proof=pc_melee_proof_event(action.proof)
        self.assertEqual(len(proof.selection.targets),2)
        self.assertEqual(proof.execution.test_result.effective_successes,1)
        effect,=proof.effects
        self.assertNotEqual(effect.target.body.body_id,'pc1')
        for body in bilocation_body_targets(action.state,'pc1').values():
            conditions=pc_actor_injury(bilocation_body_view(action.state,body),'pc1').conditions
            self.assertEqual(conditions.has(Condition.DISTRACTED),body.body_id=='pc1')

    def test_default_counts_both_physical_bodies_separately(self):
        source=bilocated_cooler_heads(body_choices=None)
        result=run_native(self,source,Constant(1))
        action,=events(result,PcCoolerHeadsActionProof)
        proof=pc_melee_proof_event(action.proof)
        self.assertEqual(len(proof.effects),2)
        self.assertEqual(proof.target_ids,('pc1','pc1'))
        self.assertTrue(all(not effect.injury.conditions.has(Condition.DISTRACTED) for effect in proof.effects))
