"""Proof-producing phase; state and journal ownership stays in the runner."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeProof
    from towr.rules.test_resolution import TestDecisionProvider

from dataclasses import replace
from towr.domain.pc_aim_models import expected_pc_aim_consumption
from towr.domain.pc_briarroot_models import expected_briarroot_update
from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss
from towr.domain.pc_falling_models import (
    PcFallingProof,
    build_pc_falling_acknowledgement,
    expected_pc_falling_request,
    falling_acknowledgement_source,
    falling_hazard_request,
    falling_npc_disposition,falling_profile_disposition,
)
from towr.domain.pc_magic_models import (
    PcMagicCleanupProof,
    build_magic_effect,
    expected_magic_interruption,
    pc_magic_unsupported,
)
from towr.domain.pc_melee_result_models import (
    PcMeleeOutcome,
    PcMeleeState,
    pc_melee_briarroot_weapon_drop,
    pc_melee_unsupported,
)
from towr.domain.pc_mount_models import expected_pc_dismount
from towr.domain.pc_npc_aim_models import expected_npc_aim_consumption
from towr.domain.pc_npc_grudge_models import expected_pc_npc_grudge_encounter
from towr.domain.pc_npc_shield_models import expected_npc_shield_drop
from towr.domain.pc_shield_models import expected_pc_shield_drop
from towr.domain.test_models import Skill
from towr.engine.pc_test_execution import resolve_pc_test as _resolve_pc_test
from towr.rules.dice import RandomSource
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test
from towr.engine.pc_phase_results import PcEncounterStop
from towr.domain.pc_runtime_features import PcMechanism, pc_mechanism_active


def resolve_pc_reaction_step(state: PcMeleeState, rng: RandomSource, decisions: TestDecisionProvider) -> PcMeleeProof | PcEncounterStop | None:
    """Return the first actual reaction, stop selection, or None; preserve priority."""
    grudge=expected_pc_npc_grudge_encounter(state)
    if grudge is not None:return grudge
    from towr.domain.pc_troll_stupidity_models import expected_troll_stupidity
    stupidity = expected_troll_stupidity(state)
    if stupidity is not None:return stupidity
    from towr.domain.pc_npc_distraction_models import expected_pc_npc_distraction_expiry
    distraction_expiry=expected_pc_npc_distraction_expiry(state)
    if distraction_expiry is not None:return distraction_expiry
    from towr.domain.pc_whistleblower_models import expected_whistleblower_signal, expected_whistleblower_arrival
    signal = expected_whistleblower_signal(state)
    if signal is not None:
        from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
        return expected_whisper_speech_exhale(state,'whistleblower') or signal
    arrival = expected_whistleblower_arrival(state)
    if arrival is not None:return arrival
    from towr.domain.pc_vow_models import expected_questing_recovery
    questing=expected_questing_recovery(state)
    if questing is not None:return questing
    from towr.domain.pc_ranald_luck_models import expected_pc_ranald_prelude
    prelude = expected_pc_ranald_prelude(state)
    if prelude is not None:
        return prelude
    from towr.domain.pc_bilocation_combat import expected_bilocation_step
    bilocation = expected_bilocation_step(state)
    if bilocation is not None:
        return bilocation
    from towr.domain.pc_raise_dead_models import expected_initial_skeleton_appearance
    appearance = expected_initial_skeleton_appearance(state)
    if appearance is not None:
        return appearance
    from towr.domain.pc_spectral_steed_models import expected_initial_spectral_arrival
    steed = expected_initial_spectral_arrival(state)
    if steed is not None:
        return steed
    from towr.domain.pc_apparition_models import expected_initial_apparition
    apparition = expected_initial_apparition(state)
    if apparition is not None:
        return apparition
    from towr.domain.pc_pit_of_despair_models import expected_initial_pit_burial
    initial_burial = expected_initial_pit_burial(state)
    if initial_burial is not None:
        return initial_burial
    from towr.domain.pc_curse_of_years_models import expected_initial_ageing
    from towr.domain.pc_seance_models import expected_initial_voice_loss
    prior_necromancy = expected_initial_ageing(state) or expected_initial_voice_loss(state)
    if prior_necromancy is not None:
        return prior_necromancy
    from towr.domain.pc_initial_material_models import expected_initial_material_effect
    material = expected_initial_material_effect(state)
    if material is not None:
        return material
    from towr.domain.pc_daemon_rift_models import expected_daemon_departure
    departure = expected_daemon_departure(state)
    if departure is not None:
        return departure
    if state.summons and all(row.vanished for row in state.summons):
        # This source-bound event already admitted the true terminal outcome
        # after mandatory work. Its final physical snapshot is immutable.
        return PcEncounterStop(PcMeleeOutcome.PARTY_DEFEATED if not state.live_party
            else PcMeleeOutcome.OBJECTIVE_ACHIEVED)
    from towr.domain.pc_familiar_lifecycle_models import expected_familiar_return
    familiar_return=expected_familiar_return(state)
    if familiar_return is not None:return familiar_return
    from towr.engine.pc_faith_reactions import resolve_pc_faith_priority
    faith = resolve_pc_faith_priority(state, rng, decisions)
    if faith is not None:
        return faith
    from towr.domain.pc_social_identity_models import PcQuickChangeProof, expected_quick_change
    preparation = expected_quick_change(state)
    if preparation is not None:
        actor=preparation.preparation.actor_id
        if actor in state.source.pc_activation_order:
            roll,decline,glorious,_ = _resolve_pc_test(state,actor,Skill.DEXTERITY,preparation.test,rng,decisions)
        else:
            roll,decline,glorious = resolve_test(preparation.test,rng,decisions=decisions),None,None
        return PcQuickChangeProof(preparation,roll,decline,glorious)
    from towr.domain.pc_distraction_models import expected_pc_distract_end
    expired = expected_pc_distract_end(state)
    if expired is not None:
        return expired
    from towr.domain.pc_hatred_models import expected_pc_hatred
    hatred = expected_pc_hatred(state)
    if hatred is not None:
        return hatred
    from towr.domain.pc_interceptor_models import new_interceptor_trigger,PcInterceptorOpenProof,_canonical
    if new_interceptor_trigger(state) is not None:
        # Freeze the true remaining parent queue before a later Hazard/area
        # condition is consumed. Movement and strike phases still wait for
        # their actual physical consequences below.
        return PcInterceptorOpenProof(_canonical(state))
    from towr.domain.pc_martyr_models import expected_pc_martyr_step,pc_martyr_decisions
    decisions=pc_martyr_decisions(state,decisions)
    martyr=expected_pc_martyr_step(state,rng,decisions)
    if martyr is not None:return martyr
    from towr.engine.pc_faith_reactions import resolve_pc_prayer_acknowledgement
    acknowledgement = resolve_pc_prayer_acknowledgement(state)
    if acknowledgement is not None:
        return acknowledgement
    from towr.domain.pc_bitter_stagger_models import (
        expected_pc_bitter_profile_ack,expected_pc_bitter_give_ground,resolve_pc_bitter_stagger,
    )
    for query in (expected_pc_bitter_profile_ack,expected_pc_bitter_give_ground):
        bitter=query(state)
        if bitter is not None:return bitter
    bitter=resolve_pc_bitter_stagger(state,rng,decisions)
    if bitter is not None:return bitter
    for resolver in (_settle_previous_effect,_resolve_physical_reaction):
        result=resolver(state,rng,decisions)
        if result is not None:return result
    from towr.domain.pc_vampire_models import expected_vampire_feeding
    feeding=expected_vampire_feeding(state)
    if feeding is not None:return feeding
    from towr.domain.pc_gullet_models import expected_gullet_transition
    gullet=expected_gullet_transition(state)
    if gullet is not None:return gullet
    from towr.domain.pc_battle_howl_models import expected_battle_howl,expected_battle_howl_echo
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    howl=expected_battle_howl(state)
    if howl is not None:
        return expected_whisper_speech_exhale(state,'battle_howl') or howl
    echo=expected_battle_howl_echo(state)
    if echo is not None:
        return expected_whisper_speech_exhale(state,'battle_howl_echo') or echo
    from towr.engine.pc_interceptor_execution import resolve_pc_interceptor
    if state.interceptions:
        # These actual HIT/equipment effects precede the next movement,
        # Athletics, strike or candidate of the reaction. The parent area
        # target queue remains suspended by its own source-bound phase owner.
        for result in (expected_briarroot_update(state) if pc_mechanism_active(state,PcMechanism.BRIARROOT) else None,
                expected_npc_shield_drop(state),
                pc_melee_briarroot_weapon_drop(state) if pc_mechanism_active(state,PcMechanism.BRIARROOT) else None):
            if result is not None:return result
    from towr.domain.pc_troll_hag_models import execute_whirlpool_drag
    drag=execute_whirlpool_drag(state,rng,decisions)
    if drag is not None:return drag
    intercept=resolve_pc_interceptor(state,rng,decisions)
    if intercept is not None:return intercept
    from towr.domain.pc_vehicle_models import execute_vehicle_consequence
    vehicle=execute_vehicle_consequence(state,rng,decisions)
    if vehicle is not None:return vehicle
    for resolver in (_resolve_area_reaction, _resolve_water_reaction,
            _resolve_mounted_critical_reaction, _resolve_magic_reaction):
        result = resolver(state, rng, decisions)
        if result is not None:
            return result
    from towr.domain.pc_hail_arrow_models import expected_reaction_charge_abandonment
    abandoned_charge=expected_reaction_charge_abandonment(state)
    if abandoned_charge is not None:return abandoned_charge
    from towr.domain.pc_thieving_blighter_models import expected_stolen_item_drop,expected_stolen_item_pickup
    stolen=expected_stolen_item_drop(state) or expected_stolen_item_pickup(state)
    if stolen is not None:return stolen
    from towr.engine.pc_prebattle_people_execution import execute_prebattle_people
    prebattle=execute_prebattle_people(state,rng,decisions)
    if prebattle is not None:return prebattle
    from towr.domain.pc_vehicle_models import execute_vehicle_free_move
    drive=execute_vehicle_free_move(state,rng,decisions)
    if drive is not None:return drive
    from towr.engine.pc_thieving_blighter_execution import execute_thieving_blighter_theft
    theft=execute_thieving_blighter_theft(state,rng,decisions)
    if theft is not None:return theft
    from towr.domain.pc_changeling_models import expected_changeling_transformation,execute_changeling_observation
    transformation=expected_changeling_transformation(state)
    if transformation is not None:return transformation
    observation=execute_changeling_observation(state,rng,decisions)
    if observation is not None:return observation
    from towr.domain.pc_giant_models import execute_giant_throw,expected_giant_landing
    thrown=execute_giant_throw(state,rng,decisions)
    if thrown is not None:return thrown
    landing=expected_giant_landing(state)
    if landing is not None:return landing
    from towr.domain.pc_innate_priest_models import expected_innate_sigmar
    innate_sigmar=expected_innate_sigmar(state)
    if innate_sigmar is not None:return innate_sigmar
    from towr.domain.pc_cunning_plan_models import expected_cunning_plan_signal,execute_pc_cunning_plan_retreat
    plan=expected_cunning_plan_signal(state)
    if plan is not None:return expected_whisper_speech_exhale(state,'cunning_plan') or plan
    retreat=execute_pc_cunning_plan_retreat(state,rng,decisions)
    if retreat is not None:return retreat
    from towr.engine.pc_silver_horn_execution import expected_silver_horn_step
    horn=expected_silver_horn_step(state,rng,decisions)
    if horn is not None:return horn
    from towr.domain.pc_fascinating_rift_models import expected_fascinating_rift_close
    rift_close = expected_fascinating_rift_close(state)
    if rift_close is not None:
        return rift_close
    from towr.domain.pc_gauntlet_models import expected_gauntlet_challenge
    duel=expected_gauntlet_challenge(state)
    if duel is not None:return duel
    from towr.domain.pc_enchanted_drinks_models import expected_enchanted_drink
    drink=expected_enchanted_drink(state)
    if drink is not None:return drink
    from towr.engine.pc_ingestion_execution import resolve_pc_ingestion
    ingestion=resolve_pc_ingestion(state,rng,decisions)
    if ingestion is not None:return ingestion
    from towr.engine.pc_investigation_execution import execute_pc_investigation
    discovery = execute_pc_investigation(state,rng,decisions,incidental=True)
    if discovery is not None:
        return discovery
    from towr.engine.pc_perception_execution import execute_pc_perception
    perception=execute_pc_perception(state,rng,decisions,incidental=True)
    if perception is not None:return perception
    from towr.domain.pc_feigned_flight_models import execute_pc_feigned_flight
    feigned=execute_pc_feigned_flight(state,rng,decisions)
    if feigned is not None:return feigned
    from towr.engine.pc_hold_line_execution import resolve_pc_hold_line
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale=expected_whisper_speech_exhale(state,'hold_line')
    if exhale is not None:return exhale
    hold_line=resolve_pc_hold_line(state,rng,decisions)
    if hold_line is not None:return hold_line
    from towr.domain.pc_riposte_models import expected_riposte_profile_ack, resolve_pc_riposte
    riposte = expected_riposte_profile_ack(state) or resolve_pc_riposte(state, rng, decisions)
    if riposte is not None:
        return riposte
    unsupported = pc_melee_unsupported(state)
    if unsupported is not None:
        return PcEncounterStop(PcMeleeOutcome.UNSUPPORTED_PATH, unsupported)
    return None


def _settle_previous_effect(state, rng, decisions):
    """Settle Aim, Oath, medical or finite-charge receipts first."""
    from towr.domain.pc_magic_minion_models import expected_magic_minion_ack
    magic_defeat=expected_magic_minion_ack(state)
    if magic_defeat is not None:return magic_defeat
    scenario = state.source
    from towr.domain.pc_hazard_stagger_models import (
        expected_pc_hazard_profile_ack,expected_pc_hazard_conditions,resolve_pc_hazard_stagger,
    )
    for query in (expected_pc_hazard_profile_ack,expected_pc_hazard_conditions):
        proof=query(state)
        if proof is not None:return proof
    hazard=resolve_pc_hazard_stagger(state,rng,decisions)
    if hazard is not None:return hazard
    consumption = None
    if pc_mechanism_active(state, PcMechanism.AIM):
        consumption = expected_pc_aim_consumption(state)
        if consumption is None:
            consumption = expected_npc_aim_consumption(state)
    if consumption is not None:
        return consumption
    from towr.domain.pc_oath_models import expected_oath_negation_ack
    oath_ack = expected_oath_negation_ack(state) if pc_mechanism_active(state, PcMechanism.OATHS) else None
    if oath_ack is not None:
        return oath_ack
    medical = resolve_pc_medical_continuation(state, rng, decisions)
    if medical is not None:
        return medical
    from towr.domain.pc_magic_weapon_models import expected_scarab_charge
    scarab_charge = expected_scarab_charge(state) if pc_mechanism_active(state, PcMechanism.MAGIC_WEAPONS) else None
    if scarab_charge is not None:
        return scarab_charge
    return None


def resolve_pc_medical_continuation(state, rng, decisions):
    """Finish the actual paid treatment or surgery before any new decision."""
    scenario = state.source
    from towr.domain.pc_medical_models import pending_medical_work, expected_medical_treatment_application, expected_medical_suppression, complete_medical_suppression, expected_medical_risk, PcMedicalTreatmentApplicationProof, PcMedicalSuppressionProof, PcMedicalRiskProof
    medical_work = pending_medical_work(state) if pc_mechanism_active(state, PcMechanism.MEDICAL) else None
    if medical_work is not None:
        treatment = expected_medical_treatment_application(state)
        if treatment is not None:
            from towr.rules.recover_resolution import apply_recover_wound_treatment
            return PcMedicalTreatmentApplicationProof(apply_recover_wound_treatment(treatment))
        else:
            suppression = expected_medical_suppression(state)
            if suppression is not None:
                if suppression.surgeon_id in scenario.pc_activation_order:
                    test, decline, glorious, effective = _resolve_pc_test(state, suppression.surgeon_id, Skill.RECALL, suppression.recall_test, rng, decisions)
                else:
                    effective = suppression.recall_test
                    test = resolve_test(effective, rng, decisions=decisions)
                    decline = glorious = None
                result = complete_medical_suppression(replace(suppression, recall_test=effective), test)
                return PcMedicalSuppressionProof(suppression, result, decline, glorious)
            else:
                risk = expected_medical_risk(state)
                from towr.rules.surgery_failure_resolution import resolve_surgery_failure
                return PcMedicalRiskProof(risk, resolve_surgery_failure(risk, rng))
    return None


def _resolve_physical_reaction(state, rng, decisions):
    """Resolve terrain, displacement, equipment and mount consequences in order."""
    scenario = state.source
    from towr.domain.pc_terrain_models import expected_pc_terrain_traversal, PcTerrainTraversalProof
    terrain = expected_pc_terrain_traversal(state)
    if terrain is not None:
        from towr.rules.difficult_terrain_resolution import _complete_difficult_terrain_after_test
        if terrain.actor_id in scenario.pc_activation_order:
            test, decline, glorious, effective = _resolve_pc_test(state, terrain.actor_id, Skill.ATHLETICS, terrain.athletics_test, rng, decisions)
        else:
            effective = terrain.athletics_test
            test = resolve_test(effective, rng, decisions=decisions)
            decline = glorious = None
        completed = _complete_difficult_terrain_after_test(replace(terrain.traversal, athletics_test=effective), test)
        return PcTerrainTraversalProof(terrain, completed, decline, glorious)
    from towr.domain.pc_steer_clear_models import expected_pc_steer_clear
    steering = expected_pc_steer_clear(state)
    if steering is not None:
        return steering
    from towr.domain.pc_portal_give_ground_models import (
        expected_pc_portal_give_ground_profile_ack,build_pc_portal_give_ground,execute_pc_portal_give_ground,
    )
    price_ack=expected_pc_portal_give_ground_profile_ack(state)
    if price_ack is not None:return price_ack
    portal_ground=build_pc_portal_give_ground(state)
    if portal_ground is not None:return execute_pc_portal_give_ground(portal_ground,rng,decisions)
    from towr.domain.pc_give_ground_models import expected_pc_give_ground
    ground = expected_pc_give_ground(state)
    if ground is not None:
        return ground
    from towr.domain.pc_brawn_displacement_models import expected_pc_brawn_shove
    shove = expected_pc_brawn_shove(state)
    if shove is not None:
        return shove
    from towr.domain.pc_broken_battlefield_models import expected_pc_broken_battlefield_step
    broken = expected_pc_broken_battlefield_step(state)
    from towr.domain.pc_feigned_flight_models import feigned_flight_trigger
    if broken is not None and feigned_flight_trigger(state) is None:
        from towr.domain.pc_portal_manoeuvre_models import (
            pc_portal_manoeuvre_pending,build_pc_portal_manoeuvre,execute_pc_portal_manoeuvre,
        )
        if pc_portal_manoeuvre_pending(state):
            return execute_pc_portal_manoeuvre(build_pc_portal_manoeuvre(state),rng,decisions)
        return broken
    shield_drop = expected_pc_shield_drop(state)
    if shield_drop is not None:
        return shield_drop
    lost_weapon = expected_briarroot_weapon_loss(state)
    if lost_weapon is not None:
        return lost_weapon
    # Wound/equipment losses above also apply without any mount. Only this
    # remaining tail also settles wounded airborne Monstrosities.
    if not pc_mechanism_active(state, PcMechanism.MOUNTS) and not state.monster_flight_losses and not any(
            pet.fall_source_index is not None for pet in state.pets):
        return None
    dismount = expected_pc_dismount(state)
    if dismount is not None:
        return dismount
    from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
    retention = expected_pc_mount_retention(state)
    if retention is not None:
        return retention
    if falling_acknowledgement_source(state) is not None:
        return build_pc_falling_acknowledgement(state)
    from towr.domain.pc_portal_forced_movement_models import expected_pc_portal_forced_movement,execute_pc_portal_forced_movement
    forced=expected_pc_portal_forced_movement(state)
    if forced is not None:return execute_pc_portal_forced_movement(forced,rng,decisions)
    falling = expected_pc_falling_request(state)
    if falling is not None:
        test = decline = glorious = result = disposition = None
        if falling.avoidance_test is not None:
            if falling.actor_id in scenario.pc_activation_order:
                test, decline, glorious, _ = _resolve_pc_test(state, falling.actor_id, Skill.ATHLETICS, falling.avoidance_test, rng, decisions)
            else:
                test = resolve_test(falling.avoidance_test, rng, decisions=decisions)
            result = resolve_hazard(falling_hazard_request(falling, test), rng, decisions=decisions)
            disposition = falling_profile_disposition(state, falling.actor_id, result,request=falling)
        return PcFallingProof(falling, test, result, decline, glorious, disposition)
    from towr.domain.pc_companion_departure_models import expected_companion_departure
    departure = expected_companion_departure(state)
    if departure is not None:
        return departure
    from towr.domain.pc_companion_landing_models import expected_companion_landing
    from towr.domain.pc_monster_landing_models import expected_monster_landing
    landing = expected_companion_landing(state) or expected_monster_landing(state)
    if landing is not None:
        return landing
    from towr.domain.pc_carpet_models import expected_pc_carpet_move
    return expected_pc_carpet_move(state)


def _resolve_area_reaction(state, rng, decisions):
    """Resolve remount, area hazards and bindings in their existing order."""
    scenario = state.source
    from towr.domain.pc_back_in_saddle_models import expected_back_in_saddle_move, expected_back_in_saddle_recover
    mounted = pc_mechanism_active(state, PcMechanism.MOUNTS)
    paid_remount = expected_back_in_saddle_recover(state) if mounted else None
    if paid_remount is not None:
        return paid_remount
    remount = expected_back_in_saddle_move(state) if mounted else None
    if remount is not None:
        return remount
    from towr.domain.pc_wyvern_stench_models import expected_wyvern_stench
    stench=expected_wyvern_stench(state)
    if stench is not None:return stench
    from towr.domain.pc_monster_breath_models import expected_monster_breath_hazard
    from towr.domain.pc_weapon_area_models import weapon_hazard_completion, expected_weapon_area_step, expected_ablaze_hazard, PcWeaponHazardRequest, PcWeaponHazardProof, weapon_hazard_resolution_request
    from towr.domain.pc_unsteady_models import expected_unsteady_hazard
    from towr.domain.pc_necropolis_curse_models import expected_necropolis_curse
    from towr.domain.pc_gullet_models import expected_gullet_hazard
    from towr.domain.pc_giant_models import expected_giant_hazard
    from towr.domain.pc_vehicle_models import expected_vehicle_hazard
    weapon_phase = (weapon_hazard_completion(state) or expected_necropolis_curse(state) or expected_gullet_hazard(state) or expected_giant_hazard(state) or expected_vehicle_hazard(state) or expected_weapon_area_step(state) or expected_unsteady_hazard(state) or expected_monster_breath_hazard(state) or expected_ablaze_hazard(state)
        if pc_mechanism_active(state, PcMechanism.AREA) or state.necropolis_curses else None)
    if weapon_phase is not None:
        if type(weapon_phase) is PcWeaponHazardRequest:
            actor = weapon_phase.actor_id
            if actor in scenario.pc_activation_order:
                test, decline, glorious, _ = _resolve_pc_test(state, actor, weapon_phase.exposure.avoidance_skill, weapon_phase.avoidance_test, rng, decisions)
            else:
                test = resolve_test(weapon_phase.avoidance_test, rng, decisions=decisions)
                decline = glorious = None
            result = resolve_hazard(weapon_hazard_resolution_request(weapon_phase, test), rng, decisions=decisions)
            from towr.domain.pc_weapon_area_models import weapon_hazard_disposition
            disposition = weapon_hazard_disposition(state,weapon_phase,result)
            return PcWeaponHazardProof(weapon_phase, test, result, decline, glorious, disposition)
        else:
            return weapon_phase
    briarroot = expected_briarroot_update(state) if pc_mechanism_active(state, PcMechanism.BRIARROOT) else None
    if briarroot is not None:
        return briarroot
    npc_shield_drop = expected_npc_shield_drop(state)
    if npc_shield_drop is not None:
        return npc_shield_drop
    weapon_drop = pc_melee_briarroot_weapon_drop(state) if pc_mechanism_active(state, PcMechanism.BRIARROOT) else None
    if weapon_drop is not None:
        return weapon_drop
    return None


def _resolve_mounted_critical_reaction(state,rng,decisions):
    from towr.domain.pc_profile_critical_models import expected_mounted_profile_critical,PcMountedProfileCriticalProof
    from towr.rules.profile_critical_injury_resolution import resolve_profile_critical_injury_test
    request=expected_mounted_profile_critical(state)
    if request is None:return None
    test=resolve_test(request.endurance_test,rng,decisions=decisions)
    return PcMountedProfileCriticalProof(state,request,resolve_profile_critical_injury_test(request,test))


def _resolve_magic_reaction(state, rng, decisions):
    """Resolve magic consequences or select the existing stop."""
    scenario = state.source
    if not pc_mechanism_active(state, PcMechanism.MAGIC):
        # Grudge is the final independent reaction in this historical group.
        return expected_pc_npc_grudge_encounter(state)
    from towr.domain.pc_pit_of_despair_models import expected_pit_deadline
    from towr.domain.pc_spectral_steed_models import expected_spectral_end
    expiration = expected_spectral_end(state)
    if expiration is not None:
        return expiration
    deadline = expected_pit_deadline(state)
    if deadline is not None:
        return deadline
    magic_stop = pc_magic_unsupported(state)
    if magic_stop is not None:
        return PcEncounterStop(PcMeleeOutcome.UNSUPPORTED_PATH, magic_stop)
    interruption = expected_magic_interruption(state)
    if interruption is not None:
        return interruption
    if state.magic_pending is not None and (not state.pending) and (state.pending_wound is None):
        phase = state.magic_pending
        if phase.tasks:
            from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
            task = phase.tasks[0]
            if task.bilocation_target is not None:
                from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
                if not frozen_bilocation_body_present(state,task.bilocation_target):
                    return build_magic_effect(state,rng)
            if task.kind is PcMagicTaskKind.RECAST_SMASH_RESISTANCE:
                from towr.domain.pc_magic_models import PcMagicEffectProof
                from towr.domain.pc_smash_models import recast_smash_holder_test,_current_holder

                target, test = recast_smash_holder_test(state, task)
                holder=_current_holder(state,target)
                if holder in scenario.pc_activation_order:
                    roll, decline, glorious, _ = _resolve_pc_test(
                        state, holder, Skill.ATHLETICS, test, rng, decisions, allow_honour=False)
                    return PcMagicEffectProof(task, roll, fate_decline=decline, glorious=glorious)
                return PcMagicEffectProof(task, resolve_test(test, rng, decisions=decisions))
            if task.kind is PcMagicTaskKind.PIT_RESISTANCE:
                from towr.domain.pc_magic_models import PcMagicEffectProof
                from towr.domain.pc_pit_of_despair_models import pit_test
                test = pit_test(state,task)
                if test is None:
                    return PcMagicEffectProof(task)
                actor = task.target_id
                if actor in scenario.pc_activation_order:
                    roll,decline,glorious,_ = _resolve_pc_test(
                        state,actor,Skill.ATHLETICS,test,rng,decisions,allow_honour=False)
                    return PcMagicEffectProof(task,roll,fate_decline=decline,glorious=glorious)
                return PcMagicEffectProof(task,resolve_test(test,rng,decisions=decisions))
            if task.kind in (PcMagicTaskKind.RALLY,PcMagicTaskKind.CURSE_RESISTANCE,
                    PcMagicTaskKind.MIND_RAZOR_RESISTANCE,PcMagicTaskKind.DEVOLVE_RESISTANCE,PcMagicTaskKind.MISCAST_RIFT_WITNESS):
                from towr.domain.pc_formal_buff_models import rally_test
                from towr.domain.pc_cowardly_flight_models import curse_resistance
                from towr.domain.pc_magic_models import PcMagicEffectProof
                if task.kind is PcMagicTaskKind.RALLY:
                    test = rally_test(state, task)
                elif task.kind is PcMagicTaskKind.DEVOLVE_RESISTANCE:
                    from towr.domain.pc_bray_magic_models import devolve_test
                    test=devolve_test(state,task)
                elif task.kind is PcMagicTaskKind.MIND_RAZOR_RESISTANCE:
                    from towr.domain.pc_illusion_spell_models import mind_razor_test
                    test = mind_razor_test(state,task)
                elif task.kind is PcMagicTaskKind.MISCAST_RIFT_WITNESS:
                    from towr.domain.pc_fascinating_rift_models import fascinating_rift_test
                    test = fascinating_rift_test(state,task)
                else:
                    resistance = curse_resistance(state, task)
                    test = None if resistance is None else resistance.test
                if test is None:
                    return PcMagicEffectProof(task)
                if task.target_id in scenario.pc_activation_order:
                    roll,decline,glorious,_=_resolve_pc_test(state,task.target_id,Skill.WILLPOWER,test,rng,
                        decisions,allow_honour=False)
                    return PcMagicEffectProof(task,roll,fate_decline=decline,glorious=glorious)
                return PcMagicEffectProof(task,resolve_test(test,rng,decisions=decisions))
            if task.kind is PcMagicTaskKind.SPELL_HAZARD:
                from towr.domain.injury_models import injury_is_defeated
                from towr.domain.pc_actor_models import pc_actor_injury
                from towr.domain.pc_magic_models import PcMagicEffectProof, magic_hazard_test
                injury = pc_actor_injury(state,task.target_id)
                if injury_is_defeated(injury) and not any(
                        row.target_id == task.target_id and not row.dead for row in state.morr_protections):
                    return build_magic_effect(state,rng)
                test = magic_hazard_test(state,task)
                if test is None:
                    return PcMagicEffectProof(task)
                if task.target_id in state.source.pc_activation_order:
                    roll,decline,glorious,_ = _resolve_pc_test(state,task.target_id,
                        task.spell_hazard.avoidance_skill,test,rng,decisions,allow_honour=False)
                    return PcMagicEffectProof(task,roll,fate_decline=decline,glorious=glorious)
                return PcMagicEffectProof(task,resolve_test(test,rng,decisions=decisions))
            from towr.domain.pc_enchanted_drinks_models import expected_whisper_magic_speech_exhale
            exhale=expected_whisper_magic_speech_exhale(state)
            if exhale is not None:return exhale
            return build_magic_effect(state, rng)
        elif phase.miscast_request is not None:
            from towr.domain.pc_familiar_magic_models import build_pc_miscast_roll
            return build_pc_miscast_roll(state,rng)
        else:
            return PcMagicCleanupProof(phase.source_id)
    from towr.domain.pc_countercasting_models import build_pc_casting_commit, next_pc_countercasting_request, complete_pc_countercasting, expected_countercasting_miscast
    counter_miscast = expected_countercasting_miscast(state)
    if counter_miscast is not None:
        return counter_miscast
    if state.casting_window is not None and (not state.pending) and (state.pending_wound is None):
        from towr.engine.pc_investigation_execution import execute_casting_observation
        observation = execute_casting_observation(state,rng,decisions)
        if observation is not None:
            return observation
        reaction = next_pc_countercasting_request(state)
        if reaction is None:
            from towr.domain.pc_smash_models import complete_smash_opposition, next_smash_opposition,_current_holder
            opposition = next_smash_opposition(state)
            if opposition is not None:
                target, request = opposition
                actor = _current_holder(state,target)
                if actor in scenario.pc_activation_order:
                    test, decline, glorious, _ = _resolve_pc_test(
                        state,actor,Skill.ATHLETICS,request,rng,decisions,allow_honour=False)
                else:
                    test = resolve_test(request,rng,decisions=decisions)
                    decline = glorious = None
                return complete_smash_opposition(state,test,decline,glorious)[0]
            commit=build_pc_casting_commit(state)
            from towr.domain.pc_enchanted_drinks_models import expected_whisper_hammerhand_exhale
            exhale=expected_whisper_hammerhand_exhale(state,commit)
            return commit if exhale is None else exhale
        else:
            from towr.domain.magic_willpower_models import guarded_magic_willpower_test
            test_request = guarded_magic_willpower_test(reaction)
            if reaction.actor_id in scenario.pc_activation_order:
                test, decline, glorious, _ = _resolve_pc_test(state, reaction.actor_id, Skill.WILLPOWER, test_request, rng, decisions)
            else:
                test = resolve_test(test_request, rng, decisions=decisions)
                decline = glorious = None
            return complete_pc_countercasting(state, test, decline, glorious)
    from towr.domain.pc_ongoing_spell_models import expected_ongoing_miscast, next_ongoing_maintenance, complete_ongoing_maintenance, build_ongoing_dispel_commit, is_ongoing_dispel_action
    from towr.domain.pc_bound_object_models import expected_bound_spell_completion, selected_bound_weapon_instance
    bound_completion = expected_bound_spell_completion(state)
    if bound_completion is not None:
        return bound_completion
    ongoing_miscast = expected_ongoing_miscast(state)
    if ongoing_miscast is not None:
        return ongoing_miscast
    if state.ongoing_dispel_window is not None:
        request = next_ongoing_maintenance(state)
        if request is None:
            return build_ongoing_dispel_commit(state)
        else:
            from towr.domain.magic_willpower_models import guarded_magic_willpower_test
            guarded = guarded_magic_willpower_test(request)
            if request.actor_id in scenario.pc_activation_order:
                test, decline, glorious, _ = _resolve_pc_test(state, request.actor_id, Skill.WILLPOWER, guarded, rng, decisions)
            else:
                test = resolve_test(guarded, rng, decisions=decisions)
                decline = glorious = None
            return complete_ongoing_maintenance(state, test, decline, glorious)
    from towr.domain.pc_petty_hazard_models import expected_petty_hazard_exposure
    exposure = expected_petty_hazard_exposure(state)
    if exposure is not None:
        return exposure
    from towr.domain.pc_spatial_illusion_models import expected_column_crossing
    crossing = expected_column_crossing(state)
    if crossing is not None:
        return crossing
    from towr.domain.pc_ongoing_spell_models import expected_ongoing_battle_end
    from towr.domain.pc_necromancy_battlefield_models import expected_dwellers_burial
    burial = expected_dwellers_burial(state)
    if burial is not None:
        return burial
    from towr.domain.pc_raise_dead_models import expected_skeleton_expiry, expected_skeleton_order
    expiry = expected_skeleton_expiry(state)
    if expiry is not None:
        return expiry
    battle_spell_end = expected_ongoing_battle_end(state)
    if battle_spell_end is not None:
        return battle_spell_end
    from towr.engine.pc_necromancy_item_execution import execute_skull_order
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale=expected_whisper_speech_exhale(state,'skull')
    if exhale is not None:return exhale
    skull_order = execute_skull_order(state,rng,decisions)
    if skull_order is not None:
        return skull_order
    from towr.engine.pc_spatial_illusion_execution import execute_beast_action
    beast = execute_beast_action(state,rng,decisions,paid=False)
    if beast is not None:
        return beast
    from towr.engine.pc_social_illusion_execution import execute_social_illusion_inspection
    inspection = execute_social_illusion_inspection(state,rng,decisions)
    if inspection is not None:
        return inspection
    from towr.engine.pc_apparition_execution import execute_apparition_discovery
    discovery = execute_apparition_discovery(state,rng,decisions)
    if discovery is not None:
        return discovery
    from towr.domain.pc_earth_spirit_models import expected_free_earth_spirit_order
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale=expected_whisper_speech_exhale(state,'spirit_free')
    if exhale is not None:return exhale
    spirit_order = expected_free_earth_spirit_order(state)
    if spirit_order is not None:
        return spirit_order
    from towr.domain.pc_enchanted_drinks_models import expected_whisper_speech_exhale
    exhale=expected_whisper_speech_exhale(state,'skeleton')
    if exhale is not None:return exhale
    skeleton_order = expected_skeleton_order(state)
    if skeleton_order is not None:
        return skeleton_order
    grudge_encounter = expected_pc_npc_grudge_encounter(state)
    if grudge_encounter is not None:
        return grudge_encounter
    return None


def _resolve_water_reaction(state,rng,decisions):
    from towr.engine.pc_water_execution import resolve_pc_water_hazard,resolve_pc_water_route,resolve_pc_water_rescue
    water=resolve_pc_water_hazard(state,rng,decisions)
    if water is not None:return water
    water=resolve_pc_water_route(state,rng,decisions)
    if water is not None:return water
    from towr.domain.pc_water_manoeuvre_models import execute_pc_water_manoeuvre
    water=execute_pc_water_manoeuvre(state,rng,decisions)
    if water is not None:return water
    water=resolve_pc_water_rescue(state,rng,decisions)
    if water is not None:return water
    return None
