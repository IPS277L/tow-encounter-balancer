"""The actual Bitter retreat's condition change, without a new health price."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_bitter_stagger_models import PcBitterGiveGroundProof


@dataclass(frozen=True, slots=True)
class MorrBitterGiveGroundConditions:
    before: PcMeleeState
    proof: PcBitterGiveGroundProof
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_bitter_stagger_models import PcBitterGiveGroundProof
        from towr.domain.pc_actor_models import pc_actor_injury
        if type(self.before) is not PcMeleeState or type(self.proof) is not PcBitterGiveGroundProof:
            raise TypeError('Bitter retreat Conditions retain their exact actual frame and movement proof')
        if not _same(self.before, self.proof.source) or not _same(self.proof, replace(self.proof)):
            raise ValueError('Bitter retreat Conditions changed the actual preceding movement source')
        previous = pc_actor_injury(self.before, self.target_id)
        if not _same(previous.conditions, self.proof.request.mover_conditions):
            raise ValueError('Bitter retreat Conditions replaced the actual moving body')
        object.__setattr__(self, 'previous_state', previous)
        object.__setattr__(self, 'state', replace(previous, conditions=self.proof.result.conditions))

    @property
    def target_id(self): return self.proof.request.mover_id
    @property
    def battle_id(self): return self.before.source.id
    @property
    def source_id(self): return self.proof.id+':body-conditions'
