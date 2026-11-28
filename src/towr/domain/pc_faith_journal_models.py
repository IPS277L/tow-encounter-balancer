"""Bounded native Faith prefix: paid Prayer, observations and real free movement.

This component owns real native history and clock changes. It deliberately
does not admit unfinished Faith to ordinary combat or a simulation result.
Further physical combat transitions and multiple protections need their owners.
"""
from dataclasses import fields,replace

from towr.domain.pc_faith_models import fold_pc_faith_actors
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_initial_morr_prayer_models import PcInitialMorrPrayerResult
from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
from towr.domain.pc_faith_combat_models import PcFaithCombatProof,faith_combat_proof_types,faith_combat_proof_id
from towr.domain.talent_catalog import TalentId


FAITH_NATIVE_PROOFS=(PcInitialMorrPrayerResult,PcFaithGmJudgementProof,
    PcFaithGmConsciousnessProof,PcMorrReleaseProof,PcFaithFreeMoveResult,PcFaithCombatProof)


def _validate_component_scope(source):
    # This concrete component is the sole Faith exception. The ordinary
    # execution sets, runner and result admission remain unchanged.
    from towr.domain.talent_actor_models import (
        PC_EXECUTABLE_TALENTS,NPC_EXECUTABLE_TALENTS,_execution_scope,
    )
    for member in source.party:
        _execution_scope(member.talents,PC_EXECUTABLE_TALENTS|{TalentId.FAITH},'Faith component PC')
    for row in source.npc_sources:
        _execution_scope(row.definition.talents,NPC_EXECUTABLE_TALENTS|{TalentId.FAITH},'Faith component NPC')


def _proof_ids(proof):
    if type(proof) is PcInitialMorrPrayerResult:
        return (proof.source_request.id,proof.turn_start.request_id,
            proof.reservation.request_id,proof.protection.contact.activation.instance_id,
            proof.protection.contact.initial.observation_id)
    return (proof.id,)


def _release_authority(values,proof):
    turn=values['round_state'].active_turn
    if turn is None or turn.actor_id!=proof.actor_id:
        raise ValueError('voluntary Morr release requires the actual owner turn')
    protection=next((row for row in values['morr_protections']
        if row.contact.activation.instance_id==proof.instance_id),None)
    if protection is None or protection.contact.activation.actor_id!=proof.actor_id:
        raise ValueError('Morr release requires its actual owned invocation')
    if protection.current_contact.physically_broken:
        raise ValueError('Morr release cannot repeat an already broken contact')
    owner=next(row for row in values['faith_actors'] if row.actor_id==proof.actor_id)
    if owner.current_consciousness is None or not owner.current_consciousness.conscious:
        raise ValueError('voluntary Morr release requires explicit current consciousness')


def _prefix_values(source,history,combat_steps=()):
    from towr.domain.pc_melee_result_models import (
        PcMeleeState,prepare_pc_melee_state,validate_pc_melee_source_types,
    )
    from towr.domain.pc_morr_observation_models import _observe_morr_contacts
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
    # Bodies/equipment remain unchanged in this bounded component. Actual
    # movement sources and their canonical after-battlefield are retained
    # separately; a late observation must never use the initial placement.
    initial=prepare_pc_melee_state(source)
    physical_source=initial
    values={item.name:getattr(initial,item.name) for item in fields(PcMeleeState)}
    context=None if source.battlefield is None else source.battlefield.faith_context
    seen=set() if context is None else {fact.id for fact in (*context.consciousness,*context.terminal_wounds)}
    for index,proof in enumerate(history):
        if type(proof) in faith_combat_proof_types():
            from towr.domain._pc_melee_projection import _project_pc_step_updates
            from towr.domain.pc_morr_combat_models import validate_morr_combat_scope,project_morr_combat_updates
            record=bound.get(index)
            if record is None or record.proof!=proof:
                raise ValueError('native Faith combat proof lost its actual preceding-frame source')
            _match_values(record.source,values)
            validate_pc_melee_source_types(record.proof,proof)
            identifier=faith_combat_proof_id(proof,record.source)
            if identifier in seen:raise ValueError('native Faith combat cannot reuse an event identity')
            seen.add(identifier)
            validate_morr_combat_scope(record.source,proof)
            updates=_project_pc_step_updates(record.source,proof)
            updates=project_morr_combat_updates(record.source,proof,updates)
            values.update(updates)
            current=values['battlefield'];previous=record.source.battlefield
            from towr.domain.pc_melee_result_models import PcRecoverProof
            owner=values['morr_protections'][0].contact.activation.actor_id
            if owner in source.pc_activation_order:
                old=record.source.participant(owner)
                new=next(row for row in values['party'] if row.actor_id==owner)
                owner_changed=any(getattr(old,name)!=getattr(new,name) for name in
                    ('injury','weapon_inventory','tool_inventory','body_facts'))
            else:
                owner_changed=record.source.enemy(owner)!=next(row for row in values['enemies'] if row.state.actor_id==owner)
            # Observe canonical body/item changes and Recover hand use.
            # Unchanged clock-only events cannot alter continuous contact;
            # retain injury receipts without no-op observations at every slot.
            if (current.spatial.placements!=previous.spatial.placements
                    or current.close_pairs!=previous.close_pairs
                    or current.air_to_ground!=previous.air_to_ground or owner_changed or type(proof) is PcRecoverProof):
                values['morr_protections']=_observe_morr_contacts(record.source,proof,values['faith_actors'],
                    values['morr_protections'],battlefield=current,
                    physical_party=values['party'],physical_enemies=values['enemies'])
            from towr.domain.pc_morr_combat_models import sync_morr_native_death
            values.update(sync_morr_native_death(record.source,values.copy()))
            values['faith_combat_steps']=(*values['faith_combat_steps'],record)
            physical_source=record.source
            continue
        if replace(proof)!=proof:
            raise ValueError('native Faith proof differs from its complete canonical source')
        identifiers=_proof_ids(proof)
        if len(set(identifiers))!=len(identifiers) or seen.intersection(identifiers):
            raise ValueError('native Faith proof cannot alias another event or initial GM fact')
        seen.update(identifiers)
        if type(proof) is PcInitialMorrPrayerResult:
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
        else:
            if proof.after_step_count!=index:
                raise ValueError('native Faith proof lost its exact actual history prefix')
            if type(proof) is PcFaithFreeMoveResult:
                _match_values(proof.request.source,values)
                physical_source=proof.request.source
                values['battlefield']=proof.battlefield
            if type(proof) is PcMorrReleaseProof:_release_authority(values,proof)
            actors=fold_pc_faith_actors(source,history[:index+1])
            values['morr_protections']=_observe_morr_contacts(physical_source,proof,actors,
                values['morr_protections'],battlefield=values['battlefield'])
            values['faith_actors']=actors
            from towr.domain.pc_morr_combat_models import sync_morr_native_death
            values.update(sync_morr_native_death(physical_source,values.copy()))
        values['history']=history[:index+1]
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
            and not any(type(proof) in FAITH_NATIVE_PROOFS for proof in state.history)):
        return
    _match_values(state,_prefix_values(state.source,state.history,state.faith_combat_steps))


def project_pc_faith_step(state,proof):
    from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
    if type(state) is not PcMeleeState or type(proof) not in FAITH_NATIVE_PROOFS:
        raise TypeError('native Faith requires its exact state and closed proof family')
    validate_pc_melee_state_source(state)
    _match_values(state,_prefix_values(state.source,state.history,state.faith_combat_steps))
    if type(proof) is PcFaithCombatProof:
        if proof.source!=state:raise ValueError('native Faith combat changed its actual preceding frame')
        return replace(state,**_prefix_values(state.source,(*state.history,proof.proof),
            (*state.faith_combat_steps,proof)))
    return replace(state,**_prefix_values(state.source,(*state.history,proof),state.faith_combat_steps))
