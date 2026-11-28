"""Real K1 Prayer/Wound/Test/Recover receipts; full Faith admission is separate."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_death import protection,fatal_critical,potion_recover,released
from tests.unit.test_faith_morr_medical import treatment
from tests.unit.test_faith_morr_surgery import surgery_risk
from tests.unit.test_faith_morr_miscast import actual as catastrophic_miscast
from towr.domain.faith_morr_death_models import (
    MorrCharacterWound,MorrCriticalTest,MorrProfileWound,MorrPotionHealing,
)
from towr.domain.faith_morr_contact_models import observe_morr_contact
from towr.domain.faith_morr_medical_models import MorrWoundTreatment
from towr.domain.faith_morr_surgery_models import MorrSurgeryRisk
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind,observe_faith_event
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,ProfileInjuryState,ProfileWoundRequest,ProfileNpcType,
)
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleCompletionRequest,
)
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle,complete_character_wound_lifecycle


def wound(body,daily,values,label):
    """Book base1 plus actual untreated Wounds, with explicit d10 values."""
    source=CharacterWoundLifecycleRollRequest(label+':roll','hero',CharacterWoundRequest(label+':wound',body))
    rolled=roll_character_wound_lifecycle(source,SequenceRandom(values))
    return complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest(label+':complete',rolled,
        rolled.wound_result.state,daily,daily_registration_id=label+':registration'))


def wounded_start():
    first=wound(CharacterInjuryState(),DailyWoundState('day','hero'),(1,),'prior:first')
    second=wound(first.state,first.daily_wounds,(1,1),'prior:second')
    return second.state,second.daily_wounds


class MorrMortalityKernelTests(TestCase):
    def test_actual_body_destruction_ends_contact_and_kills_under_active_prayer(self):
        for policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION,
                TargetInjuryPolicy.MINION,TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
            with self.subTest(policy=policy):
                catastrophe=catastrophic_miscast(policy=policy)
                ledger=protection(catastrophe.previous_state,target_id=catastrophe.target_id)
                self.assertTrue(ledger.current_contact.active)
                ended=replace(ledger,entries=(catastrophe,))
                self.assertTrue(ended.dead)
                self.assertTrue(ended.body_destroyed)
                self.assertTrue(ended.reanimation_forbidden)
                self.assertEqual(ended.state,catastrophe.result.state)
                self.assertEqual(ended.pending_causes,(catastrophe,))
                self.assertIsNone(ended.daily_wounds) # no invented Wound roll
                self.assertFalse(ended.current_contact.active)
                self.assertTrue(ended.current_contact.physically_broken)
                self.assertEqual(ended.current_contact.latest.contact_source_id,catastrophe.source_id)
                self.assertFalse(ended.current_contact.latest.touching_confirmed)
                returned=observe_morr_contact(ended.current_contact,replace(
                    ended.current_contact.latest,observation_id='returned',touching_confirmed=True))
                still_dead=replace(ended,entries=(*ended.entries,returned))
                self.assertTrue(still_dead.dead)
                self.assertFalse(still_dead.current_contact.active)
                self.assertTrue(still_dead.body_destroyed)
                self.assertTrue(still_dead.reanimation_forbidden)

    def test_later_surgical_risk_preserves_its_actual_consumed_prefix(self):
        first=MorrSurgeryRisk(surgery_risk(target_id='ally',draw=3))
        ledger=protection(first.previous_state,battle_id=first.battle_id,target_id=first.target_id)
        protected=replace(ledger,entries=(first,))
        stale=MorrSurgeryRisk(surgery_risk(target_id='ally',draw=1,action_number=2,label='later:risk'))
        with self.assertRaisesRegex(ValueError,'consumed Surgery'):
            replace(protected,entries=(*protected.entries,stale))
        later=MorrSurgeryRisk(surgery_risk(target_id='ally',draw=1,action_number=2,label='later:risk',
            consumed=first.result.consumed_risk_ids))
        continued=replace(protected,entries=(*protected.entries,later))
        self.assertFalse(continued.dead)
        self.assertEqual(continued.disfigurements,(first.disfigurement,))
        self.assertEqual(continued.state,first.previous_state)

    def test_actual_failed_surgery_death_is_held_until_contact_ends(self):
        receipt=MorrSurgeryRisk(surgery_risk(target_id='ally'))
        ledger=protection(receipt.previous_state,battle_id=receipt.battle_id,target_id=receipt.target_id)
        protected=replace(ledger,entries=(receipt,))
        self.assertTrue(receipt.surgery.slot.executed)
        self.assertTrue(receipt.state.dead)
        self.assertFalse(protected.dead)
        self.assertEqual(protected.state.wounds,receipt.state.wounds)
        self.assertEqual(protected.pending_causes,(receipt,))
        ended=replace(protected,entries=(*protected.entries,released(protected.current_contact)))
        self.assertTrue(ended.dead)
        self.assertEqual(ended.state,receipt.state)
        with self.assertRaisesRegex(ValueError,'actual battle'):
            replace(protection(receipt.previous_state,target_id=receipt.target_id),entries=(receipt,))

    def test_actual_nonfatal_surgery_disfigurement_remains_after_release(self):
        receipt=MorrSurgeryRisk(surgery_risk(target_id='ally',draw=3))
        ledger=protection(receipt.previous_state,battle_id=receipt.battle_id,target_id=receipt.target_id)
        protected=replace(ledger,entries=(receipt,))
        self.assertFalse(protected.dead)
        self.assertEqual(protected.pending_causes,())
        self.assertEqual(protected.disfigurements,(receipt.disfigurement,))
        ended=replace(protected,entries=(*protected.entries,released(protected.current_contact)))
        self.assertFalse(ended.dead)
        self.assertEqual(ended.disfigurements,(receipt.disfigurement,))
        alias=MorrSurgeryRisk(replace(receipt.result,source_request=replace(
            receipt.result.source_request,id='renamed:risk')))
        with self.assertRaisesRegex(ValueError,'injury source'):
            replace(protected,entries=(*protected.entries,alias))

    def test_paid_ordinary_treatment_clears_critical_cause_without_full_healing(self):
        initial,daily=wounded_start()
        severe=wound(initial,daily,(8,7,7),'actual:rupture')
        ledger=protection(severe.state)
        protected=replace(ledger,entries=(MorrCriticalTest(fatal_critical(ledger.state)),))
        _,result=treatment(protected.state,target='hero',sequence=3)
        healing=MorrWoundTreatment(result)
        treated=replace(protected,entries=(*protected.entries,healing))
        self.assertTrue(healing.recover.slot.executed)
        self.assertTrue(treated.state.wounds[2].treated)
        self.assertFalse(treated.state.wounds[2].healed)
        self.assertFalse(treated.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(treated.pending_causes,())
        ended=replace(treated,entries=(*treated.entries,released(treated.current_contact)))
        self.assertFalse(ended.dead)
        self.assertEqual(ended.state.active_wound_effects,treated.state.active_wound_effects)
        with self.assertRaises(ValueError):
            replace(treated,entries=(*treated.entries,healing))

    def test_ordinary_treatment_does_not_cure_a_separate_mortal_wound(self):
        initial,daily=wounded_start()
        fatal=wound(initial,daily,(8,8,8),'actual:fatal')
        ledger=protection(initial)
        protected=replace(ledger,entries=(MorrCharacterWound(fatal),))
        _,result=treatment(protected.state,target='hero',sequence=3)
        treated=replace(protected,entries=(*protected.entries,MorrWoundTreatment(result)))
        self.assertTrue(treated.state.wounds[2].treated)
        self.assertFalse(treated.state.wounds[2].healed)
        self.assertEqual(len(treated.pending_causes),1)
        ended=replace(treated,entries=(*treated.entries,released(treated.current_contact)))
        self.assertTrue(ended.dead)

    def test_aggregated_amends_cannot_hide_earlier_loss_of_protection(self):
        initial,daily=wounded_start()
        ledger=protection(initial)
        fatal=wound(initial,daily,(8,8,8),'actual:fatal')
        protected=replace(ledger,entries=(MorrCharacterWound(fatal),))
        first=ledger.contact.initial
        breached=observe_faith_event(first.observance,FaithObservanceEvent(
            'breach','priest','battle',FaithObservanceKind.BREACH,'actual:breach'))
        amended=observe_faith_event(breached,FaithObservanceEvent(
            'amends','priest','battle',FaithObservanceKind.AMENDS,'actual:amends','gm:trial'))
        suspended=observe_morr_contact(ledger.contact,replace(first,
            observation_id='suspended',observance=breached))
        restored=observe_morr_contact(suspended,replace(first,
            observation_id='restored',observance=amended))
        batched=observe_morr_contact(ledger.contact,replace(first,
            observation_id='batched',observance=amended))
        for update in (restored,batched):
            with self.subTest(update=update.latest.observation_id):
                self.assertTrue(update.active)
                ended=replace(protected,entries=(*protected.entries,update))
                self.assertTrue(ended.dead)
                self.assertTrue(ended.state.dead)
                self.assertEqual(ended.state.wounds,protected.state.wounds)
                # Without a mortal cause the same suspension does not kill.
                self.assertFalse(replace(ledger,entries=(update,)).dead)

    def test_initial_mortality_source_cannot_discard_a_contact_history(self):
        ledger=protection()
        later=observe_morr_contact(ledger.contact,replace(ledger.contact.initial,observation_id='later'))
        with self.assertRaisesRegex(ValueError,'initial lawful contact'):
            replace(ledger,contact=later)

    def test_fatal_and_further_nonfatal_wounds_are_kept_before_actual_release(self):
        initial,daily=wounded_start()
        ledger=protection(initial)
        fatal=wound(initial,daily,(8,8,8),'actual:fatal')
        self.assertTrue(fatal.state.dead)
        protected=replace(ledger,entries=(MorrCharacterWound(fatal),))
        self.assertFalse(protected.state.dead)
        self.assertEqual(protected.state.wounds,fatal.state.wounds)
        self.assertEqual(protected.daily_wounds,fatal.daily_wounds)
        further=wound(protected.state,protected.daily_wounds,(6,6,5,5),'actual:later')
        continued=replace(protected,entries=(*protected.entries,MorrCharacterWound(further)))
        self.assertFalse(continued.dead)
        self.assertEqual(len(continued.state.wounds),4)
        self.assertEqual(continued.daily_wounds.wound_count,4)
        self.assertEqual(len(continued.pending_causes),1)
        ended=replace(continued,entries=(*continued.entries,released(continued.current_contact)))
        self.assertTrue(ended.dead)
        self.assertTrue(ended.state.dead)
        self.assertEqual(ended.state.wounds,continued.state.wounds)
        self.assertTrue(ended.prayer.slot.executed)
        self.assertIsNone(fatal.fate_burn)

    def test_real_paid_potion_healing_removes_critical_mortal_cause_before_release(self):
        initial,daily=wounded_start()
        severe=wound(initial,daily,(8,7,7),'actual:rupture')
        ledger=protection(severe.state)
        critical=fatal_critical(ledger.state)
        protected=replace(ledger,entries=(MorrCriticalTest(critical),))
        self.assertTrue(critical.state.dead)
        self.assertFalse(protected.dead)
        healing=MorrPotionHealing(potion_recover(protected.state,3))
        self.assertTrue(healing.recover.slot.executed)
        treated=replace(protected,entries=(*protected.entries,healing))
        self.assertTrue(treated.state.wounds[2].healed)
        self.assertFalse(treated.state.wounds[0].healed)
        self.assertEqual(treated.pending_causes,())
        ended=replace(treated,entries=(*treated.entries,released(treated.current_contact)))
        self.assertFalse(ended.dead)
        self.assertFalse(ended.state.dead)

    def test_healing_one_real_wound_does_not_remove_another_unhealed_mortal_cause(self):
        initial,daily=wounded_start()
        ledger=protection(initial)
        fatal=wound(initial,daily,(8,8,8),'actual:fatal')
        first=replace(ledger,entries=(MorrCharacterWound(fatal),))
        severe=wound(first.state,first.daily_wounds,(6,6,5,5),'actual:rupture')
        second=replace(first,entries=(*first.entries,MorrCharacterWound(severe)))
        critical=fatal_critical(second.state)
        third=replace(second,entries=(*second.entries,MorrCriticalTest(critical)))
        self.assertEqual(len(third.pending_causes),2)
        healed=replace(third,entries=(*third.entries,MorrPotionHealing(potion_recover(third.state,4))))
        self.assertEqual(len(healed.pending_causes),1)
        self.assertTrue(healed.state.wounds[3].healed)
        self.assertFalse(healed.state.wounds[2].healed)
        ended=replace(healed,entries=(*healed.entries,released(healed.current_contact)))
        self.assertTrue(ended.dead)

    def test_profile_defeat_is_preserved_without_inventing_death_from_a_threshold(self):
        initial=ProfileInjuryState(0,1)
        ledger=protection(initial)
        request=ProfileWoundRequest('actual:profile',ProfileNpcType.MINION,initial)
        result=resolve_profile_wound(request)
        decision=MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True)
        protected=replace(ledger,entries=(MorrProfileWound('hero',request,result,decision),))
        self.assertTrue(protected.state.defeated)
        self.assertFalse(protected.dead)
        ended=replace(protected,entries=(*protected.entries,released(protected.current_contact)))
        self.assertTrue(ended.dead)
        self.assertEqual(ended.state,protected.state)
        unconscious=MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KNOCKED_OUT,True)
        living=replace(ledger,entries=(MorrProfileWound('hero',request,result,unconscious),))
        self.assertTrue(living.state.defeated)
        self.assertFalse(living.dead)
        self.assertEqual(living.pending_causes,())
