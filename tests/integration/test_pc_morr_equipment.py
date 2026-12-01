"""Real Prayer→draw→Attack→Wound/drop→paid pickup, without late fake frames."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import (
    equipped_terminal_scene,paid_patient,incoming_attack,start_attack,strike,finish_turn,commit,
)
from tests.integration.test_pc_morr_recover import description as patient_description
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import (
    PcFateDecline,PcWoundCompletionProof,PcHandDropProof,PcProfileWoundProof,PcRecoverProof,
    build_pc_wound_completion,build_pc_melee_recover,pc_melee_action_id,
    pc_melee_action_declaration,pc_melee_round_participants,
)
from towr.domain.pc_weapon_inventory import expected_pc_weapon_swap
from towr.domain.turn_models import (
    CombatRoundAdvanceRequest,CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant,CombatActionKind,
)
from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
from towr.domain.injury_models import ProfileStateChangeRequest
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn,reserve_combat_action_slot
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
from towr.rules.recover_resolution import execute_recover_action


def complete_actor_wound(state):
    actor=state.pending_actor_id
    request=build_pc_wound_completion(state)
    completed=complete_character_wound_lifecycle(request)
    return commit(state,PcWoundCompletionProof(completed,PcFateDecline(actor,state.pending_wound.request_id,
        'wound',state.source.participant(actor).fate_policy)))


def next_priest_turn(state):
    advanced=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r'+str(state.round_state.round_number)+':advance',state.round_state,
        pc_melee_round_participants(state))))
    return commit(advanced,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(advanced,'pc')+':start',advanced.round_state,'pc')))


def reserve(state):
    actor=state.round_state.active_turn.actor_id
    return commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
        pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))


def acknowledge_profile(state):
    if state.pending and type(state.pending[0]) is ProfileStateChangeRequest:
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        decision=pc_profile_wound_decision(state,latest_pc_kernel_attack(state)) if state.pending[0].defeated else None
        return commit(state,PcProfileWoundProof(state.pending[0],decision))
    return state


class PcMorrEquipmentTests(TestCase):
    def test_actual_priest_weapon_drop_and_pickup_cannot_resume_broken_contact(self):
        source=equipped_terminal_scene()
        context=replace(source.battlefield.faith_context,creatures=tuple(
            FaithCreatureFact(actor,actor==source.enemy_activation_order[0]) for actor in source.enemy_activation_order))
        source=replace(source,party=(source.party[0],patient_description().party[1]),max_rounds=3,
            enemy_target_priority=('pc','patient'),battlefield=replace(source.battlefield,faith_context=context))
        first=complete_actor_wound(incoming_attack(paid_patient(source),(2,)))
        second=complete_actor_wound(strike(start_attack(finish_turn(first)),(1,1)))
        third=complete_actor_wound(strike(start_attack(finish_turn(second)),(1,1,1)))
        priest=next_priest_turn(finish_turn(third))
        self.assertTrue(priest.morr_protections[0].current_contact.active)
        draw=expected_pc_weapon_swap(priest)
        self.assertIsNotNone(draw)
        priest=commit(priest,draw)
        broken=priest.morr_protections[0].current_contact.break_observation_id
        self.assertFalse(priest.morr_protections[0].current_contact.active)
        held=priest.participant('pc').weapon_inventory.active
        priest=strike(reserve(priest))
        from towr.domain.faith_favour_models import MORR_DAMAGE_RULE_ID
        modifiers=priest.history[-1].request.kernel_request.attack.impact_spec.damage_modifiers
        self.assertEqual(tuple(row.amount for row in modifiers if row.rule_id==MORR_DAMAGE_RULE_ID),(1,))
        priest=acknowledge_profile(priest)
        patient=acknowledge_profile(strike(start_attack(finish_turn(priest))))
        incoming=strike(start_attack(finish_turn(patient)),(2,2,2,2))
        wounded=complete_actor_wound(incoming)
        self.assertEqual(wounded.participant('pc').injury.wounds[-1].table_total,8)
        hand=PcWeaponHand(held.grip.value)
        dropped=commit(wounded,PcHandDropProof(wounded.pending[0],1 if hand is PcWeaponHand.LEFT else 10,hand))
        from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss,complete_briarroot_pc_pickup
        ground=expected_briarroot_weapon_loss(dropped)
        self.assertIsNotNone(ground)
        self.assertEqual(ground.weapon_id,held.id)
        dropped=commit(dropped,ground)
        inventory=dropped.participant('pc').weapon_inventory
        self.assertIs(inventory.item(held.id).location,WeaponItemLocation.DROPPED)
        self.assertEqual(inventory.item(held.id).kind,held.kind)
        # The remaining NPC still takes its actual turn before the next round.
        after=complete_actor_wound(strike(start_attack(finish_turn(dropped)),(2,1,1,1,1)))
        recovering=next_priest_turn(finish_turn(after))
        self.assertIs(pc_melee_action_declaration(recovering).kind,CombatActionKind.RECOVER)
        recovering=reserve(recovering)
        request=build_pc_melee_recover(recovering)
        self.assertEqual(request.choice.object_interaction.object_id,held.id)
        result=execute_recover_action(request,SequenceRandom(()))
        recovered=commit(recovering,PcRecoverProof(result,
            briarroot_weapon_pickup=complete_briarroot_pc_pickup(recovering,result)))
        unit=recovered.participant('pc').weapon_inventory.item(held.id)
        self.assertIs(unit.location,WeaponItemLocation.HELD)
        self.assertEqual((unit.id,unit.source_item_id,unit.kind,unit.reload,unit.charges),
            (held.id,held.source_item_id,held.kind,held.reload,held.charges))
        contact=recovered.morr_protections[0].current_contact
        self.assertEqual(contact.break_observation_id,broken)
        self.assertTrue(contact.physically_broken)
        self.assertFalse(contact.active)
        self.assertFalse(contact.latest.touching_confirmed)
        self.assertEqual(contact.latest.inventory,recovered.participant('pc').weapon_inventory)
        self.assertTrue(recovered.round_state.active_turn.action_slots[-1].executed)
        self.assertFalse(recovered.participant('patient').injury.dead)

    def test_priest_uses_newly_injured_hand_to_keep_real_existing_contact(self):
        from towr.domain.condition_models import Condition
        source=patient_description()
        source=replace(source,enemy_target_priority=('pc','patient'))
        first=complete_actor_wound(incoming_attack(paid_patient(source),(2,)))
        second=complete_actor_wound(strike(start_attack(finish_turn(first)),(6,6)))
        self.assertEqual(second.participant('pc').injury.wounds[-1].table_total,12)
        self.assertFalse(second.participant('pc').injury.conditions.has(Condition.CRITICALLY_INJURED))
        after=commit(second,PcHandDropProof(second.pending[0],1,PcWeaponHand.LEFT))
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(after.participant('pc').daily_wounds,second.participant('pc').daily_wounds)
        self.assertTrue(after.morr_protections[0].current_contact.active)
        self.assertEqual(after.round_state,second.round_state)
