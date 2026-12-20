"""Roll only the Tests bound to the actual live necromantic item."""
from dataclasses import replace

from towr.domain.pc_screaming_skull_models import (
    PcSkullAttackProof, complete_skull_strike, prepare_skull_attack, selected_skull_order,
    selected_skull_strike, skull_strike_test,
)
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.test_resolution import resolve_test


def execute_skull_order(state, rng, decisions):
    selected = selected_skull_order(state)
    if selected is None:
        return None
    order, item, _ = selected
    request, skill = prepare_skull_attack(state, selected)
    attack = resolve_test(request.attacker_test, rng, decisions=decisions)
    defence = decline = glorious = None
    if request.defender_test is not None:
        if order.target_id in state.source.pc_activation_order:
            defence, decline, glorious, test = resolve_pc_test(
                state, order.target_id, skill, request.defender_test, rng, decisions)
            request = replace(request, defender_test=test)
        else:
            defence = resolve_test(request.defender_test, rng, decisions=decisions)
    result = _resolve_attack_after_tests(request, attack, defence)
    return PcSkullAttackProof(order, item, request, result, decline, glorious)


def execute_skull_strike(state, rng, decisions):
    selected = selected_skull_strike(state)
    if selected is None:
        return None
    offer, _, _, use = selected
    test = skull_strike_test(state, selected)
    decline = glorious = None
    if offer.actor_id in state.source.pc_activation_order:
        result, decline, glorious, test = resolve_pc_test(
            state, offer.actor_id, use.skill, test, rng, decisions, allow_honour=False)
    else:
        result = resolve_test(test, rng, decisions=decisions)
    return complete_skull_strike(state, selected, test, result, decline, glorious)
