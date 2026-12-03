"""Mandatory Faith continuations in the native journal's actual causal order.

This phase selects existing concrete receipts. It neither pays a new action
nor invents GM observations, duration boundaries or a second combat loop.
"""


def resolve_pc_faith_priority(state, rng, decisions):
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    if type(state) is not PcMeleeState or not pc_uses_faith_journal(state):
        return None
    from towr.domain.pc_ranald_luck_models import expected_pc_ranald_prelude
    prelude = expected_pc_ranald_prelude(state)
    if prelude is not None:
        return prelude
    from towr.engine.pc_priority_reactions import resolve_pc_medical_continuation
    medical = resolve_pc_medical_continuation(state, rng, decisions)
    if medical is not None:
        return medical
    from towr.domain.pc_aim_models import expected_pc_aim_consumption
    from towr.domain.pc_npc_aim_models import expected_npc_aim_consumption
    from towr.domain.pc_oath_models import expected_oath_negation_ack
    for query in (expected_pc_aim_consumption, expected_npc_aim_consumption):
        receipt = query(state)
        if receipt is not None:
            return receipt
    oath = expected_oath_negation_ack(state)
    if oath is not None:
        # A Martyr ACK also authenticates the actual transfer recipient.
        from towr.domain.pc_martyr_models import expected_pc_martyr_step, PcMartyrNegationAck
        martyr = expected_pc_martyr_step(state, rng, decisions)
        return martyr if type(martyr) is PcMartyrNegationAck else oath
    from towr.domain.pc_hoarfrost_models import pending_pc_hoarfrost
    if pending_pc_hoarfrost(state) is not None:
        from towr.engine.pc_hoarfrost_execution import execute_pc_hoarfrost_reaction
        return execute_pc_hoarfrost_reaction(state, rng, decisions)
    from towr.domain.pc_hoarfrost_wild_models import expected_pc_hoarfrost_wild_interruption
    interruption = expected_pc_hoarfrost_wild_interruption(state)
    if interruption is not None:
        return interruption
    from towr.domain.pc_justice_models import expected_pc_justice_defeat
    justice = expected_pc_justice_defeat(state)
    if justice is not None:
        return justice
    from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
    if expected_pc_terrain_traversal(state) is not None:
        from towr.engine.pc_priority_reactions import _resolve_physical_reaction
        return _resolve_physical_reaction(state, rng, decisions)
    from towr.domain.pc_prayer_healing_lifecycle_models import expected_pc_deferred_tears
    return expected_pc_deferred_tears(state)


def resolve_pc_prayer_acknowledgement(state):
    """Consume actual non-Attack health results before ordinary pending work."""
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    if type(state) is not PcMeleeState or not pc_uses_faith_journal(state):
        return None
    from towr.domain.pc_drowned_prayer_models import expected_pc_drowned_ack
    from towr.domain.pc_last_rites_models import expected_pc_last_rites_ack
    for query in (expected_pc_drowned_ack, expected_pc_last_rites_ack):
        receipt = query(state)
        if receipt is not None:
            return receipt
    return None


def resolve_pc_beast_completion(state, rng, decisions):
    """Record fulfilled goals before another actor can revive/move the target."""
    from towr.domain.pc_melee_result_models import PcMeleeState
    if type(state) is not PcMeleeState:
        return None
    if state.round_state.active_turn is None:
        from towr.domain.pc_beast_command_models import expected_beast_departure
        departure=expected_beast_departure(state)
        if departure is not None:
            return departure
    from towr.domain.pc_beast_command_models import pc_beast_commands, expected_beast_command_completion
    for binding in pc_beast_commands(state):
        completion = expected_beast_command_completion(state, binding.beast_id)
        if completion is not None:
            return completion
    return None
