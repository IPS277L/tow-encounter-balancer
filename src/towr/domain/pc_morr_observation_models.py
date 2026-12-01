"""Refresh native Morr contacts from committed bodies and actual observations.

The journal supplies the canonical bodies/items after admitted combat
transitions, including actual hand use during standard Recover.
No Condition or profile defeat is treated as proof of unconsciousness or death.
"""
from dataclasses import replace

from towr.domain.faith_morr_contact_models import MorrContactSnapshot,observe_morr_contact
from towr.domain.faith_morr_death_models import MorrMortalityLedger,append_morr_mortality
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory
from towr.domain.pc_faith_models import PcFaithActor,fold_pc_faith_actors
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_hand_use_models import pc_actor_usable_hands
from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
from towr.domain.pc_tool_models import actor_tools
from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,PcDrownedMinionDefeatProof
from towr.domain.pc_last_rites_models import PcLastRitesMinionAck,PcLastRitesProfileAck
from towr.domain.pc_justice_models import PcJusticeDefeatProof
from towr.domain.pc_hoarfrost_models import PcHoarfrostReactionProof
from towr.domain.pc_hoarfrost_wild_models import PcHoarfrostWildInterruptionProof
from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof,PcDeferredTearsProof
from towr.domain.pc_bitter_hand_models import PcBitterHandPreparationProof
from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof
from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof
from towr.domain.pc_sigmar_favour_models import PcSigmarRecoveryProof
from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck
from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof


_OBSERVATIONS=(PcSigmarRecoveryProof,PcFaithHealingBoundaryProof,PcDeferredTearsProof,PcBitterHandPreparationProof,PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,PcFaithFreeMoveResult,
    PcDrownedProfileProof,PcDrownedMinionDefeatProof,PcLastRitesMinionAck,PcLastRitesProfileAck,PcJusticeDefeatProof,
    PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof,PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof,PcHoarfrostReactionProof,PcHoarfrostWildInterruptionProof,PcPortalMovementProof,PcPortalDismountMovementProof,
    PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck,PcPortalForcedMovementProof)


def _contact_geometry(battlefield):
    return (battlefield.spatial.graph,battlefield.spatial.placements,
        battlefield.close_pairs,battlefield.air_to_ground)


def pc_npc_knockout_source(history,actor):
    """The actual GM knockout, distinguished from defeat and confirmed death."""
    from towr.domain.pc_melee_result_models import PcProfileWoundProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
    from towr.domain.pc_last_rites_models import PcLastRitesMinionAck,PcLastRitesProfileAck,pc_last_rites_profile_receipt,validate_pc_last_rites_ack
    from towr.domain.minion_defeat_models import NpcDefeatDisposition
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    for index in range(len(history)-1,-1,-1):
        proof=history[index]
        from towr.domain.faith_morr_hazard_models import hazard_profile_outcome_at
        hazard=hazard_profile_outcome_at(history,index,actor)
        if hazard is not None:
            return (index,hazard[1]) if hazard[0] is NpcDefeatDisposition.KNOCKED_OUT else None
        if type(proof) is PcProfileWoundProof:
            decision=proof.decision
            if decision is not None and decision.target_id==actor and decision.gm_approved and proof.source.defeated:
                return (index,'npc:'+actor+':knockout:'+str(index)) if decision.disposition is NpcDefeatDisposition.KNOCKED_OUT else None
        elif type(proof) is PcCleavingProfileProof and proof.target_id==actor and proof.source.defeated:
            cleaving_wave_receipt(history[:index],proof)
            decision=proof.decision
            if decision is not None and decision.gm_approved:
                return (index,proof.wave_id+':knockout:'+actor) if decision.disposition is NpcDefeatDisposition.KNOCKED_OUT else None
        elif type(proof) is PcLastRitesMinionAck and proof.target_id==actor:
            if proof.source.history!=history[:index]:
                raise ValueError('Last Rites destruction lost its actual prior source')
            from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
            validate_pc_melee_source_types(proof.source.history,history[:index])
            validate_pc_last_rites_ack(proof.source,proof)
            return None
        elif (type(proof) is PcLastRitesProfileAck and proof.target_id==actor
                and proof.change.defeated and proof.decision is not None):
            pc_last_rites_profile_receipt(history[:index],proof)
            return (index,proof.id) if proof.decision.disposition is NpcDefeatDisposition.KNOCKED_OUT else None
        elif type(proof) is PcDrownedProfileProof and proof.target_id==actor and proof.change.defeated:
            paid=next((row for row in history[:index] if type(row) is PcPrayerEffectProof
                and row.id==proof.effect_id and type(row.effect) is PcDrownedPrayerEffect),None)
            if (paid is None or not _same(proof.source.history,history[:index]) or paid.effect.impact is None
                    or paid.effect.impact.profile_wound is None or paid.effect.impact.profile_wound.wounds_inflicted<1
                    or not _same(paid.effect.impact.profile_wound.state_change,proof.change)):
                raise ValueError('Drowned knockout lost its actual paid health source')
            decision=proof.decision
            if decision is not None and decision.gm_approved and decision.disposition is NpcDefeatDisposition.KNOCKED_OUT:
                return index,proof.id
            return None
        elif type(proof) is PcBitterProfileAck and proof.target_id==actor and proof.change.defeated:
            from towr.domain.pc_bitter_stagger_models import _pending_impact,_paid_for_impact
            from towr.domain.pc_ailment_prayer_models import pc_bitter_treatment
            if not _same(proof.source.history,history[:index]):raise ValueError('Bitter knockout lost its actual prior source')
            impact=_pending_impact(proof.source,proof.stagger_id);paid=_paid_for_impact(impact.source,impact)
            if impact.result.profile_wound is None or not impact.result.profile_wound.wounds_inflicted:
                raise ValueError('Bitter knockout needs its real positive Profile Wound')
            treatment=pc_bitter_treatment(impact.source,actor,paid.effect.result.patient.actor_id,
                paid.effect.result.selected_ids,paid.action.source_request.bitter_treatment_id)
            if treatment.priest_defeat_disposition is NpcDefeatDisposition.KNOCKED_OUT:
                return index,proof.id
            return None
    return None


def morr_proof_hand_actors(physical_state,proof):
    """Hands used during a transition, even if its final inventory is empty."""
    from towr.domain.pc_melee_result_models import PcRecoverProof,PcAttackProof,PcHelpProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof,pc_weapon_swap_hands
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    if type(proof) is PcPrayerEffectProof and proof.action.source_request.touch_hand is not None:
        return frozenset((proof.action.source_request.actor_id,))
    from towr.domain.pc_bitter_hand_models import PcBitterHandPreparationProof
    if type(proof) is PcBitterHandPreparationProof:
        return frozenset((proof.actor_id,)) if proof.used_hands else frozenset()
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    if type(proof) is PcTerrainTraversalProof:
        use=proof.request.staff_use
        return frozenset((proof.request.actor_id,)) if use is not None and use.used_hands else frozenset()
    if type(proof) is PcNpcRangedReloadProof:return frozenset((proof.request.actor_id,))
    if type(proof) is PcNpcShieldRecoverProof:
        return frozenset((proof.actor_id,))
    from towr.domain.pc_faith_casting_models import faith_casting_hand_actors
    casting=faith_casting_hand_actors(physical_state,proof)
    if casting:return casting
    if type(proof) is PcHelpProof:
        return frozenset((proof.request.actor_id,)) if proof.weapon_use is not None and proof.weapon_use.used_hands else frozenset()
    if type(proof) is PcRecoverProof:
        from towr.domain.pc_ally_recover_models import project_pc_standard_recover
        return (frozenset((proof.result.source_request.actor_id,))
            if project_pc_standard_recover(physical_state,proof.result.source_request,proof.result).used_hands
            else frozenset())
    if type(proof) is PcWeaponSwapProof:
        return frozenset((proof.actor_id,)) if pc_weapon_swap_hands(proof) else frozenset()
    if type(proof) in pc_kernel_attack_types():
        intent=proof.weapon_intent
        uses=(intent.attack_use,intent.protection_use
            if proof.request.kernel_request.attack.defender_test is not None else None)
        return frozenset(use.actor_id for use in uses if use is not None and use.used_hands)
    return frozenset()


def _observe_morr_contacts(physical_state,proof,faith_actors,protections,*,battlefield=None,
        physical_party=None,physical_enemies=None,physical_champions=None,physical_history=None,
        physical_pending_wound=None,physical_pending_actor=None,_portal_phase_id=None)->tuple[MorrMortalityLedger,...]:
    """Observe every contact against one canonical proposed set of bodies."""
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_faith_combat_models import faith_combat_proof_types,faith_combat_proof_id
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    if type(physical_state) is not PcMeleeState:
        raise TypeError('Morr observations require their actual native physical state')
    changes={'party':physical_state.party if physical_party is None else physical_party,
        'enemies':physical_state.enemies if physical_enemies is None else physical_enemies,
        'npc_champions':physical_state.npc_champions if physical_champions is None else physical_champions,
        'battlefield':physical_state.battlefield if battlefield is None else battlefield,
        'history':(*physical_state.history,proof) if physical_history is None else physical_history}
    pending=physical_pending_wound
    if pending is not None:
        # A table roll has not yet passed its real Near Miss window. Observe
        # the committed pre-Wound anatomy plus actual on-hit Conditions;
        # provisional death/limb records cannot interrupt another patient's ward.
        committed=pending.source_request.wound.state
        from towr.domain.pc_melee_result_models import PcAttackProof
        attack=next((row for row in reversed(changes['history']) if type(row) is PcAttackProof
            and row.execution.resolution.pending_character_wound==pending),None)
        if attack is not None:
            from towr.domain.pc_hit_condition_models import expected_pc_hit_target
            committed=expected_pc_hit_target(attack.request.kernel_request,
                attack.execution.resolution.attack.outcome,committed)[0]
        if physical_pending_actor in physical_state.source.pc_activation_order:
            changes['party']=tuple(replace(row,injury=committed)
                if row.actor_id==physical_pending_actor else row for row in changes['party'])
        else:
            changes['enemies']=tuple(replace(row,state=replace(row.state,injury=committed))
                if row.state.actor_id==physical_pending_actor else row for row in changes['enemies'])
    current=MorrPhysicalView(physical_state,changes)
    if any(type(changes[name]) is not tuple for name in ('party','enemies','npc_champions')):
        raise TypeError('Morr physical context retains its canonical actor tuples')
    hand_actors=morr_proof_hand_actors(physical_state,proof)
    combat=type(proof) in faith_combat_proof_types()
    prayer=type(proof) in (PcMorrPrayerResult,PcPrayerEffectProof)
    portal_phase=False
    if _portal_phase_id is not None:
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentRequest
        if (type(proof) is not PortalRouteSegmentRequest or type(_portal_phase_id) is not str
                or not _portal_phase_id.startswith(proof.id+':physical-contact:')):
            raise TypeError('owner-local contact observation needs its actual Portal phase source')
        portal_phase=True
    if type(proof) not in _OBSERVATIONS and not combat and not prayer and not portal_phase:
        raise TypeError('Morr observations require an actual admitted transition')
    replace(proof)
    proof_id=(_portal_phase_id if portal_phase else faith_combat_proof_id(proof,physical_state) if combat else
        proof.source_request.id if prayer else proof.id)
    if type(faith_actors) is not tuple or any(type(row) is not PcFaithActor for row in faith_actors):
        raise TypeError('Morr observations retain the exact native Faith actor tuple')
    for row in faith_actors:
        if replace(row)!=row:raise ValueError('Morr observations changed a canonical Faith actor')
    if len({row.actor_id for row in faith_actors})!=len(faith_actors):
        raise ValueError('Morr observations cannot duplicate a Faith actor')
    if type(protections) is not tuple or any(type(row) is not MorrMortalityLedger for row in protections):
        raise TypeError('Morr observations retain their complete immutable protection bank')
    if len({row.target_id for row in protections})!=len(protections):
        raise ValueError('Morr mortality has one actual body ledger per target')
    updated=[]
    for protection in protections:
        if replace(protection)!=protection:
            raise ValueError('Morr observation protection differs from its actual mortality prefix')
        if protection.battle_id!=physical_state.source.id:
            raise ValueError('Morr observation protection belongs to another actual battle')
        for contact in protection.current_contacts:
            activation=contact.activation
            owner=next((row for row in faith_actors if row.actor_id==activation.actor_id),None)
            if owner is None:
                raise ValueError('Morr observation cannot replace its actual acquired Faith owner')
            fact=owner.current_consciousness
            if fact is None:
                raise ValueError('Morr contact requires its explicit current consciousness fact')
            conscious=fact.conscious
            consciousness_source=fact.id
            injury=pc_actor_injury(current,owner.actor_id)
            owner_ledger=next((row for row in protections if row.target_id==owner.actor_id),None)
            if owner_ledger is None and owner.actor_id in physical_state.source.npc_activation_order:
                from towr.domain.pc_npc_distraction_models import _confirmed_death_source
                death=_confirmed_death_source(current.history,owner.actor_id)
                if death is not None:
                    conscious=False
                    consciousness_source=death
            if owner.actor_id in physical_state.source.npc_activation_order:
                knockout=pc_npc_knockout_source(current.history,owner.actor_id)
                if (knockout is not None and (not owner.consciousness_observations
                        or owner.consciousness_observations[-1].after_step_count<=knockout[0])):
                    conscious=False
                    consciousness_source=knockout[1]
            if ((type(injury) is CharacterInjuryState and injury.dead)
                    or owner_ledger is not None and owner_ledger.dead):
                conscious=False
                if owner_ledger is not None and owner_ledger.pending_causes:
                    consciousness_source=owner_ledger.pending_causes[-1].source_id
                else:
                    from towr.domain.pc_npc_distraction_models import _confirmed_death_source
                    consciousness_source=_confirmed_death_source(current.history,owner.actor_id) or proof_id
            if type(injury) is CharacterInjuryState:
                from towr.domain.pc_actor_models import pc_actor_character_body
                from towr.domain.pc_terminal_body_models import terminal_body_conscious
                body=pc_actor_character_body(current,owner.actor_id)
                if not terminal_body_conscious(body):
                    conscious=False
                    consciousness_source=next(row.current_facts.id for row in body.terminal_body if not row.current_facts.conscious)
            touching=contact.latest.touching_confirmed
            if owner.actor_id in hand_actors:touching=False
            if prayer and proof.source_request.actor_id==owner.actor_id:
                if type(proof) is PcMorrPrayerResult:
                    if proof.source_request.target_id!=protection.target_id:touching=False
                # Other Prayers are meditation, with no hand use or automatic
                # loss of a maintained two-hand contact merely by targeting.
            if type(proof) is PcMorrReleaseProof and proof.instance_id==activation.instance_id:
                if proof.actor_id!=activation.actor_id:
                    raise ValueError('Morr release cannot borrow another actor\'s invocation')
                touching=False
            snapshot=MorrContactSnapshot(proof_id+':contact:'+activation.instance_id+':'+str(len(contact.observations)+1),
                owner.actor_id,protection.target_id,current.battlefield,
                pc_actor_inventory(current,owner.actor_id),actor_tools(current,owner.actor_id),
                pc_actor_usable_hands(current,owner.actor_id),conscious,consciousness_source,
                touching,proof_id,owner.observance)
            # Repeated fixed-point passes add evidence only when a physical
            # or Faith fact actually changes, never duplicate clock/no-op rows.
            comparable=replace(snapshot,observation_id=contact.latest.observation_id,
                contact_source_id=contact.latest.contact_source_id,
                battlefield=(contact.latest.battlefield if _contact_geometry(snapshot.battlefield)
                    ==_contact_geometry(contact.latest.battlefield) else snapshot.battlefield))
            if comparable!=contact.latest:
                protection=append_morr_mortality(protection,observe_morr_contact(contact,snapshot))
        updated.append(protection)
    return tuple(updated)


def observe_pc_morr_context(state,proof,faith_actors)->tuple[MorrMortalityLedger,...]:
    """Observe the actual BEFORE frame with precisely the AFTER Faith fold."""
    from towr.domain.pc_melee_result_models import PcMeleeState
    if type(state) is not PcMeleeState:
        raise TypeError('Morr context requires the actual preceding native frame')
    if type(proof) not in _OBSERVATIONS:
        raise TypeError('Morr context requires an explicit native observation or movement proof')
    replace(proof)
    if state.faith_actors!=fold_pc_faith_actors(state.source,state.history):
        raise ValueError('Morr context received a stale preceding Faith actor bank')
    expected=fold_pc_faith_actors(state.source,(*state.history,proof))
    if type(faith_actors) is not tuple or faith_actors!=expected:
        raise ValueError('Morr observations must use the exact subsequent native Faith fold')
    if type(proof) is PcFaithFreeMoveResult:
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        if proof.request.source!=state:
            raise ValueError('Morr movement must retain its actual preceding native frame')
        validate_pc_melee_source_types(proof.request.source,state)
    if type(proof) in (PcPortalMovementProof,PcPortalDismountMovementProof,PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalForcedMovementProof) and proof.source is not state:
        raise ValueError('Morr Portal movement must retain its actual preceding native frame')
    return _observe_morr_contacts(state,proof,faith_actors,state.morr_protections,
        battlefield=(proof.battlefield if type(proof) in (PcFaithFreeMoveResult,PcPortalDismountMovementProof,PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalForcedMovementProof) else
            proof.result.battlefield if type(proof) is PcPortalMovementProof else state.battlefield),
        physical_pending_wound=state.pending_wound,physical_pending_actor=state.pending_actor_id)
