"""Explicit Bear policy projected from its actual completed first Attack."""
from towr.domain.attack_models import AttackOutcome
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.turn_models import (
    ENDURING_STRENGTH_RULE_ID, ActionSlotGrant, CombatActionDeclaration,
    CombatActionKind, CombatActionSlotRequest, EnduringStrengthGrant,
)


def build_pc_npc_extra_attack_slot(state) -> CombatActionSlotRequest | None:
    """The PC owner replays the full history before accepting this projection."""
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_action_id,pc_melee_proof_event
    from towr.domain.pc_summoned_attack_models import pc_wolf_combat_source
    active=state.round_state.active_turn
    if active is not None and pc_wolf_combat_source(state,active.actor_id) is not None:
        from towr.domain.pc_summoned_attack_models import build_pc_summon_extra_attack_slot
        return build_pc_summon_extra_attack_slot(state)

    from towr.domain.pc_natural_combat_models import build_natural_pin_and_tear_slot
    natural_grant=build_natural_pin_and_tear_slot(state)
    if natural_grant is not None:return natural_grant
    from towr.domain.pc_ogre_combat_models import build_ogre_charge_slot
    ogre_grant=build_ogre_charge_slot(state)
    if ogre_grant is not None:return ogre_grant

    from towr.domain.pc_crown_models import active_stag_crown,build_pc_crown_slot
    if active_stag_crown(state):return build_pc_crown_slot(state)

    from towr.domain.pc_waaagh_models import build_furious_charge_slot
    furious = build_furious_charge_slot(state)
    if furious is not None:
        return furious

    turn = state.round_state.active_turn
    from towr.domain.npc_natural_combat_models import natural_combat_source
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    natural=(None if turn is None or len(turn.action_slots)!=1 or not turn.action_slots[0].executed
        or turn.actor_id in state.source.pc_activation_order else
        natural_combat_source(pc_actor_npc_snapshot(state,turn.actor_id).definition))
    authored=natural is not None and natural.enduring_strength
    if (turn is None or len(turn.action_slots) != 1 or not turn.action_slots[0].executed
            or turn.action_slots[0].declaration.kind is not CombatActionKind.ATTACK
            or not authored and turn.actor_id not in state.source.npc_extra_attack_actor_ids):
        return None
    if state.pending or state.pending_wound is not None:
        raise ValueError('Enduring Strength must wait for all first Attack consequences')
    enemy = pc_actor_npc_snapshot(state,turn.actor_id)
    validate_pc_book_npc_definition(enemy.definition)
    if not authored and enemy.definition.id not in ('pc-book-npc:bear_sweeping_claws','pc-book-npc:bear_crushing_weight'):
        raise ValueError('Enduring Strength requires its canonical Bear source')
    first = next((proof for row in reversed(state.history)
        if type(proof:=pc_melee_proof_event(row)) is PcAttackProof
        and proof.execution.slot.execution == turn.action_slots[0].execution), None)
    if first is None:
        raise ValueError('Enduring Strength requires the actual first Attack in this journal')
    if first.execution.resolution.attack.outcome is not AttackOutcome.HIT:
        return None
    from towr.domain.pc_battlefield_movement_models import _enemies,pc_battlefield_attack_available
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    target = next((actor for actor in _enemies(state,turn.actor_id)
        if actor != first.request.target_id and (not authored or (
            pc_enemy_range(state,turn.actor_id,actor) is RangedWeaponRange.CLOSE
            and pc_battlefield_attack_available(state,turn.actor_id,actor)))), None)
    if target is None:
        return None
    receipt = turn.action_slots[0].execution
    if (first.request.actor_id != turn.actor_id or first.execution.slot_index != 1
            or receipt.round_number != state.round_state.round_number):
        raise ValueError('Enduring Strength cannot use a detached first Attack')
    request_id = pc_melee_action_id(state, turn.actor_id) + ':attack2:reserve'
    grant = EnduringStrengthGrant(turn.actor_id, state.round_state.round_number,
        request_id, receipt, first.request.target_id, target)
    return CombatActionSlotRequest(request_id, state.round_state, turn.actor_id,
        CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.ABILITY,
        ENDURING_STRENGTH_RULE_ID, enduring_strength=grant)
