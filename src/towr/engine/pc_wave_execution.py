"""Proof-producing phase; state and journal ownership stays in the runner."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeProof
    from towr.rules.test_resolution import TestDecisionProvider

from towr.domain.pc_blunderbuss_models import (
    PcBlunderbussEndProof,
    PcBlunderbussTargetProof,
    current_pc_blunderbuss_wave,
    next_pc_blunderbuss_target,
)
from towr.domain.pc_melee_result_models import PcMeleeState
from towr.domain.pc_npc_distraction_models import expected_pc_npc_distraction_expiry
from towr.domain.pc_warped_form_models import (
    PcWarpedFormEndProof,
    PcWarpedFormTargetProof,
    WarpedFormDecisions,
    current_warped_form,
    expected_pc_warped_form_activation,
    next_warped_form_target,
)
from towr.rules.dice import RandomSource
from towr.rules.stagger_impact_resolution import resolve_stagger_impact



def resolve_pc_wave_step(state: PcMeleeState, rng: RandomSource, decisions: TestDecisionProvider) -> PcMeleeProof | None:
    """Resolve one secondary-wave step after pending bodily consequences."""
    from towr.domain.pc_martyr_models import pc_martyr_decisions
    wave_decisions=pc_martyr_decisions(state,WarpedFormDecisions())
    blunderbuss = current_pc_blunderbuss_wave(state)
    if blunderbuss is not None:
        target = next_pc_blunderbuss_target(state)
        if target is None:
            return PcBlunderbussEndProof(blunderbuss.request.kernel_request.id)
        else:
            return PcBlunderbussTargetProof(blunderbuss.request.kernel_request.id, target, resolve_stagger_impact(target, rng, decisions=wave_decisions))
    from towr.domain.pc_cleaving_blow_models import expected_cleaving_start, current_cleaving_wave, next_cleaving_target, PcCleavingTargetProof, PcCleavingEndProof
    cleaving = expected_cleaving_start(state)
    if cleaving is not None:
        return cleaving
    cleaving = current_cleaving_wave(state)
    if cleaving is not None:
        target = next_cleaving_target(state)
        if target is None:
            return PcCleavingEndProof(cleaving.wave_id)
        else:
            return PcCleavingTargetProof(cleaving.wave_id, target, resolve_stagger_impact(target, rng, decisions=wave_decisions))
    distraction_expiry = expected_pc_npc_distraction_expiry(state)
    if distraction_expiry is not None:
        return distraction_expiry
    from towr.domain.pc_quickening_storm_models import (expected_quickening_storm_activation,
        expected_quickening_storm_cleanup, expected_quickening_storm_charge_abandonment)
    from towr.domain.pc_drunken_rampage_models import expected_drunken_rampage,expected_drunken_abandonment
    from towr.domain.pc_daemonologist_magic_models import expected_daemon_vessel_price
    activation = expected_daemon_vessel_price(state) or expected_quickening_storm_activation(state) or expected_drunken_rampage(state) or expected_pc_warped_form_activation(state)
    if activation is not None:
        return activation
    wave = current_warped_form(state)
    if wave is not None:
        target = next_warped_form_target(state)
        if target is None:
            return PcWarpedFormEndProof(wave.activation_id)
        else:
            return PcWarpedFormTargetProof(wave.activation_id, target, resolve_stagger_impact(target, rng, decisions=wave_decisions))
    return expected_quickening_storm_charge_abandonment(state) or expected_quickening_storm_cleanup(state) or expected_drunken_abandonment(state)
