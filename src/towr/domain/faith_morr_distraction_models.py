"""Native distraction receipts for Morr-protected bodies."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from typing import TYPE_CHECKING
from towr.domain.condition_models import Condition
from towr.domain.faith_prayer_test_models import _same
if TYPE_CHECKING:
    from towr.domain.pc_investigation_models import PcInvestigationProof
    from towr.domain.pc_crystal_ball_models import PcCrystalBallProof
    from towr.domain.pc_distraction_models import PcDistractEnded, PcDistractProof, PcDistractRecovery
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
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
    def source_id(self):return self.battle_id+':distraction-expiry:'+self.target_id+':'+self.proof.death_source_id+(
        '' if self.proof.body is None else ':'+self.proof.body.body_id)
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
    @property
    def state(self):
        if self.proof.injury is not None:return self.proof.injury
        return replace(self.previous_state,
            conditions=self.previous_state.conditions.without_condition(Condition.DISTRACTED))


@dataclass(frozen=True, slots=True)
class MorrDistraction:
    source: PcMeleeState
    proof: PcDistractEnded | PcDistractProof | PcGroupDistractProof | PcCoolerHeadsActionProof | PcDistractRecovery | PcInvestigationProof | PcCrystalBallProof
    target_id: str
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_distraction_models import distraction_body_updates
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState:
            raise TypeError('Morr Distract requires its actual native source')
        actors, updates = distraction_body_updates(self.source,self.proof)
        if self.target_id not in actors:
            raise ValueError('Morr Distract requires the actual acting or affected body')
        object.__setattr__(self,'previous_state',pc_actor_injury(self.source,self.target_id))
        object.__setattr__(self,'state',pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id))

    @property
    def source_id(self):
        return self.proof.id+':body:'+self.target_id

    @property
    def battle_id(self):
        return self.source.source.id
