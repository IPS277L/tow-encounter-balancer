"""Sunlight Blindness is a personal lighting restriction, PG1.4 VIII159."""
from dataclasses import dataclass, replace

from towr.domain.miscast_effect_models import (
    MiscastIlluminationKind, MiscastSunlightBlindnessRequest, MiscastSunlightBlindnessResult,
    MiscastSunlightBlindnessUntilDowntimeRequest,
)


@dataclass(frozen=True, slots=True)
class PcZoneIllumination:
    zone: int
    kind: MiscastIlluminationKind
    gm_confirmation_id: str

    def __post_init__(self):
        if type(self.zone) is not int or type(self.kind) is not MiscastIlluminationKind:
            raise TypeError('illumination requires an exact Zone index and light kind')
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise ValueError('illumination requires its GM confirmation')


def validate_zone_illumination(rows: tuple[PcZoneIllumination, ...], last_zone: int) -> None:
    if type(rows) is not tuple or any(type(row) is not PcZoneIllumination for row in rows):
        raise TypeError('zone illumination requires immutable typed light sources')
    for row in rows:
        replace(row)
        if not -3 <= row.zone <= last_zone:
            raise ValueError('illumination requires an actual Zone')
    if len({(row.zone, row.kind) for row in rows}) != len(rows):
        raise ValueError('each Zone may declare each light kind once')


def resolve_pc_sunlight_blindness(state, task) -> MiscastSunlightBlindnessResult:
    from towr.rules.miscast_effect_resolution import resolve_sunlight_blindness

    roll = state.magic_pending.miscast_roll
    return resolve_sunlight_blindness(MiscastSunlightBlindnessRequest(task.id, roll.effect_request, roll.state))


def pc_sunlight_blindness(state, observer: str) -> MiscastSunlightBlindnessUntilDowntimeRequest | None:
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_personal_miscast_models import personal_miscast_results

    result = next(personal_miscast_results(state,observer,PcMagicTaskKind.SUNLIGHT_BLINDNESS,
        MiscastSunlightBlindnessResult),None)
    return None if result is None else result.blindness


def scene_dark_for(state, observer: str, target_zone_id: str | None) -> bool:
    scene = state.source.battlefield
    restriction = pc_sunlight_blindness(state,observer)
    if scene is None:
        return restriction is not None
    lights = zone_illumination(state,target_zone_id)
    if restriction is not None:
        return not any(light in restriction.usable_illumination for light in lights)
    return scene.darkness and not lights


def zone_illumination(state, zone_id: str | None) -> tuple[MiscastIlluminationKind, ...]:
    scene = state.source.battlefield
    return tuple(row.kind for row in scene.illumination
        if f'{state.source.facts.zone_id}:zone:{row.zone}' == zone_id)
