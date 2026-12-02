"""Morr receipts for one actual Martyr recipient and original Hazard tail.

The transfer retains its real causer and C53 scene disposition. It creates
neither a second Attack nor a fictitious attacker/target defeat decision.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,ProfileWoundResult
from towr.domain.minion_defeat_models import NpcDefeatDisposition

if TYPE_CHECKING:
    from towr.domain.pc_martyr_models import PcMartyrWoundProof,PcMartyrProfileAck,PcMartyrReturnProof


def _actual(proof,kind):
    if type(proof) is not kind or not _same(proof,replace(proof)):
        raise TypeError('Morr Martyr consequence retains its complete actual native receipt')


@dataclass(frozen=True,slots=True)
class MorrMartyrProfileWound:
    proof:PcMartyrWoundProof

    def __post_init__(self):
        from towr.domain.pc_martyr_models import PcMartyrWoundProof
        from towr.domain.faith_martyr_models import MartyrProfileRecipient
        from towr.domain.injury_models import validate_profile_wound_result_provenance
        _actual(self.proof,PcMartyrWoundProof)
        if (type(self.proof.route.preparation) is not MartyrProfileRecipient
                or type(self.proof.result) is not ProfileWoundResult):
            raise TypeError('Morr Martyr Profile Wound needs its actual own Profile preparation and result')
        validate_profile_wound_result_provenance(self.request,self.result)
        if (self.result.wounds_inflicted and self.result.state.defeated
                and type(self.disposition) is not NpcDefeatDisposition):
            raise ValueError('Morr Martyr defeat requires its actual C53 GM scene outcome')
        if not (self.result.wounds_inflicted and self.result.state.defeated) and self.disposition is not None:
            raise ValueError('an undefeated or negated Martyr Wound cannot invent a defeat outcome')

    @property
    def request(self):return self.proof.route.preparation.wound
    @property
    def result(self):return self.proof.result
    @property
    def target_id(self):return self.proof.target_id
    @property
    def previous_state(self)->ProfileInjuryState:
        permission=self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state
    @property
    def state(self)->ProfileInjuryState:return self.result.state
    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def source_id(self):return self.request.id
    @property
    def cause_key(self):return ('profile',self.source_id)
    @property
    def disposition(self):return self.proof.profile_disposition
    @property
    def fatal(self):return self.result.wounds_inflicted>0 and self.disposition is NpcDefeatDisposition.KILLED


@dataclass(frozen=True,slots=True)
class MorrMartyrOriginalConditions:
    proof:PcMartyrReturnProof
    previous_state:CharacterInjuryState
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_martyr_models import PcMartyrReturnProof
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.hazard_condition_phase_models import HazardConditionPhase
        _actual(self.proof,PcMartyrReturnProof)
        if self.proof.hazard_completion is None:
            raise ValueError('Morr Martyr original Conditions require an actual completed Hazard tail')
        if (type(self.previous_state) is not CharacterInjuryState
                or not _same(self.previous_state,pc_actor_injury(self.proof.source,self.target_id))):
            raise ValueError('Morr Martyr original Conditions changed the actual preceding original body')
        after=HazardConditionPhase(self.proof.hazard_completion).state
        if not _same(replace(after,conditions=self.previous_state.conditions),self.previous_state):
            raise ValueError('Martyr Hazard Conditions cannot apply a Wound, healing or mortality to the original body')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):
        from towr.domain.pc_martyr_models import _transfer
        return _transfer(self.proof.source,self.proof.transfer_id).obligation.target_id
    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def source_id(self):return self.proof.id+':morr-original-conditions'


@dataclass(frozen=True,slots=True)
class MorrMartyrProfileAftermath:
    proof:PcMartyrProfileAck
    previous_state:ProfileInjuryState
    state:ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_martyr_models import PcMartyrProfileAck,_transfer
        from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
        from towr.domain.pc_npc_wound_models import (
            official_profile_wound_state,elf_merchant_profile_wound_state,
            pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state,
        )
        _actual(self.proof,PcMartyrProfileAck)
        if (type(self.previous_state) is not ProfileInjuryState
                or not _same(self.previous_state,pc_actor_injury(self.proof.source,self.target_id))):
            raise ValueError('Morr Martyr aftermath changed its actual preceding recipient body')
        transfer=_transfer(self.proof.source,self.proof.transfer_id)
        definition=pc_actor_npc_snapshot(self.proof.source,self.target_id).definition
        after=self.previous_state
        for owner in (official_profile_wound_state,elf_merchant_profile_wound_state,
                pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state):
            after=owner(definition,after,transfer.result.state_change)
        if not _same(replace(after,conditions=self.previous_state.conditions),self.previous_state):
            raise ValueError('Martyr Profile aftermath cannot invent further harm or healing')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):
        from towr.domain.pc_martyr_models import _transfer
        return _transfer(self.proof.source,self.proof.transfer_id).target_id
    @property
    def battle_id(self):return self.proof.source.source.id
    @property
    def source_id(self):return self.proof.id+':morr-profile-aftermath'


def apply_pc_martyr_profile_mortality(before,proof,updates):
    """Append own Profile harm/ACK or original Hazard Conditions before contact settlement."""
    from towr.domain.pc_martyr_models import PcMartyrWoundProof,PcMartyrProfileAck,PcMartyrReturnProof
    from towr.domain.faith_morr_death_models import append_morr_mortality
    if type(proof) not in (PcMartyrWoundProof,PcMartyrProfileAck,PcMartyrReturnProof):return
    if proof.source is not before:
        raise ValueError('Morr Martyr consequence changed its actual preceding native source')
    _actual(proof,type(proof))
    if type(proof) is PcMartyrWoundProof:
        # A Character roll is provisional: its ordinary completion remains
        # the sole owner of Near Miss, daily wounds and real mortality.
        if type(proof.result) is not ProfileWoundResult:return
        receipt=MorrMartyrProfileWound(proof)
        target=receipt.target_id
    else:
        if type(proof) is PcMartyrReturnProof and proof.hazard_completion is None:return
        from towr.domain.pc_martyr_models import _transfer
        transfer=_transfer(before,proof.transfer_id)
        target=transfer.obligation.target_id if type(proof) is PcMartyrReturnProof else transfer.target_id
        receipt=None
    bank=list(updates.get('morr_protections',before.morr_protections))
    for index,ledger in enumerate(bank):
        if ledger.target_id!=target:continue
        actual=receipt
        if actual is None:
            actual=(MorrMartyrOriginalConditions(proof,ledger.state) if type(proof) is PcMartyrReturnProof
                else MorrMartyrProfileAftermath(proof,ledger.state))
            if _same(actual.state,ledger.state):continue
        bank[index]=append_morr_mortality(ledger,actual)
    updates['morr_protections']=tuple(bank)
