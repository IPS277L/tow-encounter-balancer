"""One representative spawn boundary for new NPC Wizard source/state/counters."""
from unittest import TestCase
from dataclasses import replace

from tests.integration.test_c26_npc_magic_native import scene
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


class NpcMagicProcessTests(TestCase):
    def test_initial_ongoing_spell_source_matches_sequential_and_spawned_trials(self):
        from tests.integration.test_ongoing_dispelling_native import scene as ongoing_scene
        from towr.domain.talent_catalog import TalentId
        source=ongoing_scene(include_dispeller=False)
        source=replace(source,party=(replace(source.party[0],talents=tuple(talent
            for talent in source.party[0].talents if talent.id is not TalentId.DISPELLER)),))
        request=PcMeleeSimulationRequest(source,42,2)
        sequential=run_pc_melee_simulation(request)
        parallel=run_pc_melee_simulation_parallel(request,workers=2,batch_size=1)
        self.assertEqual(parallel,sequential)

    def test_two_spawned_trials_match_actual_sequential_npc_magic(self):
        request=PcMeleeSimulationRequest(scene(),42,2)
        sequential=run_pc_melee_simulation(request)
        parallel=run_pc_melee_simulation_parallel(request,workers=2,batch_size=1)
        self.assertEqual(parallel,sequential)
        summary=summarize_pc_melee_simulation(parallel)
        self.assertEqual(tuple(row.actor_id for row in summary.magic_counts),('minion1',))
        self.assertGreater(summary.magic_counts[0].casting_actions,0)
