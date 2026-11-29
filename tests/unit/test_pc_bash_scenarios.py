"""Shared source builders return fresh, independently admitted descriptions."""
from unittest import TestCase

from tests.support.pc_bash_scenarios import npc_source, pc_source
from towr.domain.pc_melee_result_models import initial_pc_melee_state


class PcBashScenarioTests(TestCase):
    def test_each_call_returns_independent_pc_and_enemy_data(self):
        for builder in (pc_source, npc_source):
            with self.subTest(builder=builder.__name__):
                first, second = builder(), builder()
                self.assertEqual(first, second)
                self.assertIsNot(first, second)
                self.assertIsNot(first.party[0], second.party[0])
                self.assertIsNot(first.enemies[0], second.enemies[0])

    def test_held_and_carried_variants_pass_ordinary_source_admission(self):
        for builder in (pc_source, npc_source):
            for carried in (False, True):
                with self.subTest(builder=builder.__name__, carried=carried):
                    source = builder(carried=carried)
                    state = initial_pc_melee_state(source)
                    self.assertEqual(state.source, source)
                    self.assertEqual(state.history, ())

    def test_explicit_no_melee_and_round_budget_are_preserved(self):
        source = pc_source(melee=False, rounds=2)
        self.assertEqual(len(source.party[0].combat_equipment), 1)
        self.assertEqual(source.max_rounds, 2)
        self.assertEqual(initial_pc_melee_state(source).source, source)
