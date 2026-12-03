"""Exact existing Medical sources at the Faith mortality boundary."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_morr_surgery import surgery_risk
from towr.domain.faith_morr_surgery_models import MorrSurgeryRisk


class FaithMedicalSourceTests(TestCase):
    def test_surgery_risk_retains_the_actual_current_request_body(self):
        for target in ('surgeon','ally'):
            with self.subTest(target=target):
                result=surgery_risk(target_id=target)
                receipt=MorrSurgeryRisk(result)
                self.assertIs(receipt.previous_state,result.source_request.injury_state)
                with self.assertRaises((TypeError,ValueError)):
                    replace(result.source_request,injury_state=replace(receipt.previous_state,dead=True))

    def test_neutral_suppression_requires_a_complete_native_before_frame(self):
        from towr.domain.faith_morr_medical_models import MorrMedicalSuppression
        for source in (None,True,object()):
            with self.subTest(source=type(source)),self.assertRaises(TypeError):
                MorrMedicalSuppression(source,object())
