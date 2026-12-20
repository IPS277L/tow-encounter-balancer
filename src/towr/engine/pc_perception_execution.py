"""Execute real exceptional perception Tests with explicit RNG and resource owners."""
from dataclasses import replace

from towr.domain.perception_models import PerceptionResult
from towr.domain.pc_perception_models import (
    PcPerceptionProof, prepare_pc_perception, perception_closed_clock, _perception_source,
    perception_apparent_foe,
)
from towr.domain.test_models import Skill


def execute_pc_perception(state, rng, decisions, *, incidental=False):
    request=prepare_pc_perception(state,incidental=incidental)
    if request is None:
        return None
    effective=request
    values=[]
    for actor,skill,test in ((request.actor_id,Skill.AWARENESS,request.actor_test),
            (request.opportunity.target_id,request.opposition_skill,request.opposition_test)):
        if test is None:
            values.append((None,None,None))
            continue
        if actor in state.source.pc_activation_order:
            from towr.engine.pc_test_execution import resolve_pc_test
            result,decline,glorious,actual=resolve_pc_test(state,actor,skill,test,rng,decisions)
        else:
            from towr.rules.test_resolution import resolve_test
            result,decline,glorious,actual=resolve_test(test,rng,decisions=decisions),None,None,test
        values.append((result,decline,glorious))
        effective=replace(effective,**{'actor_test' if actor==request.actor_id else 'opposition_test':actual})
    result=PerceptionResult(effective,values[0][0],values[1][0])
    before,after,receipt=perception_closed_clock(state,effective)
    return PcPerceptionProof(request,result,_perception_source(state,request.actor_id)[1],before,after,receipt,
        values[0][1],values[0][2],values[1][1],values[1][2],
        apparent_foe_reference_id=perception_apparent_foe(state,result))
