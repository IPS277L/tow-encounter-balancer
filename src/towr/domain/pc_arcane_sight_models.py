"""Personal Arcane Sight and confirmed full moon, PG1.4 VIII159."""
from dataclasses import dataclass, replace

from towr.domain.miscast_effect_models import (
    MiscastArcaneSightRequest, MiscastArcaneSightResult, MiscastArcaneSightTestContext,
    MiscastArcaneSightUntilMorrsliebFullRequest,
)
from towr.domain.test_models import QualityModifier, TestQuality, TestRequest


@dataclass(frozen=True, slots=True)
class PcArcaneSight:
    observation: MiscastArcaneSightResult
    round_number: int


def resolve_pc_arcane_sight(state, task) -> PcArcaneSight:
    from towr.rules.miscast_effect_resolution import resolve_arcane_sight

    roll = state.magic_pending.miscast_roll
    result = resolve_arcane_sight(MiscastArcaneSightRequest(task.id,roll.effect_request,roll.state))
    return PcArcaneSight(result,state.round_state.round_number)


def pc_arcane_sight(state, actor: str) -> MiscastArcaneSightUntilMorrsliebFullRequest | None:
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_personal_miscast_models import personal_miscast_results

    latest = next(personal_miscast_results(state,actor,PcMagicTaskKind.ARCANE_SIGHT,PcArcaneSight),None)
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment, moon_boundary_reached
    if latest is None or moon_boundary_reached(state,latest.round_number,EnvironmentMoment.MORRSLIEB_FULL):
        return None
    return latest.observation.arcane_sight


def pc_arcane_sight_test(state, actor: str, test: TestRequest,
        context: MiscastArcaneSightTestContext, *, drained: bool = False) -> TestRequest:
    if drained and context is MiscastArcaneSightTestContext.DETECT_MAGICAL_PHENOMENA:
        return test
    effect = pc_arcane_sight(state,actor)
    if effect is None:
        return test
    from towr.rules.miscast_effect_resolution import arcane_sight_quality_modifier

    modifier = arcane_sight_quality_modifier(effect,context)
    return replace(test,quality_modifiers=(*test.quality_modifiers,modifier))


def arcane_sight_ranged_test(state, actor: str, test: TestRequest) -> TestRequest:
    """Apply the personal ranged obstruction in an incoming-attack forecast."""
    sight = pc_arcane_sight(state,actor)
    if sight is None:
        return test
    modifier = QualityModifier(sight.rule_id,TestQuality.GRIM)
    return replace(test,quality_modifiers=(*test.quality_modifiers,modifier))
