"""Paid late Morr Prayer retains real native turn, contact and resources."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source,allied_source
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_morr_prayer_models import (
    build_pc_morr_prayer,execute_pc_morr_prayer,pc_morr_prayer_id,
)


def late_turn():
    """Retain genuine paid history, completed Wounds and a later empty turn."""
    from tests.integration.test_pc_morr_combat import (
        patient_scene,paid_patient,incoming_attack,complete_wound,strike,start_attack,
        finish_turn,commit,
    )
    from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_round_participants
    from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatTurnStartRequest
    from towr.rules.turn_resolution import advance_combat_round,start_combat_turn
    description=patient_scene()
    description=replace(description,party=tuple(replace(row,combat_equipment=())
        if row.actor_id=='pc' else row for row in description.party))
    state=complete_wound(incoming_attack(paid_patient(description)))
    state=complete_wound(strike(start_attack(finish_turn(state)),(1,1)))
    state=complete_wound(strike(start_attack(finish_turn(state)),(10,8,6)))
    state=finish_turn(state)
    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
    return commit(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,'pc')+':start',state.round_state,'pc')))


class PcMorrPrayerTests(TestCase):
    def test_paid_retarget_preserves_both_bodies_and_executes_the_old_unhealed_cause(self):
        from towr.domain.pc_melee_result_models import PcMeleeStep
        state=self.late
        old=state.morr_protections[0]
        self.assertEqual(old.target_id,'patient')
        self.assertFalse(old.dead)
        self.assertTrue(old.pending_causes)
        result=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','pc'))
        after=PcMeleeStep(state,result).state
        patient,priest=after.morr_protections
        self.assertTrue(patient.dead)
        self.assertTrue(patient.current_contacts[0].physically_broken)
        self.assertEqual(patient.state.wounds,old.state.wounds)
        self.assertEqual(after.participant('patient').daily_wounds,state.participant('patient').daily_wounds)
        self.assertTrue(priest.protected)
        self.assertFalse(priest.dead)
        self.assertEqual(priest.initial_state,state.participant('pc').injury)
        self.assertEqual(after.participant('pc').fate,state.participant('pc').fate)
        self.assertIn('patient',after.round_state.excluded_turn_entity_ids)
        self.assertEqual(replace(after.round_state,
            excluded_turn_entity_ids=result.prayer.round_state.excluded_turn_entity_ids),result.prayer.round_state)

    @classmethod
    def setUpClass(cls):
        cls.late=late_turn()

    def test_active_later_turn_uses_its_actual_historical_start_and_prayer_bank(self):
        state=self.late
        result=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','patient'))
        self.assertIsNone(result.turn_start)
        self.assertEqual(result.prayer.source_request.turn_start,state.history[-1])
        self.assertEqual(result.prayer.source_request.turn_start.state.round_number,2)
        self.assertEqual(len(result.prayer.source_request.previous_prayers),1)
        self.assertTrue(result.contact.active)
        self.assertEqual(result.actor_fate,state.participant('pc').fate)
        self.assertNotEqual(result.contact.activation.instance_id,
            result.prayer.source_request.previous_prayers[0].instance_id)

    def test_fate_second_action_uses_real_owner_spend_and_exact_current_slot(self):
        from tests.integration.test_pc_morr_combat import strike,commit
        from towr.domain.pc_melee_result_models import pc_melee_action_id,PcProfileWoundProof
        from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant
        from towr.domain.faith_prayer_action_models import faith_prayer_declaration
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.fate_models import FateSecondActionSpendRequest
        from towr.rules.fate_resolution import spend_fate_for_second_action
        from towr.rules.turn_resolution import reserve_combat_action_slot
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        from towr.domain.pc_melee_result_models import pc_melee_action_declaration
        state=self.late
        state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(state,'pc')+':reserve',state.round_state,'pc',
            pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
        state=strike(state)
        state=commit(state,PcProfileWoundProof(state.pending[0],
            pc_profile_wound_decision(state,latest_pc_kernel_attack(state))))
        slot_request=CombatActionSlotRequest(pc_morr_prayer_id(state,'pc')+':reserve',state.round_state,
            'pc',faith_prayer_declaration(PrayerId.STAY_MORRS_HAND),ActionSlotGrant.FATE)
        spend=spend_fate_for_second_action(FateSecondActionSpendRequest(
            'morr:actual-second-action',state.participant('pc').fate,slot_request))
        result=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','patient',second_action=spend))
        self.assertIsNone(result.turn_start)
        self.assertEqual(result.reservation,spend.slot_result)
        self.assertEqual(result.reservation.slot.index,2)
        self.assertTrue(result.prayer.slot.executed)
        self.assertEqual(result.actor_fate,spend.state)
        self.assertNotEqual(result.actor_fate,state.participant('pc').fate)
        self.assertTrue(result.contact.active)
        from towr.domain.pc_melee_result_models import PcMeleeStep
        native=PcMeleeStep(state,result).state
        self.assertEqual(native.round_state,result.prayer.round_state)
        self.assertEqual(native.participant('pc').fate,spend.state)
        self.assertEqual(len(native.morr_protections[0].current_contacts),2)
        with self.assertRaisesRegex(ValueError,'NPC Prayer cannot acquire or borrow PC Fate'):
            build_pc_morr_prayer(prepare_pc_melee_state(allied_source()),'ally','pc',second_action=spend)
        with self.assertRaisesRegex(ValueError,'actual first executed action'):
            build_pc_morr_prayer(prepare_pc_melee_state(source()),'pc','minion1',second_action=spend)
        with self.assertRaises((TypeError,ValueError)):
            execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','patient'))
        forged=deepcopy(spend)
        object.__setattr__(forged.source_request.slot_request,'id','another-slot')
        with self.assertRaisesRegex(ValueError,'rebase another slot'):
            execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','patient',second_action=forged))
    def test_standard_slot_starts_actual_next_actor_and_retains_full_source(self):
        state=prepare_pc_melee_state(source())
        request=build_pc_morr_prayer(state,'pc','minion1')
        result=execute_pc_morr_prayer(request)
        self.assertIs(request.source,state)
        self.assertEqual(result.turn_start.state.active_turn.actor_id,'pc')
        self.assertEqual(result.turn_start.state.round_number,state.round_state.round_number)
        self.assertEqual(result.prayer.source_request.turn_start,result.turn_start)
        self.assertTrue(result.prayer.slot.executed)
        self.assertEqual(result.reservation.slot.index,1)
        self.assertEqual(result.contact.initial.inventory,state.participant('pc').weapon_inventory)
        self.assertEqual(result.contact.initial.consciousness_source_id,'gm:awake')
        self.assertEqual(result.actor_injury,state.participant('pc').injury)
        self.assertEqual(result.actor_fate,state.participant('pc').fate)
        self.assertEqual(result.contact.activation.activation_action_id,result.id)
        self.assertTrue(result.contact.active)
        self.assertIsNone(state.round_state.active_turn)
        self.assertEqual(state.history,())

    def test_profile_and_champion_npc_have_real_action_but_no_fate(self):
        for champion in (False,True):
            with self.subTest(champion=champion):
                state=prepare_pc_melee_state(allied_source(champion=champion))
                result=execute_pc_morr_prayer(build_pc_morr_prayer(state,'ally','pc'))
                self.assertEqual(result.prayer.slot.execution.actor_id,'ally')
                self.assertTrue(result.contact.active)
                self.assertIsNone(result.actor_fate)
                with self.assertRaisesRegex(ValueError,'next actor and side priority'):
                    build_pc_morr_prayer(state,'pc','ally')

    def test_current_hands_consciousness_access_and_distance_are_not_improvised(self):
        for description in (source(held=True),source(conscious=False),source(rank=1)):
            with self.subTest(description=description),self.assertRaises((TypeError,ValueError)):
                state=prepare_pc_melee_state(description)
                execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','minion1'))
        with self.assertRaisesRegex(ValueError,'actual battlefield'):
            build_pc_morr_prayer(prepare_pc_melee_state(source(scene=False)),'pc','minion1')
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        description=source()
        description=replace(description,facts=replace(description.facts,all_opponents_close=False),
            battlefield=replace(description.battlefield,
            initial_range=RangedWeaponRange.SHORT))
        with self.assertRaises((TypeError,ValueError)):
            state=prepare_pc_melee_state(description)
            execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','minion1'))

    def test_result_and_nested_actual_inputs_are_canonical_and_strictly_typed(self):
        state=prepare_pc_melee_state(source())
        request=build_pc_morr_prayer(state,'pc','minion1')
        self.assertEqual(request.id,pc_morr_prayer_id(state,'pc'))
        with self.assertRaisesRegex(ValueError,'action/slot identity'):replace(request,id='alias')
        with self.assertRaises(ValueError):replace(request,target_id='absent')
        result=execute_pc_morr_prayer(request)
        with self.assertRaises(ValueError):replace(result,actor_fate=None)
        with self.assertRaises(ValueError):replace(result,actor_injury=replace(result.actor_injury,dead=True))
        with self.assertRaises(ValueError):replace(result,turn_start=None)
        forged=deepcopy(result)
        object.__setattr__(forged.contact.initial,'caster_conscious',1)
        with self.assertRaises(TypeError):replace(forged)

