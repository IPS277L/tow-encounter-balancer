"""Sigmar's real non-health recovery under an existing Morr contact."""
from dataclasses import dataclass,field,replace

from towr.domain.faith_favour_models import SigmarStaggerRecovery
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState


@dataclass(frozen=True,slots=True)
class MorrSigmarRecovery:
    recovery:SigmarStaggerRecovery
    previous_state:CharacterInjuryState|ProfileInjuryState
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        if type(self.recovery) is not SigmarStaggerRecovery or replace(self.recovery)!=self.recovery:
            raise TypeError('Morr retains the actual canonical Sigmar recovery')
        if type(self.previous_state) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('Sigmar recovery retains its actual typed injury body')
        if self.previous_state.conditions!=self.recovery.previous:
            raise ValueError('Sigmar recovery cannot replace its original Conditions')
        object.__setattr__(self,'state',replace(self.previous_state,conditions=self.recovery.conditions))

    @property
    def target_id(self):return self.recovery.source.actor_id

    @property
    def battle_id(self):return self.recovery.source.battle_id

    @property
    def source_id(self):return self.battle_id+':sigmar-stagger-recovery:'+self.target_id
