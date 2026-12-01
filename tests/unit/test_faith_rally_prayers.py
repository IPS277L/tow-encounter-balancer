from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_prayer_conditions import source,battlefield
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_action_models import execute_faith_prayer
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult
from towr.domain.faith_rally_prayer_models import (BeaconConditionTarget,BeaconPreparation,
    BeaconWillpowerSource,BeaconRallyResult,BeaconRallyHistory)
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.test_models import Skill,TestRequest,TestProfile
from towr.rules.test_resolution import resolve_test


def prepared(*,owner=ConditionState(),ally=ConditionState(),ongoing=frozenset(),field=None):
    paid=source(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE,field=battlefield() if field is None else field)
    request=replace(paid.payment.source_request,actor_conditions=owner)
    payment=execute_faith_prayer(request)
    paid=PaidPrayerEffectSource(payment,payment.observance,paid.activation_battlefield)
    return BeaconPreparation(paid,(BeaconConditionTarget('pc',owner),BeaconConditionTarget('ally',ally,ongoing)))


def rallied(preparation,values=(1,10),selected=()):
    actor=preparation.source.activation.actor_id
    test=PrayerTestRequest(actor,Skill.WILLPOWER,TestRequest(preparation.source.activation.activation_action_id+':willpower',TestProfile(2,5)))
    before=BeaconWillpowerSource(preparation,test,preparation.owner_conditions_after_broken)
    actual=PrayerTestResult(test,resolve_test(test.test,SequenceRandom(values)))
    return BeaconRallyResult(before,actual,selected)


class FaithRallyPrayerTests(TestCase):
    def test_broken_is_removed_from_all_actual_short_allies_before_recorded_willpower_and_selected_stagger(self):
        before=prepared(owner=ConditionState(frozenset((Condition.STAGGERED,))),
            ally=ConditionState(frozenset((Condition.BROKEN,Condition.STAGGERED,Condition.DRAINED))))
        self.assertFalse(before.after_broken[1].conditions.has(Condition.BROKEN))
        result=rallied(before,selected=('ally',))
        self.assertTrue(result.after[0].conditions.has(Condition.STAGGERED))
        self.assertEqual(result.after[1].conditions.conditions,frozenset((Condition.DRAINED,)))
        self.assertTrue(before.targets[1].conditions.has(Condition.BROKEN))
        self.assertEqual(result.test.test.effective_successes,1)
        BeaconRallyHistory((result,))

    def test_zero_success_still_removes_broken_and_ongoing_causes_never_disappear(self):
        before=prepared(ally=ConditionState(frozenset((Condition.BROKEN,Condition.STAGGERED))),
            ongoing=frozenset((Condition.STAGGERED,)))
        result=rallied(before,values=(9,10))
        self.assertEqual(result.after[1].conditions.conditions,frozenset((Condition.STAGGERED,)))
        with self.assertRaises(ValueError):rallied(before,values=(1,1),selected=('ally',))
        locked=prepared(ally=ConditionState(frozenset((Condition.BROKEN,))),ongoing=frozenset((Condition.BROKEN,)))
        self.assertTrue(rallied(locked).after[1].conditions.has(Condition.BROKEN))

    def test_actual_range_and_allied_roster_exclude_enemies_objects_and_far_allies(self):
        before=prepared()
        with self.assertRaises(ValueError):replace(before,targets=before.targets[:1])
        with self.assertRaises(ValueError):replace(before,targets=(*before.targets,BeaconConditionTarget('other',ConditionState())))
        field=with_actor_placement(battlefield(),'ally','b')
        paid=source(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE,field=field)
        BeaconPreparation(paid,(BeaconConditionTarget('pc',ConditionState()),))
        with self.assertRaises(ValueError):BeaconPreparation(paid,before.targets)
        close=with_actor_placement(field,'ally','b',close_to_ids=('pc',))
        prepared(field=close)

    def test_selection_test_phase_and_actual_paid_slot_aliases_are_rejected(self):
        before=prepared(ally=ConditionState(frozenset((Condition.STAGGERED,))))
        result=rallied(before,selected=('ally',))
        for selected in (('ally','ally'),('pc',),('minion',)):
            with self.assertRaises(ValueError):rallied(before,selected=selected)
        with self.assertRaises(ValueError):rallied(before,values=(10,10),selected=('ally',))
        with self.assertRaises(ValueError):replace(result.source,actor_conditions=ConditionState(frozenset((Condition.BROKEN,))))
        with self.assertRaises(ValueError):BeaconRallyHistory((result,result))
        request=before.source.payment.source_request
        request=replace(request,id='alias',activation=replace(request.activation,instance_id='alias',activation_action_id='alias'))
        payment=execute_faith_prayer(request)
        alias=replace(before,source=PaidPrayerEffectSource(payment,payment.observance,before.source.activation_battlefield))
        with self.assertRaises(ValueError):BeaconRallyHistory((result,rallied(alias,selected=('ally',))))
        forged=deepcopy(result)
        object.__setattr__(forged,'after',before.targets)
        with self.assertRaises(TypeError):BeaconRallyHistory((forged,))
