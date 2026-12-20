from __future__ import annotations

from dataclasses import replace

from towr.domain.condition_models import (
    ConditionApplicationRequest,
    ConditionApplicationResult,
    EffectApplicationRequest,
    magical_ignition,
)
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.resolution_models import (
    ConditionAfterGiveGroundRequest,
    ConditionAfterGiveGroundResult,
    TargetInjuryState,
)
from towr.rules.effect_resolution import resolve_effect_application


def resolve_condition_application(
    request: ConditionApplicationRequest,
) -> ConditionApplicationResult:
    was_already_present = request.state.has(request.condition)
    immunity = request.state.immunity(request.condition)
    if immunity is not None:
        return ConditionApplicationResult(request.id, request.state, request.condition,
            was_already_present, True, request.source_rule_id, immunity.rule_id, (immunity.rule_id,))
    from towr.domain.condition_models import Condition, EffectClassification
    magical_fire = magical_ignition(request.source_rule_id)
    classification = (EffectClassification.MUNDANE_FIRE
        if request.condition is Condition.ABLAZE and not magical_fire else request.classification)
    effect = resolve_effect_application(
        EffectApplicationRequest(
            id=request.id,
            source_rule_id=request.source_rule_id,
            classification=classification,
            immunities=request.immunities,
        )
    )
    if effect.blocked:
        return ConditionApplicationResult(
            request_id=request.id,
            state=request.state,
            condition=request.condition,
            was_already_present=was_already_present,
            blocked=True,
            source_rule_id=request.source_rule_id,
            blocked_by_rule_id=effect.blocked_by_rule_id,
            applied_rule_ids=effect.applied_rule_ids,
        )
    return ConditionApplicationResult(
        request_id=request.id,
        state=request.state.with_condition(request.condition,fire_hazard_rating=request.fire_hazard_rating,
            magical_fire=magical_fire),
        condition=request.condition,
        was_already_present=was_already_present,
        blocked=False,
        source_rule_id=request.source_rule_id,
        blocked_by_rule_id=None,
        applied_rule_ids=effect.applied_rule_ids,
    )


def resolve_condition_after_give_ground(
    request: ConditionAfterGiveGroundRequest,
    state: TargetInjuryState,
) -> ConditionAfterGiveGroundResult:
    if not isinstance(state, (CharacterInjuryState, ProfileInjuryState)):
        raise TypeError("state must be a TargetInjuryState")
    application = resolve_condition_application(
        ConditionApplicationRequest(
            id=(
                f"{request.resolution_id}:{request.rule_id}:"
                "after-give-ground-condition"
            ),
            state=state.conditions,
            condition=request.condition,
            source_rule_id=request.rule_id,
            classification=request.classification,
            immunities=request.target_effect_immunities,
        )
    )
    if not application.blocked and request.broken_recovery_threshold > application.state.broken_recovery_threshold:
        application = replace(application, state=replace(application.state,
            broken_recovery_threshold=request.broken_recovery_threshold))
    if isinstance(state, CharacterInjuryState):
        updated_state: TargetInjuryState = CharacterInjuryState(
            wounds=state.wounds,
            conditions=application.state,
            active_wound_effects=state.active_wound_effects,
            dead=state.dead,
        )
    else:
        updated_state = ProfileInjuryState(
            wounds=state.wounds,
            wound_limit=state.wound_limit,
            conditions=application.state,
            defeated=state.defeated,
            defeat_cause=state.defeat_cause,
        )
    return ConditionAfterGiveGroundResult(
        resolution_id=request.resolution_id,
        state=updated_state,
        application=application,
    )
