"""Troll Vomit uses a real paid action against a single Close Staggered enemy."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_brute_wound_bands import with_bands
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_monster_breath_models import (
    PcMonsterBreathProof, TrollVomitDeclaration, TROLL_VOMIT_RULE_ID,
    build_monster_breath, selected_monster_breath,
)
from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof, PcWeaponHazardProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind, CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


def steps(result, kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


def troll_battle(*, vomit=True, distance='close'):
    source = magic_battle('sword', npc_ws=5, pc_ws=1, distance=distance)
    return with_bands(source, BruteWoundSource('gm:troll', vomit=vomit))


class TrollVomitNativeTests(PcPreparedAssertions, TestCase):
    def test_paid_hazard_after_actual_close_miss_staggers_pc(self):
        source = troll_battle()
        result = run_native(self, source, Constant(10))
        step, = steps(result, PcMonsterBreathProof)
        proof = pc_melee_proof_event(step.proof)
        actor = source.enemy_activation_order[0]
        self.assertEqual(proof.declaration, TrollVomitDeclaration(actor, 1, 'pc', None))
        self.assertEqual(proof.targets, (('pc', None),))
        self.assertEqual(proof.rule_id, TROLL_VOMIT_RULE_ID)
        self.assertIs(proof.receipt.declaration.kind, CombatActionKind.IMPROVISE)
        self.assertFalse(proof.receipt.declaration.improvise_produces_attack)
        self.assertTrue(step.source.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(step.state.round_state.active_turn.action_slots[0].execution, proof.receipt)
        hazard_step, = steps(result, PcWeaponHazardProof)
        hazard = pc_melee_proof_event(hazard_step.proof)
        self.assertEqual(hazard.request.event_id, proof.id)
        self.assertEqual(hazard.request.actor_id, 'pc')
        self.assertEqual(hazard.request.exposure.rating, 3)
        self.assertIs(hazard.request.exposure.avoidance_skill, Skill.ENDURANCE)
        self.assertFalse(hazard.result.avoided)
        self.assertEqual(hazard.result.shortfall, 3)
        self.assertEqual(len(steps(result, PcAttackProof)), 1)
        end, = steps(result, PcWeaponAreaEndProof)
        self.assertEqual(pc_melee_proof_event(end.proof).action_id, proof.id)
        for forged in (replace(proof, targets=()), replace(proof, rule_id='forged')):
            with self.assertRaises(ValueError):
                complete_pc_melee_step(step.source, forged)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.state, proof)
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        separated = MorrPhysicalView(step.source,dict(battlefield=replace(step.source.battlefield,
            close_pairs=())))
        self.assertIsNone(selected_monster_breath(separated))
        with self.assertRaises(ValueError):
            build_monster_breath(separated)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(hazard_step.source, replace(hazard,
                request=replace(hazard.request, exposure=replace(hazard.request.exposure, rating=2))))
        self.assert_same(source, factory=lambda _: Constant(10))

    def test_healthy_target_and_missing_source_do_not_pay_vomit(self):
        healthy = with_bands(magic_battle('sword', npc_ws=1, pc_ws=5),
            BruteWoundSource('gm:troll', vomit=True))
        for source, dice in ((healthy, Constant(1)),
                (troll_battle(vomit=False), Constant(10))):
            with self.subTest(source=source.enemies[0].definition.brute_wounds):
                result = run_native(self, source, dice)
                self.assertFalse(steps(result, PcMonsterBreathProof))
                self.assertFalse(steps(result, PcWeaponHazardProof))

    def test_existing_close_only_battle_does_not_need_zone_declaration(self):
        source = replace(troll_battle(), battlefield=None)
        result = run_native(self, source, Constant(10))
        action, = steps(result, PcMonsterBreathProof)
        self.assertEqual(pc_melee_proof_event(action.proof).targets, (('pc',None),))

    def test_allied_troll_uses_actual_staggered_npc_and_endurance(self):
        source = magic_battle('sword', npc_ws=1, pc_ws=5)
        old = source.enemies[0]
        actor = old.state.actor_id
        npc = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.BRUTE,
            wound_limit=5)
        troll = replace(npc, brute_wounds=BruteWoundSource('gm:troll', vomit=True))
        source = replace(source, enemies=(npc.participant(actor),),
            npc_allies=(troll.participant('ally', side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'), npc_defeat_decisions=(
                MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)))
        result = run_native(self, source, Constant(1))
        action, = steps(result, PcMonsterBreathProof)
        self.assertEqual(pc_melee_proof_event(action.proof).actor_id, 'ally')
        self.assertTrue(action.source.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        hazard_step, = steps(result, PcWeaponHazardProof)
        hazard = pc_melee_proof_event(hazard_step.proof)
        self.assertEqual(hazard.request.actor_id, actor)
        self.assertTrue(hazard.result.avoided)
        self.assertEqual(hazard_step.state.enemy(actor).state.injury.wounds, 0)
        self.assertIsNone(hazard.glorious)
        self.assert_same(source, factory=lambda _: Constant(1))
