from __future__ import annotations

from dataclasses import replace

from towr.domain.action_execution_models import (
    AttackActionExecutionRequest,
    AttackActionExecutionResult,
)
from towr.domain.turn_models import (
    ActionExecutionReceipt,
    CombatActionKind,
    ManoeuvreKind,
)
from towr.domain.resolution_models import ResolutionResult
from towr.rules.dice import RandomSource
from towr.rules.kernel import ResolutionDecisionProvider, resolve_kernel_attack


ATTACK_ACTION_EXECUTION_RULE_ID = "RULE-COMBAT-004:attack-action-execution"


def execute_attack_action(
    request: AttackActionExecutionRequest,
    rng: RandomSource,
    *,
    decisions: ResolutionDecisionProvider | None = None,
) -> AttackActionExecutionResult:
    """Execute one reserved Attack slot through the existing K1 kernel."""
    _validate_attack_action_slot(request)
    resolution = resolve_kernel_attack(
        request.kernel_request,
        rng,
        decisions=decisions,
    )
    return _complete_attack_action(request, resolution)


def _validate_attack_action_slot(request: AttackActionExecutionRequest) -> None:
    """The same slot admission for ordinary and source-bound phased Attack."""
    turn = request.state.active_turn
    if turn is None:
        raise ValueError("an active combat turn is required")
    if turn.actor_id != request.actor_id:
        raise ValueError("the attack actor does not own the active turn")
    if request.slot_index > len(turn.action_slots):
        raise ValueError("the requested action slot has not been reserved")
    earlier_slots = turn.action_slots[: request.slot_index - 1]
    if any(not slot.closed for slot in earlier_slots):
        raise ValueError("earlier action slots must be executed first")

    slot = turn.action_slots[request.slot_index - 1]
    if slot.fight_as_one is not None:
        replace(slot);replace(request.state)
        grant=slot.fight_as_one
        if request.target_id!=grant.target_id or request.actor_id!=grant.actor_id or request.mount_attacker is None:
            raise ValueError('Fight As One must execute its actual granted natural mount Attack and other target')
    if slot.duellist_blades is not None:
        replace(turn)
        replace(request.state)
        if type(request.target_id) is not str:
            raise TypeError('Duellist Attack requires its exact target ID')
        if request.target_id != slot.duellist_blades.target_id:
            raise ValueError('Duellist Attack requires its granted target')
    if slot.crown_of_antlers is not None:
        replace(turn)
        replace(request.state)
        if type(request.target_id) is not str:
            raise TypeError('Crown Attack requires its exact target ID')
        if request.target_id != slot.crown_of_antlers.target_id:
            raise ValueError('Crown Attack requires its granted same target')
    if slot.declaration.kind is CombatActionKind.ATTACK:
        if request.charge_movement is not None:
            raise ValueError('a Charge movement cannot grant an ordinary Attack slot')
    elif (slot.declaration.kind is CombatActionKind.MANOEUVRE
            and slot.declaration.manoeuvre is ManoeuvreKind.CHARGE):
        if request.charge_movement is None:
            raise ValueError('a Charge attack requires its completed source-bound movement phase')
        replace(request)
    else:
        raise ValueError("only an Attack or proven Charge attack can use this executor")
    if slot.closed:
        raise ValueError("the Attack action slot has already been executed")
    if slot.enduring_strength is not None and request.target_id != slot.enduring_strength.target_id:
        raise ValueError("Enduring Strength Attack requires its granted different target")
    if slot.furious_charge is not None and request.target_id != slot.furious_charge.target_id:
        raise ValueError('Furious Charge Attack requires its granted different Close target')


def _complete_attack_action(
    request: AttackActionExecutionRequest, resolution: ResolutionResult,
) -> AttackActionExecutionResult:
    """Publish one receipt after consequences, without re-executing the Test."""
    if resolution.request_id != request.kernel_request.id:
        raise ValueError("kernel result does not belong to the attack request")
    turn = request.state.active_turn
    slot = turn.action_slots[request.slot_index - 1]
    executed_slot = replace(
        slot,
        execution=ActionExecutionReceipt(
            id=request.id,
            executor_rule_id=ATTACK_ACTION_EXECUTION_RULE_ID,
            source_request_id=request.kernel_request.id,
            result_request_id=resolution.request_id,
            actor_id=request.actor_id,
            round_number=request.state.round_number,
            slot_index=slot.index,
            declaration=slot.declaration,
        ),
    )
    updated_slots = tuple(
        executed_slot if item.index == request.slot_index else item
        for item in turn.action_slots
    )
    updated_turn = replace(turn, action_slots=updated_slots)
    updated_state = replace(request.state, active_turn=updated_turn)

    return AttackActionExecutionResult(
        request_id=request.id,
        actor_id=request.actor_id,
        target_id=request.target_id,
        slot_index=request.slot_index,
        previous_state=request.state,
        state=updated_state,
        slot=executed_slot,
        resolution=resolution,
        applied_rule_ids=(ATTACK_ACTION_EXECUTION_RULE_ID,),
    )
