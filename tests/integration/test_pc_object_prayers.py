"""Actual paid opening/knowledge for PC, allies and enemies; no invented truth."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_world_prayers import initial as world_initial,miss_turn
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_object_prayer_models import (
    FaithFastenerState,FaithFastenerKind,FaithFastenerOpening,
    FaithDeceptionFact,FaithDeceptionKind,FaithTruthFinding,
)
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_object_prayer_models import (
    PcObjectPrayerEffect,PcDeceptionObservationProof,pc_fastener_histories,pc_truth_findings,pc_current_deceptions,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep


def initial(prayer,*,role='pc'):
    template,actor=world_initial(prayer,role=role)
    base=template.source;world=base.battlefield.faith_context.world
    zone=template.battlefield.spatial.placement_for(actor).zone_id
    world=replace(world,
        fasteners=(FaithFastenerState('actual:lock',zone,'gm:lock',FaithFastenerKind.LOCK,True,('independent:ward',)),),
        deceptions=(FaithDeceptionFact('actual:lie','gm:lie',FaithDeceptionKind.SPEECH,True,(actor,)),))
    base=replace(base,battlefield=replace(base.battlefield,
        faith_context=replace(base.battlefield.faith_context,world=world)))
    before=prepare_pc_melee_state(base)
    return (miss_turn(before) if role=='enemy' else before),actor


def paid(before,actor,prayer):
    targets=('actual:lock',) if prayer is PrayerId.AN_INVITATION else (actor,)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,prayer,targets))
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    effect=(FaithFastenerOpening(source,pc_fastener_histories(before)[0].current)
        if prayer is PrayerId.AN_INVITATION else FaithTruthFinding(source,pc_current_deceptions(before)))
    proof=PcPrayerEffectProof(action,PcObjectPrayerEffect(effect))
    return PcMeleeStep(before,proof).state,proof


class PcObjectPrayerTests(TestCase):
    def test_both_prayers_use_actual_paid_slots_for_all_three_roles(self):
        for prayer in (PrayerId.AN_INVITATION,PrayerId.TRUTH_WILL_OUT):
            for role in ('pc','ally','enemy'):
                with self.subTest(prayer=prayer,role=role):
                    before,actor=initial(prayer,role=role)
                    party=before.party;enemies=before.enemies
                    after,proof=paid(before,actor,prayer)
                    self.assertTrue(after.round_state.active_turn.action_slots[-1].executed)
                    self.assertEqual(after.round_state.active_turn.actor_id,actor)
                    self.assertEqual(after.party,party);self.assertEqual(after.enemies,enemies)
                    if prayer is PrayerId.AN_INVITATION:
                        current=pc_fastener_histories(after)[0].current
                        self.assertFalse(current.secured)
                        self.assertEqual(current.magical_ward_ids,('independent:ward',))
                    else:
                        self.assertEqual(pc_truth_findings(after)[0].detected_ids,('actual:lie',))
                        self.assertFalse(hasattr(proof.effect.effect,'true_answer'))
                    with self.assertRaises(ValueError):PcMeleeStep(after,proof)

    def test_later_observation_does_not_rewrite_the_earlier_truth_finding(self):
        before,actor=initial(PrayerId.TRUTH_WILL_OUT)
        active,proof=paid(before,actor,PrayerId.TRUTH_WILL_OUT)
        old=pc_current_deceptions(active)[0]
        changed=PcDeceptionObservationProof('actual:gm-update',active,replace(old,deceptive=False))
        observed=PcMeleeStep(active,changed).state
        self.assertFalse(pc_current_deceptions(observed)[0].deceptive)
        self.assertEqual(pc_truth_findings(observed),(proof.effect.effect,))
        self.assertEqual(pc_truth_findings(observed)[0].detected_ids,('actual:lie',))
        self.assertEqual(observed.round_state,active.round_state)
        self.assertEqual(observed.party,active.party)
        with self.assertRaises(ValueError):PcMeleeStep(observed,changed)

    def test_actual_deception_may_arrive_after_scene_start_without_a_future_receipt(self):
        before,actor=initial(PrayerId.TRUTH_WILL_OUT)
        new=FaithDeceptionFact('actual:new-writing','gm:new-writing',FaithDeceptionKind.WRITING,True,(actor,))
        observed=PcMeleeStep(before,PcDeceptionObservationProof('actual:observed-writing',before,new)).state
        self.assertEqual(pc_truth_findings(observed),())
        revealed,_=paid(observed,actor,PrayerId.TRUTH_WILL_OUT)
        self.assertEqual(pc_truth_findings(revealed)[0].detected_ids,('actual:lie','actual:new-writing'))

    def test_complete_source_rejects_replaced_fastener_and_omitted_deception(self):
        before,actor=initial(PrayerId.AN_INVITATION)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.AN_INVITATION,('actual:lock',)))
        source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        forged=replace(pc_fastener_histories(before)[0].current,magical_ward_ids=())
        with self.assertRaises(ValueError):
            PcPrayerEffectProof(action,PcObjectPrayerEffect(FaithFastenerOpening(source,forged)))
        before,actor=initial(PrayerId.TRUTH_WILL_OUT)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.TRUTH_WILL_OUT,(actor,)))
        source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        with self.assertRaises(ValueError):PcPrayerEffectProof(action,PcObjectPrayerEffect(FaithTruthFinding(source,())))
