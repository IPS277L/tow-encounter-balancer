"""Literal C45 physical symptom-price receipts; never a fictitious Attack."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof,PcBitterProfileAck


def _actual(proof):
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof
    if type(proof) is not PcBitterStaggerProof or not _same(proof,replace(proof)):
        raise TypeError('Bitter body price retains its complete actual paid transfer/application')


@dataclass(frozen=True,slots=True)
class MorrBitterStaggerConditions:
    proof:PcBitterStaggerProof
    previous_state:CharacterInjuryState|ProfileInjuryState
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        _actual(self.proof);_injury(self.previous_state)
        request=self.proof.request;result=self.proof.result
        if not _same(self.previous_state,request.target_state):
            raise ValueError('Bitter physical price changed its actual preceding body')
        if result.pending_character_wound is not None:after=result.pending_character_wound.source_request.wound.state
        elif result.profile_wound is not None:
            from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
            after=profile_wound_request_for_impact(request,replace(request.target_state,conditions=result.stagger.state)).state
        else:after=result.state
        if not _same(replace(after,conditions=self.previous_state.conditions),self.previous_state):
            raise ValueError('Bitter Condition receipt cannot apply health or death')
        object.__setattr__(self,'state',after)

    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def target_id(self):return self.proof.request.target_id
    @property
    def source_id(self):return self.proof.id+':body-conditions'


@dataclass(frozen=True,slots=True)
class MorrBitterProfileWound:
    proof:PcBitterStaggerProof

    def __post_init__(self):
        from towr.domain.injury_models import validate_profile_wound_result_provenance
        _actual(self.proof)
        if self.proof.result.profile_wound is None:raise ValueError('Bitter health receipt needs its actual Profile Wound')
        validate_profile_wound_result_provenance(self.request,self.result)
        if self.result.state.defeated and self.result.wounds_inflicted and self.disposition is None:
            raise ValueError('Bitter self-caused NPC defeat needs its actual GM outcome')

    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def target_id(self):return self.proof.request.target_id
    @property
    def request(self):
        from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
        return profile_wound_request_for_impact(self.proof.request,
            replace(self.proof.request.target_state,conditions=self.proof.result.stagger.state))
    @property
    def result(self):return self.proof.result.profile_wound
    @property
    def previous_state(self):
        permission=self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state
    @property
    def state(self):
        from towr.domain.pc_npc_wound_models import actor_brute_profile_bands
        return actor_brute_profile_bands(self.proof.source,self.target_id,self.result.state,self.result.state_change)
    @property
    def disposition(self):
        from towr.domain.pc_bitter_stagger_models import _paid_for_impact
        from towr.domain.pc_ailment_prayer_models import pc_bitter_treatment
        paid=_paid_for_impact(self.proof.source,self.proof)
        result=paid.effect.result
        return pc_bitter_treatment(self.proof.source,result.priest.actor_id,result.patient.actor_id,
            result.selected_ids,paid.action.source_request.bitter_treatment_id).priest_defeat_disposition
    @property
    def source_id(self):return self.request.id
    @property
    def cause_key(self):return ('profile',self.request.id)
    @property
    def fatal(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        return self.result.wounds_inflicted>0 and self.disposition is NpcDefeatDisposition.KILLED


@dataclass(frozen=True,slots=True)
class BitterNpcDefeatSource:
    """The accepted self-caused defeat; no invented attacker is required."""
    ack:PcBitterProfileAck

    def __post_init__(self):
        from towr.domain.pc_bitter_stagger_models import PcBitterProfileAck,_pending_impact
        if type(self.ack) is not PcBitterProfileAck or not _same(self.ack,replace(self.ack)):
            raise TypeError('Bitter initial defeat retains its actual complete accepted ACK')
        impact=_pending_impact(self.ack.source,self.ack.stagger_id)
        wound=MorrBitterProfileWound(impact)
        if not self.ack.change.defeated or not wound.result.wounds_inflicted or wound.disposition is None:
            raise ValueError('Bitter initial defeat needs its real positive Wound and actual GM disposition')
        if not _same(replace(self.state,conditions=wound.state.conditions),wound.state):
            raise ValueError('Bitter initial defeat cannot change the actual accepted profile health')

    @property
    def target_id(self):return self.ack.target_id
    @property
    def battle_id(self):return self.ack.source.source.id
    @property
    def state(self):return self.ack.source.enemy(self.target_id).state.injury
    @property
    def disposition(self):
        from towr.domain.pc_bitter_stagger_models import _pending_impact
        return MorrBitterProfileWound(_pending_impact(self.ack.source,self.ack.stagger_id)).disposition
    @property
    def gm_approved(self):return True
