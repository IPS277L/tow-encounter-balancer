"""Actual C38 unconsciousness owns non-Opposing Protection and further harm."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import (
    patient_scene,paid_patient,incoming_attack,complete_wound,strike,start_attack,finish_turn,commit,Constant,
)
from towr.domain.attack_models import DamageProfile,AttackOutcome
from towr.domain.condition_models import Condition
from towr.domain.injury_models import WoundConditionEffect,WoundEnduranceTestRequest
from towr.domain.pc_give_ground_models import pc_give_ground_context
from towr.domain.pc_battlefield_movement_models import battlefield_path_available
from towr.domain.pc_terminal_body_models import terminal_body_conscious,terminal_body_allows_actions
from towr.domain.test_models import InlineProfile
from towr.domain.protection_models import UnopposedReason


def unconscious_source():
    source=patient_scene(enemy_count=4)
    context=source.battlefield.faith_context
    facts=tuple(replace(row,conscious=False,voluntary_actions_allowed=False,
        voluntary_movement_allowed=False) for row in context.terminal_wounds)
    fourth=source.enemies[-1]
    weak=replace(fourth.definition.attacks[0],test_profile=InlineProfile(1,2),damage=DamageProfile(0))
    definition=replace(fourth.definition,id=fourth.definition.id+':weak',attacks=(weak,))
    fourth=replace(fourth,definition=definition,state=replace(fourth.state,definition_id=definition.id))
    return replace(source,enemies=(*source.enemies[:-1],fourth),
        battlefield=replace(source.battlefield,faith_context=replace(context,terminal_wounds=facts)))


class PcMorrUnconsciousTests(TestCase):
    @classmethod
    def setUpClass(cls):
        first=complete_wound(incoming_attack(paid_patient(unconscious_source())))
        second=complete_wound(strike(start_attack(finish_turn(first)),(1,1)))
        cls.unconscious=complete_wound(strike(start_attack(finish_turn(second)),(10,8,6)))
        cls.reserved=start_attack(finish_turn(cls.unconscious))

    def test_actual_unconscious_body_cannot_act_or_move_but_is_still_alive(self):
        state=self.unconscious;body=state.participant('patient')
        self.assertFalse(body.injury.dead)
        self.assertFalse(terminal_body_conscious(body))
        self.assertFalse(terminal_body_allows_actions(body))
        self.assertTrue(body.injury.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(tuple(wound.table_total for wound in body.injury.wounds),(1,2,24))
        self.assertFalse(any(type(effect) is WoundConditionEffect and effect.condition is Condition.DEFENCELESS
            for effect in body.injury.active_wound_effects),'C38 owns the cause without a fabricated numbered effect')
        self.assertTrue(state.morr_protections[0].current_contact.active)
        self.assertFalse(pc_give_ground_context(state,'patient','minion4').can_leave)
        origin=state.battlefield.spatial.placement_for('patient').zone_id
        path=(state.battlefield.spatial.graph.adjacent_zone_ids(origin)[0],)
        self.assertFalse(battlefield_path_available(state,'patient',path))

    def test_hit_has_no_patient_test_or_fate_window_and_wounds_despite_low_damage(self):
        before=self.reserved
        actual=strike(before,(1,1,1,1))
        proof=actual.history[-1]
        self.assertIsNone(proof.request.kernel_request.attack.defender_test)
        self.assertIsNone(proof.execution.resolution.attack.defender_test)
        self.assertIsNone(proof.fate_decline)
        self.assertIsNone(proof.glorious)
        self.assertIn(UnopposedReason.DEFENCELESS,proof.protection.unopposed_reasons)
        self.assertFalse(proof.request.kernel_request.can_target_leave_zone)
        self.assertEqual(proof.request.kernel_request.attack.impact_spec.damage.base,0)
        self.assertGreater(proof.execution.resolution.attack.attacker_test.successes,0)
        self.assertLess(proof.execution.resolution.attack.attacker_test.successes,
            proof.request.kernel_request.attack.impact_spec.resilience.total)
        self.assertEqual(proof.execution.resolution.attack.outcome,AttackOutcome.HIT)
        self.assertIsNotNone(actual.pending_wound)
        accepted=complete_wound(actual)
        body=accepted.participant('patient')
        self.assertEqual(body.injury.wounds[-1].table_total,4)
        self.assertFalse(body.injury.dead)
        self.assertTrue(body.injury.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(body.fate,before.participant('patient').fate)
        self.assertEqual(body.daily_wounds.wound_count,4)
        self.assertIs(type(accepted.pending[0]),WoundEnduranceTestRequest)
        self.assertEqual(len(accepted.morr_protections[0].pending_causes),1)

    def test_unconscious_patient_still_takes_mandatory_endurance_and_its_actual_follow_up(self):
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_melee_result_models import PcEnduranceProof,PcHandDropProof
        from towr.domain.faith_morr_wound_follow_up_models import MorrWoundEndurance,MorrBodyConsequence
        wounded=complete_wound(strike(self.reserved,(1,1,1,1)))
        clock=wounded.round_state
        proof=resolve_pending_pc_step(wounded,Constant(10),_Decisions())
        self.assertIs(type(proof),PcEnduranceProof)
        self.assertFalse(proof.test.succeeded)
        tested=commit(wounded,proof)
        self.assertTrue(tested.participant('patient').injury.conditions.has(Condition.DEFENCELESS))
        dropped=resolve_pending_pc_step(tested,Constant(1),_Decisions())
        self.assertIs(type(dropped),PcHandDropProof)
        after=commit(tested,dropped)
        self.assertEqual(after.pending,())
        self.assertEqual(after.round_state,clock,'mandatory harm creates no patient action')
        self.assertEqual(after.participant('patient').daily_wounds,wounded.participant('patient').daily_wounds)
        self.assertEqual(after.participant('patient').injury.wounds,wounded.participant('patient').injury.wounds)
        self.assertEqual(tuple(type(row) for row in after.morr_protections[0].entries[-2:]),
            (MorrWoundEndurance,MorrBodyConsequence))
        self.assertEqual(len(after.morr_protections[0].pending_causes),1)
        self.assertFalse(after.participant('patient').injury.dead)

    def test_zero_successes_remain_miss_and_do_not_roll_a_wound(self):
        missed=strike(self.reserved,attacker_value=10)
        self.assertEqual(missed.history[-1].execution.resolution.attack.outcome,AttackOutcome.MISS)
        self.assertIsNone(missed.pending_wound)
        self.assertEqual(missed.participant('patient'),self.reserved.participant('patient'))
        self.assertTrue(missed.morr_protections[0].current_contact.active)

    def test_unconscious_patient_cannot_choose_a_voluntary_stomach_clutch(self):
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.injury_models import WoundChoice
        from towr.domain.pc_melee_result_models import PcWoundChoiceProof
        wounded=complete_wound(strike(self.reserved,(4,4,5,5)))
        self.assertEqual(wounded.participant('patient').injury.wounds[-1].table_total,18)
        proof=resolve_pending_pc_step(wounded,Constant(1),_Decisions())
        self.assertIs(type(proof),PcWoundChoiceProof)
        self.assertIs(proof.result.selected_choice,WoundChoice.BECOME_DEFENCELESS)
        after=commit(wounded,proof)
        self.assertEqual(after.pending,())
        self.assertEqual(after.participant('patient').body_facts,wounded.participant('patient').body_facts)
        self.assertEqual(after.round_state,wounded.round_state)
