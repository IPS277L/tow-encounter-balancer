"""Morr retains the condition removed by an admitted Steer Clear event."""
from dataclasses import dataclass, field

from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState


@dataclass(frozen=True, slots=True)
class MorrSteerClear:
    source: object
    proof: object
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_steer_clear_models import PcSteerClearProof, project_pc_steer_clear
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState or type(self.proof) is not PcSteerClearProof:
            raise TypeError('protected Steer Clear retains its exact native source and proof')
        updates = project_pc_steer_clear(self.source,self.proof)
        object.__setattr__(self,'previous_state',pc_actor_injury(self.source,self.target_id))
        object.__setattr__(self,'state',pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id))

    @property
    def target_id(self):
        return self.proof.passenger_id

    @property
    def battle_id(self):
        return self.source.source.id

    @property
    def source_id(self):
        return self.proof.id
