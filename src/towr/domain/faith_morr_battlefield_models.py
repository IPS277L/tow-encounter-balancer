"""Actual ordinary battlefield movement prices under an existing Morr ward."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_vehicle_models import PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleBoardingProof,PcVehicleDouseProof,PcVehicleTractionControlProof,PcVehicleTractionRecoveryProof
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_battlefield_manoeuvre_models import (
        PcBattlefieldChargeProof, PcBattlefieldRunProof, PcBattlefieldCarefulProof,
    )


@dataclass(frozen=True, slots=True)
class MorrBattlefieldAction:
    source: PcMeleeState
    proof: PcChariotControlProof | PcBattlefieldMoveProof | PcBattlefieldChargeProof | PcBattlefieldRunProof | PcBattlefieldCarefulProof | PcVehicleDriveProof | PcVehicleAttackProof | PcVehicleFaultProof | PcVehicleBoardingProof | PcVehicleDouseProof | PcVehicleTractionControlProof | PcVehicleTractionRecoveryProof
    vehicle_target_id: str | None = None
    vehicle_price_only: bool = field(default=False, kw_only=True)
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_chariot_models import PcChariotControlProof
        from towr.domain.pc_vehicle_models import PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleBoardingProof,PcVehicleDouseProof,PcVehicleTractionControlProof,PcVehicleTractionRecoveryProof
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
        from towr.domain.pc_beast_movement_models import PcBeastMovementProof
        from towr.domain.pc_beast_command_models import PcBeastDepartureIntentProof,PcBeastDepartureProof,project_pc_beast_step
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState or type(self.proof) not in (
                PcChariotControlProof, PcBattlefieldMoveProof, PcBeastMovementProof, PcBeastDepartureIntentProof, PcBeastDepartureProof, PcVehicleDriveProof,PcVehicleAttackProof,PcVehicleFaultProof,PcVehicleBoardingProof,PcVehicleDouseProof,PcVehicleTractionControlProof,PcVehicleTractionRecoveryProof,*BATTLEFIELD_MANOEUVRE_PROOFS):
            raise TypeError('Morr movement retains its exact native source and concrete movement receipt')
        if type(self.proof) is PcVehicleFaultProof:
            affected=(*self.proof.affected_actor_ids,*(actor for actor,_,_ in self.proof.tests),
                *((self.proof.dropped_weapon.owner_id,) if self.proof.dropped_weapon is not None else ()))
            if self.vehicle_target_id not in affected:raise ValueError('vehicle Fault requires its actual affected occupant')
        elif self.vehicle_target_id is not None:raise ValueError('only vehicle Fault has an independently affected body')
        # The existing physical owner checks route, Test/Fate, Conditions,
        # action cost and injury prices; no caller supplies a replacement body.
        if type(self.vehicle_price_only) is not bool:
            raise TypeError('vehicle price phase selector requires exact bool')
        if self.vehicle_price_only:
            from towr.domain.pc_vehicle_drive_models import _drive_allowance, selected_vehicle_drive, _drive_test
            from towr.domain.pc_vehicle_source_models import VehicleDriveMode
            from towr.domain.faith_prayer_test_models import _same
            if type(self.proof) is not PcVehicleDriveProof or self.proof.portal is not None:
                raise ValueError('Morr vehicle price requires its ordinary driving allowance')
            selected=selected_vehicle_drive(self.source,free=self.proof.drive.mode is VehicleDriveMode.FREE,
                paid=self.proof.drive.mode is not VehicleDriveMode.FREE)
            if selected is None:raise ValueError('Morr vehicle price requires its actual available driving route')
            canonical,updates=_drive_allowance(self.source,selected,_drive_test(self.source,selected),
                self.proof.result,self.proof.decline,self.proof.glorious)
            if not _same(canonical,self.proof):raise ValueError('Morr vehicle price changed its actual driving allowance')
        else:updates = (project_pc_beast_step(self.source,self.proof)
            if type(self.proof) in (PcBeastMovementProof,PcBeastDepartureIntentProof,PcBeastDepartureProof)
            else _project_pc_step_updates(self.source, self.proof))
        object.__setattr__(self, 'previous_state', pc_actor_injury(self.source, self.target_id))
        object.__setattr__(self, 'state', pc_actor_injury(MorrPhysicalView(self.source, updates), self.target_id))

    @property
    def target_id(self):
        return self.proof.actor_id if self.vehicle_target_id is None else self.vehicle_target_id

    @property
    def battle_id(self):
        return self.source.source.id

    @property
    def source_id(self):
        from towr.domain.pc_faith_combat_models import faith_combat_proof_id
        return faith_combat_proof_id(self.proof, self.source)
