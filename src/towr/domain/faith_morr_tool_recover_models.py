"""A genuine paid instrument/medical-kit Recover in Morr's chronology.

The existing physical owner computes the complete transition. This receipt
does not manufacture a weapon pickup, another action or a healing source.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.weapon_inventory_models import WeaponGrip

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
    from towr.domain.pc_medical_equipment_models import PcMedicalToolRecoverProof


@dataclass(frozen=True,slots=True)
class MorrToolRecover:
    source:PcMeleeState
    proof:PcMusicianRecoverProof|PcMedicalToolRecoverProof
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    used_hands:tuple[WeaponGrip,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof,project_pc_musician_recover
        from towr.domain.pc_medical_equipment_models import PcMedicalToolRecoverProof,project_medical_tool_recover
        from towr.domain.pc_musician_equipment_models import _touched
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.faith_prayer_test_models import _same
        if type(self.source) is not PcMeleeState:
            raise TypeError('Morr tool Recover retains its exact actual native before frame')
        validate_pc_melee_state_source(self.source)
        if type(self.proof) not in (PcMusicianRecoverProof,PcMedicalToolRecoverProof):
            raise TypeError('Morr tool Recover requires its concrete paid instrument or medical-kit receipt')
        if not _same(self.proof,replace(self.proof)):
            raise ValueError('Morr tool Recover changed its complete physical proof source')
        project=(project_pc_musician_recover if type(self.proof) is PcMusicianRecoverProof
            else project_medical_tool_recover)
        updates=project(self.source,self.proof)
        from towr.domain._pc_projection_common import _inventory_conditions
        updates=_inventory_conditions(self.source,updates)
        equipment=self.proof.equipment
        touched=_touched(equipment.previous_tools,equipment.tools,
            equipment.previous_weapons,equipment.weapons)
        object.__setattr__(self,'state',pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id))
        object.__setattr__(self,'used_hands',tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT) if hand in touched))

    @property
    def target_id(self):return self.proof.equipment.actor_id
    @property
    def actor_id(self):return self.target_id
    @property
    def recover(self):return self.proof.result
    @property
    def source_id(self):return self.recover.request_id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
    @property
    def inventory_before(self):return self.proof.equipment.previous_weapons
    @property
    def inventory_after(self):return self.proof.equipment.weapons
