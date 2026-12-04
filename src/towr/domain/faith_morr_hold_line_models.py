"""One actual Hold the Line recipient's protected Condition removal."""
from dataclasses import dataclass,field,replace

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState


@dataclass(frozen=True,slots=True)
class MorrHoldLineRecovery:
    proof:object
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_hold_line_models import PcHoldLineProof,project_pc_hold_line
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.proof) is not PcHoldLineProof or type(self.proof.source) is not PcMeleeState:
            raise TypeError('protected Hold the Line retains its exact source-bound native continuation')
        if type(self.target_id) is not str or self.proof.result is None:
            raise TypeError('protected Hold the Line needs its actual final Leadership recipient')
        if self.target_id not in self.proof.result.affected_actor_ids:
            raise ValueError('Hold the Line cannot clear another protected body')
        updates=project_pc_hold_line(self.source,self.proof)
        before=pc_actor_injury(self.source,self.target_id)
        after=pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id)
        object.__setattr__(self,'previous_state',before)
        object.__setattr__(self,'state',after)

    @property
    def source(self):return self.proof.source
    @property
    def battle_id(self):return self.source.source.id
    @property
    def source_id(self):return self.proof.id+':recipient:'+self.target_id
