"""Use the caster's ordinary Leadership Test and action receipt."""
from dataclasses import replace

from towr.domain.pc_earth_spirit_models import (
    build_earth_spirit_leadership, completed_earth_spirit_order, selected_earth_spirit_order,
)
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.skill_improvise_resolution import complete_skill_improvise, prepare_skill_improvise
from towr.rules.test_resolution import resolve_test


def execute_earth_spirit_order(state,rng,decisions):
    selected = selected_earth_spirit_order(state,paid=True)
    if selected is None:
        raise ValueError('reserved Earth Spirit command requires its actual active summon and order')
    order, spirit = selected
    request = build_earth_spirit_leadership(state,order)
    slot = prepare_skill_improvise(request)
    if order.actor_id in state.source.pc_activation_order:
        roll, decline, glorious, test = resolve_pc_test(state,order.actor_id,Skill.LEADERSHIP,
            request.test,rng,decisions)
    else:
        roll, decline, glorious, test = resolve_test(request.test,rng,decisions=decisions), None, None, request.test
    execution = complete_skill_improvise(replace(request,test=test),roll,slot)
    return completed_earth_spirit_order(state,order,spirit,execution,decline,glorious)
