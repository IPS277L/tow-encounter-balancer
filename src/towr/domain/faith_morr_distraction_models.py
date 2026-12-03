"""Finite actual confirmed-focus-death expiry for a protected NPC body."""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING
from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof


@dataclass(frozen=True,slots=True)
class MorrNpcDistractionExpiry:
    """The exact existing confirmed-focus-death owner removes its own flag."""
    source:PcMeleeState
    proof:PcNpcDistractionExpiredProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        from towr.domain.pc_npc_distraction_models import (
            PcNpcDistractionExpiredProof,expected_pc_npc_distraction_expiry,
        )
        if type(self.source) is not PcMeleeState or type(self.proof) is not PcNpcDistractionExpiredProof:
            raise TypeError('NPC distraction expiry retains its exact native source and typed proof')
        validate_pc_melee_state_source(self.source)
        if not _same(self.proof,expected_pc_npc_distraction_expiry(self.source)):
            raise ValueError('NPC distraction expiry requires its actual source and confirmed focus death')

    @property
    def target_id(self):return self.proof.source.actor_id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def source_id(self):return self.battle_id+':distraction-expiry:'+self.target_id+':'+self.proof.death_source_id
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
    @property
    def state(self):
        return replace(self.previous_state,
            conditions=self.previous_state.conditions.without_condition(Condition.DISTRACTED))
