"""Confirmed provisions and weather effects of PG1.4 VIII159."""
from dataclasses import dataclass, replace

from towr.domain.miscast_effect_models import (
    MiscastFoodState, MiscastFoodSpoiledRequest, MiscastFoodSpoiledResult,
    MiscastUnnaturalWeatherRequest, MiscastUnnaturalWeatherResult,
)


@dataclass(frozen=True, slots=True)
class PcFoodStock:
    id: str
    state: MiscastFoodState
    gm_confirmation_id: str
    zone: int | None = None
    carrier_id: str | None = None

    def __post_init__(self):
        if type(self.state) is not MiscastFoodState:
            raise TypeError('food stock requires its exact fresh or preserved state')
        if (self.zone is None) == (self.carrier_id is None) or self.zone is not None and type(self.zone) is not int:
            raise ValueError('food stock requires one actual ground Zone or carrier')
        identifiers = (self.id,self.gm_confirmation_id)
        if self.carrier_id is not None:
            identifiers = (*identifiers,self.carrier_id)
        for value in identifiers:
            if type(value) is not str or not value.strip():
                raise ValueError('food stock requires confirmed source identifiers')


@dataclass(frozen=True, slots=True)
class PcUnnaturalWeather:
    caster_id: str
    description: str
    gm_confirmation_id: str
    zones: tuple[int, ...]
    duration_rounds: int
    hazard_ids: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.hazard_ids) is not tuple:
            raise TypeError('Unnatural Weather requires immutable hazard IDs')
        if any(type(value) is not str or not value.strip() for value in (
                self.caster_id,self.description,self.gm_confirmation_id,*self.hazard_ids)):
            raise ValueError('Unnatural Weather requires a caster, phenomenon and confirmed facts')
        if type(self.zones) is not tuple or not self.zones or any(type(zone) is not int for zone in self.zones):
            raise TypeError('Unnatural Weather requires actual ground Zone indices')
        if len(set(self.zones)) != len(self.zones) or len(set(self.hazard_ids)) != len(self.hazard_ids):
            raise ValueError('Unnatural Weather requires distinct Zones and Hazards')
        if type(self.duration_rounds) is not int or self.duration_rounds < 1:
            raise ValueError('Unnatural Weather requires a positive declared round duration')


@dataclass(frozen=True, slots=True)
class PcFoodSpoilage:
    result: MiscastFoodSpoiledResult
    origin_zone_id: str | None
    spoiled: tuple[PcFoodStock, ...]


@dataclass(frozen=True, slots=True)
class PcWeatherChange:
    result: MiscastUnnaturalWeatherResult
    origin_zone_id: str | None
    declaration: PcUnnaturalWeather | None
    release_round: int


def validate_miscast_environment(scene, maximum_zone: int) -> None:
    for rows, kind in ((scene.food_stocks,PcFoodStock),(scene.unnatural_weather,PcUnnaturalWeather)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('Miscast environment requires immutable typed declarations')
        for row in rows:
            replace(row)
    if len({row.id for row in scene.food_stocks}) != len(scene.food_stocks):
        raise ValueError('each physical food stock may appear once')
    if len({row.caster_id for row in scene.unnatural_weather}) != len(scene.unnatural_weather):
        raise ValueError('declare at most one Unnatural Weather effect per caster')
    if any(row.zone is not None and not -3 <= row.zone <= maximum_zone for row in scene.food_stocks):
        raise ValueError('food stock requires an existing ground Zone')
    hazards = {row.id:row for row in scene.weather_hazards}
    for row in scene.unnatural_weather:
        if any(not -3 <= index <= maximum_zone for index in row.zones):
            raise ValueError('Unnatural Weather requires existing ground Zones')
        if any(hazard_id not in hazards or hazards[hazard_id].zone not in row.zones for hazard_id in row.hazard_ids):
            raise ValueError('Unnatural Weather may link only declared weather Hazards in its affected Zones')


def validate_miscast_environment_actors(scene, actor_ids) -> None:
    if scene is None or not (scene.food_stocks or scene.unnatural_weather):
        return
    known = set(actor_ids)
    if (any(row.carrier_id is not None and row.carrier_id not in known for row in scene.food_stocks)
            or any(row.caster_id not in known for row in scene.unnatural_weather)):
        raise ValueError('Miscast environment requires carriers and casters present in every admitted scene')


def _origin_zone_id(state, task):
    if state.battlefield is None:
        return None
    if task.bilocation_target is None:
        placement = task.target_id
    else:
        from towr.domain.pc_bilocation_combat import bilocation_body_targets
        placement = next(actor for actor,body in bilocation_body_targets(state,task.target_id).items()
            if body == task.bilocation_target)
    return state.battlefield.spatial.placement_for(placement).zone_id


def spoiled_food_ids(state) -> frozenset[str]:
    from towr.domain.pc_magic_models import PcMagicEffectProof

    return frozenset(stock.id for proof in state.history if type(proof) is PcMagicEffectProof
        and type(proof.result) is PcFoodSpoilage for stock in proof.result.spoiled)


def build_food_spoilage(state, task) -> PcFoodSpoilage:
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_miscast_object_models import transfigured_object_ids
    from towr.rules.miscast_effect_resolution import resolve_food_spoiled

    roll = state.magic_pending.miscast_roll
    result = resolve_food_spoiled(MiscastFoodSpoiledRequest(task.id,roll.effect_request,roll.state))
    origin = _origin_zone_id(state,task)
    if origin is None or not state.source.battlefield.food_stocks:
        return PcFoodSpoilage(result,origin,())
    unavailable = spoiled_food_ids(state) | transfigured_object_ids(state)
    spatial = state.battlefield.spatial
    exited = set(state.exited_npc_ids)
    places = {row.entity_id:row.zone_id for row in spatial.placements if row.entity_id not in exited}
    spoiled = []
    for stock in state.source.battlefield.food_stocks:
        if stock.id in unavailable or stock.state not in result.food_spoilage.spoiled_food_states:
            continue
        zone = places.get(stock.carrier_id) if stock.zone is None else ground_zone_id(state,stock.zone)
        if zone is not None and _zone_distance(spatial.graph,origin,zone) <= 2:
            spoiled.append(stock)
    return PcFoodSpoilage(result,origin,tuple(spoiled))


def build_weather_change(state, task) -> PcWeatherChange:
    from towr.rules.miscast_effect_resolution import resolve_unnatural_weather

    roll = state.magic_pending.miscast_roll
    result = resolve_unnatural_weather(MiscastUnnaturalWeatherRequest(task.id,roll.effect_request,roll.state))
    scene = state.source.battlefield
    declaration = next((row for row in scene.unnatural_weather if row.caster_id == task.target_id),None) if scene else None
    return PcWeatherChange(result,_origin_zone_id(state,task),declaration,state.round_state.round_number)


def weather_hazard_start_indices(state) -> dict[str, int | None]:
    """Conditional hazards retain the first activation in their current interval."""
    scene = state.source.battlefield
    if not scene.unnatural_weather:
        return {}
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof

    linked = {hazard for row in scene.unnatural_weather for hazard in row.hazard_ids}
    if not linked:
        return {}
    intervals: dict[str, tuple[int, int]] = {}
    current_round = state.round_state.round_number
    for index, proof in enumerate(state.history):
        if type(proof) is PcOngoingBattleEndProof and proof.weather_task_ids:
            intervals.clear()
        elif type(proof) is PcMagicEffectProof and type(proof.result) is PcWeatherChange:
            weather = proof.result
            row = weather.declaration
            if row is None:
                continue
            end_round = weather.release_round + row.duration_rounds
            for hazard in row.hazard_ids:
                start_index, previous_end = intervals.get(hazard, (index, weather.release_round))
                if weather.release_round < previous_end:
                    intervals[hazard] = (start_index, max(end_round, previous_end))
                else:
                    intervals[hazard] = (index, end_round)
    return {hazard: intervals[hazard][0] if hazard in intervals and current_round < intervals[hazard][1] else None
        for hazard in linked}


def active_weather_task_ids(state) -> tuple[str, ...]:
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind

    active = {note.id for note in state.magic_notes if note.kind is PcMagicTaskKind.UNNATURAL_WEATHER}
    if not active:
        return ()
    current_round = state.round_state.round_number
    return tuple(proof.task.id for proof in state.history if type(proof) is PcMagicEffectProof
        and proof.task.id in active and type(proof.result) is PcWeatherChange
        and proof.result.declaration is not None
        and current_round < proof.result.release_round + proof.result.declaration.duration_rounds)
