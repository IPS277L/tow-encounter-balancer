"""The real passive Hatred receipt changes only its protected body's focus."""
from dataclasses import dataclass, field, replace
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState


@dataclass(frozen=True, slots=True)
class MorrHatredConditions:
    proof: object
    target_id: str
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_hatred_models import PcHatredProof
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.faith_prayer_test_models import _same
        if type(self.target_id) is not str or not self.target_id.strip():
            raise TypeError('protected Hatred retains the exact actual body identity')
        if type(self.proof) is not PcHatredProof or not _same(self.proof, replace(self.proof)):
            raise TypeError('protected Hatred requires its actual canonical passive receipt')
        change=next((row for row in self.proof.changes if row.actor_id==self.target_id),None)
        if change is None:
            raise ValueError('protected Hatred cannot change an unrelated or unchanged body')
        previous=pc_actor_injury(self.source,self.target_id)
        if previous.conditions!=change.before:
            raise ValueError('protected Hatred lost its actual preceding Conditions')
        object.__setattr__(self,'previous_state',previous)
        object.__setattr__(self,'state',replace(previous,conditions=change.after))

    @property
    def source(self): return self.proof.source
    @property
    def battle_id(self): return self.source.source.id
    @property
    def source_id(self): return self.proof.id+':body:'+self.target_id
