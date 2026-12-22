"""Canonical combat-clock transitions, retaining action grants and live clocks."""

from dataclasses import replace
from towr.domain._pc_projection_common import _same
from towr.domain.pc_melee_result_models import (
    PcIncapacitatedTurnEndProof,
    PcTurnEndProof,
    _ready,
    pc_melee_action_declaration,
    pc_melee_action_id,
    pc_melee_next_actor,
    pc_melee_round_participants,
    validate_pc_melee_combat_shape,
)
from towr.domain.pc_npc_extra_attack_models import build_pc_npc_extra_attack_slot
from towr.domain.pc_fight_as_one_models import build_pc_fight_as_one_slot
from towr.domain.pc_quick_throw_models import build_pc_quick_throw_slot
from towr.domain.turn_models import (
    ActionSlotGrant,
    CombatActionSlot,
    CombatActionSlotResult,
    CombatRoundAdvanceResult,
    CombatRoundState,
    CombatTurnStartResult,
    CombatTurnState,
)

def project_pc_clock_start(state,proof,finish):
    """Validate actual turn starts and standard/granted reservations."""
    combat,scenario=state.round_state,state.source
    if isinstance(proof,CombatTurnStartResult):
        validate_pc_melee_combat_shape(proof.state)
        replace(proof.turn)
        _same(proof.applied_rule_ids,('RULE-COMBAT-001:rounds-sides-turns',),'start-turn rule trace changed')
        _ready(state)
        if combat.active_turn is not None or combat.round_complete:
            raise ValueError('PC turn cannot start twice or after the round')
        actor = pc_melee_next_actor(state)
        expected = replace(combat,active_turn=CombatTurnState(actor,combat.participant_for(actor).side))
        _same((proof.request_id,proof.state,proof.turn),(pc_melee_action_id(state,actor)+':start',expected,expected.active_turn),
            'PC start-turn proof has another source, actor or order')
        return finish(round_state=expected)
    if isinstance(proof,CombatActionSlotResult):
        validate_pc_melee_combat_shape(proof.state)
        replace(proof.slot)
        _ready(state)
        turn = combat.active_turn
        if turn is not None and turn.action_slots:
            from towr.domain.pc_duellist_models import build_pc_duellist_second_action
            from towr.domain.pc_rapid_reload_models import rapid_reload_options
            rapid_options = rapid_reload_options(state)
            request = next((option for option in rapid_options
                if option.rapid_reload == proof.slot.rapid_reload), None) if proof.slot.rapid_reload is not None else (
                build_pc_quick_throw_slot(state) or build_pc_npc_extra_attack_slot(state)
                or build_pc_fight_as_one_slot(state) or build_pc_duellist_second_action(state))
            if request is None:
                raise ValueError('no second Attack is granted by this source/policy')
            slot = CombatActionSlot(len(turn.action_slots)+1,request.declaration,request.grant,request.grant_rule_id,
                enduring_strength=request.enduring_strength,crown_of_antlers=request.crown_of_antlers,
                duellist_blades=request.duellist_blades,rapid_reload=request.rapid_reload,
                pin_and_tear=request.pin_and_tear,fight_as_one=request.fight_as_one,quick_throw=request.quick_throw,
                furious_charge=request.furious_charge)
            expected = replace(combat,active_turn=replace(turn,action_slots=(*turn.action_slots,slot)))
            _same((proof.request_id,proof.state,proof.slot,proof.applied_rule_ids),
                (request.id,expected,slot,('RULE-COMBAT-002:action-budget',request.grant_rule_id)),
                'extra Attack reservation changed its actual typed source or target')
            return finish(round_state=expected)
        _same(proof.applied_rule_ids,('RULE-COMBAT-002:action-budget',),'reservation rule trace changed')
        if turn is None:
            raise ValueError('PC standard action must be the sole unreserved slot')
        declaration = pc_melee_action_declaration(state)
        slot = CombatActionSlot(1,declaration,ActionSlotGrant.STANDARD)
        expected = replace(combat,active_turn=replace(turn,action_slots=(slot,)))
        _same((proof.request_id,proof.state,proof.slot),(pc_melee_action_id(state,turn.actor_id)+':reserve',expected,slot),
            'PC reservation differs from the selected standard action')
        return finish(round_state=expected)
    return None


def project_pc_clock_end(state,proof,finish):
    """Validate end/wait/advance only after earlier transition guards."""
    combat,scenario=state.round_state,state.source
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    if isinstance(proof,(PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBeastTurnEndProof)):
        from towr.domain.pc_duellist_models import build_pc_duellist_second_action
        from towr.domain.pc_rapid_reload_models import build_pc_rapid_reload_second_action
        if (build_pc_quick_throw_slot(state) is not None
                or build_pc_npc_extra_attack_slot(state) is not None or build_pc_fight_as_one_slot(state) is not None or build_pc_duellist_second_action(state) is not None
                or build_pc_rapid_reload_second_action(state) is not None):
            raise ValueError('selected NPC policy must execute its available second Attack before TurnEnd')
        from towr.domain.pc_heavy_turn_projection import project_heavy_turn_end
        return project_heavy_turn_end(state,proof,finish)
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof, expected_companion_wait
    if type(proof) is PcCompanionWaitProof:
        _ready(state)
        expected = expected_companion_wait(state)
        _same(proof, expected, 'companion wait changed its actual policy, turn or recover availability')
        return finish(round_state=proof.result.state)
    from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof,has_native_spell_lifetimes
    if isinstance(proof,(CombatRoundAdvanceResult,PcSpellRoundAdvanceProof)):
        advance=proof.result if type(proof) is PcSpellRoundAdvanceProof else proof
        if has_native_spell_lifetimes(state) and type(proof) is not PcSpellRoundAdvanceProof:
            raise ValueError('live spell clocks require the full native round-advance source')
        validate_pc_melee_combat_shape(advance.state)
        _same(advance.applied_rule_ids,('RULE-COMBAT-001:rounds-sides-turns',),'round-advance rule trace changed')
        _ready(state)
        if not combat.round_complete or combat.round_number >= scenario.max_rounds:
            raise ValueError('PC round cannot advance before completion or beyond its budget')
        participants = pc_melee_round_participants(state)
        if type(proof) is PcSpellRoundAdvanceProof:
            from towr.domain.turn_models import CombatRoundAdvanceRequest
            _same(proof.request,CombatRoundAdvanceRequest(f'{scenario.id}:r{combat.round_number}:advance',combat,participants),
                'spell round advance changed its real closing clock or next participant source')
        expected = CombatRoundState(combat.round_number+1,participants, combat.side_order)
        _same((advance.request_id,advance.state),(f'{scenario.id}:r{combat.round_number}:advance',expected),
            'PC round advance changed its live participants, order or clock')
        from towr.rules.spatial_resolution import start_next_spatial_round
        battlefield = (None if state.battlefield is None else
            replace(state.battlefield,spatial=start_next_spatial_round(state.battlefield.spatial)))
        from towr.domain.pc_potion_models import expire_pc_potion_enhancements
        from towr.domain.pc_npc_potion_models import refresh_npc_potion_ratings
        from towr.domain.pc_magic_weapon_models import refresh_scarab_charges
        updates = dict(round_state=expected, battlefield=battlefield)
        party = expire_pc_potion_enhancements(state, expected.round_number)
        if party != state.party:
            updates['party'] = party
        refresh_scarab_charges(state, updates)
        return finish(**refresh_npc_potion_ratings(state, updates))
    return None
