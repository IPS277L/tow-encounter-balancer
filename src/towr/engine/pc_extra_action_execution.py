"""Proof-producing phase; state and journal ownership stays in the runner."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeProof
    from towr.rules.test_resolution import TestDecisionProvider

from towr.domain.pc_aim_models import PcAimSecondActionProof, build_pc_aim_second_action
from towr.domain.pc_demigryph_models import build_pc_demigryph_strike
from towr.domain.pc_generated_talents import expected_wild_attack
from towr.domain.pc_melee_result_models import PcMeleeState
from towr.domain.pc_net_models import expected_pc_npc_net_draw
from towr.domain.pc_npc_extra_attack_models import build_pc_npc_extra_attack_slot
from towr.domain.pc_quick_throw_models import build_pc_quick_throw_slot
from towr.domain.pc_npc_shield_models import expected_npc_shield_drop
from towr.domain.pc_shield_models import expected_pc_shield_release
from towr.domain.pc_weapon_inventory import expected_pc_weapon_swap
from towr.rules.dice import RandomSource
from towr.rules.fate_resolution import spend_fate_for_second_action
from towr.rules.turn_resolution import reserve_combat_action_slot
from towr.engine.pc_free_strike_execution import (
    execute_immediate_strike as _execute_immediate_strike,
    execute_demigryph_strike as _execute_demigryph_strike,
)


def resolve_pc_extra_step(state: PcMeleeState, rng: RandomSource, decisions: TestDecisionProvider) -> PcMeleeProof | None:
    """Resolve one granted follow-up step after the ordinary action."""
    from towr.domain.pc_bash_attack_models import expected_bash_decision, pending_bash_decision, build_pc_bash_strike
    decision = expected_bash_decision(state)
    if decision is not None:
        return decision
    if pending_bash_decision(state) is not None:
        from towr.domain.pc_npc_weapon_inventory import expected_npc_weapon_equip
        ready = expected_npc_shield_drop(state) or expected_pc_shield_release(state) or expected_pc_weapon_swap(state) or expected_npc_weapon_equip(state)
        if ready is not None:
            return ready
        wild = expected_wild_attack(state)
        if wild is not None:
            return wild
        strike = build_pc_bash_strike(state)
        if strike is None:
            raise ValueError('committed Bash has no actual ready Melee strike')
        return _execute_immediate_strike(state, *strike, rng, decisions)
    from towr.domain.pc_monstrosity_attack_models import build_pc_monstrosity_strike
    monster_strike = build_pc_monstrosity_strike(state)
    if monster_strike is not None:
        return _execute_immediate_strike(state, *monster_strike, rng, decisions)
    demigryph_strike = build_pc_demigryph_strike(state)
    if demigryph_strike is not None:
        return _execute_demigryph_strike(state, *demigryph_strike, rng, decisions)
    net_draw = expected_pc_npc_net_draw(state)
    if net_draw is not None:
        return net_draw
    second_action = build_pc_aim_second_action(state)
    if second_action is not None:
        return PcAimSecondActionProof(spend_fate_for_second_action(second_action))
    from towr.domain.pc_duellist_models import build_pc_duellist_second_action
    from towr.domain.pc_rapid_reload_models import build_pc_rapid_reload_second_action
    from towr.domain.pc_fight_as_one_models import build_pc_fight_as_one_slot
    extra_slot = (build_pc_quick_throw_slot(state) or build_pc_npc_extra_attack_slot(state)
        or build_pc_fight_as_one_slot(state) or build_pc_duellist_second_action(state)
        or build_pc_rapid_reload_second_action(state))
    if extra_slot is not None:
        return reserve_combat_action_slot(extra_slot)
    return None
