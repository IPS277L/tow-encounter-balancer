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
from towr.domain.pc_morr_hand_models import PcMorrHandPreparationProof
from towr.domain.pc_faith_vigil_models import PcFaithVigilProof
from towr.domain.pc_beast_command_models import PcBeastDepartureCancelledProof,PcBeastDepartureIntentProof,PcBeastDepartureProof,PcBeastCommandCompletionProof,PcBeastBattleEndProof
from towr.domain.pc_beast_movement_models import PcBeastMovementProof
from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof
from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof
from towr.domain.pc_sigmar_favour_models import PcSigmarRecoveryProof
from towr.domain.pc_miracle_models import PcMiracleProof
from towr.domain.pc_miracle_end_models import PcMiracleBattleEndProof
from towr.domain.pc_reinforcement_end_models import PcReinforcementBattleEndProof
from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck
from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof


from towr.domain.pc_water_hazard_models import WATER_HAZARD_PROOFS
from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
from towr.domain.pc_water_rescue_models import PcWaterRescueProof
from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
from towr.domain.pc_faith_battle_end_models import PcFaithBattleEndProof

from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof

from towr.domain.pc_ingestion_models import INGESTION_PROOFS

_OBSERVATIONS=(*INGESTION_PROOFS,PcFeignedFlightProof,PcFaithBattleEndProof,*WATER_HAZARD_PROOFS,PcWaterRouteContinuationProof,PcWaterRescueProof,PcWaterManoeuvreCompletionProof,PcMiracleProof,PcMiracleBattleEndProof,PcSigmarRecoveryProof,PcFaithHealingBoundaryProof,PcDeferredTearsProof,PcBitterHandPreparationProof,PcMorrHandPreparationProof,PcFaithVigilProof,PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,PcFaithFreeMoveResult,
    PcBeastMovementProof,PcBeastDepartureCancelledProof,PcBeastDepartureIntentProof,PcBeastDepartureProof,PcBeastCommandCompletionProof,PcBeastBattleEndProof,
    PcDrownedProfileProof,PcDrownedMinionDefeatProof,PcLastRitesMinionAck,PcLastRitesProfileAck,PcJusticeDefeatProof,
    PcBitterStaggerProof,PcBitterProfileAck,PcBitterGiveGroundProof,PcHazardStaggerProof,PcHazardProfileAck,PcHazardConditionsProof,PcHoarfrostReactionProof,PcHoarfrostWildInterruptionProof,PcPortalMovementProof,PcPortalDismountMovementProof,
    PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalGiveGroundProfileAck,PcPortalForcedMovementProof)


def _contact_geometry(battlefield):
    return (battlefield.spatial.graph,battlefield.spatial.placements,
        battlefield.close_pairs,battlefield.air_to_ground)


def _closed_archived_contact(contact,expected):
    """Retain real, already broken contact evidence without new geometry."""
    from towr.domain.faith_morr_contact_models import MorrContactLedger
    from towr.domain.faith_prayer_test_models import _same
    if (type(contact) is not MorrContactLedger or type(expected) is not MorrContactLedger
            or not _same(contact,replace(contact)) or not _same(expected,replace(expected))):
        raise TypeError('departed Morr contact retains its exact canonical actual ledger')
    if (not _same(contact,expected) or not contact.physically_broken or contact.active
            or contact.latest.touching_confirmed):
        raise ValueError('departed Morr contact must preserve its actual physically closed ending evidence')
    return contact


def _departed_morr_archive(state):
    """Read the exact settlement before actual departed placements disappeared.

    This projects only the already admitted terminal event into local values.
    Its before-frame has no departed receipt, so it never archives itself or
    constructs another native frame. Earlier physical break evidence survives.
    """
    if not getattr(state,'morr_protections',()):return (),{}
    from towr.domain.pc_reinforcement_models import pc_reinforcement_bank
    from towr.domain.pc_reinforcement_end_models import _ending,PcReinforcementEndReceipt
    from towr.domain.faith_prayer_test_models import _same
    departed=tuple(row for row in pc_reinforcement_bank(state)
        if row.battle_end is not None and row.battle_end.departed)
    if not departed:return (),{}
    ending=_ending(state.history)
    if ending is None:raise ValueError('departed Morr body needs its actual historical battle ending')
    ids=tuple(row.source.actor_id for row in departed)
    for row in departed:
        receipt=row.battle_end
        if (type(receipt) is not PcReinforcementEndReceipt or not _same(receipt.proof,ending)
                or not _same(receipt.source,row.source)):
            raise ValueError('departed Morr body cannot borrow another actual arrival or ending')
        if any(place.entity_id==row.source.actor_id for place in state.battlefield.spatial.placements):
            raise ValueError('departed Morr body cannot keep a current physical placement')
    from towr.domain.pc_morr_combat_models import settle_morr_contacts
    changes={}
    settle_morr_contacts(ending.source,ending,changes)
    expected={row.target_id:row for row in changes['morr_protections']}
    for row in departed:
        ledger=expected.get(row.source.actor_id)
        if ledger is None:continue
        if ledger.dead or ledger.pending_causes or not _same(row.snapshot.state.injury,ledger.state):
            raise ValueError('departed Morr body must preserve its living settled injury without new harm')
    return ids,expected


def _archived_departed_morr_ledger(protection,departed_ids,expected):
    """Only a departed target's complete unchanged terminal ledger is frozen."""
    if protection.target_id not in departed_ids:return False
    from towr.domain.faith_prayer_test_models import _same
    original=expected.get(protection.target_id)
    if original is None or not _same(protection,original):
        raise ValueError('departed Morr body cannot change its actual archived mortality prefix')
    for contact in protection.current_contacts:
        prior=next((row for row in original.current_contacts
            if row.activation.instance_id==contact.activation.instance_id),None)
        _closed_archived_contact(contact,prior)
    return True


def _archived_departed_morr_contact(contact,departed_ids,expected):
    """An original target retains only its departed priest's closed contact."""
    if contact.activation.actor_id not in departed_ids:return False
    original=expected.get(contact.initial.target_id)
    prior=(None if original is None else next((row for row in original.current_contacts
        if row.activation.instance_id==contact.activation.instance_id),None))
    _closed_archived_contact(contact,prior)
    return True


def pc_npc_knockout_source(history,actor):
    """The actual GM knockout, distinguished from defeat and confirmed death."""
    from towr.domain.pc_melee_result_models import PcProfileWoundProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
    from towr.domain.pc_last_rites_models import PcLastRitesMinionAck,PcLastRitesProfileAck,pc_last_rites_profile_receipt,validate_pc_last_rites_ack
    from towr.domain.minion_defeat_models import NpcDefeatDisposition
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    from towr.domain.pc_miracle_life_models import current_life_start
    # Include the actual returned-body receipt itself: its explicit current
    # consciousness replaces any earlier KO, while later receipts keep their
    # original full-prefix indexes for source validation.
    first=max(0,current_life_start(history,actor)-1)
    for index in range(len(history)-1,first-1,-1):
        proof=history[index]
        if type(proof) is PcMiracleProof:
            if not _same(proof.source.history,history[:index]) or not _same(proof,replace(proof)):
                raise ValueError('Miracle body recovery lost its exact actual source prefix')
            recovery=next((row for row in (*proof.recoveries,*proof.returns) if row.spec.target_id==actor
                and row.spec.body_function is not None),None)
            if recovery is not None:
                return None if recovery.spec.body_function.conscious else (index,proof.id+':unconscious:'+actor)
        from towr.domain.faith_morr_hazard_models import hazard_profile_outcome_at
        from towr.domain.pc_martyr_models import pc_martyr_profile_outcome_at
        martyr=pc_martyr_profile_outcome_at(history,index,actor)
        if martyr is not None:
            return (index,martyr[1]) if martyr[0] is NpcDefeatDisposition.KNOCKED_OUT else None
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
    from towr.domain.faith_morr_inventory_preparation_models import (
        MorrInventoryPreparation,inventory_preparation_types,inventory_preparation_actor,
    )
    if type(proof) in inventory_preparation_types():
        actor=inventory_preparation_actor(physical_state,proof)
        return frozenset((actor,)) if MorrInventoryPreparation(physical_state,proof).used_hands else frozenset()
    from towr.domain.pc_melee_result_models import PcRecoverProof,PcAttackProof,PcHelpProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof,pc_weapon_swap_hands
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.faith_morr_inventory_recover_models import (
        inventory_recover_types,inventory_recover_execution,MorrInventoryRecover,
    )
    if type(proof) in inventory_recover_types():
        actor=inventory_recover_execution(proof).source_request.actor_id
        return frozenset((actor,)) if MorrInventoryRecover(physical_state,proof,actor).used_hands else frozenset()
    from towr.domain.faith_morr_ranged_action_models import MorrRangedAction,ranged_action_types
    if type(proof) in ranged_action_types():
        return frozenset((proof.request.actor_id,)) if MorrRangedAction(physical_state,proof).used_hands else frozenset()
    from towr.domain.pc_faith_ordinary_mortality import ordinary_magic_hand_actors
    ordinary=ordinary_magic_hand_actors(physical_state,proof)
    if ordinary:return ordinary
    if type(proof) is PcPrayerEffectProof and proof.action.source_request.touch_hand is not None:
        return frozenset((proof.action.source_request.actor_id,))
    from towr.domain.pc_bitter_hand_models import PcBitterHandPreparationProof
    from towr.domain.pc_morr_hand_models import PcMorrHandPreparationProof
    if type(proof) in (PcBitterHandPreparationProof,PcMorrHandPreparationProof):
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
        physical_summons=None,physical_reinforcements=None,physical_pending_wound=None,physical_pending_actor=None,_portal_phase_id=None)->tuple[MorrMortalityLedger,...]:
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
        'summons':physical_state.summons if physical_summons is None else physical_summons,
        'reinforcements':physical_state.reinforcements if physical_reinforcements is None else physical_reinforcements,
        'battlefield':physical_state.battlefield if battlefield is None else battlefield,
        'history':(*physical_state.history,proof) if physical_history is None else physical_history}
    pending=physical_pending_wound
    if pending is not None:
        # A table roll has not yet passed its real Near Miss window. Observe
        # the committed pre-Wound anatomy plus actual on-hit Conditions;
        # provisional death/limb records cannot interrupt another patient's ward.
        committed=pending.source_request.wound.state
        from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
        attack=next((row for row in reversed(changes['history']) if type(row) in pc_kernel_attack_types()
            and pc_kernel_resolution(row).pending_character_wound==pending),None)
        if attack is not None:
            from towr.domain.pc_hit_condition_models import expected_pc_hit_target
            committed=expected_pc_hit_target(attack.request.kernel_request,
                pc_kernel_resolution(attack).attack.outcome,committed)[0]
        if physical_pending_actor in physical_state.source.pc_activation_order:
            changes['party']=tuple(replace(row,injury=committed)
                if row.actor_id==physical_pending_actor else row for row in changes['party'])
        else:
            from towr.domain.pc_actor_models import pc_actor_npc_update
            changes.update(pc_actor_npc_update(MorrPhysicalView(physical_state,changes),physical_pending_actor,injury=committed))
    current=MorrPhysicalView(physical_state,changes)
    if any(type(changes[name]) is not tuple for name in ('party','enemies','npc_champions')):
        raise TypeError('Morr physical context retains its canonical actor tuples')
    hand_actors=morr_proof_hand_actors(physical_state,proof)
    combat=type(proof) in faith_combat_proof_types()
    from towr.domain.pc_summon_models import PcSummonBattleEndProof
    summon_end=type(proof) is PcSummonBattleEndProof
    miracle_end=type(proof) is PcMiracleBattleEndProof
    reinforcement_end=type(proof) is PcReinforcementBattleEndProof
    if reinforcement_end:
        from towr.domain.pc_reinforcement_end_models import _header
        from towr.domain.faith_prayer_test_models import _same
        if not _same(proof.source,physical_state):
            raise ValueError('reinforcement ending lost its actual mortality before source')
        _header(proof)
    if miracle_end:
        from towr.domain.faith_prayer_test_models import _same
        if not _same(proof.source,physical_state) or not _same(proof,replace(proof)):
            raise ValueError('Morr battle end observation lost its exact actual terminal before source')
    from towr.domain.pc_martyr_models import MARTYR_NATIVE_PROOFS
    martyr=type(proof) in MARTYR_NATIVE_PROOFS
    prayer=type(proof) in (PcMorrPrayerResult,PcPrayerEffectProof)
    portal_phase=False
    if _portal_phase_id is not None:
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentRequest
        if (type(proof) is not PortalRouteSegmentRequest or type(_portal_phase_id) is not str
                or not _portal_phase_id.startswith(proof.id+':physical-contact:')):
            raise TypeError('owner-local contact observation needs its actual Portal phase source')
        portal_phase=True
    if type(proof) not in _OBSERVATIONS and not combat and not prayer and not portal_phase and not summon_end and not martyr and not reinforcement_end:
        raise TypeError('Morr observations require an actual admitted transition')
    if not reinforcement_end:replace(proof)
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
    departed_ids,archived=_departed_morr_archive(current)
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture
    from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
    rift_departed = frozenset(rift_departed_actor_ids(current))
    departed_bodies = {row.actor_id for row in current.history if type(row) is PcDaemonDeparture} | rift_departed
    updated=[]
    for protection in protections:
        if replace(protection)!=protection:
            raise ValueError('Morr observation protection differs from its actual mortality prefix')
        if protection.battle_id!=physical_state.source.id:
            raise ValueError('Morr observation protection belongs to another actual battle')
        if _archived_departed_morr_ledger(protection,departed_ids,archived):
            updated.append(protection)
            continue
        for contact in protection.current_contacts:
            activation=contact.activation
            if _archived_departed_morr_contact(contact,departed_ids,archived):continue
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
            from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
            npc_ids=pc_npc_actor_ids(physical_state)
            if owner_ledger is None and owner.actor_id in npc_ids:
                from towr.domain.pc_npc_distraction_models import _confirmed_death_source
                death=_confirmed_death_source(current.history,owner.actor_id)
                if death is not None:
                    conscious=False
                    consciousness_source=death
            if owner.actor_id in npc_ids:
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
            if protection.target_id in departed_bodies or owner.actor_id in rift_departed:
                touching=False
            if miracle_end or reinforcement_end or (summon_end and any(row.source.actor_id==protection.target_id for row in physical_state.summons)):
                touching=False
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
    if type(proof) in (PcFeignedFlightProof,PcPortalMovementProof,PcPortalDismountMovementProof,PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalForcedMovementProof) and proof.source is not state:
        raise ValueError('Morr Portal movement must retain its actual preceding native frame')
    return _observe_morr_contacts(state,proof,faith_actors,state.morr_protections,
        battlefield=(proof.battlefield if type(proof) in (PcFeignedFlightProof,PcFaithFreeMoveResult,PcPortalDismountMovementProof,PcPortalManoeuvreProof,PcPortalGiveGroundProof,PcPortalForcedMovementProof) else
            proof.result.battlefield if type(proof) is PcPortalMovementProof else state.battlefield),
        physical_pending_wound=state.pending_wound,physical_pending_actor=state.pending_actor_id)
