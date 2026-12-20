"""Concrete paid inventory Recover bodies while protected by Morr.

The existing finite physical owners authenticate resources, Tests, hands and
the chosen recipient. This receipt never accepts a caller's after-body or
infers a healing event from a change in HP.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.weapon_inventory_models import WeaponGrip

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_potion_models import PcPotionRecoverProof
    from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
    from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
    from towr.domain.pc_weighted_net_models import PcNetPickupProof,PcNetReleaseProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
    from towr.domain.pc_briarroot_models import PcBriarrootReleaseProof
    from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof
    from towr.domain.pc_back_in_saddle_models import PcBackInSaddleRecoverProof
    InventoryRecoverProof=(PcPotionRecoverProof|PcNpcPotionRecoverProof|PcScarabHealingProof|PcNetPickupProof|PcNetReleaseProof
        |PcBriarrootWeaponPickupProof|PcBriarrootReleaseProof|PcHammerRetrievalProof|PcBackInSaddleRecoverProof)


def inventory_recover_types():
    from towr.domain.pc_potion_models import PcPotionRecoverProof
    from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
    from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
    from towr.domain.pc_weighted_net_models import PcNetPickupProof,PcNetReleaseProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
    from towr.domain.pc_briarroot_models import PcBriarrootReleaseProof
    from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof
    from towr.domain.pc_back_in_saddle_models import PcBackInSaddleRecoverProof
    return (PcPotionRecoverProof,PcNpcPotionRecoverProof,PcScarabHealingProof,PcNetPickupProof,PcNetReleaseProof,
        PcBriarrootWeaponPickupProof,PcBriarrootReleaseProof,PcHammerRetrievalProof,PcBackInSaddleRecoverProof)


def inventory_recover_execution(proof):
    from towr.domain.pc_back_in_saddle_models import PcBackInSaddleRecoverProof
    if type(proof) not in inventory_recover_types():raise TypeError('not a concrete inventory Recover')
    return proof.recovery if type(proof) is PcBackInSaddleRecoverProof else proof.result


def inventory_recover_targets(proof):
    from towr.domain.recover_models import RecoverStandardResult,RecoverConditionRemovalChoice
    execution=inventory_recover_execution(proof)
    targets=(execution.source_request.actor_id,)
    if type(execution.resolution) is RecoverStandardResult:
        targets=(*targets,*(row.entity_id for row in execution.resolution.condition_changes))
    if type(execution.source_request.choice) is RecoverConditionRemovalChoice:
        targets=(*targets,execution.source_request.choice.target.entity_id)
    return tuple(dict.fromkeys(targets))


@dataclass(frozen=True,slots=True)
class MorrInventoryRecover:
    source:PcMeleeState
    proof:InventoryRecoverProof
    target_id:str
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    used_hands:tuple[WeaponGrip,...]=field(init=False)
    wound_sequence:int|None=field(init=False)
    heals_profile_wound:bool=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_potion_models import PcPotionRecoverProof
        from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
        from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
        if type(self.source) is not PcMeleeState or type(self.proof) not in inventory_recover_types():
            raise TypeError('Morr inventory Recover requires its exact source and finite paid physical proof')
        validate_pc_melee_state_source(self.source)
        if self.target_id not in inventory_recover_targets(self.proof):
            raise ValueError('inventory Recover cannot alter an unchosen recipient')
        if not _same(self.proof,replace(self.proof)):
            raise ValueError('inventory Recover changed its actual canonical proof')
        updates=_project_pc_step_updates(self.source,self.proof)
        view=MorrPhysicalView(self.source,updates)
        before=self.previous_state;after=pc_actor_injury(view,self.target_id)
        if type(after) is not type(before):raise TypeError('inventory Recover cannot change the actual body type')
        healing=(type(self.proof) in (PcPotionRecoverProof,PcNpcPotionRecoverProof,PcScarabHealingProof)
            and self.target_id==self.actor_id)
        sequence=self.proof.selection.wound_sequence if healing and type(before) is CharacterInjuryState else None
        if type(before) is CharacterInjuryState:
            if len(after.wounds)!=len(before.wounds) or after.dead!=before.dead:
                raise ValueError('inventory Recover cannot create Wounds or confirm/reverse death')
            changed=tuple(old.sequence for old,new in zip(before.wounds,after.wounds,strict=True) if old!=new)
            if any(wound!=sequence for wound in changed):
                raise ValueError('only the actually selected Potion or Scarab Wound can heal')
        elif after.wounds!=before.wounds and not (healing and after.wounds==before.wounds-1):
            raise ValueError('only actual potion or Scarab healing can remove one Profile Wound')
        hands=set()
        if self.target_id==self.actor_id:
            if type(self.proof) in (PcPotionRecoverProof,PcNpcPotionRecoverProof):hands.add(WeaponGrip(self.proof.selection.hand.value))
            elif type(self.proof) is PcScarabHealingProof:
                grip=pc_actor_inventory(self.source,self.actor_id).item(self.proof.selection.item_id).grip
                hands.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH else (grip,))
            old=pc_actor_inventory(self.source,self.actor_id);new=pc_actor_inventory(view,self.actor_id)
            if old is not None and new is not None:
                for item in new.items:
                    prior=next((row for row in old.items if row.id==item.id),None)
                    if prior is not None and (item.location,item.grip)!=(prior.location,prior.grip) and item.grip is not None:
                        hands.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if item.grip is WeaponGrip.BOTH else (item.grip,))
        object.__setattr__(self,'state',after)
        object.__setattr__(self,'used_hands',tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT) if hand in hands))
        object.__setattr__(self,'wound_sequence',sequence)
        object.__setattr__(self,'heals_profile_wound',healing and type(before) is ProfileInjuryState
            and after.wounds<before.wounds)

    @property
    def recover(self):return inventory_recover_execution(self.proof)
    @property
    def actor_id(self):return self.recover.source_request.actor_id
    @property
    def source_id(self):return self.recover.request_id+':inventory-body:'+self.target_id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
