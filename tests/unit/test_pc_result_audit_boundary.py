"""Recorded frames require canonical values and types, not another replay."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_melee_scripted import run_player_victory


class PcResultAuditBoundaryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=run_player_victory()

    def test_completed_result_is_readmitted_with_identical_observations(self):
        self.assertEqual(replace(self.result),self.result)

    def test_equal_but_wrong_nested_frame_type_is_refused_on_both_sides(self):
        for side,index in (('source',0),('state',-1)):
            with self.subTest(side=side):
                step=deepcopy(self.result.steps[index])
                frame=deepcopy(getattr(step,side))
                self.assertEqual(frame.round_state.round_number,1)
                object.__setattr__(frame.round_state,'round_number',True)
                self.assertEqual(frame,getattr(self.result.steps[index],side))
                object.__setattr__(step,side,frame)
                steps=list(self.result.steps);steps[index]=step
                with self.assertRaises((TypeError,ValueError)):
                    replace(self.result,steps=tuple(steps))

    def test_recorded_after_frame_cannot_change_even_with_original_proof(self):
        step=deepcopy(self.result.steps[-1])
        frame=deepcopy(step.state)
        object.__setattr__(frame.round_state,'round_number',2)
        object.__setattr__(step,'state',frame)
        with self.assertRaises((TypeError,ValueError)):
            replace(self.result,steps=(*self.result.steps[:-1],step))

    def test_valid_frames_cannot_authorize_a_missing_or_reordered_transition(self):
        for steps in (self.result.steps[1:],tuple(reversed(self.result.steps))):
            with self.subTest(steps=len(steps)),self.assertRaises((TypeError,ValueError)):
                replace(self.result,steps=steps)
