"""Actual ordinary treatment under Morr's protection, PG1.4 V121/VII145.

Treatment can remove its UNTIL_TREATED effects without healing the Wound.
This witness does not choose mortality causes to clear. The mortality owner
must compare its current body and individual causes with this exact transition.
Native preparation still proves the physician's Lore, supplies and hand use.
"""
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_medical_models import PcMedicalSuppressionProof

from towr.domain.condition_models import ConditionState
from towr.domain.injury_models import (
    CharacterInjuryState,WoundRecord,WoundConditionEffect,WoundRestrictionEffect,
)
from towr.domain.recover_models import (
    RecoverActionExecutionRequest,RecoverActionExecutionResult,RecoverMode,
    RecoverTreatWoundChoice,RecoverTreatWoundResult,RecoverWoundTreatmentApplicationRequest,
    RecoverWoundTreatmentResolutionRequest,RecoverWoundTreatmentResolutionResult,
    _expected_recover_execution,
)
from towr.domain.talent_test_source import validate_completed_talent_test
from towr.rules.recover_resolution import apply_recover_wound_treatment


def _canonical(value,cls,label):
    if type(value) is not cls:raise TypeError(label+' requires its exact actual typed source')
    if replace(value)!=value:raise ValueError(label+' differs from its canonical source')


def _body(value):
    if type(value) is not CharacterInjuryState:
        raise TypeError('Morr treatment retains the actual Character injury state')
    if type(value.wounds) is not tuple or type(value.active_wound_effects) is not tuple:
        raise TypeError('Morr treatment retains immutable Wound/effect banks')
    for row in value.wounds:_canonical(row,WoundRecord,'treated Wound')
    for row in value.active_wound_effects:
        if type(row) not in (WoundConditionEffect,WoundRestrictionEffect):
            raise TypeError('Morr treatment retains exact typed Wound effects')
        if replace(row)!=row:raise ValueError('Morr treatment Wound effect changed its source')
    _canonical(value.conditions,ConditionState,'treatment Conditions')
    if type(value.conditions.conditions) is not frozenset:
        raise TypeError('Morr treatment Conditions remain immutable')
    _canonical(value,CharacterInjuryState,'treatment injury')


@dataclass(frozen=True,slots=True)
class MorrWoundTreatment:
    source:RecoverWoundTreatmentResolutionResult

    def __post_init__(self):
        _canonical(self.source,RecoverWoundTreatmentResolutionResult,'Morr treatment application')
        application=self.source.source_request
        _canonical(application,RecoverWoundTreatmentResolutionRequest,'Morr treatment resolution request')
        recover=application.recover
        _canonical(recover,RecoverActionExecutionResult,'Morr paid treatment')
        request=recover.source_request
        _canonical(request,RecoverActionExecutionRequest,'Morr treatment action request')
        if request.mode is not RecoverMode.TREAT_WOUND or request.healing_potion is not None:
            raise ValueError('Morr ordinary treatment requires its actual Treat Wound action, not a Potion or other Recover')
        _canonical(request.choice,RecoverTreatWoundChoice,'Morr treatment choice')
        resolution=recover.resolution
        _canonical(resolution,RecoverTreatWoundResult,'Morr treatment result')
        treatment=resolution.treatment
        _canonical(treatment,RecoverWoundTreatmentApplicationRequest,'successful Wound treatment')
        # Never trust a success flag without its actual source. Automatic Lore
        # is prepared explicitly; other treatment retains its complete Recall.
        if request.choice.automatic_lore_id is None:
            validate_completed_talent_test(request.choice.recall_test,resolution.test_result)
            if not resolution.test_result.succeeded:raise ValueError('failed treatment cannot repair a mortal cause')
        elif resolution.test_result is not None or not resolution.automatically_succeeded:
            raise ValueError('automatic treatment cannot invent a Recall roll or replace its prepared Lore')
        if treatment.id!=request.id+':treatment':
            raise ValueError('Morr treatment retains the actual paid application identity')
        if _expected_recover_execution(request,resolution)!=recover:
            raise ValueError('Morr treatment changed its actual action expenditure')
        for body in (application.injury_state,self.source.previous_state,self.source.state):_body(body)
        if apply_recover_wound_treatment(application)!=self.source:
            raise ValueError('Morr treatment changed the actual injury/Conditions transition')

    @property
    def recover(self):return self.source.source_request.recover
    @property
    def target_id(self):return self.source.target_id
    @property
    def previous_state(self):return self.source.previous_state
    @property
    def state(self):return self.source.state
    @property
    def source_id(self):return self.recover.request_id
    @property
    def wound_sequence(self):return self.source.wound_sequence


@dataclass(frozen=True,slots=True)
class MorrMedicalSuppression:
    """One actual temporary suppression; it neither heals nor clears causes.

    Its complete source owns the accepted treatment/suppression prefix. The
    mortality journal additionally binds that source's actual ward prefix;
    source admission is scoped by the same native Faith operation.
    """
    source: 'PcMeleeState'
    proof: 'PcMedicalSuppressionProof'
    previous_state:CharacterInjuryState=field(init=False)
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        from towr.domain.pc_medical_models import PcMedicalSuppressionProof,medical_raw_body
        from towr.domain._pc_medical_projection import project_medical_step
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.faith_prayer_test_models import _same
        if type(self.source) is not PcMeleeState or type(self.proof) is not PcMedicalSuppressionProof:
            raise TypeError('protected suppression retains its actual native before-source and typed proof')
        validate_pc_melee_state_source(self.source)
        previous=medical_raw_body(self.source,self.target_id).injury
        if type(previous) is not CharacterInjuryState:
            raise TypeError('protected suppression requires its actual table-Wound patient')
        if self.proof.result.suppression is None:
            raise ValueError('a failed surgeon Recall has no actual suppression transition')
        if self.proof.request.surgeon_id==self.target_id:
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            from towr.domain.injury_models import WoundRestriction
            if any(type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                    for effect in previous.active_wound_effects):
                test=(self.proof.glorious.test if self.proof.glorious is not None else self.proof.request.recall_test)
                previous=MorrTestConsumption(self.target_id,previous,test,self.proof.result.recall_test_result).state
        updates=project_medical_step(self.source,self.proof)
        following=pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id)
        if (type(following) is not CharacterInjuryState or not _same(following.wounds,previous.wounds)
                or following.dead!=previous.dead):
            raise ValueError('temporary suppression cannot heal a Wound or change actual death')
        object.__setattr__(self,'previous_state',previous)
        object.__setattr__(self,'state',following)

    @property
    def target_id(self):return self.proof.request.target_id
    @property
    def source_id(self):return self.proof.request.id
    @property
    def battle_id(self):return self.source.source.id
