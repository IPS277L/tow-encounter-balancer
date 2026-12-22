"""Ordered mandatory receipt, physical and equipment projections; no execution."""

from dataclasses import replace
from towr.domain._pc_projection_common import _inventory_conditions, _same
from towr.domain.pc_aim_models import (
    PcAimConsumptionProof,
    expected_pc_aim_consumption,
    project_pc_aim_step,
)
from towr.domain.pc_briarroot_weapon_models import (
    PcBriarrootWeaponDropProof,
    apply_briarroot_weapon_drop,
    expected_briarroot_weapon_loss,
)
from towr.domain.pc_demigryph_models import PcDemigryphIntentProof, expected_pc_demigryph_intent
from towr.domain.pc_falling_models import (
    PcFallingAcknowledgementProof,
    PcFallingProof,
    expected_pc_falling_request,
    falling_acknowledgement_source,
    project_pc_falling_step,
)
from towr.domain.pc_magic_models import consume_magic_modifiers
from towr.domain.pc_melee_result_models import _ready, pc_melee_action_id
from towr.domain.pc_mount_models import PcDismountProof, expected_pc_dismount, updated_pc_mounts
from towr.domain.pc_npc_aim_models import (
    PcNpcAimConsumptionProof,
    expected_npc_aim_consumption,
    project_npc_aim_step,
)
from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment

def project_pc_priority_step(state,proof,materialize,delegate):
    """Settle the first applicable mandatory family before ordinary guards."""
    for projector in (_project_completed_receipts,_project_physical_consequences,_project_bound_equipment):
        projected=projector(state,proof,materialize,delegate)
        if projected is not None:
            return projected
    return None


def _project_completed_receipts(state,proof,materialize,delegate):
    from towr.domain.pc_justice_models import pc_justice_empty_turn
    from towr.domain.pc_melee_result_models import PcIncapacitatedTurnEndProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
    if type(proof) in (PcIncapacitatedTurnEndProof,PcWeaponHazardProof,PcWeaponHazardCompletionProof) and pc_justice_empty_turn(state):
        return None  # No voluntary medical/equipment preparation for this turn.
    # These receipts only settle the completed action's one-use Aim. They
    # precede its physical consequences and do not roll or spend an action.
    if type(proof) is PcAimConsumptionProof:
        return delegate(project_pc_aim_step,state,proof)
    if type(proof) is PcNpcAimConsumptionProof:
        return delegate(project_npc_aim_step,state,proof)
    from towr.domain.pc_grimoire_models import (PcGrimoireEquipmentProof,PcGrimoireRecoverProof,
        project_grimoire_equipment,project_grimoire_recover,grimoire_cast_selected,expected_grimoire_preparation,
        grimoire_uses_selected_lore)
    if type(proof) in (PcGrimoireEquipmentProof,PcGrimoireRecoverProof):
        _ready(state)
        updates=(project_grimoire_equipment(state,proof) if type(proof) is PcGrimoireEquipmentProof
            else project_grimoire_recover(state,proof))
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,updates))
    from towr.domain.turn_models import CombatActionSlotResult
    if (type(proof) is CombatActionSlotResult and grimoire_cast_selected(state)
            and grimoire_uses_selected_lore(state,state.round_state.active_turn.actor_id)
            and expected_grimoire_preparation(state) is not None):
        raise ValueError('Casting must prepare its actual physical grimoire before reserving the ordinary action')
    from towr.domain.pc_medical_models import (MEDICAL_PROOFS,pending_medical_work,
        PcMedicalTreatmentProof,PcMedicalSurgeryProof)
    medical=pending_medical_work(state)
    if medical is not None or type(proof) in MEDICAL_PROOFS:
        if type(proof) not in MEDICAL_PROOFS:
            raise ValueError('actual medical treatment, surgeon Recall or surgery risk must finish before continuation')
        if type(proof) in (PcMedicalTreatmentProof,PcMedicalSurgeryProof):
            _ready(state)
            from towr.domain.pc_medical_tactics import committed_medical_intent,MedicalActionKind
            intent=committed_medical_intent(state)
            surgery=type(proof) is PcMedicalSurgeryProof
            target=(proof.request.target_id if surgery else proof.request.target_id)
            sequence=(proof.request.wound_sequence if surgery else proof.request.recover.choice.wound_sequence)
            if (intent is None or intent.choice.pickup_tool or intent.choice.target_id!=target
                    or intent.choice.wound_sequence!=sequence
                    or (intent.choice.kind is MedicalActionKind.SURGERY)!=surgery):
                raise ValueError('medical action must retain its committed patient, Wound and kind')
        from towr.domain._pc_medical_projection import project_medical_step
        updates=project_medical_step(state,proof)
        updates.setdefault('magic_modifiers',consume_magic_modifiers(state.magic_modifiers,proof))
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,updates))
    from towr.domain.pc_medical_tactics import (PcMedicalIntentProof,committed_medical_intent,medical_actions)
    from towr.domain.pc_medical_equipment_models import (PcMedicalEquipmentProof,PcMedicalToolRecoverProof,
        project_medical_equipment,project_medical_tool_recover,expected_medical_preparation)
    if type(proof) is PcMedicalIntentProof:
        _ready(state)
        turn=state.round_state.active_turn
        if (turn is None or turn.action_slots or committed_medical_intent(state) is not None
                or proof.actor_id!=turn.actor_id or proof.action_id!=pc_melee_action_id(state,turn.actor_id)
                or proof.choice not in medical_actions(state,turn.actor_id)):
            raise ValueError('medical commitment must retain a real attainable action, patient and Wound')
        replace(proof)
        return materialize(history=(*state.history,proof))
    if type(proof) in (PcMedicalEquipmentProof,PcMedicalToolRecoverProof):
        _ready(state)
        updates=(project_medical_equipment(state,proof) if type(proof) is PcMedicalEquipmentProof
            else project_medical_tool_recover(state,proof))
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,updates))
    if committed_medical_intent(state) is not None and expected_medical_preparation(state) is not None:
        raise ValueError('medical hands must be physically prepared before reserving its action')
    from towr.domain.pc_magic_weapon_models import expected_scarab_charge,project_scarab_charge,PcScarabChargeProof
    charge=expected_scarab_charge(state)
    if charge is not None or type(proof) is PcScarabChargeProof:
        return materialize(history=(*state.history,proof),**project_scarab_charge(state,proof))
    return None


def _project_physical_consequences(state,proof,materialize,delegate):
    from towr.domain.pc_terrain_models import expected_pc_terrain_traversal,PcTerrainTraversalProof,project_pc_terrain
    terrain=expected_pc_terrain_traversal(state)
    if terrain is not None or type(proof) is PcTerrainTraversalProof:
        updates=project_pc_terrain(state,proof)
        updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof)
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,updates))
    from towr.domain.pc_give_ground_models import expected_pc_give_ground,GIVE_GROUND_PROOFS,project_pc_give_ground
    ground=expected_pc_give_ground(state)
    if ground is not None or type(proof) in GIVE_GROUND_PROOFS:
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,project_pc_give_ground(state,proof)))
    from towr.domain.pc_brawn_displacement_models import expected_pc_brawn_shove,PcBrawnShoveProof,project_pc_brawn_shove
    shove=expected_pc_brawn_shove(state)
    if shove is not None or type(proof) is PcBrawnShoveProof:
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,project_pc_brawn_shove(state,proof)))
    from towr.domain.pc_broken_battlefield_models import (expected_pc_broken_battlefield_step,
        PC_BROKEN_BATTLEFIELD_PROOFS,project_pc_broken_battlefield)
    broken=expected_pc_broken_battlefield_step(state)
    if broken is not None or type(proof) in PC_BROKEN_BATTLEFIELD_PROOFS:
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,project_pc_broken_battlefield(state,proof)))
    from towr.domain.pc_shield_models import (expected_pc_shield_drop, pc_shield_drop_updates,
        PcShieldDropProof, PcShieldApproachProof, expected_pc_shield_approach,
        pc_shield_approach_updates, pc_shield_pickup_updates)
    shield_drop = expected_pc_shield_drop(state)
    if shield_drop is not None or type(proof) is PcShieldDropProof:
        _same(proof, shield_drop, 'actual Shield loss must retain its physical ground receipt')
        return materialize(history=(*state.history, proof), **pc_shield_drop_updates(state, proof))
    lost_weapon=expected_briarroot_weapon_loss(state)
    if lost_weapon is not None:
        _same(proof,lost_weapon,'actual Wound weapon loss must retain its physical ground receipt')
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,apply_briarroot_weapon_drop(state,proof)))
    dismount=expected_pc_dismount(state)
    if (dismount is not None and expected_pc_aim_consumption(state) is None
            and expected_npc_aim_consumption(state) is None):
        if type(proof) is not PcDismountProof:
            raise ValueError('actual Prone must force a dismount before continuation')
        _same(proof,dismount,'dismount changed its actual Prone injury or source prefix')
        mounts=updated_pc_mounts(state,proof)
        enemies=state.enemies
        if proof.actor_id in state.source.npc_activation_order:
            from towr.domain.pc_npc_resilience_models import npc_current_resilience
            resilience=npc_current_resilience(state,proof.actor_id,mounted=False)
            enemies=tuple(replace(item,state=replace(item.state,current_resilience=resilience))
                if item.state.actor_id==proof.actor_id else item for item in enemies)
        updates=dict(mounts=mounts,enemies=enemies)
        from towr.domain.pc_battlefield_models import detach_battlefield_alias
        if state.battlefield is not None:
            updates['battlefield']=detach_battlefield_alias(state.battlefield,proof.actor_id)
        if proof.spectral_field is not None:
            updates['battlefield'] = proof.spectral_field
            updates['companions'] = tuple(replace(row,retained_since_round=proof.spectral_round)
                if row.rider_id == proof.actor_id else row for row in state.companions)
        if proof.brawn_drag is not None:
            updates['pending']=state.pending[1:]
            updates['pending_actor_id']=state.pending_actor_id if updates['pending'] else None
        return materialize(history=(*state.history,proof),**updates)
    if type(proof) is PcDismountProof:
        raise ValueError('no actual settled Prone injury permits this dismount')
    from towr.domain.pc_mount_retention_models import (
        PcMountRetentionProof, expected_pc_mount_retention, project_pc_mount_retention,
    )
    retention = expected_pc_mount_retention(state)
    if retention is not None or type(proof) is PcMountRetentionProof:
        return materialize(history=(*state.history, proof), **project_pc_mount_retention(state, proof))
    falling_ack=falling_acknowledgement_source(state)
    if falling_ack is not None or type(proof) is PcFallingAcknowledgementProof:
        if type(proof) is not PcFallingAcknowledgementProof:
            raise ValueError('falling must acknowledge its actual Wound completion before follow-ups')
        return materialize(history=(*state.history,proof),**project_pc_falling_step(state,proof))
    falling=expected_pc_falling_request(state)
    if falling is not None or type(proof) is PcFallingProof:
        if type(proof) is not PcFallingProof:
            raise ValueError('a midair dismount must settle its actual fall before continuation')
        return materialize(history=(*state.history,proof),**project_pc_falling_step(state,proof))
    from towr.domain.pc_companion_departure_models import (
        PcCompanionDepartureProof,expected_companion_departure,project_companion_departure)
    departure=expected_companion_departure(state)
    if departure is not None or type(proof) is PcCompanionDepartureProof:
        return materialize(history=(*state.history,proof),**project_companion_departure(state,proof))
    from towr.domain.pc_companion_landing_models import (
        PcCompanionLandingProof,expected_companion_landing,project_companion_landing)
    landing=expected_companion_landing(state)
    if landing is not None or type(proof) is PcCompanionLandingProof:
        return materialize(history=(*state.history,proof),**project_companion_landing(state,proof))
    from towr.domain.pc_monster_landing_models import PcMonsterLandingProof,expected_monster_landing,project_monster_landing
    monster_landing=expected_monster_landing(state)
    if monster_landing is not None or type(proof) is PcMonsterLandingProof:
        return materialize(history=(*state.history,proof),**project_monster_landing(state,proof))
    from towr.domain.pc_carpet_models import PcCarpetMoveProof,expected_pc_carpet_move,project_pc_carpet_move
    carpet=expected_pc_carpet_move(state)
    if carpet is not None or type(proof) is PcCarpetMoveProof:
        return materialize(history=(*state.history,proof),**project_pc_carpet_move(state,proof))
    from towr.domain.pc_back_in_saddle_models import (PcBackInSaddleMoveProof, expected_back_in_saddle_move,
        project_back_in_saddle_move, PcBackInSaddleRecoverProof, expected_back_in_saddle_recover, project_back_in_saddle_recover)
    paid_remount = expected_back_in_saddle_recover(state)
    if paid_remount is not None or type(proof) is PcBackInSaddleRecoverProof:
        return materialize(history=(*state.history, proof), **project_back_in_saddle_recover(state, proof))
    remount = expected_back_in_saddle_move(state)
    if remount is not None or type(proof) is PcBackInSaddleMoveProof:
        return materialize(history=(*state.history, proof), **project_back_in_saddle_move(state, proof))
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof,expected_wyvern_stench,project_wyvern_stench
    stench=expected_wyvern_stench(state)
    if stench is not None or type(proof) is PcWyvernStenchProof:
        return materialize(history=(*state.history,proof),**project_wyvern_stench(state,proof))
    from towr.domain.pc_monster_breath_models import expected_monster_breath_hazard
    from towr.domain.pc_weapon_area_models import (WEAPON_AREA_PROOFS,weapon_hazard_completion,
        expected_weapon_area_step,expected_ablaze_hazard,project_weapon_area_step)
    from towr.domain.pc_unsteady_models import expected_unsteady_hazard
    weapon_phase=weapon_hazard_completion(state) or expected_weapon_area_step(state) or expected_unsteady_hazard(state) or expected_monster_breath_hazard(state) or expected_ablaze_hazard(state)
    if weapon_phase is not None or type(proof) in WEAPON_AREA_PROOFS:
        if type(proof) not in WEAPON_AREA_PROOFS:
            raise ValueError('actual weapon area/fire consequences must finish before continuation')
        updates=project_weapon_area_step(state,proof)
        if not updates.get('pending',state.pending) and updates.get('pending_wound',state.pending_wound) is None:
            updates['pending_actor_id']=None
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,updates))
    from towr.domain.pc_briarroot_models import PcBriarrootProof,expected_briarroot_update,apply_briarroot_update
    briarroot=expected_briarroot_update(state)
    if briarroot is not None or type(proof) is PcBriarrootProof:
        _same(proof,briarroot,'Briarroot transition must settle its actual source before continuation')
        return materialize(history=(*state.history,proof),**apply_briarroot_update(state,proof))
    return None


def _project_bound_equipment(state,proof,materialize,delegate):
    from towr.domain.pc_npc_shield_models import (PcNpcShieldDropProof,PcNpcShieldRecoverProof,
        expected_npc_shield_drop,npc_shield_drop_updates,npc_shield_pickup_updates)
    from towr.domain.pc_bound_object_models import (PcBoundWeaponPreparationProof,PcBoundWeaponDestructionProof,
        PcBoundSpellCompletionProof,expected_bound_weapon_preparation,project_pc_bound_weapon,
        expected_bound_spell_completion,project_bound_spell_completion)
    completion=expected_bound_spell_completion(state)
    if completion is not None or type(proof) is PcBoundSpellCompletionProof:
        return materialize(history=(*state.history,proof),**project_bound_spell_completion(state,proof))
    from towr.domain.pc_justice_models import pc_justice_empty_turn
    from towr.domain.pc_melee_result_models import PcIncapacitatedTurnEndProof
    if type(proof) is PcIncapacitatedTurnEndProof and pc_justice_empty_turn(state):
        return None
    preparation=expected_bound_weapon_preparation(state)
    if preparation is not None or type(proof) is PcBoundWeaponPreparationProof:
        updates=project_pc_bound_weapon(state,proof)
        updates=weighted_nets_after_equipment(state,proof,updates)
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,updates))
    npc_shield_drop=expected_npc_shield_drop(state)
    if npc_shield_drop is not None or type(proof) is PcNpcShieldDropProof:
        _same(proof,npc_shield_drop,'NPC Shield drop must precede its actual needed Reload')
        return materialize(history=(*state.history,proof),**npc_shield_drop_updates(state,proof))
    from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof,expected_npc_weapon_equip,npc_weapon_equip_updates
    npc_equip=expected_npc_weapon_equip(state)
    if npc_equip is not None or type(proof) is PcNpcWeaponEquipProof:
        _same(proof,npc_equip,'NPC equipment must retain the selected physical source and own turn')
        updates=weighted_nets_after_equipment(state,proof,npc_weapon_equip_updates(state,proof))
        return materialize(history=(*state.history,proof),**updates)
    from towr.domain.pc_melee_result_models import (pc_melee_briarroot_weapon_drop,
        pc_melee_briarroot_weapon_recovery)
    weapon_drop=pc_melee_briarroot_weapon_drop(state)
    if weapon_drop is not None or type(proof) is PcBriarrootWeaponDropProof:
        _same(proof,weapon_drop,'Briarroot weapon abandonment changed its actual selected item')
        return materialize(history=(*state.history,proof),**_inventory_conditions(state,apply_briarroot_weapon_drop(state,proof)))
    demigryph_intent=expected_pc_demigryph_intent(state)
    if demigryph_intent is not None or type(proof) is PcDemigryphIntentProof:
        _same(proof,demigryph_intent,'Demigryph must commit its actual Grim leg before the first Test')
        return materialize(history=(*state.history,proof))
    return None
