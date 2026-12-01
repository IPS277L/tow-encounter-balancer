"""Concrete paid Prayer outcomes preserve physical objects and unknown truths."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.faith_prayers import prepared_prayer
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_object_prayer_models import (
    FaithFastenerKind,FaithFastenerState,FaithFastenerOpening,FaithFastenerHistory,
    FaithDeceptionKind,FaithDeceptionFact,FaithTruthFinding,
)
from towr.domain.faith_observance_models import (
    FaithObservanceEvent,FaithObservanceKind,observe_faith_event,
)
from towr.domain.faith_prayer_action_models import execute_faith_prayer
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection


def source(prayer,targets,*,actor='pc',object_zone=None,object_id='lock',close=False):
    request=prepared_prayer(prayer,actor=actor)
    request=replace(request,activation=replace(request.activation,target_ids=targets))
    graph=ZoneGraph(('near','adjacent','far'),(
        ZoneConnection('near','adjacent'),ZoneConnection('adjacent','far')))
    placements=(SpatialEntityPlacement('pc','allies','near'),SpatialEntityPlacement('npc','enemies','near'))
    if object_zone is not None:placements=(*placements,SpatialEntityPlacement(object_id,'objects',object_zone))
    battlefield=PcBattlefieldState(SpatialBattleState(graph,placements),((actor,object_id),) if close else ())
    paid=execute_faith_prayer(request)
    return PaidPrayerEffectSource(paid,paid.observance,battlefield)


class FaithObjectPrayerTests(TestCase):
    def test_each_real_fastener_opens_without_being_destroyed_or_dispelling_a_ward(self):
        for actor in ('pc','npc'):
            for kind in FaithFastenerKind:
                with self.subTest(actor=actor,kind=kind):
                    paid=source(PrayerId.AN_INVITATION,('lock',),actor=actor)
                    before=FaithFastenerState('lock','near','gm:lock',kind,True,('spell:ward',))
                    result=FaithFastenerOpening(paid,before)
                    self.assertEqual(result.after,replace(before,secured=False))
                    self.assertTrue(before.secured)
                    self.assertEqual(result.after.magical_ward_ids,('spell:ward',))
                    self.assertEqual(FaithFastenerHistory(before,(result,)).current,result.after)
                    self.assertTrue(paid.payment.slot.executed)
                    self.assertEqual(paid.observance.miracles.access.miracles_spent,0)

    def test_actual_short_and_explicit_cross_edge_close_not_implicit_adjacent(self):
        before=FaithFastenerState('lock','adjacent','gm:lock',FaithFastenerKind.LOCK,True)
        with self.assertRaisesRegex(ValueError,'Short Range'):
            FaithFastenerOpening(source(PrayerId.AN_INVITATION,('lock',),object_zone='adjacent'),before)
        paid=source(PrayerId.AN_INVITATION,('lock',),object_zone='adjacent',close=True)
        self.assertFalse(FaithFastenerOpening(paid,before).after.secured)
        with self.assertRaisesRegex(ValueError,'physical position'):
            FaithFastenerOpening(paid,replace(before,zone_id='near'))
        with self.assertRaises(ValueError):
            FaithFastenerOpening(paid,replace(before,zone_id='missing'))

    def test_wrong_prayer_target_inactive_source_and_replayed_openings_are_rejected(self):
        paid=source(PrayerId.AN_INVITATION,('lock',))
        before=FaithFastenerState('lock','near','gm:lock',FaithFastenerKind.LOCK,True)
        opening=FaithFastenerOpening(paid,before)
        with self.assertRaises(ValueError):FaithFastenerHistory(before,(opening,opening))
        with self.assertRaises(ValueError):FaithFastenerHistory(opening.after,(opening,))
        with self.assertRaises(ValueError):FaithFastenerOpening(source(PrayerId.TRUTH_WILL_OUT,('pc',)),before)
        with self.assertRaises(ValueError):FaithFastenerOpening(paid,replace(before,id='other'))
        breach=FaithObservanceEvent('breach','pc','battle',FaithObservanceKind.BREACH,'action:crime')
        inactive=replace(paid,observance=observe_faith_event(paid.observance,breach))
        with self.assertRaises(ValueError):FaithFastenerOpening(inactive,before)
        # A later breach cannot retroactively relock the completed physical
        # opening: its immutable receipt retains observance at that moment.
        self.assertFalse(FaithFastenerHistory(before,(opening,)).current.secured)

    def test_cached_result_type_and_identity_tampering_fail_cold_readmission(self):
        paid=source(PrayerId.AN_INVITATION,('lock',))
        before=FaithFastenerState('lock','near','gm:lock',FaithFastenerKind.KNOT,True)
        result=FaithFastenerOpening(paid,before)
        forged=deepcopy(result)
        object.__setattr__(forged,'after',before)
        with self.assertRaises(TypeError):FaithFastenerHistory(before,(forged,))
        for changes in (dict(secured=1),dict(kind='lock'),dict(magical_ward_ids=['spell'])):
            with self.assertRaises(TypeError):replace(before,**changes)
        with self.assertRaises(ValueError):replace(before,magical_ward_ids=('spell','spell'))

    def test_fastener_history_rejects_aliased_invocations_and_reverse_round_order(self):
        paid=source(PrayerId.AN_INVITATION,('lock',))
        before=FaithFastenerState('lock','near','gm:lock',FaithFastenerKind.LOCK,True)
        first=FaithFastenerOpening(paid,before)
        original=paid.payment.source_request
        renamed=replace(original,id='prayer:second',activation=replace(original.activation,
            activation_action_id='prayer:second'))
        payment=execute_faith_prayer(renamed)
        aliased=FaithFastenerOpening(PaidPrayerEffectSource(payment,payment.observance,
            paid.activation_battlefield),first.after)
        with self.assertRaises(ValueError):FaithFastenerHistory(before,(first,aliased))
        # Rebuild the complete actual clock, activation and position source;
        # changing only a cached activation round is already rejected earlier.
        turn=replace(original.turn_start,state=replace(original.turn_start.state,round_number=2))
        later=replace(renamed,round_state=replace(renamed.round_state,round_number=2),turn_start=turn,
            activation=replace(renamed.activation,instance_id='later',activation_round=2))
        payment=execute_faith_prayer(later)
        battlefield=replace(paid.activation_battlefield,
            spatial=replace(paid.activation_battlefield.spatial,round_number=2))
        later=FaithFastenerOpening(PaidPrayerEffectSource(payment,payment.observance,battlefield),before)
        earlier=FaithFastenerOpening(paid,later.after)
        with self.assertRaises(ValueError):FaithFastenerHistory(before,(later,earlier))

    def test_paid_source_does_not_accept_equal_looking_mutable_or_boolean_spatial_sources(self):
        paid=source(PrayerId.AN_INVITATION,('lock',))
        for field,value in (('round_number',True),('free_move_used_entity_ids',[])):
            forged=deepcopy(paid)
            object.__setattr__(forged.activation_battlefield.spatial,field,value)
            with self.subTest(field=field),self.assertRaises(TypeError):replace(forged)
        forged=deepcopy(paid)
        object.__setattr__(forged.activation_battlefield.spatial.graph,'connections',[])
        with self.assertRaises(TypeError):replace(forged)

    def test_truth_finding_reports_actual_nearby_deception_without_revealing_truth(self):
        paid=source(PrayerId.TRUTH_WILL_OUT,('pc',))
        facts=tuple(FaithDeceptionFact('lie:'+kind.value,'gm:deception',kind,True,('pc',))
            for kind in FaithDeceptionKind)
        distant=FaithDeceptionFact('distant','gm:elsewhere',FaithDeceptionKind.SPEECH,True,('npc',))
        honest=FaithDeceptionFact('honest','gm:honest',FaithDeceptionKind.WRITING,False,('pc',))
        result=FaithTruthFinding(paid,(*facts,distant,honest))
        self.assertEqual(result.detected_ids,tuple(fact.id for fact in facts))
        self.assertFalse(hasattr(result,'true_answer'))
        self.assertEqual(FaithTruthFinding(paid,()).detected_ids,())
        self.assertEqual(result.source.payment.round_state,paid.payment.round_state)

    def test_truth_finding_cannot_borrow_unknown_participants_or_duplicate_facts(self):
        paid=source(PrayerId.TRUTH_WILL_OUT,('pc',))
        fact=FaithDeceptionFact('illusion','gm:illusion',FaithDeceptionKind.ILLUSION,True,('pc',))
        with self.assertRaises(ValueError):FaithTruthFinding(paid,(fact,fact))
        with self.assertRaises(ValueError):FaithTruthFinding(paid,(replace(fact,nearby_actor_ids=('absent',)),))
        with self.assertRaises(ValueError):FaithTruthFinding(source(PrayerId.TRUTH_WILL_OUT,('npc',)),(fact,))
        with self.assertRaises(TypeError):FaithTruthFinding(paid,[fact])
