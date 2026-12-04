"""Actual post-interception terrain Test and body consequence under Morr."""
from dataclasses import dataclass, field, replace


@dataclass(frozen=True,slots=True)
class MorrInterceptorTerrain:
    proof:object
    previous_state:object=field(init=False)
    state:object=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_interceptor_movement_models import PcInterceptorTerrainProof,interceptor_terrain_body
        if type(self.proof) is not PcInterceptorTerrainProof:raise TypeError('Morr terrain requires its exact actual Interceptor receipt')
        replace(self.proof)
        from towr.domain.pc_actor_models import pc_actor_injury
        object.__setattr__(self,'previous_state',pc_actor_injury(self.source,self.target_id))
        object.__setattr__(self,'state',interceptor_terrain_body(self.proof))

    @property
    def source(self):return self.proof.source
    @property
    def target_id(self):return self.proof.actor_id
    @property
    def source_id(self):return self.proof.id+':body'
    @property
    def battle_id(self):return self.source.source.id
