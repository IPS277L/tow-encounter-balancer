"""Source-bound battle Surgery risks for Stay Morr's Hand, PG122/145.

This receipt retains the actual paid action and the scene's explicit GM risk
weights. It neither rolls again nor admits Faith into the native battle owner.
Successful Surgery and subsequent recovery are separate existing mechanisms.
"""
from dataclasses import dataclass, replace

from towr.domain.combat_surgeon_surgery_models import CombatSurgeonBattleSurgeryActionResult
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.surgery_failure_resolution_models import (
    SurgeryFailureOutcome, SurgeryFailureResolutionRequest, SurgeryFailureResolutionResult,
)


@dataclass(frozen=True, slots=True)
class MorrSurgeryRisk:
    result: SurgeryFailureResolutionResult

    def __post_init__(self):
        if type(self.result) is not SurgeryFailureResolutionResult:
            raise TypeError('Morr Surgery requires its full canonical risk resolution')
        request = self.result.source_request
        if type(request) is not SurgeryFailureResolutionRequest:
            raise TypeError('Morr Surgery requires its exact risk request')
        if type(request.surgery) is not CombatSurgeonBattleSurgeryActionResult:
            raise TypeError('Morr battle Surgery requires its actual paid battle action')
        surgery = request.surgery
        replace(surgery.source_request)
        replace(surgery.exacting.source_request)
        replace(surgery.exacting)
        replace(surgery.slot)
        replace(surgery.slot.execution)
        if replace(surgery) != surgery:
            raise ValueError('Morr Surgery changed its actual paid surgical action')
        # Canonical request validation binds the complete final Dexterity Test,
        # failure risk, living patient, GM policy and consumed-risk prefix.
        replace(request)
        if replace(self.result) != self.result:
            raise ValueError('Morr Surgery changed its actual risk resolution')
        if type(self.previous_state) is not CharacterInjuryState or self.previous_state.dead:
            raise ValueError('Morr Surgery cannot resurrect an already dead patient')
        if type(self.state) is not CharacterInjuryState:
            raise TypeError('Morr Surgery retains its real Character injury state')
        replace(self.previous_state); replace(self.state)

    @property
    def surgery(self): return self.result.source_request.surgery
    @property
    def battle_id(self): return self.surgery.source_request.battle_id
    @property
    def target_id(self): return self.surgery.source_request.target_id
    @property
    def previous_state(self): return self.surgery.source_request.injury_state
    @property
    def state(self): return self.result.state
    @property
    def source_id(self): return self.result.source_request.id
    @property
    def cause_key(self): return ('surgery-risk', self.surgery.failure_risk.id)
    @property
    def fatal(self): return self.result.outcome is SurgeryFailureOutcome.DEATH
    @property
    def disfigurement(self): return self.result.disfigurement
