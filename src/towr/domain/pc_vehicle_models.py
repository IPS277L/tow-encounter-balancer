"""Native combat vehicle entry points. Physical sources, driving and damage have separate owners."""

from towr.domain.pc_vehicle_source_models import (
    VEHICLE_RULE_ID,VEHICLE_FAULT_RULE_ID,VEHICLE_RAM_RULE_ID,VEHICLE_FALL_RULE_ID,
    CombatVehicleKind,CombatVehicleProfile,VehicleDriveMode,VehicleFaultKind,VehicleTractionAnimal,
    PcCombatVehicleSource,PcVehicleDrive,PcVehicleAttack,PcVehicleLuggageFact,PcCombatVehicleState,
    vehicle_profile,vehicle_fault_kind,validate_combat_vehicle_scene,vehicle_state,actor_combat_vehicle,
    vehicle_blocks_ordinary_move,vehicle_passenger_blocks_ranged,vehicle_passenger_cover,_sources,
)
from towr.domain.pc_vehicle_drive_models import (
    PcVehicleDriveProof,selected_vehicle_drive,execute_vehicle_free_move as _execute_vehicle_drive_free,current_vehicle_charge,current_vehicle_ram,
    build_vehicle_ram_intent,prepare_vehicle_ram_kernel,_drive_declaration,_drive_test,_execute_drive,_complete_drive,
)
from towr.domain.pc_vehicle_boarding_models import (
    PcVehicleBoarding,PcVehicleDouse,VehicleBoardingMode,PcVehicleBoardingProof,PcVehicleDouseProof,
    selected_vehicle_boarding,selected_vehicle_douse,complete_vehicle_boarding,complete_vehicle_douse,
)
from towr.domain.pc_vehicle_traction_models import (PcVehicleAnimalAttack,PcVehicleTractionLoss,PcVehicleSkittish,
    PcVehicleTractionRecovery,selected_vehicle_animal_attack,PcVehicleTractionExposureProof,PcVehicleTractionStaggerProof,
    expected_vehicle_traction_exposure,pending_vehicle_traction_stagger,PcVehicleTractionRecoveryProof,
    selected_vehicle_traction_recovery,complete_vehicle_traction_recovery,vehicle_traction_recovery_test,
    PcVehicleTractionControlProof,selected_vehicle_traction_control,complete_vehicle_traction_control,
    execute_vehicle_traction_control)
from towr.domain.pc_vehicle_damage_models import (
    PcVehicleAttackProof,PcVehicleDepartureProof,PcVehicleFireProof,PcVehicleFaultProof,
    selected_vehicle_attack,expected_vehicle_hazard,vehicle_hazard_disposition,expected_vehicle_consequence,
    execute_vehicle_consequence,_vehicle_attack_test,_complete_vehicle_attack,_pending_fault,_dismounted_vehicle,
    _expected_fire,_fault_roll,
)

VEHICLE_PROOFS=(PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleDepartureProof,PcVehicleFireProof,
    PcVehicleBoardingProof,PcVehicleDouseProof,PcVehicleTractionExposureProof,PcVehicleTractionStaggerProof,
    PcVehicleTractionRecoveryProof,PcVehicleTractionControlProof)


def execute_vehicle_free_move(state,rng,decisions):
    leaving=selected_vehicle_boarding(state,leaving=True)
    if leaving is not None:return complete_vehicle_boarding(state,leaving)[0]
    turn=state.round_state.active_turn
    if turn is not None and not turn.action_slots:
        selected=selected_vehicle_traction_control(state)
        if selected is not None and selected[1].mode is VehicleDriveMode.FREE:
            return execute_vehicle_traction_control(state,rng,decisions)
    return _execute_vehicle_drive_free(state,rng,decisions)


def vehicle_turn_declaration(state):
    from towr.domain.turn_models import CombatActionDeclaration,CombatActionKind
    if selected_vehicle_boarding(state) is not None or selected_vehicle_douse(state) is not None or selected_vehicle_traction_recovery(state) is not None:
        return CombatActionDeclaration(CombatActionKind.RECOVER)
    drive=selected_vehicle_drive(state)
    if drive is not None:return _drive_declaration(drive[0])
    if selected_vehicle_animal_attack(state) is not None:return CombatActionDeclaration(CombatActionKind.ATTACK)
    if selected_vehicle_attack(state) is not None:return CombatActionDeclaration(CombatActionKind.ATTACK)
    return None



def execute_vehicle_reserved(state,rng,decisions):
    boarding=selected_vehicle_boarding(state,paid=True)
    if boarding is not None:return complete_vehicle_boarding(state,boarding)[0]
    dousing=selected_vehicle_douse(state,paid=True)
    if dousing is not None:return complete_vehicle_douse(state,dousing)[0]
    recovery=selected_vehicle_traction_recovery(state,paid=True)
    if recovery is not None:
        from towr.rules.test_resolution import resolve_test
        test=vehicle_traction_recovery_test(recovery)
        return complete_vehicle_traction_recovery(state,recovery,None if test is None else resolve_test(test,rng,decisions=decisions))[0]
    drive=selected_vehicle_drive(state,paid=True)
    if drive is not None:
        control=execute_vehicle_traction_control(state,rng,decisions)
        return control if control is not None else _execute_drive(state,drive,rng,decisions)
    selected=selected_vehicle_attack(state,paid=True)
    if selected is None:return None
    test=_vehicle_attack_test(state,selected)
    actor=selected[0].attacker_id;use=selected[2]
    decline=glorious=None
    if actor in state.source.pc_activation_order:
        from towr.rules.pc_test_resolution import resolve_pc_test
        result,decline,glorious,_=resolve_pc_test(state,actor,use.skill,test,rng,decisions,allow_honour=False)
    else:
        from towr.rules.test_resolution import resolve_test
        result=resolve_test(test,rng,decisions=decisions)
    return _complete_vehicle_attack(state,selected,test,result,decline,glorious)[0]



def project_vehicle_step(state,proof):
    from towr.domain._pc_projection_common import _same
    if type(proof) is PcVehicleDriveProof:
        selected=selected_vehicle_drive(state,free=proof.drive.mode is VehicleDriveMode.FREE,paid=proof.drive.mode is not VehicleDriveMode.FREE)
        if selected is None:raise ValueError('vehicle drive no longer has actual route and unused movement')
        if selected_vehicle_traction_control(state) is not None:raise ValueError('settle actual frightened traction before driving')
        canonical,updates=_complete_drive(state,selected,_drive_test(state,selected),proof.result,proof.decline,proof.glorious,
            portal=proof.portal)
    elif type(proof) is PcVehicleAttackProof:
        selected=selected_vehicle_attack(state,paid=True)
        if selected is None:raise ValueError('vehicle attack requires actual physical target and action')
        canonical,updates=_complete_vehicle_attack(state,selected,_vehicle_attack_test(state,selected),proof.result,proof.decline,proof.glorious)
    elif type(proof) is PcVehicleFaultProof:
        source=_pending_fault(state)
        if source is None:raise ValueError('vehicle Fault requires its actual new damage')
        passenger_die=None
        if proof.fallen_actor_id is not None:
            from towr.domain.pc_actor_models import pc_active_actor_ids
            occupants=tuple(actor for actor in source.before.occupant_ids if actor in pc_active_actor_ids(state))
            passenger_die=occupants.index(proof.fallen_actor_id)+1
        canonical,updates=_fault_roll(state,source,proof.die,passenger_die,retained=proof)
    elif type(proof) is PcVehicleDepartureProof:
        canonical=_dismounted_vehicle(state);updates={'battlefield':proof.battlefield_after}
    elif type(proof) is PcVehicleFireProof:
        canonical=_expected_fire(state);updates={'battlefield':proof.battlefield_after}
    elif type(proof) is PcVehicleBoardingProof:
        leaving=proof.offer.mode is VehicleBoardingMode.LEAVE
        selected=selected_vehicle_boarding(state,leaving=leaving,paid=not leaving)
        if selected is None:raise ValueError('vehicle boarding requires its actual opportunity and action budget')
        canonical,updates=complete_vehicle_boarding(state,selected)
    elif type(proof) is PcVehicleDouseProof:
        selected=selected_vehicle_douse(state,paid=True)
        if selected is None:raise ValueError('vehicle dousing requires actual fire, water and Recover')
        canonical,updates=complete_vehicle_douse(state,selected)
    elif type(proof) is PcVehicleTractionExposureProof:
        from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
        canonical=expected_vehicle_traction_exposure(state,build_pc_attack_weapon_intent(state));updates={}
    elif type(proof) is PcVehicleTractionStaggerProof:
        canonical=pending_vehicle_traction_stagger(state)
        updates={'pending':state.pending[1:],'pending_actor_id':state.pending_actor_id if state.pending[1:] else None}
    elif type(proof) is PcVehicleTractionRecoveryProof:
        selected=selected_vehicle_traction_recovery(state,paid=True)
        if selected is None:raise ValueError('traction recovery requires actual animal Condition and Recover')
        canonical,updates=complete_vehicle_traction_recovery(state,selected,proof.result)
    elif type(proof) is PcVehicleTractionControlProof:
        selected=selected_vehicle_traction_control(state)
        if selected is None:raise ValueError('traction control requires its actual declared frightened team and drive')
        canonical,updates=complete_vehicle_traction_control(state,selected,proof.result,proof.decline,proof.glorious)
    else:raise TypeError('vehicle proof changed its exact native type')
    _same(proof,canonical,'vehicle changed the actual scene source, state, Test, physical resources or receipt')
    return updates



def validate_vehicle_order(state,proof):
    if not _sources(state):return
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    pending=pending_vehicle_traction_stagger(state)
    if pending is not None and type(proof) is not PcVehicleTractionStaggerProof:
        raise ValueError('traction animal miss requires its actual Staggered without driver consequence')
    if state.history:
        from towr.domain.pc_melee_result_models import pc_melee_proof_event,PcAttackProof
        last=pc_melee_proof_event(state.history[-1])
        if type(last) is PcVehicleTractionExposureProof and (type(proof) is not PcAttackProof or proof.weapon_intent!=last.intent):
            raise ValueError('traction exposure must be followed by its actual committed Attack')
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult,PcTurnEndProof,PcIncapacitatedTurnEndProof) or pc_proof_executes_action(proof):
        if expected_vehicle_consequence(state) is not None or expected_vehicle_hazard(state) is not None:
            raise ValueError('settle actual vehicle consequences before another ordinary action or turn')
        if type(proof) is CombatActionSlotResult and selected_vehicle_drive(state,free=True) is not None:
            raise ValueError('declared legal free drive must precede paid ordinary action')
        if type(proof) is CombatActionSlotResult and selected_vehicle_boarding(state,leaving=True) is not None:
            raise ValueError('declared legal vehicle departure must precede paid ordinary action')
