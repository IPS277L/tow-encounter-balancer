"""Round lifecycle and special turns, without state or journal ownership."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeProof
    from towr.rules.dice import RandomSource
    from towr.rules.test_resolution import TestDecisionProvider

from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import (
    PcMeleeOutcome,pc_melee_action_id,pc_melee_action_declaration,
    pc_melee_round_participants,pc_melee_next_actor,
)
from towr.domain.pc_npc_extra_attack_models import build_pc_npc_extra_attack_slot
from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked,pc_broken_run_selected
from towr.domain.pc_battlefield_movement_models import PcBattlefieldRecoverProof,battlefield_recovered_injury
from towr.domain.pc_npc_champion_models import is_npc_champion
from towr.domain.pc_actor_models import pc_companion,pc_actor_injury
from towr.domain.turn_models import (
    CombatActionSlotRequest,ActionSlotGrant,CombatRoundAdvanceRequest,CombatTurnStartRequest,
)
from towr.engine.pc_phase_results import PcEncounterStop
from towr.engine.pc_turn_completion import resolve_pc_turn_end
from towr.rules.turn_resolution import reserve_combat_action_slot,advance_combat_round,start_combat_turn


def resolve_pc_round_step(
    state:PcMeleeState,rng:RandomSource,decisions:TestDecisionProvider,
)->PcMeleeProof|PcEncounterStop|None:
    """Return one lifecycle proof/stop, or None for ordinary action processing."""
    scenario=state.source
    from towr.domain.pc_miracle_end_models import expected_pc_miracle_battle_end,pc_miracle_battle_outcome
    from towr.domain.pc_reinforcement_end_models import expected_pc_reinforcement_battle_end,pc_reinforcement_battle_outcome
    from towr.domain.pc_summon_models import expected_pc_summon_battle_end
    def finish_battle(outcome):
        from towr.domain.pc_faith_battle_end_models import expected_pc_faith_battle_end
        prayer_end=expected_pc_faith_battle_end(state,outcome)
        if prayer_end is not None:return prayer_end
        from towr.domain.pc_beast_command_models import PcBeastBattleEndProof
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect
        from towr.domain.faith_world_prayer_models import LordOfTheWildResult
        if (not any(type(row) is PcBeastBattleEndProof for row in state.history)
                and any(type(row) is PcPrayerEffectProof and type(row.effect) is PcWorldPrayerEffect
                    and type(row.effect.effect) is LordOfTheWildResult
                    and row.effect.effect.accepted_order_id is not None for row in state.history)):
            return PcBeastBattleEndProof(state,outcome)
        for expected in (expected_pc_miracle_battle_end,expected_pc_reinforcement_battle_end,expected_pc_summon_battle_end):
            expiry=expected(state)
            if expiry is not None:return expiry
        return PcEncounterStop(outcome)
    from towr.domain.pc_beast_command_models import PcBeastBattleEndProof
    from towr.domain.pc_faith_battle_end_models import pc_faith_battle_outcome
    ended=(pc_faith_battle_outcome(state) or next((row.outcome for row in state.history if type(row) is PcBeastBattleEndProof),None)
        or pc_miracle_battle_outcome(state) or pc_reinforcement_battle_outcome(state))
    if ended is not None:
        return finish_battle(ended)
    from towr.domain.pc_whistleblower_models import PcWhistleblowerSignalProof, PcWhistleblowerArrivalProof
    if (scenario.battlefield is not None and scenario.battlefield.whistleblower_calls
            and state.round_state.active_turn is not None and (not state.live_party or not state.live_enemies)):
        unarrived = {row.id for row in state.history if type(row) is PcWhistleblowerSignalProof} - {
            row.signal.id for row in state.history if type(row) is PcWhistleblowerArrivalProof}
        if unarrived:
            return resolve_pc_turn_end(state,rng,decisions)
    turn=state.round_state.active_turn
    if (turn is not None and turn.actor_id in {p.actor_id for p in scenario.npc_warped_form_policies}
            and turn.action_slots and all(slot.closed for slot in turn.action_slots)):
        return resolve_pc_turn_end(state,rng,decisions)
    turn=state.round_state.active_turn
    from towr.domain.pc_crown_models import active_stag_crown
    if (turn is not None and turn.action_slots and all(slot.closed for slot in turn.action_slots)
            and active_stag_crown(state)):
        from towr.domain.pc_pit_of_despair_models import PIT_ESCAPE
        if turn.action_slots[-1].declaration == PIT_ESCAPE:
            return resolve_pc_turn_end(state,rng,decisions)
        extra=build_pc_npc_extra_attack_slot(state)
        if extra is not None:
            return reserve_combat_action_slot(extra)
        return resolve_pc_turn_end(state,rng,decisions)
    turn=state.round_state.active_turn
    if (turn is not None and turn.actor_id in scenario.pc_activation_order
            and state.participant(turn.actor_id).injury.dead):
        return resolve_pc_turn_end(state,rng,decisions)
    from towr.domain.pc_profile_critical_models import pc_critical_end_required
    if (not state.live_party or not state.live_enemies) and pc_critical_end_required(state):
        return resolve_pc_turn_end(state,rng,decisions)
    from towr.domain.pc_group_retreat_models import execute_group_retreat_step
    retreat=execute_group_retreat_step(state,rng,decisions)
    if retreat is not None:return retreat
    if not state.live_party:
        return finish_battle(PcMeleeOutcome.PARTY_DEFEATED)
    if not state.live_enemies:
        return finish_battle(PcMeleeOutcome.OBJECTIVE_ACHIEVED)
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:
        return None  # The wizard's ordinary turn continues after the channel.
    from towr.domain.pc_pit_of_despair_models import pit_burial
    turn = state.round_state.active_turn
    buried = turn is not None and pit_burial(state,turn.actor_id) is not None
    if pc_broken_turn_blocked(state) and not buried:
        return resolve_pc_turn_end(state,rng,decisions)
    if not buried and pc_broken_run_selected(state) and not state.round_state.active_turn.action_slots:
        actor=state.round_state.active_turn.actor_id
        from towr.domain.pc_battlefield_musician_models import build_pc_musician_signal
        from towr.domain.talent_battlefield_musician_models import BattlefieldMusicianSignalKind
        from towr.domain.pc_musician_effect_models import PcMusicianSignalProof
        from towr.rules.battlefield_musician_resolution import issue_battlefield_musician_signal
        signal=build_pc_musician_signal(state,BattlefieldMusicianSignalKind.RETREAT)
        if signal is not None:
            return PcMusicianSignalProof(issue_battlefield_musician_signal(signal))
        return reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,actor)+':reserve',
            state.round_state,actor,pc_melee_action_declaration(state),ActionSlotGrant.STANDARD))
    combat=state.round_state
    if combat.active_turn is None:
        if combat.round_complete:
            if combat.round_number==scenario.max_rounds:
                return PcEncounterStop(PcMeleeOutcome.ROUND_LIMIT)
            participants=pc_melee_round_participants(state)
            request=CombatRoundAdvanceRequest(f'{scenario.id}:r{combat.round_number}:advance',combat,participants)
            result=advance_combat_round(request)
            from towr.domain.pc_ongoing_lifetime_models import has_native_spell_lifetimes,PcSpellRoundAdvanceProof
            return PcSpellRoundAdvanceProof(request,result) if has_native_spell_lifetimes(state) else result
        actor=pc_melee_next_actor(state)
        return start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',combat,actor))
    actor=combat.active_turn.actor_id
    action_id=pc_melee_action_id(state,actor)
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    if not combat.active_turn.action_slots and not returned_body_allows_actions(state,actor):
        return resolve_pc_turn_end(state,rng,decisions)
    from towr.domain.pc_npc_potion_models import selected_npc_potion
    if (actor not in state.source.pc_activation_order and not combat.active_turn.action_slots
            and pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS) and selected_npc_potion(state) is None):
        return resolve_pc_turn_end(state,rng,decisions)
    from towr.domain.pc_golden_voice_models import build_pc_golden_voice
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale=expected_whisper_speech_exhale(state,'golden_free')
    if exhale is not None:return exhale
    voice=build_pc_golden_voice(state,incidental=True)
    if voice is not None:return voice
    from towr.domain.pc_companion_turn_models import companion_uses_recovery_turn
    if (pc_companion(state,actor) is not None and companion_uses_recovery_turn(state)
            and not pc_broken_run_selected(state)):
        from towr.domain.pc_companion_turn_models import expected_companion_wait,build_companion_recover
        waiting=expected_companion_wait(state)
        if waiting is not None:
            return resolve_pc_turn_end(state,rng,decisions)
        if not combat.active_turn.action_slots:
            return reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',combat,actor,
                pc_melee_action_declaration(state),ActionSlotGrant.STANDARD))
        if not combat.active_turn.action_slots[-1].closed:
            from towr.domain.pc_condition_recover_models import build_condition_recover
            recovery = build_condition_recover(state)
            if recovery is not None:
                from towr.engine.pc_action_execution import resolve_condition_recover
                return resolve_condition_recover(state,recovery,rng,decisions)
            request=build_companion_recover(state)
            from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
            result=expected_pc_standard_recover(request)
            before=pc_actor_injury(state,actor)
            return PcBattlefieldRecoverProof(request,result,before,battlefield_recovered_injury(before,result))
        return resolve_pc_turn_end(state,rng,decisions)
    return None
