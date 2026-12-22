"""Execute the paid Silver Horn Leadership Test and the actual response queue."""
from dataclasses import replace
from towr.domain.pc_silver_horn_models import (
    PcSilverHornActionProof,PcSilverHornTerrainProof,PcSilverHornEndProof,build_silver_horn_action,
    pending_silver_horn,_action_injury,_terrain_request,_next_response,_response,ready_silver_horn_response,
)


def execute_silver_horn_action(state,rng,decisions):
    from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
    from towr.domain.pc_actor_models import pc_actor_injury
    request=build_silver_horn_action(state)
    return PcSilverHornActionProof(request,resolve_pc_prayer_test(state,request.test,rng,decisions),
        pc_actor_injury(state,request.actor_id),_action_injury(state,request))


def expected_silver_horn_step(state,rng,decisions):
    action=pending_silver_horn(state)
    if action is None or not ready_silver_horn_response(state):return None
    terrain=_terrain_request(state,action)
    if terrain is not None:
        from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
        state=canonical_pc_bound_frame(state)
        from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
        effect,request=terrain
        return PcSilverHornTerrainProof(state,effect.id,resolve_pc_prayer_test(state,request,rng,decisions),action.request.rule_id)
    response=_next_response(state,action)
    if response is None:return PcSilverHornEndProof(action.id+':end',action.actor_id)
    proof,request=_response(state,action,*response)
    if request is not None:
        from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
        proof=replace(proof,segment=execute_pc_portal_segment(request,rng,decisions))
    return proof


