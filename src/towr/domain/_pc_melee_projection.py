"""Admit and dispatch canonical source-bound PC transitions; no RNG or execution."""
from towr.domain.pc_demigryph_models import pc_kernel_attack_types
from dataclasses import replace
from towr.domain.pc_actor_models import _actor_query_operation
from towr.domain._pc_attack_projection import project_pc_attack_step
from towr.domain._pc_wound_projection import project_pc_wound_step
from towr.domain._pc_help_projection import project_pc_help_step
from towr.domain._pc_music_projection import project_pc_music_step
from towr.domain._pc_equipment_projection import project_pc_ground_step, project_pc_equipment_step
from towr.domain._pc_npc_status_projection import project_pc_npc_status_step
from towr.domain._pc_projection_common import _same, _inventory_conditions
from towr.domain._pc_priority_projection import project_pc_priority_step
from towr.domain._pc_recovery_projection import project_pc_recovery_step
from towr.domain._pc_round_projection import project_pc_clock_start, project_pc_clock_end
from towr.domain.pc_magic_models import (
    MAGIC_PROOFS, project_pc_magic_step, consume_magic_modifiers, expected_magic_interruption,
)

from towr.domain.pc_melee_result_models import (
    PcAttackProof, PcEnduranceProof, PcHandDropProof, PcMeleeState, PcTurnEndProof,
    PcWoundCompletionProof, PcBodyConsequenceProof, PcWoundChoiceProof, PcBackupWeaponDrawProof,
    PcIncapacitatedTurnEndProof, PcHelpProof, pc_melee_unsupported, validate_pc_melee_state_shape,
)
from towr.domain.pc_aim_models import (
    PcAimProof, PcAimSecondActionProof, PcAimConsumptionProof, expected_pc_aim_consumption,
    project_pc_aim_step, build_pc_aim_second_action,
)
from towr.domain.pc_npc_aim_models import (
    PcNpcAimProof, PcNpcAimConsumptionProof, expected_npc_aim_consumption, project_npc_aim_step,
)
from towr.domain.pc_blunderbuss_models import (
    PcBlunderbussNearbyProof, project_pc_blunderbuss_nearby, BATTLEFIELD_NEARBY_PROOFS,
    current_pc_blunderbuss_wave, project_pc_battlefield_nearby,
)
from towr.domain.resolution_models import NearbyTargetsStaggerRequest
from towr.domain.pc_short_opening_models import PcNpcApproachProof, expected_pc_npc_approach
from towr.domain.pc_battlefield_movement_models import (
    PcBattlefieldMoveProof, expected_pc_action_positioning,
)
from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof, build_pc_demigryph_strike
from towr.domain.pc_briarroot_weapon_models import (
    PcBriarrootWeaponApproachProof, expected_briarroot_weapon_approach,
)
from towr.domain.pc_weighted_net_models import (
    PcNetApproachProof, PcNetIncidentalPickupProof, expected_weighted_net_approach,
    expected_weighted_net_incidental_pickup, weighted_nets_after_equipment,
)
from towr.domain.pc_shield_models import PcShieldReleaseProof, expected_pc_shield_release
from towr.domain.pc_net_models import PcNpcNetDrawProof, expected_pc_npc_net_draw
from towr.domain.pc_npc_distraction_models import (
    PcNpcDistractionExpiredProof, expected_pc_npc_distraction_expiry,
)
from towr.domain.pc_npc_grudge_models import PcNpcGrudgeEncounterProof, expected_pc_npc_grudge_encounter
from towr.domain.pc_bestigor_models import PcNpcBloodRageProof, expected_pc_npc_blood_rage
from towr.domain.pc_backup_weapon_models import pc_backup_draw_hand
from towr.domain.pc_npc_exit_models import PcNpcExitProof, expected_pc_npc_exit
from towr.domain.turn_models import CombatActionKind


@_actor_query_operation
def project_pc_step(state, proof):
    """Project ordinary combat only after its full execution admission."""
    if not isinstance(state,PcMeleeState):
        raise TypeError('PC transition requires complete typed owner')
    validate_pc_melee_state_shape(state)
    return project_pc_frame_step(state,proof)


def project_pc_frame_step(state,proof):
    """Project an already admitted public or privately owned combat frame."""
    def finish(**updates):
        from towr.domain.pc_ongoing_lifetime_models import refresh_petty_spell_conditions
        refresh_petty_spell_conditions(state,updates)
        from towr.domain.pc_gullet_models import project_gullet_positions
        project_gullet_positions(state,proof,updates)
        if 'battlefield' in updates and state.reinforcements:
            from towr.domain.pc_reinforcement_models import refresh_pc_reinforcement_positions
            updates.setdefault('reinforcements',state.reinforcements)
            refresh_pc_reinforcement_positions(updates)
        return replace(state,**updates)

    def delegate(projector,*args):
        from towr.domain.pc_ongoing_spell_models import project_ongoing_step,project_ongoing_step_updates
        if projector is project_ongoing_step:
            return finish(**project_ongoing_step_updates(*args))
        return projector(*args)

    return _project_pc_step(state,proof,finish,delegate)


@_actor_query_operation
def _project_pc_step_updates(state,proof):
    """Return canonical changes for an already admitted concrete component.

    The caller binds the complete actual before frame to its validated prefix
    and selects its implemented proof family. This helper does not authorise
    a battle, bypass ordinary admission or construct an intermediate frame.
    """
    if type(state) is not PcMeleeState:
        raise TypeError('PC changes require their exact complete before owner')
    from towr.domain.pc_npc_champion_models import project_npc_champion_step_updates
    champion=project_npc_champion_step_updates(state,proof)
    if champion is not None:return champion
    def no_frame_projector(projector,*args):
        from towr.domain.pc_countercasting_models import project_pc_casting_window,project_pc_casting_window_updates
        from towr.domain.pc_magic_models import project_pc_magic_step_updates
        from towr.domain._pc_cleaving_blow_projection import project_cleaving_step,project_cleaving_step_updates
        from towr.domain.pc_companion_turn_models import project_companion_turn,project_companion_turn_updates
        from towr.domain.pc_aim_models import project_pc_aim_step_updates
        from towr.domain.pc_npc_aim_models import project_npc_aim_step_updates
        from towr.domain.pc_ongoing_spell_models import project_ongoing_step,project_ongoing_step_updates
        from towr.domain.pc_blunderbuss_models import project_pc_blunderbuss_nearby_updates,project_pc_battlefield_nearby_updates
        from towr.domain._pc_warped_form_projection import project_warped_form_step,project_warped_form_step_updates
        if projector is project_pc_casting_window:return project_pc_casting_window_updates(*args)
        if projector is project_pc_magic_step:return project_pc_magic_step_updates(*args)
        if projector is project_cleaving_step:return project_cleaving_step_updates(*args)
        if projector is project_companion_turn:return project_companion_turn_updates(*args)
        if projector is project_pc_aim_step:return project_pc_aim_step_updates(*args)
        if projector is project_npc_aim_step:return project_npc_aim_step_updates(*args)
        if projector is project_ongoing_step:return project_ongoing_step_updates(*args)
        if projector is project_pc_blunderbuss_nearby:return project_pc_blunderbuss_nearby_updates(*args)
        if projector is project_pc_battlefield_nearby:return project_pc_battlefield_nearby_updates(*args)
        if projector is project_warped_form_step:return project_warped_form_step_updates(*args)
        raise ValueError('this component has no canonical updates for '+projector.__name__)
    updates=_project_pc_step(state,proof,lambda **changes:changes,no_frame_projector)
    from towr.domain.pc_npc_champion_models import npc_champion_aftermath_updates
    updates=npc_champion_aftermath_updates(state,updates,proof)
    if type(updates) is not dict or updates.get('history')!=(*state.history,proof):
        raise TypeError('PC update projection must retain its exact actual proof history')
    return updates


def _project_pc_step(state,proof,materialize,delegate):
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult
    from towr.domain.pc_melee_result_models import pc_proof_executes_action
    from towr.domain.pc_giant_models import (PcGiantRollProof,PcGiantJumpProof,PcGiantThrowProof,PcGiantUnavailableProof,
        validate_giant_order,project_giant_roll,project_giant_jump,project_giant_throw,project_giant_unavailable)
    validate_giant_order(state,proof)
    from towr.domain.pc_vehicle_models import VEHICLE_PROOFS,project_vehicle_step,validate_vehicle_order
    validate_vehicle_order(state,proof)
    if type(proof) in VEHICLE_PROOFS:return materialize(history=(*state.history,proof),**project_vehicle_step(state,proof))
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof,PcGroupRetreatProof,project_group_retreat,validate_group_retreat_order
    validate_group_retreat_order(state,proof)
    from towr.domain.pc_persuade_models import PcPersuadeProof,project_persuade
    if type(proof) is PcPersuadeProof:return materialize(history=(*state.history,proof),**project_persuade(state,proof))
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof,project_prebattle_people,expected_prebattle_people
    if type(proof) is PcPrebattlePeopleProof:return materialize(history=(*state.history,proof),**project_prebattle_people(state,proof))
    if type(proof) is CombatTurnStartResult and expected_prebattle_people(state) is not None:
        raise ValueError('settle the declared prebattle opportunity before first turn')
    from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof,expected_thieving_blighter_attempt,project_thieving_blighter_theft
    if type(proof) is PcThievingBlighterTheftProof:return project_thieving_blighter_theft(state,proof,lambda **changes:materialize(history=(*state.history,proof),**changes))
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) and expected_thieving_blighter_attempt(state) is not None:
        raise ValueError('settle the actual theft opportunity before continuing')
    from towr.domain.pc_thieving_blighter_models import (PcStolenItemDropProof,PcStolenItemPickupProof,
        expected_stolen_item_drop,expected_stolen_item_pickup,project_stolen_item_step)
    if type(proof) in (PcStolenItemDropProof,PcStolenItemPickupProof):
        return materialize(history=(*state.history,proof),**project_stolen_item_step(state,proof))
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof):
        if expected_stolen_item_drop(state) is not None or expected_stolen_item_pickup(state) is not None:
            raise ValueError('settle the actual stolen item ground consequence before continuing')
    if type(proof) in (PcRetreatCoverProof,PcGroupRetreatProof):return materialize(history=(*state.history,proof),**project_group_retreat(state,proof))
    from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof,project_whirlpool_drag,validate_whirlpool_order
    validate_whirlpool_order(state,proof)
    if type(proof) is PcWhirlpoolDragProof:return materialize(history=(*state.history,proof),**project_whirlpool_drag(state,proof))
    if type(proof) is PcGiantRollProof:return materialize(history=(*state.history,proof),**project_giant_roll(state,proof))
    if type(proof) is PcGiantJumpProof:return materialize(history=(*state.history,proof),**project_giant_jump(state,proof))
    if type(proof) is PcGiantUnavailableProof:return materialize(history=(*state.history,proof),**project_giant_unavailable(state,proof))
    if type(proof) is PcGiantThrowProof:return materialize(history=(*state.history,proof),**project_giant_throw(state,proof))
    from towr.domain.pc_gullet_models import PcGulletCaptureProof,PcGulletReleaseProof,project_gullet_transition,validate_gullet_order
    validate_gullet_order(state,proof)
    if type(proof) in (PcGulletCaptureProof,PcGulletReleaseProof):
        return materialize(history=(*state.history,proof),**project_gullet_transition(state,proof))
    from towr.domain.pc_cunning_plan_models import (PcCunningPlanSignalProof,PcCunningPlanRetreatProof,
        validate_cunning_plan_order,project_cunning_plan_signal,project_cunning_plan_retreat)
    validate_cunning_plan_order(state,proof)
    if type(proof) is PcCunningPlanSignalProof:
        return materialize(history=(*state.history,proof),**project_cunning_plan_signal(state,proof))
    if type(proof) is PcCunningPlanRetreatProof:
        return materialize(history=(*state.history,proof),**project_cunning_plan_retreat(state,proof))
    from towr.domain.pc_necropolis_curse_models import expected_necropolis_curse
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    if type(proof) in (PcMagicEffectProof,CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,
            PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
        if expected_necropolis_curse(state) is not None:
            raise ValueError('settle the actual Necropolis curse before continuing the clock or Magic')
    from towr.domain.pc_battle_howl_models import (expected_battle_howl,expected_battle_howl_echo,
        PcBattleHowlProof,PcBattleHowlEchoProof,project_battle_howl)
    from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof
    from towr.domain.pc_interceptor_models import PcInterceptorAdvanceProof
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    if type(proof) in (PcInterceptorMovementProof,PcInterceptorAdvanceProof,PcBattlefieldChargeProof,
            PcPortalMovementProof,PcPortalManoeuvreProof,PcWaterManoeuvreCompletionProof):
        if expected_battle_howl(state) is not None or expected_battle_howl_echo(state) is not None:
            raise ValueError('settle the actual Battle Howl before Charge movement or reaction advance')
    from towr.domain.pc_glamourweave_models import PcGlamourweaveProof, project_glamourweave, validate_glamourweave_order
    validate_glamourweave_order(state,proof)
    from towr.domain.pc_waaagh_models import PcWaaaghProof,expected_waaagh
    if type(proof) is PcWaaaghProof:
        _same(proof,expected_waaagh(state),'Waaagh changed its actual committed Attack and battle scope')
        from towr.domain.pc_melee_result_models import build_pc_melee_attack
        from towr.domain.pc_glamourweave_models import attack_glamourweave,GlamourAttackKind
        from towr.domain.pc_enchanted_drinks_models import validate_whisper_speech_order
        validate_whisper_speech_order(state,proof)
        build_pc_melee_attack(state,weapon_intent=proof.attack_intent)
        if attack_glamourweave(state,proof.attack_intent,GlamourAttackKind.ORDINARY) is not None:
            raise ValueError('settle the actual Glamourweave exposure before the cry')
        return materialize(history=(*state.history,proof))
    if type(proof) is PcAttackProof and expected_waaagh(state) is not None:
        raise ValueError('settle the actual Waaagh cry before its Attack')
    if type(proof) is PcGlamourweaveProof:
        return materialize(history=(*state.history,proof),**project_glamourweave(state,proof))
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    spec=state.source.battlefield
    from towr.domain.pc_necromancy_battlefield_models import PcDwellersBurial, expected_dwellers_burial
    from towr.domain.pc_raise_dead_models import (
        PcSkeletonOrderProof, PcSkeletonExpiryProof, expected_skeleton_order, expected_skeleton_expiry,
        project_skeleton_expiry,
    )
    from towr.domain.turn_models import CombatTurnStartResult, CombatActionSlotResult, CombatRoundAdvanceResult
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd, expected_spectral_end, project_spectral_end
    if type(proof) is PcSpectralEnd:
        return materialize(**project_spectral_end(state,proof))
    if expected_spectral_end(state) is not None:
        raise ValueError('settle the actual Spectral Steed expiry before the next phase')
    if type(proof) is PcDwellersBurial:
        _same(proof, expected_dwellers_burial(state), 'burial requires the actual corpse, death and active spell')
        return materialize(history=(*state.history,proof))
    if type(proof) is PcSkeletonOrderProof:
        _same(proof, expected_skeleton_order(state), 'skeleton orders retain their exact caster turn and body')
        return materialize(history=(*state.history,proof))
    if type(proof) is PcSkeletonExpiryProof:
        _same(proof, expected_skeleton_expiry(state), 'skeleton expiry retains the actual spell and remains')
        return materialize(history=(*state.history,proof), **project_skeleton_expiry(state,proof))
    from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
    if type(proof) in (CombatTurnStartResult, CombatActionSlotResult, CombatRoundAdvanceResult,
            PcSpellRoundAdvanceProof, PcTurnEndProof, PcIncapacitatedTurnEndProof):
        if expected_skeleton_expiry(state) is not None:
            raise ValueError('settle expired skeletons before continuing the clock')
        if expected_skeleton_order(state) is not None:
            raise ValueError('settle the free order before continuing the caster turn')
        if expected_dwellers_burial(state) is not None:
            raise ValueError('the Dwellers must bury the confirmed corpse before the clock continues')
    from towr.domain.pc_bilocation_combat import project_bilocation_step
    bilocation = project_bilocation_step(state, proof)
    if bilocation is not None:
        return materialize(history=(*state.history, proof), **bilocation)
    from towr.domain.pc_raise_dead_models import (
        PcInitialSkeletonAppearance, expected_initial_skeleton_appearance, project_initial_skeleton,
    )
    appearance = expected_initial_skeleton_appearance(state)
    if type(proof) is PcInitialSkeletonAppearance:
        _same(proof,appearance,'initial skeleton retains its actual previous spell and remains')
        return materialize(history=(*state.history,proof), **project_initial_skeleton(state,proof))
    if appearance is not None:
        raise ValueError('settle initial raised bodies before continuing')
    from towr.domain.pc_spectral_steed_models import (
        PcSpectralArrival,expected_initial_spectral_arrival,project_initial_spectral_arrival,
    )
    if type(proof) is PcSpectralArrival:
        return materialize(**project_initial_spectral_arrival(state,proof))
    if expected_initial_spectral_arrival(state) is not None:
        raise ValueError('settle initial Spectral Steed arrivals before continuing')
    from towr.domain.pc_apparition_models import (
        PcInitialApparitionAppearance, expected_initial_apparition, project_initial_apparition,
    )
    if type(proof) is PcInitialApparitionAppearance:
        return materialize(history=(*state.history,proof),**project_initial_apparition(state,proof))
    if expected_initial_apparition(state) is not None:
        raise ValueError('settle initial apparition before continuing')
    from towr.domain.pc_pit_of_despair_models import PcInitialPitBurial, expected_initial_pit_burial
    initial_burial = expected_initial_pit_burial(state)
    if type(proof) is PcInitialPitBurial:
        _same(proof, initial_burial, 'initial Pit must retain its actual confirmed burial')
        return materialize(history=(*state.history, proof))
    if initial_burial is not None:
        raise ValueError('settle initial Pit burials before continuing')
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing, expected_initial_ageing, project_initial_ageing
    if type(proof) is PcInitialAgeing:
        return materialize(history=(*state.history,proof), **project_initial_ageing(state,proof))
    if expected_initial_ageing(state) is not None:
        raise ValueError('settle initial ageing before continuing')
    from towr.domain.pc_seance_models import PcInitialVoiceLoss, expected_initial_voice_loss
    voice_loss = expected_initial_voice_loss(state)
    if type(proof) is PcInitialVoiceLoss:
        _same(proof, voice_loss, 'initial stolen voice requires its confirmed source')
        return materialize(history=(*state.history,proof))
    if voice_loss is not None:
        raise ValueError('settle initial stolen voices before continuing')
    from towr.domain.pc_initial_material_models import (
        INITIAL_MATERIAL_PROOFS, expected_initial_material_effect, project_initial_material_effect,
    )
    if type(proof) in INITIAL_MATERIAL_PROOFS:
        return materialize(history=(*state.history,proof), **project_initial_material_effect(state,proof))
    if expected_initial_material_effect(state) is not None:
        raise ValueError('settle initial material effects before continuing')
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture, expected_daemon_departure, project_daemon_departure
    departure = expected_daemon_departure(state)
    if type(proof) is PcDaemonDeparture:
        _same(proof, departure, 'Daemon departure must retain its actual cause and manifestation')
        return materialize(history=(*state.history, proof), **project_daemon_departure(state, proof))
    if departure is not None:
        raise ValueError('settle the actual Daemon departure before continuing')
    from towr.domain.pc_fascinating_rift_models import (
        PcFascinatingRiftClose, expected_fascinating_rift_close, project_fascinating_rift_close,
    )
    if type(proof) is PcFascinatingRiftClose:
        _same(proof, expected_fascinating_rift_close(state), 'Rift closure requires actual entry or emergence')
        return materialize(history=(*state.history, proof), **project_fascinating_rift_close(state, proof))
    if type(proof) in (CombatTurnStartResult, CombatActionSlotResult, CombatRoundAdvanceResult,
            PcSpellRoundAdvanceProof, PcTurnEndProof, PcIncapacitatedTurnEndProof, PcBattlefieldMoveProof, PcAttackProof):
        if expected_fascinating_rift_close(state) is not None:
            raise ValueError('settle the actual Fascinating Rift closure before continuing the clock')
    from towr.domain.pc_pit_of_despair_models import (
        PcPitDeadline, PcPitRelease, expected_pit_deadline, pit_burial, pit_turn_declaration, project_pit_release,
    )
    from towr.domain.turn_models import CombatActionSlotResult
    if type(proof) is CombatActionSlotResult and state.round_state.active_turn is not None:
        actor = state.round_state.active_turn.actor_id
        from towr.domain.pc_bray_magic_models import devolved
        if devolved(state,actor):
            raise ValueError('Devolve placid body cannot reserve a voluntary action')
        burial = pit_burial(state,actor)
        selected = pit_turn_declaration(state,actor)
        if (burial is not None or selected is not None) and proof.slot.declaration != selected:
            raise ValueError('Pit actions require the actual release or a permitted action without movement')
        from towr.domain.pc_pit_of_despair_models import PIT_ESCAPE
        turn = state.round_state.active_turn
        if any(slot.declaration == PIT_ESCAPE for slot in turn.action_slots):
            raise ValueError('escape from the Pit consumes the Monstrosity turn')
    if spec is not None and (spec.improvised_spells or spec.combustible_objects or spec.fire_zones
            or spec.weather_hazards or spec.water_needs or spec.earth_spirit_orders):
        from towr.domain.pc_petty_hazard_models import validate_petty_hazard_order
        validate_petty_hazard_order(state,proof)
    if spec is not None and spec.earth_spirit_orders:
        from towr.domain.pc_earth_spirit_models import (
            PcEarthSpiritOrderProof, expected_free_earth_spirit_order, project_earth_spirit_order,
        )
        if type(proof) is PcEarthSpiritOrderProof and proof.execution is None:
            return materialize(history=(*state.history,proof),**project_earth_spirit_order(state,proof))
        if type(proof) in (CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof):
            if expected_free_earth_spirit_order(state) is not None:
                raise ValueError('settle the actual free Earth Spirit order before voluntary continuation')
    if spec is not None and spec.quick_changes:
        from towr.domain.pc_social_identity_models import PcQuickChangeProof, expected_quick_change, project_pc_quick_change
        from towr.domain.turn_models import CombatTurnStartResult
        if type(proof) is PcQuickChangeProof:
            return materialize(history=(*state.history,proof),**project_pc_quick_change(state,proof))
        if type(proof) is CombatTurnStartResult and expected_quick_change(state) is not None:
            raise ValueError('resolve the confirmed Quick Change before starting the first turn')
    if spec is not None and spec.toxin_exposures and not pc_uses_faith_journal(state):
        plain_materialize=materialize
        def materialize(**updates):
            from towr.domain.pc_ailment_prayer_models import refresh_pc_ailment_conditions
            refresh_pc_ailment_conditions(state,proof,updates)
            return plain_materialize(**updates)
    if spec is not None and (spec.investigation_opportunities or spec.arcane_observations or spec.spites):
        from towr.domain.pc_investigation_models import PcInvestigationProof, project_investigation, select_investigation
        from towr.domain.turn_models import CombatActionSlotResult
        if type(proof) is PcInvestigationProof:
            return materialize(history=(*state.history,proof),**project_investigation(state,proof))
        if type(proof) is CombatActionSlotResult and select_investigation(state,incidental=True) is not None:
            raise ValueError('settle the actual incidental discovery before taking an action')
    if spec is not None and spec.distract_opportunities:
        from towr.domain.turn_models import CombatTurnStartResult, CombatActionSlotResult, CombatRoundAdvanceResult
        if type(proof) in (CombatTurnStartResult, CombatActionSlotResult, CombatRoundAdvanceResult):
            from towr.domain.pc_distraction_models import expected_pc_distract_end
            if expected_pc_distract_end(state) is not None:
                raise ValueError('settle the actual distraction before continuing the combat clock')
    if type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof,PcAttackProof):
        from towr.domain.pc_steer_clear_models import expected_pc_steer_clear
        if expected_pc_steer_clear(state) is not None:
            raise ValueError('resolve the actual Steer Clear before the next combat action')
    from towr.domain.pc_chariot_models import PcChariotControlProof, project_chariot_control
    if type(proof) is PcChariotControlProof:
        return materialize(history=(*state.history,proof),**project_chariot_control(state,proof))
    from towr.domain.pc_steer_clear_models import PcSteerClearProof, project_pc_steer_clear
    if type(proof) is PcSteerClearProof:
        return materialize(history=(*state.history,proof),**project_pc_steer_clear(state,proof))
    from towr.domain.pc_interceptor_models import project_pc_interceptor,validate_interceptor_clock_order,project_interceptor_strike
    intercepted=project_pc_interceptor(state,proof)
    if intercepted is not None:return materialize(history=(*state.history,proof),**intercepted)
    intercepted=project_interceptor_strike(state,proof)
    if intercepted is not None:return materialize(history=(*state.history,proof),**intercepted)
    from towr.domain.pc_stand_and_shoot_models import project_stand_and_shoot
    stand_and_shoot = project_stand_and_shoot(state, proof)
    if stand_and_shoot is not None:
        return materialize(history=(*state.history,proof), **stand_and_shoot)
    validate_interceptor_clock_order(state,proof)
    from towr.domain.pc_gauntlet_models import (PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof,
        expected_gauntlet_challenge,project_gauntlet)
    from towr.domain.pc_enchanted_drinks_models import PcEnchantedDrinkProof, PcWhisperRecoverProof, project_enchanted_drink
    if type(proof) in (PcGauntletPickupProof,PcEnchantedDrinkProof,PcWhisperRecoverProof):
        if expected_gauntlet_challenge(state) is not None:
            raise ValueError('actual Gauntlet duel event precedes enchanted item use')
    if type(proof) is PcGauntletPickupProof:
        from towr.domain.pc_ingestion_models import validate_pc_ingestion_order
        from towr.domain.pc_enchanted_drinks_models import validate_enchanted_drink_order
        validate_pc_ingestion_order(state,proof)
        validate_enchanted_drink_order(state,proof)
    if type(proof) in (PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof):
        return materialize(history=(*state.history,proof),**project_gauntlet(state,proof))
    if type(proof) in (PcEnchantedDrinkProof,PcWhisperRecoverProof):
        return materialize(history=(*state.history,proof),**project_enchanted_drink(state,proof))
    from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof,project_npc_potion
    if type(proof) is PcNpcPotionRecoverProof:
        if expected_gauntlet_challenge(state) is not None:
            raise ValueError('actual Gauntlet duel event precedes potion use')
        from towr.domain.pc_ingestion_models import validate_pc_ingestion_order
        from towr.domain.pc_enchanted_drinks_models import validate_enchanted_drink_order
        validate_pc_ingestion_order(state,proof)
        validate_enchanted_drink_order(state,proof)
        return materialize(**project_npc_potion(state,proof))
    from towr.domain.pc_ingestion_models import INGESTION_PROOFS,project_pc_ingestion,ingestion_ordinary_preparation
    if type(proof) in INGESTION_PROOFS:
        return materialize(history=(*state.history,proof),**project_pc_ingestion(state,proof))
    from towr.domain.pc_hazard_stagger_models import (
        PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof,
        apply_pc_hazard_stagger,apply_pc_hazard_profile_ack,apply_pc_hazard_conditions,
    )
    if type(proof) in (PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof):
        updates={}
        {PcHazardStaggerProof:apply_pc_hazard_stagger,PcHazardProfileAck:apply_pc_hazard_profile_ack,
            PcHazardConditionsProof:apply_pc_hazard_conditions}[type(proof)](state,proof,updates)
        return materialize(history=(*state.history,proof),**updates)
    from towr.domain.pc_portal_give_ground_models import (
        PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck,
        apply_pc_portal_give_ground,apply_pc_portal_give_ground_profile_ack,
    )
    if type(proof) in (PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck):
        updates={}
        {PcPortalGiveGroundProof:apply_pc_portal_give_ground,
            PcPortalGiveGroundProfileAck:apply_pc_portal_give_ground_profile_ack}[type(proof)](state,proof,updates)
        return materialize(history=(*state.history,proof),**updates)
    from towr.domain.pc_perception_models import PcPerceptionProof,project_pc_perception
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof, project_short_size_hiding
    if type(proof) is PcShortSizeHidingProof:
        return materialize(history=(*state.history,proof), **project_short_size_hiding(state, proof))
    if type(proof) is PcPerceptionProof:
        from towr.domain.pc_ingestion_models import validate_pc_ingestion_order
        validate_pc_ingestion_order(state,proof)
        from towr.domain.pc_enchanted_drinks_models import validate_enchanted_drink_order
        validate_enchanted_drink_order(state,proof)
        return materialize(history=(*state.history,proof),**project_pc_perception(state,proof))
    from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof,project_troll_stupidity,expected_troll_stupidity
    if type(proof) is PcTrollStupidityProof:
        return materialize(history=(*state.history,proof),**project_troll_stupidity(state,proof))
    if type(proof) is PcNpcDistractionExpiredProof:
        return project_pc_npc_status_step(state,proof,lambda **changes:materialize(history=(*state.history,proof),**changes),
            blood_rage=None,grudge_encounter=None,distraction_expiry=expected_pc_npc_distraction_expiry(state),
            exit_actor=None,exit_proof=None)
    from towr.domain.pc_hatred_models import PcHatredProof, project_pc_hatred
    if type(proof) is PcHatredProof:
        return materialize(history=(*state.history,proof),**project_pc_hatred(state,proof))
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult
    from towr.domain.pc_melee_result_models import pc_proof_executes_action
    from towr.domain.turn_models import CombatRoundAdvanceResult
    from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,
            PcTurnEndProof,PcIncapacitatedTurnEndProof,PcGoldenVoiceProof,
            PcBattlefieldMoveProof,PcBriarrootWeaponApproachProof,PcNetApproachProof) or pc_proof_executes_action(proof) or (
                spec is not None and spec.toxin_exposures and ingestion_ordinary_preparation(proof)):
        from towr.domain.pc_ingestion_models import validate_pc_ingestion_order
        validate_pc_ingestion_order(state,proof)
        from towr.domain.pc_enchanted_drinks_models import validate_enchanted_drink_order
        validate_enchanted_drink_order(state,proof)
        if expected_gauntlet_challenge(state) is not None:
            raise ValueError('actual Gauntlet duel event precedes ordinary action or clock')
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult) or pc_proof_executes_action(proof):
        from towr.domain.pc_hatred_models import require_settled_hatred
        require_settled_hatred(state)
        if expected_troll_stupidity(state) is not None:
            raise ValueError('settle actual Troll Stupidity before a Test/action')
    from towr.domain.pc_feigned_flight_models import (
        PcFeignedFlightProof,project_pc_feigned_flight,validate_feigned_flight_order,
    )
    validate_feigned_flight_order(state,proof)
    if type(proof) is PcFeignedFlightProof:
        return materialize(history=(*state.history,proof),**project_pc_feigned_flight(state,proof))
    from towr.domain.pc_magic_minion_models import project_magic_minion_ack
    magic_ack=project_magic_minion_ack(state,proof)
    if magic_ack is not None:return materialize(history=(*state.history,proof),**magic_ack)
    from towr.domain.pc_screaming_skull_models import (
        PcSkullAttackProof, PcSkullBreakProof, project_skull_attack, project_skull_strike,
        selected_skull_order, selected_skull_strike,
    )
    from towr.domain.pc_vitae_models import PcVitaeProof, project_vitae, selected_vitae
    if type(proof) is PcSkullAttackProof:
        return materialize(history=(*state.history,proof),**project_skull_attack(state,proof))
    if type(proof) in (CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
        if selected_skull_order(state) is not None:
            raise ValueError('settle the actual skull order before continuing its caster’s turn')
    from towr.domain.pc_spatial_illusion_models import (
        PcCrystalColumnCrossing,PcShimmeringBeastProof,expected_column_crossing,project_beast_action,selected_beast_action,
    )
    if type(proof) is PcCrystalColumnCrossing:
        _same(proof,expected_column_crossing(state),'Crystal Column crossing changed its actual spell or movement')
        return materialize(history=(*state.history,proof))
    if type(proof) is PcShimmeringBeastProof and proof.receipt is None:
        return materialize(history=(*state.history,proof),**project_beast_action(state,proof))
    from towr.domain.pc_social_illusion_models import (
        PcSocialIllusionInspectionProof, prepare_social_illusion_inspection, project_social_illusion_inspection,
    )
    from towr.domain.pc_changeling_models import ChangelingObservationProof,prepare_changeling_observation,project_changeling_observation
    from towr.domain.pc_changeling_models import ChangelingTransformationProof,ChangelingBlockedProof,expected_changeling_transformation,project_changeling_transformation
    if type(proof) in (ChangelingTransformationProof, ChangelingBlockedProof):
        return materialize(history=(*state.history,proof),**project_changeling_transformation(state,proof))
    if type(proof) in (CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) and expected_changeling_transformation(state) is not None:
        raise ValueError('settle the actual Changeling transformation before continuing')
    if type(proof) is ChangelingObservationProof:
        return materialize(history=(*state.history,proof),**project_changeling_observation(state,proof))
    if type(proof) in (CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) and prepare_changeling_observation(state) is not None:
        raise ValueError('settle the actual Changeling observation before continuing')
    if type(proof) is PcSocialIllusionInspectionProof:
        return materialize(history=(*state.history,proof),**project_social_illusion_inspection(state,proof))
    from towr.domain.pc_apparition_models import (
        PcApparitionDiscovery, PcApparitionReassurance, prepare_apparition_discovery, project_apparition_check,
    )
    if type(proof) is PcApparitionDiscovery:
        return materialize(history=(*state.history,proof),**project_apparition_check(state,proof))
    if spec is not None and spec.apparitions and type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof):
        if prepare_apparition_discovery(state) is not None:
            raise ValueError('settle the affected actor’s apparition check before closing its turn')
    if type(proof) in (CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof):
        if prepare_social_illusion_inspection(state) is not None:
            raise ValueError('settle the actual social Illusion inspection before its action slot')
    projected=project_pc_priority_step(state,proof,materialize,delegate)
    if projected is not None:
        return projected
    from towr.domain.pc_monster_breath_models import PcMonsterBreathProof,project_monster_breath
    if type(proof) is PcMonsterBreathProof:
        return materialize(history=(*state.history,proof),**project_monster_breath(state,proof))
    from towr.domain.pc_profile_critical_models import project_mounted_profile_critical
    critical=project_mounted_profile_critical(state,proof)
    if critical is not None:return materialize(history=(*state.history,proof),**critical)
    from towr.domain.pc_monster_regeneration_models import PcTrollRegenerationProof, PcMonstrousRegenerationProof, project_pc_regeneration
    if type(proof) in (PcTrollRegenerationProof,PcMonstrousRegenerationProof):
        return materialize(history=(*state.history,proof),**project_pc_regeneration(state,proof))
    from towr.domain.pc_beast_command_models import project_pc_beast_step
    beast=project_pc_beast_step(state,proof)
    if beast is not None:return materialize(history=(*state.history,proof),**beast)
    from towr.domain.pc_justice_models import pc_justice_empty_turn
    if type(proof) is PcIncapacitatedTurnEndProof and pc_justice_empty_turn(state):
        # Mandatory physical/area/fire owners above have first refusal. A
        # living defeated body then gets its genuine end phase, with no
        # tactical swap, Aim, pickup, Reload or paid Recover in between.
        if expected_pc_npc_distraction_expiry(state) is not None:
            raise ValueError('confirmed focus death must settle before the living defeated end phase')
        def finish_empty(**updates):
            from towr.domain.pc_tool_models import reconcile_native_tool_losses
            updates=reconcile_native_tool_losses(state,proof,updates)
            updates=weighted_nets_after_equipment(state,proof,updates)
            updates=_inventory_conditions(state,updates)
            updates.setdefault('magic_modifiers',consume_magic_modifiers(state.magic_modifiers,proof))
            if not updates.get('pending',state.pending) and updates.get('pending_wound',state.pending_wound) is None:
                updates['pending_actor_id']=None
            return materialize(history=(*state.history,proof),**updates)
        return project_pc_clock_end(state,proof,finish_empty)
    from towr.domain.pc_shield_models import (PcShieldApproachProof,expected_pc_shield_approach,
        pc_shield_approach_updates)
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof,npc_shield_pickup_updates
    from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof,project_pc_bound_weapon
    from towr.domain.pc_melee_result_models import pc_melee_briarroot_weapon_recovery
    from towr.domain.pc_generated_talents import (PcWildAttackProof,PcDefensiveStanceProof,
        expected_wild_attack,pending_wild_attack,expected_defensive_stance)
    wild = expected_wild_attack(state)
    stance = expected_defensive_stance(state)
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof,expected_pc_weapon_swap,apply_pc_weapon_swap
    swap=expected_pc_weapon_swap(state)
    if swap is not None and type(proof) is not PcWeaponSwapProof:
        raise ValueError('selected weapon swap must precede the committed action')
    if wild is not None and type(proof) is not PcWildAttackProof:
        raise ValueError('selected Wild Attack price must precede the Melee Test')
    paid=pending_wild_attack(state)
    if paid is not None:
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        from towr.domain.pc_bash_attack_models import pending_bash_decision
        bash_price=pending_bash_decision(state)
        expected_type=(PcImmediateStrikeProof if bash_price is not None
            and paid.action_id==bash_price.grant.id else PcHelpProof if paid.intent is not None
            and paid.intent.action is CombatActionKind.HELP else PcAttackProof)
        if type(proof) is not expected_type:
            raise ValueError('paid Wild Attack must be consumed by its actual next Melee Test')
    if stance is not None and type(proof) is not PcDefensiveStanceProof:
        raise ValueError('selected Defensive Stance must replace this pending miss Staggered')
    if pc_melee_unsupported(state) is not None:
        raise ValueError('unsupported PC consequence cannot be silently continued')
    from towr.domain.pc_countercasting_models import (CASTING_WINDOW_PROOFS,project_pc_casting_window,
        expected_countercasting_miscast)
    from towr.domain.pc_ongoing_spell_models import ONGOING_PROOFS,project_ongoing_step,expected_ongoing_miscast
    if type(proof) in ONGOING_PROOFS:
        return delegate(project_ongoing_step,state,proof)
    if type(proof) in CASTING_WINDOW_PROOFS:
        return delegate(project_pc_casting_window,state,proof)
    if expected_pit_deadline(state) is not None and type(proof) is not PcPitDeadline:
        raise ValueError('the declared Pit deadline must resolve before ordinary continuation')
    if type(proof) in MAGIC_PROOFS:
        return delegate(project_pc_magic_step,state,proof)
    from towr.domain.pc_silver_horn_models import (SILVER_HORN_PROOFS,PcSilverHornActionProof,
        ready_silver_horn_response,project_silver_horn)
    if type(proof) in SILVER_HORN_PROOFS:
        if type(proof) is PcSilverHornActionProof:
            from towr.domain.pc_ingestion_models import validate_pc_ingestion_order
            from towr.domain.pc_enchanted_drinks_models import validate_enchanted_drink_order
            validate_pc_ingestion_order(state,proof)
            validate_enchanted_drink_order(state,proof)
            if expected_gauntlet_challenge(state) is not None:
                raise ValueError('actual Gauntlet duel event precedes Silver Horn')
        return materialize(history=(*state.history,proof),**project_silver_horn(state,proof))
    if ready_silver_horn_response(state):
        raise ValueError('Silver Horn must settle the declared actual recipients before continuation')
    if type(proof) is PcPitRelease:
        updates = project_pit_release(state,proof)
        updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
        return materialize(history=(*state.history,proof),**updates)
    if type(proof) is PcBoundWeaponDestructionProof:
        updates=weighted_nets_after_equipment(state,proof,project_pc_bound_weapon(state,proof))
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,updates))
    if not state.pending and state.pending_wound is None and (
            state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None or expected_ongoing_miscast(state) is not None
            or expected_countercasting_miscast(state) is not None or expected_magic_interruption(state) is not None):
        raise ValueError('mandatory magic or skipped Casting must precede ordinary continuation')
    from towr.domain.pc_hail_arrow_models import PcReactionChargeAbandonedProof,expected_reaction_charge_abandonment
    if type(proof) is PcReactionChargeAbandonedProof:
        _same(proof,expected_reaction_charge_abandonment(state),'abandoned Charge must retain the actual completed reaction')
        return materialize(history=(*state.history,proof),round_state=proof.round_state)
    if (type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof,CombatActionSlotResult)
            or pc_proof_executes_action(proof)) and expected_reaction_charge_abandonment(state) is not None:
        raise ValueError('settle the original Charge slot after its actual completed reaction')
    if type(proof) is PcAimConsumptionProof:
        return delegate(project_pc_aim_step,state,proof)
    if expected_pc_aim_consumption(state) is not None:
        raise ValueError('actual Aim consumption must precede another transition')
    if type(proof) is PcNpcAimConsumptionProof:
        return delegate(project_npc_aim_step,state,proof)
    if expected_npc_aim_consumption(state) is not None:
        raise ValueError('actual NPC Aim consumption must precede another transition')
    if type(proof) in (PcAimProof,PcAimSecondActionProof):
        return delegate(project_pc_aim_step,state,proof)
    if build_pc_aim_second_action(state) is not None:
        raise ValueError('selected funded Aim Second Action must precede turn end or another transition')
    if type(proof) is PcBlunderbussNearbyProof:
        return delegate(project_pc_blunderbuss_nearby,state,proof)
    if type(proof) in BATTLEFIELD_NEARBY_PROOFS:
        return delegate(project_pc_battlefield_nearby,state,proof)
    if (current_pc_blunderbuss_wave(state) is not None and not state.pending
            and state.pending_wound is None):
        raise ValueError('nearby impacts and target lifecycles must complete before ordinary continuation')
    if (state.pending_wound is None and state.pending
            and type(state.pending[0]) is NearbyTargetsStaggerRequest):
        raise ValueError('nearby effects and acknowledgements must complete before another transition')
    from towr.domain.pc_cleaving_blow_models import CLEAVING_PROOFS,current_cleaving_wave,expected_cleaving_start
    if type(proof) in CLEAVING_PROOFS:
        from towr.domain._pc_cleaving_blow_projection import project_cleaving_step
        return delegate(project_cleaving_step,state,proof)
    if not state.pending and state.pending_wound is None and (
            current_cleaving_wave(state) is not None or expected_cleaving_start(state) is not None):
        raise ValueError('the actual Cleaving Blow wave must precede ordinary continuation')
    from towr.domain.pc_riposte_models import (
        PcRiposteProof, PcRiposteProfileAck, expected_riposte_profile_ack, pending_riposte, project_riposte,
    )
    if type(proof) in (PcRiposteProof, PcRiposteProfileAck):
        return materialize(history=(*state.history,proof), **project_riposte(state, proof))
    if expected_riposte_profile_ack(state) is not None:
        raise ValueError('Riposte must acknowledge its actual profile Wound before continuation')
    from towr.domain.turn_models import CombatActionSlotResult
    if (type(proof) in (PcAttackProof, PcTurnEndProof, PcIncapacitatedTurnEndProof, CombatActionSlotResult)
            and pending_riposte(state) is not None):
        raise ValueError('Riposte must settle its actual victorious Defence before continuing the turn')
    from towr.domain.pc_npc_champion_models import project_npc_champion_step
    from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof,project_pc_golden_voice
    if type(proof) is PcGoldenVoiceProof:
        return materialize(history=(*state.history,proof),**project_pc_golden_voice(state,proof))
    from towr.domain.pc_distraction_models import (
        PcDistractEnded, PcDistractProof, PcDistractRecovery, project_distract_end,
        project_distract_recovery, project_pc_distract,
    )
    if type(proof) is PcDistractRecovery:
        return materialize(history=(*state.history,proof),**project_distract_recovery(state,proof))
    if type(proof) is PcDistractProof:
        return materialize(history=(*state.history,proof),**project_pc_distract(state,proof))
    from towr.domain.pc_whistleblower_models import (PcWhistleblowerSignalProof, PcWhistleblowerArrivalProof,
        project_whistleblower, expected_whistleblower_signal, expected_whistleblower_arrival)
    if type(proof) in (PcWhistleblowerSignalProof,PcWhistleblowerArrivalProof):
        return materialize(history=(*state.history,proof),**project_whistleblower(state,proof))
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
        if expected_whistleblower_signal(state) is not None or expected_whistleblower_arrival(state) is not None:
            raise ValueError('settle the actual Whistleblower signal or arrival before continuing the clock')
    from towr.domain.pc_battle_howl_models import (PcBattleHowlProof,PcBattleHowlEchoProof,
        expected_battle_howl,expected_battle_howl_echo,project_battle_howl)
    if type(proof) in (PcBattleHowlProof,PcBattleHowlEchoProof):
        return materialize(history=(*state.history,proof),**project_battle_howl(state,proof))
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
        if expected_battle_howl(state) is not None or expected_battle_howl_echo(state) is not None:
            raise ValueError('settle the actual Battle Howl before continuing the clock')
    from towr.domain.pc_vampire_models import PcVampireFeedingProof,expected_vampire_feeding,project_vampire_feeding
    if type(proof) is PcVampireFeedingProof:
        return materialize(history=(*state.history,proof),**project_vampire_feeding(state,proof))
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
        if expected_vampire_feeding(state) is not None:
            raise ValueError('settle the actual Vampire feeding before continuing')
    from towr.domain.pc_innate_priest_models import (PcInnateSigmarProof,PcInnateBeaconProof,
        expected_innate_sigmar,project_innate_sigmar,project_innate_beacon)
    if type(proof) is PcInnateSigmarProof:return materialize(history=(*state.history,proof),**project_innate_sigmar(state,proof))
    if type(proof) is PcInnateBeaconProof:return materialize(history=(*state.history,proof),**project_innate_beacon(state,proof))
    from towr.domain.pc_taal_priest_models import PcInnateTanglefootProof,project_innate_tanglefoot
    if type(proof) is PcInnateTanglefootProof:return materialize(history=(*state.history,proof),**project_innate_tanglefoot(state,proof))
    from towr.domain.pc_charging_bull_models import PcChargingBullProof,project_charging_bull
    if type(proof) is PcChargingBullProof:return materialize(history=(*state.history,proof),**project_charging_bull(state,proof))
    from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalProof,project_swarm_environment_test
    if type(proof) is PcSwarmEnvironmentalProof:return materialize(history=(*state.history,proof),**project_swarm_environment_test(state,proof))
    if type(proof) in (CombatActionSlotResult,PcTurnEndProof) and expected_innate_sigmar(state) is not None:
        raise ValueError('settle the actual innate Sigmar Favour before continuing')
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof, project_cooler_heads_action
    if type(proof) is PcCoolerHeadsActionProof:
        return materialize(history=(*state.history,proof),**project_cooler_heads_action(state,proof))
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof, project_group_distract
    if type(proof) is PcGroupDistractProof:
        return materialize(history=(*state.history,proof),**project_group_distract(state,proof))
    from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrderProof, project_earth_spirit_order
    if type(proof) is PcEarthSpiritOrderProof:
        return materialize(history=(*state.history,proof),**project_earth_spirit_order(state,proof))
    from towr.domain.pc_spectral_steed_models import PcSpectralMountProof, project_spectral_mount, spectral_mount_available
    if type(proof) is PcSpectralMountProof:
        return materialize(history=(*state.history,proof),**project_spectral_mount(state,proof))
    if type(proof) is PcVitaeProof:
        return materialize(history=(*state.history,proof),**project_vitae(state,proof))
    if type(proof) is PcSkullBreakProof:
        return materialize(history=(*state.history,proof),**project_skull_strike(state,proof))
    turn = state.round_state.active_turn
    if pc_proof_executes_action(proof) and turn is not None and turn.action_slots:
        if (selected_vitae(state) is not None or selected_skull_strike(state) is not None
                or spectral_mount_available(state) is not None):
            raise ValueError('execute the reserved necromantic item action before another action')
    if type(proof) is PcShimmeringBeastProof:
        return materialize(history=(*state.history,proof),**project_beast_action(state,proof))
    if type(proof) is PcApparitionReassurance:
        return materialize(history=(*state.history,proof),**project_apparition_check(state,proof))
    if spec is not None and (spec.crystal_columns or spec.shimmering_beast_actions):
        from towr.domain.pc_melee_result_models import pc_proof_executes_action
        if type(proof) in (CombatActionSlotResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
            if expected_column_crossing(state) is not None or selected_beast_action(state,paid=False) is not None:
                raise ValueError('settle the actual spatial illusion before voluntary continuation')
            if type(proof) is PcAttackProof and selected_beast_action(state,paid=True) is not None:
                raise ValueError('Attack must consume its declared target illusion')
    if type(proof) is PcDistractEnded:
        return materialize(history=(*state.history,proof),**project_distract_end(state,proof))
    from towr.domain.pc_scrutiny_models import PcScrutinyProof,project_pc_scrutiny
    if type(proof) is PcScrutinyProof:
        return materialize(history=(*state.history,proof),**project_pc_scrutiny(state,proof))
    from towr.domain.pc_hold_line_models import HOLD_LINE_PROOFS,project_pc_hold_line,validate_pc_hold_line_order
    if type(proof) in HOLD_LINE_PROOFS:
        return materialize(history=(*state.history,proof),**project_pc_hold_line(state,proof))
    validate_pc_hold_line_order(state,proof)
    champion_step=project_npc_champion_step(state,proof)
    if champion_step is not None:
        return champion_step
    from towr.domain.pc_bash_attack_models import expected_bash_decision,pending_bash_decision,build_pc_bash_strike
    from towr.domain.pc_immediate_attack_models import PcBashDecisionProof,PcImmediateStrikeProof
    bash_decision=expected_bash_decision(state)
    if bash_decision is not None or type(proof) is PcBashDecisionProof:
        _same(proof,bash_decision,'Bash must settle its actual first-Stagger permission once')
        return materialize(history=(*state.history,proof))
    bash_pending=pending_bash_decision(state)
    bash_strike=build_pc_bash_strike(state)
    if bash_strike is not None and type(proof) is not PcImmediateStrikeProof:
        if wild is None or type(proof) is not PcWildAttackProof:
            raise ValueError('the committed immediate Bash strike must precede ordinary continuation')
    if bash_pending is not None and bash_strike is None:
        from towr.domain.pc_bash_attack_models import expected_bash_pc_shield_release,expected_bash_pc_swap
        ready=expected_bash_pc_shield_release(state) or expected_bash_pc_swap(state)
        if ready is None or proof!=ready:
            raise ValueError('Bash must complete its committed physical equipment readiness')
    from towr.domain.pc_monstrosity_attack_models import build_pc_monstrosity_strike
    monster_strike = None if bash_pending is not None else build_pc_monstrosity_strike(state)
    if monster_strike is not None and type(proof) is not PcImmediateStrikeProof:
        raise ValueError('actual Monstrosity strike must precede turn continuation')
    demigryph_strike=build_pc_demigryph_strike(state)
    if bash_pending is None and demigryph_strike is not None and type(proof) is not PcDemigryphStrikeProof:
        raise ValueError('the committed same-action Demigryph strike must precede turn end')
    combat, scenario = state.round_state, state.source
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_companion_turn_models import companion_uses_recovery_turn
    from towr.domain.pc_broken_battlefield_models import pc_broken_run_selected
    from towr.domain.pc_condition_recover_models import build_condition_recover, PcConditionRecoverProof
    if (combat.active_turn is not None and pc_companion(state, combat.active_turn.actor_id) is not None
            and companion_uses_recovery_turn(state)
            and not pc_broken_run_selected(state)):
        from towr.domain.pc_companion_turn_models import project_companion_turn
        return delegate(project_companion_turn,state,proof)
    approach = expected_pc_npc_approach(state)
    if approach is not None and type(proof) is not PcNpcApproachProof:
        raise ValueError('NPC free approach must precede its ordinary action')
    shield_release = expected_pc_shield_release(state)
    if shield_release is not None and type(proof) is not PcShieldReleaseProof:
        raise ValueError('weapon-first shield release must precede ordinary continuation')
    net_draw = expected_pc_npc_net_draw(state)
    if net_draw is not None and type(proof) is not PcNpcNetDrawProof:
        raise ValueError('selected Net equipment draw must precede continuation')
    grudge_encounter=expected_pc_npc_grudge_encounter(state)
    if grudge_encounter is not None and type(proof) is not PcNpcGrudgeEncounterProof:
        raise ValueError('selected grudge encounters must precede combat turns')
    distraction_expiry=expected_pc_npc_distraction_expiry(state)
    if distraction_expiry is not None and type(proof) is not PcNpcDistractionExpiredProof:
        raise ValueError('confirmed focus death must expire NPC Distracted before continuing')
    blood_rage = expected_pc_npc_blood_rage(state)
    if blood_rage is not None and type(proof) is not PcNpcBloodRageProof:
        raise ValueError('selected Blood Rage must precede the reserved Attack')
    from towr.domain._pc_warped_form_projection import WARPED_PROOFS, project_warped_form_step
    from towr.domain.pc_warped_form_models import current_warped_form, expected_pc_warped_form_activation
    from towr.domain.pc_drunken_rampage_models import expected_drunken_rampage,expected_drunken_abandonment
    from towr.domain.pc_daemonologist_magic_models import expected_daemon_vessel_price
    from towr.domain.pc_quickening_storm_models import (expected_quickening_storm_activation,
        expected_quickening_storm_cleanup, expected_quickening_storm_charge_abandonment)
    if type(proof) in WARPED_PROOFS:
        return delegate(project_warped_form_step,state,proof)
    if type(proof) is not PcNpcDistractionExpiredProof and not state.pending and state.pending_wound is None and (current_warped_form(state) is not None
            or expected_pc_warped_form_activation(state) is not None
            or expected_daemon_vessel_price(state) is not None
            or expected_quickening_storm_activation(state) is not None
            or expected_drunken_rampage(state) is not None or expected_drunken_abandonment(state) is not None
            or expected_quickening_storm_cleanup(state) is not None
            or expected_quickening_storm_charge_abandonment(state) is not None):
        raise ValueError('own end phase cannot skip the selected Warped Form wave')
    from towr.domain.pc_companion_attack_models import companion_attack_pending_owner
    companion_pending = companion_attack_pending_owner(state)
    from towr.domain.pc_monstrosity_models import monstrosity_pending_actor
    if (state.pending_actor_id in scenario.npc_activation_order and companion_pending is None
            and monstrosity_pending_actor(state) != state.pending_actor_id):
        raise ValueError('wave NPC pending work requires its target-scoped acknowledgement')
    selected_attack_intent = None
    pc_actor = state.pending_actor_id
    if pc_actor is None and combat.active_turn is not None:
        actor = combat.active_turn.actor_id
        if actor in scenario.pc_activation_order:
            pc_actor = actor
        elif isinstance(proof, PcAttackProof):
            # Spatial availability or a committed weapon intent can select a
            # later living PC. Bind Protection/Fate to the canonical target,
            # never to the first alive entry or the untrusted proof's target.
            from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
            selected_attack_intent = build_pc_attack_weapon_intent(state)
            pc_actor = selected_attack_intent.target_id
        elif (combat.active_turn.action_slots
                and not combat.active_turn.action_slots[-1].executed
                and (combat.active_turn.action_slots[-1].enduring_strength is not None
                    or combat.active_turn.action_slots[-1].crown_of_antlers is not None
                    or combat.active_turn.action_slots[-1].duellist_blades is not None
                    or combat.active_turn.action_slots[-1].quick_throw is not None
                    or combat.active_turn.action_slots[-1].fight_as_one is not None
                    or combat.active_turn.action_slots[-1].furious_charge is not None)):
            pc_actor = (combat.active_turn.action_slots[-1].enduring_strength
                or combat.active_turn.action_slots[-1].crown_of_antlers
                or combat.active_turn.action_slots[-1].duellist_blades
                or combat.active_turn.action_slots[-1].quick_throw
                or combat.active_turn.action_slots[-1].fight_as_one
                or combat.active_turn.action_slots[-1].furious_charge).target_id
        elif (combat.active_turn.action_slots and combat.active_turn.action_slots[0].executed
                and combat.active_turn.action_slots[0].declaration.kind is CombatActionKind.ATTACK):
            # A lethal result can remove this target from live priority before
            # the attacker's turn is closed; retain the actual action target.
            receipt = combat.active_turn.action_slots[0].execution
            from towr.domain.pc_spatial_illusion_models import BEAST_RULE_ID
            from towr.domain.pc_necromancy_item_models import SKULL_RULE_ID
            from towr.domain.pc_vehicle_models import VEHICLE_RULE_ID
            pc_actor = (None if receipt.executor_rule_id in (BEAST_RULE_ID, SKULL_RULE_ID,VEHICLE_RULE_ID+':attack') else
                proof.request.target_id if type(proof) in (PcDemigryphStrikeProof,PcImmediateStrikeProof) else
                next(p.request.target_id for p in reversed(state.history)
                    if type(p) in pc_kernel_attack_types() and p.request.actor_id==actor))
        else:
            from towr.domain.pc_battlefield_movement_models import _enemies
            pc_actor = next(iter(_enemies(state,actor)),None)
    if pc_actor not in scenario.pc_activation_order:
        pc_actor = None
    member = state.participant(pc_actor) if pc_actor is not None else None
    participant = scenario.participant(pc_actor) if pc_actor is not None else None
    draw_hand = pc_backup_draw_hand(state,pc_actor) if pc_actor is not None else None
    if draw_hand is not None and not isinstance(proof,PcBackupWeaponDrawProof):
        raise ValueError('own standard turn cannot skip its required incidental backup draw')
    exit_actor = combat.active_turn.actor_id if combat.active_turn is not None else None
    exit_proof = expected_pc_npc_exit(state,exit_actor) if exit_actor is not None else None
    if exit_proof is not None and type(proof) is not PcNpcExitProof:
        raise ValueError('Broken NPC cannot skip its supported incidental exit')
    # Finish existing mandatory equipment/exit work before choosing actual
    # positioning from the resulting held weapon and hand state.
    from towr.domain.pc_melee_result_models import pc_melee_net_recovery
    recovery=pc_melee_net_recovery(state)
    incidental_net=expected_weighted_net_incidental_pickup(state) if all(item is None for item in
        (swap,shield_release,net_draw,draw_hand,exit_proof)) else None
    if incidental_net is not None and type(proof) is not PcNetIncidentalPickupProof:
        raise ValueError('selected legal incidental Net pickup must precede ordinary continuation')
    net_approach=(expected_weighted_net_approach(state,recovery.actor_id,recovery.item_id)
        if recovery is not None and recovery.requires_approach and incidental_net is None else None)
    if net_approach is not None and type(proof) is not PcNetApproachProof:
        raise ValueError('selected Net approach must precede the ordinary action')
    weapon_recovery=pc_melee_briarroot_weapon_recovery(state)
    weapon_approach=(expected_briarroot_weapon_approach(state,weapon_recovery.owner_id,weapon_recovery.weapon_id)
        if weapon_recovery is not None and all(item is None for item in
            (swap,shield_release,net_draw,draw_hand,exit_proof,recovery,incidental_net)) else None)
    if weapon_approach is not None and type(proof) is not PcBriarrootWeaponApproachProof:
        raise ValueError('owned ground weapon approach must precede the ordinary action')
    shield_approach = (expected_pc_shield_approach(state) if all(item is None for item in
        (swap,shield_release,net_draw,draw_hand,exit_proof,recovery,incidental_net,weapon_recovery)) else None)
    if shield_approach is not None and type(proof) is not PcShieldApproachProof:
        raise ValueError('owned ground Shield approach must precede the ordinary action')
    movement = (expected_pc_action_positioning(state) if all(item is None for item in
        (swap,shield_release,net_draw,draw_hand,exit_proof,recovery,incidental_net,weapon_recovery,shield_approach)) else None)
    if movement is not None and type(proof) is not PcBattlefieldMoveProof:
        raise ValueError('selected battlefield positioning must precede the ordinary action')
    if type(proof) is PcNpcAimProof:
        return delegate(project_npc_aim_step,state,proof)

    def finish(**updates):
        from towr.domain.pc_hold_line_models import project_hold_line_standard_recipients
        updates=project_hold_line_standard_recipients(state,proof,updates)
        from towr.domain.pc_tool_models import reconcile_native_tool_losses
        updates=reconcile_native_tool_losses(state,proof,updates)
        updates=weighted_nets_after_equipment(state,proof,updates)
        updates=_inventory_conditions(state,updates)
        updates.setdefault('magic_modifiers',consume_magic_modifiers(state.magic_modifiers,proof))
        pending = updates.get('pending', state.pending)
        pending_wound = updates.get('pending_wound', state.pending_wound)
        if not pending and pending_wound is None:
            updates['pending_actor_id'] = None
        elif 'pending_actor_id' not in updates:
            updates['pending_actor_id'] = pc_actor
        return materialize(history=(*state.history,proof),**updates)
    if combat.active_turn is not None and combat.active_turn.action_slots and not state.pending:
        if type(proof) is not PcConditionRecoverProof and build_condition_recover(state) is not None:
            raise ValueError('Recover must resolve its selected Condition Test')
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof, project_crystal_ball_study
    if type(proof) is PcCrystalBallProof:
        from towr.domain.pc_melee_result_models import _ready
        _ready(state)
        return finish(**project_crystal_ball_study(state,proof))
    projected=project_pc_music_step(state,proof,finish)
    if projected is not None:
        return projected
    projected=project_pc_ground_step(state,proof,finish,shield_approach=shield_approach,
        net_approach=net_approach,incidental_net=incidental_net,recovery=recovery,
        weapon_approach=weapon_approach,weapon_recovery=weapon_recovery,movement=movement)
    if projected is not None:
        return projected
    projected=project_pc_equipment_step(state,proof,finish,member=member,swap=swap,
        wild=wild,stance=stance,approach=approach,shield_release=shield_release,net_draw=net_draw)
    if projected is not None:
        return projected
    projected=project_pc_npc_status_step(state,proof,finish,blood_rage=blood_rage,
        grudge_encounter=grudge_encounter,distraction_expiry=distraction_expiry,
        exit_actor=exit_actor,exit_proof=exit_proof)
    if projected is not None:
        return projected
    projected=project_pc_clock_start(state,proof,finish)
    if projected is not None:
        return projected
    projected=project_pc_attack_step(state,proof,finish,pc_actor=pc_actor,member=member,
        selected_attack_intent=selected_attack_intent,immediate_strike=bash_strike or monster_strike,demigryph_strike=demigryph_strike)
    if projected is not None:
        return projected
    projected=project_pc_help_step(state,proof,finish)
    if projected is not None:
        return projected
    from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof, project_monstrosity_reaction
    if type(proof) is PcMonstrosityReactionProof:
        return finish(**project_monstrosity_reaction(state,proof))
    projected=project_pc_wound_step(state,proof,finish,pc_actor=pc_actor,member=member,draw_hand=draw_hand)
    if projected is not None:
        return projected
    projected=project_pc_recovery_step(state,proof,finish,pc_actor,member)
    if projected is not None:
        return projected
    projected=project_pc_clock_end(state,proof,finish)
    if projected is not None:
        return projected
    raise TypeError('unsupported PC journal proof type')
