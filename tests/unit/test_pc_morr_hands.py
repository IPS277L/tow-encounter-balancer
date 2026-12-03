from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from towr.domain.pc_melee_result_models import prepare_pc_melee_state, pc_melee_action_id
from towr.domain.pc_morr_hand_models import prepare_pc_morr_hands, pc_morr_hand_intent
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer, execute_pc_morr_prayer
from towr.domain.turn_models import CombatTurnStartRequest
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import complete_pc_melee_step
from towr.rules.turn_resolution import start_combat_turn


def started():
    state = prepare_pc_melee_state(source(held=True))
    return complete_pc_melee_step(state, start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state, 'pc') + ':start', state.round_state, 'pc'))).state


class MorrHandPreparationTests(TestCase):
    def test_actual_stow_commits_patient_and_then_pays_contact_without_extra_action(self):
        before = started()
        original = before.participant('pc').weapon_inventory
        proof = prepare_pc_morr_hands(before, 'pc', 'minion1')
        self.assertIsNotNone(proof)
        after = complete_pc_melee_step(before, proof).state
        self.assertEqual(pc_morr_hand_intent(after, 'pc'), proof)
        self.assertFalse(after.round_state.active_turn.action_slots)
        self.assertEqual(before.participant('pc').weapon_inventory, original)
        self.assertTrue(all(item.location is WeaponItemLocation.CARRIED
            for item in after.participant('pc').weapon_inventory.items))
        self.assertIsNone(prepare_pc_morr_hands(after, 'pc', 'minion1'))
        with self.assertRaisesRegex(ValueError, 'prepared patient'):
            build_pc_morr_prayer(after, 'pc', 'pc')
        paid = execute_pc_morr_prayer(build_pc_morr_prayer(after, 'pc', 'minion1'))
        from towr.domain.pc_prayer_action_models import PcPrayerActionRequest
        from towr.domain.faith_catalog import PrayerId
        contact=replace(paid.prayer.source_request.morr_contact,target_id='pc')
        with self.assertRaisesRegex(ValueError,'prepared patient'):
            PcPrayerActionRequest(paid.source_request.id,after,'pc',PrayerId.STAY_MORRS_HAND,('pc',),
                morr_contact=contact)
        final = complete_pc_melee_step(after, paid).state
        self.assertEqual(len(final.round_state.active_turn.action_slots), 1)
        self.assertTrue(final.round_state.active_turn.action_slots[0].closed)
        self.assertTrue(final.morr_protections[0].current_contact.active)
        self.assertEqual(replace(final), final)

    def test_preparation_cannot_be_replayed_or_forge_its_equipment(self):
        before = started()
        proof = prepare_pc_morr_hands(before, 'pc', 'minion1')
        after = complete_pc_melee_step(before, proof).state
        with self.assertRaises(ValueError):
            complete_pc_melee_step(after, proof)
        forged = deepcopy(proof)
        object.__setattr__(forged.equipment, 'state', proof.equipment.previous)
        with self.assertRaises((ValueError, TypeError, AttributeError)):
            complete_pc_melee_step(before, forged)

    def test_a_real_unconscious_owner_cannot_free_equipment_for_a_prayer(self):
        state = prepare_pc_melee_state(source(held=True, conscious=False))
        with self.assertRaises(ValueError):
            prepare_pc_morr_hands(state, 'pc', 'minion1')
