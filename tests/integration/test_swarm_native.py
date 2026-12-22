"""Actual Swarm extermination, attacks and area harm (GM1.1 VII134/160)."""
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_hail_arrow_native import hail_source
from tests.integration.test_throwing_weapon_execution import battle as throwing_battle
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.attack_models import AttackOutcome
from towr.domain.condition_models import Condition
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_swarm_models import SwarmStrikeGrant
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
from towr.domain.protection_models import UnopposedReason
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.swarm_models import SwarmSource,SwarmDefeatKind
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import complete_pc_melee_step


def swarms(source, *, threshold=5, toughness=None):
    npcs=[]
    for row in source.enemies:
        npc=row.definition.generated_components
        npc=replace(npc,injury_policy=TargetInjuryPolicy.MINION,wound_limit=None,
            swarm=SwarmSource(threshold,'gm:swarm'),
            toughness=npc.toughness if toughness is None else toughness)
        npcs.append(npc.participant(row.state.actor_id))
    return replace(source,enemies=tuple(npcs))


def attacks(result):
    return tuple(step for step in result.steps
        if type(pc_melee_proof_event(step.proof)) is PcAttackProof)


class SwarmNativeTests(PcPreparedAssertions, TestCase):
    def test_paid_unopposed_tests_accumulate_across_contributors_without_wounds(self):
        source=swarms(magic_battle('sword',players=2,rounds=1),threshold=7)
        target=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(1))
        paid=attacks(result)
        self.assertEqual(len(paid),2)
        for step in paid:
            proof=step.proof
            resolution=proof.execution.resolution
            self.assertIs(resolution.attack.outcome,AttackOutcome.EXTERMINATION)
            self.assertIsNone(resolution.attack.defender_test)
            self.assertEqual(proof.protection.unopposed_reasons,(UnopposedReason.SWARM_EXTERMINATION,))
            self.assertIsNone(resolution.profile_wound)
            self.assertIsNone(resolution.stagger)
            self.assertEqual(resolution.follow_ups,())
            self.assertEqual(resolution.target_state.wounds,0)
            self.assertEqual(resolution.target_state.conditions.conditions,frozenset())
        first,second=(step.proof.execution.resolution.swarm_extermination for step in paid)
        self.assertEqual(second.previous_progress,first.progress)
        injury=result.state.enemy(target).state.injury
        self.assertTrue(injury.defeated and injury.swarm_progress.completed)
        self.assertIs(injury.defeat_cause.kind,SwarmDefeatKind.EXTERMINATION)
        self.assertEqual(tuple(row.contributor_id for row in injury.swarm_progress.contributions),
            source.pc_activation_order)
        self.assertEqual(injury.wounds,0)
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(paid[1].source,paid[0].proof)
        # A healthy but partially exterminated body cannot invent earlier successes.
        original=paid[0].state.enemy(target)
        clean=source.enemies[0].state.injury
        with self.assertRaises(ValueError):
            replace(paid[0].state,enemies=(replace(original,state=replace(original.state,injury=clean)),))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_paid_shooting_and_throwing_preserve_actual_weapon_and_consumption(self):
        for kind,initial in (('pistol',magic_battle('pistol',distance='short')),
                ('throwing_spear',throwing_battle('throwing_spear',rounds=1))):
            with self.subTest(kind=kind):
                source=swarms(initial,threshold=3)
                result=run_native(self,source,Constant(1))
                step,=attacks(result)
                proof=step.proof
                self.assertEqual(proof.weapon_intent.attack_use.kind.value,kind)
                self.assertIs(proof.execution.resolution.attack.outcome,AttackOutcome.EXTERMINATION)
                if kind=='pistol':
                    self.assertFalse(step.state.participant('pc').ranged.loaded)
                else:
                    receipt=proof.throwing_inventory
                    self.assertIs(receipt.after_inventory.item(receipt.weapon_use.primary_item_id).location,
                        WeaponItemLocation.DROPPED)
                self.assertTrue(result.state.enemies[0].state.injury.defeated)

    def test_unarmed_brawn_shove_cannot_displace_swarm_or_exterminate_it(self):
        from tests.support.brawn_displacement_battles import pc_shove_scene
        from towr.domain.brawn_impact_models import BrawnAttackEffect
        from towr.domain.pc_brawn_displacement_models import PcBrawnShoveProof
        source=swarms(pc_shove_scene(),threshold=100)
        result=run_native(self,source,Constant(1))
        step=next(step for step in attacks(result) if step.proof.request.actor_id==source.pc_activation_order[0])
        self.assertIs(step.proof.weapon_intent.brawn_effect,BrawnAttackEffect.STAGGER)
        self.assertIsNone(step.proof.execution.resolution.swarm_extermination)
        self.assertFalse(any(type(step.proof) is PcBrawnShoveProof for step in result.steps))
        injury=step.state.enemies[0].state.injury
        self.assertEqual(injury.wounds,0)
        self.assertEqual(injury.swarm_progress.accumulated_successes,0)
        self.assertFalse(injury.conditions.conditions)

    def test_each_close_enemy_attacked_once_and_extra_strikes_have_no_action_slots(self):
        source=swarms(magic_battle('sword',players=2,rounds=1,distance='short'),threshold=100)
        source=replace(source,facts=replace(source.facts,outnumbering_bonus_approved=False))
        result=run_native(self,source,Constant(10))
        actor=source.enemy_activation_order[0]
        primary,=(step for step in attacks(result) if step.proof.request.actor_id==actor)
        follow,=(step for step in result.steps if type(step.proof) is PcImmediateStrikeProof)
        self.assertIs(type(follow.proof.request.grant),SwarmStrikeGrant)
        self.assertEqual(follow.proof.request.grant.source_execution,primary.proof.execution.slot.execution)
        self.assertEqual((primary.proof.request.target_id,follow.proof.request.target_id),source.pc_activation_order)
        self.assertEqual(follow.source.round_state,follow.state.round_state)
        for proof in (primary.proof,follow.proof):
            self.assertIn('RULE-COMBAT-007:outnumbering',
                tuple(mod.rule_id for mod in proof.request.kernel_request.attack.attacker_test.dice_modifiers))
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_swarm_geometry_is_close_in_own_zone_and_does_not_block_passage(self):
        from towr.domain.pc_battlefield_models import battlefield_range
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source=magic_battle('sword',distance='short')
        source=replace(source,battlefield=replace(source.battlefield,enemy_zone_blocking=True))
        target=source.enemy_activation_order[0]
        ordinary=initial_pc_melee_state(source)
        swarm=initial_pc_melee_state(swarms(source))
        path=(source.facts.zone_id+':zone:1',)
        self.assertIs(battlefield_range(ordinary.battlefield,'pc',target),RangedWeaponRange.SHORT)
        self.assertIs(battlefield_range(swarm.battlefield,'pc',target),RangedWeaponRange.CLOSE)
        self.assertEqual(pc_enemy_path_blockers(swarm,'pc',path),())
        self.assertTrue(battlefield_path_available(swarm,'pc',path))
        # A same-zone explicit Short relation in the regular geometry changes
        # to Close only for the Swarm; no separate Close pair is fabricated.
        self.assertEqual(ordinary.battlefield.close_pairs,swarm.battlefield.close_pairs)

    def test_whole_zone_arrow_and_failed_vs_avoided_hazard_have_no_wound(self):
        source=swarms(hail_source(count=2))
        result=run_native(self,source,Constant(1))
        for row in result.state.enemies:
            self.assertTrue(row.state.injury.defeated)
            self.assertIs(row.state.injury.defeat_cause.kind,SwarmDefeatKind.ZONE_ATTACK)
            self.assertEqual(row.state.injury.wounds,0)
            self.assertFalse(row.state.injury.swarm_progress.contributions)
        for toughness,avoided in ((1,False),(4,True)):
            with self.subTest(avoided=avoided):
                source=swarms(throwing_battle('blasting_charge',rounds=1),toughness=toughness)
                result=run_native(self,source,Constant(1))
                step,=(row for row in result.steps if type(row.proof) is PcWeaponHazardProof)
                self.assertEqual(step.proof.result.avoided,avoided)
                self.assertIsNone(step.proof.result.profile_wound)
                injury=step.proof.result.state
                self.assertEqual(injury.defeated,not avoided)
                self.assertEqual(injury.wounds,0)
                self.assertEqual(injury.conditions.conditions,frozenset())
                if not avoided:
                    self.assertIs(injury.defeat_cause.kind,SwarmDefeatKind.HAZARD)

    def test_magic_whole_zone_and_condition_only_hazard_defeat_without_wounds(self):
        from tests.integration.test_instant_formal_spells import scenario_for
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.swarm_models import SwarmMagicDefeat
        for effect,kind in (('damage',SwarmDefeatKind.ZONE_ATTACK),('hazard',SwarmDefeatKind.HAZARD)):
            with self.subTest(effect=effect):
                raw=json.loads(Path('docs/examples/dynamic/elemental-mage.request.json').read_text())
                member=raw['party'][0]
                member['magic']['memorised_spells']=[]
                member['characteristics']['reason']=12
                member['skills']['willpower']=10
                raw['max_rounds']=1
                raw['npc_count']={'minimum':2,'maximum':2}
                raw['targets']['started_rounds']['numerator']=1
                spell=dict(id='spark',actor_id='pc',target_id='generated-npc:1',lore_id='elementalism',
                    gm_confirmation_id='gm:spark',description='Force',effect=effect,range='close',
                    area_targets='enemies')
                if effect=='damage':
                    spell.update(tier='advanced',area='zone',profile_defeat_disposition='knocked_out')
                else:
                    spell.update(tier='petty',hazard=dict(avoidance_skill='athletics',rating=4,
                        inflicts_wound=False,failure_conditions=['blinded'],triggers=['appearance']),
                        duration=dict(additional_cv=0))
                raw['scene'].update(range='close',improvised_spells=[spell])
                source=swarms(scenario_for(parse_dynamic_encounter_request(json.dumps(raw))),threshold=100)
                result=run_native(self,source,PrefixDice((1,)*12+(10,)*20))
                receipts=tuple(row.result for row in result.state.history if type(row) is PcMagicEffectProof
                    and type(row.result) is SwarmMagicDefeat)
                self.assertEqual(len(receipts),2)
                for row in result.state.enemies:
                    injury=row.state.injury
                    self.assertIs(injury.defeat_cause.kind,kind)
                    self.assertEqual(injury.wounds,0)
                    self.assertEqual(injury.conditions.conditions,frozenset())

    def test_explicit_environmental_skill_test_pays_one_action_for_pc_and_npc(self):
        from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalTest,PcSwarmEnvironmentalProof
        from towr.domain.test_models import Skill
        from towr.domain.turn_models import CombatSide
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        for npc in (False,True):
            with self.subTest(npc=npc):
                source=swarms(magic_battle('sword',players=1 if npc else 2,rounds=1),threshold=7)
                target=source.enemy_activation_order[0]
                actor='pc'
                if npc:
                    actor='ally:npc'
                    ally=replace(source.enemies[0].definition.generated_components,swarm=None).participant(
                        actor,side=CombatSide.PLAYERS_AND_ALLIES)
                    source=replace(source,npc_allies=(ally,),enemy_target_priority=('pc',actor),
                        npc_defeat_decisions=(MinionDefeatDecision(actor,target,NpcDefeatDisposition.KNOCKED_OUT,True),
                            MinionDefeatDecision(target,actor,NpcDefeatDisposition.KNOCKED_OUT,True)))
                declaration=PcSwarmEnvironmentalTest(actor,target,1,Skill.ATHLETICS,'gm:fire')
                source=replace(source,battlefield=replace(source.battlefield,swarm_environmental_tests=(declaration,)))
                result=run_native(self,source,Constant(1))
                step,=(row for row in result.steps if type(row.proof) is PcSwarmEnvironmentalProof)
                proof=step.proof
                self.assertEqual(proof.use,declaration)
                self.assertIs(proof.execution.source_request.approach.skill,Skill.ATHLETICS)
                self.assertEqual(proof.contribution.contribution.successes,3)
                self.assertTrue(proof.execution.slot.closed)
                self.assertEqual(proof.execution.slot.index,1)
                if npc:
                    self.assertIsNone(proof.decline)
                else:
                    self.assertEqual(proof.decline.actor_id,'pc')
                injury=result.state.enemy(target).state.injury
                self.assertTrue(injury.defeated and injury.swarm_progress.completed)
                self.assertEqual(len(injury.swarm_progress.contributions),2)
                self.assertEqual(result.executed_actions,2)
                with self.assertRaises((ValueError,TypeError)):
                    complete_pc_melee_step(step.state,step.proof)
                self.assert_same(source,factory=lambda _:Constant(1))
