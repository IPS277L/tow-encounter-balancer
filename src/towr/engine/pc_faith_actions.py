"""Choose and execute one own-turn Faith opportunity in the shared loop."""


def resolve_pc_faith_action(state, rng, decisions, *, free_only=False):
    from towr.domain.pc_melee_result_models import PcMeleeState
    if type(state) is not PcMeleeState or not state.faith_actors:
        return None
    turn = state.round_state.active_turn
    if turn is None or any(not slot.closed for slot in turn.action_slots):
        return None
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:
        return None
    from towr.domain.pc_pit_of_despair_models import PIT_ESCAPE, selected_pit_action
    if not free_only:
        pit = selected_pit_action(state,turn.actor_id)
        if pit is not None:
            return None
    elif turn.action_slots and turn.action_slots[-1].declaration == PIT_ESCAPE:
        return None
    from towr.domain.pc_beast_command_models import pc_beast_command
    if pc_beast_command(state,turn.actor_id) is not None:
        return None
    from towr.domain.pc_melee_models import PcMeleePolicy
    if (turn.actor_id in state.source.pc_activation_order and
            state.source.participant(turn.actor_id).policy is not PcMeleePolicy.AUTOMATIC_COMBAT):
        return None
    # Already committed ordinary work retains its selected targets and tools.
    from towr.domain.pc_medical_tactics import committed_medical_intent
    from towr.domain.pc_musician_tactics import committed_musician_intent
    from towr.domain.pc_bound_object_models import bound_weapon_preparation
    if (committed_medical_intent(state) is not None or committed_musician_intent(state) is not None
            or bound_weapon_preparation(state) is not None):
        return None
    from towr.domain.pc_sigmar_favour_models import expected_pc_sigmar_recovery
    favour = expected_pc_sigmar_recovery(state, turn.actor_id)
    if favour is not None:
        return favour
    from towr.domain.pc_faith_tactics import choose_pc_faith_miracle, choose_pc_faith_prayer, pc_faith_contact_must_continue
    miracle = choose_pc_faith_miracle(state, free_only=free_only)
    if miracle is not None:
        return miracle
    if free_only:
        return None
    choice = choose_pc_faith_prayer(state)
    if choice is not None:
        from towr.domain.faith_catalog import PrayerId
        if choice.prayer_id is PrayerId.STAY_MORRS_HAND:
            from towr.domain.pc_morr_hand_models import prepare_pc_morr_hands
            preparation = prepare_pc_morr_hands(state, choice.actor_id, choice.target_ids[0])
            if preparation is not None:
                return preparation
        elif choice.prayer_id is PrayerId.BITTER_CARTHASIS:
            from towr.domain.pc_bitter_hand_models import prepare_pc_bitter_hands
            preparation = prepare_pc_bitter_hands(state, choice.actor_id, choice.target_ids[0],
                choice.ailment_ids, choice.touch_hand, treatment_id=choice.bitter_treatment_id)
            if preparation is not None:
                return preparation
        from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
        return execute_pc_prayer_choice(state, choice, rng, decisions)
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.condition_models import Condition
    conditions=pc_actor_injury(state,turn.actor_id).conditions
    if (not conditions.has(Condition.BROKEN) and not conditions.has(Condition.DEFENCELESS)
            and pc_faith_contact_must_continue(state, turn.actor_id)):
        from towr.domain.pc_faith_vigil_models import PcFaithVigilProof
        return PcFaithVigilProof(state, turn.actor_id)
    return None
