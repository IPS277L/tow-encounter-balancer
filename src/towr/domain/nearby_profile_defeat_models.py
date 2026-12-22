"""Accepted C61 GM outcome for actual Warped Form/Blunderbuss nearby harm.

A scene fact is not an Attack pair. Exact existing decisions keep priority;
this source retains the actual non-Attack wave owner without inventing one.
"""
from __future__ import annotations
from dataclasses import dataclass,replace

from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.minion_defeat_models import NpcDefeatDisposition


@dataclass(frozen=True,slots=True)
class NearbyProfileDefeatSource:
    context:FaithSceneContext
    effect_id:str
    source_actor_id:str
    target_id:str

    def __post_init__(self):
        if type(self.context) is not FaithSceneContext or replace(self.context)!=self.context:
            raise TypeError('nearby defeat retains its complete actual GM scene source')
        for value in (self.effect_id,self.source_actor_id,self.target_id):
            if type(value) is not str or not value.strip():
                raise TypeError('nearby defeat retains actual nonempty wave/body identities')
        if self.context.nearby_profile_defeat_disposition is None:
            raise ValueError('nearby profile defeat needs its actual explicit GM outcome')

    @property
    def disposition(self):return self.context.nearby_profile_defeat_disposition


def nearby_profile_defeat_source(state,effect_id,source_actor_id,target_id,*,defeated,exact_decision):
    if not defeated or exact_decision is not None:return None
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    if context is None or context.nearby_profile_defeat_disposition is None:return None
    return NearbyProfileDefeatSource(context,effect_id,source_actor_id,target_id)


def nearby_profile_outcome_at(history,index,actor):
    """The retained actual wave ACK, never a guess from numeric defeat."""
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof,PcWarpedFormTargetProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussProfileProof,PcBlunderbussTargetProof
    proof=history[index]
    if type(proof) not in (PcWarpedFormProfileProof,PcBlunderbussProfileProof) or proof.target_id!=actor:
        return None
    source=proof.defeat_source
    if source is None and proof.decision is None:return None
    if source is not None and (type(source) is not NearbyProfileDefeatSource or replace(source)!=source or proof.decision is not None):
        raise ValueError('nearby GM source cannot replace an exact decision or its canonical scene')
    wave_id=proof.activation_id if type(proof) is PcWarpedFormProfileProof else proof.resolution_id
    target_type=PcWarpedFormTargetProof if type(proof) is PcWarpedFormProfileProof else PcBlunderbussTargetProof
    impact=next((row for row in reversed(history[:index]) if type(row) is target_type
        and row.request.target_id==actor),None)
    if (impact is None or impact.result.profile_wound is None
            or impact.result.profile_wound.state_change!=proof.source
            or not impact.result.profile_wound.wounds_inflicted or not proof.source.defeated):
        raise ValueError('nearby GM outcome lost its actual accepted wave Wound')
    from towr.domain.pc_warped_form_models import STAGGER_WAVE_ACTIVATION_TYPES
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    owner=next((row for row in reversed(history[:index]) if (
        type(row) in STAGGER_WAVE_ACTIVATION_TYPES and row.activation_id==wave_id
        if type(proof) is PcWarpedFormProfileProof else type(row) in pc_kernel_attack_types()
            and row.request.kernel_request.id==wave_id)),None)
    owner_id=None if owner is None else owner.actor_id if type(proof) is PcWarpedFormProfileProof else owner.request.actor_id
    if source is not None:
        if source.effect_id!=wave_id or source.target_id!=actor or source.source_actor_id!=owner_id:
            raise ValueError('nearby scene outcome replaced its actual wave owner or recipient')
        disposition=source.disposition
    else:
        from towr.domain.minion_defeat_models import MinionDefeatDecision
        decision=proof.decision
        if (type(decision) is not MinionDefeatDecision or replace(decision)!=decision or not decision.gm_approved
                or decision.attacker_id!=owner_id or decision.target_id!=actor):
            raise ValueError('nearby exact outcome replaced its actual wave owner or recipient')
        disposition=decision.disposition
    return disposition,impact.request.id+':defeat'
