"""Actual protected patient Wounds and paid medical work in one native history."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import (
    paid_patient,incoming_attack,strike,start_attack,finish_turn,commit,Constant,
)
from tests.integration.test_pc_morr_recover import description,next_patient_turn
from tests.integration.test_pc_miracle_revival import settle
from tests.support.talent_sources import paid_talent
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_medical_models import MorrWoundTreatment,MorrMedicalSuppression
from towr.domain.medical_preparation_models import MedicalPreparationFacts
from towr.domain.pc_medical_models import (
    build_medical_treatment,complete_medical_treatment,expected_medical_treatment_application,
    expected_medical_suppression,complete_medical_suppression,
    PcMedicalTreatmentProof,PcMedicalTreatmentApplicationProof,PcMedicalSuppressionProof,
)
from towr.domain.pc_medical_tactics import PcMedicalIntentProof,medical_actions,MedicalActionKind
from towr.domain.pc_melee_result_models import PcMeleeStep,PcFateDecline,pc_melee_action_id,pc_melee_action_declaration
from towr.domain.talent_catalog import TalentId
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.recover_resolution import apply_recover_wound_treatment
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import reserve_combat_action_slot


def doctor_patient_source():
    source=description();patient=source.participant('patient')
    patient=replace(patient,pc=replace(patient.pc,reason=3,recall=6,initiative=3,dexterity=5,
        medical=MedicalPreparationFacts(True,True,True),
        tools=(ToolItemSource('medical:kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None),)),
        talents=(paid_talent(TalentId.COMBAT_SURGEON),))
    return replace(source,party=tuple(patient if row.actor_id==patient.actor_id else row for row in source.party))


def prepared_self_treatment(source=None, *, end_round_one=False, first_wound=10):
    first=settle(incoming_attack(paid_patient(source or doctor_patient_source()),(first_wound,)))
    second=settle(strike(start_attack(finish_turn(first)),(8,8)))
    third=settle(strike(start_attack(finish_turn(second)),(1,1,1)))
    ended=finish_turn(third)
    return ended if end_round_one else next_patient_turn(ended)


def surgical_patient_with_nurse(*, surgery_attempts=(), medical_help=()):
    from tests.unit.test_talent_actor_source import npc
    from towr.domain.injury_models import WoundEntryId
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    from towr.domain.surgery_failure_resolution_models import SurgeryRiskPolicy
    from towr.domain.turn_models import CombatSide
    source=doctor_patient_source();patient=source.participant('patient')
    patient=replace(patient,pc=replace(patient.pc,medical=replace(patient.pc.medical,
        recovery_supports=(WoundEntryId.SEVERED_LEG,))))
    nurse=replace(npc(),reason=3,recall=6,initiative=3,dexterity=5,
        medical=MedicalPreparationFacts(True,True,True,(WoundEntryId.SEVERED_LEG,)),
        tools=(ToolItemSource('nurse:kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None),),
        talents=(paid_talent(TalentId.COMBAT_SURGEON),))
    decisions=tuple(MinionDefeatDecision(actor,target,NpcDefeatDisposition.KILLED,True)
        for doctor in ('surgeon','nurse') for foe in source.enemy_activation_order
        for actor,target in ((doctor,foe),(foe,doctor)))
    source=replace(source,party=tuple(patient if row.actor_id=='patient' else row for row in source.party),
        npc_allies=tuple(nurse.participant(actor,side=CombatSide.PLAYERS_AND_ALLIES) for actor in ('surgeon','nurse')),
        player_side_activation_order=('pc','surgeon','patient','nurse'),
        enemy_target_priority=('patient','pc','surgeon','nurse'),
        npc_defeat_decisions=decisions,max_rounds=3,surgery_risk=SurgeryRiskPolicy('gm:actual-risk',0,0,1),
        battlefield=replace(source.battlefield,surgery_attempts=surgery_attempts,medical_help=medical_help))
    state=paid_patient(source)
    state=settle(strike(start_attack(finish_turn(state)),attacker_value=10))
    state=settle(strike(start_attack(finish_turn(state)),attacker_value=10))
    state=settle(strike(start_attack(finish_turn(state)),attacker_value=10))
    for dice in ((10,),(8,9),(7,7,7)):
        state=settle(strike(start_attack(finish_turn(state)),dice))
    from tests.integration.test_pc_miracle_revival import advance,start
    state=advance(state)
    state=settle(strike(start_attack(state),attacker_value=10))
    state=start(finish_turn(state),'surgeon')
    state=reserve_clinical_choice(state,'surgeon',MedicalActionKind.TREATMENT,3)
    request=build_medical_treatment(state,'patient',3)
    state=commit(state,PcMedicalTreatmentProof(request,complete_medical_treatment(request)))
    state=commit(state,PcMedicalTreatmentApplicationProof(apply_recover_wound_treatment(
        expected_medical_treatment_application(state))))
    if expected_medical_suppression(state) is not None:
        raise AssertionError('treated Severed Leg has permanent restrictions, no temporary suppression')
    return start(finish_turn(state),'patient')


def reserve_clinical_choice(state,actor,kind,sequence):
    choice=next(choice for choice in medical_actions(state,actor)
        if choice.kind is kind and choice.target_id=='patient' and choice.wound_sequence==sequence)
    state=commit(state,PcMedicalIntentProof(actor,pc_melee_action_id(state,actor),choice))
    from towr.domain.pc_medical_equipment_models import expected_medical_preparation
    arrangement=expected_medical_preparation(state)
    if arrangement is not None:state=commit(state,arrangement)
    return commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
        pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))


class FaithMedicalNativeTests(TestCase):
    def test_surgical_death_stays_pending_through_unrelated_npc_treatment_and_suppression_then_contact_loss(self):
        from towr.domain.pc_medical_models import expected_medical_risk,PcMedicalRiskProof
        from towr.domain.faith_morr_surgery_models import MorrSurgeryRisk
        from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.surgery_failure_resolution_models import SurgeryFailureOutcome
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.rules.surgery_failure_resolution import resolve_surgery_failure
        from towr.rules.turn_resolution import start_combat_turn
        from towr.engine.pc_turn_completion import resolve_pc_turn_end
        from towr.domain.pc_medical_tactics import PcSurgeryAttempt
        from towr.engine.pc_action_preparation import prepare_pc_action
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        before=surgical_patient_with_nurse(surgery_attempts=(PcSurgeryAttempt('patient','patient',3,2,'gm:operate'),))
        self.assertEqual(tuple(w.table_total for w in before.participant('patient').injury.wounds),(10,17,21))
        # An allied surgeon actually treated W21 on their own preceding
        # Recover. The patient is now able to act and keeps both free hands.
        self.assertTrue(before.participant('patient').injury.wounds[2].treated)
        self.assertFalse(before.participant('patient').injury.conditions.has(Condition.DEFENCELESS))
        state=commit(before,prepare_pc_action(before))
        while not state.round_state.active_turn.action_slots:
            state=commit(state,prepare_pc_action(state))
        state=commit(state,resolve_reserved_pc_step(state,Constant(10),_Decisions()))
        risk=expected_medical_risk(state)
        self.assertIsNotNone(risk)
        interrupted=PcFaithGmConsciousnessProof(
            FaithConsciousnessFact('gm:premature-priest-unconscious','pc',False),
            state.source.battlefield.faith_context.gm_confirmation_id,len(state.history))
        with self.assertRaisesRegex(ValueError,'surgery risk must finish'):
            PcMeleeStep(state,interrupted)
        actual=resolve_surgery_failure(risk,SequenceRandom((1,)))
        self.assertIs(actual.outcome,SurgeryFailureOutcome.DEATH)
        state=commit(state,PcMedicalRiskProof(risk,actual))
        ledger=state.morr_protections[0]
        cause=next(row for row in ledger.pending_causes if type(row) is MorrSurgeryRisk)
        self.assertFalse(state.participant('patient').injury.dead)
        self.assertFalse(ledger.dead)
        self.assertTrue(ledger.current_contact.active)
        self.assertEqual(state.participant('patient').injury.wounds,before.participant('patient').injury.wounds)
        state=commit(state,resolve_pc_turn_end(state,Constant(1),_Decisions()))
        state=commit(state,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(state,'nurse')+':start',state.round_state,'nurse')))
        state=reserve_clinical_choice(state,'nurse',MedicalActionKind.TREATMENT,2)
        treatment=build_medical_treatment(state,'patient',2)
        self.assertIsNone(treatment.test)
        state=commit(state,PcMedicalTreatmentProof(treatment,complete_medical_treatment(treatment)))
        state=commit(state,PcMedicalTreatmentApplicationProof(apply_recover_wound_treatment(
            expected_medical_treatment_application(state))))
        suppression=expected_medical_suppression(state)
        self.assertEqual(suppression.surgeon_id,'nurse')
        recall=resolve_test(suppression.recall_test,Constant(1),decisions=_Decisions())
        state=commit(state,PcMedicalSuppressionProof(suppression,complete_medical_suppression(suppression,recall)))
        ledger=state.morr_protections[0]
        self.assertEqual(ledger.pending_causes,(cause,))
        self.assertFalse(ledger.dead)
        self.assertTrue(ledger.current_contact.active)
        self.assertEqual(ledger.state,state.participant('patient').injury)
        self.assertFalse(state.participant('patient').injury.wounds[1].healed)
        self.assertTrue(state.participant('patient').injury.wounds[2].treated)
        self.assertFalse(hasattr(state.enemy('nurse').state,'fate'))
        self.assertEqual(replace(state),state)
        # A concrete existing GM observation breaks the real maintained
        # contact; it does not invent an Attack, new Wound or surgery risk.
        fact=FaithConsciousnessFact('gm:actual-priest-unconscious','pc',False)
        ended=PcMeleeStep(state,PcFaithGmConsciousnessProof(fact,
            state.source.battlefield.faith_context.gm_confirmation_id,len(state.history))).state
        self.assertTrue(ended.morr_protections[0].dead)
        self.assertTrue(ended.participant('patient').injury.dead)
        self.assertEqual(ended.participant('patient').injury.wounds,state.participant('patient').injury.wounds)
        self.assertTrue(ended.morr_protections[0].current_contact.physically_broken)
        self.assertEqual(replace(ended),ended)

    def test_actual_self_treatment_then_suppression_keeps_morr_body_and_once_sources(self):
        before=prepared_self_treatment()
        patient=before.participant('patient')
        self.assertEqual(tuple(w.table_total for w in patient.injury.wounds),(10,16,3))
        self.assertTrue(patient.injury.conditions.has(Condition.CRITICALLY_INJURED))
        # Commit a legal medical choice, as the existing native medical API
        # permits. This test proves execution, not the advice's opportunity cost.
        choice=next(choice for choice in medical_actions(before,'patient')
            if choice.kind is MedicalActionKind.TREATMENT and choice.target_id=='patient' and choice.wound_sequence==2)
        intent=PcMedicalIntentProof('patient',pc_melee_action_id(before,'patient'),choice)
        self.assertIs(intent.choice.kind,MedicalActionKind.TREATMENT)
        self.assertEqual((intent.choice.target_id,intent.choice.wound_sequence),('patient',2))
        state=commit(before,intent)
        state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(state,'patient')+':reserve',state.round_state,'patient',
            pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
        request=build_medical_treatment(state,'patient',2)
        self.assertIsNone(request.test)
        state=commit(state,PcMedicalTreatmentProof(request,complete_medical_treatment(request)))
        application=expected_medical_treatment_application(state)
        state=commit(state,PcMedicalTreatmentApplicationProof(apply_recover_wound_treatment(application)))
        treatment=next(row for row in reversed(state.morr_protections[0].entries) if type(row) is MorrWoundTreatment)
        self.assertTrue(state.participant('patient').injury.wounds[1].treated)
        self.assertFalse(state.participant('patient').injury.wounds[1].healed)
        self.assertFalse(state.participant('patient').injury.conditions.has(Condition.CRITICALLY_INJURED))
        suppression=expected_medical_suppression(state)
        self.assertIsNotNone(suppression)
        result=resolve_test(suppression.recall_test,Constant(1),decisions=_Decisions())
        decline=PcFateDecline('patient',suppression.recall_test.id,'test',state.source.participant('patient').fate_policy)
        proof=PcMedicalSuppressionProof(suppression,complete_medical_suppression(suppression,result),decline)
        after=commit(state,proof)
        ledger=after.morr_protections[0]
        witness=next(row for row in reversed(ledger.entries) if type(row) is MorrMedicalSuppression)
        self.assertEqual(witness.previous_state,treatment.state)
        self.assertEqual(witness.state,after.participant('patient').injury)
        self.assertEqual(ledger.state,witness.state)
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)
        self.assertEqual(after.participant('patient').fate,before.participant('patient').fate)
        self.assertEqual(after.participant('patient').injury.wounds,state.participant('patient').injury.wounds)
        self.assertFalse(any(effect.wound_sequence==2 for effect in after.participant('patient').injury.active_wound_effects))
        self.assertEqual(replace(after),after)
        with self.assertRaises((TypeError,ValueError)):commit(after,proof)
        forged=copy(witness);object.__setattr__(forged,'state',witness.previous_state)
        with self.assertRaises((TypeError,ValueError)):replace(after,morr_protections=(replace(ledger,
            entries=tuple(forged if row is witness else row for row in ledger.entries)),))
