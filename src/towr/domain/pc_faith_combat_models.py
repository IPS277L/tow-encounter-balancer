"""Bind concrete ordinary combat evidence to its actual Faith before frame.

The original K1 proofs remain in native history, so existing consumers keep
their real sources. This separate bank proves the preceding frame without
inventing an after frame or stripping Faith from the actor description.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import (
        PcMeleeState,PcAttackProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof,
    )
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult


def faith_combat_proof_types():
    from towr.domain.pc_melee_result_models import (
        PcAttackProof,PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof,
    )
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    return (CombatTurnStartResult,CombatActionSlotResult,PcAttackProof,
        PcWoundCompletionProof,PcRecoverProof,PcTurnEndProof,CombatRoundAdvanceResult,
        PcIncapacitatedTurnEndProof,PcProfileWoundProof)


@dataclass(frozen=True,slots=True)
class PcFaithCombatProof:
    source:PcMeleeState
    proof:CombatTurnStartResult|CombatActionSlotResult|CombatRoundAdvanceResult|PcAttackProof|PcWoundCompletionProof|PcRecoverProof|PcTurnEndProof|PcIncapacitatedTurnEndProof|PcProfileWoundProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.proof) not in faith_combat_proof_types():
            raise TypeError('Faith combat retains its exact preceding frame and connected concrete proof')
        if not self.source.morr_protections:
            raise ValueError('bounded Faith combat requires an actual paid Morr protection prefix')

    @property
    def after_step_count(self):return len(self.source.history)


def faith_combat_proof_id(proof,source=None):
    from towr.domain.pc_melee_result_models import PcAttackProof,PcWoundCompletionProof,PcProfileWoundProof
    from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult
    if type(proof) in (CombatTurnStartResult,CombatActionSlotResult,CombatRoundAdvanceResult):return proof.request_id
    if type(proof) is PcAttackProof:return proof.request.id
    if type(proof) is PcWoundCompletionProof:return proof.completion.request_id
    if type(proof) is PcProfileWoundProof:
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        if source is None:raise ValueError('profile acknowledgement requires its actual Attack before-source')
        return latest_pc_kernel_attack(source).request.id+':profile-wound-ack'
    return proof.result.request_id
