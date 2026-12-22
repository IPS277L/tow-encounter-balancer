"""One actual own-turn step towards an accepted finite beast command."""
from towr.domain.pc_beast_command_models import (pc_beast_command,expected_beast_departure,
    expected_beast_command_completion,pc_beast_selected_action)
from towr.domain.pc_beast_movement_models import build_beast_movement,execute_beast_movement
from towr.domain.turn_models import CombatActionKind


def resolve_pc_beast_preparation(state,rng,decisions):
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots or pc_beast_command(state,turn.actor_id) is None:return None
    completion=expected_beast_command_completion(state,turn.actor_id)
    if completion is not None:return completion
    from towr.domain.pc_beast_movement_models import build_beast_exit_path
    exit_path=build_beast_exit_path(state)
    if exit_path is not None:
        from towr.domain.pc_portal_prayer_models import build_pc_portal_movement,execute_pc_portal_movement
        return execute_pc_portal_movement(build_pc_portal_movement(state,exit_path),rng,decisions)
    departure=expected_beast_departure(state)
    if departure is not None:return departure
    intent=build_beast_movement(state)
    if intent is None:return None
    from towr.domain.pc_portal_prayer_models import (pc_portal_touches_route,
        build_pc_portal_movement,execute_pc_portal_movement)
    if pc_portal_touches_route(state,intent.actor_id,intent.traversed_zone_ids):
        return execute_pc_portal_movement(build_pc_portal_movement(state,intent),rng,decisions)
    return execute_beast_movement(intent)


def resolve_pc_beast_reserved(state,rng,decisions):
    turn=state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
            or pc_beast_command(state,turn.actor_id) is None):return None
    kind=pc_beast_selected_action(state)
    if kind is CombatActionKind.MANOEUVRE:
        from towr.domain.turn_models import ManoeuvreKind
        if turn.action_slots[-1].declaration.manoeuvre is ManoeuvreKind.CHARGE:
            from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
            from towr.engine.pc_action_execution import _resolve_manoeuvre_step,_resolve_attack_step
            return (_resolve_manoeuvre_step(state,rng,decisions) if current_pc_charge(state,turn.actor_id) is None
                else _resolve_attack_step(state,rng,decisions))
        intent=build_beast_movement(state,run=True)
        if intent is None:raise ValueError('reserved beast Run lost its actual goal route')
        from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
        if pc_portal_touches_route(state,intent.actor_id,intent.traversed_zone_ids):
            from towr.domain.pc_portal_manoeuvre_models import build_pc_portal_manoeuvre,execute_pc_portal_manoeuvre
            return execute_pc_portal_manoeuvre(build_pc_portal_manoeuvre(state,intent.request),rng,decisions)
        return execute_beast_movement(intent)
    from towr.engine.pc_action_execution import _resolve_attack_step,_resolve_recover_step,_resolve_reload_step
    if kind is CombatActionKind.ATTACK:return _resolve_attack_step(state,rng,decisions)
    if kind is CombatActionKind.RECOVER:return _resolve_recover_step(state,rng,decisions)
    if kind is CombatActionKind.IMPROVISE:return _resolve_reload_step(state,rng,decisions)
    raise ValueError('beast command cannot invent another action kind')
