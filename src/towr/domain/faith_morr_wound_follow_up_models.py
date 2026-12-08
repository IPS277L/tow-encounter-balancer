"""Canonical mandatory Wound responses; no healing, action grant or RNG.

The mortality owner matches each request to an actual accepted Wound's
follow-ups. Native admission also binds the complete current Test/body source.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.injury_models import (
    CharacterInjuryState,WoundEnduranceTestRequest,WoundEnduranceTestResult,
    WoundChoiceResult,WoundConsequenceRequest,
)
from towr.domain.test_models import TestRequest,TestResult
from towr.domain.talent_bash_attack_models import _completed_test
from towr.domain.wound_expiry_models import _readmit_children,_exact
from towr.rules.wound_effect_resolution import resolve_wound_endurance_test,resolve_wound_choice

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeParticipantState,PcHandDropProof,PcBodyConsequenceProof
    from towr.domain.pc_npc_champion_models import NpcChampionBody
    from towr.domain.talent_models import AcquiredTalent


def _identity(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Morr Wound follow-up requires its exact nonempty identifier')


def _body_after_carrying(before,after,strength,independent_conditions,talents):
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.weapon_inventory_models import carrying_burden_rule_ids
    from towr.domain.carrying_condition_models import carrying_conditions_after_change
    if type(strength) is not int or strength<1:
        raise TypeError('Morr anatomy requires actual positive Strength')
    if type(independent_conditions) is not frozenset or any(
            value is not Condition.BURDENED for value in independent_conditions):
        raise TypeError('Morr anatomy retains exact independent Carrying causes')
    injury=replace(after.injury,conditions=carrying_conditions_after_change(after.injury.conditions,
        previously_overloaded=bool(carrying_burden_rule_ids(before.weapon_inventory,strength,talents=talents)),
        overloaded=bool(carrying_burden_rule_ids(after.weapon_inventory,strength,talents=talents)),
        independent_burdened=has_ongoing_condition(after.injury,Condition.BURDENED)
            or Condition.BURDENED in independent_conditions))
    return replace(after,injury=injury)


@dataclass(frozen=True,slots=True)
class MorrWoundEndurance:
    target_id:str
    previous_state:CharacterInjuryState
    request:WoundEnduranceTestRequest
    test_request:TestRequest
    test:TestResult
    result:WoundEnduranceTestResult

    def __post_init__(self):
        _identity(self.target_id)
        for value,cls in ((self.previous_state,CharacterInjuryState),(self.request,WoundEnduranceTestRequest),
                (self.test_request,TestRequest),(self.test,TestResult),(self.result,WoundEnduranceTestResult)):
            if type(value) is not cls:raise TypeError('Wound Endurance retains its exact actual sources')
            _readmit_children(value)
        _completed_test(self.test_request,self.test)
        canonical=resolve_wound_endurance_test(self.request,self.previous_state,self.test)
        if self.result!=canonical:raise ValueError('Morr Endurance changed its actual canonical result')
        _exact(self.result,canonical)

    @property
    def state(self):return self.result.state
    @property
    def source_id(self):return self.request.test_id+':morr-follow-up'
    @property
    def follow_ups(self):return self.result.follow_ups


@dataclass(frozen=True,slots=True)
class MorrWoundChoice:
    source_id:str
    target_id:str
    previous_state:CharacterInjuryState
    result:WoundChoiceResult

    def __post_init__(self):
        _identity(self.source_id);_identity(self.target_id)
        if type(self.previous_state) is not CharacterInjuryState or type(self.result) is not WoundChoiceResult:
            raise TypeError('Morr Wound choice retains its actual body and result')
        _readmit_children(self.previous_state);_readmit_children(self.result)
        canonical=resolve_wound_choice(self.result.request,self.previous_state,self.result.selected_choice)
        if self.result!=canonical:raise ValueError('Morr Wound choice changed its actual canonical result')
        _exact(self.result,canonical)

    @property
    def request(self):return self.result.request
    @property
    def state(self):return self.result.state
    @property
    def follow_ups(self):return self.result.follow_ups


@dataclass(frozen=True,slots=True)
class MorrBodyConsequence:
    source_id:str
    body:PcMeleeParticipantState|NpcChampionBody
    proof:PcHandDropProof|PcBodyConsequenceProof
    strength:int
    independent_conditions:frozenset[Condition]=frozenset()
    talents: tuple[AcquiredTalent, ...] = field(default=(), kw_only=True)
    after:PcMeleeParticipantState|NpcChampionBody=field(init=False)
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeParticipantState,PcHandDropProof,PcBodyConsequenceProof
        from towr.domain.pc_npc_champion_models import NpcChampionBody
        from towr.domain._pc_heavy_wound_projection import body_consequence
        _identity(self.source_id)
        if type(self.body) not in (PcMeleeParticipantState,NpcChampionBody):
            raise TypeError('Morr anatomy requires its actual complete Character body')
        if type(self.proof) not in (PcHandDropProof,PcBodyConsequenceProof):
            raise TypeError('Morr anatomy requires its actual typed consequence proof')
        _readmit_children(self.body);_readmit_children(self.proof)
        if type(self.proof.source) is not WoundConsequenceRequest:
            raise TypeError('Morr anatomy retains its exact mandatory Wound request')
        proof=(PcBodyConsequenceProof(self.proof.source,self.proof.die,self.proof.hand)
            if type(self.proof) is PcHandDropProof else self.proof)
        after=body_consequence(self.body,proof)
        injury=self.body.injury if type(self.proof) is PcHandDropProof else after.injury
        after=_body_after_carrying(self.body,replace(after,injury=injury),self.strength,self.independent_conditions,self.talents)
        object.__setattr__(self,'after',after)
        object.__setattr__(self,'state',after.injury)

    @property
    def target_id(self):return self.body.actor_id
    @property
    def previous_state(self):return self.body.injury
    @property
    def request(self):return self.proof.source
    @property
    def follow_ups(self):return ()


MORR_WOUND_FOLLOW_UPS=(MorrWoundEndurance,MorrWoundChoice,MorrBodyConsequence)


@dataclass(frozen=True,slots=True)
class MorrTerminalClutch:
    """Reconcile W18 when an accepted terminal or returned body loses a hand.

    This is the injury's automatic continuation, without a second Wound,
    invented pending request or another action. Physical markers belong to
    the native equipment projection, not this health receipt.
    """
    body:PcMeleeParticipantState|NpcChampionBody
    strength:int
    independent_conditions:frozenset[Condition]=frozenset()
    talents: tuple[AcquiredTalent, ...] = field(default=(), kw_only=True)
    after:PcMeleeParticipantState|NpcChampionBody=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeParticipantState
        from towr.domain.pc_npc_champion_models import NpcChampionBody
        from towr.domain._pc_heavy_wound_projection import reconcile_clutch
        if type(self.body) not in (PcMeleeParticipantState,NpcChampionBody) or not self.body.terminal_body:
            raise TypeError('terminal clutch requires its actual complete body and accepted physical application bank')
        _readmit_children(self.body)
        canonical=reconcile_clutch(self.body)
        if canonical==self.body:
            raise ValueError('terminal clutch cannot invent a hand change or repeat its reconciliation')
        object.__setattr__(self,'after',_body_after_carrying(self.body,canonical,self.strength,self.independent_conditions,self.talents))

    @property
    def source_id(self):
        from towr.domain.faith_morr_inventory_models import _terminal_source_id
        return _terminal_source_id(self.body.terminal_body[-1])+':terminal-clutch'
    @property
    def target_id(self):return self.body.actor_id
    @property
    def previous_state(self):return self.body.injury
    @property
    def state(self):return self.after.injury
