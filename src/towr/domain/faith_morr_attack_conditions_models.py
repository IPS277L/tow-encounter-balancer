"""Source-bound Conditions of an actual attack, never an arbitrary body edit.

Morr prevents death, not Prone, Staggered or other real impact Conditions.
These receipts retain the complete Kernel and the explicit side of its Wound.
The native owner still binds the attack to its actual action/combat history.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.attack_models import AttackRequest,AttackResult
from towr.domain.resolution_models import KernelAttackRequest,ResolutionResult
from towr.domain.wound_expiry_models import _exact,_readmit_children


class MorrAttackConditionsPhase(str,Enum):
    BEFORE_WOUND='before_wound'
    AFTER_IMPACT='after_impact'


def _character_wound_source(kernel,result):
    """Readmit the actual roll and pure impact arithmetic without rolling again."""
    from towr.domain._pc_attack_evidence import _ordinary_resolution
    from towr.domain.attack_models import ConditionOnGiveGroundOrWoundSpec
    from towr.domain.injury_models import CharacterWoundRequest,CharacterWoundType
    from towr.domain.resolution_models import ConsumeWoundNegationRequest,TargetInjuryPolicy
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest
    from towr.rules.kernel import _apply_pre_stagger_secondary,_apply_post_hit_secondary
    prepared,early=_apply_pre_stagger_secondary(kernel)
    pending=result.pending_character_wound
    body=prepared.target_state
    if result.stagger is not None:body=replace(body,conditions=result.stagger.state)
    wound=CharacterWoundRequest(kernel.id+':wound',body,
        subject_type=(CharacterWoundType.PLAYER if kernel.target_policy is TargetInjuryPolicy.PLAYER
            else CharacterWoundType.CHAMPION),dice_modifiers=kernel.wound_dice_modifiers,
        negation_options=kernel.wound_negation_options,fixed_entry=kernel.fixed_character_wound)
    source=CharacterWoundLifecycleRollRequest(kernel.id+':wound-lifecycle',kernel.target_id,wound)
    if pending.source_request!=source or pending.wound_result!=result.character_wound:
        raise ValueError('Morr attack Conditions changed the actual pending Character Wound source')
    _exact(pending.source_request,source);_exact(pending.wound_result,result.character_wound)
    accepted=pending.wound_result.wound_accepted
    deferred=tuple(effect for effect in kernel.attack.secondary_effects
        if isinstance(effect,ConditionOnGiveGroundOrWoundSpec)) if accepted else ()
    immunities=kernel.target_effect_immunities if accepted else ()
    if (result.deferred_wound_conditions!=deferred
            or result.deferred_wound_condition_immunities!=immunities):
        raise ValueError('Morr attack Conditions changed its actual deferred Wound effects')
    _exact(result.deferred_wound_conditions,deferred);_exact(result.deferred_wound_condition_immunities,immunities)
    # The ordinary validator owns the Stagger/replacement branches. Deferred
    # fields have just been checked explicitly against this actual source.
    _ordinary_resolution(kernel,replace(result,deferred_wound_conditions=(),deferred_wound_condition_immunities=()))
    followups=((ConsumeWoundNegationRequest(kernel.id,pending.wound_result.negated_by_rule_id),)
        if pending.wound_result.negated_by_rule_id is not None else ())
    first=(kernel.first_stagger_wound.rule_id,) if kernel.first_stagger_wound is not None and result.stagger is not None else ()
    replacement=result.replacement_impact
    applications=(replacement.application,) if replacement is not None else ()
    base=ResolutionResult(kernel.id,result.attack,replacement,pending.wound_result.state,result.stagger,
        pending.wound_result,None,None,None,followups,applied_secondary_rule_ids=first,
        condition_applications=applications,pending_character_wound=pending,
        deferred_wound_conditions=deferred,deferred_wound_condition_immunities=immunities)
    expected=_apply_post_hit_secondary(prepared,base,early)
    if result!=expected:raise ValueError('Morr attack Conditions changed the actual completed Character impact')
    _exact(result,expected)
    return wound


def _wound_source(kernel,result):
    from towr.domain._pc_attack_evidence import _canonical_attack
    from towr.rules.kernel import (
        _resolve_kernel_attack_after_test,_NoProfileImpactDice,_RecordedProfileImpactChoices,
        profile_wound_request_for_kernel,
    )
    _canonical_attack(kernel.attack,result.attack)
    if result.profile_wound is not None:return profile_wound_request_for_kernel(kernel,result)
    if result.pending_character_wound is not None:
        if type(kernel.target_state) is not CharacterInjuryState:
            raise TypeError('Morr Character impact cannot borrow a profile body')
        return _character_wound_source(kernel,result)
    if result.character_wound is not None:
        raise ValueError('Morr attack Conditions cannot omit its actual Character Wound lifecycle')
    expected=_resolve_kernel_attack_after_test(kernel,result.attack,_NoProfileImpactDice(),
        decisions=_RecordedProfileImpactChoices(result))
    if result!=expected:raise ValueError('Morr attack Conditions changed its actual complete impact')
    _exact(result,expected)
    return None


@dataclass(frozen=True,slots=True)
class MorrAttackConditions:
    kernel:KernelAttackRequest
    resolution:ResolutionResult
    previous_state:CharacterInjuryState|ProfileInjuryState
    phase:MorrAttackConditionsPhase
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if (type(self.kernel) is not KernelAttackRequest or type(self.resolution) is not ResolutionResult
                or type(self.kernel.attack) is not AttackRequest or type(self.resolution.attack) is not AttackResult):
            raise TypeError('Morr attack Conditions require the actual full Kernel and resolution')
        if type(self.phase) is not MorrAttackConditionsPhase:
            raise TypeError('Morr attack Conditions require their explicit typed impact phase')
        _injury(self.previous_state)
        _readmit_children(self.kernel);_readmit_children(self.resolution);_readmit_children(self.previous_state)
        wound=_wound_source(self.kernel,self.resolution)
        if self.phase is MorrAttackConditionsPhase.BEFORE_WOUND:
            if wound is None:raise ValueError('Morr pre-Wound Conditions require an actual Wound source')
            previous=self.kernel.target_state
            after=wound.state
        else:
            previous=(self.resolution.profile_wound.state if self.resolution.profile_wound is not None
                else self.resolution.character_wound.state if self.resolution.character_wound is not None
                else self.kernel.target_state)
            after=self.resolution.target_state
            # The mortality owner has already applied or deferred that actual
            # Wound; this receipt only carries its subsequent Conditions.
            if type(previous) is CharacterInjuryState and type(self.previous_state) is CharacterInjuryState:
                previous=replace(previous,dead=self.previous_state.dead)
                after=replace(after,dead=self.previous_state.dead)
        if previous!=self.previous_state:
            raise ValueError('Morr attack Conditions changed their actual preceding body')
        _exact(self.previous_state,previous)
        if type(after) is not type(previous) or replace(after,conditions=previous.conditions)!=previous:
            raise ValueError('Morr attack Conditions cannot alter Wounds, counters or mortality')
        _exact(replace(after,conditions=previous.conditions),previous)
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.kernel.target_id

    @property
    def source_id(self):return self.kernel.id+':morr-conditions:'+self.phase.value
