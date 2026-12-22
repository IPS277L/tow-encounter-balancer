"""Actual Aim sources independent of Shooting/Reload preparation."""
from dataclasses import replace
from towr.domain.aim_models import AIM_FOLLOW_UP_RULE_ID, AimFollowUpRequest
from towr.domain.condition_models import Condition
from towr.domain.test_models import Skill


def other_aim_action_receipt(proof):
    """Receipts from shared action owners."""
    from towr.domain.pc_thieving_blighter_models import PcStolenItemPickupProof
    if type(proof) is PcStolenItemPickupProof:return None if proof.result is None else proof.result.slot.execution
    from towr.domain.pc_vehicle_models import PcVehicleDriveProof,PcVehicleAttackProof
    if type(proof) in (PcVehicleDriveProof,PcVehicleAttackProof):return proof.receipt
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldCarefulProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenRunProof
    from towr.domain.pc_magic_models import PcNpcMagicRecoverProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    if type(proof) is PcNpcMagicRecoverProof:
        return proof.execution.slot.execution
    if type(proof) in (PcShortSizeHidingProof,PcBattlefieldCarefulProof,PcBrokenRunProof):
        turn = proof.result.round_state.active_turn
        return turn.action_slots[-1].execution
    if type(proof) is PcPortalManoeuvreProof:
        from towr.domain.pc_melee_result_models import pc_proof_executes_action
        if pc_proof_executes_action(proof):
            return proof.updates['round_state'].active_turn.action_slots[-1].execution
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
    if type(proof) is PcCrystalBallProof:return proof.receipt
    from towr.domain.pc_spatial_illusion_models import PcShimmeringBeastProof
    from towr.domain.pc_screaming_skull_models import PcSkullBreakProof
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_spectral_steed_models import PcSpectralMountProof
    if type(proof) in (PcVitaeProof, PcSpectralMountProof):
        return proof.result.slot.execution
    if type(proof) in (PcShimmeringBeastProof, PcSkullBreakProof):
        return proof.receipt
    from towr.domain.pc_apparition_models import PcApparitionReassurance
    if type(proof) is PcApparitionReassurance:
        return proof.execution.slot.execution
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
    if type(proof) is PcOngoingDispelCommitProof:return proof.result.action
    from towr.domain.pc_bound_object_models import PcBoundWeaponDestructionProof
    if type(proof) is PcBoundWeaponDestructionProof:return proof.result.action
    from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
    from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    from towr.domain.pc_briarroot_models import PcBriarrootReleaseProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
    from towr.domain.pc_medical_models import PcMedicalTreatmentProof,PcMedicalSurgeryProof
    from towr.domain.pc_medical_equipment_models import PcMedicalToolRecoverProof
    if type(proof) is PcMedicalTreatmentProof:
        return proof.execution.slot.execution
    if type(proof) in (PcScarabHealingProof, PcHammerRetrievalProof, PcExtinguishProof, PcConditionRecoverProof,
            PcBriarrootReleaseProof, PcBriarrootWeaponPickupProof, PcNpcShieldRecoverProof,
            PcNpcChampionRecoverProof,PcMedicalSurgeryProof,PcMedicalToolRecoverProof):
        return proof.result.slot.execution
    return None


def actor_awareness_profile(state, actor):
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_potion_models import pc_effective_definition
        owner = pc_effective_definition(state, actor)
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source,pc_npc_actor_ids
        from towr.domain.faith_creature_source_models import FullCreatureSource
        owner=pc_npc_creature_source(state,actor)
        if type(owner) is FullCreatureSource:
            from towr.domain.test_models import InlineProfile
            return (None if owner.characteristics.initiative<1 else
                InlineProfile(owner.characteristics.initiative,owner.skills.awareness))
        if owner is None and actor in pc_npc_actor_ids(state):
            from towr.domain.pc_book_npc_test_sources import book_skulking_profile
            return book_skulking_profile(state.enemy(actor).definition,Skill.AWARENESS)
    return None if owner is None or owner.awareness is None else owner.awareness_profile


def actor_aim_weapon_use(state, actor):
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
        use = pc_attack_weapon_use(state, actor)
    else:
        from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
        use = npc_attack_weapon_use(state, actor)
    return use if use is not None and use.skill in (Skill.SHOOTING, Skill.THROWING) else None


def actor_can_aim(state, actor):
    from towr.domain.pc_generated_talents import actor_conditions
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.weapon_catalog import weapon_profile
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    use = actor_aim_weapon_use(state, actor)
    if (use is None or actor_awareness_profile(state, actor) is None
            or any(actor_conditions(state, actor).has(condition)
                for condition in (Condition.DEFENCELESS, Condition.BROKEN))):
        return False
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_heavy_wound_models import restriction_sources
        from towr.domain.injury_models import WoundRestriction
        if restriction_sources(state.participant(actor).injury, WoundRestriction.CANNOT_AIM):
            return False
    return not (use.skill is Skill.SHOOTING and pc_has_close_enemy(state, actor)
        and weapon_profile(use.kind).optimum_range_min is not RangedWeaponRange.CLOSE)


def actual_aim_follow_up(aim, proof, receipt):
    """K1 preflight must reproduce the actual next Attack and its single bonus."""
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.turn_models import CombatActionKind
    from towr.rules.aim_resolution import resolve_aim_follow_up
    attack = proof.request if type(proof) is PcAttackProof and receipt.declaration.kind is CombatActionKind.ATTACK else None
    skill = None if attack is None else proof.weapon_intent.attack_skill
    before = attack
    if attack is not None:
        test = attack.kernel_request.attack.attacker_test
        before = replace(attack, kernel_request=replace(attack.kernel_request, attack=replace(
            attack.kernel_request.attack, attacker_test=replace(test, dice_modifiers=tuple(
                value for value in test.dice_modifiers if value.rule_id != AIM_FOLLOW_UP_RULE_ID)))))
    follow = resolve_aim_follow_up(AimFollowUpRequest(aim.request_id+':consume:'+receipt.id,
        aim, receipt.actor_id, receipt.id, receipt.declaration, skill, before))
    if follow.attack != attack:
        # The parent Attack projector has already authenticated all current
        # Conditions. Its Drained owner can suppress positive modifiers after
        # the K1 Aim grant; this bookkeeping receipt never authorizes a roll.
        prepared = follow.attack
        if prepared is None:
            raise ValueError('Aim consumption changed the actual next action')
        test = prepared.kernel_request.attack.attacker_test
        suppressed = replace(prepared, kernel_request=replace(prepared.kernel_request,
            attack=replace(prepared.kernel_request.attack, attacker_test=replace(test,
                dice_modifiers=tuple(value for value in test.dice_modifiers if value.amount <= 0)))))
        if suppressed != attack:
            raise ValueError('Aim consumption changed the actual next Attack or its single bonus')
    return follow
