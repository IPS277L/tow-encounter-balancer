"""Canonical book-profile ACKs retain their real Wound and attacker source."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_book_npc_scenarios import book_pc_scenario
from tests.unit.test_faith_morr_shared_protection import grant
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrMortalityLedger,MorrProfileWound,append_morr_mortality
from towr.domain.faith_morr_profile_ack_models import MorrProfileAcknowledgement
from towr.domain.pc_melee_models import PcMeleeWeapon,PcTwoHandedGrip
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcAttackProof,PcFateDecline,PcProfileWoundProof,initial_pc_melee_state,
    pc_melee_action_id,pc_melee_action_declaration,build_pc_melee_attack,
)
from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.attack_action_execution import _complete_attack_action
from towr.rules.kernel import _resolve_kernel_attack_after_test,profile_wound_request_for_kernel
from towr.rules.protection_preparation import prepare_protection
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


class Constant:
    def __init__(self,value):self.value=value
    def randint(self,low,high):
        if not low<=self.value<=high:raise ValueError('test value outside actual die')
        return self.value


def acknowledgement_case(*,wound_number=1,**profiles):
    """One real native Attack, stopped at its first actual profile ACK."""
    description=book_pc_scenario(**{'footpads':0,'townsfolk':0,'pc_count':1,'max_rounds':wound_number,**profiles})
    member=description.party[0]
    member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.GREATHAMMER,weapon_skill=6,strength=6),
        initial_weapon_hand=PcTwoHandedGrip.BOTH)
    description=replace(description,party=(member,))
    if wound_number>1:
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        result=run_pc_melee_scenario(description,Constant(1))
        step=next(step for step in result.steps if type(step.proof) is PcProfileWoundProof
            and step.proof.source.current_wounds==wound_number)
        return step.source,step.proof,latest_pc_kernel_attack(step.source)
    state=initial_pc_melee_state(description)
    actor=member.actor_id
    def commit(proof):
        nonlocal state
        state=PcMeleeStep(state,proof).state
    commit(start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',state.round_state,actor)))
    commit(reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,actor)+':reserve',
        state.round_state,actor,pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
    intent=build_pc_attack_weapon_intent(state)
    request,protection=build_pc_melee_attack(state,weapon_intent=intent)
    attack_source=request.kernel_request.attack
    attack=_resolve_attack_after_tests(attack_source,resolve_test(attack_source.attacker_test,Constant(1)),
        resolve_test(attack_source.defender_test,Constant(10)) if attack_source.defender_test is not None else None)
    resolution=_resolve_kernel_attack_after_test(request.kernel_request,attack,Constant(1))
    execution=_complete_attack_action(request,resolution)
    proof=PcAttackProof(request,prepare_protection(protection),execution,
        PcFateDecline(actor,attack_source.attacker_test.id,'test',member.fate_policy),weapon_intent=intent)
    commit(proof)
    change=state.pending[0]
    from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
    ack=PcProfileWoundProof(change,pc_profile_wound_decision(state,proof) if change.defeated else None)
    return state,ack,proof


def mortality_before_ack(state,attack):
    request=profile_wound_request_for_kernel(attack.request.kernel_request,attack.execution.resolution)
    paid=grant('profile:prayer',request.state,target=attack.request.target_id,battle=state.source.id)
    ledger=MorrMortalityLedger(attack.request.target_id,state.source.id,request.state,paid.prayer,paid.contact)
    from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
    result=attack.execution.resolution.profile_wound
    decision=pc_profile_wound_decision(state,attack) if result.state.defeated else None
    return append_morr_mortality(ledger,MorrProfileWound(attack.request.target_id,request,result,decision))


class MorrProfileAcknowledgementTests(TestCase):
    def test_every_existing_w1_condition_owner_uses_its_actual_shared_projection(self):
        cases=(({'officials':1},Condition.BROKEN),({'merchants':1},Condition.STAGGERED),
            ({'white_wolves':1},Condition.DRAINED),({'empire_knights':1},Condition.DRAINED),
            ({'shield_knights':1},Condition.DRAINED),({'wolf_knights':1},Condition.DRAINED),
            ({'big_uns':1},Condition.DRAINED),({'spear_big_uns':1},Condition.DRAINED),
            ({'unshielded_big_uns':1},Condition.DRAINED),({'bears':1},Condition.DRAINED),
            ({'crushing_bears':1},Condition.DRAINED),({'demigryphs':1},Condition.DRAINED),
            ({'white_wolf_claws':1},Condition.DRAINED),
            ({'centigors':1},Condition.PRONE),({'brewguards':1},Condition.DISTRACTED))
        for profiles,condition in cases:
            with self.subTest(profiles=profiles):
                state,proof,attack=acknowledgement_case(**profiles)
                receipt=MorrProfileAcknowledgement(state,proof)
                self.assertTrue(receipt.state.conditions.has(condition))
                self.assertEqual(receipt.state.wounds,1)
                self.assertEqual(receipt.state.wounds,receipt.previous_state.wounds)
                self.assertEqual(receipt.state.defeated,receipt.previous_state.defeated)
                self.assertEqual(receipt.state.defeat_cause,receipt.previous_state.defeat_cause)
                ledger=mortality_before_ack(state,attack)
                after=append_morr_mortality(ledger,receipt)
                self.assertEqual(after.state,receipt.state)
                self.assertEqual(after.pending_causes,ledger.pending_causes)
                self.assertFalse(after.dead)

    def test_great_stag_uses_its_actual_second_wound_band(self):
        state,proof,_=acknowledgement_case(great_stags=1,wound_number=2)
        receipt=MorrProfileAcknowledgement(state,proof)
        self.assertEqual((proof.source.previous_wounds,proof.source.current_wounds),(1,2))
        self.assertEqual(receipt.state.wounds,2)
        self.assertTrue(receipt.state.conditions.has(Condition.DRAINED))
        self.assertFalse(receipt.state.defeated)

    def test_brewguard_focus_retains_the_actual_attacker_wound_and_full_frame(self):
        state,proof,attack=acknowledgement_case(brewguards=1)
        receipt=MorrProfileAcknowledgement(state,proof)
        cause=receipt.distraction_source
        self.assertIs(receipt.source,state)
        self.assertEqual(cause.actor_id,attack.request.target_id)
        self.assertEqual(cause.focus_actor_id,attack.request.actor_id)
        self.assertEqual(cause.attack_id,attack.request.id)
        self.assertEqual(cause.profile_change,proof.source)

    def test_defeated_living_profile_ack_remains_excluded_from_the_round(self):
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_morr_combat_models import sync_morr_native_death
        state,proof,attack=acknowledgement_case(footpads=1)
        ledger=mortality_before_ack(state,attack)
        receipt=MorrProfileAcknowledgement(state,proof)
        ledger=append_morr_mortality(ledger,receipt)
        updates=_project_pc_step_updates(state,proof)
        updates['morr_protections']=(ledger,)
        target=attack.request.target_id
        self.assertTrue(ledger.state.defeated)
        self.assertFalse(ledger.dead)
        self.assertIn(target,updates['round_state'].excluded_turn_entity_ids)
        sync_morr_native_death(state,updates)
        self.assertIn(target,updates['round_state'].excluded_turn_entity_ids)
        self.assertEqual(updates['enemies'][0].state.injury,ledger.state)

    def test_ack_does_not_retarget_replay_or_mutate_the_actual_body(self):
        state,proof,attack=acknowledgement_case(brewguards=1)
        receipt=MorrProfileAcknowledgement(state,proof)
        ledger=mortality_before_ack(state,attack)
        after=append_morr_mortality(ledger,receipt)
        with self.assertRaises((TypeError,ValueError)):
            append_morr_mortality(after,receipt)
        with self.assertRaises((TypeError,ValueError)):
            MorrProfileAcknowledgement(state,replace(proof,source=replace(proof.source,previous_wounds=1)))
        changed=deepcopy(receipt)
        object.__setattr__(changed.state,'wounds',0)
        with self.assertRaises((TypeError,ValueError)):
            append_morr_mortality(ledger,changed)
        with self.assertRaises((TypeError,ValueError)):
            append_morr_mortality(replace(ledger,battle_id='other'),receipt)
