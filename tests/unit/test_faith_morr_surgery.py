"""Morr consumes actual paid Surgery risks, including nonfatal consequences."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.unit.test_k1_combat_surgeon_battle_surgery import surgical_state, surgery_request
from towr.domain.faith_morr_surgery_models import MorrSurgeryRisk
from towr.domain.surgery_failure_resolution_models import (
    SurgeryFailureOutcome, SurgeryFailureResolutionRequest, SurgeryRiskPolicy,
)
from towr.rules.combat_surgeon_surgery_resolution import execute_combat_surgeon_battle_surgery_action
from towr.rules.surgery_failure_resolution import resolve_surgery_failure


def surgery_risk(*, draw=6, target_id='surgeon', label='risk:resolve',action_number=1,consumed=()):
    """One paid failed action and an explicit, scenario-specific GM policy."""
    surgery = execute_combat_surgeon_battle_surgery_action(surgery_request(action_number, surgical_state(),
        target_id=target_id, target_in_close_range=None if target_id=='surgeon' else True),
        SequenceRandom((10,10,10)))
    request = SurgeryFailureResolutionRequest(label, surgery,
        SurgeryRiskPolicy('gm:scene:risk',2,3,1,'A permanent surgical scar'), surgery.state,consumed)
    return resolve_surgery_failure(request,SequenceRandom((draw,)))


class MorrSurgeryTests(TestCase):
    def test_death_retains_actual_paid_action_risk_policy_and_injuries_without_rng(self):
        result = surgery_risk()
        with patch('towr.rules.surgery_failure_resolution.resolve_surgery_failure',
                side_effect=AssertionError('Morr cannot roll again')):
            receipt = MorrSurgeryRisk(result)
            self.assertEqual(replace(receipt),receipt)
        self.assertTrue(receipt.fatal)
        self.assertIs(receipt.result.outcome,SurgeryFailureOutcome.DEATH)
        self.assertIs(receipt.surgery,result.source_request.surgery)
        self.assertEqual(receipt.battle_id,'battle:1')
        self.assertEqual(receipt.target_id,'surgeon')
        self.assertEqual(receipt.source_id,'risk:resolve')
        self.assertEqual(receipt.state,replace(receipt.previous_state,dead=True))
        self.assertEqual(receipt.state.wounds,receipt.previous_state.wounds)
        self.assertEqual(receipt.state.active_wound_effects,receipt.previous_state.active_wound_effects)
        self.assertEqual(receipt.surgery.exacting.test_result.trace.final_values,(10,10,10))
        self.assertTrue(receipt.surgery.slot.executed)
        self.assertEqual(sum(slot.executed for slot in receipt.surgery.round_state.active_turn.action_slots),1)
        self.assertEqual(pickle.loads(pickle.dumps(receipt)),receipt)

    def test_nonfatal_outcomes_keep_disfigurement_as_its_actual_persistent_fact(self):
        for draw in (1,3):
            with self.subTest(draw=draw):
                result=surgery_risk(draw=draw)
                receipt=MorrSurgeryRisk(result)
                self.assertFalse(receipt.fatal)
                self.assertEqual(receipt.state,receipt.previous_state)
                self.assertIs(receipt.disfigurement,result.disfigurement)
                if draw==3:
                    self.assertEqual(receipt.disfigurement.wound,receipt.state.wounds[0])
                    self.assertEqual(receipt.disfigurement.target_id,receipt.target_id)
                    self.assertEqual(receipt.disfigurement.description,'A permanent surgical scar')
                else:self.assertIsNone(receipt.disfigurement)

    def test_ally_target_comes_from_full_action_not_surgeon_or_free_identifier(self):
        receipt=MorrSurgeryRisk(surgery_risk(target_id='ally'))
        self.assertEqual(receipt.target_id,'ally')
        self.assertEqual(receipt.surgery.source_request.surgeon_id,'surgeon')
        forged=deepcopy(receipt.result)
        object.__setattr__(forged.source_request.surgery.source_request,'target_id','enemy')
        with self.assertRaises(ValueError):MorrSurgeryRisk(forged)

    def test_renaming_resolution_does_not_create_a_new_failed_surgical_source(self):
        result=surgery_risk()
        renamed=replace(result,source_request=replace(result.source_request,id='renamed:resolution'))
        original=MorrSurgeryRisk(result); alias=MorrSurgeryRisk(renamed)
        self.assertNotEqual(original.source_id,alias.source_id)
        self.assertEqual(original.cause_key,alias.cause_key)

    def test_forged_outcome_draw_policy_patient_and_action_are_rejected(self):
        original=surgery_risk()
        for mutation in ('outcome','draw','policy','patient','paid','test'):
            with self.subTest(mutation=mutation):
                forged=deepcopy(original)
                if mutation=='outcome':object.__setattr__(forged,'outcome',SurgeryFailureOutcome.NO_COMPLICATION)
                elif mutation=='draw':object.__setattr__(forged,'draw',1)
                elif mutation=='policy':object.__setattr__(forged.source_request.policy,'death',0)
                elif mutation=='patient':object.__setattr__(forged,'state',forged.source_request.injury_state)
                elif mutation=='paid':object.__setattr__(forged.source_request.surgery.slot,'execution',None)
                else:object.__setattr__(forged.source_request.surgery.exacting.test_result.trace,
                    'final_values',(1,1,1))
                with self.assertRaises((TypeError,ValueError)):MorrSurgeryRisk(forged)

    def test_raw_action_flags_and_downtime_are_not_paid_battle_surgery_evidence(self):
        result=surgery_risk()
        for source in (True,'dead',result.source_request.surgery):
            with self.subTest(source=type(source)),self.assertRaises(TypeError):MorrSurgeryRisk(source)
        from tests.unit.test_k1_downtime_surgery import surgery_request as downtime_request
        from towr.rules.surgery_resolution import resolve_downtime_surgery
        downtime=resolve_downtime_surgery(downtime_request(surgical_state()),SequenceRandom((10,10,10)))
        request=SurgeryFailureResolutionRequest('downtime:risk',downtime,
            SurgeryRiskPolicy('gm:danger',0,0,1),downtime.state)
        with self.assertRaises(TypeError):
            MorrSurgeryRisk(resolve_surgery_failure(request,SequenceRandom((1,))))
