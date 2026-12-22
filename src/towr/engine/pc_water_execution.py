"""Execute concrete water work through ordinary Test/Hazard owners."""


def resolve_pc_water_hazard(state,rng,decisions=None):
    from towr.domain.pc_water_hazard_models import (
        expected_pc_water_hazard,water_hazard_completion,water_hazard_resolution_request,
        water_hazard_disposition,PcWaterHazardProof,
    )
    ack=water_hazard_completion(state)
    if ack is not None:return ack
    request=expected_pc_water_hazard(state)
    if request is None:return None
    if request.suppressed:return PcWaterHazardProof(request,None,None)
    actor=request.actor_id
    if actor in state.source.pc_activation_order:
        from towr.engine.pc_test_execution import resolve_pc_test
        test,decline,glorious,_=resolve_pc_test(state,actor,request.fact.avoidance_skill,
            request.avoidance_test,rng,decisions)
    else:
        from towr.rules.test_resolution import resolve_test
        test=resolve_test(request.avoidance_test,rng,decisions=decisions)
        decline=glorious=None
    from towr.rules.hazard_resolution import resolve_hazard
    from towr.domain.pc_oath_models import LadyWoundDecisions
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    result=resolve_hazard(water_hazard_resolution_request(request,test),rng,
        decisions=pc_martyr_decisions(state,LadyWoundDecisions(decisions)))
    return PcWaterHazardProof(request,test,result,decline,glorious,water_hazard_disposition(request,result))


def resolve_pc_water_route(state, rng, decisions=None):
    from towr.domain.pc_water_route_models import (
        PcWaterRouteContinuationProof, pending_pc_water_route,
        prepare_water_continuation, water_continuation_cancelled,
    )
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    pending=pending_pc_water_route(state)
    if pending is None:return None
    index,segment=pending
    if segment.paused_stand_and_shoot:
        from towr.domain.pc_blunderbuss_models import current_pc_blunderbuss_wave
        from towr.domain.pc_cleaving_blow_models import current_cleaving_wave, expected_cleaving_start
        if (current_pc_blunderbuss_wave(state) is not None or current_cleaving_wave(state) is not None
                or expected_cleaving_start(state) is not None):
            return None
        from towr.domain.pc_stand_and_shoot_models import build_stand_and_shoot
        from towr.engine.pc_free_strike_execution import execute_immediate_strike
        shot = build_stand_and_shoot(state)
        if shot is not None:
            return execute_immediate_strike(state, *shot, rng, decisions)
    if water_continuation_cancelled(state,segment,index):return PcWaterRouteContinuationProof(state,index)
    prepared=prepare_water_continuation(state,index,segment)
    return PcWaterRouteContinuationProof(state,index,execute_pc_portal_segment(prepared,rng,decisions))


def resolve_pc_water_rescue(state,rng,decisions=None):
    from towr.domain.pc_water_rescue_models import expected_pc_water_rescue,execute_pc_water_rescue
    request=expected_pc_water_rescue(state)
    return None if request is None else execute_pc_water_rescue(request,rng,decisions)
