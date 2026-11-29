"""One receipt pass and the unchanged native admission before observation."""
from copy import deepcopy
from random import Random
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10,run_player_victory
from tests.support.pc_potion_scenarios import enhancement_source
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation._pc_melee_observations import collect_pc_journal_counts
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_trial


class CountedSteps:
    """Transparent instrumentation around actual immutable native steps."""
    def __init__(self,steps):self.steps=steps;self.passes=0;self.visits=0
    def __iter__(self):
        self.passes+=1
        for step in self.steps:
            self.visits+=1
            yield step


class PcJournalObservationTests(TestCase):
    def test_actual_journal_is_iterated_once_and_sources_stay_unchanged(self):
        result=run_player_victory();unchanged=deepcopy(result)
        steps=CountedSteps(result.steps)
        # This transparent observation view carries the actual source and
        # steps; it never claims to be an admitted result or battle frame.
        counts=collect_pc_journal_counts(SimpleNamespace(source=result.source,steps=steps))
        self.assertEqual((steps.passes,steps.visits),(1,len(result.steps)))
        self.assertEqual(counts.pc_shots['pc'],0)
        self.assertEqual(counts.pc_help['pc'],0)
        self.assertEqual(result,unchanged)

    def test_potion_receipts_retain_actual_actor_and_item_ids(self):
        source=enhancement_source('strength')
        result=run_pc_melee_scenario(source,Random(42))
        counts=collect_pc_journal_counts(result)
        self.assertEqual(counts.potion,{('pc1','enhancement'):1})
        self.assertEqual(counts.potion['pc2','enhancement'],0)
        self.assertEqual(counts.potion['pc1','other-item'],0)
        self.assertEqual(counts.ally_recover,{})

    def test_trial_admits_full_result_before_calling_collector(self):
        result=deepcopy(run_player_victory())
        object.__setattr__(result.steps[-1].state.party[0].injury,'dead',1)
        request=PcMeleeSimulationRequest(make_pc_melee_scenario(),42,1)
        with patch('towr.simulation.pc_melee_simulation.run_pc_melee_scenario',return_value=result),patch(
                'towr.simulation._pc_melee_observations.collect_pc_journal_counts') as collect:
            with self.assertRaises((ValueError,TypeError)):
                run_pc_melee_trial(request,0)
            collect.assert_not_called()

    def test_trial_uses_shared_collector_once_and_keeps_exact_request_seed_and_index(self):
        request=PcMeleeSimulationRequest(make_pc_melee_scenario(),42,2)
        streams=[]
        def factory(seed):
            rng=ScriptedD10([1,1,1,10,10]);streams.append((seed,rng));return rng
        with patch('towr.simulation._pc_melee_observations.collect_pc_journal_counts',
                   wraps=collect_pc_journal_counts) as collect:
            record=run_pc_melee_trial(request,1,rng_factory=factory)
        streams[0][1].assert_exhausted()
        self.assertEqual(collect.call_count,1)
        self.assertEqual((record.source_scenario,record.trial_index,record.seed),
            (request.scenario,1,request.seed_for(1)))
        self.assertEqual(streams[0][0],request.seed_for(1))
