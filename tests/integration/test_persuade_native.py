"""A confirmed social action and an actual living departure (PG V129, GM VII98)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_prebattle_people_native import people_scene
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_persuade_models import PcPersuadeOpportunity, PcPersuadeProof, PersuadeOutcome
from towr.domain.pc_melee_result_models import PcMeleeOutcome, pc_melee_proof_event
from towr.domain.pc_npc_psychology_models import HEARD_IT_ALL_BEFORE_RULE_ID
from towr.domain.test_models import Skill, TestQuality
from towr.domain.injury_models import injury_is_defeated


class PersuadeNativeTests(PcPreparedAssertions, TestCase):
    def source(self, *, bribe=False, opposed=True, outcome=PersuadeOutcome.WITHDRAW):
        source = people_scene('heard_it_all_before')
        offer = PcPersuadeOpportunity('leave', 'pc', source.enemy_activation_order[0], 1, 'gm:deal',
            'The official is offered safe passage.', Skill.CHARM, outcome, opposed, bribe_confirmed=bribe)
        return replace(source, battlefield=replace(source.battlefield, persuade_opportunities=(offer,)))

    def test_paid_grim_persuade_and_living_withdrawal(self):
        source = self.source(opposed=False)
        result = run_native(self, source, Constant(1))
        proof, = tuple(event for row in result.state.history if type(event := pc_melee_proof_event(row)) is PcPersuadeProof)
        self.assertTrue(proof.withdrew)
        self.assertEqual(proof.execution.test_result.trace.quality, TestQuality.GRIM)
        self.assertIn(HEARD_IT_ALL_BEFORE_RULE_ID, proof.execution.test_result.trace.applied_rule_ids)
        self.assertEqual(result.outcome, PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(result.executed_actions, 1)
        self.assertFalse(injury_is_defeated(result.state.enemy(proof.offer.target_id).state.injury))
        self.assertEqual(result.exited_npc_ids, (proof.offer.target_id,))
        self.assert_same(source, factory=lambda _: Constant(1))

    def test_bribe_and_actual_opposed_test_without_automatic_withdrawal(self):
        source = self.source(bribe=True, opposed=True, outcome=PersuadeOutcome.AGREEMENT)
        result = run_native(self, source, Constant(2))
        proof, = tuple(event for row in result.state.history if type(event := pc_melee_proof_event(row)) is PcPersuadeProof)
        self.assertTrue(proof.successful)
        self.assertFalse(proof.withdrew)
        self.assertEqual(len(proof.tests), 2)
        self.assertNotIn(HEARD_IT_ALL_BEFORE_RULE_ID, proof.execution.test_result.initiator.trace.applied_rule_ids)
        self.assertFalse(result.exited_npc_ids)

    def test_target_pc_is_rejected(self):
        source = self.source()
        offer = replace(source.battlefield.persuade_opportunities[0], actor_id=source.enemy_activation_order[0], target_id='pc')
        with self.assertRaises(ValueError):
            replace(source, battlefield=replace(source.battlefield, persuade_opportunities=(offer,)))
