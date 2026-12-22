"""Native Morr prefix: paid Prayers, shared mortality and actual combat sources.

This component owns real native history and clock changes. It deliberately
does not admit unfinished Faith to ordinary combat or a simulation result.
The implemented component does not open admission for unfinished Faith effects.
"""
from dataclasses import fields,replace

from towr.domain.pc_faith_models import fold_pc_faith_actors
from towr.domain.pc_miracle_models import PcMiracleProof,apply_pc_miracle
from towr.domain._pc_faith_admission import faith_admission_operation
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_initial_morr_prayer_models import PcInitialMorrPrayerResult
from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_summon_models import PcSummonBattleEndProof
from towr.domain.pc_miracle_end_models import PcMiracleBattleEndProof,apply_pc_miracle_battle_end
from towr.domain.pc_reinforcement_end_models import PcReinforcementBattleEndProof,apply_pc_reinforcement_battle_end
from towr.domain.pc_martyr_models import MARTYR_NATIVE_PROOFS,apply_pc_martyr_wound
from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
from towr.domain.pc_prayer_world_models import PcWorldObservationProof
from towr.domain.pc_object_prayer_models import PcDeceptionObservationProof
from towr.domain.pc_justice_models import PcJusticeDefeatProof
from towr.domain.pc_hoarfrost_models import PcHoarfrostReactionProof
from towr.domain.pc_hoarfrost_wild_models import PcHoarfrostWildInterruptionProof
from towr.domain.pc_sigmar_favour_models import PcSigmarRecoveryProof
from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck
from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,PcDrownedMinionDefeatProof
from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof,PcDeferredTearsProof
from towr.domain.pc_bitter_hand_models import PcBitterHandPreparationProof
from towr.domain.pc_morr_hand_models import PcMorrHandPreparationProof
from towr.domain.pc_faith_vigil_models import PcFaithVigilProof
from towr.domain.pc_beast_command_models import PcBeastDepartureCancelledProof,PcBeastDepartureIntentProof,PcBeastDepartureProof,PcBeastCommandCompletionProof,PcBeastBattleEndProof
from towr.domain.pc_beast_movement_models import PcBeastMovementProof
from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof
from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof
from towr.domain.pc_last_rites_models import PcLastRitesMinionAck,PcLastRitesProfileAck,PcCorpseObservationProof
from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
from towr.domain.pc_faith_combat_models import PcFaithCombatProof,faith_combat_proof_types,faith_combat_proof_id
from towr.domain.pc_water_hazard_models import WATER_HAZARD_PROOFS,PcWaterHazardProof,PcWaterHazardCompletionProof
from towr.domain.pc_ingestion_models import INGESTION_PROOFS,PcIngestionProof,project_pc_ingestion
from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
from towr.domain.pc_water_rescue_models import PcWaterRescueProof
from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
from towr.domain.pc_faith_battle_end_models import PcFaithBattleEndProof
from towr.domain.talent_catalog import TalentId
from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof,project_pc_feigned_flight
from towr.domain.pc_familiar_lifecycle_models import FAMILIAR_NATIVE_PROOFS,project_familiar_lifecycle,pending_familiar_return_owner


FAITH_NATIVE_PROOFS=(*INGESTION_PROOFS,PcFeignedFlightProof,*FAMILIAR_NATIVE_PROOFS,PcFaithBattleEndProof,*WATER_HAZARD_PROOFS,PcWaterRouteContinuationProof,PcWaterRescueProof,PcWaterManoeuvreCompletionProof,PcInitialMorrPrayerResult,PcMorrPrayerResult,PcPrayerEffectProof,PcRanaldLuckPreludeProof,PcWorldObservationProof,PcDeceptionObservationProof,PcDrownedProfileProof,PcDrownedMinionDefeatProof,PcLastRitesMinionAck,PcLastRitesProfileAck,PcFaithGmJudgementProof,
    PcFaithGmConsciousnessProof,PcMorrReleaseProof,PcFaithFreeMoveResult,PcFaithCombatProof,
    PcFaithHealingBoundaryProof,PcDeferredTearsProof,PcBitterHandPreparationProof,PcMorrHandPreparationProof,PcFaithVigilProof,PcBeastMovementProof,PcBeastDepartureCancelledProof,PcBeastDepartureIntentProof,PcBeastDepartureProof,PcBeastCommandCompletionProof,PcBeastBattleEndProof,PcJusticeDefeatProof,PcSigmarRecoveryProof,PcCorpseObservationProof,
    PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof,PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof,PcHoarfrostReactionProof,PcHoarfrostWildInterruptionProof,PcPortalMovementProof,PcPortalDismountMovementProof,
    PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalForcedMovementProof,PcPortalGiveGroundProfileAck,PcSummonBattleEndProof,PcMiracleBattleEndProof,PcReinforcementBattleEndProof,PcMiracleProof,*MARTYR_NATIVE_PROOFS)


def _validate_component_scope(source):
    # Native components share the current public acquisition scope; a
    # source label or a journal family never authorises an unconnected Talent.
    from towr.domain.talent_actor_models import (
        PC_EXECUTABLE_TALENTS,NPC_EXECUTABLE_TALENTS,_execution_scope,
    )
    for member in source.party:
        _execution_scope(member.talents,PC_EXECUTABLE_TALENTS,'Faith component PC')
    for row in source.npc_sources:
        _execution_scope(row.definition.talents,NPC_EXECUTABLE_TALENTS,'Faith component NPC')


def _proof_ids(proof):
    if type(proof) is PcFaithBattleEndProof:return (proof.id,)
    if type(proof) in (PcWaterRouteContinuationProof,PcWaterRescueProof,PcWaterManoeuvreCompletionProof):return (proof.id,)
    if type(proof) in INGESTION_PROOFS:return (proof.id,)
    if type(proof) is PcWaterHazardProof:return (proof.request.id,)
    if type(proof) is PcWaterHazardCompletionProof:return (proof.source_id+':water-ack',)
    if type(proof) is PcMiracleBattleEndProof:
        return (proof.id,*(proof.id+':life-end:'+target for target in proof.targets))
    if type(proof) is PcMiracleProof:
        return (proof.id,proof.payment.use_id,
            *(() if proof.turn_start is None else (proof.turn_start.request_id,)),
            *(() if proof.reservation is None else (proof.reservation.request_id,)),
            *(proof.id+':consciousness:'+row.spec.target_id for row in (*proof.recoveries,*proof.returns)
                if row.spec.body_function is not None))
    if type(proof) is PcPrayerEffectProof:
        action=proof.action
        return (proof.id,action.reservation.request_id,action.prayer.prayers[-1].instance_id,
            *(() if action.turn_start is None else (action.turn_start.request_id,)))
    if type(proof) is PcInitialMorrPrayerResult:
        return (proof.source_request.id,proof.turn_start.request_id,
            proof.reservation.request_id,proof.protection.contact.activation.instance_id,
            proof.protection.contact.initial.observation_id)
    if type(proof) is PcMorrPrayerResult:
        return (proof.id,proof.reservation.request_id,proof.contact.activation.instance_id,
            proof.contact.initial.observation_id,*( () if proof.turn_start is None else (proof.turn_start.request_id,)))
    return (proof.id,)


def _release_authority(values,proof):
    turn=values['round_state'].active_turn
    if turn is None or turn.actor_id!=proof.actor_id:
        raise ValueError('voluntary Morr release requires the actual owner turn')
    contact=next((contact for row in values['morr_protections'] for contact in row.current_contacts
        if contact.activation.instance_id==proof.instance_id),None)
    if contact is None or contact.activation.actor_id!=proof.actor_id:
        raise ValueError('Morr release requires its actual owned invocation')
    if contact.physically_broken:
        raise ValueError('Morr release cannot repeat an already broken contact')
    owner=next(row for row in values['faith_actors'] if row.actor_id==proof.actor_id)
    if owner.current_consciousness is None or not owner.current_consciousness.conscious:
        raise ValueError('voluntary Morr release requires explicit current consciousness')


def _initial_event_ids(source):
    context=None if source.battlefield is None else source.battlefield.faith_context
    return set() if context is None else {fact.id for fact in (*context.consciousness,*context.terminal_wounds,
        *context.terminal_restorations,*context.ailment_treatments,*context.miracle_offers,
        *(effect for offer in context.miracle_offers for effect in (*offer.recoveries,*offer.returns,*offer.reinforcements)))}


def _record_event_ids(proof,record,seen):
    if type(proof) in faith_combat_proof_types():
        if record is None or record.proof!=proof:
            raise ValueError('native Faith combat proof lost its actual preceding-frame source')
        identifier=faith_combat_proof_id(proof,record.source)
        if identifier in seen:raise ValueError('native Faith combat cannot reuse an event identity')
        seen.add(identifier)
    else:
        identifiers=_proof_ids(proof)
        if len(set(identifiers))!=len(identifiers) or seen.intersection(identifiers):
            raise ValueError('native Faith proof cannot alias another event or initial GM fact')
        seen.update(identifiers)


def _portal_movement_scope(state,proof):
    """Bare movement cannot bypass actual declared Portal geometry.

    Concrete phase owners commit their actual path prefixes and costs;
    an ordinary movement proof cannot stand in for those Portal receipts.
    """
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    from towr.domain.pc_portal_forced_movement_models import pc_portal_forced_movement_pending
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_companion_landing_models import PcCompanionLandingProof
    from towr.domain.pc_monster_landing_models import PcMonsterLandingProof
    from towr.domain.faith_portal_forced_models import PortalForcedPhase
    if pc_portal_forced_movement_pending(state) and type(proof) is not PcPortalForcedMovementProof:
        raise ValueError('the actual forced Portal route must finish before another transition')
    falls=tuple(row for row in state.history if type(row) is PcPortalForcedMovementProof
        and (row.phase is PortalForcedPhase.FALL or row.outcome is not None and row.outcome.hazard is not None))
    if falls and not state.pending and state.pending_wound is None:
        settled={row.request.forced_movement.id for row in state.history if type(row) is PcFallingProof
            and row.request.forced_movement is not None}
        if any(row.id not in settled for row in falls) and type(proof) is not PcFallingProof:
            raise ValueError('the actual forced movement must settle its Hazard before another transition')
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    if type(proof) in BATTLEFIELD_MANOEUVRE_PROOFS:
        from towr.domain.pc_portal_manoeuvre_models import pc_portal_manoeuvre_pending
        if pc_portal_manoeuvre_pending(state):
            raise ValueError('actual Portal Manoeuvre must use its ordered movement owner')
        return
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    if type(proof) is PcBattlefieldMoveProof:
        actor=proof.actor_id
        path=() if proof.movement_request is None else proof.movement_request.traversed_zone_ids
    elif type(proof) is PcFaithFreeMoveResult:
        actor=proof.request.actor_id;path=proof.request.traversed_zone_ids
    elif type(proof) is PcBrokenMoveProof:
        actor=proof.actor_id;path=proof.request.traversed_zone_ids
    elif type(proof) is PcBrokenRunProof:
        actor=proof.actor_id;path=(proof.request.destination_zone_id,)
    elif type(proof) is PcBitterGiveGroundProof:
        actor=proof.request.mover_id;path=(proof.request.destination_zone_id,)
    elif type(proof) is PcFallingProof and proof.request.forced_movement is None:
        if proof.request.pet is not None:return
        actor=proof.actor_id;path=(proof.request.battlefield.spatial.placement_for(actor).zone_id,)
    elif type(proof) in (PcCompanionLandingProof,PcMonsterLandingProof):
        actor=proof.actor_id;path=(proof.battlefield.spatial.placement_for(actor).zone_id,)
    else:return
    if pc_portal_touches_route(state,actor,path):
        raise ValueError('actual Portal geometry requires its ordered movement owner before a bare move')


def _water_action_scope(state,proof,record=None):
    """Mandatory actual water consequences precede another action or move."""
    if state.source.battlefield is None:return
    from towr.domain.pc_water_route_models import pending_pc_water_route
    if state.source.battlefield.water is None and pending_pc_water_route(state) is None:return
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return
    if type(proof) in (*WATER_HAZARD_PROOFS,PcWaterRouteContinuationProof,PcWaterRescueProof,PcWaterManoeuvreCompletionProof):return
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof,PcMeleeState
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    from towr.domain.pc_beast_movement_models import PcBeastMovementProof
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    voluntary=(pc_proof_executes_action(proof) or type(proof) in (CombatTurnStartResult,CombatActionSlotResult,
        CombatRoundAdvanceResult,PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBeastTurnEndProof,
        PcBattlefieldMoveProof,PcBeastMovementProof,PcPortalMovementProof,PcPortalManoeuvreProof,
        PcFaithFreeMoveResult,*BATTLEFIELD_MANOEUVRE_PROOFS))
    if not voluntary:return
    # These are actual before-frames retained by concrete native owners.
    # Predicate queries never manufacture a stand-in frame for cold replay.
    if record is not None:before=record.source
    elif type(proof) in (PcMorrPrayerResult,PcPrayerEffectProof):before=proof.source_request.source
    elif type(proof) is PcFaithFreeMoveResult:before=proof.request.source
    elif type(proof) is PcIngestionProof:before=proof.request.source
    elif type(proof) in FAITH_NATIVE_PROOFS:before=proof.source
    else:raise ValueError('ordinary water transition requires its actual complete before-frame binding')
    if type(before) is not PcMeleeState:raise TypeError('water phase ordering retains its exact native before-frame')
    _match_values(before,{item.name:getattr(state,item.name) for item in fields(PcMeleeState)})
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
    from towr.domain.pc_water_route_models import pending_pc_water_route
    from towr.domain.pc_water_manoeuvre_models import pending_pc_water_manoeuvre
    from towr.domain.pc_water_rescue_models import expected_pc_water_rescue
    if (expected_pc_water_rescue(before) is not None or water_hazard_completion(before) is not None
            or expected_pc_water_hazard(before) is not None or pending_pc_water_route(before) is not None
            or pending_pc_water_manoeuvre(before) is not None):
        raise ValueError('actual water Hazard and retained route must settle before another action, movement or turn')


def _apply_faith_event(source,values,proof,*,initial,physical_source,seen,record=None):
    """Apply one canonical event to values from replay or an admitted before.

    This private function returns data, never an unvalidated native frame.
    Public construction still verifies the complete resulting prefix.
    """
    if any(row.vanished for row in values.get('summons',())):
        raise ValueError('battle already ended with its actual summoned creature expiry')
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    from towr.domain.pc_morr_observation_models import _observe_morr_contacts
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    preceding_values=dict(values)
    from towr.domain.pc_glamourweave_models import validate_glamourweave_order
    validate_glamourweave_order(MorrPhysicalView(physical_source,preceding_values),proof)
    from towr.domain.pc_familiar_lifecycle_models import PcFamiliarReturnProof
    if type(proof) is PcFamiliarReturnProof:
        # PG75 return is immediate component placement, not another actor
        # action. Preserve every pending Hazard/terrain/medical obligation.
        endings=(PcFaithBattleEndProof,PcBeastBattleEndProof,PcMiracleBattleEndProof,
            PcReinforcementBattleEndProof,PcSummonBattleEndProof)
        if any(type(row) in endings for row in values['history']):
            raise ValueError('the accepted end of battle cannot grant a new Familiar transition')
        if record is not None:raise ValueError('Familiar return is its own actual source-bound event')
        _match_values(proof.source,values)
        _record_event_ids(proof,None,seen)
        values.update(project_familiar_lifecycle(proof.source,proof))
        values['history']=(*values['history'],proof)
        from towr.domain.pc_familiar_resilience_models import refresh_pc_familiar_resilience
        refresh_pc_familiar_resilience(proof.source,values)
        return proof.source
    if any(type(row) is PcFaithBattleEndProof for row in values['history']):
        from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
        from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
        if type(proof) not in (PcBeastBattleEndProof,PcMiracleBattleEndProof,PcReinforcementBattleEndProof,
                PcSummonBattleEndProof,PcCompanionDepartureProof,PcNpcDistractionExpiredProof):
            raise ValueError('the accepted end of battle cannot grant another action or divine intervention')
    if any(type(row) is PcBeastBattleEndProof for row in values['history']):
        from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
        from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
        if type(proof) not in (PcMiracleBattleEndProof,PcReinforcementBattleEndProof,
                PcSummonBattleEndProof,PcCompanionDepartureProof,PcNpcDistractionExpiredProof):
            raise ValueError('the accepted end of battle cannot grant another command or action')
    from towr.domain.pc_medical_models import pending_medical_work,MEDICAL_PROOFS
    if pending_medical_work(MorrPhysicalView(physical_source,preceding_values)) is not None and type(proof) not in MEDICAL_PROOFS:
        raise ValueError('actual medical treatment, surgeon Recall or surgery risk must finish before Faith continuation')
    from towr.domain.pc_oath_models import validate_oath_proof_access,expected_oath_negation_ack,PcOathNegationAckProof
    oath_before=MorrPhysicalView(physical_source,preceding_values)
    from towr.domain.pc_luckstone_models import validate_luckstone_step
    validate_luckstone_step(oath_before,proof)
    validate_oath_proof_access(oath_before,proof)
    acknowledgement=expected_oath_negation_ack(oath_before)
    from towr.domain.pc_martyr_models import PcMartyrNegationAck
    martyr_ack=False
    if acknowledgement is not None and type(proof) is PcMartyrNegationAck:
        # This separate ACK also authenticates the real transfer/recipient.
        # It is not replaced by a bare acknowledgement of the same queue head.
        _match_values(proof.source,values)
        martyr_ack=replace(proof)==proof
    from towr.domain.pc_aim_models import PcAimConsumptionProof
    from towr.domain.pc_npc_aim_models import PcNpcAimConsumptionProof
    if (acknowledgement is not None and type(proof) not in (PcAimConsumptionProof,PcNpcAimConsumptionProof)
            and proof!=acknowledgement and not martyr_ack):
        raise ValueError('actual Wound resource consumption must settle before Faith continuation')
    from towr.domain.pc_miracle_end_models import pc_miracle_battle_outcome
    from towr.domain.pc_reinforcement_end_models import pc_reinforcement_battle_outcome
    preceding=MorrPhysicalView(physical_source,preceding_values)
    reinforcement_ended=pc_reinforcement_battle_outcome(preceding) is not None
    if pc_miracle_battle_outcome(preceding) is not None or reinforcement_ended:
        from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
        from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
        allowed=(PcSummonBattleEndProof,PcCompanionDepartureProof,PcNpcDistractionExpiredProof)
        if not reinforcement_ended:allowed=(*allowed,PcReinforcementBattleEndProof)
        if type(proof) not in allowed:
            raise ValueError('the completed final battle cannot grant another action or divine intervention')
    from towr.domain.pc_magic_minion_models import expected_magic_minion_ack
    expected_magic_ack=expected_magic_minion_ack(MorrPhysicalView(physical_source,preceding_values))
    if expected_magic_ack is not None and proof!=expected_magic_ack:
        raise ValueError('actual Magic Minion equipment acknowledgement must precede another transition')
    familiar_return=pending_familiar_return_owner(MorrPhysicalView(physical_source,preceding_values))
    from towr.domain.pc_familiar_lifecycle_models import PcFamiliarReturnProof
    if familiar_return is not None and (type(proof) is not PcFamiliarReturnProof or proof.owner_id!=familiar_return):
        raise ValueError('the actual Familiar beyond Long must return before ordinary continuation')
    _water_action_scope(MorrPhysicalView(physical_source,preceding_values),proof,record)
    _portal_movement_scope(MorrPhysicalView(physical_source,preceding_values),proof)
    from towr.domain.pc_hoarfrost_models import validate_pc_hoarfrost_choices
    validate_pc_hoarfrost_choices(MorrPhysicalView(physical_source,preceding_values),proof)
    from towr.domain.pc_hoarfrost_models import pending_pc_hoarfrost
    if type(proof) is not PcHoarfrostReactionProof and pending_pc_hoarfrost(MorrPhysicalView(physical_source,preceding_values)) is not None:
        raise ValueError('the actual new owned Staggered requires its immediate Hoarfrost target Test')
    from towr.domain.pc_hoarfrost_wild_models import pc_hoarfrost_wild_interruption_pending
    if (type(proof) is not PcHoarfrostWildInterruptionProof
            and pc_hoarfrost_wild_interruption_pending(MorrPhysicalView(physical_source,preceding_values))):
        raise ValueError('actual self-inflicted Hoarfrost Broken must interrupt the unperformed Wild commitment')
    from towr.domain.turn_models import CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult
    from towr.domain.pc_melee_result_models import PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.pc_feigned_flight_models import validate_feigned_flight_order
    validate_feigned_flight_order(MorrPhysicalView(physical_source,preceding_values),proof)
    from towr.domain.pc_justice_models import pc_justice_pending_effect
    ordinary=(CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult,
        PcTurnEndProof,PcIncapacitatedTurnEndProof,PcPrayerEffectProof,PcMorrPrayerResult,
        PcWorldObservationProof,PcDeceptionObservationProof,PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMiracleProof)
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    if type(proof) in (PcMiracleProof,PcPrayerEffectProof,PcMorrPrayerResult):
        from towr.domain.pc_bilocation_combat import active_bilocation_channel
        acting=(proof.actor_id if type(proof) is PcMiracleProof else
            proof.action.source_request.actor_id if type(proof) is PcPrayerEffectProof else proof.source_request.actor_id)
        view = MorrPhysicalView(physical_source,preceding_values)
        channel = active_bilocation_channel(view)
        if channel is not None and channel.focus.turn_actor_id == acting:
            raise ValueError('Bilocation channel cannot perform the wizard’s ordinary divine action')
        if not returned_body_allows_actions(view,acting):
            raise ValueError('the actual restored body prohibits this voluntary divine intervention')
    if type(proof) in ordinary and pc_justice_pending_effect(MorrPhysicalView(physical_source,preceding_values)) is not None:
        raise ValueError('the accepted Sword of Justice Wound consequence must precede ordinary continuation')
    from towr.domain.pc_terrain_models import expected_pc_terrain_traversal,PcTerrainTraversalProof
    terrain=expected_pc_terrain_traversal(MorrPhysicalView(physical_source,preceding_values))
    if terrain is not None and type(proof) is not PcTerrainTraversalProof:
        raise ValueError('the actual Difficult Terrain crossing must resolve before another transition')
    index=len(values['history'])
    from towr.domain.pc_prayer_healing_lifecycle_models import pc_deferred_tears_due
    due=pc_deferred_tears_due(MorrPhysicalView(physical_source,preceding_values))
    if due and (type(proof) is not PcDeferredTearsProof
            or proof.healing.attempt.source.activation.instance_id!=due[0].source.activation.instance_id):
        raise ValueError('complete the actual due Tears healing before another native transition')
    from towr.domain.pc_bitter_stagger_models import pc_pending_bitter_stagger
    transferred=pc_pending_bitter_stagger(MorrPhysicalView(physical_source,preceding_values))
    if transferred is not None and (type(proof) is not PcBitterStaggerProof or proof.effect_id!=transferred.id):
        raise ValueError('complete the actual Bitter Staggered application before another native transition')
    from towr.domain.pc_hazard_stagger_models import pending_pc_hazard_stagger,pending_pc_hazard_conditions
    hazard_view=MorrPhysicalView(physical_source,preceding_values)
    hazard=pending_pc_hazard_stagger(hazard_view)
    if hazard is not None and (type(proof) is not PcHazardStaggerProof or proof.hazard_id!=hazard[0].request.id):
        raise ValueError('complete the actual Hazard Stagger price before another native transition')
    tail=pending_pc_hazard_conditions(hazard_view)
    from towr.domain.pc_interceptor_models import PcInterceptorOpenProof,new_interceptor_trigger
    intercept_open=(type(proof) is PcInterceptorOpenProof
        and proof.trigger==new_interceptor_trigger(hazard_view))
    if tail is not None and not intercept_open and (type(proof) is not PcHazardConditionsProof or proof.stagger_id!=tail.id):
        raise ValueError('complete the actual Hazard remaining Conditions before another native transition')
    if index==0 and type(proof) is not PcRanaldLuckPreludeProof:
        from towr.domain.pc_ranald_luck_models import scenario_ranald_luck_results
        if scenario_ranald_luck_results(source):
            raise ValueError('the actual Ranald session-start game must settle before combat or a new observation')
    if type(proof) not in (*FAITH_NATIVE_PROOFS,*faith_combat_proof_types()):
        raise ValueError('the closed Faith prefix cannot absorb unimplemented physical combat proofs')
    if type(proof) is PcFaithCombatProof:
        raise TypeError('native history retains original combat proofs, not before-frame bindings')
    _record_event_ids(proof,record,seen)
    if type(proof) in faith_combat_proof_types():
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_morr_combat_models import validate_morr_combat_scope,project_morr_combat_updates
        if record.after_step_count!=index:
            raise ValueError('native Faith combat proof lost its actual preceding-frame source')
        _match_values(record.source,values)
        validate_pc_melee_source_types(record.proof,proof)
        validate_morr_combat_scope(record.source,proof)
        from towr.domain.pc_oath_models import (
            PcLadyPrayerProof,project_pc_oath_step_updates,project_oath_aftermath_updates,
        )
        from towr.domain.pc_vow_models import VOW_NATIVE_PROOFS
        if type(proof) in (PcLadyPrayerProof,PcOathNegationAckProof,*VOW_NATIVE_PROOFS):
            updates=project_pc_oath_step_updates(record.source,proof)
        else:
            updates=_project_pc_step_updates(record.source,proof)
        updates=project_morr_combat_updates(record.source,proof,updates)
        if type(proof) not in (PcLadyPrayerProof,PcOathNegationAckProof,*VOW_NATIVE_PROOFS):
            updates.update(project_oath_aftermath_updates(record.source,MorrPhysicalView(record.source,updates),proof))
        history=(*values['history'],proof)
        values.update(updates)
        from towr.domain.pc_morr_combat_models import settle_morr_contacts
        settle_morr_contacts(record.source,proof,values)
        values['faith_combat_steps']=(*values['faith_combat_steps'],record)
        physical_source=record.source
    else:
        from towr.domain.pc_petty_hazard_models import validate_petty_hazard_order
        validate_petty_hazard_order(preceding,proof)
        if record is not None:
            raise ValueError('native Faith combat binding cannot replace a GM or Prayer event')
        if replace(proof)!=proof:
            raise ValueError('native Faith proof differs from its complete canonical source')
        history=(*values['history'],proof)
        if type(proof) is PcFeignedFlightProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            values.update(project_pc_feigned_flight(physical_source,proof))
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in FAMILIAR_NATIVE_PROOFS:
            _match_values(proof.source,values)
            physical_source=proof.source
            values.update(project_familiar_lifecycle(physical_source,proof))
        elif type(proof) is PcRanaldLuckPreludeProof:
            _match_values(proof.source,values)
            from towr.domain.pc_ranald_luck_models import apply_pc_ranald_prelude
            apply_pc_ranald_prelude(proof.source,proof,values)
            physical_source=proof.source
        elif type(proof) is PcMiracleProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            apply_pc_miracle(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in INGESTION_PROOFS:
            actual_source=proof.request.source if type(proof) is PcIngestionProof else proof.source
            _match_values(actual_source,values)
            physical_source=actual_source
            from towr.domain.pc_morr_combat_models import project_morr_combat_updates,settle_morr_contacts
            changes=project_pc_ingestion(physical_source,proof)
            values.update(project_morr_combat_updates(physical_source,proof,changes))
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in WATER_HAZARD_PROOFS:
            actual_source=proof.request.source if type(proof) is PcWaterHazardProof else proof.source
            _match_values(actual_source,values)
            physical_source=actual_source
            from towr.domain.pc_water_hazard_models import project_pc_water_hazard
            from towr.domain.pc_morr_combat_models import project_morr_combat_updates,settle_morr_contacts
            changes=project_pc_water_hazard(physical_source,proof)
            values.update(project_morr_combat_updates(physical_source,proof,changes))
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcFaithBattleEndProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcWaterManoeuvreCompletionProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_water_manoeuvre_models import apply_pc_water_manoeuvre
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            apply_pc_water_manoeuvre(physical_source,proof,values)
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcWaterRescueProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_water_rescue_models import apply_pc_water_rescue
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            apply_pc_water_rescue(physical_source,proof,values)
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcWaterRouteContinuationProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_water_route_models import apply_pc_water_continuation
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            apply_pc_water_continuation(physical_source,proof,values)
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcFaithVigilProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_faith_vigil_models import apply_pc_faith_vigil
            apply_pc_faith_vigil(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in (PcBeastMovementProof,PcBeastDepartureCancelledProof,PcBeastDepartureIntentProof,PcBeastDepartureProof,PcBeastCommandCompletionProof,PcBeastBattleEndProof):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_beast_command_models import project_pc_beast_step
            from towr.domain.pc_morr_combat_models import project_morr_combat_updates,settle_morr_contacts
            changes=project_pc_beast_step(physical_source,proof)
            values.update(project_morr_combat_updates(physical_source,proof,changes))
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in MARTYR_NATIVE_PROOFS:
            _match_values(proof.source,values)
            physical_source=proof.source
            apply_pc_martyr_wound(physical_source,proof,values)
            from towr.domain.faith_morr_martyr_models import apply_pc_martyr_profile_mortality
            apply_pc_martyr_profile_mortality(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcMiracleBattleEndProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            apply_pc_miracle_battle_end(physical_source,proof,values)
        elif type(proof) is PcReinforcementBattleEndProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            apply_pc_reinforcement_battle_end(physical_source,proof,values)
        elif type(proof) is PcSummonBattleEndProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_summon_models import apply_pc_summon_battle_end
            apply_pc_summon_battle_end(physical_source,proof,values)
        elif type(proof) is PcPortalMovementProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_portal_prayer_models import apply_pc_portal_movement
            apply_pc_portal_movement(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in (PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalForcedMovementProof):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_portal_prayer_models import apply_pc_portal_phase
            apply_pc_portal_phase(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcPortalGiveGroundProfileAck:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_portal_give_ground_models import apply_pc_portal_give_ground_profile_ack
            apply_pc_portal_give_ground_profile_ack(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcPortalDismountMovementProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_portal_dismount_models import apply_pc_portal_dismount
            apply_pc_portal_dismount(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcHoarfrostReactionProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_hoarfrost_models import apply_pc_hoarfrost_reaction
            apply_pc_hoarfrost_reaction(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcHoarfrostWildInterruptionProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_hoarfrost_wild_models import apply_pc_hoarfrost_wild_interruption
            apply_pc_hoarfrost_wild_interruption(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcJusticeDefeatProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_justice_models import apply_pc_justice_defeat
            apply_pc_justice_defeat(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcCorpseObservationProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_last_rites_models import validate_pc_corpse_observation
            validate_pc_corpse_observation(physical_source,proof)
        elif type(proof) is PcDeceptionObservationProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_object_prayer_models import validate_pc_deception_observation
            validate_pc_deception_observation(physical_source,proof)
        elif type(proof) in (PcFaithHealingBoundaryProof,PcDeferredTearsProof):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_prayer_healing_lifecycle_models import apply_pc_healing_lifecycle
            apply_pc_healing_lifecycle(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in (PcBitterHandPreparationProof,PcMorrHandPreparationProof):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_bitter_hand_models import apply_pc_bitter_hands
            from towr.domain.pc_morr_hand_models import apply_pc_morr_hands
            apply=(apply_pc_bitter_hands if type(proof) is PcBitterHandPreparationProof else apply_pc_morr_hands)
            apply(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in (PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_hazard_stagger_models import (
                apply_pc_hazard_stagger,apply_pc_hazard_profile_ack,apply_pc_hazard_conditions,
            )
            {PcHazardStaggerProof:apply_pc_hazard_stagger,PcHazardProfileAck:apply_pc_hazard_profile_ack,
                PcHazardConditionsProof:apply_pc_hazard_conditions}[type(proof)](physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in (PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_bitter_stagger_models import (
                apply_pc_bitter_stagger,apply_pc_bitter_profile_ack,apply_pc_bitter_give_ground,
            )
            apply={PcBitterStaggerProof:apply_pc_bitter_stagger,PcBitterProfileAck:apply_pc_bitter_profile_ack,
                PcBitterGiveGroundProof:apply_pc_bitter_give_ground}[type(proof)]
            apply(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcWorldObservationProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            if values['pending_wound'] is not None or values['pending']:
                raise ValueError('resolve actual Wound/Fate consequences before a world observation')
            from towr.domain.pc_prayer_world_models import apply_pc_world_observation
            apply_pc_world_observation(physical_source,proof,values)
        elif type(proof) in (PcDrownedProfileProof,PcDrownedMinionDefeatProof):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_drowned_prayer_models import validate_pc_drowned_ack,apply_pc_drowned_ack
            validate_pc_drowned_ack(physical_source,proof)
            apply_pc_drowned_ack(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) in (PcLastRitesMinionAck,PcLastRitesProfileAck):
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_last_rites_models import apply_pc_last_rites_ack
            apply_pc_last_rites_ack(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcSigmarRecoveryProof:
            _match_values(proof.source,values)
            physical_source=proof.source
            from towr.domain.pc_sigmar_favour_models import apply_pc_sigmar_recovery
            apply_pc_sigmar_recovery(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        elif type(proof) is PcInitialMorrPrayerResult:
            if index!=0 or proof.source_request.source!=initial:
                raise ValueError('paid initial Prayer cannot be replayed or rebased at a later prefix')
            validate_pc_melee_source_types(proof.source_request.source,initial)
            values['round_state']=proof.prayer.round_state
            values['morr_protections']=(proof.protection,)
            actor=proof.source_request.actor_id
            values['party']=tuple(replace(row,injury=proof.actor_injury) if row.actor_id==actor else row
                for row in values['party'])
            values['enemies']=tuple(replace(row,state=replace(row.state,injury=proof.actor_injury))
                if row.state.actor_id==actor else row for row in values['enemies'])
        elif type(proof) in (PcMorrPrayerResult,PcPrayerEffectProof):
            _match_values(proof.source_request.source,values)
            physical_source=proof.source_request.source
            if type(proof) is PcMorrPrayerResult:
                _apply_paid_prayer(physical_source,proof,values)
            else:
                from towr.domain.pc_prayer_projection import apply_pc_prayer_effect
                apply_pc_prayer_effect(physical_source,proof,values)
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
        else:
            if proof.after_step_count!=index:
                raise ValueError('native Faith proof lost its exact actual history prefix')
            if values['pending_wound'] is not None or values['pending']:
                raise ValueError('resolve the actual Wound/Fate and mandatory consequences before a new GM/contact event')
            if type(proof) is PcFaithFreeMoveResult:
                _match_values(proof.request.source,values)
                physical_source=proof.request.source
                from towr.domain.pc_ingestion_models import validate_pc_ingestion_order
                validate_pc_ingestion_order(physical_source,proof)
                values['battlefield']=proof.battlefield
            if type(proof) is PcMorrReleaseProof:_release_authority(values,proof)
            if type(proof) is PcFaithGmConsciousnessProof:
                _apply_consciousness(physical_source,proof,values)
            actors=fold_pc_faith_actors(source,history)
            values['faith_actors']=actors
            from towr.domain.pc_morr_combat_models import settle_morr_contacts
            settle_morr_contacts(physical_source,proof,values)
    from towr.domain.pc_familiar_wound_models import apply_familiar_wound_receipts
    if type(proof) not in FAMILIAR_NATIVE_PROOFS:
        apply_familiar_wound_receipts(physical_source,proof,values)
    values['history']=history
    if values['oaths']:
        from towr.domain.pc_oath_history_models import fold_native_oaths
        values['oaths']=fold_native_oaths(source,history)
    from towr.domain.pc_prayer_condition_models import refresh_pc_prayer_conditions
    refresh_pc_prayer_conditions(MorrPhysicalView(physical_source,preceding_values),proof,values)
    from towr.domain.pc_ailment_prayer_models import refresh_pc_ailment_conditions
    refresh_pc_ailment_conditions(MorrPhysicalView(physical_source,preceding_values),proof,values)
    from towr.domain.pc_ongoing_lifetime_models import refresh_petty_spell_conditions
    refresh_petty_spell_conditions(MorrPhysicalView(physical_source,preceding_values),values)
    _refresh_prayer_resilience(source,physical_source,values)
    from towr.domain.pc_familiar_resilience_models import refresh_pc_familiar_resilience
    refresh_pc_familiar_resilience(MorrPhysicalView(physical_source,preceding_values),values)
    from towr.domain.pc_summon_models import refresh_pc_summon_positions
    refresh_pc_summon_positions(values)
    from towr.domain.pc_gullet_models import project_gullet_positions
    project_gullet_positions(MorrPhysicalView(physical_source,preceding_values),proof,values)
    from towr.domain.pc_water_movement_models import refresh_dry_water_positions
    values['battlefield']=refresh_dry_water_positions(values['battlefield'])
    from towr.domain.pc_trained_pet_models import refresh_pet_positions
    refresh_pet_positions(MorrPhysicalView(physical_source,preceding_values),proof,values)
    from towr.domain.pc_reinforcement_models import refresh_pc_reinforcement_positions
    refresh_pc_reinforcement_positions(values)
    from towr.domain.pc_unsteady_models import unsteady_falls_after
    before_view = MorrPhysicalView(physical_source,preceding_values)
    after_view = MorrPhysicalView(physical_source,values)
    values['unsteady_falls'] = unsteady_falls_after(before_view,after_view)
    from towr.domain.pc_wyvern_stench_models import wyvern_stench_entries_after
    values['wyvern_stench_entries'] = wyvern_stench_entries_after(before_view,after_view)
    from towr.domain.pc_monster_regeneration_models import regeneration_after
    values['regeneration'] = regeneration_after(before_view,after_view,proof)
    from towr.domain.pc_monster_landing_models import monster_flight_losses_after
    values['monster_flight_losses'] = monster_flight_losses_after(before_view,after_view)
    from towr.domain.pc_necropolis_curse_models import necropolis_curses_after
    values['necropolis_curses'] = necropolis_curses_after(before_view,after_view,proof)
    return physical_source


def _refresh_prayer_resilience(source,before,values):
    from towr.domain.faith_catalog import PrayerId
    from towr.domain.pc_prayer_effect_models import PcOngoingPrayerEffect
    if not any(type(row) is PcPrayerEffectProof and type(row.effect) is PcOngoingPrayerEffect
            and row.effect.source.activation.prayer_id is PrayerId.SHIELD_OF_MYRMIDIA for row in values['history']):return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view=MorrPhysicalView(before,values)
    values['enemies']=tuple(replace(row,state=replace(row.state,
        current_resilience=npc_current_resilience(view,row.state.actor_id))) for row in values['enemies'])
    values['companions']=tuple(replace(row,snapshot=replace(row.snapshot,state=replace(row.snapshot.state,
        current_resilience=npc_current_resilience(view,row.snapshot.state.actor_id))))
        for row in values.get('companions',before.companions))
    values['summons']=tuple(row if row.vanished else replace(row,snapshot=replace(row.snapshot,state=replace(row.snapshot.state,
        current_resilience=npc_current_resilience(view,row.source.actor_id))))
        for row in values.get('summons',before.summons))
    values['reinforcements']=tuple(row if row.departed else replace(row,snapshot=replace(row.snapshot,state=replace(row.snapshot.state,
        current_resilience=npc_current_resilience(view,row.source.actor_id))))
        for row in values.get('reinforcements',before.reinforcements))


def _apply_consciousness(before,proof,values):
    from towr.domain.faith_morr_consciousness_models import MorrConsciousnessChange
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView,put_morr_body
    from towr.domain.condition_models import Condition
    actor=proof.fact.actor_id
    owner=next(row for row in values['faith_actors'] if row.actor_id==actor)
    previous=owner.current_consciousness
    if previous is None:raise ValueError('consciousness change needs its actual preceding GM fact')
    protections=list(values['morr_protections'])
    ledger=next((row for row in protections if row.target_id==actor),None)
    injury=pc_actor_injury(MorrPhysicalView(before,values),actor)
    if ledger is not None and ledger.dead:
        raise ValueError('GM consciousness cannot resurrect a confirmed dead body')
    from towr.domain.injury_models import ProfileInjuryState
    if ledger is None and type(injury) is ProfileInjuryState and injury.defeated:
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        if _confirmed_death_source(values['history'],actor) is not None:
            raise ValueError('GM consciousness cannot resurrect a confirmed dead Profile')
    # Preserve the pre-existing cause. Later false observations retain the
    # same baseline, rather than treating their own flag as an independent one.
    independent=(ledger.consciousness_independent_conditions if ledger is not None
        and ledger.consciousness_fact is not None else frozenset())
    from towr.domain.injury_models import CharacterInjuryState,WoundConditionEffect
    wound_cause=(type(injury) is CharacterInjuryState and any(type(effect) is WoundConditionEffect
        and effect.condition is Condition.DEFENCELESS for effect in injury.active_wound_effects))
    terminal=() if ledger is None else ledger.terminal_wounds
    terminal_cause=any(not wound.current_facts.conscious for wound in terminal)
    if (previous.conscious and injury.conditions.has(Condition.DEFENCELESS)
            and not wound_cause and not terminal_cause):
        independent=frozenset((Condition.DEFENCELESS,))
    elif ledger is None and pc_actor_injury(before,actor).conditions.has(Condition.DEFENCELESS):
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        initial=prepare_pc_melee_state(before.source)
        if pc_actor_injury(initial,actor).conditions.has(Condition.DEFENCELESS):
            independent=frozenset((Condition.DEFENCELESS,))
    receipt=MorrConsciousnessChange(proof,previous,injury,terminal,independent)
    if ledger is not None:
        index=protections.index(ledger)
        protections[index]=append_morr_mortality(ledger,receipt)
        values['morr_protections']=tuple(protections)
    put_morr_body(before,values,actor,injury=receipt.state,terminal_body=terminal)


def _apply_paid_prayer(before,proof,values):
    from towr.domain.faith_morr_death_models import MorrMortalityLedger,append_morr_mortality
    from towr.domain.faith_morr_protection_models import MorrProtectionGrant
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView,morr_character_body,put_morr_body
    from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
    from towr.domain.weapon_inventory_models import WeaponGrip
    actor=proof.source_request.actor_id;target=proof.source_request.target_id
    protections=list(values['morr_protections'])
    for index,ledger in enumerate(protections):
        if ledger.target_id!=actor:continue
        if type(ledger.state) is CharacterInjuryState:
            receipt=MorrBodyUse(proof.id+':body-use',actor,ledger.state,MorrBodyUseKind.PRAYER,
                (WeaponGrip.LEFT,WeaponGrip.RIGHT),morr_character_body(before,actor).body_facts)
            ledger=append_morr_mortality(ledger,receipt)
            if ledger.state!=proof.actor_injury:
                raise ValueError('paid Prayer body price differs from the actual protected actor')
            protections[index]=ledger
    put_morr_body(before,values,actor,injury=proof.actor_injury,
        terminal_body=next((row.terminal_wounds for row in protections if row.target_id==actor),()))
    if actor in before.source.pc_activation_order:
        values['party']=tuple(replace(row,fate=proof.actor_fate) if row.actor_id==actor else row for row in values['party'])
    view=MorrPhysicalView(before,values)
    existing=next((row for row in protections if row.target_id==target),None)
    if existing is not None:
        index=protections.index(existing)
        protections[index]=append_morr_mortality(existing,MorrProtectionGrant(proof.prayer,proof.contact,existing.state))
    else:
        injury=pc_actor_injury(view,target)
        context=before.source.battlefield.faith_context
        terminal=() if context is None else tuple(row for row in context.terminal_wounds if row.target_id==target)
        decision=None
        from towr.domain.pc_miracle_life_models import current_morr_return,MorrReturnedLifeSource
        returned=(MorrReturnedLifeSource(before,target,proof) if current_morr_return(before.history,target) is not None else None)
        if type(injury) is ProfileInjuryState and injury.defeated and returned is None:
            decision=_actual_profile_disposition(before,target)
        protections.append(MorrMortalityLedger(target,before.source.id,injury,proof.prayer,proof.contact,
            initial_profile_decision=decision,terminal_wound_facts=terminal,initial_returned_life=returned))
    values['morr_protections']=tuple(protections)
    values['round_state']=proof.prayer.round_state


def _actual_profile_disposition(state,target):
    from towr.domain.faith_morr_hazard_models import hazard_profile_outcome_at,HazardNpcDefeatSource
    from towr.domain.pc_melee_result_models import PcProfileWoundProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    from towr.domain.pc_npc_distraction_models import _confirmed_death_source
    from towr.domain.pc_riposte_models import PcRiposteProfileAck
    from towr.domain.faith_prayer_test_models import _same
    if _confirmed_death_source(state.history,target) is not None:
        raise ValueError('Morr cannot resurrect a confirmed dead Profile through an older nonlethal disposition')
    from towr.domain.pc_miracle_life_models import current_life_start
    for index in range(len(state.history)-1,current_life_start(state.history,target)-1,-1):
        proof=state.history[index]
        if type(proof) is PcRiposteProfileAck and proof.target_id == target and proof.decision is not None:
            return proof.decision
        if hazard_profile_outcome_at(state.history,index,target) is not None:
            return HazardNpcDefeatSource(state,index,target)
        if type(proof) is PcCleavingProfileProof and proof.target_id==target and proof.decision is not None:
            cleaving_wave_receipt(state.history[:index],proof)
            return proof.decision
        if type(proof) is PcBitterProfileAck and proof.target_id==target:
            from towr.domain.faith_morr_bitter_models import BitterNpcDefeatSource
            if not _same(proof.source.history,state.history[:index]):
                raise ValueError('Morr initial Bitter defeat lost its actual accepted prior history')
            return BitterNpcDefeatSource(proof)
        if type(proof) is PcDrownedProfileProof and proof.target_id==target and proof.decision is not None:
            if not _same(proof.source.history,state.history[:index]):
                raise ValueError('Morr initial Drowned defeat lost its actual accepted prior history')
            return proof.decision
        if (type(proof) is PcLastRitesProfileAck and proof.target_id==target
                and proof.decision is not None):
            from towr.domain.pc_last_rites_models import pc_last_rites_profile_receipt
            pc_last_rites_profile_receipt(state.history[:index],proof)
            return proof.decision
        if type(proof) is PcProfileWoundProof and proof.decision is not None and proof.decision.target_id==target:
            return proof.decision
    raise ValueError('living defeated Profile needs its actual accepted nonlethal disposition')


def _prefix_values(source,history,combat_steps=()):
    from towr.domain.pc_melee_result_models import PcMeleeState,prepare_pc_melee_state
    if (type(history) is not tuple
            or any(type(proof) not in (*FAITH_NATIVE_PROOFS,*faith_combat_proof_types()) for proof in history)):
        raise ValueError('the closed Faith prefix cannot absorb unimplemented physical combat proofs')
    if any(type(proof) is PcFaithCombatProof for proof in history):
        raise TypeError('native history retains original combat proofs, not before-frame bindings')
    if type(combat_steps) is not tuple or any(type(row) is not PcFaithCombatProof for row in combat_steps):
        raise TypeError('native Faith combat requires its exact immutable before-source bank')
    indices=tuple(row.after_step_count for row in combat_steps)
    if indices!=tuple(sorted(set(indices))) or any(index>=len(history) for index in indices):
        raise ValueError('native Faith combat sources cannot repeat, rewind or detach from history')
    bound=dict(zip(indices,combat_steps))
    _validate_component_scope(source)
    initial=prepare_pc_melee_state(source)
    physical_source=initial
    values={item.name:getattr(initial,item.name) for item in fields(PcMeleeState)}
    seen=_initial_event_ids(source)
    for index,proof in enumerate(history):
        physical_source=_apply_faith_event(source,values,proof,initial=initial,
            physical_source=physical_source,seen=seen,record=bound.get(index))
    return values


def _match_values(state,expected):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    for name,value in expected.items():
        actual=getattr(state,name)
        if actual!=value:
            raise ValueError('native Faith '+name+' differs from its actual closed history prefix')
        validate_pc_melee_source_types(actual,value)


def validate_native_faith_journal(state):
    if type(state.faith_combat_steps) is not tuple:
        raise TypeError('native Faith combat sources retain their exact immutable tuple')
    if type(state.morr_protections) is not tuple:
        raise TypeError('native Morr protections retain an exact immutable tuple')
    if (not state.morr_protections and not state.faith_combat_steps
            and not (state.history and state.familiars)
            # Feigned Flight also has an ordinary, source-bound owner. Its
            # presence alone does not turn earlier ordinary actions into Faith.
            and not any(type(proof) in FAITH_NATIVE_PROOFS and type(proof) not in (PcFeignedFlightProof,*INGESTION_PROOFS,PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof,PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck)
                for proof in state.history)):
        return
    _match_values(state,_prefix_values(state.source,state.history,state.faith_combat_steps))


@faith_admission_operation
def project_pc_faith_step(state,proof):
    from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
    if type(state) is not PcMeleeState or type(proof) not in FAITH_NATIVE_PROOFS:
        raise TypeError('native Faith requires its exact state and closed proof family')
    validate_pc_melee_state_source(state)
    _validate_component_scope(state.source)
    from towr.domain.pc_ranald_luck_models import expected_pc_ranald_prelude
    if type(proof) is not PcRanaldLuckPreludeProof and expected_pc_ranald_prelude(state) is not None:
        raise ValueError('the actual Ranald session-start game must settle before combat or a new observation')
    # Old source admission above already verified the full prefix. Collect
    # only its event identities; do not project its history a second time.
    seen=_initial_event_ids(state.source)
    bound={row.after_step_count:row for row in state.faith_combat_steps}
    for index,old_proof in enumerate(state.history):
        _record_event_ids(old_proof,bound.get(index),seen)
    values={item.name:getattr(state,item.name) for item in fields(PcMeleeState)}
    if type(proof) is PcFaithCombatProof:
        if proof.source!=state:raise ValueError('native Faith combat changed its actual preceding frame')
        _apply_faith_event(state.source,values,proof.proof,initial=state,
            physical_source=state,seen=seen,record=proof)
    else:
        _apply_faith_event(state.source,values,proof,initial=state,physical_source=state,seen=seen)
    # Keep the ordinary constructor's complete new-prefix audit. The pure
    # operation shares fully admitted immutable ancestors only within this
    # call; no trusted flag or unvalidated native construction is involved.
    return replace(state,**values)
