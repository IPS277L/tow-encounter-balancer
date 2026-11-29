"""Canonical tabular Wound effects from the actual accepted completion."""

from dataclasses import replace
from towr.domain._pc_heavy_wound_projection import heavy_wound_effect
from towr.domain._pc_projection_common import _same
from towr.domain.condition_models import Condition
from towr.domain.injury_models import (
    WoundConditionEffect, WoundConsequence, WoundConsequenceRequest, WoundEffectDuration,
    WoundEnduranceFailure, WoundEnduranceTestRequest, WoundRestriction, WoundRestrictionEffect,
)


def _canonical_wound_effect(completion):
    roll = completion.source_request.roll
    raw = roll.wound_result
    request = raw.effect_request
    wound = raw.state.wounds[-1]
    current = completion.source_request.current_state
    effects = list(current.active_wound_effects)
    conditions = current.conditions
    followups = ()
    total = wound.table_total
    if total in (4,5,7):
        failure = {4:WoundEnduranceFailure.DROP_RANDOM_HAND_ITEM,5:WoundEnduranceFailure.FALL_PRONE,
            7:WoundEnduranceFailure.BLINDED_UNTIL_END_OF_NEXT_TURN}[total]
        followups = (WoundEnduranceTestRequest(request.id+':endurance',wound.sequence,wound.entry_id,failure,request.rule_id),)
    elif total == 6:
        effects.append(WoundConditionEffect(wound.sequence,Condition.DRAINED,WoundEffectDuration.END_OF_NEXT_TURN))
        conditions = conditions.with_condition(Condition.DRAINED)
    elif total == 8:
        effects.append(WoundRestrictionEffect(wound.sequence,WoundRestriction.CANNOT_AIM,WoundEffectDuration.UNTIL_TREATED))
        followups = (WoundConsequenceRequest(wound.sequence,WoundConsequence.DROP_RANDOM_HAND_ITEM,request.rule_id),)
    elif total == 9:
        effects.extend((WoundConditionEffect(wound.sequence,Condition.PRONE,WoundEffectDuration.UNTIL_REMOVED),
            WoundRestrictionEffect(wound.sequence,WoundRestriction.MOVEMENT_IS_DIFFICULT_TERRAIN,WoundEffectDuration.UNTIL_TREATED)))
        conditions = conditions.with_condition(Condition.PRONE)
    elif total == 10:
        effects.extend((WoundConditionEffect(wound.sequence,Condition.DRAINED,WoundEffectDuration.UNTIL_TREATED),
            WoundRestrictionEffect(wound.sequence,WoundRestriction.NEXT_TEST_IS_GRIM,WoundEffectDuration.NEXT_TEST)))
        conditions = conditions.with_condition(Condition.DRAINED)
    elif 11 <= total <= 23:
        expected,followups = heavy_wound_effect(replace(raw,state=current),request)
        effect = completion.wound_effect
        replace(effect.request)
        for follow_up in effect.follow_ups:
            replace(follow_up)
        _same((effect.request,effect.state,effect.follow_ups),(request,expected,followups),
            'heavy PC Wound completion changed its exact effects/follow-ups')
        return
    wounds = (*raw.state.wounds[:-1],replace(wound,effect_resolved=True))
    expected = replace(current,wounds=wounds,conditions=conditions,active_wound_effects=tuple(effects))
    effect = completion.wound_effect
    replace(effect.request)
    for follow_up in effect.follow_ups:
        replace(follow_up)
    _same((effect.request,effect.state,effect.follow_ups),(request,expected,followups),
        'PC Wound completion has forged immediate effects/follow-ups')

