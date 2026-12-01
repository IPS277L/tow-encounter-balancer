"""Real accepted Wounds own their mandatory Tests, choices, anatomy and drops."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import (
    patient_scene,equipped_terminal_scene,paid_patient,incoming_attack,complete_wound,
    strike,start_attack,finish_turn,commit,Constant,
)
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.faith_morr_wound_follow_up_models import MorrWoundEndurance,MorrWoundChoice,MorrBodyConsequence
from towr.domain.injury_models import WoundEnduranceFailure,WoundChoice,WoundConditionEffect,WoundEntryId
from towr.domain.pc_heavy_wound_models import PcBodyFactKind
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import PcEnduranceProof,PcBodyConsequenceProof,PcWoundChoiceProof
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.wound_effect_resolution import resolve_wound_endurance_test


def respond(state,value=10):
    proof=resolve_pending_pc_step(state,Constant(value),_Decisions())
    return commit(state,proof),proof


def two_wounds(total,source=None):
    state=complete_wound(incoming_attack(paid_patient(source),(1,)))
    return complete_wound(strike(start_attack(finish_turn(state)),(total//2,total-total//2)))


class PcMorrWoundFollowUpTests(TestCase):
    def test_failed_and_successful_endurance_preserve_only_the_actual_consequence(self):
        for total,condition in ((5,Condition.PRONE),(7,Condition.BLINDED)):
            state=complete_wound(incoming_attack(paid_patient(),(total,)))
            for roll in (1,10):
                with self.subTest(total=total,roll=roll):
                    after,proof=respond(state,roll)
                    self.assertIs(type(proof),PcEnduranceProof)
                    self.assertEqual(proof.test.succeeded,roll==1)
                    self.assertEqual(after.participant('patient').injury.conditions.has(condition),roll==10)
                    self.assertEqual(after.morr_protections[0].state,after.participant('patient').injury)
                    self.assertEqual(after.participant('patient').daily_wounds,state.participant('patient').daily_wounds)
                    self.assertEqual(after.round_state,state.round_state)
                    self.assertEqual(after.pending,())
                    self.assertIs(type(after.morr_protections[0].entries[-1]),MorrWoundEndurance)

    def test_accepted_smashed_hand_owns_drop_endurance_and_finger_side_without_extra_roll(self):
        state=two_wounds(12)
        dropped,_=respond(state,1)
        tested,test=respond(dropped,10)
        self.assertIs(type(test),PcEnduranceProof)
        after,finger=respond(tested,1)
        self.assertIs(type(finger),PcBodyConsequenceProof)
        self.assertIsNone(finger.die,'the already selected injured hand needs no second side roll')
        facts=tuple((fact.kind,fact.side,fact.wound_sequence) for fact in after.participant('patient').body_facts)
        self.assertIn((PcBodyFactKind.INJURED_HAND,PcWeaponHand.LEFT,2),facts)
        self.assertIn((PcBodyFactKind.LOST_FINGER,PcWeaponHand.LEFT,2),facts)
        self.assertEqual(after.pending,())
        self.assertEqual(after.participant('patient').injury.wounds,state.participant('patient').injury.wounds)
        self.assertFalse(after.participant('patient').injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(after.morr_protections[0].current_contact.active)

    def test_real_dropped_weapon_removes_only_its_carrying_cause(self):
        state=complete_wound(incoming_attack(paid_patient(equipped_terminal_scene(overload=True)),(8,)))
        before=state.participant('patient')
        self.assertTrue(before.injury.conditions.has(Condition.BURDENED))
        item=before.weapon_inventory.active
        after,_=respond(state,1)
        body=after.participant('patient')
        self.assertIs(body.weapon_inventory.item(item.id).location,WeaponItemLocation.DROPPED)
        self.assertFalse(body.injury.conditions.has(Condition.BURDENED))
        self.assertEqual(after.morr_protections[0].state,body.injury)
        self.assertEqual(body.daily_wounds,before.daily_wounds)
        self.assertEqual(tuple(row.id for row in body.weapon_inventory.items),tuple(row.id for row in before.weapon_inventory.items))

    def test_clutch_is_a_real_injured_body_interaction_and_pays_existing_wound14_price(self):
        state=complete_wound(incoming_attack(paid_patient(),(1,)))
        state=complete_wound(strike(start_attack(finish_turn(state)),(7,7)))
        state=complete_wound(strike(start_attack(finish_turn(state)),(6,6,6)))
        chosen,proof=respond(state)
        self.assertIs(type(proof),PcWoundChoiceProof)
        self.assertIs(proof.result.selected_choice,WoundChoice.DROP_AND_CLUTCH_STOMACH)
        self.assertIs(type(chosen.morr_protections[0].entries[-1]),MorrWoundChoice)
        self.assertFalse(any(type(effect) is WoundConditionEffect and effect.wound_sequence==2
            and effect.condition is Condition.CRITICALLY_INJURED
            for effect in chosen.participant('patient').injury.active_wound_effects))
        after,body_proof=respond(chosen)
        self.assertIs(type(body_proof),PcBodyConsequenceProof)
        self.assertTrue(after.participant('patient').injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(any(type(effect) is WoundConditionEffect and effect.wound_sequence==2
            and effect.condition is Condition.CRITICALLY_INJURED
            for effect in after.participant('patient').injury.active_wound_effects))
        self.assertTrue(any(fact.kind is PcBodyFactKind.CLUTCH_STOMACH for fact in after.participant('patient').body_facts))
        self.assertEqual(after.round_state,state.round_state)
        self.assertEqual(after.morr_protections[0].state,after.participant('patient').injury)
        self.assertEqual(after.pending,())

    def test_actual_unusable_arm_does_not_erase_the_accepted_wound(self):
        state=two_wounds(16)
        after,proof=respond(state,1)
        self.assertIs(type(proof),PcBodyConsequenceProof)
        self.assertTrue(any(fact.kind is PcBodyFactKind.UNUSABLE_ARM and fact.side is PcWeaponHand.LEFT
            for fact in after.participant('patient').body_facts))
        self.assertEqual(after.participant('patient').injury.wounds,state.participant('patient').injury.wounds)
        self.assertIs(type(after.morr_protections[0].entries[-1]),MorrBodyConsequence)

    def test_wrong_wound_request_and_repeated_receipt_cannot_borrow_the_mortality_prefix(self):
        state=complete_wound(incoming_attack(paid_patient(),(5,)))
        after,proof=respond(state,10)
        ledger=state.morr_protections[0]
        wrong=replace(proof.request,failure=WoundEnduranceFailure.DROP_RANDOM_HAND_ITEM)
        result=resolve_wound_endurance_test(wrong,ledger.state,proof.test)
        forged=MorrWoundEndurance('patient',ledger.state,wrong,proof.test_request,proof.test,result)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(ledger,forged)
        with self.assertRaises((ValueError,TypeError)):commit(after,proof)
        with self.assertRaises((ValueError,TypeError)):
            MorrWoundEndurance('patient',ledger.state,proof.request,proof.test_request,proof.test,
                replace(proof.result,succeeded=True))

    def test_terminal_loss_reconciles_existing_clutch_before_materializing_the_protected_body(self):
        state=two_wounds(18)
        chosen,_=respond(state)
        held,_=respond(chosen)
        pending=strike(start_attack(finish_turn(held)),(10,8,6))
        accepted=complete_wound(pending)
        self.assertEqual(tuple(row.table_total for row in accepted.participant('patient').injury.wounds),(1,18,24))
        clutches=tuple(fact.side for fact in accepted.participant('patient').body_facts
            if fact.kind is PcBodyFactKind.CLUTCH_STOMACH)
        self.assertEqual(clutches,(PcWeaponHand.RIGHT,))
        self.assertFalse(accepted.participant('patient').injury.dead)
        self.assertEqual(accepted.round_state.active_turn,pending.round_state.active_turn)
        self.assertEqual(accepted.morr_protections[0].state,accepted.participant('patient').injury)
        self.assertEqual(replace(accepted),accepted,'cold admission must reproduce the same atomic adjustment')

    def test_new_clutch_hand_drops_its_actual_weapon_at_the_real_terminal_wound_position(self):
        from towr.domain.faith_terminal_wound_models import MorrLimb
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.domain.pc_briarroot_weapon_models import briarroot_weapon_on_ground
        from towr.domain.faith_morr_wound_follow_up_models import MorrTerminalClutch
        source=equipped_terminal_scene()
        patient=source.party[1]
        patient=replace(patient,pc=replace(patient.pc,tools=()))
        context=source.battlefield.faith_context
        facts=tuple(replace(row,crushed_limbs=(MorrLimb.RIGHT_ARM,),severed_limbs=(MorrLimb.LEFT_LEG,),
            usable_hands=(WeaponGrip.LEFT,)) if row.entry_id is WoundEntryId.APPALLING_STRIKE else row
            for row in context.terminal_wounds)
        source=replace(source,party=(source.party[0],patient),
            battlefield=replace(source.battlefield,faith_context=replace(context,terminal_wounds=facts)))
        state=two_wounds(18,source)
        chosen,_=respond(state)
        held,_=respond(chosen)
        before=held.participant('patient')
        item=before.weapon_inventory.active
        self.assertIs(before.weapon_hand,PcWeaponHand.LEFT)
        accepted=complete_wound(strike(start_attack(finish_turn(held)),(10,8,6)))
        body=accepted.participant('patient')
        self.assertIs(body.weapon_inventory.item(item.id).location,WeaponItemLocation.DROPPED)
        self.assertIsNotNone(briarroot_weapon_on_ground(accepted,'patient',item.id))
        self.assertTrue(any(fact.kind is PcBodyFactKind.CLUTCH_STOMACH and fact.side is PcWeaponHand.LEFT
            for fact in body.body_facts))
        self.assertEqual(sum(type(row) is MorrTerminalClutch for row in accepted.morr_protections[0].entries),1)
        self.assertEqual(body.daily_wounds.wound_count,3)
        self.assertEqual(body.injury.wounds[-1].table_total,24)
