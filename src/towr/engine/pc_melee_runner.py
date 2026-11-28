"""One bounded, continuous PLAYER/Minion melee through K1 (ADR-0065)."""
from __future__ import annotations

from dataclasses import replace
from towr.domain.pc_magic_models import (complete_pc_casting,build_pc_casting_request,guarded_casting_test,
    expected_magic_interruption,pc_magic_unsupported,PcMiscastRollProof,PcMagicCleanupProof,build_magic_effect)
from towr.rules.miscast_resolution import resolve_miscast_roll
from towr.domain.pc_potion_models import selected_pc_potion, build_pc_potion_recover

from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_mount_models import expected_pc_dismount
from towr.domain.pc_demigryph_models import (PcDemigryphStrikeProof,
    expected_pc_demigryph_intent,build_pc_demigryph_strike,latest_pc_kernel_attack)
from towr.domain.pc_falling_models import (PcFallingProof,expected_pc_falling_request,
    falling_hazard_request,falling_acknowledgement_source,build_pc_falling_acknowledgement,
    falling_npc_disposition)
from towr.domain.pc_briarroot_models import expected_briarroot_update
from towr.domain.pc_briarroot_models import build_briarroot_release,PcBriarrootReleaseProof
from towr.domain.pc_melee_result_models import (pc_melee_briarroot_recovery,
    pc_melee_briarroot_weapon_drop,pc_melee_briarroot_weapon_recovery)
from towr.domain.pc_briarroot_weapon_models import (expected_briarroot_weapon_loss,
    expected_briarroot_weapon_approach,can_pickup_briarroot_weapon,
    build_briarroot_weapon_pickup,complete_briarroot_weapon_pickup,complete_briarroot_pc_pickup)
from towr.domain.pc_npc_shield_models import (
    expected_npc_shield_drop,build_npc_shield_pickup,complete_npc_shield_pickup,
)
from towr.domain.pc_weighted_net_models import (PcNetReleaseProof,PcNetPickupProof,PcNetRecoverKind,
    complete_weighted_net_throw,complete_weighted_net_equipment_proof,
    expected_weighted_net_incidental_pickup,expected_weighted_net_approach,
    build_weighted_net_release,build_weighted_net_pickup,weighted_net_item,
    weighted_net_release_item,weighted_net_pickup_item)
from towr.domain.recover_models import _expected_recover_execution
from towr.rules.recover_resolution import _complete_condition_removal_after_test
from towr.domain.pc_net_models import expected_pc_npc_net_draw
from towr.domain.pc_shield_models import (expected_pc_shield_release, expected_pc_shield_drop,
    expected_pc_shield_approach, complete_pc_shield_pickup)
from towr.domain.pc_weapon_inventory import expected_pc_weapon_swap
from towr.domain.pc_ranged_models import PcRangedReloadProof,build_pc_ranged_reload,complete_pc_ranged_shot
from towr.domain.pc_aim_models import (PcAimProof,PcAimSecondActionProof,build_pc_aim,
    expected_pc_aim_consumption,build_pc_aim_second_action)
from towr.domain.pc_npc_aim_models import (PcNpcAimProof,build_npc_aim,expected_npc_aim_consumption)
from towr.rules.aim_resolution import execute_aim_action
from towr.rules.fate_resolution import spend_fate_for_second_action
from towr.domain.pc_blunderbuss_models import PcBlunderbussNearbyProof, build_pc_blunderbuss_nearby, PcNearbyDecisions, pc_blunderbuss_snapshot
from towr.domain.pc_blunderbuss_models import (PcBlunderbussTargetProof,PcBlunderbussProfileProof,PcBlunderbussMinionDefeatProof,
    PcBlunderbussEndProof,current_pc_blunderbuss_wave,next_pc_blunderbuss_target,
    pc_blunderbuss_pending_npc_target,pc_blunderbuss_profile_decision)
from towr.domain.resolution_models import NearbyTargetsStaggerRequest
from towr.rules.secondary_target_resolution import resolve_nearby_targets_stagger
from towr.domain.pc_short_opening_models import expected_pc_npc_approach
from towr.domain.pc_battlefield_movement_models import (
    PcBattlefieldRecoverProof, expected_pc_action_positioning,
    pc_battlefield_npc_recover_selected, build_pc_battlefield_npc_recover,
    battlefield_recovered_injury,
)
from towr.domain.pc_battlefield_manoeuvre_models import (
    PcBattlefieldChargeProof,PcBattlefieldRunProof,proposed_pc_battlefield_manoeuvre,
    current_pc_charge,build_pc_battlefield_charge,build_pc_battlefield_run,
    build_pc_battlefield_run_extension,battlefield_after_manoeuvre,
)
from towr.rules.charge_action_execution import _complete_charge_movement_after_test
from towr.rules.run_action_execution import execute_run_action,_complete_run_athletics_extension_after_test
from towr.domain.pc_npc_ranged_models import (
    PcNpcRangedReloadProof, build_pc_npc_ranged_reload, complete_pc_npc_ranged_shot, pc_npc_ranged_weapon,
)
from towr.domain.reload_models import _complete_reload_action_after_test
from towr.domain.pc_melee_result_models import (
    PcAttackProof, PcAttackerStaggerProof, PcEnduranceProof, PcFateDecline,
    PcHandDropProof, PcMeleeOutcome, PcMeleeScenarioResult, PcMeleeState, PcMeleeStep,
    PcProfileWoundProof, PcMinionStaggerDefeatProof, PcRecoverProof, PcTurnEndProof, PcWoundCompletionProof,
    PcBodyConsequenceProof, PcWoundChoiceProof, PcHandSwapProof, PcBackupWeaponDrawProof, PcCriticalProof, PcIncapacitatedTurnEndProof, PcHelpProof, PcNpcHelpProof,
    build_pc_melee_attack, build_pc_melee_recover, build_pc_wound_completion, initial_pc_melee_state, pc_after_test,pc_melee_action_declaration,pc_attack_skill,
    pc_melee_action_id, pc_melee_next_actor, pc_melee_selected_action, pc_melee_unsupported,pc_is_casting_action,
    project_pc_melee_step, pc_melee_round_participants, validate_pc_melee_state_shape,
    validate_pc_melee_source_types, _pc_test,
    pc_melee_net_recovery,
)
from towr.domain.condition_models import StaggerChoice, Condition
from towr.domain.pc_backup_weapon_models import pc_backup_draw_hand, pc_preferred_weapon_hand
from towr.domain.pc_npc_exit_models import PcNpcExitProof,build_pc_npc_exit
from towr.rules.free_movement_resolution import resolve_free_movement
from towr.domain.pc_fate_test_models import build_pc_glorious_spend
from towr.domain.pc_help_models import build_pc_help_action, pc_attack_help_applications
from towr.domain.pc_npc_help_models import build_pc_npc_help_action,pc_npc_attack_help_applications
from towr.rules.automatic_help_resolution import execute_automatic_help_action
from towr.rules.help_resolution import _complete_help_action
from towr.domain._pc_heavy_wound_projection import consequence_sides, clutch_candidates
from towr.domain.critical_injury_models import CriticalInjuryTestRequest
from towr.rules.critical_injury_resolution import resolve_critical_injury_test
from towr.domain.injury_models import WoundConsequenceRequest, WoundEnduranceTestRequest, ProfileStateChangeRequest, WoundChoiceRequest, WoundChoice, WoundConsequence
from towr.domain.injury_models import MinionStaggerDefeatCause
from towr.domain.resolution_models import AttackerStaggerRequest
from towr.domain.test_models import Skill
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest,
    CombatRoundAdvanceRequest, CombatTurnEndRequest, CombatTurnEndResult, CombatTurnParticipant, CombatTurnStartRequest, CombatSide,
    ManoeuvreKind,
)
from towr.rules.attack_action_execution import _complete_attack_action, _validate_attack_action_slot
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.dice import RandomSource
from towr.rules.kernel import _resolve_kernel_attack_after_test
from towr.rules.protection_preparation import prepare_protection
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.test_resolution import RerollAllFailures, resolve_test, roll_test_initial, complete_test
from towr.rules.fate_resolution import spend_fate_for_glorious
from towr.rules.turn_resolution import start_combat_turn, reserve_combat_action_slot, end_combat_turn, advance_combat_round
from towr.rules.wound_effect_resolution import resolve_wound_endurance_test, resolve_wound_choice
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
from towr.domain.pc_npc_extra_attack_models import build_pc_npc_extra_attack_slot
from towr.domain.pc_npc_distraction_models import expected_pc_npc_distraction_expiry
from towr.domain.pc_npc_grudge_models import expected_pc_npc_grudge_encounter
from towr.domain.pc_bestigor_models import expected_pc_npc_blood_rage, pc_bestigor_glorious_source
from towr.domain.pc_generated_talents import (expected_wild_attack,pending_wild_attack,
    expected_defensive_stance)
from towr.domain.pc_flagellant_models import (PcNpcRecoverProof, PcFlagellantMissWoundProof,
    build_pc_npc_recover, flagellant_recovered_injury, build_pc_flagellant_miss_wound)
from towr.domain.pc_warped_form_models import (
    PcWarpedFormActivationProof, PcWarpedFormTargetProof, PcWarpedFormProfileProof,
    PcWarpedFormMinionDefeatProof, PcWarpedFormEndProof, current_warped_form,
    expected_pc_warped_form_activation, next_warped_form_target, WarpedFormDecisions,
)
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.injury_resolution import resolve_profile_wound


class _Decisions(RerollAllFailures):
    def choose_repeated_stagger(self, *, request, allowed_choices):
        if StaggerChoice.SUFFER_WOUND not in allowed_choices:
            raise ValueError('selected Wound strategy is unavailable')
        return StaggerChoice.SUFFER_WOUND

    def choose_wound_negation(self, *, request, table_roll, options):
        if options:
            raise ValueError('additional Wound negation is outside this PC scenario')
        return None

    def choose_monstrosity_impact(self, **kwargs):
        raise ValueError('Monstrosities are outside this PC scenario')


def _decline(state, actor_id, source_id, window):
    return PcFateDecline(actor_id,source_id,window,state.source.participant(actor_id).fate_policy)


def _resolve_pc_test(state, actor_id, skill, request, rng, decisions, *, area_attack=False):
    wild = pending_wild_attack(state)
    if skill is Skill.MELEE and wild is not None and wild.actor_id == actor_id:
        decisions = RerollAllFailures()
    initial = roll_test_initial(request,rng)
    from towr.domain.pc_oath_models import pc_can_honour_unmitigated, choose_pc_honour_outcome
    from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
    if (pc_can_honour_unmitigated(state, actor_id)
            and not any(value.rule_id == HONOUR_BOUND_GLORIOUS_RULE_ID for value in request.quality_modifiers)):
        raw = complete_test(initial, rng, decisions=decisions)
        return (choose_pc_honour_outcome(state, actor_id, request, raw, area_attack=area_attack),
            _decline(state,actor_id,request.id,'test'), None, request)
    selected = build_pc_glorious_spend(state,actor_id,skill,initial)
    if selected is None:
        return complete_test(initial,rng,decisions=decisions),_decline(state,actor_id,request.id,'test'),None,request
    spend = spend_fate_for_glorious(selected)
    return complete_test(initial,rng,request=spend.test,decisions=RerollAllFailures()),None,spend,spend.test


def _execute_immediate_strike(state,request,protection_request,rng,decisions):
    """A real weapon K1 strike with its own permission and no ordinary slot."""
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    # The Test/Fate/K1 mechanism is shared with the other outside-slot strike;
    # only the physical intent and the resulting typed proof differ.
    return _execute_free_strike(state,request,protection_request,rng,decisions,immediate=True)


def _execute_demigryph_strike(state,request,protection_request,rng,decisions):
    return _execute_free_strike(state,request,protection_request,rng,decisions,immediate=False)


def _execute_free_strike(state, request, protection_request, rng, decisions,*,immediate):
    """Resolve the mount's K1 strike without executing its parent's action again."""
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    weapon_intent = (request.weapon_intent if immediate else build_pc_explicit_attack_weapon_intent(state,
        request.actor_id,request.target_id,request.id,mount_attack=True))
    protection=prepare_protection(protection_request)
    actor=request.actor_id
    pc_actor=(actor if actor in state.source.pc_activation_order else request.target_id
        if request.target_id in state.source.pc_activation_order else None)
    attack_request=request.kernel_request.attack
    decline=glorious=None
    if actor==pc_actor:
        from towr.domain.pc_oath_models import attack_has_area_followups
        attacker,decline,glorious,effective=_resolve_pc_test(state,pc_actor,Skill.MELEE,
            attack_request.attacker_test,rng,decisions,area_attack=attack_has_area_followups(attack_request))
        defender=(None if attack_request.defender_test is None else
            resolve_test(attack_request.defender_test,rng,decisions=decisions))
        attack_request=replace(attack_request,attacker_test=effective)
    else:
        attacker=resolve_test(attack_request.attacker_test,rng,decisions=decisions)
        if pc_actor is None:
            defender=(None if attack_request.defender_test is None else
                resolve_test(attack_request.defender_test,rng,decisions=decisions))
        elif attack_request.defender_test is None:
            defender=None
        else:
            defender,decline,glorious,effective=_resolve_pc_test(state,pc_actor,
                protection_request.selected_skill,attack_request.defender_test,rng,decisions)
            attack_request=replace(attack_request,defender_test=effective)
    attack=_resolve_attack_after_tests(attack_request,attacker,defender)
    kernel=replace(request.kernel_request,attack=attack_request)
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    resolution=_resolve_kernel_attack_after_test(kernel,attack,rng,decisions=pc_attack_decisions(state,request,decisions))
    if not immediate:
        return PcDemigryphStrikeProof(request,protection,resolution,decline,glorious,weapon_intent=weapon_intent)
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
    from towr.domain.pc_armour_bane_models import build_armour_bane_application
    proof=PcImmediateStrikeProof(request,protection,resolution,decline,glorious,
        help_applications=pc_attack_help_applications(state,request.kernel_request.attack,
            weapon_intent=weapon_intent),
        npc_help_applications=pc_npc_attack_help_applications(state,request.kernel_request.attack))
    return replace(proof,magic_weapon=prepare_magic_weapon_attack(state,request,proof.execution,weapon_intent),
        armour_bane=build_armour_bane_application(state,request,proof.execution,weapon_intent.attack_use))


def apply_pc_melee_step(current: PcMeleeState, step: PcMeleeStep) -> PcMeleeState:
    """Apply only a fully source-bound, canonical journal step, once."""
    if not isinstance(current,PcMeleeState) or not isinstance(step,PcMeleeStep):
        raise TypeError('PC application requires typed current owner and step')
    validate_pc_melee_state_shape(current)
    validate_pc_melee_state_shape(step.source)
    validate_pc_melee_state_shape(step.state)
    # Reconstruct the actual prefix. Equal injury/clock snapshots alone do not
    # establish membership in this encounter's history.
    expected = initial_pc_melee_state(current.source)
    for proof in current.history:
        expected = project_pc_melee_step(expected,proof)
    if current != expected or step.source != current:
        raise ValueError('PC step is replayed, detached or belongs to a stale owner')
    validate_pc_melee_source_types(step.source,expected)
    projected = project_pc_melee_step(current,step.proof)
    if step.state != projected:
        raise ValueError('PC step state has been forged')
    validate_pc_melee_source_types(step.state,projected)
    return projected


def run_pc_melee_scenario(scenario, rng: RandomSource) -> PcMeleeScenarioResult:
    """Run the explicit policy until a real terminal outcome, budget or stop."""
    state = initial_pc_melee_state(scenario)
    steps = []
    from towr.domain.pc_oath_models import LadyWoundDecisions
    decisions = LadyWoundDecisions(_Decisions())

    def consume(proof):
        nonlocal state
        proof=complete_weighted_net_equipment_proof(state,proof)
        from towr.domain.pc_tool_models import complete_pc_tool_equipment_proof
        proof=complete_pc_tool_equipment_proof(state,proof)
        from towr.domain.pc_npc_champion_models import complete_npc_champion_equipment_proof
        proof=complete_npc_champion_equipment_proof(state,proof)
        step = PcMeleeStep(state,proof)
        steps.append(step)
        state = step.state

    def finish_turn():
        activation = expected_pc_warped_form_activation(state)
        if activation is not None:
            consume(activation)
            return
        combat = state.round_state
        actor = combat.active_turn.actor_id
        action_id = pc_melee_action_id(state,actor)
        is_pc = actor in scenario.pc_activation_order
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_test,npc_champion_after_test
        from towr.domain.pc_actor_models import pc_actor_injury
        champion=is_npc_champion(state,actor)
        critical = None
        dead = (is_pc or champion) and pc_actor_injury(state,actor).dead
        if (is_pc or champion) and not dead and pc_actor_injury(state,actor).conditions.has(Condition.CRITICALLY_INJURED):
            test_request = (_pc_test(state,actor,action_id+':critical:endurance',Skill.ENDURANCE) if is_pc else
                npc_champion_test(state,actor,action_id+':critical:endurance',Skill.ENDURANCE))
            if is_pc:
                test,decline,glorious,_ = _resolve_pc_test(state,actor,Skill.ENDURANCE,test_request,rng,decisions)
            else:
                test=resolve_test(test_request,rng,decisions=decisions);decline=glorious=None
            injury=pc_after_test(state,actor) if is_pc else npc_champion_after_test(state,actor)
            request = CriticalInjuryTestRequest(action_id+':critical',actor,injury,test_request.id)
            critical = PcCriticalProof(test_request,resolve_critical_injury_test(request,test),decline,glorious)
        if not combat.active_turn.action_slots:
            defenceless=(is_pc or champion) and pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS)
            from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked
            rule=('RULE-HEALTH-008:broken-blocked-turn' if pc_broken_turn_blocked(state) and not defenceless
                else 'RULE-HEALTH-008:defenceless-turn')
            clock = replace(combat,active_turn=None,
                completed_turn_entity_ids=(*combat.completed_turn_entity_ids,actor))
            result = CombatTurnEndResult(action_id+':end',clock,combat.active_turn,clock.next_side,clock.round_complete,
                ('RULE-COMBAT-001:rounds-sides-turns',rule))
            consume(PcIncapacitatedTurnEndProof(result,critical))
        else:
            decline = _decline(state,actor,action_id+':end','action') if is_pc and not dead else None
            result = end_combat_turn(CombatTurnEndRequest(action_id+':end',combat,actor))
            consume(PcTurnEndProof(result,decline,critical))

    while True:
        consumption = expected_pc_aim_consumption(state)
        if consumption is None:
            consumption = expected_npc_aim_consumption(state)
        if consumption is not None:
            consume(consumption)
            continue
        from towr.domain.pc_oath_models import expected_oath_negation_ack
        oath_ack = expected_oath_negation_ack(state)
        if oath_ack is not None:
            consume(oath_ack)
            continue
        from towr.domain.pc_medical_models import (pending_medical_work,expected_medical_treatment_application,
            expected_medical_suppression,complete_medical_suppression,expected_medical_risk,
            PcMedicalTreatmentApplicationProof,PcMedicalSuppressionProof,PcMedicalRiskProof)
        medical_work=pending_medical_work(state)
        if medical_work is not None:
            treatment=expected_medical_treatment_application(state)
            if treatment is not None:
                from towr.rules.recover_resolution import apply_recover_wound_treatment
                consume(PcMedicalTreatmentApplicationProof(apply_recover_wound_treatment(treatment)))
            else:
                suppression=expected_medical_suppression(state)
                if suppression is not None:
                    if suppression.surgeon_id in scenario.pc_activation_order:
                        test,decline,glorious,effective=_resolve_pc_test(state,suppression.surgeon_id,Skill.RECALL,
                            suppression.recall_test,rng,decisions)
                    else:
                        effective=suppression.recall_test
                        test=resolve_test(effective,rng,decisions=decisions);decline=glorious=None
                    result=complete_medical_suppression(replace(suppression,recall_test=effective),test)
                    consume(PcMedicalSuppressionProof(suppression,result,decline,glorious))
                else:
                    risk=expected_medical_risk(state)
                    from towr.rules.surgery_failure_resolution import resolve_surgery_failure
                    consume(PcMedicalRiskProof(risk,resolve_surgery_failure(risk,rng)))
            continue
        from towr.domain.pc_magic_weapon_models import expected_scarab_charge
        scarab_charge=expected_scarab_charge(state)
        if scarab_charge is not None:
            consume(scarab_charge)
            continue
        from towr.domain.pc_terrain_models import expected_pc_terrain_traversal,PcTerrainTraversalProof
        terrain=expected_pc_terrain_traversal(state)
        if terrain is not None:
            from towr.rules.difficult_terrain_resolution import _complete_difficult_terrain_after_test
            if terrain.actor_id in scenario.pc_activation_order:
                test,decline,glorious,effective=_resolve_pc_test(state,terrain.actor_id,Skill.ATHLETICS,
                    terrain.athletics_test,rng,decisions)
            else:
                effective=terrain.athletics_test
                test=resolve_test(effective,rng,decisions=decisions)
                decline=glorious=None
            completed=_complete_difficult_terrain_after_test(replace(terrain.traversal,athletics_test=effective),test)
            consume(PcTerrainTraversalProof(terrain,completed,decline,glorious))
            continue
        from towr.domain.pc_give_ground_models import expected_pc_give_ground
        ground=expected_pc_give_ground(state)
        if ground is not None:
            consume(ground)
            continue
        from towr.domain.pc_brawn_displacement_models import expected_pc_brawn_shove
        shove=expected_pc_brawn_shove(state)
        if shove is not None:
            consume(shove)
            continue
        from towr.domain.pc_broken_battlefield_models import expected_pc_broken_battlefield_step
        broken=expected_pc_broken_battlefield_step(state)
        if broken is not None:
            consume(broken)
            continue
        shield_drop = expected_pc_shield_drop(state)
        if shield_drop is not None:
            consume(shield_drop)
            continue
        lost_weapon=expected_briarroot_weapon_loss(state)
        if lost_weapon is not None:
            consume(lost_weapon)
            continue
        dismount=expected_pc_dismount(state)
        if dismount is not None:
            consume(dismount)
            continue
        from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
        retention = expected_pc_mount_retention(state)
        if retention is not None:
            consume(retention)
            continue
        if falling_acknowledgement_source(state) is not None:
            consume(build_pc_falling_acknowledgement(state))
            continue
        falling=expected_pc_falling_request(state)
        if falling is not None:
            test=decline=glorious=result=disposition=None
            if falling.avoidance_test is not None:
                if falling.actor_id in scenario.pc_activation_order:
                    test,decline,glorious,_=_resolve_pc_test(state,falling.actor_id,Skill.ATHLETICS,
                        falling.avoidance_test,rng,decisions)
                else:
                    test=resolve_test(falling.avoidance_test,rng,decisions=decisions)
                result=resolve_hazard(falling_hazard_request(falling,test),rng,decisions=decisions)
                if falling.actor_id in scenario.npc_activation_order and result.profile_wound is not None:
                    disposition=falling_npc_disposition(scenario,falling.actor_id)
            consume(PcFallingProof(falling,test,result,decline,glorious,disposition))
            continue
        from towr.domain.pc_companion_departure_models import expected_companion_departure
        departure=expected_companion_departure(state)
        if departure is not None:
            consume(departure)
            continue
        from towr.domain.pc_companion_landing_models import expected_companion_landing
        landing=expected_companion_landing(state)
        if landing is not None:
            consume(landing)
            continue
        from towr.domain.pc_back_in_saddle_models import expected_back_in_saddle_move, expected_back_in_saddle_recover
        paid_remount = expected_back_in_saddle_recover(state)
        if paid_remount is not None:
            consume(paid_remount)
            continue
        remount = expected_back_in_saddle_move(state)
        if remount is not None:
            consume(remount)
            continue
        from towr.domain.pc_weapon_area_models import (weapon_hazard_completion,expected_weapon_area_step,
            expected_ablaze_hazard,PcWeaponHazardRequest,PcWeaponHazardProof,weapon_hazard_resolution_request)
        weapon_phase=weapon_hazard_completion(state) or expected_weapon_area_step(state) or expected_ablaze_hazard(state)
        if weapon_phase is not None:
            if type(weapon_phase) is PcWeaponHazardRequest:
                actor=weapon_phase.actor_id
                if actor in scenario.pc_activation_order:
                    test,decline,glorious,_=_resolve_pc_test(state,actor,Skill.ENDURANCE,
                        weapon_phase.avoidance_test,rng,decisions)
                else:
                    test=resolve_test(weapon_phase.avoidance_test,rng,decisions=decisions)
                    decline=glorious=None
                result=resolve_hazard(weapon_hazard_resolution_request(weapon_phase,test),rng,decisions=decisions)
                from towr.domain.pc_falling_models import falling_npc_disposition
                disposition=(falling_npc_disposition(scenario,actor)
                    if actor in scenario.npc_activation_order and result.profile_wound is not None else None)
                consume(PcWeaponHazardProof(weapon_phase,test,result,decline,glorious,disposition))
            else:
                consume(weapon_phase)
            continue
        briarroot=expected_briarroot_update(state)
        if briarroot is not None:
            consume(briarroot)
            continue
        npc_shield_drop=expected_npc_shield_drop(state)
        if npc_shield_drop is not None:
            consume(npc_shield_drop)
            continue
        weapon_drop=pc_melee_briarroot_weapon_drop(state)
        if weapon_drop is not None:
            consume(weapon_drop)
            continue
        magic_stop = pc_magic_unsupported(state)
        if magic_stop is not None:
            return PcMeleeScenarioResult(scenario,tuple(steps),PcMeleeOutcome.UNSUPPORTED_PATH,magic_stop)
        interruption = expected_magic_interruption(state)
        if interruption is not None:
            consume(interruption)
            continue
        if state.magic_pending is not None and not state.pending and state.pending_wound is None:
            phase = state.magic_pending
            if phase.tasks:
                consume(build_magic_effect(state,rng))
            elif phase.miscast_request is not None:
                from towr.domain.pc_magic_actor_models import actor_magic_state
                consume(PcMiscastRollProof(phase.miscast_request,
                    resolve_miscast_roll(phase.miscast_request,actor_magic_state(state,phase.caster_id),rng)))
            else:
                consume(PcMagicCleanupProof(phase.source_id))
            continue
        from towr.domain.pc_countercasting_models import (build_pc_casting_commit,
            next_pc_countercasting_request,complete_pc_countercasting,expected_countercasting_miscast)
        counter_miscast=expected_countercasting_miscast(state)
        if counter_miscast is not None:
            consume(counter_miscast)
            continue
        if state.casting_window is not None and not state.pending and state.pending_wound is None:
            reaction=next_pc_countercasting_request(state)
            if reaction is None:
                consume(build_pc_casting_commit(state))
            else:
                from towr.domain.magic_willpower_models import guarded_magic_willpower_test
                test_request=guarded_magic_willpower_test(reaction)
                if reaction.actor_id in scenario.pc_activation_order:
                    test,decline,glorious,_=_resolve_pc_test(state,reaction.actor_id,Skill.WILLPOWER,
                        test_request,rng,decisions)
                else:
                    test=resolve_test(test_request,rng,decisions=decisions)
                    decline=glorious=None
                consume(complete_pc_countercasting(state,test,decline,glorious))
            continue
        from towr.domain.pc_ongoing_spell_models import (expected_ongoing_miscast,
            next_ongoing_maintenance,complete_ongoing_maintenance,build_ongoing_dispel_commit,is_ongoing_dispel_action)
        from towr.domain.pc_bound_object_models import expected_bound_spell_completion,selected_bound_weapon_instance
        bound_completion=expected_bound_spell_completion(state)
        if bound_completion is not None:
            consume(bound_completion)
            continue
        ongoing_miscast=expected_ongoing_miscast(state)
        if ongoing_miscast is not None:
            consume(ongoing_miscast)
            continue
        if state.ongoing_dispel_window is not None:
            request=next_ongoing_maintenance(state)
            if request is None:
                consume(build_ongoing_dispel_commit(state))
            else:
                from towr.domain.magic_willpower_models import guarded_magic_willpower_test
                guarded=guarded_magic_willpower_test(request)
                if request.actor_id in scenario.pc_activation_order:
                    test,decline,glorious,_=_resolve_pc_test(state,request.actor_id,Skill.WILLPOWER,guarded,rng,decisions)
                else:
                    test=resolve_test(guarded,rng,decisions=decisions)
                    decline=glorious=None
                consume(complete_ongoing_maintenance(state,test,decline,glorious))
            continue
        from towr.domain.pc_ongoing_spell_models import expected_ongoing_battle_end
        battle_spell_end=expected_ongoing_battle_end(state)
        if battle_spell_end is not None:
            consume(battle_spell_end)
            continue
        grudge_encounter=expected_pc_npc_grudge_encounter(state)
        if grudge_encounter is not None:
            consume(grudge_encounter)
            continue
        unsupported = pc_melee_unsupported(state)
        if unsupported is not None:
            return PcMeleeScenarioResult(scenario,tuple(steps),PcMeleeOutcome.UNSUPPORTED_PATH,unsupported)
        # The raw PLAYER injury can already have dead=True. Never decide defeat
        # while the actual Near Miss lifecycle window remains unresolved.
        if state.pending_wound is not None:
            pending = state.pending_wound
            pc_actor = state.pending_actor_id
            request = build_pc_wound_completion(state)
            decline = (_decline(state,pc_actor,pending.request_id,'wound')
                if pc_actor in scenario.pc_activation_order and request.near_miss is None else None)
            completion = complete_character_wound_lifecycle(request)
            consume(PcWoundCompletionProof(completion,decline))
            continue
        if state.pending:
            pending = state.pending[0]
            pc_actor = state.pending_actor_id
            from towr.domain.pc_cleaving_blow_models import (
                cleaving_pending_npc_target,current_cleaving_wave,cleaving_profile_decision,
                PcCleavingProfileProof,PcCleavingMinionDefeatProof,
            )
            cleaving_target=cleaving_pending_npc_target(state)
            if cleaving_target is not None:
                wave=current_cleaving_wave(state)
                if type(pending) is MinionStaggerDefeatCause:
                    consume(PcCleavingMinionDefeatProof(wave.wave_id,pc_actor,pending))
                elif type(pending) is ProfileStateChangeRequest:
                    consume(PcCleavingProfileProof(wave.wave_id,pc_actor,pending,
                        cleaving_profile_decision(state,cleaving_target)))
                else:
                    raise ValueError('unexpected Cleaving Blow NPC continuation')
                continue
            blunderbuss=current_pc_blunderbuss_wave(state)
            nearby_target=pc_blunderbuss_pending_npc_target(state)
            if nearby_target is not None:
                if type(pending) is MinionStaggerDefeatCause:
                    consume(PcBlunderbussMinionDefeatProof(blunderbuss.request.kernel_request.id,pc_actor,pending))
                    continue
                if type(pending) is not ProfileStateChangeRequest:
                    raise ValueError('unexpected ordinary nearby Minion continuation')
                consume(PcBlunderbussProfileProof(blunderbuss.request.kernel_request.id,pc_actor,
                    pending,pc_blunderbuss_profile_decision(state,nearby_target)))
                continue
            wave = current_warped_form(state)
            from towr.domain.pc_actor_models import pc_companion
            if wave is not None and pc_actor not in scenario.pc_activation_order:
                if type(pending) is MinionStaggerDefeatCause:
                    consume(PcWarpedFormMinionDefeatProof(wave.activation_id, pc_actor))
                elif type(pending) is ProfileStateChangeRequest:
                    policy = next(p for p in scenario.npc_warped_form_policies if p.actor_id == wave.actor_id)
                    decision = (next(d for d in policy.npc_defeat_decisions if d.target_id == pc_actor)
                        if pending.defeated and pc_companion(state,pc_actor) is None else None)
                    consume(PcWarpedFormProfileProof(wave.activation_id, pc_actor, pending, decision))
                else:
                    raise ValueError('unexpected wave NPC continuation')
                continue
            if type(pending) is NearbyTargetsStaggerRequest:
                if blunderbuss is not None:
                    target=next_pc_blunderbuss_target(state)
                    if target is None:
                        consume(PcBlunderbussEndProof(blunderbuss.request.kernel_request.id))
                    else:
                        consume(PcBlunderbussTargetProof(blunderbuss.request.kernel_request.id,
                            target,resolve_stagger_impact(target,rng,decisions=WarpedFormDecisions())))
                    continue
                request = build_pc_blunderbuss_nearby(state)
                result = resolve_nearby_targets_stagger(request,rng,decisions=PcNearbyDecisions())
                attack = next(p for p in reversed(state.history) if type(p) is PcAttackProof
                    and p.request.kernel_request.id == request.source.resolution_id)
                participant = scenario.participant(attack.request.actor_id)
                dispositions = tuple(participant.defeat_decision(target.target_id) for target in result.targets
                    if target.impact.profile_wound is not None and target.impact.profile_wound.state_change.defeated)
                consume(PcBlunderbussNearbyProof(request,result,dispositions))
            elif isinstance(pending,WoundEnduranceTestRequest):
                from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_test,npc_champion_after_test
                if is_npc_champion(state,pc_actor):
                    test_request=npc_champion_test(state,pc_actor,pending.test_id,Skill.ENDURANCE)
                    test=resolve_test(test_request,rng,decisions=decisions);decline=glorious=None
                    injury=npc_champion_after_test(state,pc_actor)
                else:
                    test_request = _pc_test(state,pc_actor,pending.test_id,Skill.ENDURANCE)
                    test,decline,glorious,_ = _resolve_pc_test(state,pc_actor,Skill.ENDURANCE,test_request,rng,decisions)
                    injury=pc_after_test(state,pc_actor)
                result = resolve_wound_endurance_test(pending,injury,test)
                consume(PcEnduranceProof(pending,test_request,test,result,decline,glorious))
            elif isinstance(pending,WoundChoiceRequest):
                from towr.domain.pc_actor_models import pc_actor_character_body
                body=pc_actor_character_body(state,pc_actor)
                choice = WoundChoice.DROP_AND_CLUTCH_STOMACH if clutch_candidates(body) else WoundChoice.BECOME_DEFENCELESS
                consume(PcWoundChoiceProof(resolve_wound_choice(pending,body.injury,choice)))
            elif isinstance(pending,WoundConsequenceRequest):
                from towr.domain.pc_actor_models import pc_actor_character_body
                member = pc_actor_character_body(state,pc_actor)
                if pending.consequence is WoundConsequence.LOSE_D10_TEETH:
                    die = rng.randint(1,10)
                    consume(PcBodyConsequenceProof(pending,die,None,die))
                elif pending.consequence is WoundConsequence.DROP_ONE_HAND_ITEM_AND_CLUTCH_STOMACH:
                    candidates = clutch_candidates(member)
                    hand = next((side for side in candidates if side is not member.weapon_hand),candidates[0])
                    consume(PcBodyConsequenceProof(pending,None,hand))
                else:
                    sides = consequence_sides(member,pending)
                    die = rng.randint(1,10) if len(sides) == 2 else None
                    hand = (PcWeaponHand.LEFT if die <= 5 else PcWeaponHand.RIGHT) if die is not None else (sides[0] if sides else None)
                    if pending.consequence is WoundConsequence.DROP_RANDOM_HAND_ITEM and die is not None:
                        consume(PcHandDropProof(pending,die,hand))
                    else:
                        consume(PcBodyConsequenceProof(pending,die,hand))
            elif isinstance(pending,AttackerStaggerRequest):
                stance = expected_defensive_stance(state)
                if stance is not None:
                    consume(stance)
                    continue
                replacement = build_pc_flagellant_miss_wound(state)
                if replacement is None:
                    consume(PcAttackerStaggerProof(pending))
                else:
                    actor = state.round_state.active_turn.actor_id
                    consume(PcFlagellantMissWoundProof(actor,pending,replacement.state,resolve_profile_wound(replacement)))
            elif type(pending) is MinionStaggerDefeatCause:
                consume(PcMinionStaggerDefeatProof(pending))
            elif isinstance(pending,ProfileStateChangeRequest):
                attack = latest_pc_kernel_attack(state)
                from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
                decision = pc_profile_wound_decision(state,attack) if pending.defeated else None
                consume(PcProfileWoundProof(pending,decision))
            else:
                raise ValueError('unexpected mandatory PC continuation')
            continue
        blunderbuss=current_pc_blunderbuss_wave(state)
        if blunderbuss is not None:
            target=next_pc_blunderbuss_target(state)
            if target is None:
                consume(PcBlunderbussEndProof(blunderbuss.request.kernel_request.id))
            else:
                consume(PcBlunderbussTargetProof(blunderbuss.request.kernel_request.id,
                    target,resolve_stagger_impact(target,rng,decisions=WarpedFormDecisions())))
            continue
        from towr.domain.pc_cleaving_blow_models import (
            expected_cleaving_start,current_cleaving_wave,next_cleaving_target,
            PcCleavingTargetProof,PcCleavingEndProof,
        )
        cleaving=expected_cleaving_start(state)
        if cleaving is not None:
            consume(cleaving)
            continue
        cleaving=current_cleaving_wave(state)
        if cleaving is not None:
            target=next_cleaving_target(state)
            if target is None:
                consume(PcCleavingEndProof(cleaving.wave_id))
            else:
                consume(PcCleavingTargetProof(cleaving.wave_id,target,
                    resolve_stagger_impact(target,rng,decisions=WarpedFormDecisions())))
            continue
        distraction_expiry=expected_pc_npc_distraction_expiry(state)
        if distraction_expiry is not None:
            consume(distraction_expiry)
            continue
        activation = expected_pc_warped_form_activation(state)
        if activation is not None:
            consume(activation)
            continue
        wave = current_warped_form(state)
        if wave is not None:
            target = next_warped_form_target(state)
            if target is None:
                consume(PcWarpedFormEndProof(wave.activation_id))
            else:
                consume(PcWarpedFormTargetProof(wave.activation_id, target,
                    resolve_stagger_impact(target, rng, decisions=WarpedFormDecisions())))
            continue
        turn = state.round_state.active_turn
        if (turn is not None and turn.actor_id in {p.actor_id for p in scenario.npc_warped_form_policies}
                and turn.action_slots and all(s.executed for s in turn.action_slots)):
            finish_turn()
            continue
        turn = state.round_state.active_turn
        if (turn is not None and turn.actor_id in scenario.npc_activation_order
                and state.enemy(turn.actor_id).definition.id=='pc-book-npc:great_stag'
                and turn.action_slots and all(slot.executed for slot in turn.action_slots)):
            extra = build_pc_npc_extra_attack_slot(state)
            if extra is not None:
                consume(reserve_combat_action_slot(extra))
            else:
                finish_turn()
            continue
        turn = state.round_state.active_turn
        if (turn is not None and turn.actor_id in scenario.pc_activation_order
                and state.participant(turn.actor_id).injury.dead):
            finish_turn()
            continue
        if not state.live_party:
            return PcMeleeScenarioResult(scenario,tuple(steps),PcMeleeOutcome.PARTY_DEFEATED)
        if not state.live_enemies:
            turn = state.round_state.active_turn
            if (turn is not None and turn.actor_id in scenario.pc_activation_order
                    and state.participant(turn.actor_id).injury.conditions.has(Condition.CRITICALLY_INJURED)):
                finish_turn()
                continue
            return PcMeleeScenarioResult(scenario,tuple(steps),PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked,pc_broken_run_selected
        if pc_broken_turn_blocked(state):
            finish_turn()
            continue
        if pc_broken_run_selected(state) and not state.round_state.active_turn.action_slots:
            actor=state.round_state.active_turn.actor_id
            from towr.domain.pc_battlefield_musician_models import build_pc_musician_signal
            from towr.domain.talent_battlefield_musician_models import BattlefieldMusicianSignalKind
            from towr.domain.pc_musician_effect_models import PcMusicianSignalProof
            from towr.rules.battlefield_musician_resolution import issue_battlefield_musician_signal
            signal=build_pc_musician_signal(state,BattlefieldMusicianSignalKind.RETREAT)
            if signal is not None:
                consume(PcMusicianSignalProof(issue_battlefield_musician_signal(signal)))
                continue
            consume(reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,actor)+':reserve',
                state.round_state,actor,pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
            continue
        combat = state.round_state
        if combat.active_turn is None:
            if combat.round_complete:
                if combat.round_number == scenario.max_rounds:
                    return PcMeleeScenarioResult(scenario,tuple(steps),PcMeleeOutcome.ROUND_LIMIT)
                participants = pc_melee_round_participants(state)
                request = CombatRoundAdvanceRequest(f'{scenario.id}:r{combat.round_number}:advance',combat,participants)
                result = advance_combat_round(request)
                from towr.domain.pc_ongoing_lifetime_models import has_native_spell_lifetimes,PcSpellRoundAdvanceProof
                consume(PcSpellRoundAdvanceProof(request,result) if has_native_spell_lifetimes(state) else result)
            else:
                actor = pc_melee_next_actor(state)
                consume(start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',combat,actor)))
            continue
        actor = combat.active_turn.actor_id
        action_id = pc_melee_action_id(state,actor)
        from towr.domain.pc_npc_champion_models import is_npc_champion
        if (is_npc_champion(state,actor) and not combat.active_turn.action_slots
                and state.enemy(actor).state.injury.conditions.has(Condition.DEFENCELESS)):
            finish_turn()
            continue
        from towr.domain.pc_actor_models import pc_companion, pc_actor_injury
        if pc_companion(state, actor) is not None and not pc_broken_run_selected(state):
            from towr.domain.pc_companion_turn_models import expected_companion_wait, build_companion_recover
            waiting = expected_companion_wait(state)
            if waiting is not None:
                consume(waiting)
            elif not combat.active_turn.action_slots:
                consume(reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',combat,actor,
                    pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
            elif not combat.active_turn.action_slots[-1].executed:
                request = build_companion_recover(state)
                from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
                result = expected_pc_standard_recover(request)
                before = pc_actor_injury(state, actor)
                consume(PcBattlefieldRecoverProof(request,result,before,battlefield_recovered_injury(before,result)))
            else:
                finish_turn()
            continue
        if not combat.active_turn.action_slots:
            from towr.domain.pc_bound_object_models import expected_bound_weapon_preparation,bound_weapon_preparation
            bound_preparation=expected_bound_weapon_preparation(state)
            if bound_preparation is not None:
                consume(bound_preparation)
                continue
            if bound_weapon_preparation(state) is not None:
                consume(reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',combat,actor,
                    pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
                continue
            from towr.domain.pc_medical_tactics import expected_medical_intent,committed_medical_intent
            from towr.domain.pc_medical_equipment_models import expected_medical_preparation
            medical_intent=expected_medical_intent(state)
            if medical_intent is not None:
                consume(medical_intent)
                continue
            if committed_medical_intent(state) is not None:
                preparation=expected_medical_preparation(state)
                if preparation is not None:
                    consume(preparation)
                    continue
                consume(reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',combat,actor,
                    pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
                continue
            from towr.domain.pc_musician_tactics import expected_musician_intent,committed_musician_intent
            from towr.domain.pc_musician_equipment_models import plan_musician_equipment
            from towr.domain.pc_battlefield_musician_models import build_pc_musician_signal
            from towr.domain.pc_musician_effect_models import PcMusicianSignalProof
            from towr.rules.battlefield_musician_resolution import issue_battlefield_musician_signal
            music_intent=expected_musician_intent(state)
            if music_intent is not None:
                consume(music_intent)
                continue
            music=committed_musician_intent(state)
            if music is not None:
                if not music.choice.music_pickup:
                    equipment=plan_musician_equipment(state,actor,music.choice.music_item_id)
                    if equipment is not None:
                        consume(equipment)
                        continue
                    signal=build_pc_musician_signal(state)
                    if signal is not None:
                        consume(PcMusicianSignalProof(issue_battlefield_musician_signal(signal)))
                        continue
                consume(reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',
                    combat,actor,pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
                continue
            cleanup=plan_musician_equipment(state,actor,None)
            if cleanup is not None:
                consume(cleanup)
                continue
            from towr.domain.pc_npc_weapon_inventory import expected_npc_weapon_equip
            npc_equip=expected_npc_weapon_equip(state)
            if npc_equip is not None:
                consume(npc_equip)
                continue
            exit_request = build_pc_npc_exit(state,actor)
            if exit_request is not None:
                from towr.domain.talent_battlefield_musician_models import BattlefieldMusicianSignalKind
                signal=build_pc_musician_signal(state,BattlefieldMusicianSignalKind.RETREAT)
                if signal is not None:
                    consume(PcMusicianSignalProof(issue_battlefield_musician_signal(signal)))
                    continue
                consume(PcNpcExitProof(exit_request,resolve_free_movement(exit_request)))
                continue
            approach = expected_pc_npc_approach(state)
            if approach is not None:
                consume(approach)
                continue
            if actor in scenario.pc_activation_order:
                member = state.participant(actor)
                if member.injury.conditions.has(Condition.DEFENCELESS) and selected_pc_potion(state) is None:
                    finish_turn()
                    continue
                shield_release = expected_pc_shield_release(state)
                if shield_release is not None:
                    consume(shield_release)
                    continue
                swap=expected_pc_weapon_swap(state)
                if swap is not None:
                    consume(swap)
                    continue
                casting = pc_is_casting_action(state)
                draw_hand = pc_backup_draw_hand(state,actor) if selected_pc_potion(state) is None and not casting else None
                if draw_hand is not None:
                    consume(PcBackupWeaponDrawProof(actor,member.weapon_hand,draw_hand))
                    continue
                hand = pc_preferred_weapon_hand(state,actor) if selected_pc_potion(state) is None and not casting else None
                if member.weapon_hand is not None and hand is not None and hand is not member.weapon_hand:
                    consume(PcHandSwapProof(member.weapon_hand,hand))
                    continue
            # Position from actual held equipment after its mandatory
            # draw/swap/regrip receipts, before reserving the ordinary action.
            incidental_net=expected_weighted_net_incidental_pickup(state)
            if incidental_net is not None:
                consume(incidental_net)
                continue
            recovery=pc_melee_net_recovery(state)
            if recovery is not None and recovery.requires_approach:
                approach=expected_weighted_net_approach(state,actor,recovery.item_id)
                if approach is not None:
                    consume(approach)
                    continue
            weapon_recovery=pc_melee_briarroot_weapon_recovery(state)
            if weapon_recovery is not None:
                approach=expected_briarroot_weapon_approach(state,actor,weapon_recovery.weapon_id)
                if approach is not None:
                    consume(approach)
                    continue
            shield_approach = expected_pc_shield_approach(state) if recovery is None and weapon_recovery is None else None
            if shield_approach is not None:
                consume(shield_approach)
                continue
            movement = (expected_pc_action_positioning(state) if recovery is None
                and weapon_recovery is None
                and shield_approach is None else None)
            if movement is not None:
                consume(movement)
                continue
            consume(reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',combat,actor,
                pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
            continue
        if not combat.active_turn.action_slots[-1].executed:
            from towr.domain.pc_medical_tactics import committed_medical_intent,MedicalActionKind
            medical_intent=committed_medical_intent(state)
            if medical_intent is not None:
                choice=medical_intent.choice
                from towr.domain.pc_medical_models import (build_medical_treatment,complete_medical_treatment,
                    build_medical_surgery,complete_medical_surgery,PcMedicalTreatmentProof,PcMedicalSurgeryProof)
                if choice.pickup_tool:
                    from towr.domain.pc_medical_equipment_models import build_medical_tool_recover,complete_medical_tool_recover
                    request=build_medical_tool_recover(state)
                    consume(complete_medical_tool_recover(state,execute_recover_action(request,rng)))
                else:
                    surgery=choice.kind is MedicalActionKind.SURGERY
                    if surgery:
                        request,hand=build_medical_surgery(state,choice.target_id,choice.wound_sequence)
                        test_request=request.dexterity_test;skill=Skill.DEXTERITY
                    else:
                        request=build_medical_treatment(state,choice.target_id,choice.wound_sequence)
                        test_request=request.test;skill=Skill.RECALL
                    test=decline=glorious=None;effective=test_request
                    if test_request is not None:
                        if actor in scenario.pc_activation_order:
                            test,decline,glorious,effective=_resolve_pc_test(state,actor,skill,test_request,rng,decisions)
                        else:
                            test=resolve_test(test_request,rng,decisions=decisions)
                    if surgery:
                        result=complete_medical_surgery(replace(request,dexterity_test=effective),test)
                        consume(PcMedicalSurgeryProof(request,hand,result,decline,glorious))
                    else:
                        prepared=(request if effective is test_request else replace(request,recover=replace(request.recover,
                            choice=replace(request.recover.choice,recall_test=effective))))
                        consume(PcMedicalTreatmentProof(request,complete_medical_treatment(prepared,test),decline,glorious))
                continue
            from towr.domain.pc_oath_models import lady_prayer_selected, build_pc_lady_prayer, PcLadyPrayerProof
            if lady_prayer_selected(state):
                from towr.domain.talent_lady_prayer_models import execute_lady_prayer
                consume(PcLadyPrayerProof(execute_lady_prayer(build_pc_lady_prayer(state))))
                continue
            demigryph_intent=expected_pc_demigryph_intent(state)
            if demigryph_intent is not None:
                consume(demigryph_intent)
                continue
            wild=expected_wild_attack(state)
            if wild is not None:
                consume(wild)
                continue
            if (pc_melee_selected_action(state) is CombatActionKind.MANOEUVRE
                    and current_pc_charge(state,actor) is None):
                proposal=proposed_pc_battlefield_manoeuvre(state)
                if proposal is None:
                    raise ValueError('reserved Manoeuvre lost its actual positioning proposal')
                target=proposal.target_id
                previous=state.battlefield
                decline=glorious=None
                if proposal.kind is ManoeuvreKind.MOVE_CAREFULLY:
                    from towr.domain.pc_battlefield_manoeuvre_models import build_pc_battlefield_careful,PcBattlefieldCarefulProof
                    from towr.rules.move_carefully_resolution import execute_move_carefully_action
                    request=build_pc_battlefield_careful(state,target)
                    result=execute_move_carefully_action(request)
                    consume(PcBattlefieldCarefulProof(request,result,previous,
                        battlefield_after_manoeuvre(state,result,target),target_id=target))
                elif proposal.kind is ManoeuvreKind.CHARGE:
                    request=build_pc_battlefield_charge(state,target)
                    effective=request.athletics_test
                    test=None
                    if effective is not None:
                        if actor in scenario.pc_activation_order:
                            test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.ATHLETICS,
                                request.athletics_test,rng,decisions)
                        else:
                            test=resolve_test(effective,rng,decisions=decisions)
                    result=_complete_charge_movement_after_test(replace(request,athletics_test=effective),test)
                    consume(PcBattlefieldChargeProof(request,result,previous,
                        battlefield_after_manoeuvre(state,result,target),decline,glorious))
                else:
                    request=build_pc_battlefield_run(state,target)
                    result=execute_run_action(request)
                    extension=build_pc_battlefield_run_extension(state,result,target)
                    completed=None
                    if extension is not None:
                        effective=extension.athletics_test
                        if actor in scenario.pc_activation_order:
                            test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.ATHLETICS,
                                extension.athletics_test,rng,decisions)
                        else:
                            test=resolve_test(effective,rng,decisions=decisions)
                        completed=_complete_run_athletics_extension_after_test(
                            replace(extension,athletics_test=effective),test)
                    consume(PcBattlefieldRunProof(request,result,previous,
                        battlefield_after_manoeuvre(state,result,target,extension_result=completed),
                        extension_request=extension,extension_result=completed,
                        fate_decline=decline,glorious=glorious,target_id=target))
                continue
            from towr.domain.pc_musician_tactics import committed_musician_intent
            from towr.domain.pc_battlefield_musician_models import (
                build_pc_musician_action,build_pc_musician_recover,PcMusicianRecoverProof,
            )
            from towr.domain.pc_musician_effect_models import PcMusicianActionProof
            from towr.domain.pc_musician_equipment_models import plan_musician_equipment
            from towr.rules.battlefield_musician_resolution import complete_battlefield_musician_action
            music=committed_musician_intent(state)
            if music is not None and music.choice.music_pickup:
                request=build_pc_musician_recover(state)
                from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
                result=expected_pc_standard_recover(request)
                equipment=plan_musician_equipment(state,actor,music.choice.music_item_id,pickup=True)
                if equipment is None:
                    raise ValueError('committed music pickup lost its actual dropped instrument')
                consume(PcMusicianRecoverProof(result,equipment))
            elif music is not None:
                request=build_pc_musician_action(state,item_id=music.choice.music_item_id)
                if actor in scenario.pc_activation_order:
                    test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.LEADERSHIP,
                        request.leadership_test,rng,decisions)
                    result=complete_battlefield_musician_action(replace(request,leadership_test=effective),test)
                    consume(PcMusicianActionProof(result,decline,glorious))
                else:
                    test=resolve_test(request.leadership_test,rng,decisions=decisions)
                    consume(PcMusicianActionProof(complete_battlefield_musician_action(request,test)))
            elif pc_is_casting_action(state):
                request = build_pc_casting_request(state)
                if actor in scenario.pc_activation_order:
                    test,decline,glorious,_ = _resolve_pc_test(state,actor,Skill.WILLPOWER,
                        guarded_casting_test(request.casting_request),rng,decisions)
                else:
                    test=resolve_test(guarded_casting_test(request.casting_request),rng,decisions=decisions)
                    decline=glorious=None
                from towr.domain.pc_countercasting_models import complete_pc_casting_test
                consume(complete_pc_casting_test(state,test,decline,glorious))
            elif selected_bound_weapon_instance(state) is not None:
                from towr.domain.pc_bound_object_models import build_pc_bound_weapon_destruction,complete_pc_bound_weapon_destruction
                request=build_pc_bound_weapon_destruction(state)
                test=decline=glorious=None
                if request.test is not None:
                    if actor in scenario.pc_activation_order:
                        test,decline,glorious,_=_resolve_pc_test(state,actor,Skill.BRAWN,request.test,rng,decisions)
                    else:test=resolve_test(request.test,rng,decisions=decisions)
                consume(complete_pc_bound_weapon_destruction(state,test,decline,glorious))
            elif is_ongoing_dispel_action(state):
                from towr.domain.pc_ongoing_spell_models import (selected_ongoing_dispel,build_ongoing_dispel_test,
                    complete_ongoing_dispel_test)
                from towr.domain.magic_willpower_models import guarded_magic_willpower_test
                instance_id=selected_ongoing_dispel(state)
                request=build_ongoing_dispel_test(state,instance_id)
                guarded=guarded_magic_willpower_test(request)
                if actor in scenario.pc_activation_order:
                    test,decline,glorious,_=_resolve_pc_test(state,actor,Skill.WILLPOWER,guarded,rng,decisions)
                else:
                    test=resolve_test(guarded,rng,decisions=decisions)
                    decline=glorious=None
                consume(complete_ongoing_dispel_test(state,instance_id,test,decline,glorious))
            elif pc_melee_selected_action(state) is CombatActionKind.AIM:
                from towr.domain.talent_careful_aim_models import careful_aim_application
                if actor in scenario.npc_activation_order:
                    request=build_npc_aim(state)
                    result=execute_aim_action(request,rng,decisions=decisions)
                    consume(PcNpcAimProof(request,result,careful_aim=careful_aim_application(state,result)))
                else:
                    request = build_pc_aim(state)
                    from towr.rules.aim_resolution import _complete_aim_action_after_test
                    test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.AWARENESS,
                        request.awareness_test,rng,decisions)
                    result=_complete_aim_action_after_test(replace(request,awareness_test=effective),test)
                    consume(PcAimProof(request,result,decline,glorious=glorious,
                        careful_aim=careful_aim_application(state,result)))
            elif pc_melee_selected_action(state) is CombatActionKind.IMPROVISE:
                if actor in scenario.npc_activation_order:
                    request = build_pc_npc_ranged_reload(state)
                    test = resolve_test(request.dexterity_test,rng,decisions=decisions)
                    consume(PcNpcRangedReloadProof(request,_complete_reload_action_after_test(request,test)))
                else:
                    request = build_pc_ranged_reload(state)
                    test,decline,glorious,effective = _resolve_pc_test(state,actor,Skill.DEXTERITY,
                        request.dexterity_test,rng,decisions)
                    result = _complete_reload_action_after_test(replace(request,dexterity_test=effective),test)
                    consume(PcRangedReloadProof(request,result,decline,glorious))
            elif pc_melee_selected_action(state) is CombatActionKind.RECOVER:
                from towr.domain.pc_magic_weapon_models import pc_hammer_retrieval_selected
                if pc_hammer_retrieval_selected(state):
                    from towr.domain.pc_hammer_recover_models import build_pc_hammer_retrieval,complete_pc_hammer_retrieval
                    from towr.rules.recover_resolution import _complete_hammer_retrieval_after_test
                    request=build_pc_hammer_retrieval(state)
                    if actor in scenario.pc_activation_order:
                        test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.BRAWN,
                            request.choice.test,rng,decisions)
                    else:
                        effective=request.choice.test
                        test=resolve_test(effective,rng,decisions=decisions)
                        decline=glorious=None
                    actual=replace(request,choice=replace(request.choice,test=effective))
                    result=_expected_recover_execution(actual,_complete_hammer_retrieval_after_test(actual.choice,test))
                    consume(complete_pc_hammer_retrieval(state,request,actual,result,decline,glorious))
                    continue
                from towr.domain.pc_scarab_recover_models import selected_scarab_healing,build_scarab_healing
                if selected_scarab_healing(state) is not None:
                    consume(build_scarab_healing(state))
                    continue
                from towr.domain.pc_extinguish_models import pc_extinguish_selected,build_pc_extinguish,PcExtinguishProof
                if pc_extinguish_selected(state):
                    request=build_pc_extinguish(state)
                    effective=request.choice.test
                    decline=glorious=None
                    if actor in scenario.pc_activation_order:
                        test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.ATHLETICS,
                            request.choice.test,rng,decisions)
                    else:
                        test=resolve_test(effective,rng,decisions=decisions)
                    choice=replace(request.choice,test=effective)
                    result=_expected_recover_execution(replace(request,choice=choice),
                        _complete_condition_removal_after_test(choice,test))
                    consume(PcExtinguishProof(request,result,decline,glorious))
                    continue
                recovery=pc_melee_net_recovery(state)
                weapon_recovery=pc_melee_briarroot_weapon_recovery(state)
                briarroot=pc_melee_briarroot_recovery(state)
                if briarroot is not None:
                    request=build_briarroot_release(state,briarroot.id)
                    decline=glorious=None
                    effective=request.choice.test
                    if actor in scenario.pc_activation_order:
                        test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.BRAWN,
                            request.choice.test,rng,decisions)
                    else:
                        test=resolve_test(effective,rng,decisions=decisions)
                    choice=replace(request.choice,test=effective)
                    result=_expected_recover_execution(replace(request,choice=choice),
                        _complete_condition_removal_after_test(choice,test))
                    bindings=tuple(item for item in state.briarroot_bindings if item.id!=briarroot.id)
                    consume(PcBriarrootReleaseProof(request,result,briarroot.id,
                        state.briarroot_bindings,bindings if result.resolution.removed else state.briarroot_bindings,
                        decline,glorious))
                    continue
                if (actor in scenario.npc_activation_order and weapon_recovery is not None
                        and can_pickup_briarroot_weapon(state,actor,weapon_recovery.weapon_id)):
                    request=build_briarroot_weapon_pickup(state,actor,weapon_recovery.weapon_id)
                    actual=execute_recover_action(request,rng)
                    consume(complete_briarroot_weapon_pickup(state,request,actual,weapon_recovery.weapon_id))
                    continue
                shield_pickup=build_npc_shield_pickup(state)
                if shield_pickup is not None:
                    consume(complete_npc_shield_pickup(state,shield_pickup,execute_recover_action(shield_pickup,rng)))
                    continue
                elif recovery is not None and not recovery.requires_approach:
                    item=weighted_net_item(state,recovery.item_id)
                    if recovery.kind is PcNetRecoverKind.RELEASE:
                        request=build_weighted_net_release(state,recovery.target_id,recovery.item_id)
                        decline=glorious=None
                        effective=request.choice.test
                        if actor in scenario.pc_activation_order:
                            test,decline,glorious,effective=_resolve_pc_test(state,actor,Skill.BRAWN,
                                request.choice.test,rng,decisions)
                        else:
                            test=resolve_test(effective,rng,decisions=decisions)
                        choice=replace(request.choice,test=effective)
                        result=_expected_recover_execution(replace(request,choice=choice),
                            _complete_condition_removal_after_test(choice,test))
                        after,battlefield=weighted_net_release_item(state,item.item_id,result)
                        consume(PcNetReleaseProof(request,result,item.item_id,item,after,
                            state.battlefield,battlefield,decline,glorious))
                    else:
                        request=build_weighted_net_pickup(state,recovery.item_id)
                        result=execute_recover_action(request,rng,decisions=decisions)
                        after,battlefield=weighted_net_pickup_item(state,item.item_id)
                        consume(PcNetPickupProof(request,result,item.item_id,item,after,
                            state.battlefield,battlefield))
                    continue
                if selected_pc_potion(state) is not None:
                    consume(build_pc_potion_recover(state))
                    continue
                if actor in scenario.npc_activation_order:
                    from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_recover_request,npc_champion_body,PcNpcChampionRecoverProof
                    if is_npc_champion(state,actor):
                        from towr.domain.pc_heavy_wound_models import critical_for_action
                        request=npc_champion_recover_request(state)
                        before=npc_champion_body(state,actor)
                        actual=execute_recover_action(request,rng)
                        injury=battlefield_recovered_injury(before.injury,actual)
                        injury=critical_for_action(replace(before,injury=injury),CombatActionKind.RECOVER,
                            removes_prone=before.injury.conditions.has(Condition.PRONE) and not injury.conditions.has(Condition.PRONE))
                        consume(PcNpcChampionRecoverProof(request,actual,before.injury,injury))
                        continue
                    from towr.domain.pc_magic_models import (npc_magic_recover_request,PcNpcMagicRecoverProof,
                        _npc_magic_recovered_injury)
                    magic_recover=npc_magic_recover_request(state)
                    if magic_recover is not None:
                        before=state.enemy(actor).state.injury
                        actual=execute_recover_action(magic_recover,rng)
                        consume(PcNpcMagicRecoverProof(magic_recover,actual,before,
                            _npc_magic_recovered_injury(before,actual)))
                        continue
                    if pc_battlefield_npc_recover_selected(state):
                        request = build_pc_battlefield_npc_recover(state)
                        before = state.enemy(actor).state.injury
                        actual = execute_recover_action(request,rng)
                        consume(PcBattlefieldRecoverProof(request,actual,before,
                            battlefield_recovered_injury(before,actual)))
                        continue
                    request = build_pc_npc_recover(state)
                    before = state.enemy(actor).state.injury
                    consume(PcNpcRecoverProof(request,execute_recover_action(request,rng),before,
                        flagellant_recovered_injury(before)))
                else:
                    request = build_pc_melee_recover(state)
                    actual=execute_recover_action(request,rng,decisions=decisions)
                    consume(PcRecoverProof(actual,
                        briarroot_weapon_pickup=complete_briarroot_pc_pickup(state,actual),
                        pc_shield_pickup=complete_pc_shield_pickup(state,actual)))
            elif pc_melee_selected_action(state) is CombatActionKind.HELP:
                from towr.domain.pc_allies_in_arms_models import build_allies_in_arms_application
                from towr.domain.pc_npc_help_models import pc_npc_help_beneficiary
                if actor in scenario.npc_activation_order and pc_npc_help_beneficiary(state) is not None:
                    request = build_pc_npc_help_action(state)
                    consume(PcNpcHelpProof(request,execute_automatic_help_action(request)))
                else:
                    if actor in scenario.npc_activation_order:
                        from towr.domain.pc_npc_normal_help_models import (
                            build_npc_normal_help_action,npc_normal_help_choice,npc_help_weapon_use,complete_npc_ranged_help,
                        )
                        request=build_npc_normal_help_action(state)
                        test=resolve_test(request.help_test,rng)
                        execution=_complete_help_action(request,test)
                        decline=glorious=None
                        weapon_use=npc_help_weapon_use(state,actor,request.help_skill)
                        item=npc_normal_help_choice(state).beneficiary_weapon_item_id
                        ranged_use=complete_npc_ranged_help(state,request,execution)
                    else:
                        request = build_pc_help_action(state)
                        test,decline,glorious,effective = _resolve_pc_test(state,actor,request.help_skill,
                            request.help_test,rng,decisions)
                        execution = _complete_help_action(replace(request,help_test=effective),test)
                        from towr.domain.pc_help_models import pc_help_beneficiary_weapon,pc_selected_help_policy,pc_help_weapon_use
                        from towr.domain.pc_ranged_models import complete_pc_ranged_help
                        weapon_use=pc_help_weapon_use(state)
                        item=pc_help_beneficiary_weapon(state,pc_selected_help_policy(state))
                        ranged_use=complete_pc_ranged_help(state,request,replace(request,help_test=effective),execution)
                    consume(PcHelpProof(request,execution,decline,glorious,weapon_use=weapon_use,
                        beneficiary_weapon_item_id=item,ranged_use=ranged_use,
                        allies_in_arms=build_allies_in_arms_application(state,execution)))
            else:
                blood_rage = expected_pc_npc_blood_rage(state)
                if blood_rage is not None:
                    consume(blood_rage)
                    continue
                net_draw = expected_pc_npc_net_draw(state)
                if net_draw is not None:
                    consume(net_draw)
                    continue
                from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
                weapon_intent = build_pc_attack_weapon_intent(state)
                request, protection_request = build_pc_melee_attack(state,weapon_intent=weapon_intent)
                from towr.domain.pc_mount_attack_models import pc_uses_mount_attack,build_pc_mounted_attack_intent
                mount_attack=(build_pc_mounted_attack_intent(state,actor,request.target_id)
                    if pc_uses_mount_attack(state,actor) else None)
                protection = prepare_protection(protection_request)
                _validate_attack_action_slot(request)
                pc_actor = (actor if actor in scenario.pc_activation_order else request.target_id
                    if request.target_id in scenario.pc_activation_order else None)
                pc_test = (None if pc_actor is None else request.kernel_request.attack.attacker_test
                    if actor == pc_actor else request.kernel_request.attack.defender_test)
                decline,glorious = None,None
                attack_request = request.kernel_request.attack
                if actor == pc_actor:
                    from towr.domain.pc_oath_models import attack_has_area_followups
                    attacker,decline,glorious,effective = _resolve_pc_test(state,pc_actor,
                        Skill.MELEE if mount_attack is not None else pc_attack_skill(state,pc_actor),
                        pc_test,rng,decisions,area_attack=attack_has_area_followups(attack_request))
                    defender = (None if attack_request.defender_test is None else
                        resolve_test(attack_request.defender_test,rng,decisions=decisions))
                    attack_request = replace(attack_request,attacker_test=effective)
                else:
                    npc_glorious_source = pc_bestigor_glorious_source(state, actor)
                    attacker = resolve_test(attack_request.attacker_test,rng,
                        decisions=RerollAllFailures() if (npc_glorious_source is not None
                            or pending_wild_attack(state) is not None) else decisions)
                    if pc_actor is None:
                        defender = (None if attack_request.defender_test is None else
                            resolve_test(attack_request.defender_test,rng,decisions=decisions))
                    elif pc_test is None:
                        defender = None
                    else:
                        skill = protection.source_request.selected_skill
                        defender,decline,glorious,effective = _resolve_pc_test(state,pc_actor,skill,
                            pc_test,rng,decisions)
                        attack_request = replace(attack_request,defender_test=effective)
                # Initial pools are rolled once, and PC Fate precedes its rerolls.
                attack = _resolve_attack_after_tests(attack_request,attacker,defender)
                effective_kernel = replace(request.kernel_request,attack=attack_request)
                from towr.domain.pc_give_ground_models import pc_attack_decisions
                resolution = _resolve_kernel_attack_after_test(effective_kernel,attack,rng,
                    decisions=pc_attack_decisions(state,request,decisions))
                execution = _complete_attack_action(replace(request,kernel_request=effective_kernel),resolution)
                ranged_shot = (complete_pc_ranged_shot(state,request,
                    replace(request,kernel_request=effective_kernel),execution)
                    if mount_attack is None and actor==pc_actor and pc_attack_skill(state,actor) is Skill.SHOOTING else None)
                npc_ranged_shot = (complete_pc_npc_ranged_shot(state,request,
                    replace(request,kernel_request=effective_kernel),execution)
                    if mount_attack is None and actor!=pc_actor and weapon_intent.attack_skill is Skill.SHOOTING else None)
                proof = PcAttackProof(request,protection,execution,decline,glorious,
                    pc_attack_help_applications(state,request.kernel_request.attack,mount_attack=mount_attack is not None,weapon_intent=weapon_intent),
                    pc_npc_attack_help_applications(state,request.kernel_request.attack),
                    npc_glorious_source=pc_bestigor_glorious_source(state, actor),ranged_shot=ranged_shot,
                    npc_ranged_shot=npc_ranged_shot,mount_attack=mount_attack,weapon_intent=weapon_intent)
                proof=replace(proof,weighted_net_landing=complete_weighted_net_throw(state,request,execution))
                from towr.domain.pc_throwing_inventory_models import prepare_throwing_inventory
                from towr.domain.pc_weapon_area_models import weapon_area_snapshot
                proof=replace(proof,throwing_inventory=prepare_throwing_inventory(state,request,execution,weapon_intent.attack_use),
                    weapon_area=weapon_area_snapshot(state,request,execution,weapon_intent.attack_use))
                from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
                proof=replace(proof,magic_weapon=prepare_magic_weapon_attack(state,request,execution,weapon_intent))
                from towr.domain.pc_armour_bane_models import build_armour_bane_application
                proof=replace(proof,armour_bane=build_armour_bane_application(state,request,execution,
                    weapon_intent.attack_use if mount_attack is None else None))
                consume(replace(proof,nearby_snapshot=pc_blunderbuss_snapshot(state,proof)))
            continue
        from towr.domain.pc_bash_attack_models import expected_bash_decision,pending_bash_decision,build_pc_bash_strike
        decision=expected_bash_decision(state)
        if decision is not None:
            consume(decision)
            continue
        if pending_bash_decision(state) is not None:
            from towr.domain.pc_npc_weapon_inventory import expected_npc_weapon_equip
            ready=(expected_npc_shield_drop(state) or expected_pc_shield_release(state)
                or expected_pc_weapon_swap(state) or expected_npc_weapon_equip(state))
            if ready is not None:
                consume(ready)
                continue
            wild=expected_wild_attack(state)
            if wild is not None:
                consume(wild)
                continue
            strike=build_pc_bash_strike(state)
            if strike is None:raise ValueError('committed Bash has no actual ready Melee strike')
            consume(_execute_immediate_strike(state,*strike,rng,decisions))
            continue
        demigryph_strike=build_pc_demigryph_strike(state)
        if demigryph_strike is not None:
            consume(_execute_demigryph_strike(state,*demigryph_strike,rng,decisions))
            continue
        net_draw = expected_pc_npc_net_draw(state)
        if net_draw is not None:
            consume(net_draw)
            continue
        second_action = build_pc_aim_second_action(state)
        if second_action is not None:
            consume(PcAimSecondActionProof(spend_fate_for_second_action(second_action)))
            continue
        from towr.domain.pc_duellist_models import build_pc_duellist_second_action
        from towr.domain.pc_rapid_reload_models import build_pc_rapid_reload_second_action
        extra_slot = (build_pc_npc_extra_attack_slot(state) or build_pc_duellist_second_action(state)
            or build_pc_rapid_reload_second_action(state))
        if extra_slot is not None:
            consume(reserve_combat_action_slot(extra_slot))
            continue
        finish_turn()
