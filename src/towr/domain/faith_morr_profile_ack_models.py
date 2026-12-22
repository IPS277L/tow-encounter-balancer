"""Actual book-profile Wound acknowledgement, without another Wound or roll.

The ordinary profile owner retains its source-specific W1/W2 aftermath and
the actual Brewguard attacker/focus. This receipt only updates that same
body's Conditions; the native owner retains clock/distraction-bank changes.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import ProfileInjuryState
from towr.domain.pc_npc_distraction_models import PcNpcDistractionSource,PcNpcCleavingDistractionSource,PcNpcWaveDistractionSource
from towr.domain.wound_expiry_models import _exact,_readmit_children

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState,PcProfileWoundProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussProfileProof


@dataclass(frozen=True,slots=True)
class MorrProfileAcknowledgement:
    source:PcMeleeState
    proof:PcProfileWoundProof|PcCleavingProfileProof|PcWarpedFormProfileProof|PcBlunderbussProfileProof
    target_id:str=field(init=False)
    previous_state:ProfileInjuryState=field(init=False)
    state:ProfileInjuryState=field(init=False)
    source_id:str=field(init=False)
    distraction_source:PcNpcDistractionSource|PcNpcCleavingDistractionSource|PcNpcWaveDistractionSource|None=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,PcProfileWoundProof,validate_pc_melee_state_source
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain._pc_melee_projection import _project_pc_step_updates
        from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
        from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof,current_warped_form
        from towr.domain.pc_blunderbuss_models import PcBlunderbussProfileProof,current_pc_blunderbuss_wave
        if type(self.source) is not PcMeleeState or type(self.proof) not in (
                PcProfileWoundProof,PcCleavingProfileProof,PcWarpedFormProfileProof,PcBlunderbussProfileProof):
            raise TypeError('Morr profile acknowledgement requires its actual complete before-frame and typed proof')
        validate_pc_melee_state_source(self.source)
        _readmit_children(self.proof)
        wave=None
        if type(self.proof) is PcProfileWoundProof:
            attack=latest_pc_kernel_attack(self.source)
            target=attack.request.target_id
            owner,identifier=attack.request.actor_id,attack.request.id
        elif type(self.proof) is PcCleavingProfileProof:
            wave,_=cleaving_wave_receipt(self.source.history,self.proof)
            target=self.proof.target_id
            owner,identifier=wave.trigger.actor_id,wave.wave_id
        elif type(self.proof) is PcWarpedFormProfileProof:
            wave=current_warped_form(self.source)
            if wave is None:raise ValueError('Warped acknowledgement lost its actual open activation')
            target=self.proof.target_id
            owner,identifier=wave.actor_id,wave.activation_id
        else:
            wave=current_pc_blunderbuss_wave(self.source)
            if wave is None:raise ValueError('nearby acknowledgement lost its actual open shot')
            target=self.proof.target_id
            owner,identifier=wave.request.actor_id,wave.request.kernel_request.id
        previous=pc_actor_injury(self.source,target)
        if type(previous) is not ProfileInjuryState:
            raise TypeError('Morr profile acknowledgement cannot borrow Character anatomy')
        updates=_project_pc_step_updates(self.source,self.proof)
        after=pc_actor_injury(MorrPhysicalView(self.source,updates),target)
        if type(after) is not ProfileInjuryState or replace(after,conditions=previous.conditions)!=previous:
            raise ValueError('Morr profile acknowledgement cannot reset HP, defeat or its actual cause')
        _exact(replace(after,conditions=previous.conditions),previous)
        new=tuple(row for row in updates.get('npc_distractions',self.source.npc_distractions)
            if row not in self.source.npc_distractions)
        source_type=(PcNpcDistractionSource if wave is None else PcNpcCleavingDistractionSource
            if type(self.proof) is PcCleavingProfileProof else PcNpcWaveDistractionSource
            if type(self.proof) is PcWarpedFormProfileProof else PcNpcDistractionSource)
        if (len(new)>1 or any(type(row) is not source_type or row.actor_id!=target
                or (row.attack_id if type(row) is PcNpcDistractionSource else row.wave_id)!=identifier or row.focus_actor_id!=owner for row in new)):
            raise ValueError('Morr profile acknowledgement changed its actual attacker-focused distraction')
        object.__setattr__(self,'target_id',target)
        object.__setattr__(self,'previous_state',previous)
        object.__setattr__(self,'state',after)
        object.__setattr__(self,'source_id',identifier+':morr-profile-ack'+(':'+target if wave is not None else ''))
        object.__setattr__(self,'distraction_source',new[0] if new else None)

    @property
    def preceding_protection(self):
        return next((row for row in self.source.morr_protections if row.target_id==self.target_id),None)
