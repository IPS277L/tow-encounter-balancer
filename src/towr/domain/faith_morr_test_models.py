"""A real completed Test consumes Crushed Rib's next-Test restriction only.

The chronological owner binds actor, profile and next-Test ordering. This
receipt validates complete recorded rolls without RNG or another action.
"""
from dataclasses import dataclass,field,replace

from towr.domain.crushed_rib_test_models import CRUSHED_RIB_TEST_RULE_ID
from towr.domain.injury_models import (
    CharacterInjuryState,WoundEntryId,WoundRestrictionEffect,WoundRestriction,WoundEffectDuration,
)
from towr.domain.test_models import TestRequest,TestResult,QualityModifier,TestQuality
from towr.domain.talent_bash_attack_models import _completed_test
from towr.domain.honour_bound_models import validate_honour_bound_test_source
from towr.domain.wound_expiry_models import _readmit_children,_exact


@dataclass(frozen=True,slots=True)
class MorrTestConsumption:
    target_id:str
    previous_state:CharacterInjuryState
    request:TestRequest
    result:TestResult
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if type(self.target_id) is not str or not self.target_id.strip():
            raise TypeError('Wound Test consumption requires its actual nonempty actor identifier')
        if type(self.previous_state) is not CharacterInjuryState:
            raise TypeError('Wound Test consumption requires its actual Character body')
        _injury(self.previous_state)
        _readmit_children(self.previous_state)
        pending=tuple(effect for effect in self.previous_state.active_wound_effects
            if type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM)
        if not pending or len(set(pending))!=len(pending):
            raise ValueError('Wound Test consumption requires unique actual current next-Test restrictions')
        for effect in pending:
            wound=self.previous_state.wounds[effect.wound_sequence-1]
            if (effect.duration is not WoundEffectDuration.NEXT_TEST or wound.entry_id is not WoundEntryId.CRUSHED_RIB
                    or wound.table_total!=10 or not wound.effect_resolved or wound.healed):
                raise ValueError('next-Test Grim must retain its actual resolved Crushed Rib Wound10')
        if type(self.request) is not TestRequest or type(self.result) is not TestResult:
            raise TypeError('Wound Test consumption retains its exact completed Test source and result')
        _readmit_children(self.request)
        _readmit_children(self.result)
        _completed_test(self.request,self.result)
        validate_honour_bound_test_source(self.request,self.result,actor_id=self.target_id)
        canonical=QualityModifier(CRUSHED_RIB_TEST_RULE_ID,TestQuality.GRIM)
        modifiers=tuple(modifier for modifier in self.request.quality_modifiers
            if modifier.rule_id==CRUSHED_RIB_TEST_RULE_ID)
        if len(modifiers)!=len(pending) or any(modifier!=canonical for modifier in modifiers):
            raise ValueError('Wound Test consumption requires every actual canonical Crushed Rib Grim modifier')
        for modifier in modifiers:_exact(modifier,canonical)
        if any(modifier.rule_id==CRUSHED_RIB_TEST_RULE_ID
                for name in ('dice_modifiers','success_modifiers','reroll_locks')
                for modifier in getattr(self.request,name)):
            raise ValueError('Crushed Rib source cannot masquerade as another kind of Test modifier')
        object.__setattr__(self,'state',replace(self.previous_state,
            active_wound_effects=tuple(effect for effect in self.previous_state.active_wound_effects
                if effect not in pending)))

    @property
    def source_id(self):return self.request.id+':wound-test-consumption'
