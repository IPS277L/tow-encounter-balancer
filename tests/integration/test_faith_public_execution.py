"""Faith uses the real public runner, prepared trials and process boundary."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_faith_prepared import description,RecordingD10
from tests.integration.test_pc_faith_automatic_loop import battle
from towr.domain.pc_melee_models import validate_pc_melee_scenario_admission
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_models import DeityId
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation,run_pc_melee_trial
from towr.simulation.pc_melee_process import PcMeleeProcessSession


def literal_d10(seed):
    """A spawn-safe independent literal source for receipt equality checks."""
    return RecordingD10()


class PublicFaithExecutionTests(TestCase):
    def test_real_seeded_rng_matches_between_sequential_and_spawn_execution(self):
        source=description(npc_owner=True)
        request=PcMeleeSimulationRequest(source,37,1)
        original=deepcopy(request)
        sequential=run_pc_melee_simulation(request)
        with PcMeleeProcessSession(workers=1) as session:
            parallel=session.run(request)
        self.assertEqual(parallel,sequential)
        self.assertEqual(request,original)

    def test_public_numeric_prayer_works_without_optional_world_context(self):
        from towr.domain.faith_catalog import PrayerId
        source=battle(DeityId.MYRMIDIA)
        source=replace(source,battlefield=replace(source.battlefield,faith_context=None))
        result=run_pc_melee_scenario(source,RecordingD10())
        prayers=tuple(proof for proof in result.state.history if type(proof) is PcPrayerEffectProof)
        self.assertEqual(len(prayers),1)
        self.assertIs(prayers[0].source_request.prayer_id,PrayerId.SHIELD_OF_MYRMIDIA)
        self.assertEqual(result.executed_actions,2)
        self.assertIsNone(result.state.source.battlefield.faith_context)
        self.assertEqual(replace(result.state),result.state)

    def test_initial_critical_without_faith_runs_the_actual_profile_endurance(self):
        from towr.domain.condition_models import Condition
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind,FaithAilmentState
        from towr.domain.pc_profile_critical_models import PcProfileCriticalProof
        from towr.domain.pc_melee_result_models import PcTurnEndProof
        source=description(npc_owner=True)
        creature=replace(source.enemies[0].definition.generated_components,
            talents=(),faith=None,talent_facts=None,endurance=4)
        illness=FaithAilment('fever','gm:fever',FaithAilmentKind.DISEASE,
            frozenset((Condition.CRITICALLY_INJURED,)))
        source=replace(source,enemies=(creature.participant('minion1'),),max_rounds=1,
            battlefield=replace(source.battlefield,faith_context=replace(source.battlefield.faith_context,
                ailments=(FaithAilmentState('minion1',(illness,)),))))
        original=deepcopy(source)
        result=run_pc_melee_scenario(source,RecordingD10())
        actual=tuple(proof for proof in result.state.history if type(proof) is PcTurnEndProof
            and type(proof.critical) is PcProfileCriticalProof)
        self.assertEqual(len(actual),1)
        self.assertEqual(actual[0].critical.result.test.effective_successes,0)
        self.assertTrue(result.state.enemy('minion1').state.injury.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(result.state.enemy('minion1').state.injury.wounds,0)
        self.assertFalse(result.state.faith_actors)
        self.assertEqual(source,original)

    def test_public_diagnostic_and_prepared_share_real_prayer_action_and_source(self):
        source=battle(DeityId.MYRMIDIA);unchanged=deepcopy(source)
        validate_pc_melee_scenario_admission(source)
        reference=run_pc_melee_scenario(source,RecordingD10())
        events=[]
        actual=run_prepared_pc_melee(prepare_pc_melee_scenario(source),RecordingD10(),
            on_transition=lambda before,proof,after:events.append((before,proof,after)))
        self.assertEqual(actual.state,reference.state)
        self.assertEqual(actual.executed_actions,reference.executed_actions)
        self.assertEqual(sum(type(proof) is PcPrayerEffectProof for _,proof,_ in events),1)
        self.assertTrue(reference.state.faith_combat_steps)
        self.assertEqual(replace(reference),reference)
        self.assertEqual(source,unchanged)
        actual.close()

    def test_seeded_trials_and_spawn_process_keep_records_isolated_and_source_bound(self):
        source=description(npc_owner=True)
        request=PcMeleeSimulationRequest(source,37,2)
        original=deepcopy(request)
        reference=tuple(run_pc_melee_trial(request,index,rng_factory=literal_d10) for index in range(2))
        observed=[]
        sequential=run_pc_melee_simulation(request,rng_factory=literal_d10,
            on_trial_complete=observed.append)
        with PcMeleeProcessSession(workers=1) as session:
            processes=session.run(request,rng_factory=literal_d10)
        self.assertEqual(sequential,processes)
        self.assertEqual(sequential.records,reference)
        self.assertEqual(tuple(observed),reference)
        self.assertEqual(request,original)
        self.assertNotEqual(reference[0].seed,reference[1].seed)
        self.assertFalse(hasattr(source.enemies[0].state,'fate'))
        self.assertEqual(replace(processes),processes)
