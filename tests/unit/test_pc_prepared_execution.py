"""Prepared execution equals every canonical frame/proof and literal RNG draw."""
from copy import copy, deepcopy
from dataclasses import fields, replace
from random import Random
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10, first_wound_script, heavy_prefix
from towr.domain.pc_melee_result_models import PcMeleeState, validate_pc_melee_source_types
from towr.domain._pc_runtime_frame import _PcRuntimeOwner, pc_forecast_frame
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee
from towr.simulation._pc_melee_trial_observer import PcMeleeTrialObserver
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_trial, run_pc_melee_simulation


from tests.support.pc_prepared_assertions import PcPreparedAssertions


class PcPreparedExecutionTests(PcPreparedAssertions, TestCase):
    def test_grail_free_and_paid_wound_cancellations_keep_exact_proofs_and_rng(self):
        from tests.integration.test_knightly_vows_native import vow_source, Ones
        self.assert_same(vow_source(rounds=2),lambda seed:Ones())

    def test_feigned_flight_keeps_the_native_prefix_and_exact_rng_in_prepared_execution(self):
        from tests.integration.test_feigned_flight_native import scene
        from tests.integration.test_casting_window_native import PrefixDice
        self.assert_same(scene(),lambda seed:PrefixDice((10,10,10,1,1,1)))

    def test_physical_receipt_snapshot_uses_the_public_constructor_and_only_the_current_owner_frame(self):
        from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
        prepared=prepare_pc_melee_scenario(make_pc_melee_scenario(max_rounds=1))
        owner=_PcRuntimeOwner(prepared._template,prepared.features)
        self.addCleanup(owner.close)
        before=owner.current
        snapshot=canonical_pc_bound_frame(before)
        self.assertIs(type(snapshot),PcMeleeState)
        self.assertEqual(snapshot,prepared._template)
        with self.assertRaises(ValueError):canonical_pc_bound_frame(copy(before))
        with self.assertRaises(ValueError):canonical_pc_bound_frame(pc_forecast_frame(before))
        first=run_pc_melee_scenario(prepared._template.source,Random(42)).steps[0].proof
        owner.apply(before,first)
        current=canonical_pc_bound_frame(owner.current)
        self.assertEqual(current.history,(first,))
        self.assertEqual(replace(deepcopy(current)),current)
        with self.assertRaises(ValueError):canonical_pc_bound_frame(before)

    def test_every_supported_wound_and_immediate_followup(self):
        for total in range(1,11):
            with self.subTest(total=total):
                values=first_wound_script(total)
                self.assert_same(make_pc_melee_scenario(max_rounds=1),lambda seed:ScriptedD10(values))
        for total in range(11,24):
            with self.subTest(total=total):
                values=heavy_prefix(total)
                self.assert_same(make_pc_melee_scenario(enemy_count=3,max_rounds=1),lambda seed:ScriptedD10(values))

    def test_potions_and_automatic_melee_tactics(self):
        from tests.support.pc_potion_scenarios import enhancement_source
        self.assert_same(enhancement_source())

    def test_magic_and_real_miscast_boundary(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        for seed in (17,42):
            with self.subTest(seed=seed):
                self.assert_same(magic_scenario(),lambda unused:Random(seed))

    def test_pc_and_npc_rapid_reload_second_actions(self):
        from tests.unit.test_talent_rapid_reload_execution import pc_source,npc_source
        from tests.integration.test_talent_rapid_reload_json import pc_literal_dice,npc_literal_dice
        self.assert_same(pc_source(),pc_literal_dice)
        self.assert_same(npc_source(),npc_literal_dice)

    def test_actual_music_tie_and_oath_resource_consumption(self):
        from tests.integration.test_musician_native import music_scenario
        from tests.integration.test_oath_native import native_source,lady_context,LiteralD10
        from tests.support.oath_sources import lady
        source=replace(music_scenario(),enemy_target_priority=('pc2','pc1','pc3'))
        values=[1,10,10,10,10]+[10]*10+[1,10,1,10,10]+[10]*10
        self.assert_same(source,lambda seed:ScriptedD10(values))
        self.assert_same(native_source(pc_talents=(lady(free=True),),npc_talents=(lady(free=True),),
            pc_context=lady_context(),npc_context=lady_context()),lambda seed:LiteralD10())

    def test_immediate_bash_and_aim_with_fate(self):
        from tests.support.pc_bash_scenarios import pc_source
        from tests.support.pc_hochland_scenarios import make_pc_hochland_scenario
        self.assert_same(pc_source(),lambda seed:ScriptedD10([1]*5+[10]*2+[1]*3+[10]*2))
        self.assert_same(make_pc_hochland_scenario(max_rounds=1,npc_toughness=20),
            lambda seed:ScriptedD10([10,10,10,10,10,1,1,10,10,1,1,1]))

    def test_allied_npcs_and_mount_companion_banks(self):
        from tests.unit.test_c25_npc_ally_statistics import source_with_ally
        from tests.unit.test_pc_mount_companion_owner import source
        from tests.helpers import SequenceRandom
        self.assert_same(source_with_ally(),lambda seed:SequenceRandom([10]*150))
        self.assert_same(source())

    def test_batch_uses_preparation_once_and_never_replays_a_public_result(self):
        request=PcMeleeSimulationRequest(make_pc_melee_scenario(max_rounds=1),42,3)
        expected=tuple(run_pc_melee_trial(request,i) for i in range(3))
        with patch('towr.engine.pc_prepared.prepare_pc_melee_scenario',wraps=prepare_pc_melee_scenario) as prepare,\
                patch('towr.simulation.pc_melee_simulation.run_pc_melee_scenario',side_effect=AssertionError('full journal')):
            result=run_pc_melee_simulation(request)
        self.assertEqual(result.records,expected)
        self.assertEqual(prepare.call_count,1)

    def test_forecast_never_becomes_current_and_stale_or_foreign_frames_cannot_apply(self):
        prepared=prepare_pc_melee_scenario(make_pc_melee_scenario(max_rounds=1))
        owner=_PcRuntimeOwner(prepared._template,prepared.features)
        before=owner.current
        forecast=pc_forecast_frame(before)
        self.assertIs(owner.current,before)
        reference=run_pc_melee_scenario(prepared._template.source,Random(42))
        proof=reference.steps[0].proof
        with self.assertRaises(ValueError):owner.apply(forecast,proof)
        with self.assertRaises(ValueError):owner.apply(copy(before),proof)
        other=_PcRuntimeOwner(prepared._template,prepared.features)
        with self.assertRaises(ValueError):owner.apply(other.current,proof)
        owner.apply(before,proof)
        with self.assertRaises(ValueError):owner.apply(before,proof)
        owner.close();other.close()

    def test_preparation_isolates_caller_data_and_callback_cannot_corrupt_next_trial(self):
        source=make_pc_melee_scenario(max_rounds=1)
        prepared=prepare_pc_melee_scenario(source)
        original=deepcopy(prepared._template.source)
        object.__setattr__(source.party[0].pc,'strength',True)
        self.assertEqual(prepared._template.source,original)
        result=run_prepared_pc_melee(prepared,Random(42))
        result.close()
        request=PcMeleeSimulationRequest(original,42,2)
        expected=run_pc_melee_simulation(request)
        def poison(record):
            object.__setattr__(record.source_scenario.party[0].pc,'strength',True)
        self.assertEqual(run_pc_melee_simulation(request,on_trial_complete=poison),expected)

    def test_rng_closure_cannot_mutate_the_private_prepared_source(self):
        request=PcMeleeSimulationRequest(make_pc_melee_scenario(max_rounds=1),42,2)
        expected=run_pc_melee_simulation(deepcopy(request))
        class MutatingRandom(Random):
            def randint(self,a,b):
                object.__setattr__(request.scenario.party[0].pc,'strength',True)
                return super().randint(a,b)
        self.assertEqual(run_pc_melee_simulation(request,rng_factory=MutatingRandom),expected)

    def test_delta_rejects_foreign_definition_side_and_wrong_nested_types(self):
        from towr.domain.turn_models import CombatSide
        source=make_pc_melee_scenario(max_rounds=1)
        prepared=prepare_pc_melee_scenario(source)
        owner=_PcRuntimeOwner(prepared._template,prepared.features)
        self.addCleanup(owner.close)
        before=owner.current
        enemy=before.enemies[0]
        changed=replace(enemy,definition=replace(enemy.definition))
        with self.assertRaises(ValueError):pc_forecast_frame(before,enemies=(changed,))
        changed=replace(enemy,state=replace(enemy.state,side=CombatSide.PLAYERS_AND_ALLIES))
        with self.assertRaises(ValueError):pc_forecast_frame(before,enemies=(changed,))
        poisoned=deepcopy(enemy.state.injury)
        object.__setattr__(poisoned,'defeated',0)
        changed=replace(enemy,state=replace(enemy.state,injury=poisoned))
        with self.assertRaises((TypeError,ValueError)):pc_forecast_frame(before,enemies=(changed,))
        self.assertIs(owner.current,before)

    def test_compact_completion_releases_runtime_owner_without_a_gc_cycle(self):
        from weakref import ref
        summary=run_prepared_pc_melee(prepare_pc_melee_scenario(make_pc_melee_scenario()),Random(42))
        owner=ref(summary.state._owner)
        summary.close()
        del summary
        self.assertIsNone(owner())

    def test_broken_exit_index_equals_the_reference_history(self):
        from tests.unit.test_m24_pc_npc_exit import scene_with_exit
        self.assert_same(scene_with_exit(),lambda seed:ScriptedD10([1]*3+[10]*3))

    def test_compiled_mechanisms_cannot_be_disabled_by_a_forged_plan(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_runtime_features import PcRuntimeFeatures
        prepared=prepare_pc_melee_scenario(magic_scenario())
        object.__setattr__(prepared,'features',PcRuntimeFeatures(frozenset()))
        with self.assertRaises(ValueError):run_prepared_pc_melee(prepared,Random(42))

    def test_worker_prepares_equal_complete_payload_once_and_rejects_poison(self):
        import towr.simulation.pc_melee_process as worker
        source=make_pc_melee_scenario(max_rounds=1)
        with patch.object(worker,'_worker_prepared_key',None),patch.object(worker,'_worker_prepared',None),\
                patch('towr.engine.pc_prepared.prepare_pc_melee_scenario',wraps=prepare_pc_melee_scenario) as prepare:
            first=worker._prepared_worker_scenario(source)
            self.assertIs(worker._prepared_worker_scenario(deepcopy(source)),first)
            second=worker._prepared_worker_scenario(replace(source,id='next:candidate'))
            self.assertIsNot(first,second)
            self.assertEqual(prepare.call_count,2)
            bad=deepcopy(source)
            object.__setattr__(bad.party[0].pc,'strength',True)
            with self.assertRaises((TypeError,ValueError)):worker._prepared_worker_scenario(bad)
            self.assertIs(worker._worker_prepared,second)

    def test_completion_rejects_empty_history_and_changed_action_count(self):
        from towr.engine.pc_prepared import PcMeleeRunSummary
        from towr.domain.pc_melee_result_models import PcMeleeOutcome
        prepared=prepare_pc_melee_scenario(make_pc_melee_scenario())
        owner=_PcRuntimeOwner(prepared._template,prepared.features)
        try:
            with self.assertRaises(ValueError):
                PcMeleeRunSummary(owner.current,PcMeleeOutcome.OBJECTIVE_ACHIEVED,None,0)
        finally:
            owner.close()
        result=run_prepared_pc_melee(prepared,Random(42))
        try:
            with self.assertRaises(ValueError):replace(result,executed_actions=result.executed_actions+1)
        finally:
            result.close()

    def test_runtime_pending_queue_rejects_unrelated_types(self):
        prepared=prepare_pc_melee_scenario(make_pc_melee_scenario())
        owner=_PcRuntimeOwner(prepared._template,prepared.features)
        try:
            with self.assertRaises(TypeError):
                owner.forecast(owner.current,dict(pending=(object(),),
                    pending_actor_id=owner.current.party[0].actor_id))
        finally:
            owner.close()
