"""K1 clock binding after another body's turn is excluded; no native death claim."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_battlefield_manoeuvre import charge,kernel,NoRoll
from towr.domain.action_execution_models import AttackActionExecutionRequest
from towr.domain.charge_models import charge_movement_clock_matches
from towr.domain.turn_models import CombatTurnParticipant,CombatSide
from towr.rules.charge_action_execution import execute_charge_movement


class ChargeContinuationClockTests(TestCase):
    def test_only_new_independent_exclusions_preserve_the_same_paid_charge(self):
        request=charge()
        clock=replace(request.round_state,participants=(*request.round_state.participants,
            CombatTurnParticipant('bystander',CombatSide.OPPOSITION)))
        phase=execute_charge_movement(replace(request,round_state=clock),NoRoll())
        after=replace(phase.round_state,excluded_turn_entity_ids=('bystander',))
        attack=AttackActionExecutionRequest('attack',after,'hero','enemy',1,kernel(),charge_movement=phase)
        self.assertIs(attack.charge_movement,phase)
        self.assertEqual(phase.round_state,clock)
        self.assertTrue(charge_movement_clock_matches(phase,after))
        # A previously excluded target is not thereby proved dead. Preserve
        # the existing authoritative K1 source, e.g. a living incapacitated NPC.
        target_phase=execute_charge_movement(replace(request,round_state=replace(clock,
            excluded_turn_entity_ids=('enemy',))),NoRoll())
        self.assertTrue(charge_movement_clock_matches(target_phase,target_phase.round_state))
        AttackActionExecutionRequest('existing-target',target_phase.round_state,'hero','enemy',1,
            kernel(),charge_movement=target_phase)
        for changed in (replace(after,active_turn=None),replace(after,excluded_turn_entity_ids=('enemy',))):
            with self.subTest(changed=changed):
                self.assertFalse(charge_movement_clock_matches(phase,changed))
                with self.assertRaises(ValueError):replace(attack,state=changed)
        already_excluded=execute_charge_movement(replace(request,round_state=after),NoRoll())
        self.assertFalse(charge_movement_clock_matches(already_excluded,clock))
        with self.assertRaises(ValueError):replace(attack,charge_movement=already_excluded,state=clock)

    def test_next_round_cannot_reuse_charge_after_a_previously_activated_bystander_falls(self):
        request = charge()
        clock = replace(request.round_state, participants=(*request.round_state.participants,
            CombatTurnParticipant('bystander', CombatSide.OPPOSITION)),
            completed_turn_entity_ids=('bystander',))
        phase = execute_charge_movement(replace(request, round_state=clock), NoRoll())
        later = replace(clock, round_number=clock.round_number + 1,
            completed_turn_entity_ids=(), excluded_turn_entity_ids=('bystander',))
        self.assertFalse(charge_movement_clock_matches(phase, later))
