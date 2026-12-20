"""Book sensory impressions with their actual targets and calendar."""
from dataclasses import dataclass

from towr.domain.miscast_effect_models import (
    MiscastNauseatingWaveRequest, MiscastNauseatingWaveResult,
    MiscastSenseOfLossRequest, MiscastSenseOfLossResult,
    MiscastShadowChitteringRequest, MiscastShadowChitteringResult,
    MiscastShadowChitteringUntilMannsliebFullRequest,
)


@dataclass(frozen=True, slots=True)
class PcShadowChittering:
    observation: MiscastShadowChitteringResult
    round_number: int


def build_sensory_miscast(state, task) -> MiscastSenseOfLossResult | MiscastNauseatingWaveResult | PcShadowChittering:
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.rules.miscast_effect_resolution import (
        resolve_nauseating_wave, resolve_sense_of_loss, resolve_shadow_chittering,
    )

    roll = state.magic_pending.miscast_roll
    if task.kind is PcMagicTaskKind.SENSE_OF_LOSS:
        return resolve_sense_of_loss(MiscastSenseOfLossRequest(
            task.id,roll.effect_request,roll.state,task.affected_ids))
    if task.kind is PcMagicTaskKind.NAUSEATING_WAVE:
        return resolve_nauseating_wave(MiscastNauseatingWaveRequest(
            task.id,roll.effect_request,roll.state,task.affected_ids))
    if task.kind is not PcMagicTaskKind.SHADOW_CHITTERING:
        raise ValueError('unknown sensory Miscast task')
    result = resolve_shadow_chittering(MiscastShadowChitteringRequest(task.id,roll.effect_request,roll.state))
    return PcShadowChittering(result,state.round_state.round_number)


def active_shadow_chittering(state, actor: str) -> MiscastShadowChitteringUntilMannsliebFullRequest | None:
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment, moon_boundary_reached
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_personal_miscast_models import personal_miscast_results

    latest = next(personal_miscast_results(state,actor,PcMagicTaskKind.SHADOW_CHITTERING,PcShadowChittering),None)
    if latest is None or moon_boundary_reached(state,latest.round_number,EnvironmentMoment.MANNSLIEB_FULL):
        return None
    return latest.observation.chittering
