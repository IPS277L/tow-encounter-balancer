from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.faith_prayers import prepared_prayer
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_ailment_prayer_models import (
    FaithAilment,FaithAilmentKind,FaithAilmentPenalty,FaithAilmentState,
    FaithPrayerComplication,BitterCarthasisResult,FaithAilmentHistory,ailment_conditions_after,
)
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourTestPurpose,faith_favour_test
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
from towr.domain.faith_prayer_action_models import execute_faith_prayer
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.test_models import Skill,TestRequest,TestProfile
from towr.rules.test_resolution import resolve_test,KeepAllFailures


def ailment(identifier,kind=FaithAilmentKind.POISON):
    return FaithAilment(identifier,'gm:'+identifier,kind,frozenset((Condition.DRAINED,)),
        (FaithAilmentPenalty(Skill.ENDURANCE,-1),))


def cure(successes,*,complication=False,actor='pc',patient=None,priest=None,selected=None,action='prayer'):
    request=prepared_prayer(PrayerId.BITTER_CARTHASIS,actor=actor)
    target='npc' if actor=='pc' else 'pc'
    request=replace(request,id=action,activation=replace(request.activation,target_ids=(target,),
        activation_action_id=action,instance_id='instance:'+action))
    field=PcBattlefieldState(SpatialBattleState(ZoneGraph(('near',)),tuple(
        SpatialEntityPlacement(name,'side:'+name,'near') for name in ('pc','npc'))),((actor,target),))
    paid=execute_faith_prayer(request)
    source=PaidPrayerEffectSource(paid,paid.observance,field)
    patient=FaithAilmentState(target,(ailment('poison'),ailment('disease',FaithAilmentKind.DISEASE))) if patient is None else patient
    priest=FaithAilmentState(actor) if priest is None else priest
    test=faith_favour_test(source.observance.effective_favour_source,TestRequest(action+':endurance',TestProfile(3,5)),
        FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS,request.actor_conditions)
    result=PrayerTestResult(PrayerTestRequest(actor,Skill.ENDURANCE,test),
        resolve_test(test,SequenceRandom([1]*successes+[10]*(3-successes)),decisions=KeepAllFailures()))
    return BitterCarthasisResult(source,'gm:touch',patient,priest,
        tuple(row.id for row in patient.ailments) if selected is None else selected,result,
        FaithPrayerComplication('gm:complication',test.id,complication),period_id='day')


class FaithAilmentPrayerTests(TestCase):
    def test_successes_remove_actual_selected_ailments_in_declared_order_for_both_sides(self):
        for actor in ('pc','npc'):
            for successes in range(4):
                with self.subTest(actor=actor,successes=successes):
                    value=cure(successes,actor=actor)
                    self.assertEqual(value.cured_ids,('poison','disease')[:successes])
                    self.assertEqual(len(value.after_patient.ailments),max(0,2-successes))
                    self.assertEqual(value.after_priest,value.priest)
                    self.assertEqual(len(value.patient.ailments),2)
                    self.assertTrue(value.source.payment.slot.executed)
                    FaithAilmentHistory((value.patient,value.priest),(value,))

    def test_complication_transfers_all_selected_symptoms_even_with_zero_successes(self):
        for successes in range(4):
            value=cure(successes,complication=True)
            self.assertEqual(tuple(row.ailment for row in value.after_priest.transferred),value.patient.ailments)
            self.assertEqual(value.after_priest.ailments,())
            self.assertTrue(value.after_priest.conditions>=frozenset((Condition.DRAINED,)))
            self.assertEqual(sum(row.amount for row in value.after_priest.test_modifiers(Skill.ENDURANCE)),-2)
            self.assertEqual(value.after_priest.test_modifiers(Skill.MELEE),())
        # The GM decision is explicit; no property of nine-valued dice can
        # silently stand in for PG108's optional Complication judgement.
        self.assertFalse(cure(0).complication.occurs)

    def test_selection_is_actual_and_does_not_silently_cure_an_unselected_ailment(self):
        value=cure(3,complication=True,selected=('disease',))
        self.assertEqual(value.cured_ids,('disease',))
        self.assertEqual(tuple(row.id for row in value.after_patient.ailments),('poison',))
        self.assertEqual(tuple(row.ailment.id for row in value.after_priest.transferred),('disease',))
        for selected in (('absent',),('poison','poison')):
            with self.assertRaises(ValueError):cure(1,selected=selected)

    def test_real_dawn_ends_only_transferred_symptoms_not_other_disease(self):
        own=FaithAilmentState('pc',(ailment('independent-disease',FaithAilmentKind.DISEASE),))
        value=cure(3,complication=True,priest=own)
        night=FaithHealingBoundary('night','gm:night','day','night',FaithHealingMoment.NIGHT)
        dawn=FaithHealingBoundary('dawn','gm:dawn','night','tomorrow',FaithHealingMoment.DAWN)
        history=FaithAilmentHistory((value.patient,own),(value,night,dawn))
        priest=next(row for row in history.current if row.actor_id=='pc')
        self.assertEqual(priest,own)
        self.assertEqual(FaithAilmentHistory((value.patient,own),(value,night)).current[-1],value.after_priest)
        with self.assertRaises(ValueError):FaithAilmentHistory((value.patient,own),(value,dawn,night))

    def test_independent_conditions_survive_removal_of_last_ailment_source(self):
        value=cure(3)
        conditions=ConditionState(frozenset((Condition.DRAINED,Condition.PRONE)))
        self.assertEqual(ailment_conditions_after(value.patient,value.after_patient,conditions,frozenset()).conditions,
            frozenset((Condition.PRONE,)))
        self.assertEqual(ailment_conditions_after(value.patient,value.after_patient,conditions,
            frozenset((Condition.DRAINED,))),conditions)
        partial=cure(1)
        self.assertEqual(ailment_conditions_after(partial.patient,partial.after_patient,conditions,frozenset()),conditions)

    def test_foreign_complication_touch_body_and_replayed_cure_are_rejected(self):
        value=cure(1)
        for changes in (dict(touch_confirmation_id=''),dict(complication=replace(value.complication,test_id='foreign')),
                dict(priest=value.patient)):
            with self.assertRaises((ValueError,TypeError)):replace(value,**changes)
        with self.assertRaises(ValueError):FaithAilmentHistory((value.patient,value.priest),(value,value))
        with self.assertRaises(ValueError):FaithAilmentHistory((value.after_patient,value.priest),(value,))
        with self.assertRaises(TypeError):replace(value.complication,occurs=1)

    def test_aliased_action_ids_cannot_spend_the_same_actual_slot_twice(self):
        first=cure(0,complication=True)
        alias=cure(0,complication=True,patient=first.after_patient,priest=first.after_priest,action='alias')
        with self.assertRaises(ValueError):FaithAilmentHistory((first.patient,first.priest),(first,alias))
