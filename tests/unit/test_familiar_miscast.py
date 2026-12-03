"""Exact original/final table evidence without another Casting or pool change."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from towr.domain.familiar_miscast_models import FamiliarMiscastReroll
from towr.domain.magic_models import MiscastRollRequest,WizardMagicState
from towr.rules.miscast_resolution import resolve_miscast_roll


def actual():
    request=MiscastRollRequest('actual:roll','actual:trigger','caster',2,1)
    state=WizardMagicState(miscast_dice=2)
    return request,resolve_miscast_roll(request,state,SequenceRandom((10,7,1)))


class FamiliarMiscastEvidenceTests(TestCase):
    def test_only_the_chosen_die_changes_and_the_new_worse_result_is_kept(self):
        request,roll=actual();unchanged=deepcopy(roll)
        proof=FamiliarMiscastReroll(request,roll,2,10)
        self.assertEqual(proof.result.roll_values,(10,7,10))
        self.assertEqual(proof.result.total,27)
        self.assertEqual(proof.result.state,roll.state)
        self.assertEqual(proof.request.pool_dice_count,2)
        self.assertEqual(proof.result.effect_request.bonus_dice,1)
        self.assertEqual(proof.original,unchanged)
        self.assertEqual(replace(proof),proof)

    def test_actual_request_original_result_and_exact_replacement_are_readmitted(self):
        request,roll=actual()
        for index,value in ((True,1),(-1,1),(3,1),(0,True),(0,0),(0,11)):
            with self.subTest(index=index,value=value),self.assertRaises((ValueError,TypeError)):
                FamiliarMiscastReroll(request,roll,index,value)
        for bad in (replace(roll,total=1),replace(roll,target_id='other'),
                replace(roll,roll_values=(10,7,True)),replace(roll,applied_rule_ids=())):
            with self.subTest(bad=bad),self.assertRaises((ValueError,TypeError)):
                FamiliarMiscastReroll(request,bad,0,1)

