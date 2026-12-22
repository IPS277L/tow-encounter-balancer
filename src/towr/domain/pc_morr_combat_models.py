"""Apply accepted native Wounds through Morr before death/exclusion.

One committed body per patient can have several independent paid contacts.
PCs and NPC Characters share anatomical rules; profile defeat remains
separate from death. Unconnected effects retain the whole-Faith gate.
"""
from dataclasses import replace

from towr.domain.faith_morr_death_models import (
    MorrCharacterWound,MorrCriticalTest,append_morr_mortality,
)
from towr.domain.faith_morr_recover_models import MorrStandardRecover
from towr.domain.talent_models import DeityId
from towr.domain.pc_demigryph_models import pc_kernel_attack_types


def validate_morr_help_preparation(state,actor,skill,*,scene_help=False):
    """The same actor/body scope is checked before the real Help RNG."""
    if not state.faith_actors:return
    from towr.domain.test_models import Skill
    faith=next((row for row in state.faith_actors if row.actor_id==actor),None)
    connected=(
        Skill.MELEE,Skill.DEFENCE,Skill.ATHLETICS,Skill.ENDURANCE,Skill.BRAWN,Skill.SHOOTING,Skill.THROWING)
    if skill not in connected and not scene_help:
        raise ValueError('native Faith Help currently requires its connected committed Melee Test'
            if faith is not None else 'ordinary Help requires its connected committed Skill source')
    if faith is not None and faith.current_consciousness is not None and not faith.current_consciousness.conscious:
        raise ValueError('a Faith helper requires actual current consciousness')
    from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
    from towr.domain.pc_morr_body_models import morr_character_body
    from towr.domain.injury_models import CharacterInjuryState
    protected=next((row for row in state.morr_protections if row.target_id==actor),None)
    if protected is not None and type(protected.state) is CharacterInjuryState:
        if not terminal_body_allows_actions(morr_character_body(state,actor)):
            raise ValueError('terminal GM body does not allow this voluntary Help')


def validate_morr_combat_scope(state,proof):
    from towr.domain.pc_oath_models import PcLadyPrayerProof
    from towr.domain.pc_faith_combat_models import faith_medical_proof_types,faith_music_proof_types
    from towr.domain.pc_medical_models import PcMedicalTreatmentApplicationProof,PcMedicalSuppressionProof,PcMedicalRiskProof
    support_voluntary=(type(proof) in (*faith_medical_proof_types(),*faith_music_proof_types())
        and type(proof) not in (PcMedicalTreatmentApplicationProof,PcMedicalSuppressionProof,PcMedicalRiskProof))
    from towr.domain.faith_morr_inventory_recover_models import inventory_recover_types
    support_voluntary=support_voluntary or type(proof) in inventory_recover_types()
    from towr.domain.pc_scrutiny_models import PcScrutinyProof
    from towr.domain.pc_distraction_models import PcDistractProof,PcDistractRecovery
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    support_voluntary=support_voluntary or type(proof) in (PcScrutinyProof,PcDistractProof,PcGroupDistractProof,PcCoolerHeadsActionProof,PcDistractRecovery)
    from towr.domain.pc_perception_models import PcPerceptionProof
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
    from towr.domain.pc_enchanted_drinks_models import PcWhisperRecoverProof, PcEnchantedDrinkProof
    from towr.domain.pc_silver_horn_models import PcSilverHornActionProof
    support_voluntary=support_voluntary or type(proof) is PcSilverHornActionProof
    from towr.domain.pc_gauntlet_models import PcGauntletChallengeProof,PcGauntletPickupProof
    support_voluntary=support_voluntary or (type(proof) in (PcWhisperRecoverProof,PcGauntletChallengeProof,PcGauntletPickupProof) or
        type(proof) is PcEnchantedDrinkProof and proof.speech not in ('magic_dialogue','hammerhand'))
    support_voluntary=support_voluntary or type(proof) in (PcPerceptionProof, PcShortSizeHidingProof, PcCrystalBallProof)
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_spectral_steed_models import PcSpectralMountProof
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof
    support_voluntary=support_voluntary or type(proof) in (
        PcConditionRecoverProof, PcVitaeProof, PcSkullAttackProof, PcSkullBreakProof, PcSpectralMountProof)
    from towr.domain.faith_morr_ranged_action_models import ranged_action_types
    support_voluntary=support_voluntary or type(proof) in ranged_action_types()
    from towr.domain.faith_morr_inventory_preparation_models import inventory_preparation_types
    from towr.domain.pc_shield_models import PcShieldDropProof
    support_voluntary=support_voluntary or type(proof) in inventory_preparation_types() and type(proof) is not PcShieldDropProof
    from towr.domain.pc_faith_ordinary_mortality import ordinary_magic_action_types
    support_voluntary=support_voluntary or type(proof) in ordinary_magic_action_types()
    from towr.domain.pc_hold_line_models import PcHoldLineIntentProof,PcHoldLineProof
    support_voluntary=support_voluntary or type(proof) is PcHoldLineIntentProof or type(proof) is PcHoldLineProof and proof.result is not None
    from towr.domain.pc_melee_result_models import PcAttackProof,PcRecoverProof,PcHelpProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.turn_models import CombatActionSlotResult
    from towr.domain.pc_faith_combat_models import pc_uses_faith_journal
    if not pc_uses_faith_journal(state):
        raise ValueError('native Faith combat requires its actual owner or explicit mechanical scene source')
    if len({row.target_id for row in state.morr_protections})!=len(state.morr_protections):
        raise ValueError('Morr mortality requires one body ledger per patient')
    from towr.domain.pc_faith_casting_models import (
        faith_casting_proof_types,validate_faith_casting_scope,faith_magic_pending_actor,
    )
    magic_proof=type(proof) in faith_casting_proof_types()
    from towr.domain.pc_magic_minion_models import PcMagicMinionDefeatAck
    magic_ack=type(proof) is PcMagicMinionDefeatAck
    actual_magic_health=faith_magic_pending_actor(state) is not None
    from towr.domain.pc_martyr_models import pc_martyr_pending_actor
    actual_martyr_health=pc_martyr_pending_actor(state) is not None
    from towr.domain.pc_hail_arrow_models import is_hail_pending
    # Hail's area tasks share the existing Damage resolver, but the
    # initiating ordinary Attack must finish its actual Wound lifecycle.
    # The ordinary projection still checks every mandatory continuation.
    hail_aftermath = is_hail_pending(state)
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd, expected_spectral_end
    from towr.domain.faith_prayer_test_models import _same
    spectral_expiry = type(proof) is PcSpectralEnd and _same(proof, expected_spectral_end(state))
    if ((state.magic_pending is not None or state.casting_window is not None)
                and not magic_proof and not magic_ack and not actual_magic_health and not actual_martyr_health
                and not (hail_aftermath and state.casting_window is None)
                and not spectral_expiry
                and not (type(proof) is PcEnchantedDrinkProof and proof.speech in ('magic_dialogue','hammerhand'))):
        raise ValueError('native Morr combat needs its unconnected independent aftermath first')
    if magic_proof:validate_faith_casting_scope(state,proof)
    from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_morr_body_models import morr_character_body
    actor=None if state.round_state.active_turn is None else state.round_state.active_turn.actor_id
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    if (type(proof) in (CombatActionSlotResult,PcLadyPrayerProof) or support_voluntary) and actor is not None and not returned_body_allows_actions(state,actor):
        raise ValueError('terminal GM body does not allow this voluntary action')
    if type(proof) is PcLadyPrayerProof:
        from towr.domain.pc_faith_models import actor_faith
        owner=actor_faith(state,proof.result.blessing.actor_id)
        if owner is not None and owner.current_consciousness is not None and not owner.current_consciousness.conscious:
            raise ValueError('current actual unconsciousness prohibits the voluntary Lady prayer')
    if support_voluntary and actor is not None:
        from towr.domain.pc_faith_models import actor_faith
        owner=actor_faith(state,actor)
        if owner is not None and owner.current_consciousness is not None and not owner.current_consciousness.conscious:
            raise ValueError('current actual unconsciousness prohibits the voluntary medical or musical action')
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    if (type(proof) is CombatActionSlotResult or support_voluntary) and actor in pc_justice_defeated_actor_ids(state):
        raise ValueError('Sword of Justice battle defeat prohibits a voluntary combat action')
    from towr.domain.pc_countercasting_models import PcCastingTestProof
    from towr.domain.pc_magic_models import PcCastingProof,PcNpcMagicRecoverProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    for protection in state.morr_protections:
        if type(protection.state) is not CharacterInjuryState:continue
        patient=morr_character_body(state,protection.target_id)
        from towr.domain.pc_terminal_body_models import mortal_wound_applications
        if mortal_wound_applications(patient)!=protection.terminal_wounds:
            raise ValueError('terminal body must retain its actual accepted mortality applications')
        if (actor==patient.actor_id and (support_voluntary or type(proof) in (CombatActionSlotResult,PcLadyPrayerProof,*pc_kernel_attack_types(),PcRecoverProof,PcHelpProof,PcExtinguishProof,
                PcCastingTestProof,PcCastingProof,PcNpcMagicRecoverProof,PcNpcShieldRecoverProof,PcNpcRangedReloadProof))
                and not terminal_body_allows_actions(patient)):
            raise ValueError('terminal GM body does not allow this voluntary action')
    if type(proof) is PcHelpProof:
        from towr.domain.pc_help_models import selected_scene_help
        validate_morr_help_preparation(state,proof.request.actor_id,proof.request.help_skill,
            scene_help=selected_scene_help(state) is not None)
    if type(proof) in pc_kernel_attack_types():
        faith=next((row for row in state.faith_actors if row.actor_id==proof.request.actor_id),None)
        if faith is not None and faith.current_consciousness is not None and not faith.current_consciousness.conscious:
            raise ValueError('current actual unconsciousness prohibits a voluntary Attack')
        # Intrinsic weapon/Prayer/Favour preparation authenticates its own
        # finite contributors. A neutral Favour does not prohibit an otherwise
        # legal attack, and a mount's Test remains the animal's own Test.


def project_morr_combat_updates(state,proof,updates):
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof,PcGroupRetreatProof
    if type(proof) is PcRetreatCoverProof:
        if proof.materiel is None:return updates  # Wound ledger settles its ordinary completion.
        from towr.domain.faith_morr_inventory_preparation_models import MorrInventoryPreparation
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrInventoryPreparation(state,proof))
            if not before.dead and before.target_id==proof.actor_id else before for before in state.morr_protections)
        return updates
    if type(proof) is PcGroupRetreatProof:
        from towr.domain.injury_models import CharacterInjuryState,WoundRestrictionEffect,WoundRestriction
        from towr.domain.faith_morr_test_models import MorrTestConsumption
        def extend(before):
            if before.dead or type(before.state) is not CharacterInjuryState:return before
            for actor,request,result in proof.tests:
                if actor==before.target_id and any(type(effect) is WoundRestrictionEffect
                        and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for effect in before.state.active_wound_effects):
                    before=append_morr_mortality(before,MorrTestConsumption(actor,before.state,request,result))
            return before
        updates['morr_protections']=tuple(extend(before) for before in state.morr_protections)
        return updates
    from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
    if type(proof) is PcOngoingBattleEndProof and 'morr_protections' in updates:
        # Ageing expiry already records its exact mortality receipt in the projector.
        return updates
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_spectral_steed_models import PcSpectralMountProof
    if type(proof) is PcSpectralMountProof:
        from towr.domain.faith_morr_recover_models import MorrStandardRecover
        from towr.domain.pc_actor_models import pc_actor_character_body
        def extend(before):
            if before.dead or before.target_id != proof.actor_id:
                return before
            facts = pc_actor_character_body(state,proof.actor_id).body_facts if type(before.state) is CharacterInjuryState else ()
            receipt = MorrStandardRecover(before.target_id,before.state,proof.result,body_facts=facts)
            return append_morr_mortality(before,receipt) if receipt.state != before.state else before
        updates['morr_protections'] = tuple(extend(before) for before in state.morr_protections)
        return updates
    from towr.domain.pc_vampire_models import PcVampireFeedingProof,vampire_feeding_morr_receipt
    if type(proof) is PcVampireFeedingProof:
        receipt=vampire_feeding_morr_receipt(state,proof)
        if receipt is not None:
            updates['morr_protections']=tuple(append_morr_mortality(before,receipt)
                if not before.dead and before.target_id==proof.actor_id else before
                for before in state.morr_protections)
        return updates
    from towr.domain.pc_vitae_models import MorrVitaeTreatment, PcVitaeProof
    if type(proof) is PcVitaeProof:
        updates['morr_protections'] = tuple(
            append_morr_mortality(before, MorrVitaeTreatment(state, proof))
            if not before.dead and before.target_id == proof.item.caster_id else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_steer_clear_models import PcSteerClearProof
    if type(proof) is PcSteerClearProof:
        from towr.domain.faith_morr_steer_clear_models import MorrSteerClear
        updates['morr_protections'] = tuple(append_morr_mortality(before,MorrSteerClear(state,proof))
            if not before.dead and before.target_id == proof.passenger_id else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_distraction_models import PcDistractEnded,PcDistractProof,PcDistractRecovery
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_investigation_models import PcInvestigationProof
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
    if type(proof) in (PcDistractEnded,PcDistractProof,PcGroupDistractProof,PcCoolerHeadsActionProof,PcDistractRecovery,PcInvestigationProof,PcCrystalBallProof):
        from towr.domain.faith_morr_distraction_models import MorrDistraction
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        view = MorrPhysicalView(state,updates)
        updates['morr_protections'] = tuple(
            append_morr_mortality(before,MorrDistraction(state,proof,before.target_id))
            if not before.dead and pc_actor_injury(view,before.target_id) != before.state else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_riposte_models import PcRiposteProof, PcRiposteProfileAck, riposte_mortality
    if type(proof) in (PcRiposteProof, PcRiposteProfileAck):
        return riposte_mortality(state, proof, updates)
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    if type(proof) is PcConditionRecoverProof:
        from towr.domain.faith_morr_vow_models import MorrConditionRecovery
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        view = MorrPhysicalView(state,updates)
        updates['morr_protections'] = tuple(
            append_morr_mortality(before,MorrConditionRecovery(state,proof,before.target_id))
            if not before.dead and before.target_id in (proof.actor_id,proof.target_id)
            and pc_actor_injury(view,before.target_id) != before.state else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_interceptor_models import INTERCEPTOR_PROOFS
    from towr.domain.pc_interceptor_movement_models import INTERCEPTOR_MOVEMENT_PROOFS
    if type(proof) in (*INTERCEPTOR_PROOFS,*INTERCEPTOR_MOVEMENT_PROOFS):return updates
    from towr.domain.pc_enchanted_drinks_models import PcWhisperRecoverProof, PcEnchantedDrinkProof, MorrEnchantedDrink
    from towr.domain.pc_silver_horn_models import SILVER_HORN_PROOFS, PcSilverHornEndProof, PcSilverHornEffectProof, MorrSilverHorn
    if type(proof) in SILVER_HORN_PROOFS:
        if type(proof) is PcSilverHornEndProof or type(proof) is PcSilverHornEffectProof and proof.segment is not None:return updates
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_injury
        view=MorrPhysicalView(state,updates)
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrSilverHorn(state,proof))
            if not before.dead and before.target_id==proof.actor_id and pc_actor_injury(view,proof.actor_id)!=before.state else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_gauntlet_models import PcGauntletChallengeProof,PcGauntletPickupProof,PcGauntletEndProof
    if type(proof) is PcGauntletEndProof:return updates
    if type(proof) in (PcWhisperRecoverProof, PcEnchantedDrinkProof,PcGauntletChallengeProof,PcGauntletPickupProof):
        updates['morr_protections'] = tuple(append_morr_mortality(before, MorrEnchantedDrink(state,proof))
            if not before.dead and before.target_id == proof.actor_id and proof.before != proof.injury else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
    if type(proof) is PcGlamourweaveProof:
        from towr.domain.faith_morr_glamourweave_models import MorrGlamourweaveCondition
        updates['morr_protections']=tuple(append_morr_mortality(before,
            MorrGlamourweaveCondition(state,proof))
            if not before.dead and before.target_id==proof.attacker_id and proof.before!=proof.after else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_hatred_models import PcHatredProof
    if type(proof) is PcHatredProof:
        from towr.domain.faith_morr_hatred_models import MorrHatredConditions
        changed={row.actor_id for row in proof.changes}
        updates['morr_protections']=tuple(append_morr_mortality(before,
            MorrHatredConditions(proof,before.target_id))
            if not before.dead and before.target_id in changed else before
            for before in state.morr_protections)
        return updates
    from towr.domain.pc_hold_line_models import PcHoldLineIntentProof,PcHoldLineProof
    if type(proof) is PcHoldLineIntentProof:return updates
    if type(proof) is PcHoldLineProof:
        if proof.result is None:return updates
        from towr.domain.faith_morr_hold_line_models import MorrHoldLineRecovery
        from towr.domain.injury_models import CharacterInjuryState
        recipients=proof.result.affected_actor_ids
        def changed(before):
            if before.dead:return before
            if before.target_id in recipients:
                return append_morr_mortality(before,MorrHoldLineRecovery(proof,before.target_id))
            if before.target_id==proof.actor_id and type(before.state) is CharacterInjuryState:
                return _project_character_mortality(state,proof,updates,before)
            return before
        updates['morr_protections']=tuple(changed(before) for before in state.morr_protections)
        return updates
    from towr.domain.pc_give_ground_models import PcGiveGroundProof,PcAfterGiveGroundProof
    if type(proof) in (PcGiveGroundProof,PcAfterGiveGroundProof):
        from towr.domain.faith_morr_vow_models import MorrGiveGroundConditions
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrGiveGroundConditions(state,proof))
            if not before.dead and before.target_id==proof.actor_id else before for before in state.morr_protections)
        return updates
    from towr.domain.pc_vow_models import PcQuestingRecoveryProof,PcGrailNearMissProof
    if type(proof) in (PcQuestingRecoveryProof,PcGrailNearMissProof):
        if type(proof) is PcQuestingRecoveryProof and proof.mode!='none':
            from towr.domain.faith_morr_vow_models import MorrQuestingRecovery
            updates['morr_protections']=tuple(append_morr_mortality(before,MorrQuestingRecovery(proof))
                if not before.dead and before.target_id==proof.actor_id else before for before in state.morr_protections)
        return updates
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.faith_morr_inventory_preparation_models import (
        MorrInventoryPreparation,inventory_preparation_types,inventory_preparation_actor,
    )
    if type(proof) in inventory_preparation_types():
        actor=inventory_preparation_actor(state,proof)
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrInventoryPreparation(state,proof))
            if not before.dead and before.target_id==actor else before for before in state.morr_protections)
        return updates
    from towr.domain.faith_morr_ranged_action_models import MorrRangedAction,ranged_action_types
    if type(proof) in ranged_action_types():
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrRangedAction(state,proof))
            if not before.dead and before.target_id==proof.request.actor_id else before for before in state.morr_protections)
        return updates
    from towr.domain.faith_morr_inventory_recover_models import (
        MorrInventoryRecover,inventory_recover_types,inventory_recover_targets,
    )
    if type(proof) in inventory_recover_types():
        recipients=inventory_recover_targets(proof)
        updates['morr_protections']=tuple(append_morr_mortality(before,
            MorrInventoryRecover(state,proof,before.target_id))
            if not before.dead and before.target_id in recipients else before for before in state.morr_protections)
        return updates
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    if type(proof) is PcTerrainTraversalProof:
        from towr.domain.faith_morr_terrain_models import MorrTerrainTraversal
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrTerrainTraversal(state,proof))
            if before.target_id==proof.request.actor_id else before for before in state.morr_protections)
        return updates
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    from towr.domain.pc_beast_movement_models import PcBeastMovementProof
    from towr.domain.pc_beast_command_models import PcBeastDepartureIntentProof,PcBeastDepartureProof
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_vehicle_models import PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleBoardingProof,PcVehicleDouseProof,PcVehicleTractionControlProof,PcVehicleTractionRecoveryProof
    if type(proof) is PcVehicleDriveProof and proof.portal is not None:
        return updates  # The collective phase retained its ordered mortality and contact receipts.
    if type(proof) is PcVehicleFaultProof:
        from towr.domain.faith_morr_battlefield_models import MorrBattlefieldAction
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_injury
        view=MorrPhysicalView(state,updates)
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrBattlefieldAction(state,proof,before.target_id))
            if not before.dead and before.state!=pc_actor_injury(view,before.target_id) else before for before in state.morr_protections)
        return updates
    if type(proof) in (PcChariotControlProof,PcBattlefieldMoveProof,PcBeastMovementProof,PcBeastDepartureIntentProof,PcBeastDepartureProof,PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleBoardingProof,PcVehicleDouseProof,PcVehicleTractionControlProof,PcVehicleTractionRecoveryProof,*BATTLEFIELD_MANOEUVRE_PROOFS):
        from towr.domain.faith_morr_battlefield_models import MorrBattlefieldAction
        updates['morr_protections']=tuple(append_morr_mortality(before,MorrBattlefieldAction(state,proof))
            if before.target_id==proof.actor_id else before for before in state.morr_protections)
        return updates
    from towr.domain.pc_hold_line_models import pending_pc_hold_line_intent,_standard_result
    hold_intent=pending_pc_hold_line_intent(state)
    hold_recover=_standard_result(proof) if hold_intent is not None else None
    hold_recipients=(() if hold_recover is None else tuple(row.entity_id
        for row in hold_recover.resolution.condition_changes if row.entity_id!=hold_intent.actor_id))
    protections=[]
    for before in state.morr_protections:
        if before.dead:
            protections.append(before)
        elif before.target_id in hold_recipients:
            from towr.domain.pc_morr_body_models import morr_character_body,MorrPhysicalView
            from towr.domain.pc_actor_models import pc_actor_injury
            kwargs=({'body_facts':morr_character_body(state,before.target_id).body_facts}
                if type(before.state) is CharacterInjuryState else {})
            receipt=MorrStandardRecover(before.target_id,before.state,hold_recover,**kwargs)
            if receipt.state!=pc_actor_injury(MorrPhysicalView(state,updates),before.target_id):
                raise ValueError('Hold the Line base aid differs from its actual protected body')
            protections.append(append_morr_mortality(before,receipt))
        elif type(before.state) is CharacterInjuryState:
            protections.append(_project_character_mortality(state,proof,updates,before))
        else:
            protections.append(_project_profile_mortality(state,proof,updates,before))
    updates['morr_protections']=tuple(protections)
    from towr.domain.pc_portal_give_ground_models import pc_portal_give_ground_character_completion
    pc_portal_give_ground_character_completion(state,proof,updates)
    _price_continuing_injured_contact(state,proof,updates)
    return updates


def _miss_stagger_receipt(state,proof,protection):
    from towr.domain.pc_melee_result_models import PcAttackerStaggerProof
    if type(proof) is not PcAttackerStaggerProof:return None
    from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
    from towr.domain.faith_morr_miss_models import MorrMissStagger
    attack=latest_pc_kernel_attack(state)
    if attack.request.actor_id!=protection.target_id:return None
    return MorrMissStagger(attack.request,attack.execution,protection.state)


def _price_continuing_injured_contact(before,proof,updates):
    from towr.domain.pc_melee_result_models import PcHandDropProof
    if type(proof) is not PcHandDropProof:return
    actor=before.pending_actor_id
    if not any(contact.active and contact.activation.actor_id==actor
            for row in before.morr_protections for contact in row.current_contacts):return
    from towr.domain.pc_morr_body_models import MorrPhysicalView,morr_character_body,put_morr_body
    from towr.domain.pc_heavy_wound_models import critical_for_hand
    from towr.domain.pc_melee_models import PcTwoHandedGrip
    body=morr_character_body(MorrPhysicalView(before,updates),actor)
    if body.injury.dead:return
    injury=critical_for_hand(body,PcTwoHandedGrip.BOTH)
    if injury==body.injury:return
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.pc_faith_combat_models import faith_combat_proof_id
    from towr.domain.weapon_inventory_models import WeaponGrip
    protections=list(updates['morr_protections'])
    ledger=next((row for row in protections if row.target_id==actor),None)
    if ledger is not None:
        receipt=MorrBodyUse(faith_combat_proof_id(proof,before)+':continuing-touch',actor,ledger.state,
            MorrBodyUseKind.PROTECTION,(WeaponGrip.LEFT,WeaponGrip.RIGHT),body.body_facts)
        protections[protections.index(ledger)]=append_morr_mortality(ledger,receipt)
        updates['morr_protections']=tuple(protections)
    put_morr_body(before,updates,actor,injury=injury,terminal_body=body.terminal_body)


def _wild_price_receipt(state,proof,ledger):
    from towr.domain.pc_generated_talents import PcWildAttackProof,WildAttackBodyPrice
    if type(proof) is not PcWildAttackProof or proof.actor_id!=ledger.target_id:return None
    from towr.domain.faith_morr_talent_price_models import MorrWildAttackPrice
    return MorrWildAttackPrice(WildAttackBodyPrice(proof,ledger.state))


def _allies_in_arms_receipt(proof,ledger):
    from towr.domain.pc_melee_result_models import PcHelpProof
    if type(proof) is PcHelpProof and proof.allies_in_arms is not None and proof.allies_in_arms.target_id==ledger.target_id:
        from towr.domain.faith_morr_help_models import MorrAlliesInArms
        return append_morr_mortality(ledger,MorrAlliesInArms(proof.allies_in_arms,ledger.state))
    return ledger


def _falling_mortality(state,proof,ledger):
    from towr.domain.pc_falling_models import PcFallingProof,PcFallingAcknowledgementProof,falling_acknowledgement_source
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_disposition
    if type(proof) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof):
        actor=proof.request.actor_id
    elif type(proof) in (PcWaterHazardCompletionProof,PcIngestionCompletionProof):
        previous=next((row for row in state.history if type(row) in (PcWaterHazardProof,PcIngestionProof)
            and row.request.id==proof.source_id),None)
        if previous is None:return ledger
        actor=previous.actor_id
    elif type(proof) is PcFallingAcknowledgementProof:
        previous=falling_acknowledgement_source(state)
        if previous is None:return ledger
        actor=previous[0].actor_id
    else:return ledger
    if actor!=ledger.target_id or proof.result is None:return ledger
    if type(proof) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof) and proof.result.profile_wound is not None:
        from towr.domain.pc_falling_models import falling_forced_hazard
        hazard=proof.request.fact if type(proof) in (PcWaterHazardProof,PcIngestionProof) else falling_forced_hazard(proof.request)
        if hazard is not None and hazard.profile_defeat_disposition is not None:
            from towr.domain.faith_morr_hazard_models import MorrHazardProfileWound
            ledger=append_morr_mortality(ledger,MorrHazardProfileWound(state,proof))
        else:
            from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
            from towr.domain.faith_morr_death_models import MorrProfileWound
            result=proof.result.profile_wound
            request=ProfileWoundRequest(proof.request.id+':wound',ProfileNpcType(proof.request.target_policy.value),
                proof.request.target_injury,base_wounds=proof.result.shortfall,
                negation_options=proof.request.wound_negation_options,target_id=actor,
                living_profile_harm=proof.request.living_profile_harm)
            decisions=(*(row for member in state.source.party for row in member.defeat_decisions),
                *state.source.npc_defeat_decisions)
            decision=(next(row for row in decisions if row.target_id==actor and row.gm_approved
                and row.disposition is proof.npc_disposition)
                if result.state.defeated and result.wounds_inflicted else None)
            ledger=append_morr_mortality(ledger,MorrProfileWound(actor,request,result,decision))
    if proof.result.pending_character_wound is None and proof.result.deferred_character_wound is None:
        from towr.domain.faith_morr_falling_models import MorrFallingConditions
        ledger=append_morr_mortality(ledger,MorrFallingConditions(state,proof,ledger))
    return ledger


def _monster_breath_conditions(state,proof,ledger):
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
    from towr.domain.pc_monster_breath_models import SOPORIFIC_BREATH_RULE_ID
    if type(proof) is PcWeaponHazardProof:
        actor=proof.request.actor_id
    elif type(proof) is PcWeaponHazardCompletionProof:
        actor=proof.completion.source_request.roll.source_request.target_id
    else:return ledger
    if (actor!=ledger.target_id or SOPORIFIC_BREATH_RULE_ID not in proof.result.applied_rule_ids
            or not proof.result.condition_applications):return ledger
    from towr.domain.faith_morr_falling_models import MorrFallingConditions
    return append_morr_mortality(ledger,MorrFallingConditions(state,proof,ledger))


def _project_character_mortality(state,proof,updates,before):
    from towr.domain.pc_melee_result_models import (
        PcAttackProof,PcWoundCompletionProof,PcRecoverProof,PcHelpProof,PcTurnEndProof,PcIncapacitatedTurnEndProof,
        PcHandDropProof,PcEnduranceProof,PcBodyConsequenceProof,PcWoundChoiceProof,validate_pc_melee_source_types,
    )
    from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_morr_body_models import (
        MorrPhysicalView,morr_character_body,morr_strength,morr_independent_burden,put_morr_body,
    )
    protection=before
    from towr.domain.pc_faith_medical_models import project_faith_medical_mortality
    from towr.domain.pc_faith_music_models import project_faith_music_mortality
    protection=project_faith_medical_mortality(state,proof,updates,protection)
    protection=project_faith_music_mortality(state,proof,updates,protection)
    from towr.domain.pc_faith_ordinary_mortality import project_faith_ordinary_mortality
    protection=project_faith_ordinary_mortality(state,proof,updates,protection)
    from towr.domain.pc_scrutiny_models import project_scrutiny_mortality
    protection=project_scrutiny_mortality(state,proof,updates,protection)
    from towr.domain.pc_perception_models import project_perception_mortality
    protection=project_perception_mortality(state,proof,updates,protection)
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof
    from towr.domain.pc_prebattle_people_models import PcPrebattlePeopleProof
    from towr.domain.pc_persuade_models import PcPersuadeProof
    if type(proof) in (PcShortSizeHidingProof,PcThievingBlighterTheftProof,PcPrebattlePeopleProof,PcPersuadeProof):
        from towr.domain.faith_morr_test_models import MorrTestConsumption
        from towr.domain.injury_models import WoundRestriction, WoundRestrictionEffect
        for actor, request, result in proof.tests:
            if actor == protection.target_id and any(type(effect) is WoundRestrictionEffect
                    and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                    for effect in protection.state.active_wound_effects):
                protection = append_morr_mortality(protection,
                    MorrTestConsumption(actor, protection.state, request, result))
        if type(proof) in (PcShortSizeHidingProof,PcPersuadeProof) and proof.actor_id == protection.target_id:
            from towr.domain.faith_morr_body_use_models import MorrBodyUse, MorrBodyUseKind
            body = morr_character_body(state, protection.target_id)
            protection = append_morr_mortality(protection, MorrBodyUse(proof.id+':body-use',
                protection.target_id, protection.state, MorrBodyUseKind.IMPROVISE if type(proof) is PcPersuadeProof else MorrBodyUseKind.MANOEUVRE, (),body.body_facts))
    protection=_project_potion_sunset_mortality(state,proof,updates,protection)
    from towr.domain.pc_faith_npc_effect_models import project_faith_npc_effect_mortality
    protection=project_faith_npc_effect_mortality(state,proof,updates,protection)
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    if type(proof) in (PcBrokenMoveProof,PcBrokenRunProof) and proof.actor_id==before.target_id:
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        from towr.domain.pc_faith_combat_models import faith_combat_proof_id
        moved_body=morr_character_body(state,before.target_id)
        protection=append_morr_mortality(protection,MorrBodyUse(
            faith_combat_proof_id(proof,state)+':movement-body-use',before.target_id,
            protection.state,MorrBodyUseKind.MOVEMENT if type(proof) is PcBrokenMoveProof
                else MorrBodyUseKind.MANOEUVRE,(),moved_body.body_facts))
    from towr.domain.pc_faith_casting_models import project_faith_casting_mortality
    protection=project_faith_casting_mortality(state,proof,updates,protection)
    from towr.domain.pc_faith_cleaving_models import project_faith_cleaving_mortality
    protection=project_faith_cleaving_mortality(state,proof,updates,protection)
    wild=_wild_price_receipt(state,proof,protection)
    if wild is not None:protection=append_morr_mortality(protection,wild)
    miss=_miss_stagger_receipt(state,proof,protection)
    if miss is not None:protection=append_morr_mortality(protection,miss)
    target=protection.target_id
    body=morr_character_body(state,target)
    view=MorrPhysicalView(state,updates)
    def consumed_test(request,result,glorious):
        nonlocal protection
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
        if request is not None and any(type(effect) is WoundRestrictionEffect
                and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in protection.state.active_wound_effects):
            from towr.domain.faith_morr_test_models import MorrTestConsumption
            actual_request=(glorious.test if glorious is not None
                and glorious.previous_state.actor_id==target else request)
            protection=append_morr_mortality(protection,MorrTestConsumption(target,protection.state,
                actual_request,result))
    from towr.domain.pc_hold_line_models import PcHoldLineProof
    if type(proof) is PcHoldLineProof and proof.result is not None and proof.actor_id==target:
        consumed_test(proof.request.leadership_test,proof.result.leadership,proof.glorious)
    if type(proof) in pc_kernel_attack_types():
        attack=proof.request.kernel_request.attack;result=proof.execution.resolution.attack
        if proof.request.actor_id==target and getattr(proof.weapon_intent,'vehicle_animal',None) is None:
            consumed_test(attack.attacker_test,result.attacker_test,proof.glorious)
        elif proof.request.target_id==target:
            consumed_test(attack.defender_test,result.defender_test,
                getattr(proof,'defender_glorious',None) or proof.glorious)
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        from towr.domain.pc_faith_combat_models import faith_combat_proof_id
        attacking=proof.request.actor_id==target
        defending=proof.request.target_id==target and attack.defender_test is not None
        if attacking or defending:
            use=proof.weapon_intent.attack_use if attacking else proof.weapon_intent.protection_use
            protection=append_morr_mortality(protection,MorrBodyUse(
                faith_combat_proof_id(proof,state)+':body-use:'+target,target,protection.state,
                MorrBodyUseKind.ATTACK if attacking else MorrBodyUseKind.PROTECTION,
                () if use is None else use.used_hands,body.body_facts))
        if proof.request.target_id==target:
            from towr.domain.faith_morr_attack_conditions_models import MorrAttackConditions,MorrAttackConditionsPhase
            impact=proof.execution.resolution
            pending_wound=impact.pending_character_wound
            candidate=(impact.target_state if pending_wound is None else pending_wound.source_request.wound.state)
            if candidate.conditions!=protection.state.conditions:
                phase=(MorrAttackConditionsPhase.AFTER_IMPACT if pending_wound is None
                    else MorrAttackConditionsPhase.BEFORE_WOUND)
                protection=append_morr_mortality(protection,MorrAttackConditions(
                    proof.request.kernel_request,impact,protection.state,phase))
    if type(proof) is PcHelpProof and proof.request.actor_id==target:
        consumed_test(proof.request.help_test,proof.execution.help_test_result,proof.glorious)
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        protection=append_morr_mortality(protection,MorrBodyUse(
            proof.request.id+':body-use',target,protection.state,MorrBodyUseKind.HELP,
            () if proof.weapon_use is None else proof.weapon_use.used_hands,body.body_facts))
    from towr.domain.pc_oath_models import PcLadyPrayerProof
    if type(proof) is PcLadyPrayerProof and proof.result.blessing.actor_id==target:
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        protection=append_morr_mortality(protection,MorrBodyUse(
            proof.result.source_request.id+':body-use',target,protection.state,MorrBodyUseKind.PRAYER,(),body.body_facts))
    from towr.domain.pc_falling_models import PcFallingProof,PcFallingAcknowledgementProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_disposition
    if type(proof) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof) and proof.request.actor_id==target and proof.test is not None:
        consumed_test(proof.request.avoidance_test,proof.test,proof.glorious)
    protection=_falling_mortality(state,proof,protection)
    protection=_allies_in_arms_receipt(proof,protection)
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    if type(proof) is PcWeaponHazardProof and proof.request.actor_id==target:
        consumed_test(proof.request.avoidance_test,proof.test,proof.glorious)
    protection=_monster_breath_conditions(state,proof,protection)
    from towr.domain.pc_magic_models import PcNpcMagicRecoverProof
    if type(proof) is PcExtinguishProof and proof.request.actor_id==target:
        from towr.domain.faith_morr_fire_models import MorrFireRecovery
        consumed_test(proof.request.choice.test,proof.result.resolution.test_result,proof.glorious)
        protection=append_morr_mortality(protection,MorrFireRecovery(target,protection.state,proof.result))
    if type(proof) is PcWeaponSwapProof and proof.actor_id==target:
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        from towr.domain.pc_weapon_inventory import pc_weapon_swap_hands
        hands=pc_weapon_swap_hands(proof)
        if hands:
            protection=append_morr_mortality(protection,MorrBodyUse(
                proof.action_id+':equipment-body-use',target,protection.state,MorrBodyUseKind.EQUIPMENT,
                hands,body.body_facts))
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    if type(proof) is PcNpcShieldRecoverProof and proof.actor_id==target:
        from towr.domain.faith_morr_body_use_models import MorrNpcShieldRecovery
        protection=append_morr_mortality(protection,MorrNpcShieldRecovery(state.source.id,proof))
    if type(proof) is PcNpcRangedReloadProof and proof.request.actor_id==target:
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        from towr.domain.weapon_inventory_models import WeaponGrip
        protection=append_morr_mortality(protection,MorrBodyUse(proof.request.id+':body-use',target,
            protection.state,MorrBodyUseKind.RELOAD,(WeaponGrip.LEFT,WeaponGrip.RIGHT),body.body_facts))
        consumed_test(proof.request.dexterity_test,proof.result.exacting.test_result,None)
    if state.pending_actor_id==target and type(proof) is PcEnduranceProof:
        from towr.domain.faith_morr_wound_follow_up_models import MorrWoundEndurance
        consumed_test(proof.test_request,proof.test,proof.glorious)
        actual_request=proof.test_request if proof.glorious is None else proof.glorious.test
        protection=append_morr_mortality(protection,MorrWoundEndurance(target,protection.state,
            proof.request,actual_request,proof.test,proof.result))
    elif state.pending_actor_id==target and type(proof) is PcWoundChoiceProof:
        from towr.domain.faith_morr_wound_follow_up_models import MorrWoundChoice
        from towr.domain.pc_faith_combat_models import faith_combat_proof_id
        protection=append_morr_mortality(protection,MorrWoundChoice(
            faith_combat_proof_id(proof,state),target,protection.state,proof.result))
    elif state.pending_actor_id==target and type(proof) in (PcHandDropProof,PcBodyConsequenceProof):
        from towr.domain.faith_morr_wound_follow_up_models import MorrBodyConsequence
        from towr.domain.pc_faith_combat_models import faith_combat_proof_id
        from towr.domain.talent_actor_models import actor_acquired_talents
        protection=append_morr_mortality(protection,MorrBodyConsequence(faith_combat_proof_id(proof,state),
            body,proof,morr_strength(state,target),
            morr_independent_burden(state,body), talents=actor_acquired_talents(state,target)))
    elif type(proof) is PcWoundCompletionProof and state.pending_actor_id==target:
        from towr.domain.pc_hit_condition_models import morr_attack_wound_sources
        protection=append_morr_mortality(protection,MorrCharacterWound(proof.completion,
            **morr_attack_wound_sources(state,proof.completion.source_request.roll)))
    elif type(proof) in (PcRecoverProof,PcNpcChampionRecoverProof,PcNpcMagicRecoverProof):
        execution=proof.execution if type(proof) is PcNpcMagicRecoverProof else proof.result
        request=execution.source_request
        choice=request.choice
        recipients={request.actor_id,*(row.entity_id for row in
            (getattr(choice,'staggered_target',None),getattr(choice,'prone_target',None)) if row is not None)}
        if target in recipients:
            kwargs={'body_facts':body.body_facts}
            if request.actor_id==target and choice.object_interaction is not None:
                from towr.domain.talent_actor_models import actor_acquired_talents
                member=morr_character_body(view,target)
                kwargs.update(inventory_before=body.weapon_inventory,
                    inventory_after=member.weapon_inventory,strength=morr_strength(state,target),
                    independent_conditions=morr_independent_burden(state,member),talents=actor_acquired_talents(state,target))
            receipt=MorrStandardRecover(target,protection.state,execution,**kwargs)
            projected=morr_character_body(view,target).injury
            if receipt.state!=projected:
                raise ValueError('native Recover body price needs its actual mortality continuation')
            validate_pc_melee_source_types(projected,receipt.state)
            protection=append_morr_mortality(protection,receipt)
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    patient_end=(type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBeastTurnEndProof)
        and state.round_state.active_turn.actor_id==target)
    if patient_end:
        if proof.critical is not None:
            consumed_test(proof.critical.test_request,proof.critical.result.test,proof.critical.glorious)
            protection=append_morr_mortality(protection,MorrCriticalTest(proof.critical.result))
        member=body
        if any(row.deadline_round==state.round_state.round_number for row in member.timed_wounds):
            from towr.domain.pc_heavy_turn_projection import pc_wound_expiry_independent_conditions
            from towr.domain.turn_models import CombatTurnEndRequest
            from towr.domain.faith_morr_expiry_models import MorrActionlessWoundExpiry,MorrWoundEffectExpiry
            closing=CombatTurnEndRequest(proof.result.request_id,state.round_state,target)
            if target in state.source.pc_activation_order:
                independent=pc_wound_expiry_independent_conditions(state,target)
            else:
                from towr.domain.pc_npc_champion_models import npc_champion_expiry_independent_conditions
                independent=npc_champion_expiry_independent_conditions(state,target)
            if type(proof) is PcIncapacitatedTurnEndProof:
                expiry=MorrActionlessWoundExpiry(target,protection.state,member.terminal_body,
                    member.timed_wounds,closing,proof.result,independent,
                    critical_result=None if proof.critical is None else proof.critical.result)
            else:
                from towr.domain.wound_expiry_models import WoundEffectExpiryRequest,resolve_wound_effect_expiry
                expiry=MorrWoundEffectExpiry(resolve_wound_effect_expiry(WoundEffectExpiryRequest(
                    proof.result.request_id+':wound-expiry',target,protection.state,member.timed_wounds,
                    closing,proof.result,independent_conditions=independent)))
            protection=append_morr_mortality(protection,expiry)
    # Pending table rolls still own their real Fate window and provisional
    # body. They are committed to mortality only by their actual completion.
    pending=updates.get('pending_wound',state.pending_wound)
    pending_actor=updates.get('pending_actor_id',state.pending_actor_id)
    if pending is not None and pending_actor==target:
        if pending.source_request.wound.state!=protection.state:
            raise ValueError('native pre-Wound Test/hand price needs its actual mortality continuation')
    if pending is None or pending_actor!=target:
        projected=morr_character_body(view,target).injury
        if patient_end and proof.critical is not None:
            # Only death confirmation differs from the same ordinary Critical
            # result. Expiry is then applied to the actually protected body.
            projected=replace(projected,dead=protection.state.dead)
        if type(proof) in (PcFallingAcknowledgementProof,PcWaterHazardCompletionProof,PcIngestionCompletionProof):
            projected=replace(projected,dead=protection.state.dead)
        from towr.domain.pc_medical_models import PcMedicalRiskProof
        if type(proof) is PcMedicalRiskProof and proof.result.source_request.surgery.source_request.target_id==target:
            projected=replace(projected,dead=protection.state.dead)
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        if (type(proof) is PcMagicEffectProof and proof.task.target_id == target
                and proof.task.kind is PcMagicTaskKind.DESTROY_UNDEAD):
            projected = replace(projected, dead=protection.state.dead)
        if type(proof) is not PcWoundCompletionProof and projected!=protection.state:
            raise ValueError('native patient body transition lacks its actual mortality receipt: '+type(proof).__name__)
        put_morr_body(state,updates,target,injury=protection.state,terminal_body=protection.terminal_wounds)
    return protection


def _project_profile_mortality(state,proof,updates,protection):
    from towr.domain.pc_melee_result_models import PcAttackProof,PcProfileWoundProof
    from towr.domain.faith_morr_death_models import MorrProfileWound
    from towr.domain.pc_faith_casting_models import project_faith_casting_mortality
    from towr.domain.pc_faith_medical_models import project_faith_medical_mortality
    from towr.domain.pc_faith_music_models import project_faith_music_mortality
    protection=project_faith_medical_mortality(state,proof,updates,protection)
    protection=project_faith_music_mortality(state,proof,updates,protection)
    protection=_project_potion_sunset_mortality(state,proof,updates,protection)
    from towr.domain.pc_faith_npc_effect_models import project_faith_npc_effect_mortality
    protection=project_faith_npc_effect_mortality(state,proof,updates,protection)
    from towr.domain.pc_profile_critical_models import PcMountedProfileCriticalProof
    if type(proof) is PcMountedProfileCriticalProof and proof.request.actor_id==protection.target_id:
        from towr.domain.faith_morr_profile_critical_models import MorrProfileCriticalTest
        protection=append_morr_mortality(protection,MorrProfileCriticalTest(proof.result))
    from towr.domain.pc_melee_result_models import PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    if (type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof,PcCompanionWaitProof,PcBeastTurnEndProof)
            and state.round_state.active_turn.actor_id==protection.target_id and proof.critical is not None):
        from towr.domain.faith_morr_profile_critical_models import MorrProfileCriticalTest
        protection=append_morr_mortality(protection,MorrProfileCriticalTest(proof.critical.result))
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof,PcNpcDrownedDistractionSource
    if type(proof) is PcNpcDistractionExpiredProof and proof.source.actor_id==protection.target_id:
        from towr.domain.pc_bilocation_combat import current_bilocation_target,surviving_bilocation_target
        if proof.body is None or proof.body==(current_bilocation_target(state,proof.source.actor_id)
                or surviving_bilocation_target(state,proof.source.actor_id)):
            if type(proof.source) is PcNpcDrownedDistractionSource:
                from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedDistractionExpiry
                protection=append_morr_mortality(protection,MorrDrownedDistractionExpiry(state,proof))
            else:
                from towr.domain.faith_morr_distraction_models import MorrNpcDistractionExpiry
                protection=append_morr_mortality(protection,MorrNpcDistractionExpiry(state,proof))
    protection=project_faith_casting_mortality(state,proof,updates,protection)
    from towr.domain.pc_faith_cleaving_models import project_faith_cleaving_mortality
    protection=project_faith_cleaving_mortality(state,proof,updates,protection)
    protection=_falling_mortality(state,proof,protection)
    protection=_allies_in_arms_receipt(proof,protection)
    wild=_wild_price_receipt(state,proof,protection)
    if wild is not None:protection=append_morr_mortality(protection,wild)
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldRecoverProof
    if type(proof) is PcBattlefieldRecoverProof and proof.actor_id==protection.target_id:
        protection=append_morr_mortality(protection,MorrStandardRecover(
            protection.target_id,protection.state,proof.result))
    from towr.domain.pc_magic_models import PcNpcMagicRecoverProof,PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    if type(proof) is PcNpcMagicRecoverProof and proof.request.actor_id==protection.target_id:
        protection=append_morr_mortality(protection,MorrStandardRecover(
            protection.target_id,protection.state,proof.execution))
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    if type(proof) is PcNpcShieldRecoverProof and proof.actor_id==protection.target_id:
        from towr.domain.faith_morr_body_use_models import MorrNpcShieldRecovery
        protection=append_morr_mortality(protection,MorrNpcShieldRecovery(state.source.id,proof))
    if (type(proof) is PcMagicEffectProof and proof.task.target_id == protection.target_id
            and proof.task.kind in (PcMagicTaskKind.DEATH, PcMagicTaskKind.DESTROY_UNDEAD)):
        # A direct fatal effect keeps the Profile result of its mortality witness.
        from towr.domain.pc_actor_models import pc_actor_npc_update
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        updates.update(pc_actor_npc_update(MorrPhysicalView(state,updates),protection.target_id,injury=protection.state))
    miss=_miss_stagger_receipt(state,proof,protection)
    if miss is not None:protection=append_morr_mortality(protection,miss)
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    if type(proof) is PcWeaponHazardProof and proof.request.actor_id==protection.target_id:
        result=proof.result.profile_wound
        if result is not None:
            from towr.domain.injury_models import ProfileWoundRequest,ProfileNpcType
            request=ProfileWoundRequest(proof.request.id+':wound',ProfileNpcType(proof.request.target_policy.value),
                proof.request.target_injury,base_wounds=proof.result.shortfall,
                negation_options=proof.request.wound_negation_options,target_id=protection.target_id)
            decisions=(*(row for member in state.source.party for row in member.defeat_decisions),*state.source.npc_defeat_decisions)
            decision=(next(row for row in decisions if row.target_id==protection.target_id
                and row.gm_approved and row.disposition is proof.npc_disposition) if result.state.defeated else None)
            from towr.domain.pc_unsteady_models import UNSTEADY_RULE_ID
            if (decision is None and result.state.defeated
                    and proof.request.exposure.rule_id == UNSTEADY_RULE_ID and proof.npc_disposition is not None):
                from towr.domain.minion_defeat_models import MinionDefeatDecision
                fall = next(row for row in state.unsteady_falls if row.event_id == proof.request.event_id)
                decision = MinionDefeatDecision(fall.reactor_id,protection.target_id,proof.npc_disposition,True)
            from towr.domain.pc_weapon_area_models import weapon_hazard_attack_wound_source
            primary=(state,proof) if result.wounds_inflicted and weapon_hazard_attack_wound_source(state,proof) else None
            protection=append_morr_mortality(protection,MorrProfileWound(protection.target_id,request,result,
                decision,blast_source=primary))
    protection=_monster_breath_conditions(state,proof,protection)
    if type(proof) is PcExtinguishProof and proof.request.actor_id==protection.target_id:
        from towr.domain.faith_morr_fire_models import MorrFireRecovery
        protection=append_morr_mortality(protection,MorrFireRecovery(protection.target_id,protection.state,proof.result))
    if type(proof) in pc_kernel_attack_types() and proof.request.target_id==protection.target_id:
        resolution=proof.execution.resolution
        result=resolution.profile_wound
        if result is not None:
            from towr.rules.kernel import profile_wound_request_for_kernel
            from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
            request=profile_wound_request_for_kernel(proof.request.kernel_request,resolution)
            from towr.domain.faith_morr_attack_conditions_models import MorrAttackConditions,MorrAttackConditionsPhase
            if request.living_profile_harm is None and request.state.conditions!=protection.state.conditions:
                protection=append_morr_mortality(protection,MorrAttackConditions(
                    proof.request.kernel_request,resolution,protection.state,MorrAttackConditionsPhase.BEFORE_WOUND))
            decision=pc_profile_wound_decision(state,proof) if result.state.defeated and result.wounds_inflicted>0 else None
            protection=append_morr_mortality(protection,MorrProfileWound(
                protection.target_id,request,result,decision))
        if resolution.target_state.conditions!=protection.state.conditions:
            from towr.domain.faith_morr_attack_conditions_models import MorrAttackConditions,MorrAttackConditionsPhase
            protection=append_morr_mortality(protection,MorrAttackConditions(
                proof.request.kernel_request,resolution,protection.state,MorrAttackConditionsPhase.AFTER_IMPACT))
    from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
    if type(proof) is PcMonstrosityReactionProof and proof.request.source.target_id==protection.target_id:
        from towr.rules.monstrosity_reaction_resolution import reaction_wound_request
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        result=proof.result.profile_wound
        if result is not None:
            attack=latest_pc_kernel_attack(state,kernel_request_id=proof.request.source.resolution_id)
            decision=pc_profile_wound_decision(state,attack) if result.state.defeated and result.wounds_inflicted else None
            protection=append_morr_mortality(protection,MorrProfileWound(protection.target_id,
                reaction_wound_request(proof.request),result,decision))
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    projected=pc_actor_injury(MorrPhysicalView(state,updates),protection.target_id)
    if type(proof) is PcProfileWoundProof and projected!=protection.state:
        from towr.domain.faith_morr_profile_ack_models import MorrProfileAcknowledgement
        receipt=MorrProfileAcknowledgement(state,proof)
        if receipt.target_id==protection.target_id:
            protection=append_morr_mortality(protection,receipt)
    if projected!=protection.state:
        raise ValueError('native Profile body transition lacks its actual mortality receipt')
    return protection


def sync_morr_native_death(before,updates):
    """Synchronise committed bodies before constructing a native battle frame."""
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_morr_body_models import MorrPhysicalView,morr_character_body,put_morr_body
    from towr.domain.pc_profile_critical_models import pc_critical_kept_alive
    protections=updates.get('morr_protections',before.morr_protections)
    clock=updates.get('round_state',before.round_state)
    pending=updates.get('pending_wound',before.pending_wound)
    pending_actor=updates.get('pending_actor_id',before.pending_actor_id)
    from towr.domain.pc_morr_observation_models import _departed_morr_archive,_archived_departed_morr_ledger
    departed_ids,archived=_departed_morr_archive(MorrPhysicalView(before,updates))
    synced=[]
    for protection in protections:
        target=protection.target_id
        if _archived_departed_morr_ledger(protection,departed_ids,archived):
            synced.append(protection)
            continue
        if pending is not None and pending_actor==target:
            synced.append(protection)
            continue
        if type(protection.state) is CharacterInjuryState:
            from towr.domain.pc_terminal_equipment_models import project_terminal_equipment
            view=MorrPhysicalView(before,updates)
            from towr.domain.pc_terminal_body_models import retain_returned_body
            previous_body=morr_character_body(view,target)
            body=replace(previous_body,injury=protection.state,
                terminal_body=retain_returned_body(previous_body,protection.terminal_wounds))
            equipment=project_terminal_equipment(view,body)
            body=replace(body,**equipment.member_updates)
            for receipt in (equipment.carrying,equipment.clutch):
                if receipt is not None:protection=append_morr_mortality(protection,receipt)
            body=replace(body,injury=protection.state)
            if target in before.source.pc_activation_order:
                updates['party']=tuple(body if row.actor_id==target else row for row in view.party)
            else:
                from towr.domain.pc_npc_champion_models import npc_champion_updates
                updates.update(npc_champion_updates(view,target,body=body))
            updates.update(equipment.state_updates)
        else:
            put_morr_body(before,updates,target,injury=protection.state)
        synced.append(protection)
        active=clock.active_turn is not None and clock.active_turn.actor_id==target
        excluded=clock.excluded_turn_entity_ids
        present=target in tuple(row.entity_id for row in clock.participants)
        if protection.dead and present and not active and target not in (*clock.completed_turn_entity_ids,*excluded):
            clock=replace(clock,excluded_turn_entity_ids=(*excluded,target))
        elif (not protection.dead and target in excluded and target not in before.round_state.excluded_turn_entity_ids
                and (type(protection.state) is CharacterInjuryState or
                    pc_critical_kept_alive(MorrPhysicalView(before,updates),target))):
            # Undo only the provisional exclusion from this just-validated
            # Wound completion; never reintroduce a previously excluded actor.
            clock=replace(clock,excluded_turn_entity_ids=tuple(actor for actor in excluded if actor!=target))
    updates['morr_protections']=tuple(synced)
    updates['round_state']=clock
    return updates


def settle_morr_contacts(before,proof,updates,*,_portal_phase_id=None):
    """Resolve death/contact dependencies monotonically, before materialization.

    A protected priest can maintain another patient's contact. Project all
    bodies first, then observe all contacts against the same proposed bodies;
    repeat only while an actual change propagates through that finite bank.
    """
    from towr.domain.pc_morr_observation_models import _observe_morr_contacts
    limit=2+sum(len(row.current_contacts) for row in updates.get('morr_protections',before.morr_protections))
    history=updates.get('history',before.history)
    if _portal_phase_id is None and (not history or history[-1]!=proof):history=(*history,proof)
    for _ in range(limit):
        sync_morr_native_death(before,updates)
        old=updates.get('morr_protections',before.morr_protections)
        current=_observe_morr_contacts(before,proof,updates.get('faith_actors',before.faith_actors),old,
            battlefield=updates.get('battlefield',before.battlefield),
            physical_party=updates.get('party',before.party),physical_enemies=updates.get('enemies',before.enemies),
            physical_champions=updates.get('npc_champions',before.npc_champions),physical_history=history,
            physical_summons=updates.get('summons',before.summons),
            physical_reinforcements=updates.get('reinforcements',before.reinforcements),
            physical_pending_wound=updates.get('pending_wound',before.pending_wound),
            physical_pending_actor=updates.get('pending_actor_id',before.pending_actor_id),
            _portal_phase_id=_portal_phase_id)
        updates['morr_protections']=current
        if current==old:return sync_morr_native_death(before,updates)
    raise ValueError('Morr contact dependency did not reach its finite mortality settlement')

def _project_potion_sunset_mortality(state,proof,updates,protection):
    """The clock owns expiry; record only the resulting real burden change."""
    from towr.domain.turn_models import CombatRoundAdvanceResult
    from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
    if type(proof) not in (CombatRoundAdvanceResult,PcSpellRoundAdvanceProof):
        return protection
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.condition_models import Condition
    after = pc_actor_injury(MorrPhysicalView(state,updates),protection.target_id)
    if (after.conditions.has(Condition.BURDENED)
            and not protection.state.conditions.has(Condition.BURDENED)):
        from towr.domain.faith_morr_potion_models import MorrPotionSunset
        return append_morr_mortality(protection,MorrPotionSunset(state,proof,protection.target_id))
    return protection
