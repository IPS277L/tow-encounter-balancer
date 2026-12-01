"""Paid Shallya healing clears only its proved mortality cause before release."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_healing_prayers import attempt
from tests.unit.test_faith_morr_death import protection,fatal_wound,fatal_critical,released
from towr.domain.condition_models import Condition
from towr.domain.faith_healing_prayer_models import ShallyaHealingHistory
from towr.domain.faith_morr_death_models import MorrCriticalTest,MorrCharacterWound,append_morr_mortality
from towr.domain.faith_morr_prayer_healing_models import MorrPrayerHealing
from towr.domain.injury_models import ProfileInjuryState,LastRitesMinionDestructionCause
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition


class ShallyaMorrHealingTests(TestCase):
    def test_paid_healing_of_actual_critical_source_precedes_release_and_preserves_daily_history(self):
        body=fatal_wound(22).state
        protected=append_morr_mortality(protection(body),MorrCriticalTest(fatal_critical(body)))
        self.assertTrue(protected.pending_causes)
        prayer=attempt(3,target='hero',body=protected.state)
        receipt=MorrPrayerHealing(prayer,ShallyaHealingHistory((prayer,)))
        healed=append_morr_mortality(protected,receipt)
        self.assertEqual(healed.pending_causes,())
        self.assertTrue(healed.state.wounds[0].healed)
        self.assertFalse(healed.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(healed.daily_wounds,protected.daily_wounds)
        ended=append_morr_mortality(healed,released(healed.current_contact))
        self.assertFalse(ended.dead)
        self.assertTrue(prayer.source.payment.slot.executed)
        self.assertTrue(ended.prayer.slot.executed)

    def test_healing_one_wound_preserves_an_independent_terminal_cause(self):
        body=fatal_wound(22).state
        protected=append_morr_mortality(protection(body),MorrCriticalTest(fatal_critical(body)))
        protected=append_morr_mortality(protected,MorrCharacterWound(fatal_wound(24,protected.state,'terminal')))
        prayer=attempt(3,target='hero',body=protected.state)
        healed=append_morr_mortality(protected,MorrPrayerHealing(prayer,ShallyaHealingHistory((prayer,))))
        self.assertEqual(len(healed.pending_causes),1)
        self.assertIs(type(healed.pending_causes[0]),MorrCharacterWound)
        self.assertTrue(append_morr_mortality(healed,released(healed.current_contact)).dead)

    def test_promise_of_future_healing_and_wrong_source_do_not_clear_actual_mortal_causes(self):
        body=fatal_wound(22).state
        protected=append_morr_mortality(protection(body),MorrCriticalTest(fatal_critical(body)))
        promise=attempt(2,target='hero',body=protected.state)
        with self.assertRaises(ValueError):MorrPrayerHealing(promise,ShallyaHealingHistory((promise,)))
        prayer=attempt(3,target='hero',body=protected.state)
        receipt=MorrPrayerHealing(prayer,ShallyaHealingHistory((prayer,)))
        with self.assertRaises(ValueError):append_morr_mortality(protection(),receipt)
        with self.assertRaises(ValueError):append_morr_mortality(protected,
            MorrPrayerHealing(replace(prayer,target_id='npc'),ShallyaHealingHistory((prayer,))))

    def test_last_rites_destruction_cannot_be_relabelled_as_a_living_initial_patient(self):
        initial=protection(ProfileInjuryState(0,1))
        destroyed=ProfileInjuryState(0,1,defeated=True,defeat_cause=LastRitesMinionDestructionCause('rites:actual'))
        nonlethal=MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KNOCKED_OUT,True)
        with self.assertRaisesRegex(ValueError,'already destroyed'):
            replace(initial,initial_state=destroyed,initial_profile_decision=nonlethal)
