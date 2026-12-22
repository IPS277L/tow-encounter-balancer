"""Prepare one ordinary combat action without owning state, journal or RNG.

The runner settles earlier mandatory continuations and special companion
turns first, then applies the one returned proof through its existing owner.
"""
from enum import Enum
from towr.domain.pc_actor_models import _actor_query_operation

from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import (
    PcMeleeState,PcMeleeProof,PcBackupWeaponDrawProof,PcHandSwapProof,
    pc_melee_action_id,pc_melee_action_declaration,pc_melee_selected_action,pc_is_casting_action,
    pc_melee_net_recovery,pc_melee_briarroot_weapon_recovery,
)
from towr.domain.pc_potion_models import selected_pc_potion
from towr.domain.pc_backup_weapon_models import pc_backup_draw_hand,pc_preferred_weapon_hand
from towr.domain.pc_shield_models import expected_pc_shield_release,expected_pc_shield_approach
from towr.domain.pc_weapon_inventory import expected_pc_weapon_swap
from towr.domain.pc_npc_exit_models import PcNpcExitProof,build_pc_npc_exit
from towr.domain.pc_short_opening_models import expected_pc_npc_approach
from towr.domain.pc_weighted_net_models import (
    expected_weighted_net_incidental_pickup,expected_weighted_net_approach,
)
from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_approach
from towr.domain.pc_battlefield_movement_models import expected_pc_action_positioning
from towr.domain.turn_models import CombatActionKind,CombatActionSlotRequest,ActionSlotGrant
from towr.rules.turn_resolution import reserve_combat_action_slot
from towr.rules.free_movement_resolution import resolve_free_movement


class ActionPreparationOutcome(str,Enum):
    END_TURN='end_turn'


def _reserve_standard_action(state,actor,action_id):
    return reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',state.round_state,actor,
        pc_melee_action_declaration(state),ActionSlotGrant.STANDARD))


@_actor_query_operation
def prepare_pc_action(state:PcMeleeState)->PcMeleeProof|ActionPreparationOutcome:
    """Return the next preparation proof, or request the existing end phase."""
    from towr.domain._pc_runtime_frame import require_pc_execution_frame
    require_pc_execution_frame(state)
    combat=state.round_state
    if combat.active_turn is None or combat.active_turn.action_slots:
        raise ValueError('action preparation requires an active turn without reserved action slots')
    scenario=state.source
    actor=combat.active_turn.actor_id
    action_id=pc_melee_action_id(state,actor)
    from towr.domain.pc_bilocation_combat import (
        active_bilocation_channel, expected_channel_grimoire, expected_channel_medical_preparation,
        expected_channel_movement,
    )
    from towr.domain.pc_bray_magic_models import devolved
    if devolved(state,actor) and active_bilocation_channel(state) is None:
        return ActionPreparationOutcome.END_TURN
    if active_bilocation_channel(state) is not None:
        return (expected_channel_movement(state) or expected_channel_grimoire(state)
            or expected_channel_medical_preparation(state)
            or _reserve_standard_action(state,actor,action_id))
    from towr.domain.pc_pit_of_despair_models import pit_burial, pit_turn_declaration
    pit_action = pit_turn_declaration(state,actor)
    if pit_action is not None:
        return _reserve_standard_action(state,actor,action_id)
    if pit_burial(state,actor) is not None:
        return ActionPreparationOutcome.END_TURN
    from towr.domain.pc_fascinating_rift_models import active_fascinating_rift, expected_rift_free_move, expected_rift_run
    if (rift := active_fascinating_rift(state, actor)) is not None:
        movement = expected_rift_free_move(state, rift)
        if movement is not None:
            return movement
        if expected_rift_run(state, rift) is not None:
            return _reserve_standard_action(state, actor, action_id)
    from towr.domain.pc_thieving_blighter_models import stolen_pickup_recover_selected
    if stolen_pickup_recover_selected(state):
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_apparition_models import apparition_fleeing, selected_apparition_help
    if apparition_fleeing(state,actor):
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
        if pc_broken_turn_blocked(state):
            return ActionPreparationOutcome.END_TURN
        return _reserve_standard_action(state,actor,action_id)
    if selected_apparition_help(state) is not None:
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_vehicle_models import vehicle_turn_declaration
    if vehicle_turn_declaration(state) is not None:
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_beast_command_models import pc_beast_command
    if pc_beast_command(state,actor) is not None:
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_screaming_skull_models import selected_skull_strike
    from towr.domain.pc_vitae_models import selected_vitae
    from towr.domain.pc_spectral_steed_models import spectral_mount_available
    if (selected_vitae(state) is not None or selected_skull_strike(state) is not None
            or spectral_mount_available(state) is not None):
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_spatial_illusion_models import selected_beast_action
    if selected_beast_action(state,paid=True) is not None:
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_earth_spirit_models import selected_earth_spirit_order
    if selected_earth_spirit_order(state,paid=True) is not None:
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_bound_object_models import expected_bound_weapon_preparation,bound_weapon_preparation
    bound_preparation=expected_bound_weapon_preparation(state)
    if bound_preparation is not None:
        return bound_preparation
    if bound_weapon_preparation(state) is not None:
        return _reserve_standard_action(state,actor,action_id)

    from towr.domain.pc_medical_tactics import expected_medical_intent,committed_medical_intent
    from towr.domain.pc_medical_equipment_models import expected_medical_preparation
    medical_intent=expected_medical_intent(state)
    if medical_intent is not None:
        return medical_intent
    if committed_medical_intent(state) is not None:
        preparation=expected_medical_preparation(state)
        if preparation is not None:
            return preparation
        return _reserve_standard_action(state,actor,action_id)

    from towr.domain.pc_musician_tactics import expected_musician_intent,committed_musician_intent
    from towr.domain.pc_musician_equipment_models import plan_musician_equipment
    from towr.domain.pc_battlefield_musician_models import build_pc_musician_signal
    from towr.domain.pc_musician_effect_models import PcMusicianSignalProof
    from towr.rules.battlefield_musician_resolution import issue_battlefield_musician_signal
    music_intent=expected_musician_intent(state)
    if music_intent is not None:
        return music_intent
    music=committed_musician_intent(state)
    if music is not None:
        if not music.choice.music_pickup:
            equipment=plan_musician_equipment(state,actor,music.choice.music_item_id)
            if equipment is not None:
                return equipment
            signal=build_pc_musician_signal(state)
            if signal is not None:
                return PcMusicianSignalProof(issue_battlefield_musician_signal(signal))
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_help_models import selected_scene_help
    if selected_scene_help(state) is not None and pc_melee_selected_action(state) is CombatActionKind.HELP:
        positioning = expected_pc_action_positioning(state)
        if positioning is not None:
            return positioning
        return _reserve_standard_action(state,actor,action_id)
    from towr.domain.pc_grimoire_models import (
        grimoire_cast_selected,grimoire_pickup_selected,expected_grimoire_preparation,grimoire_uses_selected_lore,
    )
    grimoire_casting=grimoire_cast_selected(state,actor)
    if grimoire_pickup_selected(state,actor):
        return _reserve_standard_action(state,actor,action_id)
    if grimoire_casting and grimoire_uses_selected_lore(state,actor):
        preparation=expected_grimoire_preparation(state,actor)
        if preparation is not None:return preparation
    cleanup=None if grimoire_casting else plan_musician_equipment(state,actor,None)
    if cleanup is not None:
        return cleanup

    from towr.domain.pc_npc_weapon_inventory import expected_npc_weapon_equip
    npc_equip=None if grimoire_casting else expected_npc_weapon_equip(state)
    if npc_equip is not None:
        return npc_equip
    exit_request=build_pc_npc_exit(state,actor)
    if exit_request is not None:
        from towr.domain.talent_battlefield_musician_models import BattlefieldMusicianSignalKind
        signal=build_pc_musician_signal(state,BattlefieldMusicianSignalKind.RETREAT)
        if signal is not None:
            return PcMusicianSignalProof(issue_battlefield_musician_signal(signal))
        return PcNpcExitProof(exit_request,resolve_free_movement(exit_request))
    approach=expected_pc_npc_approach(state)
    if approach is not None:
        return approach

    if actor in scenario.pc_activation_order:
        member=state.participant(actor)
        if member.injury.conditions.has(Condition.DEFENCELESS) and selected_pc_potion(state) is None:
            return ActionPreparationOutcome.END_TURN
        shield_release=expected_pc_shield_release(state)
        if shield_release is not None:
            return shield_release
        swap=expected_pc_weapon_swap(state)
        if swap is not None:
            return swap
        casting=pc_is_casting_action(state)
        draw_hand=pc_backup_draw_hand(state,actor) if selected_pc_potion(state) is None and not casting else None
        if draw_hand is not None:
            return PcBackupWeaponDrawProof(actor,member.weapon_hand,draw_hand)
        hand=pc_preferred_weapon_hand(state,actor) if selected_pc_potion(state) is None and not casting else None
        if member.weapon_hand is not None and hand is not None and hand is not member.weapon_hand:
            return PcHandSwapProof(member.weapon_hand,hand)

    # Position from held equipment only after its mandatory draw/swap/regrip,
    # before reserving the ordinary action. Each returned proof is applied once.
    incidental_net=expected_weighted_net_incidental_pickup(state)
    if incidental_net is not None:
        return incidental_net
    recovery=pc_melee_net_recovery(state)
    if recovery is not None and recovery.requires_approach:
        approach=expected_weighted_net_approach(state,actor,recovery.item_id)
        if approach is not None:
            return approach
    weapon_recovery=pc_melee_briarroot_weapon_recovery(state)
    if weapon_recovery is not None:
        approach=expected_briarroot_weapon_approach(state,actor,weapon_recovery.weapon_id)
        if approach is not None:
            return approach
    shield_approach=expected_pc_shield_approach(state) if recovery is None and weapon_recovery is None else None
    if shield_approach is not None:
        return shield_approach
    movement=(expected_pc_action_positioning(state) if recovery is None
        and weapon_recovery is None and shield_approach is None else None)
    if movement is not None:
        return movement
    return _reserve_standard_action(state,actor,action_id)
