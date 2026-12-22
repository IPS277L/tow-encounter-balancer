"""Ulric Favour from actual native accepted Wounds and Melee Attacks.

This fold consumes completed Tests, never predictions or target selection.
The closed native journal retains each preceding frame for Condition sources.
"""
from dataclasses import replace


def _impact_wound(request,result):
    """The literal Profile Wound produced by an already accepted Stagger impact."""
    if result is None or result.profile_wound is None:return ()
    from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
    wound=profile_wound_request_for_impact(request,
        replace(request.target_state,conditions=result.stagger.state))
    return ((result.profile_wound,wound),)


def _ulric_wounds(before,proof):
    """Finite actual application paths, excluding rolls and profile ACK copies.

    Character harm counts at acceptance, so Near Miss and Martyr routing never
    grant the original target a bonus. Profile harm retains its complete actual
    request; no comparison of cached HP can manufacture a new Wound.
    """
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.pc_weapon_area_models import (PcWeaponHazardProof,PcWeaponHazardCompletionProof,
        weapon_hazard_resolution_request)
    from towr.domain.pc_falling_models import (PcFallingProof,PcFallingAcknowledgementProof,
        falling_hazard_request)
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof,water_hazard_resolution_request
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_hazard_resolution_request
    from towr.domain.pc_martyr_models import PcMartyrWoundProof
    from towr.domain.injury_models import ProfileWoundResult,ProfileWoundRequest,ProfileNpcType
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof,PcBlunderbussNearbyProof
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
    from towr.domain.pc_last_rites_models import PcLastRitesPrayerEffect,PcLastRitesWoundImpact
    from towr.domain.pc_magic_models import (PcMagicEffectProof,magic_effect_stagger_request,
        magic_effect_profile_wound_request)
    from towr.domain.resolution_models import StaggerImpactResult
    from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleCompletionResult
    if type(proof) in (PcWoundCompletionProof,PcWeaponHazardCompletionProof,PcFallingAcknowledgementProof,PcWaterHazardCompletionProof,PcIngestionCompletionProof):
        return ((proof.completion,None),)
    if type(proof) is PcMartyrWoundProof:
        return ((proof.result,proof.route.preparation.wound),) if type(proof.result) is ProfileWoundResult else ()
    if type(proof) in (PcWeaponHazardProof,PcFallingProof,PcWaterHazardProof,PcIngestionProof):
        result=proof.result
        if result is None or result.profile_wound is None:return ()
        request=(ingestion_hazard_resolution_request(proof.request,proof.test) if type(proof) is PcIngestionProof else
            weapon_hazard_resolution_request(proof.request,proof.test)
            if type(proof) is PcWeaponHazardProof else water_hazard_resolution_request(proof.request,proof.test)
                if type(proof) is PcWaterHazardProof else falling_hazard_request(proof.request,proof.test))
        wound=ProfileWoundRequest(request.id+':wound',ProfileNpcType(request.target_policy.value),
            request.target_state,additional_wounds=request.additional_profile_wounds,base_wounds=result.shortfall,
            negation_options=request.wound_negation_options,target_id=request.target_id,
            living_profile_harm=request.living_profile_harm)
        return ((result.profile_wound,wound),)
    if type(proof) in (PcCleavingTargetProof,PcWarpedFormTargetProof,PcBlunderbussTargetProof,
            PcHazardStaggerProof,PcBitterStaggerProof):
        return _impact_wound(proof.request,proof.result)
    if type(proof) is PcBlunderbussNearbyProof:
        return tuple(pair for request,result in zip(proof.request.targets,proof.result.targets)
            for pair in _impact_wound(request.impact,result.impact))
    if type(proof) is PcPortalGiveGroundProof:
        return _impact_wound(proof.fallback_request,proof.fallback_result)
    if type(proof) is PcPrayerEffectProof:
        effect=proof.effect
        if type(effect) is PcDrownedPrayerEffect:
            return _impact_wound(effect.impact_request,effect.impact)
        if type(effect) is PcLastRitesPrayerEffect and type(effect.effect) is PcLastRitesWoundImpact:
            impact=effect.effect
            return ((impact.result,impact.preparation.wound),) if type(impact.result) is ProfileWoundResult else ()
    if type(proof) is PcMagicEffectProof:
        result=proof.result
        if type(result) is FixedCharacterWoundLifecycleCompletionResult:return ((result,None),)
        if type(result) not in (StaggerImpactResult,ProfileWoundResult):return ()
        if before is None:raise ValueError('Ulric Magic Wound lost its actual preceding native source')
        if type(result) is StaggerImpactResult:
            return _impact_wound(magic_effect_stagger_request(before,proof.task),result)
        return ((result,magic_effect_profile_wound_request(before,proof.task)),)
    return ()


def pc_ulric_ledger(state,actor):
    from towr.domain.talent_models import DeityId
    from towr.domain.pc_faith_models import actor_faith,initial_pc_faith,fold_pc_faith_actors
    owner=actor_faith(state,actor)
    if owner is None or owner.observance.source.access.deity is not DeityId.ULRIC:return None
    from towr.domain.faith_ulric_favour_models import (UlricFavourLedger,UlricWoundEvent,
        UlricAttackReceipt,prepare_ulric_attack,ULRIC_NEXT_MELEE_RULE_ID)
    from towr.domain.faith_attack_source_models import FaithMeleeAttackWitness
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.test_models import Skill
    from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleCompletionResult
    initial=next((row for row in initial_pc_faith(state.source) if row.actor_id==actor),None)
    birth=-1
    if initial is None:
        from towr.domain.pc_reinforcement_models import pc_reinforcement
        from towr.domain.pc_faith_models import initial_npc_faith_for_source
        from towr.domain.pc_reinforcement_arrival_models import reinforcement_consciousness
        row=pc_reinforcement(state,actor)
        if row is None:raise ValueError('Ulric owner lost its actual paid acquisition source')
        initial=initial_npc_faith_for_source(row.source.initial_snapshot,state.source.id,
            consciousness=reinforcement_consciousness(row.source.arrival))
        from towr.domain.faith_prayer_test_models import _same
        birth=next(index for index,proof in enumerate(state.history) if _same(proof,row.source.proof))
    ledger=UlricFavourLedger(initial.observance)
    frames={row.after_step_count:row.source for row in state.faith_combat_steps}
    witnessed={}
    for index,proof in enumerate(state.history):
        if index<=birth:continue
        wounds=_ulric_wounds(frames.get(index),proof)
        if type(proof) in pc_kernel_attack_types():
            resolution=pc_kernel_resolution(proof)
            current=next(row.observance for row in fold_pc_faith_actors(state.source,state.history[:index]) if row.actor_id==actor)
            if proof.request.actor_id==actor and proof.weapon_intent.attack_skill is Skill.MELEE:
                use=proof.weapon_intent.attack_use
                actual_before=frames.get(index)
                if actual_before is None:raise ValueError('Ulric Attack requires its actual preceding native Condition source')
                test=proof.request.kernel_request.attack.attacker_test
                base=replace(test,quality_modifiers=tuple(row for row in test.quality_modifiers
                    if row.rule_id!=ULRIC_NEXT_MELEE_RULE_ID))
                prepared=prepare_ulric_attack(ledger,current,use,Skill.MELEE,base,pc_actor_injury(actual_before,actor).conditions)
                witness=FaithMeleeAttackWitness(state.source.id,actor,use,proof.request.kernel_request,resolution)
                ledger=replace(ledger,events=(*ledger.events,UlricAttackReceipt(prepared,witness)))
            if proof.request.target_id==actor and resolution.profile_wound is not None:
                from towr.rules.kernel import profile_wound_request_for_kernel
                request=profile_wound_request_for_kernel(proof.request.kernel_request,resolution)
                wounds=(*wounds,(resolution.profile_wound,request))
        for wound,request in wounds:
            target=(request.target_id if request is not None else
                (wound.source_request.pending.source_request.target_id
                    if type(wound) is FixedCharacterWoundLifecycleCompletionResult
                    else wound.source_request.roll.source_request.target_id))
            if target!=actor:continue
            current=next(row.observance for row in fold_pc_faith_actors(state.source,state.history[:index]) if row.actor_id==actor)
            event=UlricWoundEvent(current,wound,request)
            previous=witnessed.get(event.wound_id)
            if previous is not None:
                from towr.domain.faith_prayer_test_models import _same
                if not _same(previous,(wound,request)):
                    raise ValueError('Ulric repeated Wound acknowledgement replaced its actual source')
                continue
            witnessed[event.wound_id]=(wound,request)
            ledger=replace(ledger,events=(*ledger.events,event))
    return ledger


def innate_ulric_pending(state,actor):
    """Accepted Wounds and actual own Melee consume the printed priest's bonus."""
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    source = actor_npc_support(state,actor)
    if source is None or not source.ulrics_favour:
        return False
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_npc_wound_models import acknowledged_brute_crossing
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardCompletionProof
    from towr.domain.pc_falling_models import PcFallingAcknowledgementProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardCompletionProof
    from towr.domain.pc_ingestion_models import PcIngestionCompletionProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleCompletionResult,CharacterWoundLifecycleOutcome
    from towr.domain.test_models import Skill
    for index,proof in reversed(tuple(bilocation_body_history(state,actor))):
        if type(proof) in pc_kernel_attack_types() and proof.request.actor_id==actor and (
                proof.weapon_intent.attack_skill is Skill.MELEE and not proof.weapon_intent.mount_attack):
            return False
        if type(proof) in (PcWoundCompletionProof,PcWeaponHazardCompletionProof,PcFallingAcknowledgementProof,
                PcWaterHazardCompletionProof,PcIngestionCompletionProof):
            completion=proof.completion
            if (completion.source_request.roll.source_request.target_id==actor
                    and completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED):
                return True
        if (type(proof) is PcMagicEffectProof and proof.task.target_id==actor
                and type(proof.result) is FixedCharacterWoundLifecycleCompletionResult):
            return True
        crossing=acknowledged_brute_crossing(state.history,index)
        if crossing is not None and crossing[0]==actor and crossing[1].current_wounds>crossing[1].previous_wounds:
            return True
    return False


def pc_ulric_attack_test(state,use,test,*,actor_id=None):
    from towr.domain.test_models import Skill
    if use is not None and use.skill is not Skill.MELEE:return test
    if use is None and actor_id is None:return test
    actor=use.actor_id if use is not None else actor_id
    if actor_id is not None and actor_id!=actor:raise ValueError('Ulric Attack actor differs from its actual weapon owner')
    ledger=pc_ulric_ledger(state,actor) if state.faith_actors else None
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions=pc_actor_injury(state,actor).conditions
    if ledger is not None:
        from towr.domain.pc_faith_models import actor_faith
        from towr.domain.faith_ulric_favour_models import prepare_ulric_attack
        test=prepare_ulric_attack(ledger,actor_faith(state,actor).observance,use,Skill.MELEE,test,conditions).test
    from towr.domain.condition_models import Condition
    if not conditions.has(Condition.DRAINED) and innate_ulric_pending(state,actor):
        from towr.domain.faith_ulric_favour_models import ULRIC_NEXT_MELEE_RULE_ID
        from towr.domain.test_models import QualityModifier,TestQuality
        test=replace(test,quality_modifiers=tuple(dict.fromkeys((*test.quality_modifiers,
            QualityModifier(ULRIC_NEXT_MELEE_RULE_ID,TestQuality.GLORIOUS)))))
    return test
