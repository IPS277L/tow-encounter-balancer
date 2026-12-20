"""Resolve the actual paid Awareness Test through the common Test owner."""
from towr.domain.pc_crystal_ball_models import crystal_ball_test, complete_crystal_ball_study
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.test_resolution import resolve_test


def execute_crystal_ball_study(state,rng,decisions):
    actor = state.round_state.active_turn.actor_id
    test = crystal_ball_test(state)
    if actor in state.source.pc_activation_order:
        result,decline,glorious,test = resolve_pc_test(state,actor,Skill.AWARENESS,test,rng,decisions,allow_honour=False)
    else:
        result,decline,glorious = resolve_test(test,rng,decisions=decisions),None,None
    return complete_crystal_ball_study(state,test,result,decline,glorious)
