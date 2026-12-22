"""Intrinsic Troll Hag abilities, using actual GM1.1 VII183 source and native owners."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.monstrosity_models import MonstrositySource,MonstrosityReactionKind
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind as Kind
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_melee_result_models import PcAttackProof,PcWoundCompletionProof,initial_pc_melee_state
from towr.domain.pc_monster_breath_models import MonsterBreathDeclaration,PcMonsterBreathProof
from towr.domain.pc_terrain_models import PcTerrainTraversalProof
from towr.domain.pc_troll_hag_models import (
    BIG_SMARTZ,TROLL_BRAINZ,WHIRLPOOL,TROLL_BRAINZ_RULE_ID,PcBigSmartz,PcWhirlpoolDragProof,
)
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.swamp_breath_models import TROLL_HAG_SWAMP_BREATH_RULE_ID
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


def scene(*,distance='medium',count=1,reason=3,rounds=1):
    source=magic_battle('sword',distance=distance,count=count,rounds=rounds,pc_ws=1,npc_ws=1)
    old=source.enemies[0]
    hag=replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=6,
        monstrosity=MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:hag',unwounded_casting_bonus=True),
        reason=reason,willpower=5,support=NpcSupportSource('gm:hag',spellcasting=Kind.TROLL_HAG,arcane_paraphernalia=True))
    return replace(source,enemies=(hag.participant(old.state.actor_id),*source.enemies[1:]),
        facts=replace(source.facts,no_ambush=False),battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))


def steps(result,kind):
    return tuple(step for step in result.steps if type(step.proof) is kind)


class TrollHagNativeTests(PcPreparedAssertions,TestCase):
    def test_mother_knows_best_uses_actual_intrinsic_countercast_once_and_rule_of_nine(self):
        from tests.integration.test_countercasting_native import counter_scene
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_countercasting_models import PcCountercastingProof, next_pc_countercasting_request
        source=counter_scene(enemies=1)
        enemy=source.enemies[0]
        npc=replace(enemy.definition.generated_components,talents=(),injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=6,monstrosity=MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:hag',
                unwounded_casting_bonus=True),support=NpcSupportSource('gm:hag',spellcasting=Kind.TROLL_HAG,
                arcane_paraphernalia=True))
        source=replace(source,enemies=(npc.participant(enemy.state.actor_id),))
        result=run_native(self,source,PrefixDice((1,1,1,9,10,10)))
        reaction,=steps(result,PcCountercastingProof)
        self.assertEqual(reaction.proof.request.wizard_level,2)
        self.assertEqual(reaction.proof.result.miscast_dice_added,1)
        self.assertEqual(reaction.proof.request.test.profile.base_dice,npc.reason)
        self.assertFalse(any(row.rule_id=='RULE-NPC-005:unwounded-casting'
            for row in reaction.proof.request.test.dice_modifiers))
        self.assertIsNone(next_pc_countercasting_request(reaction.state))

    def test_troll_brainz_has_actual_timed_distraction_and_unwounded_casting_dice(self):
        source=scene(distance='close')
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,TROLL_BRAINZ)
        self.assertEqual(tuple(effect.potency for effect in cast.targets.follow_ups),(4,))
        effect,=steps(result,PcMagicEffectProof)
        self.assertTrue(effect.state.participant('pc').injury.conditions.has(Condition.DISTRACTED))
        attack,=steps(result,PcAttackProof)
        self.assertEqual(tuple((row.rule_id,row.amount) for row in attack.proof.request.kernel_request.attack.attacker_test.dice_modifiers),
            ((TROLL_BRAINZ_RULE_ID,-1),))
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_big_smartz_removes_an_actual_troll_stupidity(self):
        source=scene(distance='extreme',reason=1,count=2)
        old=source.enemies[1]
        troll=replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3,
            brute_wounds=BruteWoundSource('gm:troll',stupidity=True))
        source=replace(source,enemies=(source.enemies[0],troll.participant(old.state.actor_id)))
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,BIG_SMARTZ)
        effect,=steps(result,PcMagicEffectProof)
        self.assertIs(type(effect.proof.result),PcBigSmartz)
        self.assertTrue(effect.proof.result.before.conditions.has(Condition.DISTRACTED))
        self.assertFalse(effect.proof.result.after.conditions.has(Condition.DISTRACTED))
        from towr.domain.pc_troll_stupidity_models import active_stupidity
        self.assertFalse(active_stupidity(result.state,old.state.actor_id))

    def test_whirlpool_failure_drags_along_actual_route_and_closes_displaced_charge(self):
        source=scene()
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id,WHIRLPOOL)
        traversal,=steps(result,PcTerrainTraversalProof)
        self.assertEqual(traversal.proof.request.traversal.minimum_successes,4)
        self.assertLess(traversal.proof.result.athletics_test_result.effective_successes,4)
        self.assertTrue(traversal.state.participant('pc').injury.conditions.has(Condition.PRONE))
        drag,=steps(result,PcWhirlpoolDragProof)
        self.assertEqual(drag.proof.crossing.spell_source_id,cast.source_id)
        self.assertEqual(drag.proof.battlefield.spatial.placement_for('pc').zone_id,cast.targets.selected_target_id)
        self.assertTrue(drag.proof.ends_charge)
        self.assertTrue(drag.state.round_state.active_turn.action_slots[-1].closed)
        self.assertFalse(steps(result,PcAttackProof))
        self.assertEqual(result.executed_actions,2)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(drag.state,drag.proof)
        with self.assertRaises(ValueError):
            replace(drag.proof,crossing=replace(drag.proof.crossing,minimum_successes=1))
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_whirlpool_failure_in_centre_is_actual_wound_without_fake_hazard(self):
        source=scene(distance='extreme')
        result=run_native(self,source,Constant(3))
        cast,=completed_casting_proofs(result.state.history)
        terrain,=steps(result,PcTerrainTraversalProof)
        self.assertEqual(terrain.proof.result.destination_zone_id,cast.targets.selected_target_id)
        self.assertTrue(terrain.state.participant('pc').injury.conditions.has(Condition.PRONE))
        effect,=steps(result,PcMagicEffectProof)
        self.assertIs(effect.proof.task.kind,PcMagicTaskKind.RANDOM_WOUND)
        self.assertEqual(effect.proof.task.hazard_cast_id,cast.source_id)
        wound,=steps(result,PcWoundCompletionProof)
        self.assertEqual(len(wound.state.participant('pc').injury.wounds),1)
        self.assertFalse(steps(result,PcWhirlpoolDragProof))
        self.assertFalse(steps(result,PcWeaponHazardProof))

    def test_swamp_breath_paid_zone_hazard_uses_endurance(self):
        source=scene()
        actor=source.enemy_activation_order[0]
        source=replace(source,battlefield=replace(source.battlefield,
            monster_breaths=(MonsterBreathDeclaration(actor,1,0,'gm:breath'),)))
        result=run_native(self,source,Constant(3))
        breath,=steps(result,PcMonsterBreathProof)
        self.assertEqual(breath.proof.rule_id,TROLL_HAG_SWAMP_BREATH_RULE_ID)
        self.assertEqual(tuple(row[0] for row in breath.proof.targets),('pc',))
        hazard,=steps(result,PcWeaponHazardProof)
        self.assertEqual(hazard.proof.request.exposure.rating,3)
        self.assertIs(hazard.proof.request.exposure.avoidance_skill,Skill.ENDURANCE)
        self.assertEqual(hazard.proof.request.event_id,breath.proof.id)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_big_smartz_removal_has_actual_morr_body_receipt(self):
        from tests.integration.test_pc_initial_morr_prayer import source as priest_source
        from tests.integration.test_pc_morr_combat import finish_turn,start_attack,commit
        from tests.helpers import SequenceRandom
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.faith_scene_models import FaithCreatureFact
        from towr.domain.faith_morr_magic_models import MorrBigSmartz
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_troll_stupidity_models import expected_troll_stupidity
        source=scene(distance='close',count=2,reason=1)
        old=source.enemies[1]
        troll=replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3,
            brute_wounds=BruteWoundSource('gm:troll',stupidity=True))
        priest=priest_source()
        member=replace(priest.party[0],target_priority=source.enemy_activation_order,defeat_decisions=source.party[0].defeat_decisions)
        context=replace(priest.battlefield.faith_context,creatures=tuple(
            FaithCreatureFact(actor,False) for actor in ('pc',*source.enemy_activation_order)))
        source=replace(source,party=(member,),enemies=(source.enemies[0],troll.participant(old.state.actor_id)),
            facts=replace(source.facts,no_ambush=True),battlefield=replace(source.battlefield,ambushing_side=None,faith_context=context))
        state=prepare_pc_melee_state(source)
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'pc',old.state.actor_id))
        state=PcMeleeStep(state,paid).state
        state=commit(state,expected_troll_stupidity(state))
        state=start_attack(finish_turn(state))
        # Exactly one Casting success limits the release to CV1.
        decisions=_Decisions()
        state=commit(state,resolve_reserved_pc_step(state,SequenceRandom((3,10)),decisions))
        while (proof:=resolve_pc_reaction_step(state,Constant(3),decisions)) is not None:
            state=commit(state,proof)
        ward,=state.morr_protections
        receipt,=tuple(entry for entry in ward.entries if type(entry) is MorrBigSmartz)
        self.assertTrue(receipt.previous_state.conditions.has(Condition.DISTRACTED))
        self.assertFalse(receipt.state.conditions.has(Condition.DISTRACTED))
        self.assertEqual(ward.state,state.enemy(old.state.actor_id).state.injury)

    def test_forced_whirlpool_route_uses_actual_water_hazard(self):
        from towr.domain.water_scene_models import (WaterScene,WaterZoneFact,WaterPassageFact,
            WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency)
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        source=scene()
        middle=source.facts.zone_id+':zone:0'
        water_zone=source.facts.zone_id+':zone:-1'
        water=WaterScene((WaterZoneFact('river','gm:river',water_zone,True),),(
            WaterPassageFact('enter','gm:enter',middle,water_zone,water_zone,True),),(
            WaterHazardFact('cold','gm:cold',water_zone,WaterHazardKind.OTHER_WATER,
                WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,Skill.ENDURANCE,1,False,(Condition.DRAINED,)),))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        result=run_native(self,source,Constant(3))
        native=tuple(pc_melee_proof_event(step.proof) for step in result.steps)
        drag,=tuple(proof for proof in native if type(proof) is PcWhirlpoolDragProof)
        hazard,=tuple(proof for proof in native if type(proof) is PcWaterHazardProof)
        continuation,=tuple(proof for proof in native if type(proof) is PcWaterRouteContinuationProof)
        self.assertTrue(drag.segment.paused_water)
        self.assertEqual(hazard.request.actor_id,'pc')
        self.assertTrue(hazard.result.avoided)
        self.assertEqual(continuation.battlefield.spatial.placement_for('pc').zone_id,water_zone)
        self.assertEqual(sum(type(proof) is PcTerrainTraversalProof for proof in native),1)

    def test_hag_source_rejects_non_monstrosity_or_missing_unwounded_bonus(self):
        source=scene()
        hag=source.enemies[0].definition.generated_components
        from towr.domain.pc_magic_actor_models import actor_wizard
        wizard=actor_wizard(initial_pc_melee_state(source),source.enemy_activation_order[0])
        self.assertEqual(wizard.wizard_level,2)
        self.assertEqual(set(wizard.memorised_spells),{BIG_SMARTZ,TROLL_BRAINZ,WHIRLPOOL})
        with self.assertRaises(ValueError):
            replace(hag,injury_policy=TargetInjuryPolicy.CHAMPION,monstrosity=None)
        with self.assertRaises(ValueError):
            replace(hag,monstrosity=replace(hag.monstrosity,unwounded_casting_bonus=False))
