"""Actual compound starts and current-turn queries, without synthetic frames."""
from types import SimpleNamespace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,pc_melee_action_id
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcOngoingPrayerEffect,PcPrayerEffectProof
from towr.domain.pc_prayer_condition_models import pc_prayer_clock_events
from towr.domain.pc_rapid_reload_models import actor_moved_this_turn
from towr.domain.pc_turn_start_models import pc_turn_start_evidence
from towr.domain.turn_models import CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn


def leap(state):
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.STAGS_LEAP,('pc',)))
    effect=PcOngoingPrayerEffect(PaidPrayerEffectSource(action.prayer,action.prayer.observance,state.battlefield))
    return PcPrayerEffectProof(action,effect)


class PcTurnStartEvidenceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=prepare_pc_melee_state(description(PrayerId.STAGS_LEAP))
        cls.compound=leap(cls.before)
        cls.after=PcMeleeStep(cls.before,cls.compound).state

    def test_paid_native_compound_owns_exactly_one_actual_start(self):
        actual=self.compound.action.turn_start
        self.assertIsNotNone(actual)
        self.assertIs(pc_turn_start_evidence(self.compound),actual)
        self.assertIs(pc_turn_start_evidence(actual),actual)
        events=tuple(pc_prayer_clock_events(self.after))
        self.assertEqual(len(events),1)
        self.assertEqual(len(events[0][1]),1)
        self.assertEqual(events[0][1][0].result,actual)

    def test_stationary_turn_is_found_inside_the_real_native_compound(self):
        self.assertFalse(actor_moved_this_turn(self.after,'pc'))
        with self.assertRaises(ValueError):actor_moved_this_turn(self.after,'minion1')

    def test_prayer_inside_an_already_started_turn_is_not_another_start(self):
        actual=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(self.before,'pc')+':start',self.before.round_state,'pc'))
        started=PcMeleeStep(self.before,PcFaithCombatProof(self.before,actual)).state
        compound=leap(started)
        self.assertIsNone(compound.action.turn_start)
        self.assertIsNone(pc_turn_start_evidence(compound))
        after=PcMeleeStep(started,compound).state
        self.assertFalse(actor_moved_this_turn(after,'pc'))
        self.assertEqual(tuple(len(boundaries) for _,boundaries in pc_prayer_clock_events(after)),(1,0))

    def test_unrelated_metadata_cannot_supply_a_native_turn_start(self):
        actual=self.compound.action.turn_start
        self.assertIsNone(pc_turn_start_evidence(SimpleNamespace(turn_start=actual)))
        self.assertIsNone(pc_turn_start_evidence(self.compound.action))
