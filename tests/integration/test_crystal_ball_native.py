"""Crystal Ball's actual paid study and one declared enemy Attack (GM1.1 VI87)."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import Threes
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.arcane_item_models import ArcaneItems, CrystalBallStudy
from towr.domain.pc_crystal_ball_models import CRYSTAL_BALL_RULE_ID, PcCrystalBallProof
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.test_models import TestQuality
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def scene(*, round_number=1, attack_round=1, awareness=5, rounds=1, pc_count=1):
    source = magic_scenario(enemies=1,rounds=rounds,pc_count=pc_count)
    wizard = source.party[0]
    study = CrystalBallStudy(round_number,f'{source.id}:r{attack_round}:minion1:attack')
    items = ArcaneItems(crystal_ball=True,crystal_ball_studies=(study,))
    owner = replace(wizard,pc=replace(wizard.pc,initiative=3,awareness=awareness),
        wizard=replace(wizard.wizard,arcane_items=items))
    return replace(source,party=(owner,*source.party[1:]))


def steps(result, kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class CrystalBallNativeTests(PcPreparedAssertions, TestCase):
    def test_paid_study_and_exact_attack_with_cold_prepared_parity(self):
        source = scene()
        result = run_pc_melee_scenario(source,Threes())
        study, = steps(result,PcCrystalBallProof)
        proof = study.proof
        self.assertEqual(proof.result.successes,3)
        self.assertTrue(study.state.round_state.active_turn.action_slots[-1].closed)
        attack, = steps(result,PcAttackProof)
        trace = attack.proof.execution.resolution.attack.attacker_test.trace
        self.assertEqual(trace.request_id,proof.study.attack_id)
        self.assertIs(trace.quality,TestQuality.GRIM)
        self.assertIn(CRYSTAL_BALL_RULE_ID,trace.applied_rule_ids)
        with self.assertRaises(ValueError):
            PcMeleeStep(study.source,replace(proof,study=replace(proof.study,attack_id='forged')))
        with self.assertRaises(ValueError):
            PcMeleeStep(study.state,proof)
        self.assert_same(source,factory=lambda _:Threes())

    def test_failed_study_spends_action_and_cannot_grim_attack(self):
        result = run_pc_melee_scenario(scene(awareness=1),Threes())
        study, = steps(result,PcCrystalBallProof)
        self.assertEqual(study.proof.result.successes,0)
        self.assertTrue(study.state.round_state.active_turn.action_slots[-1].closed)
        attack, = steps(result,PcAttackProof)
        self.assertNotIn(CRYSTAL_BALL_RULE_ID,attack.proof.execution.resolution.attack.attacker_test.trace.applied_rule_ids)

    def test_grant_expires_at_next_own_turn_before_named_round_two_attack(self):
        result = run_pc_melee_scenario(scene(attack_round=2,rounds=2),Threes())
        self.assertEqual(len(steps(result,PcCrystalBallProof)),1)
        attacks = [step.proof for step in steps(result,PcAttackProof) if step.proof.request.actor_id=='minion1']
        self.assertEqual(len(attacks),2)
        self.assertTrue(all(CRYSTAL_BALL_RULE_ID not in row.execution.resolution.attack.attacker_test.trace.applied_rule_ids
            for row in attacks))

    def test_allied_npc_studies_for_pc_without_fate(self):
        from tests.integration.test_c26_npc_magic_native import scene as npc_scene
        from tests.support.pc_tactics_fixtures import automatic_source
        source = npc_scene(ally=True)
        ally, = source.npc_allies
        npc = ally.definition.generated_components
        items = ArcaneItems(crystal_ball=True,crystal_ball_studies=(
            CrystalBallStudy(1,source.id+':r1:minion1:attack'),))
        npc = replace(npc,initiative=3,awareness=5,wizard=replace(npc.wizard,arcane_items=items))
        enemy = automatic_source(pc_count=1,enemy_count=1,rounds=1).enemies
        source = replace(source,npc_allies=(npc.participant('ally:mage',side=ally.state.side),),enemies=enemy)
        result = run_pc_melee_scenario(source,Threes())
        study, = steps(result,PcCrystalBallProof)
        self.assertEqual(study.proof.actor_id,'ally:mage')
        self.assertIsNone(study.proof.decline)
        self.assertIsNone(study.proof.glorious)
        attack = next(step.proof for step in steps(result,PcAttackProof) if step.proof.request.actor_id=='minion1')
        self.assertEqual(attack.request.target_id,'pc1')
        self.assertIs(attack.execution.resolution.attack.attacker_test.trace.quality,TestQuality.GRIM)

    def test_second_bilocation_body_studies_by_actual_declared_identity(self):
        from tests.integration.test_initial_bilocation import seed,with_spells,unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario
        from towr.domain.pc_bilocation_models import BilocationBody,PcBilocationTurn
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source = unmemorised(scenario(RangedWeaponRange.CLOSE,damage=1))
        fact, = source.battlefield.bilocations
        fact = replace(fact,second_zone_id='arena:zone:0',turns=(PcBilocationTurn(1,BilocationBody.SECOND),))
        owner, = source.party
        items = ArcaneItems(crystal_ball=True,crystal_ball_studies=(
            CrystalBallStudy(1,source.id+':r1:minion1:attack',BilocationBody.SECOND),))
        owner = replace(owner,pc=replace(owner.pc,initiative=3,awareness=5),
            wizard=replace(owner.wizard,arcane_items=items))
        source = replace(source,party=(owner,),battlefield=replace(source.battlefield,bilocations=(fact,)))
        source = with_spells(source,seed())
        result = run_pc_melee_scenario(source,Threes())
        study, = steps(result,PcCrystalBallProof)
        self.assertNotEqual(study.proof.actor_id,study.proof.body_id)
        attack, = steps(result,PcAttackProof)
        self.assertIn(CRYSTAL_BALL_RULE_ID,attack.proof.execution.resolution.attack.attacker_test.trace.applied_rule_ids)

    def test_out_of_medium_range_ally_cannot_receive_protection(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec,battlefield_range
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source = scene(pc_count=2)
        source = replace(source,facts=replace(source.facts,can_leave_zone=True,all_opponents_close=False),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.LONG,RangedWeaponRange.LONG),
            enemy_target_priority=('pc2','pc1'))
        result = run_pc_melee_scenario(source,Threes())
        self.assertEqual(len(steps(result,PcCrystalBallProof)),1)
        attack = next(step for step in steps(result,PcAttackProof) if step.proof.request.actor_id=='minion1')
        self.assertIs(battlefield_range(attack.source.battlefield,'pc1',attack.proof.request.target_id),RangedWeaponRange.LONG)
        self.assertNotIn(CRYSTAL_BALL_RULE_ID,attack.proof.execution.resolution.attack.attacker_test.trace.applied_rule_ids)

    def test_faith_journal_keeps_real_study_and_attack(self):
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source = scene()
        source = replace(source,facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
                faith_context=FaithSceneContext('gm:faith',(),())))
        result = run_pc_melee_scenario(source,Threes())
        study, = steps(result,PcCrystalBallProof)
        self.assertIs(type(study.proof),PcFaithCombatProof)
        attack, = steps(result,PcAttackProof)
        self.assertIn(CRYSTAL_BALL_RULE_ID,attack.proof.proof.execution.resolution.attack.attacker_test.trace.applied_rule_ids)
