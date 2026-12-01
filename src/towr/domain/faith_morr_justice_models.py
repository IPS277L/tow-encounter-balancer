"""The independent nonfatal Defenceless source of Sword of Justice."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_weapon_prayer_models import SwordJusticeOutcome
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_justice_models import PcJusticeDefeatProof


@dataclass(frozen=True,slots=True)
class MorrJusticeDefenceless:
    proof:PcJusticeDefeatProof
    previous_state:CharacterInjuryState|ProfileInjuryState
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_justice_models import PcJusticeDefeatProof,validate_pc_justice_defeat
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.faith_prayer_test_models import _same
        if type(self.proof) is not PcJusticeDefeatProof:
            raise TypeError('Justice Condition retains its actual admitted sword Wound consequence')
        validate_pc_justice_defeat(self.proof.source,self.proof)
        if self.proof.effect.judgement.outcome is not SwordJusticeOutcome.DEFENCELESS:
            raise ValueError('ordinary living defeat cannot invent a Defenceless Condition')
        if type(self.previous_state) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('Justice Condition retains its actual complete preceding body')
        replace(self.previous_state)
        if not _same(pc_actor_injury(self.proof.source,self.target_id),self.previous_state):
            raise ValueError('Justice Condition replaced its actual target body')
        object.__setattr__(self,'state',replace(self.previous_state,
            conditions=self.previous_state.conditions.with_condition(Condition.DEFENCELESS)))

    @property
    def target_id(self):return self.proof.target_id
    @property
    def battle_id(self):return self.proof.battle_id
    @property
    def source_id(self):return self.proof.id+':body'
