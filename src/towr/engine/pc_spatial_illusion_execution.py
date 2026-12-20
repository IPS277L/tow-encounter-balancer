"""Resolve the declared interaction with a live illusion using injected dice."""
from towr.domain.pc_spatial_illusion_models import (
    BeastSceneAction, beast_action_test, complete_beast_action, selected_beast_action,
)
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.test_resolution import resolve_test


def execute_beast_action(state,rng,decisions,*,paid):
    selected = selected_beast_action(state,paid=paid)
    if selected is None:
        return None
    offer,beast,use = selected
    test = beast_action_test(state,offer,beast,use)
    result = decline = glorious = None
    if test is not None:
        skill = Skill.AWARENESS if offer.kind is BeastSceneAction.INSPECT else use.skill
        if offer.actor_id in state.source.pc_activation_order:
            result,decline,glorious,test = resolve_pc_test(state,offer.actor_id,skill,test,rng,decisions,allow_honour=False)
        else:
            result = resolve_test(test,rng,decisions=decisions)
    return complete_beast_action(state,offer,beast,use,test,result,decline,glorious)
