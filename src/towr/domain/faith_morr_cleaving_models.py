"""Actual Cleaving Blow impact Conditions and non-Wound Minion defeat.

The original ordered wave authenticates its inflictor and target. The K1
Stagger impact owns the body; these receipts neither issue an Attack nor
turn a printed destruction/fleeing consequence into an extra Wound.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,MinionStaggerDefeatOutcome

if TYPE_CHECKING:
    from towr.domain.pc_cleaving_blow_models import PcCleavingStartProof,PcCleavingTargetProof


def _actual(battle_id,wave,proof):
    from towr.domain.pc_cleaving_blow_models import PcCleavingStartProof,PcCleavingTargetProof
    if type(battle_id) is not str or not battle_id.strip():
        raise TypeError('Cleaving body receipt retains its actual nonempty battle identity')
    if type(wave) is not PcCleavingStartProof or type(proof) is not PcCleavingTargetProof:
        raise TypeError('Cleaving body receipt retains its exact actual wave and typed target')
    if (not _same(wave,replace(wave)) or not _same(proof,replace(proof))
            or wave.wave_id!=proof.wave_id or proof.request.target_id not in wave.target_ids):
        raise ValueError('Cleaving body receipt changed its actual inflictor, wave or target')
    canonical_faith_stagger_impact(proof.request,proof.result)


def _conditions(proof):
    request,result=proof.request,proof.result
    if result.pending_character_wound is not None:
        return result.pending_character_wound.source_request.wound.state
    if result.profile_wound is not None:
        from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact
        return profile_wound_request_for_impact(request,
            replace(request.target_state,conditions=result.stagger.state)).state
    return replace(request.target_state,conditions=result.state.conditions)


@dataclass(frozen=True,slots=True)
class MorrCleavingConditions:
    battle_id:str
    wave:PcCleavingStartProof
    proof:PcCleavingTargetProof
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        _actual(self.battle_id,self.wave,self.proof)
        after=_conditions(self.proof)
        if not _same(replace(after,conditions=self.previous_state.conditions),self.previous_state):
            raise ValueError('Cleaving Condition receipt cannot apply health or defeat')
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.proof.request.target_id
    @property
    def previous_state(self):return self.proof.request.target_state
    @property
    def source_id(self):return self.proof.request.id+':body-conditions'


@dataclass(frozen=True,slots=True)
class MorrCleavingMinionDefeat:
    battle_id:str
    wave:PcCleavingStartProof
    proof:PcCleavingTargetProof

    def __post_init__(self):
        _actual(self.battle_id,self.wave,self.proof)
        if self.proof.result.minion_stagger_defeat is None:
            raise ValueError('Cleaving non-Wound defeat requires its actual typed K1 cause')
        if type(self.previous_state) is not ProfileInjuryState:
            raise TypeError('Cleaving printed Minion defeat cannot borrow Character anatomy')

    @property
    def target_id(self):return self.proof.request.target_id
    @property
    def previous_state(self):return _conditions(self.proof)
    @property
    def state(self):return self.proof.result.minion_stagger_defeat.state
    @property
    def source_id(self):return self.proof.result.minion_stagger_defeat.request_id
    @property
    def cause_key(self):return ('cleaving-minion',self.source_id)
    @property
    def fatal(self):return self.proof.result.minion_stagger_defeat.cause.outcome is MinionStaggerDefeatOutcome.DESTROYED
