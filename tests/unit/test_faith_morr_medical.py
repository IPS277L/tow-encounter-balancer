"""Ordinary paid treatment removes real temporary causes, never arbitrary wounds."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import pickle
from unittest import TestCase

from tests.helpers import SequenceRandom
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_morr_medical_models import MorrWoundTreatment
from towr.domain.injury_models import CharacterInjuryState,WoundRecord,WoundEntryId,WoundEffectRequest
from towr.domain.recover_models import (
    RecoverActionExecutionRequest,RecoverConditionTarget,RecoverMode,RecoverTreatWoundChoice,
    RecoverWoundConditionSourceSnapshot,RecoverWoundTreatmentResolutionRequest,
)
from towr.domain.test_models import TestRequest,TestProfile
from towr.domain.turn_models import (
    CombatRoundState,CombatTurnParticipant,CombatSide,CombatTurnStartRequest,
    CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant,
)
from towr.rules.recover_resolution import execute_recover_action,apply_recover_wound_treatment
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
from towr.rules.wound_effect_resolution import resolve_wound_effect


class NoDice:
    def randint(self,*args):raise AssertionError('prepared Anatomy treatment must not roll')


def body(*,second_critical=False,fatal=False):
    first=WoundRecord(1,WoundEntryId.RUPTURED_ORGANS,22,(10,10,2))
    result=resolve_wound_effect(WoundEffectRequest('wound:22',1,WoundEntryId.RUPTURED_ORGANS,
        'RULE-HEALTH-007'),CharacterInjuryState((first,))).state
    if second_critical:
        second=WoundRecord(2,WoundEntryId.SPILLING_GUTS,18,(10,7,1))
        result=replace(result,wounds=(*result.wounds,second))
        result=resolve_wound_effect(WoundEffectRequest('wound:18',2,WoundEntryId.SPILLING_GUTS,
            'RULE-HEALTH-007'),result).state
    if fatal:
        # A protected living state retains this actual untreated mortal entry.
        # The mortality owner validates the prior death/protection history.
        result=replace(result,wounds=(*result.wounds,WoundRecord(2,WoundEntryId.APPALLING_STRIKE,
            24,(10,10,4),effect_resolved=True)))
    return result


def treatment(injury,*,automatic=False,other_critical=False,target='patient',sequence=1,values=(1,10)):
    clock=CombatRoundState(1,(CombatTurnParticipant('physicker',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant(target,CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('enemy',CombatSide.OPPOSITION)))
    start=start_combat_turn(CombatTurnStartRequest('actual:turn',clock,'physicker'))
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('actual:slot',start.state,'physicker',
        CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
    choice=RecoverTreatWoundChoice(RecoverConditionTarget(target,injury.conditions,True),injury,sequence,True,
        recall_test=None if automatic else TestRequest('actual:recall',TestProfile(2,5)),
        automatic_lore_id='lore:anatomy' if automatic else None)
    request=RecoverActionExecutionRequest('actual:treat',reserved.state,'physicker',ConditionState(),False,
        1,RecoverMode.TREAT_WOUND,choice)
    recover=execute_recover_action(request,NoDice() if automatic else SequenceRandom(values))
    if recover.resolution.treatment is None:return recover,None
    effects=tuple(effect for effect in injury.active_wound_effects
        if effect.wound_sequence==sequence and getattr(effect,'condition',None) is not None
        and effect.duration.value=='until_treated' and injury.conditions.has(effect.condition))
    affected=tuple(dict.fromkeys(effect.condition for effect in effects))
    snapshots=tuple(RecoverWoundConditionSourceSnapshot(condition,
        other_critical if condition is Condition.CRITICALLY_INJURED else False) for condition in affected)
    application=RecoverWoundTreatmentResolutionRequest('actual:application',recover,target,injury,snapshots)
    return recover,apply_recover_wound_treatment(application)


class MorrWoundTreatmentTests(TestCase):
    def test_actual_paid_recall_treats_wound22_and_removes_its_temporary_critical_source(self):
        injury=body()
        recover,result=treatment(injury)
        actual=MorrWoundTreatment(result)
        self.assertTrue(recover.slot.executed)
        self.assertEqual(actual.recover,recover)
        self.assertEqual(actual.source_id,recover.request_id)
        self.assertEqual(actual.target_id,'patient')
        self.assertEqual(actual.wound_sequence,1)
        self.assertEqual(actual.previous_state,injury)
        self.assertTrue(actual.state.wounds[0].treated)
        self.assertFalse(actual.state.wounds[0].healed)
        self.assertFalse(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(actual.state.conditions.has(Condition.DEFENCELESS))
        self.assertTrue(actual.state.active_wound_effects) # the permanent consequence survives
        self.assertFalse(injury.wounds[0].treated)
        self.assertEqual(pickle.loads(pickle.dumps(actual)),actual)
        with self.assertRaises(FrozenInstanceError):actual.source=None

    def test_explicit_automatic_anatomy_source_requires_no_fake_test_or_success_flag(self):
        recover,result=treatment(body(),automatic=True)
        actual=MorrWoundTreatment(result)
        self.assertTrue(actual.state.wounds[0].treated)
        self.assertIsNone(recover.resolution.test_result)
        forged=deepcopy(result)
        object.__setattr__(forged.source_request.recover.resolution,'automatically_succeeded',False)
        with self.assertRaises(ValueError):MorrWoundTreatment(forged)

    def test_known_independent_wound_condition_and_external_condition_are_preserved(self):
        for injury in (body(second_critical=True),body()):
            with self.subTest(wounds=len(injury.wounds)):
                _,result=treatment(injury,other_critical=True)
                actual=MorrWoundTreatment(result)
                self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
                self.assertEqual(len(actual.state.wounds),len(injury.wounds))
        with self.assertRaises(ValueError):treatment(body(second_critical=True),other_critical=False)

    def test_treatment_of_a_mortal_entry_is_not_supernatural_healing_or_removal(self):
        injury=body(fatal=True)
        _,result=treatment(injury,sequence=2)
        actual=MorrWoundTreatment(result)
        self.assertEqual(actual.wound_sequence,2)
        self.assertEqual(actual.state.wounds[1].entry_id,WoundEntryId.APPALLING_STRIKE)
        self.assertTrue(actual.state.wounds[1].treated)
        self.assertFalse(actual.state.wounds[1].healed)
        self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(actual.previous_state,injury)

    def test_failed_actual_recall_has_no_successful_application_to_wrap(self):
        recover,result=treatment(body(),values=(10,10))
        self.assertIsNone(result)
        self.assertIsNone(recover.resolution.treatment)
        with self.assertRaises(ValueError):
            RecoverWoundTreatmentResolutionRequest('failed:application',recover,'patient',body())
        with self.assertRaises(TypeError):MorrWoundTreatment(recover)

    def test_actual_paid_source_identity_survives_alias_outer_application_ids(self):
        _,result=treatment(body())
        alias=apply_recover_wound_treatment(replace(result.source_request,id='different:application'))
        self.assertNotEqual(result.request_id,alias.request_id)
        self.assertEqual(MorrWoundTreatment(result).source_id,MorrWoundTreatment(alias).source_id)

    def test_changed_target_previous_state_or_condition_transition_is_rejected(self):
        _,result=treatment(body())
        for field,value in (('target_id','another'),('previous_state',CharacterInjuryState()),
                ('state',replace(result.state,conditions=result.previous_state.conditions))):
            forged=deepcopy(result)
            object.__setattr__(forged,field,value)
            with self.subTest(field=field),self.assertRaises(ValueError):MorrWoundTreatment(forged)
        _,other=treatment(body(),target='another')
        self.assertEqual(MorrWoundTreatment(other).target_id,'another')

    def test_forged_recall_trace_or_unpaid_action_is_not_accepted(self):
        _,result=treatment(body())
        forged=deepcopy(result)
        object.__setattr__(forged.source_request.recover.resolution.test_result.trace,'successes',2)
        with self.assertRaises(ValueError):MorrWoundTreatment(forged)
        forged=deepcopy(result)
        object.__setattr__(forged.source_request.recover.slot,'execution',None)
        with self.assertRaises(ValueError):MorrWoundTreatment(forged)
        forged=deepcopy(result)
        object.__setattr__(forged,'removed_conditions',list(forged.removed_conditions))
        with self.assertRaises(ValueError):MorrWoundTreatment(forged)
