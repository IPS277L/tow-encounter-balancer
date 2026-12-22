"""Actual poison/disease symptoms and paid Bitter Carthasis, PG VII149.

Initial diseases are explicit scene sources. The native journal retains each
paid cure, GM Complication and completed Dawn, rather than a mutable counter.
"""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_ailment_prayer_models import (
    FaithAilmentState,FaithAilmentHistory,BitterCarthasisResult,
)
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
from towr.domain.faith_prayer_test_models import PrayerTestRequest,_same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,WoundConditionEffect


def _initial(source):
    context=None if source.battlefield is None else source.battlefield.faith_context
    rows=() if context is None else context.ailments
    if type(rows) is not tuple or any(type(row) is not FaithAilmentState or not _same(row,replace(row)) for row in rows):
        raise TypeError('initial ailments retain their actual immutable GM scene sources')
    actors=(*source.pc_activation_order,*source.npc_activation_order)
    if len({row.actor_id for row in rows})!=len(rows) or any(row.actor_id not in actors for row in rows):
        raise ValueError('initial ailments require unique actual scene actors')
    if any(row.transferred for row in rows):
        raise ValueError('transferred symptoms require a real paid Bitter Carthasis, not an initial invented invocation')
    bank={row.actor_id:row for row in rows}
    return tuple(bank.get(actor,FaithAilmentState(actor)) for actor in actors)


def _records(state):
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof
    from towr.domain.pc_ingestion_models import PcIngestionAilmentProof
    return tuple(proof.effect.result if type(proof) is PcPrayerEffectProof else
            proof.result if type(proof) is PcIngestionAilmentProof else proof.boundary
        for proof in state.history if (type(proof) is PcPrayerEffectProof and type(proof.effect) is PcBitterPrayerEffect)
            or type(proof) in (PcFaithHealingBoundaryProof,PcIngestionAilmentProof))


def pc_ailment_history(state,*,extra=())->FaithAilmentHistory:
    if type(extra) is not tuple:raise TypeError('ailment history extensions retain exact actual receipts')
    return FaithAilmentHistory(_initial(state.source),(*_records(state),*extra))


def pc_ailment_state(state,actor)->FaithAilmentState:
    current=next((row for row in pc_ailment_history(state).current if row.actor_id==actor),None)
    if current is None:
        from towr.domain.pc_actor_models import pc_actor_side
        pc_actor_side(state,actor)
        # A retained companion has no declared initial ailments. This does
        # not manufacture a new history body or permit a transfer to it.
        return FaithAilmentState(actor)
    return current


def _has_sources(state):
    source=getattr(state,'source',None)
    battlefield=None if source is None else getattr(source,'battlefield',None)
    context=None if battlefield is None else getattr(battlefield,'faith_context',None)
    return bool(getattr(context,'ailments',()) or getattr(battlefield,'toxin_exposures',()))


def validate_pc_initial_ailments(source):
    """Reject symptoms whose mandatory Tests have no actual supplied profile."""
    from towr.domain.test_models import Skill
    rows=tuple(row for row in _initial(source) if row.conditions.intersection(
        (Condition.ABLAZE,Condition.CRITICALLY_INJURED)))
    if not rows:return
    # Ablaze's mandatory end-phase Hazard and Critically Injured both use
    # actual Endurance. Athletics is an optional extinguishing action, not
    # a substitute for the fire Hazard. Generated actors retain the profile
    # in their complete component source rather than a Protection option.
    from towr.domain.pc_faith_admission_models import _sources,_require_test
    context=source.battlefield.faith_context
    bodies={body.actor_id:body for body in _sources(source,context) if body.actor_id is not None}
    for row in rows:
        _require_test(bodies[row.actor_id],Skill.ENDURANCE,'initial ailment consequence')


def pc_ailment_conditions(state,actor)->frozenset[Condition]:
    if not _has_sources(state):return frozenset()
    return pc_ailment_state(state,actor).conditions


def pc_ailment_retained_injury(state,actor,injury):
    """The exact body after restoring only its actual ongoing ailment causes."""
    if not _has_sources(state):return injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_bitter_stagger_models import pc_pending_bitter_stagger
    if _confirmed_dead(state,actor,injury):return injury
    current=pc_ailment_conditions(state,actor)-frozenset(row.condition for row in injury.conditions.immunities)
    pending=pc_pending_bitter_stagger(state)
    if pending is not None and pending.effect.result.priest.actor_id==actor:
        current-=frozenset((Condition.STAGGERED,))
    if current<=injury.conditions.conditions:return injury
    return replace(injury,conditions=injury.conditions.replacing(injury.conditions.conditions|current))


def pc_ailment_test_modifiers(state,actor,skill):
    if not _has_sources(state):return ()
    return pc_ailment_state(state,actor).test_modifiers(skill)


def pc_bitter_treatment(state,actor,target,selected_ids,treatment_id):
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    treatment=(None if context is None else next((row for row in context.ailment_treatments
        if row.id==treatment_id),None))
    if (treatment is None or treatment.actor_id!=actor or treatment.target_id!=target
            or not set(selected_ids)<=set(treatment.available_ailment_ids)):
        raise ValueError('Bitter treatment needs its declared actual pair/context and available ailment sources before RNG')
    if actor in state.source.pc_activation_order and treatment.priest_defeat_disposition is not None:
        raise ValueError('PC Bitter treatment cannot borrow an NPC self-harm disposition')
    if actor not in state.source.pc_activation_order and treatment.complication_on_success_counts:
        patient=pc_ailment_state(state,target)
        selected=tuple(row for row in patient.ailments if row.id in selected_ids)
        if any(Condition.STAGGERED in row.conditions for row in selected) and treatment.priest_defeat_disposition is None:
            raise ValueError('potential Bitter NPC Stagger price needs its actual GM self-harm disposition before RNG')
    return treatment


def validate_pc_bitter_selection(state,actor,targets,selected_ids):
    if len(targets)!=1 or targets==(actor,):raise ValueError('Bitter Carthasis chooses one other actual patient')
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if any(_confirmed_dead(state,name,pc_actor_injury(state,name)) for name in (actor,targets[0])):
        raise ValueError('Bitter Carthasis cannot cure or transfer symptoms to a dead body')
    if state.battlefield is None or battlefield_range(state.battlefield,actor,targets[0]) is not RangedWeaponRange.CLOSE:
        raise ValueError('Bitter touching requires actual Close before its Test')
    if (type(selected_ids) is not tuple or not selected_ids
            or any(type(row) is not str or not row.strip() for row in selected_ids)
            or len(set(selected_ids))!=len(selected_ids)):
        raise TypeError('Bitter Carthasis commits actual distinct ailment IDs before its Test')
    ailments={row.id:row for row in pc_ailment_state(state,targets[0]).ailments}
    if not set(selected_ids)<=ailments.keys():raise ValueError('Bitter Carthasis cannot select a missing ailment')


def apply_initial_pc_ailments(source,values):
    """Merge real initial symptoms before native frame construction, no HP use."""
    initial={row.actor_id:row.conditions for row in _initial(source) if row.conditions}
    if not initial:return
    values['party']=tuple(replace(row,injury=replace(row.injury,
        conditions=row.injury.conditions.replacing(row.injury.conditions.conditions|initial.get(row.actor_id,frozenset()))))
        for row in values['party'])
    values['enemies']=tuple(replace(row,state=replace(row.state,injury=replace(row.state.injury,
        conditions=row.state.injury.conditions.replacing(row.state.injury.conditions.conditions|initial.get(row.state.actor_id,frozenset())))))
        for row in values['enemies'])
    # Champion metadata contains only Wound provenance, not another HP body.


def _ordinary_application_conditions(state,actor,*,body=None):
    """Literal independent on-hit applications, retired by actual recovery.

    Staggered has its separate canonical price and adrenaline source owner;
    it never passes through the simple Condition application branch here.
    """
    from towr.domain.pc_melee_result_models import PcAttackProof,PcRecoverProof,PcProfileWoundProof,PcWoundCompletionProof
    from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
    from towr.domain.pc_magic_models import PcNpcMagicRecoverProof
    from towr.domain.pc_sigmar_favour_models import PcSigmarRecoveryProof
    from towr.domain.pc_innate_priest_models import PcInnateSigmarProof,PcInnateBeaconProof
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof
    from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,validate_pc_drowned_ack
    from towr.domain.pc_last_rites_models import PcLastRitesProfileAck,pc_last_rites_profile_receipt
    from towr.domain.pc_npc_wound_models import profile_wound_condition_sources
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_companion
    from towr.domain.recover_models import RecoverStandardResult
    from towr.domain.pc_investigation_models import PcInvestigationProof, clue_restarted_attention
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof, transient_condition_application
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_spectral_steed_models import PcSpectralMountProof
    active=set()
    for index,proof in bilocation_body_history(state,actor,body=body):
        application=transient_condition_application(proof)
        if application is not None:
            target,added,removed=application
            if target==actor:
                active.difference_update(removed);active.update(added)
            continue
        if type(proof) is PcVitaeProof and proof.item.caster_id == actor:
            active.difference_update((Condition.DRAINED,Condition.BURDENED))
        elif type(proof) is PcSpectralMountProof and proof.actor_id == actor:
            for change in proof.result.resolution.condition_changes:
                active.difference_update(change.removed_conditions)
        elif type(proof) in (PcSigmarRecoveryProof,PcInnateSigmarProof) and proof.actor_id==actor:
            active.discard(Condition.STAGGERED)
        elif type(proof) is PcInnateBeaconProof:
            if actor in proof.broken_removed:active.discard(Condition.BROKEN)
            if actor in proof.staggered_removed:active.discard(Condition.STAGGERED)
        elif type(proof) is PcAttackProof:
            if proof.request.target_id==actor:
                from towr.domain.pc_hit_condition_models import pc_pre_stagger_target
                _,rules=pc_pre_stagger_target(proof.request.kernel_request,proof.execution.resolution.attack.outcome)
                if rules:active.add(Condition.PRONE)
            for application in proof.execution.resolution.condition_applications:
                if proof.request.target_id==actor and not application.blocked and application.condition is not Condition.STAGGERED:
                    active.add(application.condition)
            wound=proof.execution.resolution.profile_wound
            if proof.request.target_id==actor and wound is not None and wound.wounds_inflicted:
                active.discard(Condition.STAGGERED)
        elif type(proof) is PcProfileWoundProof:
            if actor in state.source.pc_activation_order:
                continue
            record=next((row for row in state.faith_combat_steps if row.proof is proof or _same(row.proof,proof)),None)
            if record is None or record.source.pending_actor_id!=actor:continue
            snapshot=pc_actor_npc_snapshot(record.source,actor)
            if pc_companion(record.source,actor) is None:
                active.update(profile_wound_condition_sources(snapshot.definition,snapshot.state.injury,proof.source))
        elif type(proof) in (PcDrownedProfileProof,PcLastRitesProfileAck) and proof.target_id==actor:
            if not _same(proof.source.history,state.history[:index]):
                raise ValueError('independent profile Conditions lost their actual ACK history prefix')
            if proof.change.current_wounds<=proof.change.previous_wounds:continue
            if type(proof) is PcDrownedProfileProof:validate_pc_drowned_ack(proof.source,proof)
            else:pc_last_rites_profile_receipt(state.history[:index],proof)
            if pc_companion(proof.source,actor) is None:
                snapshot=pc_actor_npc_snapshot(proof.source,actor)
                active.update(profile_wound_condition_sources(snapshot.definition,snapshot.state.injury,proof.change))
        elif type(proof) is PcWoundCompletionProof:
            from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
            if (proof.completion.source_request.roll.source_request.target_id==actor
                    and proof.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED):
                active.discard(Condition.STAGGERED)
        elif type(proof) is PcBitterStaggerProof and proof.request.target_id==actor:
            if proof.result.profile_wound is not None and proof.result.profile_wound.wounds_inflicted:active.discard(Condition.STAGGERED)
        elif type(proof) is PcExtinguishProof and proof.request.actor_id==actor:
            if proof.result.resolution.removed:active.discard(proof.result.resolution.source.condition)
        elif type(proof) is PcCoolerHeadsActionProof and actor in proof.target_ids:
            active.discard(Condition.DISTRACTED)
        elif type(proof) is PcConditionRecoverProof and proof.target_id == actor and proof.result.resolution.removed:
            active.discard(proof.request.choice.condition)
        elif type(proof) is PcInvestigationProof and clue_restarted_attention(state,proof,actor):
            active.difference_update((Condition.DRAINED,Condition.DISTRACTED))
        elif type(proof) in (PcRecoverProof,PcNpcChampionRecoverProof,PcNpcShieldRecoverProof,PcNpcMagicRecoverProof):
            resolution=proof.execution.resolution if type(proof) is PcNpcMagicRecoverProof else proof.result.resolution
            if type(resolution) is RecoverStandardResult:
                for change in resolution.condition_changes:
                    if change.entity_id==actor:active.difference_update(change.removed_conditions)
    from towr.domain.pc_drowned_prayer_models import _ordinary_stagger_sources
    if _ordinary_stagger_sources(state,actor,body=body):active.add(Condition.STAGGERED)
    return frozenset(active)


def pc_ailment_independent_conditions(state,actor,*,body=None):
    """Actual non-ailment sources, never the body's ambiguous raw flag."""
    from towr.domain.pc_actor_models import pc_actor_injury,pc_companion
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.pc_briarroot_models import external_briarroot_conditions
    from towr.domain.pc_inventory_conditions import external_inventory_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_non_ailment_conditions
    from towr.domain.pc_weighted_net_models import weighted_net_condition_sources
    injury=pc_actor_injury(state,actor)
    companion=pc_companion(state,actor)
    wounds=(frozenset(row.condition for row in injury.active_wound_effects if type(row) is WoundConditionEffect)
        if type(injury) is CharacterInjuryState else frozenset())
    # A companion has its own printed body/Barding source, not a rider's
    # humanoid armour, carrying allowance or held-item inventory.
    equipment=(external_armour_conditions(state,actor)|external_inventory_conditions(state,actor)|external_briarroot_conditions(state,actor)
        if companion is None else frozenset())
    current=(wounds|external_magic_conditions(state,actor,body=body)|equipment
        |pc_prayer_non_ailment_conditions(state,actor)|_ordinary_application_conditions(state,actor,body=body))
    if companion is not None:
        from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
        current|=companion_wound_band_injury(companion_profile(state,actor),
            replace(injury,conditions=ConditionState())).conditions.conditions
    elif type(injury) is ProfileInjuryState and actor not in state.source.pc_activation_order:
        from towr.domain.pc_npc_wound_models import pc_npc_wound_band_retains_drained
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        if pc_npc_wound_band_retains_drained(pc_actor_npc_snapshot(state,actor).definition,injury):
            current |= frozenset((Condition.DRAINED,))
    from towr.domain.pc_distraction_models import active_distract_source
    from towr.domain.pc_troll_stupidity_models import active_stupidity
    if active_distract_source(state,actor) is not None or active_stupidity(state,actor):
        current|=frozenset((Condition.DISTRACTED,))
    if weighted_net_condition_sources(state,actor):current|=frozenset((Condition.BURDENED,))
    if actor in state.source.pc_activation_order and state.participant(actor).hit_condition_sources:
        current|=frozenset((Condition.DRAINED,))
    ledger=next((row for row in state.morr_protections if row.target_id==actor),None)
    if ledger is not None and ledger.consciousness_fact is not None and not ledger.consciousness_fact.conscious:
        current|=frozenset((Condition.DEFENCELESS,))
    return current


@dataclass(frozen=True,slots=True)
class PcBitterPrayerEffect:
    result:BitterCarthasisResult
    gm_scene_confirmation_id:str

    def __post_init__(self):
        if type(self.result) is not BitterCarthasisResult or not _same(self.result,replace(self.result)):
            raise TypeError('native Bitter Carthasis retains its actual paid source, completed Test and GM outcome')
        if type(self.gm_scene_confirmation_id) is not str or not self.gm_scene_confirmation_id.strip():
            raise TypeError('actual touch and Complication retain their owning GM scene')

    @property
    def source(self):return self.result.source


def pc_bitter_test_request(before,action)->PrayerTestRequest:
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.pc_prayer_action_models import _pc_prayer_test_request
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_post_payment_view
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.faith_favour_models import FaithFavourTestPurpose
    from towr.domain.test_models import Skill
    # Hands must be physically prepared before payment. The actual payment
    # already charges a wounded touching hand and non-Recover body prices.
    # The next Test uses that paid body and current Fate/Oath banks; any
    # unconsumed next-Test restriction remains present until the real roll.
    if not _same(before,action.source_request.source):
        raise ValueError('Bitter Prayer Test changed its actual paid before source')
    source=action.source_request
    actor=source.actor_id
    view=pc_prayer_post_payment_view(action)
    request=_pc_prayer_test_request(view,actor,
        action.source_request.id+':endurance',Skill.ENDURANCE,
        purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
    if actor_has_talent(before,actor,TalentId.LONGBEARD):
        target=source.target_ids[0]
        if pc_actor_side(before,actor) is pc_actor_side(before,target):
            patient=pc_ailment_state(before,target)
            retained=replace(patient,ailments=tuple(row for row in patient.ailments if row.id not in source.ailment_ids))
            if patient.conditions-retained.conditions-pc_ailment_independent_conditions(before,target):
                request=replace(request,test=longbeard_recovery_test(view,actor,request.test))
    return request


def validate_pc_bitter_effect(before,action,effect,*,test_fates=()):
    from towr.domain.pc_prayer_healing_lifecycle_models import pc_prayer_current_period
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_actor_models import pc_actor_injury
    if type(effect) is not PcBitterPrayerEffect or not _same(effect,replace(effect)):
        raise TypeError('native Bitter Carthasis requires its complete actual typed effect')
    result=effect.result;actor=result.priest.actor_id;target=result.patient.actor_id
    treatment=pc_bitter_treatment(before,actor,target,result.selected_ids,action.source_request.bitter_treatment_id)
    context=before.source.battlefield.faith_context
    if context is None or effect.gm_scene_confirmation_id!=context.gm_confirmation_id:
        raise ValueError('Bitter touch or Complication belongs to another owning GM scene')
    if (result.touch_confirmation_id!=treatment.gm_confirmation_id
            or not _same(result.complication,treatment.complication_for(result.test))):
        raise ValueError('Bitter Complication or touch changed its actual conditional GM treatment source')
    if any(_confirmed_dead(before,name,pc_actor_injury(before,name)) for name in (actor,target)):
        raise ValueError('Bitter Carthasis cannot cure or transfer symptoms to a dead body')
    if (not _same(result.patient,pc_ailment_state(before,target))
            or not _same(result.priest,pc_ailment_state(before,actor))
            or result.period_id!=pc_prayer_current_period(before)
            or result.selected_ids!=action.source_request.ailment_ids):
        raise ValueError('Bitter Carthasis replaced actual current ailments or healing period')
    from towr.domain.pc_prayer_test_fate_models import effective_pc_prayer_test
    if not _same(result.test.source,effective_pc_prayer_test(pc_bitter_test_request(before,action),test_fates)):
        raise ValueError('Bitter Carthasis replaced its real Endurance Skill profile, body prices or modifiers')
    pc_ailment_history(before,extra=(result,))


def _apply_receipt(before,updates,receipt):
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_prayer_rally_models import _put_conditions
    bank=list(updates.get('morr_protections',before.morr_protections))
    for index,ledger in enumerate(bank):
        if ledger.target_id==receipt.target_id:
            ledger=append_morr_mortality(ledger,receipt)
            bank[index]=ledger
            if not _same(ledger.state,receipt.state):raise ValueError('ailment condition fold disagrees with protected actual body')
    updates['morr_protections']=tuple(bank)
    _put_conditions(before,updates,receipt.target_id,receipt.state.conditions)


def apply_pc_bitter_effect(before,proof,updates):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_projection import consume_pc_prayer_test
    from towr.domain.faith_morr_ailment_models import MorrAilmentConditions
    result=proof.effect.result
    consume_pc_prayer_test(before,updates,result.test)
    history=pc_ailment_history(before,extra=(result,))
    for actor in (result.patient.actor_id,result.priest.actor_id):
        view=MorrPhysicalView(before,updates)
        receipt=MorrAilmentConditions(before.source.id,history,actor,pc_actor_injury(view,actor),
            pc_ailment_independent_conditions(view,actor))
        _apply_receipt(before,updates,receipt)


def apply_pc_ailment_boundary(before,boundary,updates):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_morr_ailment_models import MorrAilmentConditions
    prior=pc_ailment_history(before);history=pc_ailment_history(before,extra=(boundary,))
    if boundary.moment is not FaithHealingMoment.DAWN:return
    for old,new in zip(prior.current,history.current):
        if old==new:continue
        view=MorrPhysicalView(before,updates)
        _apply_receipt(before,updates,MorrAilmentConditions(before.source.id,history,old.actor_id,
            pc_actor_injury(view,old.actor_id),pc_ailment_independent_conditions(view,old.actor_id)))


def refresh_pc_ailment_conditions(before,proof,updates):
    if not _has_sources(before):return
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_morr_ailment_models import MorrAilmentRetention
    view=MorrPhysicalView(before,updates);history=pc_ailment_history(view)
    for row in history.current:
        if not row.conditions:continue
        view=MorrPhysicalView(before,updates);injury=pc_actor_injury(view,row.actor_id)
        if pc_ailment_retained_injury(view,row.actor_id,injury)==injury:continue
        ledger=next((value for value in view.morr_protections if value.target_id==row.actor_id),None)
        if ledger is not None and not _same(ledger.state,injury):continue
        receipt=MorrAilmentRetention(before.source.id,history,row.actor_id,injury,
            before.source.id+':step:'+str(len(view.history)))
        _apply_receipt(before,updates,receipt)
