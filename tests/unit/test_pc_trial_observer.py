"""Streaming counters equal reference extraction of genuine canonical traces."""
from copy import copy
from dataclasses import replace
from random import Random
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_melee_scripted import ScriptedD10, run_player_victory, run_first_wound
from tests.support.pc_potion_scenarios import enhancement_source
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation._pc_melee_trial_observer import PcMeleeTrialObserver
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_trial


def summary(result):
    """Compact engine-facing facts from the actual completed trace."""
    return SimpleNamespace(source=result.source, state=result.state, outcome=result.outcome,
        unsupported=result.unsupported, executed_actions=result.executed_actions,
        started_rounds=result.started_rounds, completed_rounds=result.completed_rounds,
        defeated_pc_ids=result.defeated_pc_ids, exited_npc_ids=result.exited_npc_ids)


class PcTrialObserverTests(TestCase):
    def assert_record(self, result):
        observer=PcMeleeTrialObserver(result.source)
        for step in result.steps:
            observer.observe(step.source, step.proof, step.state)
        request=PcMeleeSimulationRequest(result.source,42,1)
        # A single genuine trace is reused only for counter extraction; this
        # does not claim another independently rolled Monte Carlo sample.
        with patch('towr.simulation.pc_melee_simulation.run_pc_melee_scenario',return_value=result):
            expected=run_pc_melee_trial(request,0)
        actual=observer.record(0,request.seed_for(0),summary(result))
        self.assertEqual(actual,expected)
        self.assertEqual(observer.observed_transitions,len(result.steps))
        self.assertIsNone(observer._last_after)
        self.assertIsNone(observer._initial_clock)
        self.assertIsNone(observer._source_owner)
        self.assertFalse(hasattr(observer,'steps'))
        self.assertFalse(hasattr(observer,'_steps'))
        return actual

    def test_plain_victory_and_real_wound_preserve_every_observation(self):
        for result in (run_player_victory(),run_first_wound(8)):
            with self.subTest(outcome=result.outcome):
                self.assert_record(result)

    def test_actual_potion_usage_is_source_and_item_bound(self):
        record=self.assert_record(run_pc_melee_scenario(enhancement_source(),Random(42)))
        self.assertGreater(sum(row.count for row in record.potion_use_counts),0)

    def test_positive_music_tie_is_counted_without_historical_frames(self):
        from tests.integration.test_musician_native import music_scenario
        source=replace(music_scenario(),enemy_target_priority=('pc2','pc1','pc3'))
        rng=ScriptedD10([1,10,10,10,10]+[10]*10+[1,10,1,10,10]+[10]*10)
        result=run_pc_melee_scenario(source,rng)
        rng.assert_exhausted()
        record=self.assert_record(result)
        self.assertEqual(record.music_counts[0].protected_ties,1)

    def test_oath_prayer_receipts_and_final_resource_ledgers_remain_complete(self):
        from tests.integration.test_oath_native import native_source, lady_context, LiteralD10
        from tests.support.oath_sources import lady
        source=native_source(pc_talents=(lady(free=True),),npc_talents=(lady(free=True),),
            pc_context=lady_context(),npc_context=lady_context())
        record=self.assert_record(run_pc_melee_scenario(source,LiteralD10()))
        self.assertEqual(tuple(row.prayers for row in record.oath_counts),(1,1))

    def test_rapid_reload_pc_and_npc_real_second_actions_are_separate(self):
        from tests.unit.test_talent_rapid_reload_execution import pc_source, npc_source
        from tests.integration.test_talent_rapid_reload_json import pc_literal_dice,npc_literal_dice
        for source,factory in ((pc_source(),pc_literal_dice),(npc_source(),npc_literal_dice)):
            with self.subTest(source=source.id):
                record=self.assert_record(run_pc_melee_scenario(source,factory(42)))
                self.assertEqual(sum(row.count for row in record.rapid_reload_counts),1)

    def test_immediate_strike_has_its_own_count_without_an_extra_paid_action(self):
        from tests.support.pc_bash_scenarios import pc_source
        rng=ScriptedD10([1]*5+[10]*2+[1]*3+[10]*2)
        result=run_pc_melee_scenario(pc_source(),rng)
        rng.assert_exhausted()
        record=self.assert_record(result)
        self.assertEqual(record.immediate_attack_counts[0].count,1)
        self.assertEqual(record.executed_actions,1)

    def test_aim_and_fate_second_action_share_actual_prices(self):
        from tests.support.pc_hochland_scenarios import make_pc_hochland_scenario
        source=make_pc_hochland_scenario(max_rounds=1,npc_toughness=20)
        rng=ScriptedD10([10,10,10,10,10,1,1,10,10,1,1,1])
        result=run_pc_melee_scenario(source,rng)
        rng.assert_exhausted()
        record=self.assert_record(result)
        self.assertIsNotNone(record.aim)

    def test_npc_ally_actions_remain_outside_hostile_and_pc_budgets(self):
        from tests.unit.test_c25_npc_ally_statistics import source_with_ally
        from tests.helpers import SequenceRandom
        result=run_pc_melee_scenario(source_with_ally(),SequenceRandom([10]*150))
        record=self.assert_record(result)
        self.assertEqual(record.npc_ally_counts[0].actor_id,'ally')
        self.assertEqual(record.npc_ally_counts[0].actions,1)

    def test_initial_companion_banks_and_clock_indexes_survive_proof_only_view(self):
        from tests.unit.test_pc_mount_companion_owner import source
        result=run_pc_melee_scenario(source(),Random(42))
        record=self.assert_record(result)
        self.assertEqual(tuple(row.actor_id for row in record.companion_counts),
            ('pc1:mount','minion1:mount'))

    def test_completed_magic_receipts_and_unsupported_miscasts_are_preserved(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        for seed in (17,42):
            with self.subTest(seed=seed):
                record=self.assert_record(run_pc_melee_scenario(magic_scenario(),Random(seed)))
                self.assertIsNotNone(record.magic_counts)

    def test_duplicate_skipped_detached_and_wrong_source_observations_are_rejected(self):
        result=run_player_victory()
        observer=PcMeleeTrialObserver(result.source)
        first=result.steps[0]
        with self.assertRaises(ValueError):
            observer.observe(result.steps[1].source,result.steps[1].proof,result.steps[1].state)
        observer.observe(first.source,first.proof,first.state)
        with self.assertRaises(ValueError):
            observer.observe(first.source,first.proof,first.state)
        detached=copy(result.steps[1].source)
        with self.assertRaises(ValueError):
            observer.observe(detached,result.steps[1].proof,result.steps[1].state)
        foreign=PcMeleeTrialObserver(replace(result.source,id='different:scenario'))
        with self.assertRaises(ValueError):
            foreign.observe(first.source,first.proof,first.state)

    def test_summary_requires_all_transitions_and_cannot_resume_after_record(self):
        result=run_player_victory()
        observer=PcMeleeTrialObserver(result.source)
        with self.assertRaises(ValueError):observer.record(0,42,summary(result))
        for step in result.steps:observer.observe(step.source,step.proof,step.state)
        request=PcMeleeSimulationRequest(result.source,42,1)
        observer.record(0,request.seed_for(0),summary(result))
        with self.assertRaises(ValueError):
            observer.observe(result.steps[-1].source,result.steps[-1].proof,result.steps[-1].state)
