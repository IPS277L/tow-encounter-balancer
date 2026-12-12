"""Actual ordinary battlefield movement prices under an existing Morr ward."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import (
        PcBattlefieldChargeProof, PcBattlefieldRunProof, PcBattlefieldCarefulProof,
    )


@dataclass(frozen=True, slots=True)
class MorrBattlefieldAction:
    source: PcMeleeState
    proof: PcChariotControlProof | PcBattlefieldMoveProof | PcBattlefieldChargeProof | PcBattlefieldRunProof | PcBattlefieldCarefulProof
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_chariot_models import PcChariotControlProof
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
        from towr.domain.pc_beast_movement_models import PcBeastMovementProof
        from towr.domain.pc_beast_command_models import PcBeastDepartureIntentProof,PcBeastDepartureProof,project_pc_beast_step
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState or type(self.proof) not in (
                PcChariotControlProof, PcBattlefieldMoveProof, PcBeastMovementProof, PcBeastDepartureIntentProof, PcBeastDepartureProof, *BATTLEFIELD_MANOEUVRE_PROOFS):
            raise TypeError('Morr movement retains its exact native source and concrete movement receipt')
        # The existing physical owner checks route, Test/Fate, Conditions,
        # action cost and injury prices; no caller supplies a replacement body.
        updates = (project_pc_beast_step(self.source,self.proof)
            if type(self.proof) in (PcBeastMovementProof,PcBeastDepartureIntentProof,PcBeastDepartureProof)
            else _project_pc_step_updates(self.source, self.proof))
        object.__setattr__(self, 'previous_state', pc_actor_injury(self.source, self.target_id))
        object.__setattr__(self, 'state', pc_actor_injury(MorrPhysicalView(self.source, updates), self.target_id))

    @property
    def target_id(self):
        return self.proof.actor_id

    @property
    def battle_id(self):
        return self.source.source.id

    @property
    def source_id(self):
        from towr.domain.pc_faith_combat_models import faith_combat_proof_id
        return faith_combat_proof_id(self.proof, self.source)
