"""The actual original Hazard's failure effects after a Martyr transfer.

This continues the original avoidance receipt and causer. It creates neither a
second Test nor a Character Wound completion on the protected original body.
"""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.resolution_models import HazardResolutionResult
from towr.domain.wound_interception_models import DeferredCharacterWound

if TYPE_CHECKING:
    from towr.domain.pc_martyr_models import PcMartyrWoundProof


def validate_pc_martyr_hazard_interception(state, result, target=None):
    """The actual paid bank, rather than a recorded marker, requires deferral."""
    from towr.domain.pc_martyr_models import pc_martyr_decisions

    from towr.domain.talisman_protection_models import protection_receipt
    from towr.domain.pc_talisman_protection import validate_native_protection
    receipt = protection_receipt(result)
    source = getattr(result, 'pending_character_wound', None) or getattr(result, 'deferred_character_wound', None)
    if target is None and (receipt is not None or source is not None):
        target = receipt.target_id if receipt is not None else source.source_request.target_id
    if target is not None:validate_native_protection(state,result,target)
    marker = result.deferred_character_wound
    pending = result.pending_character_wound
    source = marker.source_request if marker is not None else (
        pending.source_request if pending is not None else None)
    if source is None:
        return
    if source.wound.fixed_entry is not None:
        return
    decisions = pc_martyr_decisions(state, None)
    choose = getattr(decisions, 'defer_character_wound', None)
    required = False if choose is None else choose(request=source)
    if type(required) is not bool or required is not (marker is not None):
        raise ValueError('Hazard must retain the actual paid Martyr interception, without an injected marker')


def _original_hazard(history, obligation):
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_disposition

    matches = tuple(proof for proof in history
        if type(proof) in (PcFallingProof, PcWeaponHazardProof,PcWaterHazardProof,PcIngestionProof)
        and proof.result is not None
        and _same(proof.result.deferred_character_wound, obligation))
    if len(matches) > 1:
        raise ValueError('Martyr cannot alias the original obligation to multiple Hazards')
    return matches[0] if matches else None


def _complete_hazard_tail(original, obligation, injury):
    """Component projection; native admission authenticates this current body."""
    from towr.domain.pc_falling_models import PcFallingProof, _canonical_hazard as falling_canonical
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionCompletionProof,ingestion_disposition
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, _canonical_hazard as weapon_canonical
    from towr.rules.hazard_resolution import _apply_failure_conditions

    if type(obligation) is not DeferredCharacterWound or not _same(obligation, replace(obligation)):
        raise TypeError('Hazard tail retains its exact unrolled Martyr obligation')
    if type(original) not in (PcFallingProof, PcWeaponHazardProof,PcWaterHazardProof,PcIngestionProof):
        raise TypeError('Martyr Hazard tail requires its actual falling or weapon Hazard')
    result = original.result
    if (type(result) is not HazardResolutionResult
            or not _same(result.deferred_character_wound, obligation)
            or original.request.actor_id != obligation.target_id):
        raise ValueError('Martyr tail changed its actual original Hazard or protected target')
    canonical = falling_canonical if type(original) in (PcFallingProof,PcWaterHazardProof,PcIngestionProof) else weapon_canonical
    canonical(original.request, original.test, result)
    if type(injury) is not CharacterInjuryState or not _same(injury, replace(injury)):
        raise TypeError('Martyr Hazard tail retains the original target current Character body')
    exposure = result.deferred_failure_exposure
    if exposure is None or not _same(exposure, original.request.exposure):
        raise ValueError('Martyr Hazard tail lost its actual saved failure exposure')
    if not result.follow_ups or not _same(result.follow_ups[0], obligation):
        raise ValueError('Martyr Hazard tail must consume the actual first unrolled obligation')
    state, conditions, applications = _apply_failure_conditions(
        result.request_id, injury, exposure.failure_conditions,
        exposure.repeated_condition_replacements, exposure.rule_id, exposure.classification)
    return replace(result, state=state, failure_conditions=conditions,
        condition_applications=applications, deferred_failure_exposure=None,
        deferred_character_wound=None, follow_ups=result.follow_ups[1:],
        applied_rule_ids=tuple(dict.fromkeys((*result.applied_rule_ids,
            *(rule for application in applications for rule in application.applied_rule_ids)))))


def prepare_pc_martyr_hazard_tail(before, transfer: PcMartyrWoundProof) -> HazardResolutionResult | None:
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_martyr_models import PcMartyrWoundProof, PcMartyrReturnProof

    if type(before) is not PcMeleeState:
        raise TypeError('Martyr Hazard continuation retains its actual complete preceding frame')
    if type(transfer) is not PcMartyrWoundProof or not _same(transfer, replace(transfer)):
        raise TypeError('Martyr Hazard continuation retains its actual full transfer receipt')
    if (before.source.id != transfer.source.source.id
            or not _same(before.history[:len(transfer.source.history)], transfer.source.history)
            or not any(row is transfer for row in before.history)):
        raise ValueError('Martyr Hazard continuation changed its actual preceding transfer history')
    if any(type(row) is PcMartyrReturnProof and row.transfer_id == transfer.id for row in before.history):
        raise ValueError('Martyr Hazard continuation was already settled')
    original = _original_hazard(transfer.source.history, transfer.obligation)
    if original is None:
        return None
    return _complete_hazard_tail(original, transfer.obligation,
        pc_actor_injury(before, transfer.obligation.target_id))


def pc_martyr_hazard_return(state, original):
    """Find the existing typed settlement; never manufacture another ACK."""
    from towr.domain.pc_martyr_models import PcMartyrReturnProof, PcMartyrWoundProof

    obligation = original.result.deferred_character_wound
    if obligation is None:
        return None
    matches = []
    for row in state.history:
        if type(row) is not PcMartyrReturnProof or row.hazard_completion is None:
            continue
        transfer = next((proof for proof in row.source.history
            if type(proof) is PcMartyrWoundProof and proof.id == row.transfer_id), None)
        if transfer is None or not _same(transfer.obligation, obligation):
            continue
        if not any(proof is original for proof in transfer.source.history):
            raise ValueError('Martyr Hazard return replaced its original native causer')
        expected = prepare_pc_martyr_hazard_tail(row.source, transfer)
        if not _same(row.hazard_completion, expected):
            raise ValueError('Martyr Hazard return changed its actual completed failure effects')
        matches.append(row)
    if len(matches) > 1:
        raise ValueError('Martyr Hazard failure effects cannot settle twice')
    return matches[0] if matches else None
