"""Actual Aim/Reload Test and hand consequences in Morr's chronology."""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.weapon_inventory_models import WeaponGrip

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_aim_models import PcAimProof
    from towr.domain.pc_npc_aim_models import PcNpcAimProof
    from towr.domain.pc_ranged_models import PcRangedReloadProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    RangedActionProof=PcAimProof|PcNpcAimProof|PcRangedReloadProof|PcNpcRangedReloadProof


def ranged_action_types():
    from towr.domain.pc_aim_models import PcAimProof
    from towr.domain.pc_npc_aim_models import PcNpcAimProof
    from towr.domain.pc_ranged_models import PcRangedReloadProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    return (PcAimProof,PcNpcAimProof,PcRangedReloadProof,PcNpcRangedReloadProof)


@dataclass(frozen=True,slots=True)
class MorrRangedAction:
    source:PcMeleeState
    proof:RangedActionProof
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    used_hands:tuple[WeaponGrip,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_aim_models import PcAimProof
        from towr.domain.pc_npc_aim_models import PcNpcAimProof
        if type(self.source) is not PcMeleeState or type(self.proof) not in ranged_action_types():
            raise TypeError('Morr ranged action retains its actual source and concrete Aim/Reload proof')
        validate_pc_melee_state_source(self.source)
        if not _same(self.proof,replace(self.proof)):
            raise ValueError('ranged action changed its complete physical proof source')
        updates=_project_pc_step_updates(self.source,self.proof)
        before=self.previous_state;after=pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id)
        if type(after) is not type(before) or after.wounds!=before.wounds:
            raise ValueError('Aim/Reload cannot create, remove or replace actual Wounds')
        if type(before) is CharacterInjuryState and after.dead!=before.dead:
            raise ValueError('Aim/Reload cannot confirm or reverse a mortal cause')
        if type(self.proof) in (PcAimProof,PcNpcAimProof):
            from towr.domain.pc_aim_source_models import actor_aim_weapon_use
            use=actor_aim_weapon_use(self.source,self.target_id)
            hands=() if use is None else use.used_hands
        else:hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT)
        object.__setattr__(self,'state',after)
        object.__setattr__(self,'used_hands',hands)

    @property
    def target_id(self):return self.proof.request.actor_id
    @property
    def actor_id(self):return self.target_id
    @property
    def source_id(self):return self.proof.request.id+':ranged-body'
    @property
    def battle_id(self):return self.source.source.id
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
