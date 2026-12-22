"""Resolve the actual Short Size Stealth and Awareness Tests."""
from dataclasses import replace

from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof, build_short_size_hiding
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test
from towr.rules.move_quietly_resolution import complete_move_quietly, prepare_move_quietly
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.test_resolution import resolve_test


def execute_short_size_hiding(state, rng, decisions):
    request = build_short_size_hiding(state)
    if request is None:
        return None
    slot, movement = prepare_move_quietly(request)

    def roll(actor, skill, test):
        if actor in state.source.pc_activation_order:
            return resolve_pc_test(state, actor, skill, test, rng, decisions)
        return resolve_test(test, rng, decisions=decisions), None, None, test

    stealth, decline, glorious, initiator = roll(request.actor_id, Skill.STEALTH, request.opposed_test.initiator)
    observer = request.selected_observer
    awareness, opposition_decline, opposition_glorious, opponent = roll(
        observer.entity_id if observer.hunting_bird is None else observer.hunting_bird.actor_id,
        observer.awareness_skill, request.opposed_test.opponent)
    observers = tuple(replace(row,awareness_test=opponent) if row.entity_id == observer.entity_id else row
        for row in request.observers)
    effective = replace(request, observers=observers,
        opposed_test=replace(request.opposed_test, initiator=initiator, opponent=opponent))
    opposed = complete_opposed_test(effective.opposed_test, stealth, awareness)
    result = complete_move_quietly(effective, opposed, slot, movement)
    return PcShortSizeHidingProof(request, result, decline, glorious, opposition_decline, opposition_glorious,
        state.battlefield)
