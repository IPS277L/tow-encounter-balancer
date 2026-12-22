from __future__ import annotations

from towr.domain.talisman_protection_models import roll_talisman_protection

from dataclasses import replace
from typing import Protocol

from towr.domain.attack_models import ConditionAfterGiveGroundSpec, ConditionOnGiveGroundOrWoundSpec
from towr.domain.bilocation_impact_models import BilocationHarm, BilocationImpactReveal
from towr.domain.condition_models import (
    Condition,
    ConditionApplicationRequest,
    ConditionState,
    EffectImmunity,
    StaggerRequest,
    StaggerResult,
    StaggerOutcome,
)
from towr.domain.injury_models import (
    CharacterInjuryState,
    CharacterWoundRequest,
    CharacterWoundType,
    ProfileInjuryState,
    ProfileDecapitationCause,
    ProfileNpcType,
    ProfileWoundRequest,
    MinionStaggerDefeatCause,
    MinionStaggerDefeatResult,
    MinionStaggerDefeatOutcome,
)
from towr.domain.resolution_models import (
    ConditionAfterGiveGroundRequest,
    ConsumeWoundNegationRequest,
    FollowUpRequest,
    GiveGroundRequest,
    StaggerImpactRequest,
    StaggerImpactResult,
    TargetInjuryPolicy,
    TargetInjuryState,
)
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionResult,
    CharacterWoundLifecycleOutcome,
    CharacterWoundLifecycleRollRequest,
)
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
from towr.domain.familiar_wound_interception_models import FAMILIAR_COMBATANT_RULE_ID
from towr.rules.condition_effect_resolution import (
    resolve_condition_application,
)
from towr.rules.dice import RandomSource
from towr.rules.injury_resolution import (
    WoundDecisionProvider,
    resolve_profile_wound,
    profile_wound_request_for_impact,
)
from towr.rules.stagger_resolution import (
    StaggerDecisionProvider,
    resolve_stagger,
)
from towr.rules.wound_lifecycle_resolution import (
    roll_character_wound_lifecycle,
)


class StaggerImpactDecisionProvider(
    StaggerDecisionProvider,
    WoundDecisionProvider,
    Protocol,
):
    pass


def resolve_stagger_impact(
    request: StaggerImpactRequest,
    rng: RandomSource,
    *,
    decisions: StaggerImpactDecisionProvider | None = None,
) -> StaggerImpactResult:
    replace(request)
    from towr.domain.swarm_models import is_swarm_injury,SWARM_RULE_ID
    if is_swarm_injury(request.target_state):
        return StaggerImpactResult(request.id,request.target_state,None,None,None,None,(),(
            SWARM_RULE_ID+':condition-immunity',))
    if request.first_stagger_wound is not None:
        stagger = StaggerResult(request.id + ':stagger', request.target_state.conditions,
            StaggerOutcome.WOUND_REQUESTED, (), None, True, False)
        result = _resolve_stagger_wound(request, request.target_state, stagger, rng, decisions)
        result = replace(result, applied_rule_ids=(
            request.first_stagger_wound.rule_id, *result.applied_rule_ids))
        return _apply_conditions_after_accepted_wound(result,
            request.give_ground_or_wound_effects, request.target_effect_immunities)
    if (request.minion_stagger_defeat is not None
            and request.target_state.conditions.has(Condition.STAGGERED)
            and not request.target_state.defeated):
        if (request.bilocation_target is not None
                and request.minion_stagger_defeat.outcome is MinionStaggerDefeatOutcome.DESTROYED):
            reveal = BilocationImpactReveal(request.id, request.bilocation_target, BilocationHarm.DEATH)
            return StaggerImpactResult(request.id, request.target_state, None, None, None, None, (), (),
                bilocation_reveal=reveal)
        cause = MinionStaggerDefeatCause(request.id + ':minion-stagger-defeat',
            request.target_id, request.minion_stagger_defeat.rule_id,
            outcome=request.minion_stagger_defeat.outcome)
        state = replace(request.target_state, defeated=True, defeat_cause=cause)
        defeat = MinionStaggerDefeatResult(cause.source_id,state,cause,(cause.rule_id,))
        return StaggerImpactResult(request.id,state,None,None,None,None,(cause,),(cause.rule_id,),
            minion_stagger_defeat=defeat)
    stagger = resolve_stagger(
        StaggerRequest(
            id=f"{request.id}:stagger",
            state=request.target_state.conditions,
            can_leave_zone=request.can_target_leave_zone,
            has_given_ground_this_round=(
                request.target_has_given_ground_this_round
            ),
            require_choice=request.require_choice,
            must_choose_wound=request.must_choose_wound,
        ),
        decisions=decisions,
    )
    state = _with_conditions(request.target_state, stagger.state)
    if stagger.gave_ground:
        give_ground_effects = (
            *request.after_give_ground_effects,
            *request.give_ground_or_wound_effects,
        )
        condition_follow_ups = tuple(
            ConditionAfterGiveGroundRequest(
                resolution_id=request.id,
                condition=effect.condition,
                rule_id=effect.rule_id,
                classification=effect.classification,
                target_effect_immunities=request.target_effect_immunities,
                broken_recovery_threshold=(effect.broken_recovery_threshold
                    if type(effect) is ConditionAfterGiveGroundSpec else 1),
            )
            for effect in give_ground_effects
        )
        return StaggerImpactResult(
            request_id=request.id,
            state=state,
            stagger=stagger,
            character_wound=None,
            wound_effect=None,
            profile_wound=None,
            follow_ups=(
                GiveGroundRequest(resolution_id=request.id),
                *condition_follow_ups,
            ),
            applied_rule_ids=tuple(
                effect.rule_id for effect in give_ground_effects
            ),
        )
    if not stagger.wound_requested:
        return StaggerImpactResult(
            request_id=request.id,
            state=state,
            stagger=stagger,
            character_wound=None,
            wound_effect=None,
            profile_wound=None,
            follow_ups=(),
            applied_rule_ids=(),
        )
    result = _resolve_stagger_wound(request, state, stagger, rng, decisions)
    return _apply_conditions_after_accepted_wound(
        result,
        request.give_ground_or_wound_effects,
        request.target_effect_immunities,
    )


def _resolve_stagger_wound(
    request: StaggerImpactRequest,
    state: TargetInjuryState,
    stagger: StaggerResult,
    rng: RandomSource,
    decisions: StaggerImpactDecisionProvider | None,
) -> StaggerImpactResult:
    protection = None
    if isinstance(state, CharacterInjuryState) or request.bilocation_target is not None:
        protection = roll_talisman_protection(request.id + ':wound', request.target_id, 1, rng, decisions)
        if protection is not None and protection.prevented:
            return StaggerImpactResult(request.id, state, stagger, None, None, None, (), (),
                talisman_protection=protection)
    if request.bilocation_target is not None:
        reveal = BilocationImpactReveal(request.id, request.bilocation_target, BilocationHarm.WOUND)
        return StaggerImpactResult(request.id, state, stagger, None, None, None, (), (),
            bilocation_reveal=reveal, talisman_protection=protection)
    follow_ups: list[FollowUpRequest] = []
    if request.target_policy in {
        TargetInjuryPolicy.PLAYER,
        TargetInjuryPolicy.CHAMPION,
    }:
        assert isinstance(state, CharacterInjuryState)
        subject_type = (
            CharacterWoundType.PLAYER
            if request.target_policy is TargetInjuryPolicy.PLAYER
            else CharacterWoundType.CHAMPION
        )
        pending = roll_character_wound_lifecycle(
            CharacterWoundLifecycleRollRequest(
                id=f"{request.id}:wound-lifecycle",
                target_id=request.target_id,
                wound=CharacterWoundRequest(
                    id=f"{request.id}:wound",
                    state=state,
                    subject_type=subject_type,
                    dice_modifiers=request.wound_dice_modifiers,
                    negation_options=request.wound_negation_options,
                    fixed_entry=request.fixed_character_wound,
                ),
            ),
            rng,
            decisions=decisions,
        )
        if type(pending) is FamiliarDestructionResult:
            return StaggerImpactResult(request.id,state,stagger,None,None,None,(),
                (FAMILIAR_COMBATANT_RULE_ID,),familiar_destruction=pending, talisman_protection=protection)
        if isinstance(pending, DeferredCharacterWound):
            return StaggerImpactResult(
                request_id=request.id,
                state=state,
                stagger=stagger,
                character_wound=None,
                wound_effect=None,
                profile_wound=None,
                follow_ups=(pending,),
                applied_rule_ids=(),
                deferred_character_wound=pending,
                talisman_protection=protection,
                deferred_wound_conditions=request.give_ground_or_wound_effects,
                deferred_wound_condition_immunities=request.target_effect_immunities,
            )
        wound = pending.wound_result
        if wound.negated_by_rule_id is not None:
            follow_ups.append(
                ConsumeWoundNegationRequest(
                    resolution_id=request.id,
                    rule_id=wound.negated_by_rule_id,
                )
            )
        return StaggerImpactResult(
            request_id=request.id,
            state=wound.state,
            stagger=stagger,
            character_wound=wound,
            wound_effect=None,
            profile_wound=None,
            follow_ups=tuple(follow_ups),
            applied_rule_ids=(),
            pending_character_wound=pending,
            talisman_protection=protection,
            deferred_wound_conditions=(
                request.give_ground_or_wound_effects
                if wound.wound_accepted
                else ()
            ),
            deferred_wound_condition_immunities=(
                request.target_effect_immunities
                if wound.wound_accepted
                else ()
            ),
        )

    assert isinstance(state, ProfileInjuryState)
    wound = resolve_profile_wound(profile_wound_request_for_impact(request,state),rng,decisions=decisions)
    return StaggerImpactResult(
        request_id=request.id,
        state=wound.state,
        stagger=stagger,
        character_wound=None,
        wound_effect=None,
        profile_wound=wound,
        follow_ups=(*((ConsumeWoundNegationRequest(request.id, wound.negated_by_rule_id),)
                if wound.negated_by_rule_id is not None else ()),
            *((wound.state_change,) if wound.wounds_inflicted > 0 else ())),
        applied_rule_ids=((FAMILIAR_COMBATANT_RULE_ID,) if wound.familiar_destruction is not None else ()),
        familiar_destruction=wound.familiar_destruction,
    )


def _with_conditions(
    state: TargetInjuryState,
    conditions: ConditionState,
) -> TargetInjuryState:
    if isinstance(state, CharacterInjuryState):
        return CharacterInjuryState(
            wounds=state.wounds,
            conditions=conditions,
            active_wound_effects=state.active_wound_effects,
            dead=state.dead,
        )
    return ProfileInjuryState(
        wounds=state.wounds,
        wound_limit=state.wound_limit,
        conditions=conditions,
        defeated=state.defeated,
        defeat_cause=state.defeat_cause,
    )


def apply_stagger_character_wound_completion(
    result: StaggerImpactResult,
    completion: CharacterWoundLifecycleCompletionResult,
) -> StaggerImpactResult:
    """Commit a pending character Wound, then its outcome Conditions."""
    if result.pending_character_wound is None:
        raise ValueError("Stagger impact has no pending character Wound")
    if completion.source_request.roll != result.pending_character_wound:
        raise ValueError("Wound completion belongs to another Stagger impact")
    if completion.previous_state != result.state:
        raise ValueError("Stagger impact Wound completion used a stale state")
    follow_ups = list(result.follow_ups)
    if completion.wound_effect is not None:
        follow_ups.extend(completion.wound_effect.follow_ups)
    committed = replace(
        result,
        state=completion.state,
        wound_effect=completion.wound_effect,
        follow_ups=tuple(follow_ups),
        pending_character_wound=None,
        deferred_wound_conditions=(),
        deferred_wound_condition_immunities=(),
        character_wound_completion=completion,
    )
    if completion.outcome is not CharacterWoundLifecycleOutcome.ACCEPTED:
        return committed
    return _apply_conditions_after_accepted_wound(
        committed,
        result.deferred_wound_conditions,
        result.deferred_wound_condition_immunities,
    )


def _apply_conditions_after_accepted_wound(
    result: StaggerImpactResult,
    effects: tuple[ConditionOnGiveGroundOrWoundSpec, ...],
    target_effect_immunities: tuple[EffectImmunity, ...],
) -> StaggerImpactResult:
    character_wound_accepted = (
        result.character_wound is not None
        and result.character_wound.wound_accepted
        and result.pending_character_wound is None
    )
    profile_wound_accepted = (
        result.profile_wound is not None
        and result.profile_wound.wounds_inflicted > 0
    )
    if not effects or not (
        character_wound_accepted or profile_wound_accepted
    ):
        return result

    state = result.state
    new_applications = []
    for effect in effects:
        application = resolve_condition_application(
            ConditionApplicationRequest(
                id=f"{result.request_id}:{effect.rule_id}:condition",
                state=state.conditions,
                condition=effect.condition,
                source_rule_id=effect.rule_id,
                classification=effect.classification,
                immunities=target_effect_immunities,
            )
        )
        state = _with_conditions(
            state,
            application.state,
        )
        new_applications.append(application)
    return replace(
        result,
        state=state,
        applied_rule_ids=tuple(
            dict.fromkeys(
                (
                    *result.applied_rule_ids,
                    *(
                        rule_id
                        for application in new_applications
                        for rule_id in application.applied_rule_ids
                    ),
                )
            )
        ),
        condition_applications=(
            *result.condition_applications,
            *new_applications,
        ),
    )
