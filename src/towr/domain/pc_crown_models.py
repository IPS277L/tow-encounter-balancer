"""Crown of Antlers is bound to its first Attack's completed new-Prone cause."""
from towr.domain.attack_models import AttackOutcome
from towr.domain.condition_models import Condition
from towr.domain.injury_models import WoundEnduranceFailure
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.turn_models import ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome

GREAT_STAG_DEFINITION_ID = 'pc-book-npc:great_stag'
MIGHTY_ANTLERS_CHARGE_RULE_ID='RULE-PROFILE-CREATURE-009:antlers-charge-prone'


def crown_of_antlers_source(definition):
    from towr.domain.npc_natural_combat_models import natural_combat_source
    natural=natural_combat_source(definition)
    return natural is not None and natural.crown_of_antlers


def active_stag_crown(state):
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id in state.source.pc_activation_order:return False
    original=next((row for row in state.source.npc_sources if row.state.actor_id==turn.actor_id),None)
    if original is not None:
        definition=original.definition
    else:
        arrival=next((row for row in state.reinforcements if row.source.actor_id==turn.actor_id),None)
        if arrival is None:return False
        definition=arrival.source.initial_snapshot.definition
    return crown_of_antlers_source(definition) or definition.id==GREAT_STAG_DEFINITION_ID


def build_pc_crown_slot(state):
    from towr.domain.pc_melee_result_models import (
        PcAttackProof, PcWoundCompletionProof, PcEnduranceProof, pc_melee_action_id, pc_melee_unsupported,pc_melee_proof_event,
    )
    from towr.domain.turn_models import CrownOfAntlersGrant, CROWN_OF_ANTLERS_RULE_ID

    turn = state.round_state.active_turn
    if (turn is None or len(turn.action_slots)!=1 or not turn.action_slots[0].executed
            or not turn.action_slots[0].declaration.produces_attack or not active_stag_crown(state)):
        return None
    if state.pending or state.pending_wound is not None:
        raise ValueError('Crown must wait for the complete first Attack consequences')
    if pc_melee_unsupported(state) is not None:
        return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    enemy = pc_actor_npc_snapshot(state,turn.actor_id)
    validate_pc_book_npc_definition(enemy.definition)
    if not crown_of_antlers_source(enemy.definition) and (turn.actor_id not in state.source.npc_extra_attack_actor_ids
            or turn.action_slots[0].declaration.kind is not CombatActionKind.ATTACK):
        return None
    receipt = turn.action_slots[0].execution
    indexed = next(((index,proof) for index,row in reversed(tuple(enumerate(state.history)))
        if type(proof:=pc_melee_proof_event(row)) is PcAttackProof and proof.execution.slot.execution==receipt),None)
    if indexed is None:
        raise ValueError('Crown lacks the actual executed first Attack in this journal')
    index,first = indexed
    if (first.request.actor_id!=turn.actor_id or first.execution.slot_index!=1
            or receipt.round_number!=state.round_state.round_number):
        raise ValueError('Crown first Attack is detached from the active actor/round')
    target = first.request.target_id
    before = first.request.kernel_request.target_state
    if first.execution.resolution.attack.outcome is not AttackOutcome.HIT or before.conditions.has(Condition.PRONE):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_side
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    current = pc_actor_injury(state,target)
    if (injury_is_defeated(current) or not current.conditions.has(Condition.PRONE)
            or pc_actor_side(state,target) is turn.side
            or pc_enemy_range(state,turn.actor_id,target) is not RangedWeaponRange.CLOSE):
        return None
    pending = first.execution.resolution.pending_character_wound
    caused=first.execution.resolution.target_state.conditions.has(Condition.PRONE)
    if not caused and pending is None:return None
    completion = None
    completed_at = None
    for offset,row in enumerate(state.history[index+1:],index+1):
        proof=pc_melee_proof_event(row)
        if (type(proof) is PcWoundCompletionProof
                and proof.completion.source_request.roll==pending):
            completion = proof.completion
            completed_at = offset
            break
    if not caused and completion is not None and completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED:
        effect = completion.wound_effect
        caused = effect is not None and (effect.state.conditions.has(Condition.PRONE) or any(
            type(proof:=pc_melee_proof_event(row)) is PcEnduranceProof and proof.request in effect.follow_ups
            and proof.request.failure is WoundEnduranceFailure.FALL_PRONE
            and proof.result.request==proof.request and not proof.result.succeeded
            and proof.result.state.conditions.has(Condition.PRONE)
            for row in state.history[completed_at+1:]))
    if not caused:
        return None
    request_id = pc_melee_action_id(state,turn.actor_id)+':attack2:reserve'
    grant = CrownOfAntlersGrant(turn.actor_id,state.round_state.round_number,request_id,
        receipt,target,target,'trample')
    return CombatActionSlotRequest(request_id,state.round_state,turn.actor_id,
        CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,
        CROWN_OF_ANTLERS_RULE_ID,crown_of_antlers=grant)
