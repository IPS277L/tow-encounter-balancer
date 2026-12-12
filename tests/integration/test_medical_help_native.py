"""A real Help slot, two separate medical Recall Tests and a protected patient."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_faith_medical_native import (
    doctor_patient_source, prepared_self_treatment, reserve_clinical_choice, surgical_patient_with_nurse,
)
from tests.integration.test_pc_miracle_revival import start
from tests.integration.test_pc_morr_combat import Constant, commit, finish_turn
from tests.support.magic_weapon_fixtures import native, request
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_medical_help_models import MedicalHelpTest, PcMedicalHelp, selected_medical_help
from towr.domain.pc_medical_models import (
    PcMedicalTreatmentApplicationProof, expected_medical_treatment_application, expected_medical_suppression,
)
from towr.domain.pc_medical_tactics import MedicalActionKind, PcSurgeryAttempt
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event, pc_melee_round_participants
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_action_preparation import prepare_pc_action
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_priority_reactions import resolve_pc_medical_continuation
from towr.rules.recover_resolution import apply_recover_wound_treatment
from towr.rules.turn_resolution import advance_combat_round


class MedicalHelpTests(TestCase):
    def test_paid_help_reaches_one_announced_npc_surgery_attempt(self):
        from towr.domain.pc_medical_advice import MedicalAdviceView
        from towr.domain.pc_medical_help_models import medical_help_test_id
        from towr.domain.pc_medical_models import PcMedicalSurgeryProof, expected_medical_risk, medical_test
        from towr.engine.pc_turn_completion import resolve_pc_turn_end

        surgery = PcSurgeryAttempt('nurse','patient',3,2,'gm:operate')
        help_source = PcMedicalHelp('patient','nurse','patient',3,2,Skill.ATHLETICS,
            MedicalHelpTest.SURGERY,'gm:hold-the-instruments')
        state = surgical_patient_with_nurse(surgery_attempts=(surgery,),medical_help=(help_source,))
        unmatched = replace(state.source,battlefield=replace(state.source.battlefield,
            medical_help=(replace(help_source,wound_sequence=2),)))
        self.assertIsNone(selected_medical_help(MedicalAdviceView(state,source=unmatched)))
        no_operation = replace(state.source,battlefield=replace(state.source.battlefield,surgery_attempts=()))
        self.assertIsNone(selected_medical_help(MedicalAdviceView(state,source=no_operation)))

        state = commit(state,prepare_pc_action(state))
        event = resolve_reserved_pc_step(state,Constant(1),_Decisions())
        help = pc_melee_proof_event(event)
        self.assertIs(type(help),PcHelpProof)
        self.assertIs(help.request.beneficiary_skill,Skill.DEXTERITY)
        self.assertGreater(help.execution.bonus.bonus_dice,0)
        state = commit(state,event)
        self.assertTrue(state.round_state.active_turn.action_slots[-1].executed)
        state = start(commit(state,resolve_pc_turn_end(state,Constant(1),_Decisions())),'nurse')
        while not state.round_state.active_turn.action_slots:
            state = commit(state,prepare_pc_action(state))
        event = resolve_reserved_pc_step(state,Constant(1),_Decisions())
        operation = pc_melee_proof_event(event)
        self.assertIs(type(operation),PcMedicalSurgeryProof)
        self.assertEqual(operation.request.dexterity_test.id,help.request.beneficiary_test_id)
        self.assertEqual(tuple(mod.amount for mod in operation.request.dexterity_test.dice_modifiers
            if mod.rule_id == HELP_BONUS_RULE_ID), (help.execution.bonus.bonus_dice,))
        self.assertIsNone(operation.decline)
        self.assertEqual(operation.result.progress.exacting.accumulated_successes,
            operation.result.exacting.test_result.effective_successes)
        state = commit(state,event)
        self.assertTrue(state.round_state.active_turn.action_slots[-1].executed)
        self.assertIsNone(expected_medical_risk(state))
        self.assertFalse(state.participant('patient').injury.wounds[2].healed)
        later = MedicalAdviceView(state,round_state=replace(state.round_state,round_number=3,active_turn=None))
        follow_up = medical_help_test_id(later,'nurse','patient',3,MedicalHelpTest.SURGERY)
        later_test = medical_test(later,'nurse',follow_up,Skill.DEXTERITY,target='patient',assisted=True)
        self.assertNotEqual(later_test.id,help.request.beneficiary_test_id)
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in later_test.dice_modifiers))

    def test_paid_help_reaches_only_the_declared_medical_roll(self):
        for purpose in (MedicalHelpTest.TREATMENT, MedicalHelpTest.SUPPRESSION):
            with self.subTest(purpose=purpose):
                source = doctor_patient_source()
                helper, patient = source.party
                if purpose is MedicalHelpTest.TREATMENT:
                    facts = replace(patient.pc.medical,anatomy_lore=False,makeshift_modifier=-1)
                    patient = replace(patient,pc=replace(patient.pc,medical=facts),talents=())
                announcement = PcMedicalHelp(helper.actor_id,patient.actor_id,patient.actor_id,2,2,
                    Skill.ATHLETICS,purpose,'gm:steady-the-patient')
                source = replace(source,party=(helper,patient),
                    battlefield=replace(source.battlefield,medical_help=(announcement,)))
                before = prepared_self_treatment(source,end_round_one=True,first_wound=2)
                state = commit(before,advance_combat_round(CombatRoundAdvanceRequest(
                    source.id+':r1:advance',before.round_state,pc_melee_round_participants(before))))
                state = start(state,helper.actor_id)
                if purpose is MedicalHelpTest.SUPPRESSION:
                    automatic = replace(announcement,test=MedicalHelpTest.TREATMENT)
                    description = replace(source,battlefield=replace(source.battlefield,medical_help=(automatic,)))
                    from towr.domain.pc_medical_advice import MedicalAdviceView
                    self.assertIsNone(selected_medical_help(MedicalAdviceView(state,source=description)))
                state = commit(state,prepare_pc_action(state))
                event = resolve_reserved_pc_step(state,Constant(1),_Decisions())
                help = pc_melee_proof_event(event)
                self.assertIs(type(help),PcHelpProof)
                self.assertGreater(help.execution.bonus.bonus_dice,0)
                state = commit(state,event)
                with self.assertRaises(ValueError):
                    PcMeleeStep(state,event)
                state = start(finish_turn(state),patient.actor_id)
                state = reserve_clinical_choice(state,patient.actor_id,MedicalActionKind.TREATMENT,2)
                execution = resolve_reserved_pc_step(state,Constant(1),_Decisions())
                treatment = pc_melee_proof_event(execution).request
                self.assertEqual(treatment.test is None,purpose is MedicalHelpTest.SUPPRESSION)
                state = commit(state,execution)
                state = commit(state,PcMedicalTreatmentApplicationProof(apply_recover_wound_treatment(
                    expected_medical_treatment_application(state))))
                suppression = expected_medical_suppression(state)
                if purpose is MedicalHelpTest.SUPPRESSION:
                    test = suppression.recall_test
                    continuation = resolve_pc_medical_continuation(state,Constant(1),_Decisions())
                    self.assertIsNotNone(pc_melee_proof_event(continuation).result.suppression)
                    self.assertIsNone(expected_medical_suppression(commit(state,continuation)))
                else:
                    self.assertIsNone(suppression)
                    test = treatment.test
                self.assertEqual(test.id,help.request.beneficiary_test_id)
                self.assertEqual(tuple(mod.amount for mod in test.dice_modifiers if mod.rule_id == HELP_BONUS_RULE_ID),
                    (help.execution.bonus.bonus_dice,))

    def test_dynamic_input_retains_declaration_and_generated_helper_profile(self):
        from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = request('sword')
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['scene']['medical_help'] = [{'helper_id':'generated-npc:1','practitioner_id':'generated-npc:2',
            'patient_id':'generated-npc:2','wound_sequence':1,'round_number':1,'skill':'recall',
            'test':'surgery','gm_confirmation_id':'gm:assist'}]
        raw['scene']['surgery_attempts'] = [{'practitioner_id':'generated-npc:2','patient_id':'generated-npc:2',
            'wound_sequence':1,'round_number':1,'gm_confirmation_id':'gm:operate'}]
        raw['scene']['surgery_risk'] = {'id':'gm:risk','no_complication':1,'permanent_disfigurement':0,'death':0}
        from random import Random
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(31)
        generated = tuple(command.request.sample_npc(rng) for _ in range(2))
        self.assertGreaterEqual(generated[0].recall_profile.base_dice,1)
        scenario = command.request.scenario(generated,'medical-help:probe')
        replay = parse_pc_melee_simulation_request(json.dumps(native(scenario)))
        self.assertEqual(replay.request.scenario.battlefield.medical_help,command.request.battlefield.medical_help)
        self.assertEqual(replay.request.scenario.battlefield.surgery_attempts,
            command.request.battlefield.surgery_attempts)
        self.assertEqual(run_pc_melee_simulation(replay.request),
            run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        raw['scene']['surgery_attempts'][0]['patient_id'] = 'pc'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['surgery_attempts'][0]['patient_id'] = 'generated-npc:2'
        raw['scene']['surgery_risk'] = None
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['surgery_risk'] = {'id':'gm:risk','no_complication':1,'permanent_disfigurement':0,'death':0}
        raw['scene']['medical_help'][0]['patient_id'] = 'pc'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_npc_helper_and_champion_use_the_same_suppression_test(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.unit.test_c24_medical_native import treatment_source
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_medical_models import PcMedicalSuppressionProof
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.engine.pc_melee_runner import run_pc_melee_scenario

        base = treatment_source(rounds=2)
        party = tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT,
            target_priority=('minion1','helper'),defeat_decisions=(*member.defeat_decisions,
                MinionDefeatDecision(member.actor_id,'helper',NpcDefeatDisposition.KILLED,True)))
            for member in base.party)
        helper = replace(npc(),leadership=5,fellowship=3).participant('helper')
        announcement = PcMedicalHelp('helper','minion1','minion1',2,1,
            Skill.LEADERSHIP,MedicalHelpTest.SUPPRESSION,'gm:bandages')
        source = replace(base,party=party,enemies=(*base.enemies,helper),enemy_activation_order=('helper','minion1'),
            facts=replace(base.facts,can_leave_zone=True,outnumbering_bonus_approved=False),battlefield=PcBattlefieldSpec(
                RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,medical_help=(announcement,)))
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1,10,10,10,1,1,1,1,10,10,10,7,7)+(1,)*25))
        help = next(step.proof for step in result.steps
            if type(step.proof) is PcHelpProof and step.proof.request.actor_id=='helper')
        suppression = next(step.proof for step in result.steps if type(step.proof) is PcMedicalSuppressionProof)
        self.assertIsNone(help.fate_decline)
        self.assertIsNone(suppression.decline)
        self.assertEqual(help.request.beneficiary_test_id,suppression.request.recall_test.id)
        self.assertGreater(help.execution.bonus.bonus_dice,0)
        self.assertEqual(tuple(wound.table_total for wound in suppression.request.injury_state.wounds),(10,17))
        # An earlier Crushed Rib still causes Drained.
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID
            for mod in suppression.request.recall_test.dice_modifiers))
