"""Finite actual Faith Test witnesses for the shared Oath resource owner."""


def faith_oath_tests(proof):
    """Return actor/request/result triples, or None for an ordinary proof.

    Only concrete executed Tests are visited. Saved Portal opposition from
    a departed caster is a new roll of a frozen profile, without an Oath use.
    No before-frame graph or descriptive future source is traversed.
    """
    from towr.domain.pc_group_retreat_models import PcGroupRetreatProof,PcRetreatCoverProof
    from towr.domain.pc_vehicle_models import PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleDepartureProof,PcVehicleFireProof
    if type(proof) in (PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof):return proof.tests
    if type(proof) in (PcVehicleDepartureProof,PcVehicleFireProof):return ()
    from towr.domain.pc_vehicle_traction_models import (PcVehicleTractionControlProof,PcVehicleTractionRecoveryProof,
        PcVehicleTractionExposureProof,PcVehicleTractionStaggerProof)
    if type(proof) is PcVehicleTractionControlProof:return proof.tests
    if type(proof) in (PcVehicleTractionRecoveryProof,PcVehicleTractionExposureProof,PcVehicleTractionStaggerProof):return ()
    if type(proof) is PcGroupRetreatProof:return proof.tests
    if type(proof) is PcRetreatCoverProof:return ()
    from towr.domain.pc_silver_horn_models import PcSilverHornActionProof,PcSilverHornTerrainProof
    if type(proof) in (PcSilverHornActionProof,PcSilverHornTerrainProof):
        row=proof.fate.result
        return ((row.source.actor_id,row.source.test,row.test),)
    from towr.domain.pc_perception_models import PcPerceptionProof,perception_test_participants
    from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance
    if type(proof) in (PcApparitionDiscovery,PcApparitionReassurance):
        from towr.domain.pc_faith_ordinary_mortality import ordinary_magic_test
        actor,request,result,glorious = ordinary_magic_test(proof)
        return ((actor,request if glorious is None else glorious.test,result),)
    if type(proof) is PcPerceptionProof:return perception_test_participants(proof)
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof
    from towr.domain.pc_persuade_models import PcPersuadeProof
    if type(proof) in (PcShortSizeHidingProof,PcThievingBlighterTheftProof,PcPrebattlePeopleProof,PcPersuadeProof):return proof.tests
    from towr.domain.pc_charging_bull_models import PcChargingBullProof
    if type(proof) is PcChargingBullProof:return proof.tests
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_effect_tests
    from towr.domain.pc_hoarfrost_models import PcHoarfrostReactionProof
    if type(proof) is PcPrayerEffectProof:
        return tuple((row.source.actor_id,row.source.test,row.test)
            for row in pc_prayer_effect_tests(proof.effect))
    if type(proof) is PcHoarfrostReactionProof:
        row=proof.test_fate.result
        return ((row.source.actor_id,row.source.test,row.test),)
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof
    from towr.domain.pc_ingestion_models import PcIngestionProof
    if type(proof) in (PcWaterHazardProof,PcIngestionProof):
        if proof.test is None:return ()
        request=proof.request.avoidance_test if proof.glorious is None else proof.glorious.test
        return ((proof.actor_id,request,proof.test),)
    from towr.domain.pc_portal_prayer_models import (
        pc_portal_movement_proof_types,PcPortalMovementProof,
    )
    from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
    if type(proof) not in pc_portal_movement_proof_types():return None
    segments=((proof.result,) if type(proof) in (PcPortalMovementProof,PcPortalDismountMovementProof)
        else proof.segments)
    from towr.domain.faith_undead_prayer_models import PortalCasterStatus
    result=[]
    for segment in segments:
        frozen={cross.caster_test.source.test.id for cross in segment.crossings
            if cross.request.caster_presence.status is not PortalCasterStatus.PRESENT and cross.caster_test is not None}
        for receipt in segment.ordered_test_fates:
            row=receipt.result
            if row.source.test.id not in frozen:
                result.append((row.source.actor_id,row.source.test,row.test))
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    if type(proof) is PcPortalManoeuvreProof:
        for receipt in proof.athletics_fates:
            request=receipt.base if receipt.glorious is None else receipt.glorious.test
            result.append((proof.actor_id,request,receipt.result))
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    if type(proof) is PcWaterManoeuvreCompletionProof and proof.athletics is not None:
        receipt=proof.athletics
        request=receipt.base if receipt.glorious is None else receipt.glorious.test
        result.insert(0,(proof.actor_id,request,receipt.result))
    return tuple(result)


def faith_oath_wounds(proof):
    """Concrete primary Wounds inside these Faith effects, without source walk."""
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof
    if type(proof) is PcRetreatCoverProof:
        wound=None if proof.blood is None else proof.blood.character_wound
        return () if wound is None else (wound,)
    impact=None
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof
    from towr.domain.pc_ingestion_models import PcIngestionProof
    if type(proof) in (PcWaterHazardProof,PcIngestionProof):impact=proof.result
    if type(proof) is PcPrayerEffectProof and type(proof.effect) is PcDrownedPrayerEffect:
        impact=proof.effect.impact
    elif type(proof) is PcPortalGiveGroundProof:impact=proof.fallback_result
    if impact is None:return ()
    from towr.domain.injury_models import CharacterWoundResult,ProfileWoundResult
    return tuple(value for value in (impact.character_wound,impact.profile_wound)
        if type(value) in (CharacterWoundResult,ProfileWoundResult))
