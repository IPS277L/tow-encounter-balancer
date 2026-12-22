"""Orchestrate admitted phases; own the sole native state, journal and final result."""

from towr.domain.pc_weighted_net_models import complete_weighted_net_equipment_proof
from towr.domain.pc_melee_result_models import (
    PcMeleeScenarioResult,
    PcMeleeState,
    PcMeleeStep,
    initial_pc_melee_state,
    project_pc_melee_step,
    validate_pc_melee_state_shape,
    validate_pc_melee_source_types,
)
from towr.rules.dice import RandomSource
from towr.engine.pc_test_execution import (
    PcCombatDecisions as _Decisions,
    decline_pc_fate as _decline,
    resolve_pc_test as _resolve_pc_test,
)
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_turn_completion import resolve_pc_turn_end
from towr.engine.pc_action_preparation import ActionPreparationOutcome, prepare_pc_action
from towr.engine.pc_phase_results import PcEncounterStop
from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
from towr.engine.pc_wave_execution import resolve_pc_wave_step
from towr.engine.pc_round_execution import resolve_pc_round_step
from towr.engine.pc_extra_action_execution import resolve_pc_extra_step


def apply_pc_melee_step(current: PcMeleeState, step: PcMeleeStep) -> PcMeleeState:
    """Apply only a fully source-bound, canonical journal step, once."""
    if not isinstance(current,PcMeleeState) or not isinstance(step,PcMeleeStep):
        raise TypeError('PC application requires typed current owner and step')
    validate_pc_melee_state_shape(current)
    validate_pc_melee_state_shape(step.source)
    validate_pc_melee_state_shape(step.state)
    # Reconstruct the actual prefix. Equal injury/clock snapshots alone do not
    # establish membership in this encounter's history.
    expected = initial_pc_melee_state(current.source)
    faith_steps = {record.after_step_count: record for record in current.faith_combat_steps}
    for index, proof in enumerate(current.history):
        expected = project_pc_melee_step(expected,faith_steps.get(index,proof))
    if current != expected or step.source != current:
        raise ValueError('PC step is replayed, detached or belongs to a stale owner')
    validate_pc_melee_source_types(step.source,expected)
    projected = project_pc_melee_step(current,step.proof)
    if step.state != projected:
        raise ValueError('PC step state has been forged')
    validate_pc_melee_source_types(step.state,projected)
    return projected


def run_pc_melee_scenario(scenario, rng: RandomSource) -> PcMeleeScenarioResult:
    """Diagnostic execution with full frames and independent cold result audit."""
    state = initial_pc_melee_state(scenario)
    steps = []
    def consume(before,proof):
        step = complete_pc_melee_step(before,proof)
        steps.append(step)
        return step.state
    def complete(after,stop,aftermath):
        return PcMeleeScenarioResult(scenario,tuple(steps),stop.outcome,stop.unsupported,aftermath=aftermath)
    return _run_pc_melee_loop(state,rng,consume,complete)


def complete_pc_equipment_proof(state,proof):
    """Bind the same physical receipts in diagnostic and prepared execution."""
    proof = complete_weighted_net_equipment_proof(state,proof)
    from towr.domain.pc_tool_models import complete_pc_tool_equipment_proof
    from towr.domain.pc_npc_champion_models import complete_npc_champion_equipment_proof
    proof = complete_pc_tool_equipment_proof(state,proof)
    return complete_npc_champion_equipment_proof(state,proof)


def complete_pc_melee_step(before,proof):
    """One canonical commit seam for diagnostic and full-source Faith trials."""
    proof=complete_pc_equipment_proof(before,proof)
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    if pc_uses_faith_journal(before):
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof,faith_combat_proof_types
        if type(proof) in faith_combat_proof_types():proof=PcFaithCombatProof(before,proof)
    return PcMeleeStep(before,proof)


def _run_pc_melee_loop(state,rng,consume,complete):
    """Shared phase order and RNG for both state owners; no alternate rule loop."""
    from towr.domain.pc_oath_models import LadyWoundDecisions
    decisions = LadyWoundDecisions(_Decisions())
    while True:
        decisions.bind_oath_state(state)
        from towr.domain.pc_glamourweave_models import pending_glamourweave, GlamourAttackKind, selected_glamour_strike
        glamour = pending_glamourweave(state)
        if glamour is not None:
            if glamour.kind is GlamourAttackKind.ORDINARY:
                proof = resolve_reserved_pc_step(state,rng,decisions)
            else:
                from towr.engine.pc_free_strike_execution import execute_immediate_strike, execute_demigryph_strike
                selected = selected_glamour_strike(state,glamour.kind)
                if selected is None:
                    raise ValueError('committed Glamourweave lost its real strike')
                execute = execute_demigryph_strike if glamour.kind is GlamourAttackKind.DEMIGRYPH else execute_immediate_strike
                proof = execute(state,*selected,rng,decisions)
            state = consume(state,proof)
            continue
        control = None
        from towr.engine.pc_faith_reactions import resolve_pc_beast_completion
        for resolver in (resolve_pc_reaction_step, resolve_pending_pc_step, resolve_pc_wave_step, resolve_pc_beast_completion, resolve_pc_round_step):
            control = resolver(state, rng, decisions)
            if control is not None:
                break
        if isinstance(control, PcEncounterStop):
            from towr.engine.pc_aftermath_execution import resolve_pc_aftermath
            aftermath = resolve_pc_aftermath(state, control.outcome, rng, decisions)
            return complete(state,control,aftermath)
        if control is not None:
            state = consume(state,control)
            continue
        turn = state.round_state.active_turn
        from towr.domain.pc_beast_command_models import pending_beast_departure
        if not turn.action_slots and pending_beast_departure(state,turn.actor_id) is not None:
            state = consume(state,resolve_pc_turn_end(state,rng,decisions))
            continue
        from towr.domain.pc_bray_magic_models import devolved
        from towr.domain.pc_bilocation_combat import active_bilocation_channel
        if not turn.action_slots and active_bilocation_channel(state) is None and devolved(state,turn.actor_id):
            state=consume(state,resolve_pc_turn_end(state,rng,decisions))
            continue
        from towr.engine.pc_beast_execution import resolve_pc_beast_preparation
        beast = resolve_pc_beast_preparation(state, rng, decisions)
        if beast is not None:
            state = consume(state, beast)
            continue
        from towr.engine.pc_faith_actions import resolve_pc_faith_action
        faith = resolve_pc_faith_action(state, rng, decisions, free_only=bool(turn.action_slots))
        if faith is not None:
            state = consume(state, faith)
            continue
        if not turn.action_slots:
            preparation = prepare_pc_action(state)
            if preparation is ActionPreparationOutcome.END_TURN:
                state = consume(state,resolve_pc_turn_end(state, rng, decisions))
            else:
                from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
                if type(preparation) is PcBattlefieldMoveProof:
                    from towr.domain.pc_bilocation_combat import current_bilocation_target
                    from towr.domain.pc_portal_prayer_models import (
                        build_pc_portal_movement, execute_pc_portal_movement, pc_portal_touches_route,
                    )
                    actor = preparation.actor_id
                    route = () if preparation.movement_request is None else preparation.movement_request.traversed_zone_ids
                    from towr.domain.pc_fascinating_rift_models import active_fascinating_rift
                    if ((current_bilocation_target(state,actor) is not None
                            or active_fascinating_rift(state,actor,preparation.target_id) is not None)
                            and pc_portal_touches_route(state,actor,route)):
                        preparation = execute_pc_portal_movement(build_pc_portal_movement(state,preparation),rng,decisions)
                state = consume(state,preparation)
            continue
        if not turn.action_slots[-1].closed:
            state = consume(state,resolve_reserved_pc_step(state, rng, decisions))
            continue
        from towr.domain.pc_pit_of_despair_models import PIT_ESCAPE
        if turn.action_slots[-1].declaration == PIT_ESCAPE:
            state = consume(state,resolve_pc_turn_end(state,rng,decisions))
            continue
        extra = resolve_pc_extra_step(state, rng, decisions)
        state = consume(state,extra if extra is not None else resolve_pc_turn_end(state, rng, decisions))
