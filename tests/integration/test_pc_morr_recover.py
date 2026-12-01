"""Native paid patient Recover after real Wounds10→13→3 under Morr contact."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import (
    equipped_terminal_scene,paid_patient,incoming_attack,complete_wound,
    strike,start_attack,finish_turn,commit,
)
from towr.domain.condition_models import Condition
from towr.domain.crushed_rib_test_models import CRUSHED_RIB_TEST_RULE_ID
from towr.domain.faith_morr_recover_models import MorrStandardRecover
from towr.domain.faith_morr_test_models import MorrTestConsumption
from towr.domain.injury_models import (
    ProfileStateChangeRequest,WoundConditionEffect,WoundRestrictionEffect,WoundRestriction,
)
from towr.domain.pc_melee_models import PcMeleeWeapon
from towr.domain.pc_melee_result_models import (
    PcAttackProof,PcRecoverProof,PcProfileWoundProof,pc_melee_action_id,
    pc_melee_action_declaration,pc_melee_round_participants,build_pc_melee_recover,
)
from towr.domain.test_models import TestQuality
from towr.domain.turn_models import (
    CombatRoundAdvanceRequest,CombatTurnStartRequest,CombatActionSlotRequest,CombatActionKind,ActionSlotGrant,
)
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn,reserve_combat_action_slot
from towr.rules.recover_resolution import execute_recover_action


def description():
    source=equipped_terminal_scene(overload=True)
    patient=source.participant('patient')
    patient=replace(patient,pc=replace(patient.pc,weapon=PcMeleeWeapon.UNARMED,brawn=4,tools=()),
        initial_weapon_hand=None,combat_equipment=(),shield=None)
    return replace(source,party=tuple(patient if member.actor_id=='patient' else member for member in source.party))


def next_patient_turn(ended):
    """The priest takes its actual zero-hand Attack before the patient's turn."""
    from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
    from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
        ended.source.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
    priest=strike(start_attack(advanced))
    if priest.pending and type(priest.pending[0]) is ProfileStateChangeRequest:
        decision=(pc_profile_wound_decision(priest,latest_pc_kernel_attack(priest))
            if priest.pending[0].defeated else None)
        priest=commit(priest,PcProfileWoundProof(priest.pending[0],decision))
    ended=finish_turn(priest)
    return commit(ended,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(ended,'patient')+':start',ended.round_state,'patient')))


class PcMorrRecoverTests(TestCase):
    def test_actual_patient_attack_pays_internal_injury_price_and_retains_contact(self):
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        source=description()
        first=complete_wound(incoming_attack(paid_patient(source),(2,)))
        second=complete_wound(strike(start_attack(finish_turn(first)),(7,7)))
        third=complete_wound(strike(start_attack(finish_turn(second)),(1,1,1)))
        patient=next_patient_turn(finish_turn(third))
        before=patient.participant('patient')
        self.assertEqual(tuple(wound.table_total for wound in before.injury.wounds),(2,14,3))
        self.assertFalse(before.injury.conditions.has(Condition.CRITICALLY_INJURED))
        declaration=pc_melee_action_declaration(patient)
        self.assertIs(declaration.kind,CombatActionKind.ATTACK)
        reserved=commit(patient,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(patient,'patient')+':reserve',patient.round_state,'patient',
            declaration,ActionSlotGrant.STANDARD)))
        after=strike(reserved)
        body=after.participant('patient')
        self.assertTrue(body.injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(body.injury.wounds,before.injury.wounds)
        self.assertEqual(body.daily_wounds,before.daily_wounds)
        ledger=after.morr_protections[0]
        self.assertEqual(ledger.state,body.injury)
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)
        receipt=next(entry for entry in reversed(ledger.entries) if type(entry) is MorrBodyUse)
        self.assertIs(receipt.kind,MorrBodyUseKind.ATTACK)
        self.assertEqual(receipt.used_hands,())
        self.assertEqual(receipt.previous_state,before.injury)
        self.assertTrue(after.round_state.active_turn.action_slots[-1].executed)

    def test_actual_automatic_patient_recover_preserves_morr_contact_and_pays_wound13_price(self):
        first=complete_wound(incoming_attack(paid_patient(description()),(10,)))
        first_body=first.participant('patient')
        self.assertEqual(tuple(wound.table_total for wound in first_body.injury.wounds),(10,))
        self.assertTrue(first_body.injury.conditions.has(Condition.DRAINED))
        self.assertTrue(any(type(effect) is WoundRestrictionEffect
            and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for effect in first_body.injury.active_wound_effects))
        second_pending=strike(start_attack(finish_turn(first)),(6,7))
        second_attack=second_pending.history[-1]
        self.assertIs(type(second_attack),PcAttackProof)
        protection_test=second_attack.request.kernel_request.attack.defender_test
        self.assertTrue(any(modifier.rule_id==CRUSHED_RIB_TEST_RULE_ID
            and modifier.quality is TestQuality.GRIM for modifier in protection_test.quality_modifiers))
        consumed=tuple(entry for entry in second_pending.morr_protections[0].entries
            if type(entry) is MorrTestConsumption)
        self.assertEqual(len(consumed),1)
        self.assertEqual(consumed[0].request,protection_test)
        self.assertFalse(any(type(effect) is WoundRestrictionEffect
            and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
            for effect in second_pending.participant('patient').injury.active_wound_effects))
        second=complete_wound(second_pending)
        third_pending=strike(start_attack(finish_turn(second)),(1,1,1))
        third_attack=third_pending.history[-1]
        self.assertFalse(any(modifier.rule_id==CRUSHED_RIB_TEST_RULE_ID
            for modifier in third_attack.request.kernel_request.attack.defender_test.quality_modifiers))
        third=complete_wound(third_pending)
        self.assertEqual(tuple(wound.table_total for wound in third.participant('patient').injury.wounds),(10,13,3))
        patient=next_patient_turn(finish_turn(third))
        before=patient.participant('patient')
        self.assertTrue(before.injury.conditions.has(Condition.PRONE))
        self.assertFalse(before.injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(patient.morr_protections[0].current_contact.active)
        declaration=pc_melee_action_declaration(patient)
        self.assertIs(declaration.kind,CombatActionKind.RECOVER,
            'the actual automatic tactic must choose Recover without a forced manual policy')
        action_id=pc_melee_action_id(patient,'patient')
        reserved=commit(patient,reserve_combat_action_slot(CombatActionSlotRequest(
            action_id+':reserve',patient.round_state,'patient',declaration,ActionSlotGrant.STANDARD)))
        request=build_pc_melee_recover(reserved)
        self.assertEqual(request.choice.prone_target.entity_id,'patient')
        self.assertIsNone(request.choice.object_interaction)
        actual=execute_recover_action(request,SequenceRandom(()))
        after=commit(reserved,PcRecoverProof(actual))
        body=after.participant('patient')
        self.assertFalse(body.injury.conditions.has(Condition.PRONE))
        self.assertTrue(body.injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(body.injury.conditions.has(Condition.DRAINED))
        critical=tuple(effect.wound_sequence for effect in body.injury.active_wound_effects
            if type(effect) is WoundConditionEffect and effect.condition is Condition.CRITICALLY_INJURED)
        self.assertEqual(critical,(2,))
        self.assertEqual(body.injury.wounds,before.injury.wounds)
        self.assertEqual(body.daily_wounds,before.daily_wounds)
        self.assertEqual(body.daily_wounds.wound_count,3)
        self.assertEqual(body.weapon_inventory,before.weapon_inventory)
        self.assertFalse(body.injury.dead)
        slots=after.round_state.active_turn.action_slots
        self.assertEqual(len(slots),1)
        self.assertTrue(slots[0].executed)
        self.assertEqual(slots[0].declaration.kind,CombatActionKind.RECOVER)
        protection=after.morr_protections[0]
        self.assertTrue(protection.current_contact.active)
        self.assertEqual(protection.state,body.injury)
        self.assertEqual(protection.daily_wounds,body.daily_wounds)
        self.assertEqual(protection.pending_causes,())
        self.assertEqual(sum(type(entry) is MorrTestConsumption for entry in protection.entries),1)
        paid=tuple(entry for entry in protection.entries if type(entry) is MorrStandardRecover)
        self.assertEqual(len(paid),1)
        self.assertEqual(paid[0].recover,actual)
        self.assertEqual(paid[0].used_hands,())
