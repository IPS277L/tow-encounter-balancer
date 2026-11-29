"""Canonical projection boundaries retain actual sources and mandatory order."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_hochland_scenarios import make_pc_hochland_scenario
from tests.support.pc_melee_scripted import ScriptedD10,run_first_wound,run_player_victory
from towr.domain._pc_melee_projection import project_pc_step,_project_pc_step_updates
from towr.domain._pc_priority_projection import project_pc_priority_step
from towr.domain._pc_projection_common import _same
from towr.domain._pc_round_projection import project_pc_clock_start
from towr.domain.pc_aim_models import PcAimConsumptionProof
from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponDropProof
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class PcProjectionPhaseTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.victory=run_player_victory()
        cls.loss=run_first_wound(8)
        cls.dropped=next(step for step in cls.loss.steps
                         if type(step.proof) is PcBriarrootWeaponDropProof)
        rng=ScriptedD10([10,10,10,10,10,1,1,10,10,1,1,1])
        cls.aim=run_pc_melee_scenario(
            make_pc_hochland_scenario(max_rounds=1,npc_toughness=20),rng)
        rng.assert_exhausted()

    def test_actual_weapon_loss_returns_updates_without_mutating_its_source(self):
        step=self.dropped;before=deepcopy(step.source);calls=[]
        def materialize(**updates):
            calls.append(updates)
            return updates
        def no_delegate(*args):
            self.fail('physical weapon loss must not delegate to a full-frame projector')
        updates=project_pc_priority_step(step.source,step.proof,materialize,no_delegate)
        self.assertEqual(len(calls),1)
        self.assertEqual(updates['history'],(*step.source.history,step.proof))
        self.assertEqual(replace(step.source,**updates),step.state)
        self.assertEqual(_project_pc_step_updates(step.source,step.proof),updates)
        self.assertEqual(step.source,before)

    def test_mandatory_loss_cannot_be_skipped_by_an_actual_later_turn_end(self):
        end=self.loss.steps[self.loss.steps.index(self.dropped)+1]
        with patch('towr.domain._pc_melee_projection.project_pc_clock_end',
                   side_effect=AssertionError('clock end ran before the physical guard')) as clock:
            with self.assertRaisesRegex(ValueError,'actual Wound weapon loss'):
                project_pc_step(self.dropped.source,end.proof)
        clock.assert_not_called()

    def test_clock_and_updates_share_the_actual_start_without_a_second_frame(self):
        step=self.victory.steps[0];before=deepcopy(step.source)
        updates=project_pc_clock_start(step.source,step.proof,lambda **changes:changes)
        self.assertEqual(updates['round_state'],step.state.round_state)
        canonical=_project_pc_step_updates(step.source,step.proof)
        self.assertEqual(replace(step.source,**canonical),step.state)
        self.assertEqual(step.source,before)
        with self.assertRaises(ValueError):
            project_pc_step(step.state,step.proof)

    def test_equal_but_wrong_nested_type_still_fails_the_shared_source_check(self):
        expected=self.victory.steps[0].proof
        forged=deepcopy(expected)
        object.__setattr__(forged.state,'round_number',True)
        self.assertEqual(forged,expected)
        with self.assertRaises((TypeError,ValueError)):
            _same(forged,expected,'changed actual clock')

    def test_full_frame_delegation_is_still_refused_by_the_updates_only_path(self):
        step=next(step for step in self.aim.steps if type(step.proof) is PcAimConsumptionProof)
        before=deepcopy(step.source)
        self.assertEqual(project_pc_step(step.source,step.proof),step.state)
        with self.assertRaisesRegex(ValueError,'no canonical updates for project_pc_aim_step'):
            _project_pc_step_updates(step.source,step.proof)
        self.assertEqual(step.source,before)
