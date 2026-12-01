"""An explicit GM consciousness observation changes its own incapacity cause.

PG123 makes an unconscious creature Defenceless. No Wound, treatment, contact
or mortality event is invented here; native admission binds the complete GM
proof and previous fact to their actual history prefix.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,WoundConditionEffect
from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof
from towr.domain.wound_expiry_models import _readmit_children,_exact

if TYPE_CHECKING:
    from towr.domain.faith_morr_death_models import MorrTerminalWoundApplication


@dataclass(frozen=True,slots=True)
class _TerminalBody:
    actor_id:str
    injury:CharacterInjuryState
    terminal_body:tuple[MorrTerminalWoundApplication,...]


@dataclass(frozen=True,slots=True)
class MorrConsciousnessChange:
    proof:PcFaithGmConsciousnessProof
    previous_fact:FaithConsciousnessFact
    previous_state:CharacterInjuryState|ProfileInjuryState
    terminal_wounds:tuple[MorrTerminalWoundApplication,...]=()
    independent_conditions:frozenset[Condition]=frozenset()
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        from towr.domain.pc_terminal_body_models import validate_terminal_body
        if type(self.proof) is not PcFaithGmConsciousnessProof or type(self.previous_fact) is not FaithConsciousnessFact:
            raise TypeError('Morr consciousness requires its actual typed GM proof and previous explicit fact')
        _readmit_children(self.proof);_readmit_children(self.previous_fact)
        if (self.proof.fact.actor_id!=self.previous_fact.actor_id
                or self.proof.id==self.previous_fact.id):
            raise ValueError('Morr consciousness cannot borrow or repeat an actual actor fact')
        if type(self.previous_state) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('Morr consciousness retains its actual complete Character or Profile body')
        _injury(self.previous_state);_readmit_children(self.previous_state)
        if type(self.previous_state) is CharacterInjuryState and self.previous_state.dead:
            raise ValueError('a consciousness observation cannot resurrect a confirmed dead body')
        if type(self.terminal_wounds) is not tuple:
            raise TypeError('Morr consciousness retains its immutable actual terminal application bank')
        _readmit_children(self.terminal_wounds)
        if type(self.previous_state) is CharacterInjuryState:
            validate_terminal_body(_TerminalBody(self.target_id,self.previous_state,self.terminal_wounds))
        elif self.terminal_wounds:
            raise ValueError('Profile consciousness cannot invent Character terminal anatomy')
        if (type(self.independent_conditions) is not frozenset
                or any(type(value) is not Condition or value is not Condition.DEFENCELESS
                    for value in self.independent_conditions)):
            raise TypeError('Morr consciousness retains exact independent Defenceless source facts')
        conditions=self.previous_state.conditions
        wound_cause=(type(self.previous_state) is CharacterInjuryState and any(
            type(effect) is WoundConditionEffect and effect.condition is Condition.DEFENCELESS
            for effect in self.previous_state.active_wound_effects))
        terminal_cause=any(not entry.current_facts.conscious for entry in self.terminal_wounds)
        # A newly observed loss of consciousness cannot take ownership of a
        # pre-existing source, making it disappear when the GM later says true.
        if (self.previous_fact.conscious and conditions.has(Condition.DEFENCELESS)
                and not wound_cause and not terminal_cause
                and Condition.DEFENCELESS not in self.independent_conditions):
            raise ValueError('Morr consciousness must preserve the actual prior independent incapacity')
        if not self.proof.fact.conscious or wound_cause or terminal_cause:
            conditions=conditions.with_condition(Condition.DEFENCELESS)
        elif (not self.previous_fact.conscious
                and Condition.DEFENCELESS not in self.independent_conditions):
            conditions=conditions.without_condition(Condition.DEFENCELESS)
        object.__setattr__(self,'state',replace(self.previous_state,conditions=conditions))
        _exact(self.state,replace(self.state))

    @property
    def target_id(self):return self.proof.fact.actor_id
    @property
    def source_id(self):return self.proof.id
    @property
    def fact(self):return self.proof.fact
