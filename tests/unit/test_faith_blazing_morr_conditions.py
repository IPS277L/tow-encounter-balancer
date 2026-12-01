"""Physical expiry can clear its cause without reversing confirmed death."""
from unittest import TestCase

from tests.unit.test_faith_morr_death import protection,fixed_wound,released
from tests.unit.test_faith_timed_conditions import applied_sun,sun_expiry
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import append_morr_mortality,MorrFixedCharacterWound
from towr.domain.faith_morr_prayer_conditions_models import MorrBlazingApplication,MorrBlazingExpiry


class MorrBlazingConditionTests(TestCase):
    def test_expiring_a_physical_flash_after_confirmed_death_does_not_heal_or_restore_life(self):
        application=applied_sun()
        ledger=protection(target_id='npc')
        ledger=append_morr_mortality(ledger,MorrBlazingApplication(application,'npc',ledger.state))
        fatal=fixed_wound(25,ledger.state,target_id='npc')
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(fatal))
        dead=append_morr_mortality(ledger,released(ledger.current_contact))
        self.assertTrue(dead.dead)
        self.assertTrue(dead.state.dead)
        self.assertTrue(dead.state.conditions.has(Condition.BLINDED))
        receipt=MorrBlazingExpiry(application,sun_expiry(application).deadline,'npc',dead.state)
        expired=append_morr_mortality(dead,receipt)
        self.assertTrue(expired.dead)
        self.assertTrue(expired.state.dead)
        self.assertFalse(expired.state.conditions.has(Condition.BLINDED))
        self.assertEqual(expired.state.wounds,dead.state.wounds)
        self.assertEqual(expired.pending_causes,dead.pending_causes)
        self.assertEqual(expired.daily_wounds,dead.daily_wounds)
        self.assertEqual(expired.terminal_wounds,dead.terminal_wounds)
        self.assertEqual(expired.current_contacts,dead.current_contacts)
        with self.assertRaises(ValueError):append_morr_mortality(expired,receipt)
