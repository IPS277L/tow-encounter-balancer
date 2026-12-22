"""Finite actual equipment transitions in Morr's chronological body ledger.

Each receipt replays the concrete existing physical owner. In particular a
Shield drop keeps its own injury price; it is not approximated by a new action.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.weapon_inventory_models import WeaponGrip

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcHandSwapProof,PcBackupWeaponDrawProof
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
    from towr.domain.pc_shield_models import PcShieldReleaseProof,PcShieldDropProof,PcShieldApproachProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof
    from towr.domain.pc_net_models import PcNpcNetDrawProof
    from towr.domain.pc_weighted_net_models import PcNetIncidentalPickupProof,PcNetApproachProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponApproachProof
    from towr.domain.pc_short_opening_models import PcNpcApproachProof
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof
    from towr.domain.pc_changeling_models import ChangelingTransformationProof
    InventoryPreparationProof=(PcRetreatCoverProof|PcHandSwapProof|PcBackupWeaponDrawProof|PcWeaponSwapProof|PcNpcWeaponEquipProof
        |PcShieldReleaseProof|PcShieldDropProof|PcShieldApproachProof|PcNpcShieldDropProof|PcNpcNetDrawProof
        |PcNetIncidentalPickupProof|PcNetApproachProof|PcBriarrootWeaponApproachProof|PcNpcApproachProof|ChangelingTransformationProof)


def inventory_preparation_types():
    from towr.domain.pc_melee_result_models import PcHandSwapProof,PcBackupWeaponDrawProof
    from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
    from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
    from towr.domain.pc_shield_models import PcShieldReleaseProof,PcShieldDropProof,PcShieldApproachProof
    from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof
    from towr.domain.pc_net_models import PcNpcNetDrawProof
    from towr.domain.pc_weighted_net_models import PcNetIncidentalPickupProof,PcNetApproachProof
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponApproachProof
    from towr.domain.pc_short_opening_models import PcNpcApproachProof
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof
    from towr.domain.pc_changeling_models import ChangelingTransformationProof
    return (PcRetreatCoverProof,PcHandSwapProof,PcBackupWeaponDrawProof,PcWeaponSwapProof,PcNpcWeaponEquipProof,
        PcShieldReleaseProof,PcShieldDropProof,PcShieldApproachProof,PcNpcShieldDropProof,PcNpcNetDrawProof,
        PcNetIncidentalPickupProof,PcNetApproachProof,PcBriarrootWeaponApproachProof,PcNpcApproachProof,ChangelingTransformationProof)


def inventory_preparation_actor(state,proof):
    if type(proof) not in inventory_preparation_types():raise TypeError('not a concrete equipment preparation')
    from towr.domain.pc_melee_result_models import PcHandSwapProof
    if type(proof) is PcHandSwapProof:
        if state.round_state.active_turn is None:raise ValueError('hand swap needs its actual own turn')
        return state.round_state.active_turn.actor_id
    return proof.actor_id


@dataclass(frozen=True,slots=True)
class MorrInventoryPreparation:
    source:PcMeleeState
    proof:InventoryPreparationProof
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    used_hands:tuple[WeaponGrip,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source,PcHandSwapProof
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_weapon_inventory import PcWeaponSwapProof,pc_weapon_swap_hands
        from towr.domain.pc_shield_models import PcShieldReleaseProof,PcShieldDropProof
        from towr.domain.pc_npc_shield_models import PcNpcShieldDropProof
        if type(self.source) is not PcMeleeState or type(self.proof) not in inventory_preparation_types():
            raise TypeError('Morr preparation retains its exact source and concrete equipment proof')
        validate_pc_melee_state_source(self.source)
        if not _same(self.proof,replace(self.proof)):raise ValueError('equipment preparation changed its full source')
        changes=_project_pc_step_updates(self.source,self.proof)
        view=MorrPhysicalView(self.source,changes)
        before=self.previous_state;after=pc_actor_injury(view,self.target_id)
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.injury_models import injury_is_defeated
        if type(after) is not type(before):
            # The projected change can exchange an empty counter for an empty
            # Wound table (or vice versa). Neither can carry a mortality ledger.
            if (type(self.proof) is not ChangelingTransformationProof
                    or {type(before), type(after)} != {CharacterInjuryState, ProfileInjuryState}
                    or before.wounds or after.wounds or injury_is_defeated(before) or injury_is_defeated(after)
                    or any(row.target_id == self.target_id for row in self.source.morr_protections)):
                raise ValueError('incidental equipment cannot change an injury family')
        elif after.wounds!=before.wounds:
            raise ValueError('incidental equipment cannot create, replace or heal a Wound')
        elif type(before) is CharacterInjuryState and after.dead!=before.dead:
            raise ValueError('incidental equipment cannot confirm or reverse a mortal cause')
        hands=set()
        if type(self.proof) is PcWeaponSwapProof:
            hands.update(pc_weapon_swap_hands(self.proof))
        elif type(self.proof) in (PcShieldReleaseProof,PcHandSwapProof):
            hands.add(WeaponGrip(self.proof.hand.value))
        elif type(self.proof) is PcNpcShieldDropProof:
            grip=pc_actor_inventory(self.source,self.target_id).shield_hand
            if grip is not None:hands.add(grip)
        elif type(self.proof) is not PcShieldDropProof:
            old=pc_actor_inventory(self.source,self.target_id);new=pc_actor_inventory(view,self.target_id)
            if old is not None and new is not None:
                for item in new.items:
                    prior=next((row for row in old.items if row.id==item.id),None)
                    if prior is not None and (item.location,item.grip)!=(prior.location,prior.grip):
                        for grip in (prior.grip,item.grip):
                            hands.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if grip is WeaponGrip.BOTH
                                else () if grip is None else (grip,))
        object.__setattr__(self,'state',after)
        object.__setattr__(self,'used_hands',tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT) if hand in hands))

    @property
    def target_id(self):return inventory_preparation_actor(self.source,self.proof)
    @property
    def actor_id(self):return self.target_id
    @property
    def voluntary(self):
        from towr.domain.pc_shield_models import PcShieldDropProof
        from towr.domain.pc_group_retreat_models import PcRetreatCoverProof
        return type(self.proof) not in (PcShieldDropProof,PcRetreatCoverProof)
    @property
    def source_id(self):
        from towr.domain.pc_faith_combat_models import faith_combat_proof_id
        return faith_combat_proof_id(self.proof,self.source)+':equipment-body'
    @property
    def battle_id(self):return self.source.source.id
    @property
    def previous_state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
