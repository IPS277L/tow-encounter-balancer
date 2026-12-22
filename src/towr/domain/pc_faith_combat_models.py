"""Bind concrete ordinary combat evidence to its actual Faith before frame.

The original K1 proofs remain in native history, so existing consumers keep
their real sources. This separate bank proves the preceding frame without
inventing an after frame or stripping Faith from the actor description.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrderProof
    from towr.domain.pc_spatial_illusion_models import PcCrystalColumnCrossing, PcShimmeringBeastProof
    from towr.domain.pc_social_illusion_models import PcSocialIllusionInspectionProof
    from towr.domain.pc_changeling_models import ChangelingObservationProof,ChangelingTransformationProof,ChangelingBlockedProof
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof,PcGroupRetreatProof
    from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof
    from towr.domain.pc_persuade_models import PcPersuadeProof
    from towr.domain.pc_vehicle_models import PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleDepartureProof,PcVehicleFireProof
    from towr.domain.pc_vehicle_boarding_models import PcVehicleBoardingProof,PcVehicleDouseProof
    from towr.domain.pc_vehicle_traction_models import PcVehicleTractionExposureProof,PcVehicleTractionStaggerProof,PcVehicleTractionRecoveryProof,PcVehicleTractionControlProof
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance, PcInitialApparitionAppearance
    from towr.domain.pc_pit_of_despair_models import PcInitialPitBurial
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing
    from towr.domain.pc_seance_models import PcInitialVoiceLoss
    from towr.domain.pc_initial_material_models import PcInitialCombustion, PcInitialRustDestruction, PcInitialSmash
    from towr.domain.pc_hatred_models import PcHatredProof
    from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
    from towr.domain.pc_riposte_models import PcRiposteProof, PcRiposteProfileAck
    from towr.domain.pc_faith_ordinary_models import FaithOrdinaryProof
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
    from towr.domain.pc_medical_models import (PcMedicalTreatmentProof,PcMedicalTreatmentApplicationProof,
        PcMedicalSuppressionProof,PcMedicalSurgeryProof,PcMedicalRiskProof)
    from towr.domain.pc_medical_tactics import PcMedicalIntentProof
    from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof,PcMedicalToolRecoverProof
    from towr.domain.pc_musician_tactics import PcMusicianIntentProof
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof,PcMusicianSignalProof
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
    from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,PcGrimoireRecoverProof
    FaithGrimoireProof=PcGrimoireEquipmentProof|PcGrimoireRecoverProof
    FaithMedicalProof=(PcMedicalTreatmentProof|PcMedicalTreatmentApplicationProof|PcMedicalSuppressionProof
        |PcMedicalSurgeryProof|PcMedicalRiskProof|PcMedicalIntentProof|PcMedicalEquipmentProof|PcMedicalToolRecoverProof)
    FaithMusicProof=(PcMusicianIntentProof|PcMusicianEquipmentProof|PcMusicianActionProof
        |PcMusicianSignalProof|PcMusicianRecoverProof)
    from towr.domain.pc_oath_models import PcLadyPrayerProof,PcOathNegationAckProof
    from towr.domain.pc_vow_models import PcQuestingRecoveryProof,PcGrailNearMissProof
    from towr.domain.pc_hold_line_models import PcHoldLineIntentProof,PcHoldLineProof
    from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
    from towr.domain.pc_scrutiny_models import PcScrutinyProof
    from towr.domain.pc_distraction_models import PcDistractEnded, PcDistractProof, PcDistractRecovery
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_whistleblower_models import PcWhistleblowerSignalProof, PcWhistleblowerArrivalProof
    from towr.domain.pc_battle_howl_models import PcBattleHowlProof,PcBattleHowlEchoProof
    from towr.domain.pc_waaagh_models import PcWaaaghProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanSignalProof,PcCunningPlanRetreatProof
    from towr.domain.pc_gullet_models import PcGulletCaptureProof,PcGulletReleaseProof
    from towr.domain.pc_innate_priest_models import PcInnateSigmarProof,PcInnateBeaconProof
    from towr.domain.pc_vampire_models import PcVampireFeedingProof
    from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof
    from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalProof
    from towr.domain.pc_taal_priest_models import PcInnateTanglefootProof
    from towr.domain.pc_giant_models import PcGiantRollProof,PcGiantJumpProof,PcGiantUnavailableProof,PcGiantThrowProof,PcGiantLandingProof
    from towr.domain.pc_perception_models import PcPerceptionProof
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_pit_of_despair_models import PcPitRelease
    from towr.domain.pc_social_identity_models import PcQuickChangeProof
    from towr.domain.pc_steer_clear_models import PcSteerClearProof
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd, PcSpectralMountProof
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof,PcBattlefieldRunProof,PcBattlefieldCarefulProof
    from towr.domain.pc_magic_weapon_models import PcScarabChargeProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof,PcBattlefieldRecoverProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof, PcBrokenRunProof, PcBrokenBlockedProof
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_melee_result_models import (
        PcMeleeState,PcAttackProof,PcHelpProof,PcAttackerStaggerProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof,PcHandDropProof,
        PcEnduranceProof,PcWoundChoiceProof,PcBodyConsequenceProof,
    )
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponDropProof
    from towr.domain.pc_weighted_net_models import PcNetReleaseProof
    from towr.domain.pc_briarroot_models import PcBriarrootProof,PcBriarrootReleaseProof
    from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof,PcWeaponAreaConditionProof,PcWeaponAreaEndProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof,PcNpcShieldRecoverProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_mount_models import PcDismountProof
    from towr.domain.pc_mount_retention_models import PcMountRetentionProof
    from towr.domain.pc_smash_models import PcSmashOpposition
    from towr.domain.pc_pit_of_despair_models import PcPitDeadline
    from towr.domain.pc_countercasting_models import PcCastingTestProof,PcCastingCommitProof,PcCountercastingProof,PcCountercastingMiscastProof
    from towr.domain.pc_magic_models import PcCastingProof,PcMagicInterruptionProof,PcMiscastRollProof,PcMagicEffectProof,PcMagicCleanupProof,PcNpcMagicRecoverProof
    from towr.domain.pc_generated_talents import PcWildAttackProof
    from towr.domain.pc_immediate_attack_models import PcBashDecisionProof,PcImmediateStrikeProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingStartProof,PcCleavingTargetProof,PcCleavingProfileProof,PcCleavingMinionDefeatProof,PcCleavingEndProof


def pc_uses_faith_journal(state):
    """Acquired effects and phased movement require the native journal."""
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    grimoire=any(member.wizard is not None and (member.wizard.grimoire is not None or member.wizard.arcane_items.book_of_ashur is not None) for member in state.source.party)
    grimoire=grimoire or any(row.definition.generated_components is not None
        and row.definition.generated_components.wizard is not None
        and (row.definition.generated_components.wizard.grimoire is not None
            or row.definition.generated_components.wizard.arcane_items.book_of_ashur is not None) for row in state.source.npc_sources)
    from towr.domain.talent_catalog import TalentId
    from towr.domain.test_models import Skill
    stand_and_shoot = state.source.battlefield is not None and (
        any(row.pc.ranged is not None and row.pc.awareness is not None
            and any(talent.id is TalentId.STAND_AND_SHOOT for talent in row.talents)
            for row in state.source.party)
        or any(any(talent.id is TalentId.STAND_AND_SHOOT for talent in row.definition.talents)
            and any(attack.skill is Skill.SHOOTING for attack in row.definition.attacks)
            for row in state.source.npc_sources))
    # A caster may gain an effect that lasts until a confirmed Downtime.
    # Keep the source-bound prefix from the start when a calendar scene exists.
    from towr.domain.pc_magic_actor_models import magic_count_actors
    return bool(state.faith_actors or state.morr_protections or state.faith_combat_steps
        or getattr(state,'familiars',()) or grimoire or stand_and_shoot
        or context is not None and (context.ailments or magic_count_actors(state.source))
        or state.source.battlefield is not None and state.source.battlefield.water is not None)


def faith_medical_proof_types():
    from towr.domain.pc_medical_models import MEDICAL_PROOFS
    from towr.domain.pc_medical_tactics import PcMedicalIntentProof
    from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof,PcMedicalToolRecoverProof
    return (*MEDICAL_PROOFS,PcMedicalIntentProof,PcMedicalEquipmentProof,PcMedicalToolRecoverProof)


def faith_music_proof_types():
    from towr.domain.pc_musician_tactics import PcMusicianIntentProof
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof,PcMusicianSignalProof
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
    return (PcMusicianIntentProof,PcMusicianEquipmentProof,PcMusicianActionProof,PcMusicianSignalProof,PcMusicianRecoverProof)


def faith_combat_proof_types():
    from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrderProof
    from towr.domain.pc_spatial_illusion_models import PcCrystalColumnCrossing, PcShimmeringBeastProof
    from towr.domain.pc_social_illusion_models import PcSocialIllusionInspectionProof
    from towr.domain.pc_changeling_models import ChangelingObservationProof,ChangelingTransformationProof,ChangelingBlockedProof
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof,PcGroupRetreatProof
    from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    from towr.domain.pc_raise_dead_models import PcSkeletonOrderProof, PcSkeletonExpiryProof, PcInitialSkeletonAppearance
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd, PcSpectralMountProof, PcSpectralArrival
    from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance, PcInitialApparitionAppearance
    from towr.domain.pc_pit_of_despair_models import PcInitialPitBurial
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing
    from towr.domain.pc_seance_models import PcInitialVoiceLoss
    from towr.domain.pc_initial_material_models import PcInitialCombustion, PcInitialRustDestruction, PcInitialSmash
    from towr.domain.pc_hatred_models import PcHatredProof
    from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
    from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,PcGrimoireRecoverProof
    from towr.domain.pc_faith_ordinary_models import faith_ordinary_proof_types
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
    from towr.domain.pc_oath_models import PcLadyPrayerProof,PcOathNegationAckProof
    from towr.domain.pc_vow_models import PcQuestingRecoveryProof,PcGrailNearMissProof
    from towr.domain.pc_hold_line_models import PcHoldLineIntentProof,PcHoldLineProof
    from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
    from towr.domain.pc_scrutiny_models import PcScrutinyProof
    from towr.domain.pc_distraction_models import PcDistractEnded, PcDistractProof, PcDistractRecovery
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_whistleblower_models import PcWhistleblowerSignalProof, PcWhistleblowerArrivalProof
    from towr.domain.pc_battle_howl_models import PcBattleHowlProof,PcBattleHowlEchoProof
    from towr.domain.pc_waaagh_models import PcWaaaghProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanSignalProof,PcCunningPlanRetreatProof
    from towr.domain.pc_gullet_models import PcGulletCaptureProof,PcGulletReleaseProof
    from towr.domain.pc_innate_priest_models import PcInnateSigmarProof,PcInnateBeaconProof
    from towr.domain.pc_vampire_models import PcVampireFeedingProof
    from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof
    from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalProof
    from towr.domain.pc_taal_priest_models import PcInnateTanglefootProof
    from towr.domain.pc_giant_models import PcGiantRollProof,PcGiantJumpProof,PcGiantUnavailableProof,PcGiantThrowProof,PcGiantLandingProof
    from towr.domain.pc_perception_models import PcPerceptionProof
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_pit_of_despair_models import PcPitRelease
    from towr.domain.pc_social_identity_models import PcQuickChangeProof
    from towr.domain.pc_investigation_models import PcInvestigationProof
    from towr.domain.pc_steer_clear_models import PcSteerClearProof
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    from towr.domain.pc_magic_weapon_models import PcScarabChargeProof
    from towr.domain.pc_falling_models import PcFallingProof,PcFallingAcknowledgementProof
    from towr.domain.pc_companion_landing_models import PcCompanionLandingProof
    from towr.domain.pc_monster_landing_models import PcMonsterLandingProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof,PcBattlefieldRecoverProof
    from towr.domain.pc_broken_battlefield_models import PC_BROKEN_BATTLEFIELD_PROOFS
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_mount_models import PcDismountProof
    from towr.domain.pc_mount_retention_models import PcMountRetentionProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof,PcNpcShieldRecoverProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_faith_casting_models import faith_casting_proof_types
    from towr.domain.pc_cleaving_blow_models import CLEAVING_PROOFS
    from towr.domain.pc_generated_talents import PcWildAttackProof
    from towr.domain.pc_immediate_attack_models import PcBashDecisionProof,PcImmediateStrikeProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof,PcWeaponAreaConditionProof,PcWeaponAreaEndProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
    from towr.domain.pc_melee_result_models import (
        PcAttackProof,PcHelpProof,PcNpcHelpProof,PcAttackerStaggerProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof,PcHandDropProof,
        PcEnduranceProof,PcWoundChoiceProof,PcBodyConsequenceProof,
    )
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponDropProof
    from towr.domain.pc_weighted_net_models import PcNetReleaseProof
    from towr.domain.pc_briarroot_models import PcBriarrootProof,PcBriarrootReleaseProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    from towr.domain.pc_interceptor_models import INTERCEPTOR_PROOFS
    from towr.domain.pc_interceptor_movement_models import INTERCEPTOR_MOVEMENT_PROOFS
    from towr.domain.pc_riposte_models import PcRiposteProof, PcRiposteProfileAck
    from towr.domain.pc_monster_breath_models import PcMonsterBreathProof
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    from towr.domain.pc_vehicle_models import VEHICLE_PROOFS
    from towr.domain.pc_persuade_models import PcPersuadeProof
    return (*VEHICLE_PROOFS,PcPersuadeProof,PcMonsterBreathProof,PcWyvernStenchProof,PcGlamourweaveProof,PcCrystalBallProof,PcEarthSpiritOrderProof,PcCrystalColumnCrossing,PcShimmeringBeastProof,PcSocialIllusionInspectionProof,ChangelingObservationProof,ChangelingTransformationProof,ChangelingBlockedProof,PcRetreatCoverProof,PcGroupRetreatProof,PcThievingBlighterTheftProof,PcPrebattlePeopleProof,*INTERCEPTOR_PROOFS,*INTERCEPTOR_MOVEMENT_PROOFS,PcRiposteProof,PcRiposteProfileAck,PcHatredProof,*faith_ordinary_proof_types(),*faith_medical_proof_types(),*faith_music_proof_types(),PcGrimoireEquipmentProof,PcGrimoireRecoverProof,PcBeastTurnEndProof,PcNpcDistractionExpiredProof,PcLadyPrayerProof,PcOathNegationAckProof,PcQuestingRecoveryProof,PcGrailNearMissProof,PcGoldenVoiceProof,PcScrutinyProof,PcDistractProof,PcGroupDistractProof,PcCoolerHeadsActionProof,PcWhistleblowerSignalProof,PcWhistleblowerArrivalProof,PcBattleHowlProof,PcBattleHowlEchoProof,PcWaaaghProof,PcCunningPlanSignalProof,PcCunningPlanRetreatProof,PcGulletCaptureProof,PcGulletReleaseProof,PcInnateSigmarProof,PcInnateBeaconProof,PcVampireFeedingProof,PcInnateTanglefootProof,PcSwarmEnvironmentalProof,PcGiantRollProof,PcGiantJumpProof,PcGiantUnavailableProof,PcGiantThrowProof,PcWhirlpoolDragProof,PcGiantLandingProof,PcDistractEnded,PcDistractRecovery,PcSteerClearProof,PcChariotControlProof,PcPitRelease,PcQuickChangeProof,PcInvestigationProof,PcPerceptionProof,PcShortSizeHidingProof,PcHoldLineIntentProof,PcHoldLineProof,*BATTLEFIELD_MANOEUVRE_PROOFS,PcFallingProof,PcFallingAcknowledgementProof,PcCompanionLandingProof,PcMonsterLandingProof,PcCompanionWaitProof,PcCompanionDepartureProof,PcBattlefieldMoveProof,PcBattlefieldRecoverProof,*PC_BROKEN_BATTLEFIELD_PROOFS,PcTerrainTraversalProof,CombatTurnStartResult,CombatActionSlotResult,PcAttackProof,PcHelpProof,PcAttackerStaggerProof,
        PcScarabChargeProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,CombatRoundAdvanceResult,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof,PcHandDropProof,PcWeaponSwapProof,PcBriarrootWeaponDropProof,
        PcNetReleaseProof,PcBriarrootProof,PcBriarrootReleaseProof,PcApparitionDiscovery,PcApparitionReassurance,PcInitialApparitionAppearance,PcInitialPitBurial,PcInitialAgeing,PcInitialVoiceLoss,PcInitialCombustion,PcInitialRustDestruction,PcInitialSmash,
        PcSkeletonOrderProof,PcSkeletonExpiryProof,PcInitialSkeletonAppearance,PcDaemonDeparture,PcFascinatingRiftClose,PcVitaeProof,PcSkullAttackProof,PcSkullBreakProof,PcSpectralEnd,PcSpectralMountProof,PcSpectralArrival,
        PcEnduranceProof,PcWoundChoiceProof,PcBodyConsequenceProof,PcNpcChampionRecoverProof,
        PcWeaponHazardProof,PcWeaponHazardCompletionProof,PcWeaponAreaConditionProof,PcWeaponAreaEndProof,PcExtinguishProof,PcConditionRecoverProof,PcNpcShieldDropProof,PcNpcShieldRecoverProof,PcNpcRangedReloadProof,PcDismountProof,PcMountRetentionProof,PcWildAttackProof,PcBashDecisionProof,PcImmediateStrikeProof,*faith_casting_proof_types(),*CLEAVING_PROOFS)


@dataclass(frozen=True,slots=True)
class PcFaithCombatProof:
    source:PcMeleeState
    proof:PcGlamourweaveProof|PcCrystalBallProof|PcEarthSpiritOrderProof|PcCrystalColumnCrossing|PcShimmeringBeastProof|PcSocialIllusionInspectionProof|ChangelingObservationProof|ChangelingTransformationProof|ChangelingBlockedProof|PcRetreatCoverProof|PcGroupRetreatProof|PcThievingBlighterTheftProof|PcPrebattlePeopleProof|PcPersuadeProof|PcVehicleDriveProof|PcVehicleAttackProof|PcVehicleFaultProof|PcVehicleDepartureProof|PcVehicleFireProof|PcVehicleBoardingProof|PcVehicleDouseProof|PcVehicleTractionExposureProof|PcVehicleTractionStaggerProof|PcVehicleTractionRecoveryProof|PcVehicleTractionControlProof|PcDaemonDeparture|PcFascinatingRiftClose|PcRiposteProof|PcRiposteProfileAck|PcHatredProof|FaithOrdinaryProof|PcBeastTurnEndProof|PcBattlefieldChargeProof|PcBattlefieldRunProof|PcBattlefieldCarefulProof|PcScarabChargeProof|PcBattlefieldMoveProof|PcBattlefieldRecoverProof|PcBrokenMoveProof|PcBrokenRunProof|PcBrokenBlockedProof|PcTerrainTraversalProof|CombatTurnStartResult|CombatActionSlotResult|CombatRoundAdvanceResult|PcAttackProof|PcHelpProof|PcAttackerStaggerProof|PcWoundCompletionProof|PcRecoverProof|PcTurnEndProof|PcIncapacitatedTurnEndProof|PcProfileWoundProof|PcHandDropProof|PcWeaponSwapProof|PcBriarrootWeaponDropProof|PcNetReleaseProof|PcBriarrootProof|PcBriarrootReleaseProof|PcEnduranceProof|PcWoundChoiceProof|PcBodyConsequenceProof|PcNpcChampionRecoverProof|PcWeaponHazardProof|PcWeaponHazardCompletionProof|PcWeaponAreaConditionProof|PcWeaponAreaEndProof|PcExtinguishProof|PcConditionRecoverProof|PcNpcShieldDropProof|PcNpcShieldRecoverProof|PcNpcRangedReloadProof|PcDismountProof|PcMountRetentionProof|PcCastingTestProof|PcCastingCommitProof|PcCountercastingProof|PcCountercastingMiscastProof|PcSmashOpposition|PcCastingProof|PcMagicInterruptionProof|PcMiscastRollProof|PcMagicEffectProof|PcMagicCleanupProof|PcNpcMagicRecoverProof|PcCleavingStartProof|PcCleavingTargetProof|PcCleavingProfileProof|PcCleavingMinionDefeatProof|PcCleavingEndProof|PcWildAttackProof|PcBashDecisionProof|PcImmediateStrikeProof|PcCompanionWaitProof|PcCompanionDepartureProof|PcLadyPrayerProof|PcOathNegationAckProof|PcQuestingRecoveryProof|PcGrailNearMissProof|PcGoldenVoiceProof|PcScrutinyProof|PcDistractProof|PcGroupDistractProof|PcCoolerHeadsActionProof|PcWhistleblowerSignalProof|PcWhistleblowerArrivalProof|PcBattleHowlProof|PcBattleHowlEchoProof|PcWaaaghProof|PcCunningPlanSignalProof|PcCunningPlanRetreatProof|PcGulletCaptureProof|PcGulletReleaseProof|PcInnateSigmarProof|PcInnateBeaconProof|PcVampireFeedingProof|PcInnateTanglefootProof|PcSwarmEnvironmentalProof|PcGiantRollProof|PcGiantJumpProof|PcGiantUnavailableProof|PcGiantThrowProof|PcWhirlpoolDragProof|PcGiantLandingProof|PcDistractEnded|PcDistractRecovery|PcSteerClearProof|PcChariotControlProof|PcPitRelease|PcPitDeadline|PcQuickChangeProof|PcInvestigationProof|PcPerceptionProof|PcShortSizeHidingProof|PcHoldLineIntentProof|PcHoldLineProof|FaithMedicalProof|FaithMusicProof|FaithGrimoireProof|PcNpcDistractionExpiredProof|PcApparitionDiscovery|PcApparitionReassurance|PcInitialApparitionAppearance|PcInitialPitBurial|PcInitialAgeing|PcInitialVoiceLoss|PcInitialCombustion|PcInitialRustDestruction|PcInitialSmash|PcSkullAttackProof|PcSkullBreakProof|PcVitaeProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.proof) not in faith_combat_proof_types():
            raise TypeError('Faith combat retains its exact preceding frame and connected concrete proof')
        if not pc_uses_faith_journal(self.source):
            raise ValueError('Faith combat requires its actual acquired owner or explicit mechanical scene source')

    @property
    def after_step_count(self):return len(self.source.history)


def faith_combat_proof_id(proof,source=None):
    from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrderProof
    from towr.domain.pc_spatial_illusion_models import PcCrystalColumnCrossing, PcShimmeringBeastProof
    from towr.domain.pc_social_illusion_models import PcSocialIllusionInspectionProof
    from towr.domain.pc_changeling_models import ChangelingObservationProof,ChangelingTransformationProof,ChangelingBlockedProof
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof,PcGroupRetreatProof
    from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof
    if type(proof) in (PcEarthSpiritOrderProof,PcCrystalColumnCrossing,PcShimmeringBeastProof):return proof.id
    from towr.domain.pc_vehicle_models import VEHICLE_PROOFS
    from towr.domain.pc_persuade_models import PcPersuadeProof
    if type(proof) in (*VEHICLE_PROOFS,PcPersuadeProof,PcRetreatCoverProof,PcGroupRetreatProof,PcThievingBlighterTheftProof,PcPrebattlePeopleProof):return proof.id
    if type(proof) in (ChangelingTransformationProof,ChangelingBlockedProof):return proof.id
    if type(proof) in (PcSocialIllusionInspectionProof,ChangelingObservationProof):return proof.test.id
    from towr.domain.pc_melee_result_models import PcNpcHelpProof
    if type(proof) is PcNpcHelpProof:return proof.request.id
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    if type(proof) in (PcDaemonDeparture, PcFascinatingRiftClose):return proof.id
    from towr.domain.pc_raise_dead_models import PcSkeletonOrderProof, PcSkeletonExpiryProof, PcInitialSkeletonAppearance
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd, PcSpectralMountProof, PcSpectralArrival
    if type(proof) in (PcSkeletonOrderProof,PcSkeletonExpiryProof,PcInitialSkeletonAppearance,PcVitaeProof,PcSkullAttackProof,PcSkullBreakProof,PcSpectralEnd,PcSpectralMountProof,PcSpectralArrival):return proof.id
    from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance, PcInitialApparitionAppearance
    from towr.domain.pc_pit_of_despair_models import PcInitialPitBurial
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing
    from towr.domain.pc_seance_models import PcInitialVoiceLoss
    from towr.domain.pc_initial_material_models import PcInitialCombustion, PcInitialRustDestruction, PcInitialSmash
    if type(proof) in (PcInitialApparitionAppearance, PcInitialPitBurial, PcInitialAgeing, PcInitialVoiceLoss, PcInitialCombustion, PcInitialRustDestruction, PcInitialSmash):return proof.id
    if type(proof) is PcApparitionDiscovery:return proof.test.id
    if type(proof) is PcApparitionReassurance:return proof.execution.request_id
    from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,PcGrimoireRecoverProof
    if type(proof) is PcGrimoireEquipmentProof:return proof.id
    if type(proof) is PcGrimoireRecoverProof:return proof.result.request_id
    from towr.domain.pc_faith_ordinary_models import faith_ordinary_proof_types,faith_ordinary_proof_id
    if type(proof) in faith_ordinary_proof_types():
        if source is None:raise ValueError('ordinary Faith receipt retains its actual before-frame')
        return faith_ordinary_proof_id(proof,source)
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof
    if type(proof) is PcNpcDistractionExpiredProof:
        return proof.source.actor_id+':distraction-expiry:'+proof.death_source_id+(
            '' if proof.body is None else ':'+proof.body.body_id)
    from towr.domain.pc_medical_models import (
        PcMedicalTreatmentProof,PcMedicalTreatmentApplicationProof,PcMedicalSuppressionProof,PcMedicalSurgeryProof,PcMedicalRiskProof,
    )
    from towr.domain.pc_medical_tactics import PcMedicalIntentProof
    from towr.domain.pc_medical_equipment_models import PcMedicalEquipmentProof,PcMedicalToolRecoverProof
    from towr.domain.pc_musician_tactics import PcMusicianIntentProof
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof,PcMusicianSignalProof
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
    if type(proof) is PcMedicalIntentProof:return proof.action_id+':medical-intent'
    if type(proof) is PcMusicianIntentProof:return proof.action_id+':music-intent'
    if type(proof) is PcMedicalEquipmentProof:return proof.action_id+':medical-equipment'
    if type(proof) is PcMusicianEquipmentProof:return proof.action_id+':music-equipment'
    if type(proof) is PcMedicalTreatmentApplicationProof:return proof.result.request_id
    if type(proof) in (PcMedicalTreatmentProof,PcMedicalSuppressionProof,PcMedicalSurgeryProof,PcMedicalRiskProof):return proof.request.id
    if type(proof) in (PcMedicalToolRecoverProof,PcMusicianRecoverProof,PcMusicianActionProof):return proof.result.request_id
    if type(proof) is PcMusicianSignalProof:return proof.result.source_request.id
    from towr.domain.pc_oath_models import PcLadyPrayerProof,PcOathNegationAckProof
    from towr.domain.pc_vow_models import PcQuestingRecoveryProof,PcGrailNearMissProof
    from towr.domain.pc_hold_line_models import PcHoldLineIntentProof,PcHoldLineProof
    from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
    from towr.domain.pc_scrutiny_models import PcScrutinyProof
    from towr.domain.pc_distraction_models import PcDistractEnded, PcDistractProof, PcDistractRecovery
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_whistleblower_models import PcWhistleblowerSignalProof, PcWhistleblowerArrivalProof
    from towr.domain.pc_battle_howl_models import PcBattleHowlProof,PcBattleHowlEchoProof
    from towr.domain.pc_waaagh_models import PcWaaaghProof
    from towr.domain.pc_cunning_plan_models import PcCunningPlanSignalProof,PcCunningPlanRetreatProof
    from towr.domain.pc_gullet_models import PcGulletCaptureProof,PcGulletReleaseProof
    from towr.domain.pc_innate_priest_models import PcInnateSigmarProof,PcInnateBeaconProof
    from towr.domain.pc_vampire_models import PcVampireFeedingProof
    from towr.domain.pc_troll_hag_models import PcWhirlpoolDragProof
    from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalProof
    from towr.domain.pc_taal_priest_models import PcInnateTanglefootProof
    from towr.domain.pc_giant_models import PcGiantRollProof,PcGiantJumpProof,PcGiantUnavailableProof,PcGiantThrowProof,PcGiantLandingProof
    from towr.domain.pc_perception_models import PcPerceptionProof
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_pit_of_despair_models import PcPitRelease
    from towr.domain.pc_social_identity_models import PcQuickChangeProof
    from towr.domain.pc_investigation_models import PcInvestigationProof
    from towr.domain.pc_steer_clear_models import PcSteerClearProof
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_hatred_models import PcHatredProof
    from towr.domain.pc_interceptor_models import INTERCEPTOR_PROOFS
    from towr.domain.pc_interceptor_movement_models import INTERCEPTOR_MOVEMENT_PROOFS
    if type(proof) in (*INTERCEPTOR_PROOFS,*INTERCEPTOR_MOVEMENT_PROOFS):return proof.id
    from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
    from towr.domain.pc_monster_breath_models import PcMonsterBreathProof
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    if type(proof) in (PcMonsterBreathProof,PcWyvernStenchProof,PcHatredProof,PcGlamourweaveProof,PcCrystalBallProof):return proof.id
    if type(proof) in (PcQuestingRecoveryProof,PcGrailNearMissProof,PcGoldenVoiceProof,PcScrutinyProof,PcDistractProof,PcGroupDistractProof,PcCoolerHeadsActionProof,PcWhistleblowerSignalProof,PcWhistleblowerArrivalProof,PcBattleHowlProof,PcBattleHowlEchoProof,PcWaaaghProof,PcCunningPlanSignalProof,PcCunningPlanRetreatProof,PcGulletCaptureProof,PcGulletReleaseProof,PcInnateSigmarProof,PcInnateBeaconProof,PcVampireFeedingProof,PcInnateTanglefootProof,PcSwarmEnvironmentalProof,PcGiantRollProof,PcGiantJumpProof,PcGiantUnavailableProof,PcGiantThrowProof,PcWhirlpoolDragProof,PcGiantLandingProof,PcDistractEnded,PcDistractRecovery,PcSteerClearProof,PcChariotControlProof,PcPitRelease,PcQuickChangeProof,PcInvestigationProof,PcPerceptionProof,PcShortSizeHidingProof,PcHoldLineIntentProof,PcHoldLineProof):return proof.id
    if type(proof) is PcLadyPrayerProof:return proof.result.source_request.id
    if type(proof) is PcOathNegationAckProof:return proof.source.resolution_id+':lady-wound-ack'
    from towr.domain.pc_weighted_net_models import PcNetReleaseProof
    from towr.domain.pc_briarroot_models import PcBriarrootProof,PcBriarrootReleaseProof
    if type(proof) is PcBriarrootProof:return proof.id
    if type(proof) in (PcNetReleaseProof,PcBriarrootReleaseProof):return proof.request.id
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    if type(proof) in BATTLEFIELD_MANOEUVRE_PROOFS:return proof.request.id
    from towr.domain.pc_magic_weapon_models import PcScarabChargeProof
    if type(proof) is PcScarabChargeProof:return proof.action_id+':scarab-charge'
    from towr.domain.pc_falling_models import PcFallingProof,PcFallingAcknowledgementProof
    from towr.domain.pc_companion_landing_models import PcCompanionLandingProof
    from towr.domain.pc_monster_landing_models import PcMonsterLandingProof
    if type(proof) is PcFallingProof:return proof.request.id
    if type(proof) is PcFallingAcknowledgementProof:return proof.source_id+':ack'
    if type(proof) in (PcCompanionLandingProof,PcMonsterLandingProof):return proof.turn_start.request_id+':landing:'+proof.actor_id
    from towr.domain.pc_immediate_attack_models import PcBashDecisionProof,PcImmediateStrikeProof
    if type(proof) is PcBashDecisionProof:return proof.grant.id+':decision'
    if type(proof) is PcImmediateStrikeProof:return proof.request.id
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
    if type(proof) is PcCompanionWaitProof:return proof.result.request_id
    if type(proof) is PcCompanionDepartureProof:
        return proof.source_id+':companion-departure:'+proof.actor_id
    from towr.domain.pc_generated_talents import PcWildAttackProof
    if type(proof) is PcWildAttackProof:return proof.action_id+':wild-attack-price'
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof,PcBattlefieldRecoverProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof, PcBrokenRunProof, PcBrokenBlockedProof
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    if type(proof) is PcBattlefieldRecoverProof:return proof.request.id
    if type(proof) in (PcBrokenMoveProof,PcBrokenRunProof):return proof.request.id
    if type(proof) is PcBrokenBlockedProof:
        if source is None:raise ValueError('Broken blockage retains its actual before-frame')
        return source.source.id+':r'+str(proof.source_round.round_number)+':broken-blocked:'+proof.actor_id
    if type(proof) is PcBattlefieldMoveProof:return proof.action_id+':positioning'
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    if type(proof) is PcTerrainTraversalProof:return proof.request.id
    from towr.domain.pc_mount_models import PcDismountProof
    from towr.domain.pc_mount_retention_models import PcMountRetentionProof
    if type(proof) is PcDismountProof:return proof.source_id+':dismount'
    if type(proof) is PcMountRetentionProof:return proof.source_dismount.source_id+':mount-retention'
    from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof,PcNpcShieldRecoverProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    if type(proof) is PcNpcShieldDropProof:return proof.source_id
    if type(proof) in (PcNpcShieldRecoverProof,PcNpcRangedReloadProof):return proof.request.id
    from towr.domain.pc_faith_casting_models import faith_casting_proof_types,faith_casting_proof_id
    if type(proof) in faith_casting_proof_types():return faith_casting_proof_id(proof)
    from towr.domain.pc_cleaving_blow_models import CLEAVING_PROOFS
    if type(proof) in CLEAVING_PROOFS:
        from towr.domain.pc_faith_cleaving_models import faith_cleaving_proof_id
        return faith_cleaving_proof_id(proof)
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof,PcWeaponAreaConditionProof,PcWeaponAreaEndProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_melee_result_models import (
        PcAttackProof,PcHelpProof,PcAttackerStaggerProof,PcWoundCompletionProof,PcProfileWoundProof,PcHandDropProof,
        PcEnduranceProof,PcWoundChoiceProof,PcBodyConsequenceProof,
    )
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponDropProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult):return proof.request_id
    if type(proof) in (PcAttackProof,PcHelpProof):return proof.request.id
    if type(proof) is PcAttackerStaggerProof:return proof.source.attack_id+':attacker-stagger'
    if type(proof) in (PcWeaponHazardProof,PcExtinguishProof,PcConditionRecoverProof):return proof.request.id
    if type(proof) is PcWeaponAreaEndProof:return proof.action_id+':area-end'
    if type(proof) is PcWeaponAreaConditionProof:
        return proof.action_id+':area-condition:'+(proof.placement_id or proof.actor_id)
    if type(proof) is PcWeaponHazardCompletionProof:return proof.source_id+':hazard-completion'
    if type(proof) is PcWoundCompletionProof:return proof.completion.request_id
    if type(proof) is PcWeaponSwapProof:return proof.action_id+':weapon-swap'
    from towr.domain.pc_riposte_models import PcRiposteProof, PcRiposteProfileAck
    if type(proof) in (PcRiposteProof, PcRiposteProfileAck):return proof.id
    if type(proof) is PcBriarrootWeaponDropProof:return proof.id
    if type(proof) is PcEnduranceProof:return proof.request.test_id
    if type(proof) in (PcWoundChoiceProof,PcBodyConsequenceProof):
        if source is None:raise ValueError('Wound aftermath requires its actual pending body source')
        request=proof.result.request if type(proof) is PcWoundChoiceProof else proof.source
        suffix='choice' if type(proof) is PcWoundChoiceProof else request.consequence.value
        return source.pending_actor_id+':wound:'+str(request.wound_sequence)+':'+suffix
    if type(proof) is PcHandDropProof:
        if source is None:raise ValueError('hand drop requires its actual pending body source')
        return source.pending_actor_id+':wound:'+str(proof.source.wound_sequence)+':hand-drop'
    if type(proof) is PcProfileWoundProof:
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        if source is None:raise ValueError('profile acknowledgement requires its actual Attack before-source')
        return latest_pc_kernel_attack(source).request.id+':profile-wound-ack'
    return proof.result.request_id
