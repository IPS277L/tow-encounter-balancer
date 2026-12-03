"""A finite Hammer ending preserves history and expires pending effects."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_hammer_trigger import hammer,witness
from towr.domain.faith_hammer_trigger_models import HammerPrayerBank,HammerPrayerAttack,HammerPrayerBattleEnd


class FaithBattleEndSourceTests(TestCase):
    def test_hammer_end_preserves_ignitions_consumed_receipts_and_expires_unfired_source(self):
        one=hammer();hit=HammerPrayerAttack(witness(one.use),(one,))
        two=hammer(use=one.use,round_number=2)
        bank=HammerPrayerBank('battle',(one.source,hit,two.source))
        self.assertEqual(bank.pending_ids,(two.source.activation.instance_id,))
        end=HammerPrayerBattleEnd('battle','actual:native:end')
        ended=replace(bank,events=(*bank.events,end))
        self.assertEqual(ended.pending_ids,())
        self.assertEqual(ended.consumed_ids,bank.consumed_ids)
        self.assertEqual(ended.ignitions,bank.ignitions)
        self.assertEqual(ended.observed_attack_ids,bank.observed_attack_ids)
        for event in (end,two.source,hit):
            with self.assertRaises((ValueError,TypeError)):replace(ended,events=(*ended.events,event))
        with self.assertRaises(ValueError):replace(bank,events=(*bank.events,replace(end,battle_id='foreign')))
