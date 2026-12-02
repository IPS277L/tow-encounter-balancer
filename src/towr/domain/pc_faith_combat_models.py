"""Bind concrete ordinary combat evidence to its actual Faith before frame.

The original K1 proofs remain in native history, so existing consumers keep
their real sources. This separate bank proves the preceding frame without
inventing an after frame or stripping Faith from the actor description.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof,PcBattlefieldRunProof,PcBattlefieldCarefulProof
    from towr.domain.pc_magic_weapon_models import PcScarabChargeProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof,PcBattlefieldRecoverProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof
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
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof,PcNpcShieldRecoverProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_mount_models import PcDismountProof
    from towr.domain.pc_mount_retention_models import PcMountRetentionProof
    from towr.domain.pc_countercasting_models import PcCastingTestProof,PcCastingCommitProof,PcCountercastingProof,PcCountercastingMiscastProof
    from towr.domain.pc_magic_models import PcCastingProof,PcMagicInterruptionProof,PcMiscastRollProof,PcMagicEffectProof,PcMagicCleanupProof,PcNpcMagicRecoverProof
    from towr.domain.pc_generated_talents import PcWildAttackProof
    from towr.domain.pc_immediate_attack_models import PcBashDecisionProof,PcImmediateStrikeProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingStartProof,PcCleavingTargetProof,PcCleavingProfileProof,PcCleavingMinionDefeatProof,PcCleavingEndProof


def faith_combat_proof_types():
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    from towr.domain.pc_magic_weapon_models import PcScarabChargeProof
    from towr.domain.pc_falling_models import PcFallingProof,PcFallingAcknowledgementProof
    from towr.domain.pc_companion_landing_models import PcCompanionLandingProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof,PcBattlefieldRecoverProof
    from towr.domain.pc_broken_battlefield_models import PC_BROKEN_BATTLEFIELD_PROOFS
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_mount_models import PcDismountProof
    from towr.domain.pc_mount_retention_models import PcMountRetentionProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof,PcNpcShieldRecoverProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_faith_casting_models import faith_casting_proof_types
    from towr.domain.pc_cleaving_blow_models import CLEAVING_PROOFS
    from towr.domain.pc_generated_talents import PcWildAttackProof
    from towr.domain.pc_immediate_attack_models import PcBashDecisionProof,PcImmediateStrikeProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
    from towr.domain.pc_melee_result_models import (
        PcAttackProof,PcHelpProof,PcAttackerStaggerProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof,PcHandDropProof,
        PcEnduranceProof,PcWoundChoiceProof,PcBodyConsequenceProof,
    )
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponDropProof
    from towr.domain.pc_weighted_net_models import PcNetReleaseProof
    from towr.domain.pc_briarroot_models import PcBriarrootProof,PcBriarrootReleaseProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    return (*BATTLEFIELD_MANOEUVRE_PROOFS,PcFallingProof,PcFallingAcknowledgementProof,PcCompanionLandingProof,PcCompanionWaitProof,PcCompanionDepartureProof,PcBattlefieldMoveProof,PcBattlefieldRecoverProof,*PC_BROKEN_BATTLEFIELD_PROOFS,PcTerrainTraversalProof,CombatTurnStartResult,CombatActionSlotResult,PcAttackProof,PcHelpProof,PcAttackerStaggerProof,
        PcScarabChargeProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,CombatRoundAdvanceResult,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof,PcHandDropProof,PcWeaponSwapProof,PcBriarrootWeaponDropProof,
        PcNetReleaseProof,PcBriarrootProof,PcBriarrootReleaseProof,
        PcEnduranceProof,PcWoundChoiceProof,PcBodyConsequenceProof,PcNpcChampionRecoverProof,
        PcWeaponHazardProof,PcWeaponHazardCompletionProof,PcExtinguishProof,PcNpcShieldDropProof,PcNpcShieldRecoverProof,PcNpcRangedReloadProof,PcDismountProof,PcMountRetentionProof,PcWildAttackProof,PcBashDecisionProof,PcImmediateStrikeProof,*faith_casting_proof_types(),*CLEAVING_PROOFS)


@dataclass(frozen=True,slots=True)
class PcFaithCombatProof:
    source:PcMeleeState
    proof:PcBattlefieldChargeProof|PcBattlefieldRunProof|PcBattlefieldCarefulProof|PcScarabChargeProof|PcBattlefieldMoveProof|PcBattlefieldRecoverProof|PcBrokenMoveProof|PcBrokenRunProof|PcBrokenBlockedProof|PcTerrainTraversalProof|CombatTurnStartResult|CombatActionSlotResult|CombatRoundAdvanceResult|PcAttackProof|PcHelpProof|PcAttackerStaggerProof|PcWoundCompletionProof|PcRecoverProof|PcTurnEndProof|PcIncapacitatedTurnEndProof|PcProfileWoundProof|PcHandDropProof|PcWeaponSwapProof|PcBriarrootWeaponDropProof|PcNetReleaseProof|PcBriarrootProof|PcBriarrootReleaseProof|PcEnduranceProof|PcWoundChoiceProof|PcBodyConsequenceProof|PcNpcChampionRecoverProof|PcWeaponHazardProof|PcWeaponHazardCompletionProof|PcExtinguishProof|PcNpcShieldDropProof|PcNpcShieldRecoverProof|PcNpcRangedReloadProof|PcDismountProof|PcMountRetentionProof|PcCastingTestProof|PcCastingCommitProof|PcCountercastingProof|PcCountercastingMiscastProof|PcCastingProof|PcMagicInterruptionProof|PcMiscastRollProof|PcMagicEffectProof|PcMagicCleanupProof|PcNpcMagicRecoverProof|PcCleavingStartProof|PcCleavingTargetProof|PcCleavingProfileProof|PcCleavingMinionDefeatProof|PcCleavingEndProof|PcWildAttackProof|PcBashDecisionProof|PcImmediateStrikeProof|PcCompanionWaitProof|PcCompanionDepartureProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.proof) not in faith_combat_proof_types():
            raise TypeError('Faith combat retains its exact preceding frame and connected concrete proof')
        if not self.source.faith_actors:
            raise ValueError('bounded Faith combat requires its actual acquired Faith owners')

    @property
    def after_step_count(self):return len(self.source.history)


def faith_combat_proof_id(proof,source=None):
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
    if type(proof) is PcFallingProof:return proof.request.id
    if type(proof) is PcFallingAcknowledgementProof:return proof.source_id+':ack'
    if type(proof) is PcCompanionLandingProof:return proof.turn_start.request_id+':landing:'+proof.actor_id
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
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof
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
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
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
    if type(proof) in (PcWeaponHazardProof,PcExtinguishProof):return proof.request.id
    if type(proof) is PcWeaponHazardCompletionProof:return proof.source_id+':hazard-completion'
    if type(proof) is PcWoundCompletionProof:return proof.completion.request_id
    if type(proof) is PcWeaponSwapProof:return proof.action_id+':weapon-swap'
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
