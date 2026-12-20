"""Resolve one ordinary Scrutinise action with actual Test/Fate receipts."""
from dataclasses import replace

from towr.domain.pc_scrutiny_models import (
    PcScrutinyProof, prepare_pc_scrutiny, scrutiny_apparent_foe, scrutiny_closed_clock, _source,
)
from towr.rules.scrutiny_resolution import resolve_scrutiny


def execute_pc_scrutiny(state, rng, decisions):
    request = prepare_pc_scrutiny(state)
    if request is None:
        return None
    effective = request
    values = []
    for actor, skill, test in ((request.actor_id, request.opportunity.skill, request.actor_test),
            (request.opportunity.target_id, request.opposition_skill, request.opposition_test)):
        if test is None:
            values.append((None, None, None))
            continue
        if actor in state.source.pc_activation_order:
            from towr.engine.pc_test_execution import resolve_pc_test
            result, decline, glorious, actual = resolve_pc_test(state, actor, skill, test, rng, decisions)
        else:
            from towr.rules.test_resolution import resolve_test
            result, decline, glorious, actual = resolve_test(test, rng, decisions=decisions), None, None, test
        values.append((result, decline, glorious))
        effective = replace(effective, **{'actor_test' if actor == request.actor_id else 'opposition_test': actual})
    result = resolve_scrutiny(effective, values[0][0], values[1][0])
    before, after, receipt = scrutiny_closed_clock(state, effective)
    from towr.domain.pc_social_expectation_models import pc_social_standing
    opportunity = request.opportunity
    standing = pc_social_standing(state,request.actor_id,opportunity.target_id,opportunity.id,opportunity.skill)
    return PcScrutinyProof(request, result, before, after, receipt, _source(state, request.actor_id)[1],
        values[0][1], values[0][2], values[1][1], values[1][2],standing,
        apparent_foe_reference_id=scrutiny_apparent_foe(state,result))
