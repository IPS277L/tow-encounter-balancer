"""Resolve the committed post-benefit Leadership Test, without another action."""
from dataclasses import replace

from towr.domain.pc_hold_line_models import (
    PcHoldLineProof, pending_pc_hold_line_recover, build_pc_hold_line_request, _canonical_frame,
)
from towr.domain.test_models import Skill
from towr.rules.hold_the_line_resolution import resolve_hold_the_line
from towr.rules.test_resolution import resolve_test


def resolve_pc_hold_line(state,rng,decisions):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    pending=pending_pc_hold_line_recover(state)
    if pending is None:return None
    request=build_pc_hold_line_request(state)
    if request is None:return PcHoldLineProof(_canonical_frame(state),pending[0],None)
    decline=glorious=None
    if request.actor_id in state.source.pc_activation_order:
        from towr.engine.pc_test_execution import resolve_pc_test
        result,decline,glorious,effective=resolve_pc_test(
            state,request.actor_id,Skill.LEADERSHIP,request.leadership_test,rng,decisions)
        request=replace(request,leadership_test=effective)
    else:result=resolve_test(request.leadership_test,rng,decisions=decisions)
    return PcHoldLineProof(_canonical_frame(state),pending[0],resolve_hold_the_line(request,result),decline,glorious)
