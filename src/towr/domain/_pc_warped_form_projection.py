"""Canonical projections for the finite Warped Form end phase."""
from dataclasses import replace

from towr.domain.pc_warped_form_models import (
    PcWarpedFormActivationProof, PcWarpedFormTargetProof, PcWarpedFormProfileProof,
    PcWarpedFormMinionDefeatProof, PcWarpedFormEndProof, current_warped_form,
    expected_pc_warped_form_activation, next_warped_form_target, canonical_warped_form_impact,
)

from towr.domain.pc_quickening_storm_models import (
    PcQuickeningStormActivationProof, PcQuickeningStormCleanupProof, PcQuickeningStormChargeAbandonedProof,
    expected_quickening_storm_activation, expected_quickening_storm_cleanup,
    expected_quickening_storm_charge_abandonment,
)
from towr.domain.pc_giant_models import PcGiantLandingProof,expected_giant_landing
from towr.domain.pc_drunken_rampage_models import (PcDrunkenRampageProof,PcDrunkenRampageAbandonedProof,
    expected_drunken_rampage,expected_drunken_abandonment)

from towr.domain.pc_daemonologist_magic_models import PcDaemonVesselPriceProof,expected_daemon_vessel_price

WARPED_PROOFS = (PcDaemonVesselPriceProof,PcDrunkenRampageProof,PcDrunkenRampageAbandonedProof,PcQuickeningStormActivationProof, PcQuickeningStormCleanupProof,
    PcQuickeningStormChargeAbandonedProof, PcGiantLandingProof,PcWarpedFormActivationProof, PcWarpedFormTargetProof, PcWarpedFormProfileProof,
    PcWarpedFormMinionDefeatProof, PcWarpedFormEndProof)


def project_warped_form_step(state, proof):
    return replace(state,**project_warped_form_step_updates(state,proof))


def project_warped_form_step_updates(state, proof):
    from towr.domain.pc_melee_result_models import _enemy_update, _party_update, validate_pc_melee_source_types
    from towr.domain.pc_npc_wound_models import (official_profile_wound_state,
        elf_merchant_profile_wound_state, pc_npc_drained_profile_wound_state, pc_npc_prone_profile_wound_state)
    from towr.domain.pc_npc_distraction_models import wave_distraction_from_profile_wound, replace_npc_distraction
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_actor_npc_update, pc_companion

    def same(actual, expected):
        if actual != expected:
            raise ValueError('Stagger wave changed its actual phase, target, rule or consequence')
        validate_pc_melee_source_types(actual, expected)

    def finish(**updates):
        from towr.domain.pc_weighted_net_models import weighted_nets_after_equipment
        updates=weighted_nets_after_equipment(state,proof,updates)
        pending = updates.get('pending', state.pending)
        wound = updates.get('pending_wound', state.pending_wound)
        if not pending and wound is None:
            updates['pending_actor_id'] = None
        return dict(history=(*state.history, proof), **updates)

    replace(proof)
    activation = current_warped_form(state)
    if type(proof) is PcDaemonVesselPriceProof:
        same(proof,expected_daemon_vessel_price(state))
        return finish()
    if type(proof) is PcQuickeningStormActivationProof:
        same(proof,expected_quickening_storm_activation(state))
        return finish()
    if type(proof) is PcGiantLandingProof:
        same(proof,expected_giant_landing(state))
        return finish()
    if type(proof) is PcDrunkenRampageProof:
        same(proof,expected_drunken_rampage(state))
        return finish()
    if type(proof) is PcDrunkenRampageAbandonedProof:
        same(proof,expected_drunken_abandonment(state))
        return finish(round_state=proof.round_state)
    if type(proof) is PcQuickeningStormCleanupProof:
        same(proof,expected_quickening_storm_cleanup(state))
        return finish(**pc_actor_npc_update(state,proof.actor_id,injury=proof.injury))
    if type(proof) is PcQuickeningStormChargeAbandonedProof:
        same(proof,expected_quickening_storm_charge_abandonment(state))
        return finish(round_state=proof.round_state)
    if type(proof) is PcWarpedFormActivationProof:
        expected = expected_pc_warped_form_activation(state)
        if activation is not None or expected is None:
            raise ValueError('no available own end phase permits Warped Form')
        same(proof, expected)
        return finish(**pc_actor_npc_update(state, proof.actor_id, injury=proof.injury))
    if activation is None or proof.activation_id != activation.activation_id:
        raise ValueError('wave continuation lacks its actual open activation')
    if type(proof) is PcWarpedFormTargetProof:
        expected = next_warped_form_target(state)
        if expected is None:
            raise ValueError('wave cannot skip pending work or invent another target')
        same(proof.request, expected)
        canonical = canonical_warped_form_impact(expected, proof.result,state=state)
        same(proof.result, canonical)
        target = expected.target_id
        changes = dict(pending=canonical.follow_ups, pending_wound=canonical.pending_character_wound,
            pending_actor_id=target if canonical.follow_ups or canonical.pending_character_wound is not None else None)
        if target in state.source.pc_activation_order:
            changes['party'] = _party_update(state, target, injury=canonical.state)
        else:
            changes.update(pc_actor_npc_update(state, target, injury=canonical.state))
        return finish(**changes)
    if type(proof) is PcWarpedFormEndProof:
        if state.pending or state.pending_wound is not None or next_warped_form_target(state) is not None:
            raise ValueError('wave end cannot omit targets or their mandatory continuations')
        return finish()
    # These acknowledgements bind the actual immediately preceding wave target,
    # not the last ordinary PC Attack somewhere earlier in the journal.
    target_proof = next(p for p in reversed(state.history) if type(p) is PcWarpedFormTargetProof)
    same((proof.activation_id, proof.target_id), (target_proof.activation_id, target_proof.request.target_id))
    if state.pending_wound is not None or not state.pending or state.pending_actor_id != proof.target_id:
        raise ValueError('wave NPC ACK lacks its target-scoped pending queue')
    target = proof.target_id
    combat = state.round_state
    if type(proof) is PcWarpedFormMinionDefeatProof:
        defeat = target_proof.result.minion_stagger_defeat
        if defeat is None:
            raise ValueError('wave fleeing ACK lacks its actual Dirty Coward result')
        same(state.pending, (defeat.cause,))
        enemy = pc_actor_npc_snapshot(state, target)
        from towr.domain.pc_ailment_prayer_models import pc_ailment_retained_injury
        same(enemy.state.injury, pc_ailment_retained_injury(state,target,target_proof.result.state))
        from towr.domain.pc_minion_defeat_models import minion_defeat_equipment_snapshot
        dropped=minion_defeat_equipment_snapshot(enemy)
        return finish(**pc_actor_npc_update(state, target, snapshot=dropped),
            pending=(), round_state=_exclude(combat, target))
    if type(proof) is not PcWarpedFormProfileProof or target_proof.result.profile_wound is None:
        raise ValueError('wave profile ACK lacks its actual Wound')
    same(proof.source, target_proof.result.profile_wound.state_change)
    from towr.domain.pc_warped_form_models import warped_form_profile_decision,warped_form_profile_source
    decision=warped_form_profile_decision(state,activation,target_proof)
    same(proof.decision,decision)
    same(proof.defeat_source,warped_form_profile_source(state,activation,target_proof,decision))
    same(state.pending, (proof.source,))
    from towr.domain.pc_ailment_prayer_models import pc_ailment_retained_injury
    same(pc_actor_npc_snapshot(state, target).state.injury,
        pc_ailment_retained_injury(state,target,target_proof.result.profile_wound.state))
    if pc_companion(state, target) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile_wound_injury
        injury = companion_profile_wound_injury(state, target, proof.source)
        return finish(**pc_actor_npc_update(state, target, injury=injury), pending=(),
            round_state=_exclude(combat, target) if proof.source.defeated else combat)
    if proof.source.defeated:
        return finish(pending=(), round_state=_exclude(combat, target))
    if proof.decision is not None:
        raise ValueError('living wave target cannot receive a defeat disposition')
    enemy = state.enemy(target)
    injury = enemy.state.injury
    for apply in (official_profile_wound_state, elf_merchant_profile_wound_state,
            pc_npc_drained_profile_wound_state, pc_npc_prone_profile_wound_state):
        injury = apply(enemy.definition, injury, proof.source)
    from towr.domain.pc_npc_wound_models import pc_creature_stagger_wound_state
    injury=pc_creature_stagger_wound_state(state,target,injury,target_proof.request,target_proof.result)
    cause = wave_distraction_from_profile_wound(state.source, activation, proof,state=state)
    distractions = state.npc_distractions
    if cause is not None:
        injury = replace(injury, conditions=injury.conditions.with_condition(Condition.DISTRACTED))
        distractions = replace_npc_distraction(state,distractions,cause)
    return finish(pending=(), **pc_actor_npc_update(state,target,injury=injury), npc_distractions=distractions)


def _exclude(combat, actor):
    if actor not in tuple(participant.entity_id for participant in combat.participants):
        return combat  # A newly retained/passive body has no invented clock slot.
    if actor in (*combat.completed_turn_entity_ids, *combat.excluded_turn_entity_ids):
        return combat
    return replace(combat, excluded_turn_entity_ids=(*combat.excluded_turn_entity_ids, actor),
        active_turn=None if combat.active_turn is not None and combat.active_turn.actor_id==actor else combat.active_turn)
