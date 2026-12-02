"""Finite ending rules retain actual paid arrivals and their native before frame."""
from copy import copy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.integration.test_pc_miracle_life_end import reserve_current_action
from tests.integration.test_pc_miracle_revival import settle
from tests.integration.test_pc_morr_combat import strike
from towr.domain.pc_melee_result_models import (
    PcMeleeOutcome,PcMeleeStep,prepare_pc_melee_state,
)
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_reinforcement_end_models import (
    PcReinforcementBattleEndProof,PcReinforcementEndReceipt,
    expected_pc_reinforcement_battle_end,pc_reinforcement_battle_outcome,
)


class PcReinforcementEndTests(TestCase):
    @classmethod
    def setUpClass(cls):
        # A real last-budget round with both sides alive is still a battle.
        cls.initial=prepare_pc_melee_state(replace(reinforcement_source(),max_rounds=1))
        cls.payment=build_pc_miracle(cls.initial,'pc','gm:reinforcements')
        cls.arrived=PcMeleeStep(cls.initial,cls.payment).state
        # The original PC really defeats the last original opponent. Arrivals
        # have not received a turn or an invented action while this happens.
        cls.before=settle(strike(reserve_current_action(cls.arrived)))
        cls.ending=PcReinforcementBattleEndProof(cls.before)

    def test_actual_outcome_and_each_explicit_help_disposition_are_retained(self):
        before,proof=self.before,self.ending
        self.assertTrue(before.live_party)
        self.assertFalse(before.live_enemies)
        self.assertIs(proof.source,before)
        self.assertEqual(proof.id,before.source.id+':reinforcements:battle-end')
        self.assertIs(proof.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(proof.actor_ids,tuple(row.source.actor_id for row in before.reinforcements))
        self.assertEqual(proof.departed_actor_ids,(proof.actor_ids[0],))
        self.assertEqual(expected_pc_reinforcement_battle_end(before),proof)
        for index,row in enumerate(before.reinforcements):
            receipt=PcReinforcementEndReceipt(proof,row.source.actor_id)
            self.assertIs(receipt.source,row.source)
            self.assertEqual(receipt.departed,index==0)
            self.assertEqual(replace(row,battle_end=receipt).departed,index==0)
            self.assertEqual(row.battle_end,None)

    def test_last_budget_round_does_not_end_living_help(self):
        state=self.arrived
        self.assertEqual(state.round_state.round_number,state.source.max_rounds)
        self.assertTrue(state.live_party)
        self.assertTrue(state.live_enemies)
        self.assertIsNone(expected_pc_reinforcement_battle_end(state))
        self.assertIsNone(pc_reinforcement_battle_outcome(state))
        with self.assertRaisesRegex(ValueError,'round budget'):
            PcReinforcementBattleEndProof(state)

    def test_native_ending_removes_only_declared_living_departures_and_freezes_the_result(self):
        from towr.domain.pc_melee_result_models import validate_pc_melee_terminal
        from towr.engine.pc_round_execution import resolve_pc_round_step
        from tests.integration.test_pc_morr_combat import Constant
        from towr.rules.test_resolution import KeepAllFailures
        proof=resolve_pc_round_step(self.before,Constant(10),KeepAllFailures())
        self.assertEqual(proof,self.ending)
        after=PcMeleeStep(self.before,proof).state
        self.assertIs(pc_reinforcement_battle_outcome(after),PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(tuple(row.departed for row in after.reinforcements),(True,False))
        placements={row.entity_id for row in after.battlefield.spatial.placements}
        self.assertNotIn(proof.actor_ids[0],placements)
        self.assertIn(proof.actor_ids[1],placements)
        self.assertEqual(after.round_state,self.before.round_state)
        self.assertEqual(after.enemies,self.before.enemies)
        self.assertEqual(after.faith_actors,self.before.faith_actors)
        validate_pc_melee_terminal(after,PcMeleeOutcome.OBJECTIVE_ACHIEVED,None)
        self.assertEqual(replace(after),after)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)
        forged=copy(after.reinforcements[1]);object.__setattr__(forged,'battle_end',None)
        with self.assertRaises((TypeError,ValueError)):
            replace(after,reinforcements=(after.reinforcements[0],forged))

    def test_ending_cannot_invent_arrivals_or_a_native_before_frame(self):
        self.assertIsNone(expected_pc_reinforcement_battle_end(self.initial))
        with self.assertRaisesRegex(ValueError,'invent an arrival'):
            PcReinforcementBattleEndProof(self.initial)
        with self.assertRaises(TypeError):
            PcReinforcementBattleEndProof(SimpleNamespace(history=self.before.history))

    def test_receipt_requires_its_actual_member_and_complete_ending_header(self):
        for actor in ('pc','minion1','unknown','',True):
            with self.subTest(actor=actor),self.assertRaises((TypeError,ValueError)):
                PcReinforcementEndReceipt(self.ending,actor)
        changes=(('id','another-ending'),('outcome',PcMeleeOutcome.PARTY_DEFEATED),
            ('actor_ids',()),('departed_actor_ids',self.ending.actor_ids),
            ('departed_actor_ids',list(self.ending.departed_actor_ids)))
        for name,value in changes:
            forged=copy(self.ending)
            object.__setattr__(forged,name,value)
            with self.subTest(field=name),self.assertRaises((TypeError,ValueError)):
                PcReinforcementEndReceipt(forged,self.ending.actor_ids[0])

    def test_recorded_outcome_requires_full_prefix_and_once_only(self):
        history=(*self.before.history,self.ending)
        # A query-only history view is not represented as a native frame.
        self.assertIs(pc_reinforcement_battle_outcome(SimpleNamespace(history=history)),
            PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        for malformed in (list(history),history[1:],(*history,self.ending)):
            with self.subTest(history_type=type(malformed)),self.assertRaises((TypeError,ValueError)):
                pc_reinforcement_battle_outcome(SimpleNamespace(history=malformed))

