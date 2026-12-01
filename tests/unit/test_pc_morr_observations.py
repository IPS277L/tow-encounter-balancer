"""Physical contact refresh with authentic preparation and a real paid Prayer.

Private replay tests keep the genuine initial physical view. Only the explicit
Faith prefix and mortality bank are advanced; no synthetic native frames or
fabricated paid results stand in for a later battle transition.
"""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_faith_models import fold_pc_faith_actors
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_morr_observation_models import observe_pc_morr_context,_observe_morr_contacts


def paid_context():
    physical=prepare_pc_melee_state(source())
    paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(physical,'pc','minion1'))
    return physical,paid,(paid,)


def consciousness(physical,history,value,label):
    return PcFaithGmConsciousnessProof(FaithConsciousnessFact(label,'pc',value),
        physical.source.battlefield.faith_context.gm_confirmation_id,len(history))


def judgement(physical,history,kind,label):
    return PcFaithGmJudgementProof(FaithObservanceEvent(label,'pc',physical.source.id,kind,
        label+':source',physical.source.battlefield.faith_context.gm_confirmation_id),len(history))


def refresh(physical,history,proof,bank):
    actors=fold_pc_faith_actors(physical.source,(*history,proof))
    return _observe_morr_contacts(physical,proof,actors,bank)


class PcMorrObservationTests(TestCase):
    def test_public_before_frame_matches_actual_native_paid_prayer_and_gm_step(self):
        physical,paid,_=paid_context()
        before=PcMeleeStep(physical,paid).state
        self.assertEqual(before.history,(paid,))
        self.assertEqual(before.morr_protections,(paid.protection,))
        asleep=consciousness(before,before.history,False,'gm:native:asleep')
        actors=fold_pc_faith_actors(before.source,(*before.history,asleep))
        observed=observe_pc_morr_context(before,asleep,actors)
        after=PcMeleeStep(before,asleep).state
        self.assertEqual(after.morr_protections,observed)
        self.assertEqual(after.faith_actors,actors)
        self.assertEqual(after.history,(paid,asleep))
        self.assertEqual(after.round_state,before.round_state)
        from towr.domain.condition_models import Condition
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(replace(after.participant('pc'),injury=before.participant('pc').injury),
            before.participant('pc'))
        self.assertEqual(after.enemies,before.enemies)
        self.assertFalse(after.morr_protections[0].current_contact.active)
        # A completed frame cannot be passed off as the preceding frame.
        with self.assertRaises(ValueError):observe_pc_morr_context(after,asleep,actors)

    def test_actual_native_breach_amends_release_chain_preserves_paid_slot(self):
        physical,paid,_=paid_context()
        current=PcMeleeStep(physical,paid).state
        breach=judgement(current,current.history,FaithObservanceKind.BREACH,'gm:native:breach')
        suspended=PcMeleeStep(current,breach).state
        self.assertFalse(suspended.morr_protections[0].current_contact.active)
        amends=judgement(suspended,suspended.history,FaithObservanceKind.AMENDS,'gm:native:amends')
        current=PcMeleeStep(suspended,amends).state
        self.assertTrue(current.morr_protections[0].current_contact.active)
        release=PcMorrReleaseProof('native:release','pc',paid.protection.contact.activation.instance_id,
            len(current.history))
        actors=fold_pc_faith_actors(current.source,(*current.history,release))
        observed=observe_pc_morr_context(current,release,actors)
        ended=PcMeleeStep(current,release).state
        self.assertEqual(ended.morr_protections,observed)
        self.assertFalse(ended.morr_protections[0].current_contact.latest.touching_confirmed)
        self.assertEqual(ended.round_state,paid.prayer.round_state)
        self.assertEqual(ended.party,physical.party)
        self.assertEqual(ended.history,(paid,breach,amends,release))

    def test_matching_release_uses_actual_physical_sources_without_slots_or_item_changes(self):
        physical,paid,history=paid_context()
        before=deepcopy(physical)
        proof=PcMorrReleaseProof('release','pc',paid.protection.contact.activation.instance_id,len(history))
        observed,=refresh(physical,history,proof,(paid.protection,))
        snapshot=observed.current_contact.latest
        self.assertFalse(observed.current_contact.active)
        self.assertFalse(snapshot.touching_confirmed)
        self.assertEqual(snapshot.observation_id,proof.id+':contact:'+paid.protection.contact.activation.instance_id+':1')
        self.assertEqual(snapshot.contact_source_id,proof.id)
        self.assertEqual(snapshot.battlefield,physical.battlefield)
        self.assertEqual(snapshot.inventory,physical.participant('pc').weapon_inventory)
        self.assertEqual(snapshot.tools,physical.participant('pc').tool_inventory)
        self.assertEqual(snapshot.consciousness_source_id,'gm:awake')
        self.assertEqual(physical,before)
        self.assertEqual(paid.prayer.round_state.active_turn.action_slots,(paid.prayer.slot,))
        self.assertEqual(observed.prayer,paid.prayer)

    def test_unconscious_then_conscious_does_not_repair_the_same_invocation(self):
        physical,paid,history=paid_context()
        asleep=consciousness(physical,history,False,'gm:lost-consciousness')
        broken,=refresh(physical,history,asleep,(paid.protection,))
        self.assertFalse(broken.current_contact.active)
        self.assertTrue(broken.current_contact.physically_broken)
        self.assertEqual(broken.current_contact.latest.consciousness_source_id,asleep.fact.id)
        history=(*history,asleep)
        awake=consciousness(physical,history,True,'gm:regained-consciousness')
        still_broken,=refresh(physical,history,awake,(broken,))
        self.assertTrue(still_broken.current_contact.latest.caster_conscious)
        self.assertEqual(still_broken.current_contact.latest.consciousness_source_id,awake.fact.id)
        self.assertTrue(still_broken.current_contact.physically_broken)
        self.assertFalse(still_broken.current_contact.active)

    def test_breach_and_amends_preserve_physical_contact_and_restore_only_lawful_benefit(self):
        physical,paid,history=paid_context()
        breach=judgement(physical,history,FaithObservanceKind.BREACH,'gm:breach')
        suspended,=refresh(physical,history,breach,(paid.protection,))
        self.assertFalse(suspended.current_contact.active)
        self.assertFalse(suspended.current_contact.physically_broken)
        self.assertTrue(suspended.current_contact.latest.touching_confirmed)
        history=(*history,breach)
        amends=judgement(physical,history,FaithObservanceKind.AMENDS,'gm:amends')
        restored,=refresh(physical,history,amends,(suspended,))
        self.assertTrue(restored.current_contact.active)
        self.assertEqual(restored.current_contact.latest.observance,
            fold_pc_faith_actors(physical.source,(*history,amends))[0].observance)
        self.assertEqual(restored.current_contact.latest.observance.miracles.access.miracles_spent,
            paid.prayer.observance.miracles.access.miracles_spent)

    def test_release_matches_its_instance_and_cannot_borrow_another_caster(self):
        physical,paid,history=paid_context()
        other=PcMorrReleaseProof('other:release','pc','other:instance',len(history))
        unchanged,=refresh(physical,history,other,(paid.protection,))
        self.assertTrue(unchanged.current_contact.active)
        self.assertTrue(unchanged.current_contact.latest.touching_confirmed)
        wrong=replace(other,id='wrong:caster',actor_id='minion1',instance_id=paid.protection.contact.activation.instance_id)
        with self.assertRaises(ValueError):refresh(physical,history,wrong,(paid.protection,))

    def test_duplicate_body_ledgers_and_untyped_physical_evidence_stay_closed(self):
        physical,paid,history=paid_context()
        proof=consciousness(physical,history,True,'gm:still-awake')
        actors=fold_pc_faith_actors(physical.source,(*history,proof))
        with self.assertRaisesRegex(ValueError,'one actual body ledger'):
            _observe_morr_contacts(physical,proof,actors,(paid.protection,paid.protection))
        with self.assertRaises(TypeError):_observe_morr_contacts(object(),proof,actors,(paid.protection,))
        with self.assertRaises(TypeError):_observe_morr_contacts(physical,'movement',actors,(paid.protection,))
        with self.assertRaises(TypeError):_observe_morr_contacts(physical,proof,list(actors),(paid.protection,))
        with self.assertRaises(TypeError):_observe_morr_contacts(physical,proof,actors,[paid.protection])

    def test_public_after_bank_must_be_exactly_the_actual_extended_faith_fold(self):
        physical=prepare_pc_melee_state(source())
        proof=consciousness(physical,physical.history,False,'gm:asleep')
        # Reusing the preceding bank discards a real GM observation.
        with self.assertRaisesRegex(ValueError,'subsequent native Faith fold'):
            observe_pc_morr_context(physical,proof,physical.faith_actors)
        with self.assertRaises(TypeError):observe_pc_morr_context(physical,'raw movement',physical.faith_actors)
