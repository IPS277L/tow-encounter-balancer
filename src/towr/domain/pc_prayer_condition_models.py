"""Native physical Blazing Sun and its actual next-own-turn clock expiry."""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_condition_models import BlazingSunRequest,BlazingSunResult
from towr.domain.faith_prayer_duration_models import (
    PrayerTurnDeadline,PrayerTurnStartEvidence,PrayerTurnEndEvidence,
    PrayerIncapacitatedTurnEndEvidence,PrayerRoundAdvanceEvidence,advance_prayer_deadline,
)
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_timed_condition_models import AppliedBlazing
from towr.rules.condition_effect_resolution import resolve_condition_application


@dataclass(frozen=True,slots=True)
class PcBlazingPrayerEffect:
    application:AppliedBlazing

    def __post_init__(self):
        if type(self.application) is not AppliedBlazing or not _same(self.application,replace(self.application)):
            raise TypeError('native Blazing Sun retains every actual canonical physical application')

    @property
    def source(self):return self.application.source


def prepare_pc_blazing(before,action)->AppliedBlazing:
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    actor=source.activation.actor_id
    zone=before.battlefield.spatial.placement_for(actor).zone_id
    roster={row.entity_id for row in action.prayer.round_state.participants}
    from towr.domain.pc_platter_models import platter_prevents_violence
    targets=[];excluded=[];peace=[]
    for placement in before.battlefield.spatial.placements:
        target=placement.entity_id
        if target not in roster:continue
        injury=pc_actor_injury(before,target)
        if _confirmed_dead(before,target,injury):
            excluded.append(target)
        elif target!=actor and placement.zone_id==zone:
            if platter_prevents_violence(before,actor,target):
                peace.append(target)
            else:
                targets.append((target,injury.conditions))
    request=BlazingSunRequest(source,tuple(targets),excluded_dead_actor_ids=tuple(excluded),
        excluded_peace_actor_ids=tuple(peace))
    result=BlazingSunResult(request)
    return AppliedBlazing(result,tuple(resolve_condition_application(request) for request in result.applications))


def validate_pc_blazing_effect(before,action,effect)->None:
    if type(effect) is not PcBlazingPrayerEffect or not _same(effect,replace(effect)):
        raise TypeError('native Blazing Sun requires its complete canonical actual application')
    if not _same(effect.application,prepare_pc_blazing(before,action)):
        raise ValueError('native Blazing Sun changed its actual living Zone creatures, Conditions or payment')


def _put_receipt(before,updates,receipt):
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_prayer_rally_models import _put_conditions
    protections=list(updates['morr_protections'])
    for index,ledger in enumerate(protections):
        if ledger.target_id==receipt.target_id:protections[index]=append_morr_mortality(ledger,receipt)
    updates['morr_protections']=tuple(protections)
    _put_conditions(before,updates,receipt.target_id,receipt.state.conditions)


def apply_pc_blazing_effect(before,proof,updates)->None:
    from towr.domain.faith_morr_prayer_conditions_models import MorrBlazingApplication
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    application=proof.effect.application
    for target,_ in application.cause_targets:
        receipt=MorrBlazingApplication(application,target,pc_actor_injury(MorrPhysicalView(before,updates),target))
        _put_receipt(before,updates,receipt)


def pc_prayer_clock_boundaries(before,proof):
    """Adapt only actual accepted native clock owners, retaining before state."""
    from towr.domain.pc_melee_result_models import PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import (
        CombatTurnStartResult,CombatRoundAdvanceResult,CombatTurnStartRequest,
        CombatTurnEndRequest,CombatRoundAdvanceRequest,
    )
    battle=before.source.id;clock=before.round_state
    from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
    if type(proof) is PcBeastTurnEndProof:
        from towr.domain.faith_prayer_duration_models import PrayerCommandTurnEndEvidence
        return (PrayerCommandTurnEndEvidence(battle,proof),)
    if type(proof) is CombatTurnStartResult:
        return (PrayerTurnStartEvidence(battle,CombatTurnStartRequest(proof.request_id,clock,proof.turn.actor_id),proof),)
    if type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof):
        result=proof.result
        request=CombatTurnEndRequest(result.request_id,clock,result.completed_turn.actor_id)
        owner=PrayerIncapacitatedTurnEndEvidence if type(proof) is PcIncapacitatedTurnEndProof else PrayerTurnEndEvidence
        return (owner(battle,request,result),)
    if type(proof) is CombatRoundAdvanceResult:
        return (PrayerRoundAdvanceEvidence(battle,CombatRoundAdvanceRequest(proof.request_id,clock,proof.state.participants),proof),)
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    start=pc_turn_start_evidence(proof)
    if start is not None:
        return (PrayerTurnStartEvidence(battle,CombatTurnStartRequest(start.request_id,clock,start.turn.actor_id),start),)
    return ()


def pc_prayer_clock_events(state):
    """Actual queue boundaries with their original native history positions."""
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_faith_combat_models import faith_combat_proof_types
    bindings={record.after_step_count:record for record in state.faith_combat_steps}
    for index,proof in enumerate(state.history):
        from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
        if type(proof) in faith_combat_proof_types():
            record=bindings.get(index)
            if record is None or not _same(record.proof,proof):
                raise ValueError('Prayer clock lacks its actual native before/proof binding')
            preceding=record.source
        elif type(proof) is PcPrayerEffectProof:
            preceding=proof.action.source_request.source
        elif type(proof) is PcMiracleProof:
            preceding=proof.source
        elif type(proof) is PcBeastTurnEndProof:preceding=proof.source
        else:
            preceding=getattr(getattr(proof,'source_request',None),'source',None)
        yield index,() if preceding is None else pc_prayer_clock_boundaries(preceding,proof)


def pc_blazing_deadlines(state)->tuple[tuple[AppliedBlazing,PrayerTurnDeadline],...]:
    """Derive deadlines from paid proofs and actual accepted native bindings.

    No Condition body, action, exclusion or turn is manufactured here. Native
    journal admission binds every combat record to the actual prior frame.
    """
    if not state.faith_actors:return ()
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    if not any(type(proof) is PcPrayerEffectProof and type(proof.effect) is PcBlazingPrayerEffect
            for proof in state.history):return ()
    active=[]
    for index,boundaries in pc_prayer_clock_events(state):
        proof=state.history[index]
        is_flash=type(proof) is PcPrayerEffectProof and type(proof.effect) is PcBlazingPrayerEffect
        if not active:
            if is_flash:active.append((proof.effect.application,proof.effect.application.deadline))
            continue
        for position,(application,deadline) in enumerate(active):
            if deadline.expired:continue
            for boundary in boundaries:
                deadline=advance_prayer_deadline(deadline,boundary)
                if deadline.expired:break
            active[position]=(application,deadline)
        if is_flash:
            active.append((proof.effect.application,proof.effect.application.deadline))
    return tuple(active)


def pc_prayer_blinded_conditions(state,actor)->frozenset[Condition]:
    # A completed physical flash persists through later loss of Faith benefits.
    if not state.faith_actors:return frozenset()
    return frozenset((Condition.BLINDED,)) if any(not deadline.expired and (actor,Condition.BLINDED) in application.cause_targets
        for application,deadline in pc_blazing_deadlines(state)) else frozenset()


def pc_prayer_ongoing_conditions(state,actor)->frozenset[Condition]:
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    return pc_ailment_conditions(state,actor)|pc_prayer_non_ailment_conditions(state,actor)


def pc_prayer_non_ailment_conditions(state,actor)->frozenset[Condition]:
    """Independent Prayer causes, excluding the symptoms a cure is removing."""
    if not getattr(state,'faith_actors',()):return frozenset()
    from towr.domain.pc_drowned_prayer_models import pc_drowned_staggered_conditions
    from towr.domain.pc_justice_models import pc_justice_conditions
    from towr.domain.pc_portal_prayer_models import pc_portal_drained_conditions
    return (pc_prayer_blinded_conditions(state,actor)|pc_drowned_staggered_conditions(state,actor)
        |pc_justice_conditions(state,actor)|pc_portal_drained_conditions(state,actor))


def refresh_pc_prayer_conditions(before,proof,updates)->None:
    from towr.domain.pc_drowned_prayer_models import refresh_pc_drowned_conditions
    refresh_pc_drowned_conditions(before,proof,updates)
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_morr_prayer_conditions_models import MorrBlazingExpiry
    prior={application.source.activation.instance_id:deadline for application,deadline in pc_blazing_deadlines(before)}
    view=MorrPhysicalView(before,updates)
    current=pc_blazing_deadlines(view)
    for application,deadline in current:
        identity=application.source.activation.instance_id
        if not deadline.expired or identity in prior and prior[identity].expired:continue
        for target,_ in application.cause_targets:
            view=MorrPhysicalView(before,updates)
            magic=tuple(source for source in view.magic_modifiers if source.target_id==target and source.condition is Condition.BLINDED)
            others=tuple((other,clock) for other,clock in current if not clock.expired
                and other.source.activation.instance_id!=identity and (target,Condition.BLINDED) in other.cause_targets)
            receipt=MorrBlazingExpiry(application,deadline,target,pc_actor_injury(view,target),magic,others)
            _put_receipt(before,updates,receipt)
