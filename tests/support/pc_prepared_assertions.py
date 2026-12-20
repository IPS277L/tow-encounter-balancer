"""Differential assertions for the two actual engine paths; no expected rule algorithm."""
from copy import copy, deepcopy
from dataclasses import fields, replace
from random import Random
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10, first_wound_script, heavy_prefix
from towr.domain.pc_melee_result_models import PcMeleeState, pc_melee_proof_event, validate_pc_melee_source_types
from towr.domain._pc_runtime_frame import _PcRuntimeOwner, pc_forecast_frame
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee
from towr.simulation._pc_melee_trial_observer import PcMeleeTrialObserver
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_trial, run_pc_melee_simulation


class RecordingRandom:
    def __init__(self, source):
        self.source=source
        self.calls=[]
    def randint(self,a,b):
        value=self.source.randint(a,b)
        self.calls.append((a,b,value))
        return value


class PcPreparedAssertions:
    def assert_same(self,source,factory=Random):
        first,second=RecordingRandom(factory(42)),RecordingRandom(factory(42))
        reference=run_pc_melee_scenario(source,first)
        observer=PcMeleeTrialObserver(source)
        seen=[]
        def observe(before,proof,after):
            expected=reference.steps[len(seen)]
            event = pc_melee_proof_event(expected.proof)
            self.assertEqual(proof,event)
            validate_pc_melee_source_types(proof,event)
            for actual,canonical in ((before,expected.source),(after,expected.state)):
                for field in fields(PcMeleeState):
                    left,right=getattr(actual,field.name),getattr(canonical,field.name)
                    self.assertEqual(left,right,field.name)
                    validate_pc_melee_source_types(left,right)
            observer.observe(before,proof,after)
            seen.append(proof)
        actual=run_prepared_pc_melee(prepare_pc_melee_scenario(source),second,on_transition=observe)
        try:
            self.assertEqual(len(seen),len(reference.steps))
            self.assertEqual(first.calls,second.calls)
            self.assertEqual(actual.outcome,reference.outcome)
            self.assertEqual(actual.unsupported,reference.unsupported)
            self.assertEqual(actual.executed_actions,reference.executed_actions)
            request=PcMeleeSimulationRequest(source,42,1)
            with patch('towr.simulation.pc_melee_simulation.run_pc_melee_scenario',return_value=reference):
                expected=run_pc_melee_trial(request,0)
            self.assertEqual(observer.record(0,request.seed_for(0),actual),expected)
        finally:
            actual.close()

