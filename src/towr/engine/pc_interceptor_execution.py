"""One actual priority Interceptor phase; ordinary clock remains untouched."""
from towr.domain.pc_interceptor_models import (
    _canonical,new_interceptor_trigger,PcInterceptorOpenProof,PcInterceptorDecisionProof,
    PcInterceptorAdvanceProof,PcInterceptorEndProof,interceptor_actor_finished,build_pc_interceptor_strike,
)


def resolve_pc_interceptor(state,rng,decisions):
    # Own impact consequences and real crossings settle before another phase.
    if state.pending_wound is not None or state.magic_pending is not None:return None
    trigger=new_interceptor_trigger(state)
    if trigger is not None:return PcInterceptorOpenProof(_canonical(state))
    if not state.interceptions or state.pending:return None
    window=state.interceptions[-1]
    if window.cursor==len(window.candidates):return PcInterceptorEndProof(_canonical(state))
    if window.commit_id is None:return PcInterceptorDecisionProof(_canonical(state))
    from towr.domain.pc_interceptor_movement_models import (
        build_interceptor_segment,PcInterceptorMovementProof,interceptor_terrain_test,PcInterceptorTerrainProof,
        interceptor_route_pending,
    )
    if window.movement_id is None:
        from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
        source=_canonical(state)
        return PcInterceptorMovementProof(source,execute_pc_portal_segment(build_interceptor_segment(source),rng,decisions))
    # The common water owner resolves real exposure, Wounds and retained
    # route phases. This window cannot advance or strike past that prefix.
    if interceptor_route_pending(state):return None
    test=interceptor_terrain_test(state)
    if test is not None:
        from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
        source=_canonical(state)
        return PcInterceptorTerrainProof(source,resolve_pc_prayer_test(source,interceptor_terrain_test(source),rng,decisions))
    strike=build_pc_interceptor_strike(state)
    if strike is not None:
        from towr.engine.pc_free_strike_execution import execute_immediate_strike
        return execute_immediate_strike(state,*strike,rng,decisions)
    if interceptor_actor_finished(state):return PcInterceptorAdvanceProof(_canonical(state))
    return None
