from __future__ import annotations

from towr.domain.talisman_protection_models import roll_talisman_protection

from dataclasses import replace

from towr.domain.condition_models import (
    Condition,
    ConditionApplicationRequest,
    ConditionApplicationResult,
    ConditionState,
    EffectApplicationRequest,
    EffectApplicationResult,
    EffectClassification,
    EffectImmunity,
    RepeatedConditionReplacement,
)
from towr.domain.injury_models import (
    CharacterInjuryState,
    CharacterWoundRequest,
    CharacterWoundType,
    ProfileInjuryState,
    ProfileNpcType,
    ProfileWoundRequest,
)
from towr.domain.resolution_models import (
    ConsumeWoundNegationRequest,
    FollowUpRequest,
    HazardExposureRequest,
    HazardResolutionRequest,
    HazardResolutionResult,
    TargetInjuryPolicy,
    TargetInjuryState,
)
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionResult,
    CharacterWoundLifecycleRollRequest,
)
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.bilocation_impact_models import BilocationHarm, BilocationImpactReveal
from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
from towr.domain.familiar_wound_interception_models import FAMILIAR_COMBATANT_RULE_ID
from towr.rules.condition_effect_resolution import (
    resolve_condition_application,
)
from towr.rules.dice import RandomSource
from towr.rules.effect_resolution import resolve_effect_application
from towr.rules.injury_resolution import (
    WoundDecisionProvider,
    resolve_profile_wound,
)
from towr.rules.wound_lifecycle_resolution import (
    roll_character_wound_lifecycle,
)


def resolve_hazard_exposure_application(
    exposure: HazardExposureRequest,
    immunities: tuple[EffectImmunity, ...] = (),
) -> EffectApplicationResult:
    """Apply source-level immunity before an avoidance Test is rolled."""
    return resolve_effect_application(
        EffectApplicationRequest(
            id=f"{exposure.test_id}:exposure",
            source_rule_id=exposure.rule_id,
            classification=exposure.classification,
            immunities=immunities,
        )
    )


def resolve_hazard(
    request: HazardResolutionRequest,
    rng: RandomSource,
    *,
    decisions: WoundDecisionProvider | None = None,
) -> HazardResolutionResult:
    replace(request)
    successes = request.avoidance_test.effective_successes
    rating = request.exposure.rating
    shortfall = max(0, rating - successes)
    if shortfall == 0:
        return HazardResolutionResult(
            request_id=request.id,
            state=request.target_state,
            avoided=True,
            successes=successes,
            rating=rating,
            shortfall=0,
            character_wound=None,
            wound_effect=None,
            profile_wound=None,
            failure_conditions=(),
            follow_ups=(),
            applied_rule_ids=(request.exposure.rule_id,),
            condition_applications=(),
        )

    from towr.domain.swarm_models import is_swarm_injury, swarm_direct_defeat, SwarmDefeatKind, SWARM_RULE_ID
    if is_swarm_injury(request.target_state):
        return HazardResolutionResult(request.id,
            swarm_direct_defeat(request.target_state,request.id,SwarmDefeatKind.HAZARD),
            False,successes,rating,shortfall,None,None,None,(),(),
            (request.exposure.rule_id,SWARM_RULE_ID+':hazard'))

    protection = None
    if request.exposure.inflicts_wound and (isinstance(request.target_state, CharacterInjuryState)
            or request.bilocation_target is not None):
        protection = roll_talisman_protection(request.id + ':wound', request.target_id, 1, rng, decisions)
    protected = protection is not None and protection.prevented == 1
    if request.exposure.inflicts_wound and not protected and request.bilocation_target is not None:
        reveal = BilocationImpactReveal(request.id,request.bilocation_target,BilocationHarm.WOUND)
        return HazardResolutionResult(request.id,request.target_state,False,successes,rating,
            shortfall,None,None,None,(),(),(request.exposure.rule_id,),bilocation_reveal=reveal, talisman_protection=protection)

    state = request.target_state
    character_wound = None
    wound_effect = None
    pending_character_wound = None
    deferred_character_wound = None
    familiar_destruction = None
    profile_wound = None
    follow_ups: list[FollowUpRequest] = []
    if request.exposure.inflicts_wound and not protected:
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
            rolled = roll_character_wound_lifecycle(
                CharacterWoundLifecycleRollRequest(
                    id=f"{request.id}:wound-lifecycle",
                    target_id=request.target_id,
                    wound=CharacterWoundRequest(
                        id=f"{request.id}:wound",
                        state=state,
                        base_dice=shortfall,
                        subject_type=subject_type,
                        dice_modifiers=request.wound_dice_modifiers,
                        negation_options=request.wound_negation_options,
                    ),
                ),
                rng,
                decisions=decisions,
            )
            if type(rolled) is FamiliarDestructionResult:
                familiar_destruction=rolled
            elif isinstance(rolled, DeferredCharacterWound):
                deferred_character_wound = rolled
                follow_ups.append(rolled)
            else:
                pending_character_wound = rolled
                character_wound = rolled.wound_result
                state = character_wound.state
                if character_wound.negated_by_rule_id is not None:
                    follow_ups.append(
                        ConsumeWoundNegationRequest(
                            resolution_id=request.id,
                            rule_id=character_wound.negated_by_rule_id,
                        )
                    )
        else:
            assert isinstance(state, ProfileInjuryState)
            npc_type = {
                TargetInjuryPolicy.MINION: ProfileNpcType.MINION,
                TargetInjuryPolicy.BRUTE: ProfileNpcType.BRUTE,
                TargetInjuryPolicy.MONSTROSITY: ProfileNpcType.MONSTROSITY,
            }[request.target_policy]
            profile_wound = resolve_profile_wound(
                ProfileWoundRequest(
                    id=f"{request.id}:wound",
                    npc_type=npc_type,
                    state=state,
                    base_wounds=shortfall,
                    additional_wounds=request.additional_profile_wounds,
                    negation_options=request.wound_negation_options,
                    target_id=request.target_id,
                    living_profile_harm=request.living_profile_harm,
                ), rng, decisions=decisions,
            )
            state = profile_wound.state
            familiar_destruction=profile_wound.familiar_destruction
            if profile_wound.negated_by_rule_id is not None:
                follow_ups.append(ConsumeWoundNegationRequest(request.id, profile_wound.negated_by_rule_id))
            if profile_wound.wounds_inflicted > 0:
                follow_ups.append(profile_wound.state_change)

    deferred_failure_exposure = None
    if pending_character_wound is not None or deferred_character_wound is not None:
        failure_conditions = ()
        condition_applications = ()
        deferred_failure_exposure = request.exposure
    else:
        (
            state,
            failure_conditions,
            condition_applications,
        ) = _apply_failure_conditions(
            request.id,
            state,
            request.exposure.failure_conditions,
            request.exposure.repeated_condition_replacements,
            request.exposure.rule_id,
            request.exposure.classification,
        )
    applied_rule_ids = tuple(
        dict.fromkeys(
            (
                request.exposure.rule_id,
                *((FAMILIAR_COMBATANT_RULE_ID,) if familiar_destruction is not None else ()),
                *(
                    rule_id
                    for application in condition_applications
                    for rule_id in application.applied_rule_ids
                ),
            )
        )
    )
    return HazardResolutionResult(
        request_id=request.id,
        state=state,
        avoided=False,
        successes=successes,
        rating=rating,
        shortfall=shortfall,
        character_wound=character_wound,
        wound_effect=wound_effect,
        profile_wound=profile_wound,
        failure_conditions=failure_conditions,
        follow_ups=tuple(follow_ups),
        applied_rule_ids=applied_rule_ids,
        condition_applications=condition_applications,
        pending_character_wound=pending_character_wound,
        deferred_character_wound=deferred_character_wound,
        familiar_destruction=familiar_destruction,
        deferred_failure_exposure=deferred_failure_exposure,
        talisman_protection=protection,
    )


def apply_hazard_character_wound_completion(
    result: HazardResolutionResult,
    completion: CharacterWoundLifecycleCompletionResult,
) -> HazardResolutionResult:
    """Commit a pending Wound before applying the Hazard failure effects."""
    if result.pending_character_wound is None:
        raise ValueError("Hazard result has no pending character Wound")
    if result.deferred_failure_exposure is None:
        raise ValueError("Hazard result has no deferred failure exposure")
    if completion.source_request.roll != result.pending_character_wound:
        raise ValueError("Wound completion belongs to another Hazard result")
    if completion.previous_state != result.state:
        raise ValueError("Hazard Wound completion used a stale target state")
    exposure = result.deferred_failure_exposure
    state, conditions, applications = _apply_failure_conditions(
        result.request_id,
        completion.state,
        exposure.failure_conditions,
        exposure.repeated_condition_replacements,
        exposure.rule_id,
        exposure.classification,
    )
    follow_ups = list(result.follow_ups)
    if completion.wound_effect is not None:
        follow_ups.extend(completion.wound_effect.follow_ups)
    applied_rule_ids = tuple(
        dict.fromkeys(
            (
                *result.applied_rule_ids,
                *(
                    rule_id
                    for application in applications
                    for rule_id in application.applied_rule_ids
                ),
            )
        )
    )
    return HazardResolutionResult(
        request_id=result.request_id,
        state=state,
        avoided=result.avoided,
        successes=result.successes,
        rating=result.rating,
        shortfall=result.shortfall,
        character_wound=result.character_wound,
        wound_effect=completion.wound_effect,
        profile_wound=result.profile_wound,
        failure_conditions=conditions,
        follow_ups=tuple(follow_ups),
        applied_rule_ids=applied_rule_ids,
        condition_applications=applications,
        pending_character_wound=None,
        deferred_failure_exposure=None,
        character_wound_completion=completion,
        talisman_protection=result.talisman_protection,
    )


def _apply_failure_conditions(
    request_id: str,
    state: TargetInjuryState,
    failure_conditions: tuple[Condition, ...],
    replacements: tuple[RepeatedConditionReplacement, ...],
    source_rule_id: str,
    classification: EffectClassification,
) -> tuple[
    TargetInjuryState,
    tuple[Condition, ...],
    tuple[ConditionApplicationResult, ...],
]:
    replacement_by_condition = {
        replacement.condition: replacement for replacement in replacements
    }
    applied_conditions: list[Condition] = []
    applications: list[ConditionApplicationResult] = []
    for index, condition in enumerate(failure_conditions):
        replacement = replacement_by_condition.get(condition)
        if replacement is not None and state.conditions.has(condition):
            applied_condition = replacement.replacement
            application_rule_id = replacement.rule_id
        else:
            applied_condition = condition
            application_rule_id = source_rule_id
        application = resolve_condition_application(
            ConditionApplicationRequest(
                id=(
                    f"{request_id}:failure-condition:{index}:"
                    f"{applied_condition.value}"
                ),
                state=state.conditions,
                condition=applied_condition,
                source_rule_id=application_rule_id,
                classification=classification,
            )
        )
        state = _with_condition_state(state, application.state)
        applied_conditions.append(applied_condition)
        applications.append(application)
    return state, tuple(applied_conditions), tuple(applications)


def _with_condition_state(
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
