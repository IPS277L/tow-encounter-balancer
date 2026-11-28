"""Apply accepted native Wounds through Morr before death/exclusion.

This bounded owner supports a separate stationary priest and a PC patient.
Unconnected owner body changes or independent aftermath are rejected rather
than projected from a fabricated late frame. Whole Faith remains closed.
"""
from dataclasses import replace

from towr.domain.faith_morr_death_models import (
    MorrCharacterWound,MorrCriticalTest,append_morr_mortality,
)
from towr.domain.faith_morr_recover_models import MorrStandardRecover
from towr.domain.talent_models import DeityId


def validate_morr_combat_scope(state,proof):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.turn_models import CombatActionSlotResult
    if len(state.morr_protections)!=1:
        raise ValueError('native Morr combat needs its current single protection owner')
    protection=state.morr_protections[0]
    owner=protection.contact.activation.actor_id
    if protection.target_id not in state.source.pc_activation_order or protection.target_id==owner:
        raise ValueError('this native Morr combat component needs a separate PC patient')
    if (state.oaths or state.npc_champions or state.source.ongoing_spells
            or state.magic_pending is not None or state.casting_window is not None):
        raise ValueError('native Morr combat needs its unconnected independent aftermath first')
    if any(row.observance.miracles.access.deity is not DeityId.MORR for row in state.faith_actors):
        raise ValueError('other Faith combat effects need their own native implementation')
    from towr.domain.pc_melee_result_models import PcRecoverProof
    from towr.domain.pc_terminal_body_models import terminal_body_allows_actions,terminal_body_conscious
    patient=state.participant(protection.target_id)
    if patient.terminal_body!=protection.terminal_wounds:
        raise ValueError('terminal body must retain its actual accepted mortality applications')
    actor=(None if state.round_state.active_turn is None else state.round_state.active_turn.actor_id)
    if (actor==patient.actor_id and type(proof) in (CombatActionSlotResult,PcAttackProof,PcRecoverProof)
            and not terminal_body_allows_actions(patient)):
        raise ValueError('terminal GM body does not allow this voluntary action')
    if (type(proof) is PcAttackProof and proof.request.target_id==patient.actor_id
            and not terminal_body_conscious(patient)):
        raise ValueError('unconscious terminal Protection needs its actual non-Opposing continuation')
    if type(proof) is PcAttackProof:
        faith=next((row for row in state.faith_actors if row.actor_id==proof.request.actor_id),None)
        if faith is not None:
            from towr.domain.weapon_use_models import WeaponUse
            from towr.domain.weapon_catalog import WeaponKind
            from towr.domain.test_models import Skill
            intent=proof.weapon_intent
            use=None if intent is None else intent.attack_use
            if (faith.current_consciousness is None or not faith.current_consciousness.conscious
                    or type(use) is not WeaponUse or use.kind is not WeaponKind.UNARMED
                    or use.used_hands or intent.mount_attack or intent.attack_skill is not Skill.BRAWN):
                raise ValueError('attacking Faith owners need their actual hand/contact and Favour continuation')
            replace(use)
            # PG92 permits kicking/biting. The actual zero-hand source keeps
            # PG145 contact and has no wielded-weapon Morr Favour to omit.


def project_morr_combat_updates(state,proof,updates):
    from towr.domain.pc_melee_result_models import (
        PcAttackProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,PcIncapacitatedTurnEndProof,
        validate_pc_melee_source_types,
    )
    before=state.morr_protections[0]
    protection=before
    target=protection.target_id
    owner=protection.contact.activation.actor_id
    party=updates.get('party',state.party)
    enemies=updates.get('enemies',state.enemies)
    if owner in state.source.pc_activation_order:
        old=state.participant(owner);new=next(row for row in party if row.actor_id==owner)
        owner_fields=('injury','weapon_inventory','tool_inventory','body_facts')
    else:
        old=state.enemy(owner).state;new=next(row.state for row in enemies if row.state.actor_id==owner)
        owner_fields=('injury','weapon_inventory','tool_inventory')
    for name in owner_fields:
        supported_owner_change=(owner in state.source.pc_activation_order
            and (type(proof) in (PcRecoverProof,PcTurnEndProof,PcIncapacitatedTurnEndProof)
                or type(proof) is PcAttackProof and proof.request.actor_id==owner))
        changed=getattr(old,name)!=getattr(new,name)
        if changed:
            if not supported_owner_change:
                raise ValueError('native priest body/equipment change needs its actual contact continuation')
        else:validate_pc_melee_source_types(getattr(old,name),getattr(new,name))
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
    if type(proof) is PcAttackProof:
        attack=proof.request.kernel_request.attack;result=proof.execution.resolution.attack
        if proof.request.actor_id==target:
            consumed_test(attack.attacker_test,result.attacker_test,proof.glorious)
        elif proof.request.target_id==target:
            consumed_test(attack.defender_test,result.defender_test,proof.glorious)
    if type(proof) is PcWoundCompletionProof:
        protection=append_morr_mortality(protection,MorrCharacterWound(proof.completion))
    elif type(proof) is PcRecoverProof:
        request=proof.result.source_request
        choice=request.choice
        recipients={request.actor_id,*(row.entity_id for row in
            (getattr(choice,'staggered_target',None),getattr(choice,'prone_target',None)) if row is not None)}
        if target in recipients:
            kwargs={'body_facts':state.participant(target).body_facts}
            if request.actor_id==target and choice.object_interaction is not None:
                from towr.domain.pc_potion_models import pc_effective_definition
                from towr.domain.pc_inventory_conditions import pc_inventory_independent_burden
                member=next(row for row in party if row.actor_id==target)
                kwargs.update(inventory_before=state.participant(target).weapon_inventory,
                    inventory_after=member.weapon_inventory,strength=pc_effective_definition(state,target).strength,
                    independent_conditions=pc_inventory_independent_burden(state,member))
            receipt=MorrStandardRecover(target,protection.state,proof.result,**kwargs)
            projected=next(row for row in party if row.actor_id==target).injury
            if receipt.state!=projected:
                raise ValueError('native Recover body price needs its actual mortality continuation')
            validate_pc_melee_source_types(projected,receipt.state)
            protection=append_morr_mortality(protection,receipt)
    patient_end=(type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof)
        and state.round_state.active_turn.actor_id==target)
    if patient_end:
        if proof.critical is not None:
            consumed_test(proof.critical.test_request,proof.critical.result.test,proof.critical.glorious)
            protection=append_morr_mortality(protection,MorrCriticalTest(proof.critical.result))
        member=state.participant(target)
        if any(row.deadline_round==state.round_state.round_number for row in member.timed_wounds):
            from towr.domain.pc_heavy_turn_projection import pc_wound_expiry_independent_conditions
            from towr.domain.turn_models import CombatTurnEndRequest
            from towr.domain.faith_morr_expiry_models import MorrActionlessWoundExpiry,MorrWoundEffectExpiry
            closing=CombatTurnEndRequest(proof.result.request_id,state.round_state,target)
            independent=pc_wound_expiry_independent_conditions(state,target)
            if type(proof) is PcIncapacitatedTurnEndProof:
                expiry=MorrActionlessWoundExpiry(target,protection.state,protection.terminal_wounds,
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
        projected=next(row for row in party if row.actor_id==target).injury
        if patient_end and proof.critical is not None:
            # Only death confirmation differs from the same ordinary Critical
            # result. Expiry is then applied to the actually protected body.
            projected=replace(projected,dead=protection.state.dead)
        if type(proof) is not PcWoundCompletionProof and projected!=protection.state:
            raise ValueError('native patient body transition lacks its actual mortality receipt')
        updates['party']=tuple(replace(row,injury=protection.state,terminal_body=protection.terminal_wounds)
            if row.actor_id==target else row for row in party)
    updates['morr_protections']=(protection,)
    return sync_morr_native_death(state,updates)


def sync_morr_native_death(before,updates):
    """Synchronise only committed patient health and actual confirmed death."""
    protections=updates.get('morr_protections',before.morr_protections)
    party=updates.get('party',before.party)
    clock=updates.get('round_state',before.round_state)
    pending=updates.get('pending_wound',before.pending_wound)
    pending_actor=updates.get('pending_actor_id',before.pending_actor_id)
    synced=[]
    for protection in protections:
        target=protection.target_id
        if target not in before.source.pc_activation_order or pending is not None and pending_actor==target:
            synced.append(protection)
            continue
        from towr.domain.pc_terminal_equipment_models import project_terminal_equipment
        changed=[]
        for row in party:
            if row.actor_id==target:
                row=replace(row,injury=protection.state,terminal_body=protection.terminal_wounds)
                previous_inventory=row.weapon_inventory
                equipment=project_terminal_equipment(before,row)
                row=replace(row,**equipment.member_updates)
                if row.weapon_inventory!=previous_inventory:
                    from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
                    from towr.domain.pc_inventory_conditions import pc_inventory_independent_burden,reconcile_pc_inventory_burden
                    from towr.domain.pc_potion_models import pc_effective_definition
                    carrying=MorrTerminalCarrying(target,protection.state,protection.terminal_wounds,
                        previous_inventory,row.weapon_inventory,pc_effective_definition(before,target).strength,
                        pc_inventory_independent_burden(before,row))
                    if carrying.state!=reconcile_pc_inventory_burden(before,row).injury:
                        raise ValueError('terminal Carrying changed its actual native independent sources')
                    protection=append_morr_mortality(protection,carrying)
                    row=replace(row,injury=protection.state)
                updates.update(equipment.state_updates)
            changed.append(row)
        party=tuple(changed)
        synced.append(protection)
        active=clock.active_turn is not None and clock.active_turn.actor_id==target
        excluded=clock.excluded_turn_entity_ids
        if protection.dead and not active and target not in (*clock.completed_turn_entity_ids,*excluded):
            clock=replace(clock,excluded_turn_entity_ids=(*excluded,target))
        elif not protection.dead and target in excluded and target not in before.round_state.excluded_turn_entity_ids:
            # Undo only the provisional exclusion from this just-validated
            # Wound completion; never reintroduce a previously excluded actor.
            clock=replace(clock,excluded_turn_entity_ids=tuple(actor for actor in excluded if actor!=target))
    updates['party']=party
    updates['morr_protections']=tuple(synced)
    updates['round_state']=clock
    return updates
