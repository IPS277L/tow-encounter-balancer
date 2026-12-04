"""A genuine paid protection retains retreat Conditions before contact loss."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import (
    patient_scene,paid_patient,finish_turn,start_attack,strike,commit,Constant,
)
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_pc_miracle_revival import settle
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_portal_give_ground_models import MorrPortalGiveGroundConditions
from towr.domain.pc_feigned_flight_models import execute_pc_feigned_flight
from towr.domain.pc_melee_result_models import PcMeleeStep,PcAttackProof,PcFateDecline,build_pc_melee_attack
from towr.domain.pc_oath_history_models import _broken_gains
from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
from towr.domain.talent_catalog import TalentId
from towr.engine.pc_melee_runner import _Decisions,complete_pc_melee_step
from towr.rules.attack_action_execution import _complete_attack_action
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.kernel import _resolve_kernel_attack_after_test
from towr.rules.protection_preparation import prepare_protection
from towr.rules.test_resolution import resolve_test


def missed_attack(state):
    """The real enemy Attack loses to its actual successful target Test."""
    from towr.domain.pc_demigryph_models import expected_pc_demigryph_intent
    prepared=expected_pc_demigryph_intent(state)
    if prepared is not None:state=commit(state,prepared)
    intent=build_pc_attack_weapon_intent(state)
    request,protection=build_pc_melee_attack(state,weapon_intent=intent)
    attack=request.kernel_request.attack
    result=_resolve_attack_after_tests(attack,
        resolve_test(attack.attacker_test,Constant(10),decisions=_Decisions()),
        resolve_test(attack.defender_test,Constant(1),decisions=_Decisions()))
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    kernel=_resolve_kernel_attack_after_test(request.kernel_request,result,PrefixDice(()),
        decisions=pc_attack_decisions(state,request,_Decisions()))
    pc=(request.target_id if request.target_id in state.source.pc_activation_order else
        request.actor_id if request.actor_id in state.source.pc_activation_order else None)
    test=attack.defender_test if pc==request.target_id else attack.attacker_test
    decline=(None if pc is None else PcFateDecline(pc,test.id,'test',
        state.source.participant(pc).fate_policy))
    from towr.domain.pc_mount_attack_models import pc_uses_mount_attack,build_pc_mounted_attack_intent
    mount_attack=(build_pc_mounted_attack_intent(state,request.actor_id,request.target_id)
        if pc_uses_mount_attack(state,request.actor_id) else None)
    proof=PcAttackProof(request,prepare_protection(protection),_complete_attack_action(request,kernel),
        decline,weapon_intent=intent,mount_attack=mount_attack)
    return commit(state,proof)


class FeignedFlightMorrNativeTests(TestCase):
    def test_actual_missed_attack_retreat_records_broken_without_a_fictitious_price(self):
        source=patient_scene(enemy_count=1)
        patient=replace(source.party[1],talents=(paid_talent(TalentId.FEIGNED_FLIGHT),))
        enemy=replace(npc(),talents=(paid_talent(TalentId.FRIGHTENING),)).participant('minion1')
        source=replace(source,party=(source.party[0],patient),enemies=(enemy,))
        paid=paid_patient(source)
        before=start_attack(finish_turn(paid))
        before=settle(strike(before,attacker_value=10,test_decisions=_Decisions()))
        before=settle(missed_attack(start_attack(finish_turn(before))))
        proof=execute_pc_feigned_flight(before,PrefixDice(()),retreat=True)
        self.assertIsNotNone(proof,'the actual MISS must finish its mandatory consequences first')
        step=complete_pc_melee_step(before,proof)
        self.assertIsNotNone(proof.ground)
        self.assertTrue(proof.after_give_ground_results)
        body=step.state.participant('patient').injury
        self.assertTrue(body.conditions.has(Condition.BROKEN))
        self.assertEqual(body.wounds,before.participant('patient').injury.wounds)
        self.assertEqual(body.conditions.has(Condition.STAGGERED),
            before.participant('patient').injury.conditions.has(Condition.STAGGERED))
        ledger=step.state.morr_protections[0]
        receipt=next(row for row in ledger.entries if type(row) is MorrPortalGiveGroundConditions)
        self.assertEqual(receipt.proof,proof)
        self.assertEqual(ledger.state,body)
        self.assertFalse(ledger.current_contact.active)
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.faith_morr_death_models import append_morr_mortality
        foreign=protection(receipt.previous_state,battle_id=before.source.id,target_id='patient')
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(foreign,receipt)
        gains=tuple(_broken_gains(proof))
        self.assertEqual(len(gains),1)
        self.assertEqual(gains[0][0],'patient')
        self.assertFalse(gains[0][1].has(Condition.BROKEN))
        self.assertTrue(gains[0][2].has(Condition.BROKEN))
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(step.state,proof)

