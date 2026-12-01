"""Narrow existing-clock adapters; native admission owns physical incapacity."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_prayer_conditions import source,end,start,recover_end,round_advance
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_duration_models import (
    PrayerTurnDeadline,PrayerIncapacitatedTurnEndEvidence,advance_prayer_deadline,
)
from towr.domain.turn_models import CombatTurnEndRequest,CombatTurnEndResult


class PrayerClockBoundaryTests(TestCase):
    def test_present_but_excluded_target_uses_its_ghost_slot_without_a_real_turn(self):
        from towr.domain.faith_prayer_action_models import execute_faith_prayer,faith_prayer_declaration
        from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
        from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
        from tests.unit.test_faith_prayer_conditions import PARTICIPANTS
        template=source(PrayerId.DROWNED_MANS_FACE)
        origin=replace(template.payment.source_request.turn_start.state,active_turn=None,
            excluded_turn_entity_ids=('npc',))
        started=start_combat_turn(CombatTurnStartRequest('actual:excluded-target:pc',origin,'pc'))
        reserved=reserve_combat_action_slot(CombatActionSlotRequest('actual:excluded-target:reserve',started.state,'pc',
            faith_prayer_declaration(PrayerId.DROWNED_MANS_FACE),ActionSlotGrant.STANDARD))
        activation=replace(template.activation,activation_turn_id=started.request_id)
        paid=execute_faith_prayer(replace(template.payment.source_request,turn_start=started,
            round_state=reserved.state,activation=activation))
        actual=PaidPrayerEffectSource(paid,paid.observance,template.activation_battlefield)
        deadline=end(PrayerTurnDeadline(actual,'npc'))
        deadline=recover_end(deadline,'ally')
        self.assertTrue(deadline.expired)
        self.assertEqual(deadline.current_clock.completed_turn_entity_ids,('pc','ally'))
        self.assertIsNone(deadline.current_clock.active_turn)
        self.assertNotIn('npc',deadline.current_clock.completed_turn_entity_ids)

    def test_canonical_clock_never_fabricates_a_completed_and_excluded_ghost_turn(self):
        deadline=end(PrayerTurnDeadline(source(PrayerId.BLAZING_SUN),'pc'))
        with self.assertRaisesRegex(ValueError,'excluded participants cannot have completed turns'):
            replace(deadline.current_clock,excluded_turn_entity_ids=('pc',))

    def test_exact_empty_caster_turn_completion_has_no_fabricated_action_slot(self):
        deadline=end(PrayerTurnDeadline(source(PrayerId.BLAZING_SUN),'pc'))
        deadline=recover_end(deadline,'ally')
        deadline=recover_end(deadline,'npc')
        deadline=round_advance(deadline)
        deadline,_=start(deadline,'pc')
        clock=deadline.current_clock
        request=CombatTurnEndRequest('incapacitated:end',clock,'pc')
        after=replace(clock,active_turn=None,completed_turn_entity_ids=('pc',))
        result=CombatTurnEndResult(request.id,after,clock.active_turn,after.next_side,after.round_complete,
            ('RULE-COMBAT-001:rounds-sides-turns','RULE-FAITH-003:terminal-incapacity-turn'))
        evidence=PrayerIncapacitatedTurnEndEvidence('battle',request,result)
        deadline=advance_prayer_deadline(deadline,evidence)
        self.assertTrue(deadline.expired)
        self.assertEqual(result.completed_turn.action_slots,())
        with self.assertRaises(ValueError):replace(evidence,result=replace(result,applied_rule_ids=('fake',)))
        with self.assertRaises(ValueError):replace(evidence,result=replace(result,state=clock))
