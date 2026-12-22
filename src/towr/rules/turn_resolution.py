from __future__ import annotations

from dataclasses import replace

from towr.domain.fate_models import (
    FATE_SECOND_ACTION_RULE_ID,
    FateSecondActionProof,
)
from towr.domain.turn_models import (
    ACTION_BUDGET_RULE_ID,
    ActionSlotGrant,
    CombatActionKind,
    CombatActionSlot,
    CombatActionSlotRequest,
    CombatActionSlotResult,
    CombatRoundAdvanceRequest,
    CombatRoundAdvanceResult,
    CombatRoundState,
    CombatTurnEndRequest,
    CombatTurnEndResult,
    CombatTurnStartRequest,
    CombatTurnStartResult,
    CombatTurnState,
    ManoeuvreKind,
)


COMBAT_TURN_RULE_ID = "RULE-COMBAT-001:rounds-sides-turns"


def start_combat_turn(
    request: CombatTurnStartRequest,
) -> CombatTurnStartResult:
    """Start one chosen participant's complete turn on the current side."""
    state = request.state
    if state.active_turn is not None:
        raise ValueError("another combat turn is already active")
    if state.round_complete:
        raise ValueError("the combat round is already complete")

    participant = state.participant_for(request.actor_id)
    if request.actor_id in state.completed_turn_entity_ids:
        raise ValueError("the participant has already completed this round")
    if request.actor_id in state.excluded_turn_entity_ids:
        raise ValueError("the participant is excluded from this round")
    if participant.entity_id not in state.next_turn_entity_ids:
        raise ValueError("the participant does not belong to the current initiative group or side")

    turn = CombatTurnState(
        actor_id=participant.entity_id,
        side=participant.side,
    )
    updated_state = replace(state, active_turn=turn)
    return CombatTurnStartResult(
        request_id=request.id,
        state=updated_state,
        turn=turn,
        applied_rule_ids=(COMBAT_TURN_RULE_ID,),
    )


def reserve_combat_action_slot(
    request: CombatActionSlotRequest,
    *,
    fate_proof: FateSecondActionProof | None = None,
) -> CombatActionSlotResult:
    """Validate and reserve an action slot without executing the action."""
    if (request.enduring_strength is not None or request.crown_of_antlers is not None
            or request.duellist_blades is not None or request.rapid_reload is not None
            or request.pin_and_tear is not None or request.fight_as_one is not None or request.quick_throw is not None
            or request.furious_charge is not None):
        replace(request)
    turn = request.state.active_turn
    if turn is None:
        raise ValueError("an active combat turn is required")
    if turn.actor_id != request.actor_id:
        raise ValueError("the action actor does not own the active turn")

    slot_count = len(turn.action_slots)
    from towr.domain.talent_fight_as_one_models import FightAsOneThirdActionGrant
    if slot_count>=2 and not (slot_count==2 and type(request.fight_as_one) is FightAsOneThirdActionGrant):
        raise ValueError('a third action requires the exact printed Fight/Crown composite source')
    if slot_count == 0 and request.grant is not ActionSlotGrant.STANDARD:
        raise ValueError("the first action must use the standard slot")
    if slot_count == 1 and request.grant is ActionSlotGrant.STANDARD:
        raise ValueError("the second action requires Fate or an Ability")
    if request.grant is ActionSlotGrant.FATE:
        if fate_proof is None:
            raise ValueError("a Fate action grant requires a spend proof")
        _validate_fate_second_action_proof(request, fate_proof, slot_count)
    elif fate_proof is not None:
        raise ValueError("only a Fate action grant may use a Fate spend proof")

    if turn.action_slots:
        previous = turn.action_slots[0].declaration
        current = request.declaration
        if (previous.kind is current.kind and request.enduring_strength is None
                and request.crown_of_antlers is None and request.duellist_blades is None
                and request.pin_and_tear is None and request.fight_as_one is None):
            if current.kind is not CombatActionKind.IMPROVISE:
                raise ValueError("a combat turn cannot repeat the same action")
            if not request.allows_second_improvise:
                raise ValueError(
                    "a second Improvise requires explicit GM allowance"
                )
            if previous.improvise_approach_id == current.improvise_approach_id:
                raise ValueError(
                    "repeated Improvise actions require different approaches"
                )
        if (previous.produces_attack and current.produces_attack
                and request.quick_throw is None
                and request.furious_charge is None
                and request.enduring_strength is None and request.crown_of_antlers is None
                and request.duellist_blades is None and request.pin_and_tear is None and request.fight_as_one is None):
            raise ValueError("a combat turn cannot contain a second attack")

    slot = CombatActionSlot(
        index=slot_count + 1,
        declaration=request.declaration,
        grant=request.grant,
        grant_rule_id=request.grant_rule_id,
        enduring_strength=request.enduring_strength,
        crown_of_antlers=request.crown_of_antlers,
        duellist_blades=request.duellist_blades,
        rapid_reload=request.rapid_reload,
        pin_and_tear=request.pin_and_tear,
        fight_as_one=request.fight_as_one,
        quick_throw=request.quick_throw,
        furious_charge=request.furious_charge,
    )
    updated_turn = replace(turn, action_slots=(*turn.action_slots, slot))
    updated_state = replace(request.state, active_turn=updated_turn)

    grant_rule_ids: tuple[str, ...] = ()
    if request.grant is ActionSlotGrant.FATE:
        grant_rule_ids = (FATE_SECOND_ACTION_RULE_ID,)
    elif request.grant is ActionSlotGrant.ABILITY:
        assert request.grant_rule_id is not None
        grant_rule_ids = (request.grant_rule_id,)

    return CombatActionSlotResult(
        request_id=request.id,
        state=updated_state,
        slot=slot,
        applied_rule_ids=tuple(
            dict.fromkeys((ACTION_BUDGET_RULE_ID, *grant_rule_ids))
        ),
    )


def _validate_fate_second_action_proof(
    request: CombatActionSlotRequest,
    proof: FateSecondActionProof,
    slot_count: int,
) -> None:
    if not isinstance(proof, FateSecondActionProof):
        raise TypeError("fate_proof must be a FateSecondActionProof")
    if (
        proof.actor_id != request.actor_id
        or proof.slot_request_id != request.id
        or proof.round_number != request.state.round_number
        or proof.slot_index != slot_count + 1
        or proof.declaration != request.declaration
        or proof.rule_id != FATE_SECOND_ACTION_RULE_ID
    ):
        raise ValueError("Fate second action proof belongs to another slot")


def end_combat_turn(request: CombatTurnEndRequest) -> CombatTurnEndResult:
    """Complete the active turn and expose the next side, if any."""
    turn = request.state.active_turn
    if turn is None:
        raise ValueError("an active combat turn is required")
    if turn.actor_id != request.actor_id:
        raise ValueError("only the active actor may end this combat turn")
    if not turn.action_slots:
        raise ValueError("a combat turn requires its standard action")
    if any(
        (
            slot.declaration.kind in (
                CombatActionKind.AIM,
                CombatActionKind.ATTACK,
                CombatActionKind.HELP,
                CombatActionKind.RECOVER,
            )
            or (
                slot.declaration.kind is CombatActionKind.IMPROVISE
                and slot.declaration.improvise_kind is not None
            )
            or (
                slot.declaration.kind is CombatActionKind.MANOEUVRE
                and slot.declaration.manoeuvre
                in (
                    ManoeuvreKind.RUN,
                    ManoeuvreKind.CHARGE,
                    ManoeuvreKind.MOVE_QUIETLY,
                    ManoeuvreKind.MOVE_CAREFULLY,
                )
            )
        )
        and not slot.closed
        for slot in turn.action_slots
    ):
        raise ValueError(
            "reserved Aim, Attack, Help, Recover, Run, Charge, Move Quietly, "
            "Move Carefully, and Skill/spell/Ability Improvise actions must "
            "execute first"
        )

    updated_state = replace(
        request.state,
        completed_turn_entity_ids=(
            *request.state.completed_turn_entity_ids,
            request.actor_id,
        ),
        active_turn=None,
    )
    return CombatTurnEndResult(
        request_id=request.id,
        state=updated_state,
        completed_turn=turn,
        next_side=updated_state.next_side,
        round_complete=updated_state.round_complete,
        applied_rule_ids=(COMBAT_TURN_RULE_ID,),
    )


def advance_combat_round(
    request: CombatRoundAdvanceRequest,
) -> CombatRoundAdvanceResult:
    """Advance a completed round, preserving side order and refreshing roster."""
    if request.state.active_turn is not None:
        raise ValueError("an active combat turn must be completed first")
    if not request.state.round_complete:
        raise ValueError("all participants must complete their turns or be excluded first")

    state = CombatRoundState(
        round_number=request.state.round_number + 1,
        participants=request.next_round_participants,
        side_order=request.state.side_order,
    )
    return CombatRoundAdvanceResult(
        request_id=request.id,
        state=state,
        applied_rule_ids=(COMBAT_TURN_RULE_ID,),
    )
