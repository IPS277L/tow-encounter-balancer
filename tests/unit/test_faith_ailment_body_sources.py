from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_ailment_prayers import cure,ailment
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_ailment_prayer_models import FaithAilmentState,FaithAilmentHistory
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
from towr.domain.faith_morr_ailment_models import MorrAilmentConditions,MorrAilmentRetention
from towr.domain.injury_models import CharacterInjuryState


class AilmentBodySourceTests(TestCase):
    def test_paid_cure_removes_only_its_actual_source_and_never_changes_health(self):
        result=cure(3)
        history=FaithAilmentHistory((result.patient,result.priest),(result,))
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.DRAINED,Condition.PRONE))))
        for independent,expected in ((frozenset(),frozenset((Condition.PRONE,))),
                (frozenset((Condition.DRAINED,)),body.conditions.conditions)):
            receipt=MorrAilmentConditions(result.source.activation.battle_id,history,
                result.patient.actor_id,body,independent)
            self.assertEqual(receipt.state.conditions.conditions,expected)
            self.assertEqual(replace(receipt.state,conditions=body.conditions),body)
        with self.assertRaises(ValueError):
            MorrAilmentConditions('another-battle',history,result.patient.actor_id,body,frozenset())
        with self.assertRaises(ValueError):
            MorrAilmentConditions(result.source.activation.battle_id,history,'outsider',body,frozenset())

    def test_transfer_is_not_new_disease_and_actual_dawn_preserves_other_sources(self):
        own=FaithAilmentState('pc',(ailment('own-disease'),))
        result=cure(0,complication=True,priest=own)
        initial=(result.patient,own)
        night=FaithHealingBoundary('night','gm:night','day','night',FaithHealingMoment.NIGHT)
        dawn=FaithHealingBoundary('dawn','gm:dawn','night','day:2',FaithHealingMoment.DAWN)
        history=FaithAilmentHistory(initial,(result,night,dawn))
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.DRAINED,Condition.BLINDED))))
        receipt=MorrAilmentConditions(result.source.activation.battle_id,history,'pc',body,frozenset())
        self.assertEqual(receipt.state,body)
        self.assertEqual(next(row for row in history.current if row.actor_id=='pc'),own)
        with self.assertRaises(ValueError):
            MorrAilmentConditions(result.source.activation.battle_id,FaithAilmentHistory(initial,(result,night)),
                'pc',body,frozenset())

    def test_transfer_expiry_does_not_restore_conditions_to_a_dead_body(self):
        result=cure(0,complication=True)
        dawn=FaithHealingBoundary('dawn','gm:dawn','day','day:2',FaithHealingMoment.DAWN)
        history=FaithAilmentHistory((result.patient,result.priest),(result,dawn))
        body=CharacterInjuryState(dead=True)
        receipt=MorrAilmentConditions(result.source.activation.battle_id,history,'pc',body,frozenset())
        self.assertEqual(receipt.state,body)

    def test_ongoing_retention_is_an_existing_source_without_a_new_stagger_price(self):
        disease=replace(ailment('illness'),conditions=frozenset((Condition.STAGGERED,)))
        history=FaithAilmentHistory((FaithAilmentState('pc',(disease,)),))
        body=CharacterInjuryState()
        receipt=MorrAilmentRetention('battle',history,'pc',body,'actual:wound-complete')
        self.assertTrue(receipt.state.conditions.has(Condition.STAGGERED))
        self.assertEqual(receipt.state.wounds,())
        with self.assertRaises(ValueError):MorrAilmentRetention('battle',history,'pc',receipt.state,'duplicate-no-delta')
