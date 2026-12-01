"""Actual post-movement Athletics consequences under an existing Morr ward."""
from __future__ import annotations
from dataclasses import dataclass,field
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof


@dataclass(frozen=True,slots=True)
class MorrTerrainTraversal:
    source:PcMeleeState
    proof:PcTerrainTraversalProof
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof,project_pc_terrain
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState or type(self.proof) is not PcTerrainTraversalProof:
            raise TypeError('Morr terrain receipt retains its actual native source and typed traversal')
        updates=project_pc_terrain(self.source,self.proof)
        object.__setattr__(self,'previous_state',pc_actor_injury(self.source,self.target_id))
        object.__setattr__(self,'state',pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id))

    @property
    def target_id(self):return self.proof.request.actor_id

    @property
    def battle_id(self):return self.source.source.id

    @property
    def source_id(self):return self.proof.request.id
