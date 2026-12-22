"""Finite ordinary continuations admitted by the source-bound Faith journal.

Each family still uses its existing canonical projector. This bank supplies
only concrete types and their semantic receipt identity, never execution or
a permissive fallback for an unknown proof.
"""
from __future__ import annotations

from towr.domain.pc_bound_object_models import PcBoundWeaponPreparationProof,PcBoundWeaponDestructionProof,PcBoundSpellCompletionProof
from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof
from towr.domain.pc_give_ground_models import PcGiveGroundProof,PcAfterGiveGroundProof
from towr.domain.pc_brawn_displacement_models import PcBrawnShoveProof
from towr.domain.pc_demigryph_models import PcDemigryphIntentProof,PcDemigryphStrikeProof
from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
from towr.domain.pc_flagellant_models import PcNpcRecoverProof,PcFlagellantMissWoundProof
from towr.domain.pc_generated_talents import PcDefensiveStanceProof
from towr.domain.pc_daemonologist_magic_models import PcDaemonVesselPriceProof
from towr.domain.pc_warped_form_models import (PcWarpedFormActivationProof,PcWarpedFormTargetProof,
    PcWarpedFormProfileProof,PcWarpedFormMinionDefeatProof,PcWarpedFormEndProof)
from towr.domain.pc_potion_models import PcPotionRecoverProof
from towr.domain.pc_carpet_models import PcCarpetMoveProof
from towr.domain.pc_gauntlet_models import PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof
from towr.domain.pc_silver_horn_models import (PcSilverHornActionProof,PcSilverHornEffectProof,
    PcSilverHornTerrainProof,PcSilverHornEndProof,SILVER_HORN_PROOFS)
from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
from towr.domain.pc_enchanted_drinks_models import PcEnchantedDrinkProof,PcWhisperRecoverProof
from towr.domain.pc_ongoing_spell_models import (PcOngoingDispelTestProof,PcOngoingMaintenanceProof,
    PcOngoingDispelCommitProof,PcOngoingMiscastProof,PcOngoingBattleEndProof)
from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
from towr.domain.pc_melee_result_models import PcMinionStaggerDefeatProof,PcNpcHelpProof,PcHandSwapProof,PcBackupWeaponDrawProof
from towr.domain.pc_npc_exit_models import PcNpcExitProof
from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
from towr.domain.pc_aim_models import PcAimProof,PcAimSecondActionProof,PcAimConsumptionProof
from towr.domain.pc_npc_aim_models import PcNpcAimProof,PcNpcAimConsumptionProof
from towr.domain.pc_blunderbuss_models import (PcBlunderbussNearbyProof,PcBlunderbussTargetProof,
    PcBlunderbussProfileProof,PcBlunderbussEndProof,PcBlunderbussMinionDefeatProof)
from towr.domain.pc_npc_grudge_models import PcNpcGrudgeEncounterProof
from towr.domain.pc_net_models import PcNpcNetDrawProof
from towr.domain.pc_shield_models import PcShieldReleaseProof,PcShieldDropProof,PcShieldApproachProof
from towr.domain.pc_ranged_models import PcRangedReloadProof
from towr.domain.pc_short_opening_models import PcNpcApproachProof
from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof,PcBriarrootWeaponApproachProof
from towr.domain.pc_back_in_saddle_models import PcBackInSaddleMoveProof,PcBackInSaddleRecoverProof
from towr.domain.pc_weighted_net_models import PcNetPickupProof,PcNetApproachProof,PcNetIncidentalPickupProof
from towr.domain.pc_profile_critical_models import PcMountedProfileCriticalProof
from towr.domain.pc_magic_minion_models import PcMagicMinionDefeatAck
from towr.domain.pc_necromancy_battlefield_models import PcDwellersBurial
from towr.domain.pc_bilocation_combat import (
    BILOCATION_PROOFS, PcBilocationAppearance, PcBilocationFocus, PcBilocationRevealProof,
    PcBilocationEnd, PcBilocationChannelStart, PcBilocationChannelEnd,
)


from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
from towr.domain.pc_monster_regeneration_models import PcTrollRegenerationProof, PcMonstrousRegenerationProof
from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof
from towr.domain.pc_quickening_storm_models import (PcQuickeningStormActivationProof, PcQuickeningStormCleanupProof,
    PcQuickeningStormChargeAbandonedProof)
from towr.domain.pc_drunken_rampage_models import PcDrunkenRampageProof,PcDrunkenRampageAbandonedProof
from towr.domain.pc_charging_bull_models import PcChargingBullProof
from towr.domain.pc_hail_arrow_models import PcReactionChargeAbandonedProof

FaithOrdinaryProof=(PcReactionChargeAbandonedProof|PcChargingBullProof|PcDrunkenRampageProof|PcDrunkenRampageAbandonedProof|PcQuickeningStormActivationProof|PcQuickeningStormCleanupProof|PcQuickeningStormChargeAbandonedProof|PcTrollStupidityProof|PcTrollRegenerationProof|PcMonstrousRegenerationProof|PcMonstrosityReactionProof|PcBoundWeaponPreparationProof|PcBoundWeaponDestructionProof|PcBoundSpellCompletionProof
    |PcScarabHealingProof|PcHammerRetrievalProof|PcGiveGroundProof|PcAfterGiveGroundProof|PcBrawnShoveProof
    |PcDemigryphIntentProof|PcDemigryphStrikeProof|PcNpcBloodRageProof|PcNpcRecoverProof|PcFlagellantMissWoundProof
    |PcDefensiveStanceProof|PcDaemonVesselPriceProof|PcWarpedFormActivationProof|PcWarpedFormTargetProof|PcWarpedFormProfileProof
    |PcWarpedFormMinionDefeatProof|PcWarpedFormEndProof|PcPotionRecoverProof|PcCarpetMoveProof|PcGauntletChallengeProof|PcGauntletEndProof|PcGauntletPickupProof|PcSilverHornActionProof|PcSilverHornEffectProof|PcSilverHornTerrainProof|PcSilverHornEndProof|PcNpcPotionRecoverProof|PcEnchantedDrinkProof|PcWhisperRecoverProof|PcOngoingDispelTestProof
    |PcOngoingMaintenanceProof|PcOngoingDispelCommitProof|PcOngoingMiscastProof|PcOngoingBattleEndProof
    |PcNpcWeaponEquipProof|PcMinionStaggerDefeatProof|PcNpcHelpProof|PcHandSwapProof|PcBackupWeaponDrawProof
    |PcNpcExitProof|PcSpellRoundAdvanceProof|PcAimProof|PcAimSecondActionProof|PcAimConsumptionProof
    |PcNpcAimProof|PcNpcAimConsumptionProof|PcBlunderbussNearbyProof|PcNpcGrudgeEncounterProof|PcNpcNetDrawProof
    |PcShieldReleaseProof|PcRangedReloadProof|PcNpcApproachProof|PcShieldDropProof|PcShieldApproachProof
    |PcBriarrootWeaponPickupProof|PcBriarrootWeaponApproachProof|PcBlunderbussTargetProof|PcBlunderbussProfileProof
    |PcBlunderbussEndProof|PcBlunderbussMinionDefeatProof|PcBackInSaddleMoveProof|PcBackInSaddleRecoverProof
    |PcNetPickupProof|PcNetApproachProof|PcNetIncidentalPickupProof|PcMountedProfileCriticalProof|PcMagicMinionDefeatAck
    |PcBilocationAppearance|PcBilocationFocus|PcBilocationRevealProof|PcBilocationEnd
    |PcBilocationChannelStart|PcBilocationChannelEnd|PcDwellersBurial)


def faith_ordinary_proof_types():
    return (PcReactionChargeAbandonedProof,PcChargingBullProof,PcDrunkenRampageProof,PcDrunkenRampageAbandonedProof,PcQuickeningStormActivationProof,PcQuickeningStormCleanupProof,PcQuickeningStormChargeAbandonedProof,PcTrollStupidityProof,PcTrollRegenerationProof,PcMonstrousRegenerationProof,PcMonstrosityReactionProof,PcBoundWeaponPreparationProof,PcBoundWeaponDestructionProof,PcBoundSpellCompletionProof,
        PcScarabHealingProof,PcHammerRetrievalProof,PcGiveGroundProof,PcAfterGiveGroundProof,PcBrawnShoveProof,
        PcDemigryphIntentProof,PcDemigryphStrikeProof,PcNpcBloodRageProof,PcNpcRecoverProof,PcFlagellantMissWoundProof,
        PcDefensiveStanceProof,PcDaemonVesselPriceProof,PcWarpedFormActivationProof,PcWarpedFormTargetProof,PcWarpedFormProfileProof,
        PcWarpedFormMinionDefeatProof,PcWarpedFormEndProof,PcPotionRecoverProof,PcCarpetMoveProof,PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof,*SILVER_HORN_PROOFS,PcNpcPotionRecoverProof,PcEnchantedDrinkProof,PcWhisperRecoverProof,PcOngoingDispelTestProof,
        PcOngoingMaintenanceProof,PcOngoingDispelCommitProof,PcOngoingMiscastProof,PcOngoingBattleEndProof,
        PcNpcWeaponEquipProof,PcMinionStaggerDefeatProof,PcNpcHelpProof,PcHandSwapProof,PcBackupWeaponDrawProof,
        PcNpcExitProof,PcSpellRoundAdvanceProof,PcAimProof,PcAimSecondActionProof,PcAimConsumptionProof,
        PcNpcAimProof,PcNpcAimConsumptionProof,PcBlunderbussNearbyProof,PcNpcGrudgeEncounterProof,PcNpcNetDrawProof,
        PcShieldReleaseProof,PcRangedReloadProof,PcNpcApproachProof,PcShieldDropProof,PcShieldApproachProof,
        PcBriarrootWeaponPickupProof,PcBriarrootWeaponApproachProof,PcBlunderbussTargetProof,PcBlunderbussProfileProof,
        PcBlunderbussEndProof,PcBlunderbussMinionDefeatProof,PcBackInSaddleMoveProof,PcBackInSaddleRecoverProof,
        PcNetPickupProof,PcNetApproachProof,PcNetIncidentalPickupProof,PcMountedProfileCriticalProof,PcMagicMinionDefeatAck,
        *BILOCATION_PROOFS,PcDwellersBurial)


def faith_ordinary_proof_id(proof:FaithOrdinaryProof,source)->str:
    """Use the real action/impact/item boundary, not a mutable row counter."""
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    kind=type(proof)
    if kind in (PcDwellersBurial,PcMonstrosityReactionProof,PcMonstrousRegenerationProof,PcTrollRegenerationProof,PcTrollStupidityProof):return proof.id
    if kind in BILOCATION_PROOFS:
        cast_id=proof.impact.target.effect.source_cast_id if kind is PcBilocationRevealProof else proof.cast_id
        return f'{cast_id}:{kind.__name__}:{len(source.history)}'
    if kind is PcMountedProfileCriticalProof:return proof.request.id
    if kind is PcMagicMinionDefeatAck:return proof.id
    if kind is PcBoundWeaponPreparationProof:return proof.action_id+':bound-object-prepare'
    if kind is PcBoundWeaponDestructionProof:return proof.result.source.id
    if kind is PcBoundSpellCompletionProof:return proof.result.source.end_request_id
    if kind in (PcScarabHealingProof,PcHammerRetrievalProof,PcNpcRecoverProof,
            PcOngoingDispelTestProof,PcOngoingMaintenanceProof,PcNpcHelpProof,PcNpcExitProof,
            PcAimProof,PcNpcAimProof,PcBlunderbussNearbyProof,PcRangedReloadProof,
            PcBriarrootWeaponPickupProof,PcNetPickupProof):return proof.request.id
    if kind is PcGiveGroundProof:return proof.request.source.resolution_id+':give-ground:'+proof.actor_id
    if kind is PcAfterGiveGroundProof:return proof.request.resolution_id+':after-give-ground:'+proof.actor_id
    if kind is PcBrawnShoveProof:return proof.request.resolution_id+':brawn-shove'
    if kind is PcDemigryphIntentProof:return proof.id
    if kind is PcDemigryphStrikeProof:return proof.request.id
    if kind is PcNpcBloodRageProof:return proof.action_id+':blood-rage'
    if kind is PcFlagellantMissWoundProof:return proof.source.attack_id+':flagellant-wound:'+proof.actor_id
    if kind is PcDefensiveStanceProof:return proof.source.attack_id+':defensive-stance:'+proof.actor_id
    if kind in (PcReactionChargeAbandonedProof,PcChargingBullProof,PcDrunkenRampageProof,PcDrunkenRampageAbandonedProof,PcQuickeningStormActivationProof,PcQuickeningStormCleanupProof,PcQuickeningStormChargeAbandonedProof):return proof.id
    if kind in (PcWarpedFormActivationProof,PcDaemonVesselPriceProof):return proof.activation_id
    if kind is PcWarpedFormTargetProof:return proof.request.id
    if kind is PcWarpedFormProfileProof:return proof.activation_id+':profile:'+proof.target_id
    if kind is PcWarpedFormMinionDefeatProof:return proof.activation_id+':minion-defeat:'+proof.target_id
    if kind is PcWarpedFormEndProof:return proof.activation_id+':end'
    if kind is PcPotionRecoverProof:return proof.result.source_request.id
    if kind is PcNpcPotionRecoverProof:return proof.request.id
    if kind in SILVER_HORN_PROOFS:return proof.id
    if kind in (PcWhisperRecoverProof,PcEnchantedDrinkProof,PcCarpetMoveProof,PcGauntletChallengeProof,PcGauntletEndProof,PcGauntletPickupProof):return proof.id
    if kind is PcOngoingDispelCommitProof:return proof.result.source.id+':commit'
    if kind is PcOngoingMiscastProof:return proof.preparation.request_id
    if kind is PcOngoingBattleEndProof:return source.source.id+':ongoing-battle-end'
    if kind is PcNpcWeaponEquipProof:
        from towr.domain.pc_quick_throw_models import pending_quick_throw
        quick_throw = pending_quick_throw(source)
        if quick_throw is not None and quick_throw.actor_id == proof.actor_id:
            return quick_throw.slot_request_id + ':npc-weapon-equip'
        return pc_melee_action_id(source,proof.transition.actor_id)+':npc-weapon-equip'
    if kind is PcMinionStaggerDefeatProof:return proof.source.attack_id+':minion-stagger-defeat'
    if kind is PcHandSwapProof:
        return pc_melee_action_id(source,source.round_state.active_turn.actor_id)+':hand-swap'
    if kind is PcBackupWeaponDrawProof:return pc_melee_action_id(source,proof.actor_id)+':backup-draw'
    if kind is PcSpellRoundAdvanceProof:return proof.request.id
    if kind is PcAimSecondActionProof:return proof.result.source_request.id
    if kind in (PcAimConsumptionProof,PcNpcAimConsumptionProof):return proof.follow_up.request_id
    if kind is PcNpcGrudgeEncounterProof:return proof.request_id
    if kind is PcNpcNetDrawProof:return proof.action_id+':net-draw'
    if kind is PcShieldReleaseProof:return proof.action_id
    if kind is PcNpcApproachProof:return proof.action_id+':npc-approach'
    if kind is PcShieldDropProof:
        return source.source.id+':shield-drop:'+proof.actor_id+':'+str(proof.loss_witness_history_index)
    if kind is PcShieldApproachProof:
        return pc_melee_action_id(source,proof.actor_id)+':shield-approach'
    if kind is PcBriarrootWeaponApproachProof:
        return pc_melee_action_id(source,proof.actor_id)+':briarroot-approach:'+proof.weapon_id
    if kind is PcBlunderbussTargetProof:return proof.request.id
    if kind is PcBlunderbussProfileProof:return proof.resolution_id+':profile:'+proof.target_id
    if kind is PcBlunderbussMinionDefeatProof:return proof.resolution_id+':minion-defeat:'+proof.target_id
    if kind is PcBlunderbussEndProof:return proof.resolution_id+':end'
    if kind is PcBackInSaddleMoveProof:return pc_melee_action_id(source,proof.source.actor_id)+':back-in-saddle-move'
    if kind is PcBackInSaddleRecoverProof:return proof.recovery.request_id+':back-in-saddle'
    if kind is PcNetApproachProof:return pc_melee_action_id(source,proof.actor_id)+':net-approach:'+proof.item_id
    if kind is PcNetIncidentalPickupProof:return proof.action_id+':net-pickup:'+proof.item_id
    raise TypeError('no ordinary Faith receipt identity exists for this concrete proof')
