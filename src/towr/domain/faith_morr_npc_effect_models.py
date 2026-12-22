"""Finite existing combat-trait and nearby-impact owners under Morr's ward.

Every body is derived from its canonical physical owner and complete source;
no caller supplies an after-body, another action, or replacement Wound dice.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,MinionStaggerDefeatOutcome
from towr.domain.resolution_models import StaggerImpactResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_generated_talents import PcDefensiveStanceProof
    from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
    from towr.domain.pc_flagellant_models import PcNpcRecoverProof,PcFlagellantMissWoundProof
    from towr.domain.pc_warped_form_models import PcWarpedFormActivationProof,PcWarpedFormTargetProof
    from towr.domain.pc_monster_regeneration_models import PcTrollRegenerationProof, PcMonstrousRegenerationProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussNearbyProof,PcBlunderbussTargetProof
    from towr.domain.injury_models import ProfileWoundRequest,ProfileWoundResult
    from towr.domain.minion_defeat_models import NpcDefeatDisposition


def npc_trait_body_types():
    from towr.domain.pc_generated_talents import PcDefensiveStanceProof
    from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
    from towr.domain.pc_flagellant_models import PcNpcRecoverProof,PcFlagellantMissWoundProof
    from towr.domain.pc_warped_form_models import PcWarpedFormActivationProof
    from towr.domain.pc_monster_regeneration_models import PcTrollRegenerationProof, PcMonstrousRegenerationProof
    from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof
    from towr.domain.pc_quickening_storm_models import PcQuickeningStormCleanupProof
    return (PcDefensiveStanceProof,PcNpcBloodRageProof,PcNpcRecoverProof,PcFlagellantMissWoundProof,
        PcWarpedFormActivationProof,PcMonstrousRegenerationProof,PcTrollRegenerationProof,PcTrollStupidityProof,PcQuickeningStormCleanupProof)


def npc_wave_body_types():
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussNearbyProof,PcBlunderbussTargetProof
    return (PcWarpedFormTargetProof,PcBlunderbussNearbyProof,PcBlunderbussTargetProof)


def _owner_updates(source,proof,allowed):
    from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
    from towr.domain._pc_melee_projection import _project_pc_step_updates
    from towr.domain.wound_expiry_models import _readmit_children
    if type(source) is not PcMeleeState or type(proof) not in allowed:
        raise TypeError('Morr combat effect retains its exact native source and finite effect family')
    validate_pc_melee_state_source(source)
    _readmit_children(proof)
    return _project_pc_step_updates(source,proof)


def npc_wave_impact(source,proof,target_id):
    """One actual target of a canonical sequential wave or legacy NPC batch."""
    from towr.domain.pc_blunderbuss_models import PcBlunderbussNearbyProof
    _owner_updates(source,proof,npc_wave_body_types())
    if type(proof) is PcBlunderbussNearbyProof:
        identified=next((row for row in proof.request.targets if row.target_id==target_id),None)
        result=next((row.impact for row in proof.result.targets if row.target_id==target_id),None)
        if identified is None or result is None:raise ValueError('nearby body is not an actual ordered batch target')
        return identified.impact,result
    if proof.request.target_id!=target_id:raise ValueError('nearby body belongs to another actual target')
    return proof.request,proof.result


def npc_wave_pre_wound_state(request,result):
    if result.pending_character_wound is not None:return result.pending_character_wound.source_request.wound.state
    if result.deferred_character_wound is not None:return result.deferred_character_wound.source_request.wound.state
    if result.profile_wound is not None:
        from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
        return profile_wound_request_for_impact(request,replace(request.target_state,conditions=result.stagger.state)).state
    return replace(request.target_state,conditions=result.state.conditions)


@dataclass(frozen=True,slots=True)
class MorrNpcTraitBody:
    source:PcMeleeState
    proof:PcDefensiveStanceProof|PcNpcBloodRageProof|PcNpcRecoverProof|PcFlagellantMissWoundProof|PcWarpedFormActivationProof|PcMonstrousRegenerationProof|PcTrollRegenerationProof
    target_id:str=field(init=False)
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        updates=_owner_updates(self.source,self.proof,npc_trait_body_types())
        target=self.proof.actor_id
        object.__setattr__(self,'target_id',target)
        object.__setattr__(self,'previous_state',pc_actor_injury(self.source,target))
        object.__setattr__(self,'state',pc_actor_injury(MorrPhysicalView(self.source,updates),target))

    @property
    def source_id(self):
        from towr.domain.pc_faith_ordinary_models import faith_ordinary_proof_id
        return faith_ordinary_proof_id(self.proof,self.source)+':morr-trait-body'
    @property
    def battle_id(self):return self.source.source.id
    @property
    def voluntary(self):
        from towr.domain.pc_flagellant_models import PcNpcRecoverProof
        from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
        return type(self.proof) in (PcNpcRecoverProof,PcNpcBloodRageProof)


def npc_wave_defeat_source(source,proof,target_id):
    from towr.domain.pc_warped_form_models import (PcWarpedFormTargetProof,current_warped_form,
        warped_form_profile_decision,warped_form_profile_source)
    from towr.domain.pc_blunderbuss_models import (PcBlunderbussNearbyProof,pc_blunderbuss_profile_decision,
        pc_blunderbuss_profile_source)
    if type(proof) is PcWarpedFormTargetProof:
        activation=current_warped_form(source)
        decision=warped_form_profile_decision(source,activation,proof)
        fallback=warped_form_profile_source(source,activation,proof,decision)
    elif type(proof) is PcBlunderbussNearbyProof:
        decision=next((row for row in proof.defeat_decisions if row.target_id==target_id),None)
        fallback=None
    else:
        decision=pc_blunderbuss_profile_decision(source,proof)
        fallback=pc_blunderbuss_profile_source(source,proof,decision)
    return decision if decision is not None else fallback


@dataclass(frozen=True,slots=True)
class MorrNpcWaveProfileWound:
    source:PcMeleeState
    proof:PcWarpedFormTargetProof|PcBlunderbussNearbyProof|PcBlunderbussTargetProof
    target_id:str
    request:ProfileWoundRequest=field(init=False)
    result:ProfileWoundResult=field(init=False)
    disposition:NpcDefeatDisposition|None=field(init=False)

    def __post_init__(self):
        request,result=npc_wave_impact(self.source,self.proof,self.target_id)
        if result.profile_wound is None:
            raise ValueError('nearby Profile Wound retains its actual non-Attack impact')
        from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
        wound=profile_wound_request_for_impact(request,replace(request.target_state,conditions=result.stagger.state))
        defeat=npc_wave_defeat_source(self.source,self.proof,self.target_id) if result.profile_wound.wounds_inflicted and result.profile_wound.state.defeated else None
        disposition=None if defeat is None else defeat.disposition
        if result.profile_wound.state.defeated and result.profile_wound.wounds_inflicted and disposition is None:
            raise ValueError('nearby profile defeat under Morr requires its actual explicit GM outcome')
        object.__setattr__(self,'request',wound)
        object.__setattr__(self,'result',result.profile_wound)
        object.__setattr__(self,'disposition',disposition)
    @property
    def previous_state(self):
        permission=self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state
    @property
    def state(self):return self.result.state
    @property
    def source_id(self):return self.request.id
    @property
    def cause_key(self):return ('profile',self.request.id)
    @property
    def fatal(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        return self.disposition is NpcDefeatDisposition.KILLED
    @property
    def battle_id(self):return self.source.source.id
    @property
    def defeat_source(self):
        return npc_wave_defeat_source(self.source,self.proof,self.target_id) if self.result.state.defeated and self.result.wounds_inflicted else None


@dataclass(frozen=True,slots=True)
class MorrNpcWaveConditions:
    source:PcMeleeState
    proof:PcWarpedFormTargetProof|PcBlunderbussNearbyProof|PcBlunderbussTargetProof
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    source_id:str=field(init=False)

    def __post_init__(self):
        request,result=npc_wave_impact(self.source,self.proof,self.target_id)
        before=request.target_state;after=npc_wave_pre_wound_state(request,result)
        if not _same(replace(after,conditions=before.conditions),before):
            raise ValueError('nearby Condition receipt cannot rewrite health or defeat')
        object.__setattr__(self,'previous_state',before)
        object.__setattr__(self,'state',after)
        object.__setattr__(self,'source_id',request.id+':body-conditions')
    @property
    def battle_id(self):return self.source.source.id


@dataclass(frozen=True,slots=True)
class MorrNpcWaveMinionDefeat:
    source:PcMeleeState
    proof:PcWarpedFormTargetProof|PcBlunderbussNearbyProof|PcBlunderbussTargetProof
    target_id:str
    impact:StaggerImpactResult=field(init=False)
    previous_state:ProfileInjuryState=field(init=False)

    def __post_init__(self):
        request,result=npc_wave_impact(self.source,self.proof,self.target_id)
        if type(request.target_state) is not ProfileInjuryState or result.minion_stagger_defeat is None:
            raise ValueError('nearby non-Wound defeat requires its actual profile K1 cause')
        object.__setattr__(self,'impact',result)
        object.__setattr__(self,'previous_state',npc_wave_pre_wound_state(request,result))
    @property
    def state(self):return self.impact.minion_stagger_defeat.state
    @property
    def source_id(self):return self.impact.minion_stagger_defeat.request_id
    @property
    def cause_key(self):return ('nearby-minion',self.source_id)
    @property
    def fatal(self):
        return self.impact.minion_stagger_defeat.cause.outcome is MinionStaggerDefeatOutcome.DESTROYED
    @property
    def battle_id(self):return self.source.source.id


MORR_NPC_EFFECT_CONDITIONS=(MorrNpcTraitBody,MorrNpcWaveConditions)
MORR_NPC_EFFECT_INJURIES=(MorrNpcWaveMinionDefeat,MorrNpcWaveProfileWound)


def validate_npc_effect_prefix(ledger,index,entry):
    bound=next((row for row in entry.source.morr_protections if row.target_id==ledger.target_id),None)
    if bound is None or entry.battle_id!=ledger.battle_id:
        raise ValueError('ordinary trait/nearby effect lost its actual preceding Morr ward')
    size=len(bound.entries)
    actual=(bound.target_id,bound.battle_id,bound.initial_state,bound.prayer,bound.contact,
        bound.entries,bound.initial_profile_decision,bound.terminal_wound_facts,bound.initial_returned_life)
    expected=(ledger.target_id,ledger.battle_id,ledger.initial_state,ledger.prayer,ledger.contact,
        ledger.entries[:size],ledger.initial_profile_decision,ledger.terminal_wound_facts,ledger.initial_returned_life)
    if size>index or not _same(actual,expected):
        raise ValueError('ordinary trait/nearby effect changed its complete preceding mortality prefix')
    tail=ledger.entries[size:index]
    if any(type(old) is not MorrNpcWaveConditions or not _same(old.proof,entry.proof)
            or old.target_id!=entry.target_id for old in tail) or len(tail)>1:
        raise ValueError('nearby consequence can follow only its own immediate Conditions admission')
