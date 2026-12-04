from dataclasses import replace
from unittest import TestCase

from tests.integration.test_knightly_vows_native import vow_source
from towr.simulation.pc_oath_statistics import PcOathCount,oath_count_actors,validate_oath_counts,sum_oath_counts


class KnightlyVowStatisticsTests(TestCase):
    def check(self,source,row):
        validate_oath_counts((row,),source,trials=1,started_rounds=1,actions=0)

    def test_implied_owner_and_recovery_use_the_same_once_session_budget(self):
        source=vow_source(grail=False)
        self.assertEqual(oath_count_actors(source),('pc1',))
        row=PcOathCount('pc1',questing_recoveries=1,questing_honour_activations=1)
        self.check(source,row)
        with self.assertRaises(ValueError):self.check(source,replace(row,glorious_activations=1))
        with self.assertRaises(ValueError):self.check(source,replace(row,questing_recoveries=0))
        used=vow_source(grail=False,used=True)
        with self.assertRaises(ValueError):self.check(used,row)
        funded=PcOathCount('pc1',questing_recoveries=1,questing_fate_recoveries=1,fate_spends=1,fate_session_cost=1)
        self.check(used,funded)
        self.assertEqual(sum_oath_counts(((funded,),(funded,)),used)[0].questing_recoveries,2)

    def test_paid_grail_is_separate_from_one_free_negation_and_uses_actual_fate_budget(self):
        source=vow_source()
        row=PcOathCount('pc1',wound_negations=2,grail_paid_negations=1,fate_spends=1,fate_session_cost=1)
        self.check(source,row)
        for invalid in (replace(row,wound_negations=3),replace(row,grail_paid_negations=0),
                replace(row,fate_spends=0),replace(row,wound_negations=0)):
            with self.assertRaises(ValueError):self.check(source,invalid)
        with self.assertRaises(ValueError):self.check(vow_source(grail=False),row)
