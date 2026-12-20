"""A protected attacker's actual pre-Test exposure to Glamourweave."""
from dataclasses import dataclass, field, replace

from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState


@dataclass(frozen=True, slots=True)
class MorrGlamourweaveCondition:
    source: object
    proof: object
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_glamourweave_models import PcGlamourweaveProof, expected_glamourweave
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.proof) is not PcGlamourweaveProof:
            raise TypeError('protected Glamourweave retains its actual before and exposure')
        if not _same(self.proof,expected_glamourweave(self.source,self.proof.kind)):
            raise ValueError('protected Glamourweave changed its actual attack exposure')
        previous = pc_actor_injury(self.source,self.target_id)
        object.__setattr__(self,'previous_state',previous)
        object.__setattr__(self,'state',replace(previous,conditions=self.proof.after))

    @property
    def target_id(self): return self.proof.attacker_id
    @property
    def battle_id(self): return self.source.source.id
    @property
    def source_id(self): return self.proof.id+':body:'+self.target_id
