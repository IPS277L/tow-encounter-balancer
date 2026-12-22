"""Actual post-Hazard Conditions without erasing protected mortal causes."""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_falling_models import PcFallingProof,PcFallingAcknowledgementProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,project_pc_ingestion
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
    from towr.domain.faith_morr_death_models import MorrMortalityLedger


@dataclass(frozen=True,slots=True)
class MorrFallingConditions:
    source:PcMeleeState
    proof:PcFallingProof|PcFallingAcknowledgementProof|PcWaterHazardProof|PcWaterHazardCompletionProof|PcIngestionProof|PcIngestionCompletionProof|PcWeaponHazardProof|PcWeaponHazardCompletionProof
    ledger:MorrMortalityLedger
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_falling_models import (PcFallingProof,PcFallingAcknowledgementProof,
            project_pc_falling_step,falling_acknowledgement_source)
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof,project_pc_water_hazard
        from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,project_pc_ingestion
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof,project_weapon_area_step
        from towr.domain.pc_monster_breath_models import SOPORIFIC_BREATH_RULE_ID
        from towr.domain.faith_morr_death_models import MorrMortalityLedger
        from towr.rules.hazard_resolution import _apply_failure_conditions
        if (type(self.source) is not PcMeleeState or type(self.proof) not in
                (PcFallingProof,PcFallingAcknowledgementProof,PcWaterHazardProof,PcWaterHazardCompletionProof,PcIngestionProof,PcIngestionCompletionProof,
                 PcWeaponHazardProof,PcWeaponHazardCompletionProof) or type(self.ledger) is not MorrMortalityLedger):
            raise TypeError('Morr falling receipt retains its exact native source, real Hazard and actual prior ledger')
        original=next((row for row in self.source.morr_protections if row.target_id==self.target_id),None)
        if (original is None or self.ledger.battle_id!=self.source.source.id
                or not _same(self.ledger.initial_state,original.initial_state)
                or not _same(self.ledger.prayer,original.prayer)
                or not _same(self.ledger.entries[:len(original.entries)],original.entries)):
            raise ValueError('Morr falling Conditions changed the actual existing protection prefix')
        if type(self.proof) in (PcIngestionProof,PcIngestionCompletionProof):
            project_pc_ingestion(self.source,self.proof)
        elif type(self.proof) in (PcWaterHazardProof,PcWaterHazardCompletionProof):
            project_pc_water_hazard(self.source,self.proof)
        elif type(self.proof) in (PcWeaponHazardProof,PcWeaponHazardCompletionProof):
            if SOPORIFIC_BREATH_RULE_ID not in self.proof.result.applied_rule_ids:
                raise ValueError('Morr weapon Hazard Conditions require actual Soporific Breath')
            project_weapon_area_step(self.source,self.proof)
        else:project_pc_falling_step(self.source,self.proof)
        if type(self.proof) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof,PcWeaponHazardProof):
            request=self.proof.request;result=self.proof.result
            if result is None or result.pending_character_wound is not None:
                raise ValueError('deferred falling Conditions must wait for the real Character Wound completion')
            exposure=request.exposure;identifier=request.id
        else:
            if type(self.proof) in (PcWaterHazardCompletionProof,PcIngestionCompletionProof,PcWeaponHazardCompletionProof):
                previous=next(row for row in self.source.history if type(row) in (PcWaterHazardProof,PcIngestionProof,PcWeaponHazardProof)
                    and row.request.id==self.proof.source_id)
            else:previous,_=falling_acknowledgement_source(self.source)
            exposure=previous.request.exposure;identifier=previous.request.id;result=self.proof.result
        before=self.ledger.state
        if result.avoided:
            if result.condition_applications:raise ValueError('an avoided Hazard cannot invent failure Conditions')
            after=before
        else:
            after,conditions,applications=_apply_failure_conditions(identifier,before,
                exposure.failure_conditions,exposure.repeated_condition_replacements,
                exposure.rule_id,exposure.classification)
            if (not _same(conditions,result.failure_conditions)
                    or not _same(applications,result.condition_applications)):
                raise ValueError('Morr falling Conditions changed their actual accepted Hazard applications')
            from towr.domain.hazard_condition_phase_models import HazardConditionPhase
            phase=HazardConditionPhase(result)
            if phase.deferred_conditions:
                after=replace(after,conditions=phase.state.conditions)
            from towr.domain.pc_actor_models import pc_companion
            if pc_companion(self.source,self.target_id) is not None:
                from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
                after=companion_wound_band_injury(companion_profile(self.source,self.target_id),after)
            elif result.profile_wound is not None:
                from towr.domain.pc_npc_wound_models import actor_brute_profile_bands
                after=actor_brute_profile_bands(self.source,self.target_id,after,result.profile_wound.state_change)
        object.__setattr__(self,'previous_state',before);object.__setattr__(self,'state',after)

    @property
    def target_id(self):
        from towr.domain.pc_falling_models import PcFallingProof,falling_acknowledgement_source
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof,PcWaterHazardCompletionProof
        from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,project_pc_ingestion
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,PcWeaponHazardCompletionProof
        if type(self.proof) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof,PcWeaponHazardProof):return self.proof.request.actor_id
        if type(self.proof) in (PcWaterHazardCompletionProof,PcIngestionCompletionProof,PcWeaponHazardCompletionProof):
            return next(row.request.actor_id for row in self.source.history if type(row) in (PcWaterHazardProof,PcIngestionProof,PcWeaponHazardProof)
                and row.request.id==self.proof.source_id)
        source=falling_acknowledgement_source(self.source)
        if source is None:raise ValueError('Morr falling acknowledgement has no actual completed Wound')
        return source[0].actor_id

    @property
    def source_id(self):
        from towr.domain.pc_falling_models import PcFallingProof
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,project_pc_ingestion
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        identifier=self.proof.request.id if type(self.proof) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof,PcWeaponHazardProof) else self.proof.source_id+':ack'
        return identifier+':morr-conditions'

    @property
    def battle_id(self):return self.source.source.id
