"""Declared environment and calendar for the three PG1.4 VIII165 zone spells."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition


WEATHER_HAZARD_RULE_ID = 'RULE-COMBAT-013:weather-hazard'
WATER_NEED_RULE_ID = 'RULE-SPELL-003:water-need'


class EnvironmentMoment(str, Enum):
    DAWN = 'dawn'
    SUNRISE = 'sunrise'
    SUNSET = 'sunset'
    RAINFALL = 'rainfall'
    MANNSLIEB_RISE = 'mannslieb_rise'
    MANNSLIEB_FULL = 'mannslieb_full'
    MORRSLIEB_VISIBLE = 'morrslieb_visible'
    MORRSLIEB_HIDDEN = 'morrslieb_hidden'
    MORRSLIEB_FULL = 'morrslieb_full'


class ComfortMode(str, Enum):
    WARM = 'warm'
    COLD = 'cold'


class WeatherKind(str, Enum):
    COLD = 'cold'
    HEAT = 'heat'
    WIND = 'wind'
    RAIN = 'rain'
    SNOW = 'snow'


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('environment fact requires its actual identity and GM confirmation')


def _zone(value):
    if type(value) is not int:
        raise TypeError('environment fact requires an exact Zone index')


def _round(value):
    if type(value) is not int or value < 1:
        raise ValueError('environment event requires a real positive round')


def _hazard(value, *, entry_allowed=True):
    if type(value) is not PettyHazard or not value.triggers or PettyHazardTrigger.APPEARANCE in value.triggers:
        raise ValueError('environmental Hazard requires an explicit entry or end-of-turn exposure')
    if not entry_allowed and value.triggers != (PettyHazardTrigger.TURN_END,):
        raise ValueError('water demand is assessed at the end of the subject’s turn')
    replace(value)


@dataclass(frozen=True, slots=True)
class PcEnvironmentBoundary:
    id: str
    gm_confirmation_id: str
    round_number: int
    moment: EnvironmentMoment
    area_id: str | None = None

    def __post_init__(self):
        _identifier(self.id)
        _identifier(self.gm_confirmation_id)
        _round(self.round_number)
        if type(self.moment) is not EnvironmentMoment:
            raise TypeError('environment boundary requires its exact kind')
        if self.moment is EnvironmentMoment.RAINFALL:
            _identifier(self.area_id)
        elif self.area_id is not None:
            raise ValueError('only rainfall names a local spring area')


@dataclass(frozen=True, slots=True)
class PcEnvironmentZone:
    zone: int
    gm_confirmation_id: str
    comfort: ComfortMode | None = None
    eye_of_the_storm: bool = False

    def __post_init__(self):
        _zone(self.zone)
        _identifier(self.gm_confirmation_id)
        if self.comfort is not None and type(self.comfort) is not ComfortMode:
            raise TypeError('Comfort requires the actual selected warm or cold mode')
        if type(self.eye_of_the_storm) is not bool or not (self.eye_of_the_storm or self.comfort):
            raise ValueError('environment Zone must permit an actual spell effect')


@dataclass(frozen=True, slots=True)
class PcWeatherHazard:
    id: str
    zone: int
    kind: WeatherKind
    gm_confirmation_id: str
    hazard: PettyHazard
    comfort_cold_only: bool = False

    def __post_init__(self):
        _identifier(self.id)
        _identifier(self.gm_confirmation_id)
        _zone(self.zone)
        _hazard(self.hazard)
        if type(self.kind) is not WeatherKind or type(self.comfort_cold_only) is not bool:
            raise TypeError('weather Hazard requires its exact typed cause')
        if self.comfort_cold_only and self.kind is not WeatherKind.COLD:
            raise ValueError('only a declared cold Hazard can depend on Comfort’s cold mode')


@dataclass(frozen=True, slots=True)
class PcSpringSite:
    area_id: str
    zone: int
    gm_confirmation_id: str
    downhill_zones: tuple[int, ...] = ()
    awaiting_rain: bool = False

    def __post_init__(self):
        _identifier(self.area_id)
        _identifier(self.gm_confirmation_id)
        _zone(self.zone)
        if type(self.awaiting_rain) is not bool or type(self.downhill_zones) is not tuple:
            raise TypeError('spring requires an explicit immutable downhill route and rain lock')
        for zone in self.downhill_zones:
            _zone(zone)
        route = (self.zone,*self.downhill_zones)
        if len(set(route)) != len(route) or any(abs(a-b) != 1 for a,b in zip(route,route[1:])):
            raise ValueError('spring runoff requires distinct connected downhill Zones in order')


@dataclass(frozen=True, slots=True)
class PcWaterNeed:
    id: str
    zone: int
    gm_confirmation_id: str
    minimum_potency: int
    round_number: int
    hazard: PettyHazard | None = None

    def __post_init__(self):
        _identifier(self.id)
        _identifier(self.gm_confirmation_id)
        _zone(self.zone)
        _round(self.round_number)
        if type(self.minimum_potency) is not int or self.minimum_potency < 1:
            raise ValueError('water need requires an approved positive Potency threshold')
        if self.hazard is not None:
            _hazard(self.hazard,entry_allowed=False)


def validate_elemental_weather(scene, maximum_zone):
    groups = ((scene.environment_zones,PcEnvironmentZone),(scene.environment_boundaries,PcEnvironmentBoundary),
        (scene.weather_hazards,PcWeatherHazard),(scene.spring_sites,PcSpringSite),(scene.water_needs,PcWaterNeed))
    for rows, kind in groups:
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('environment requires immutable typed scene facts')
        for row in rows:
            replace(row)
    for rows in (scene.environment_zones,scene.weather_hazards,scene.spring_sites,scene.water_needs):
        if any(not -3 <= zone <= maximum_zone for row in rows
                for zone in (row.zone,*getattr(row,'downhill_zones',()))):
            raise ValueError('environment fact references an absent Zone')
    for rows, attribute in ((scene.environment_zones,'zone'),(scene.spring_sites,'zone'),
            (scene.weather_hazards,'id'),(scene.water_needs,'id'),(scene.environment_boundaries,'id')):
        if len({getattr(row,attribute) for row in rows}) != len(rows):
            raise ValueError('environment facts repeat an identity')
    keys = [(row.round_number,row.moment,row.area_id) for row in scene.environment_boundaries]
    if len(set(keys)) != len(keys):
        raise ValueError('environment boundary cannot repeat a moment in the same round and area')
    areas = {row.area_id:row.awaiting_rain for row in scene.spring_sites}
    if any(areas[row.area_id] != row.awaiting_rain for row in scene.spring_sites):
        raise ValueError('spring sites in the same area share the same initial rain lock')
    if any(row.area_id is not None and row.area_id not in areas for row in scene.environment_boundaries):
        raise ValueError('rainfall must refer to an actual declared spring area')
    modes = {row.zone:row.comfort for row in scene.environment_zones}
    if any(row.comfort_cold_only and modes.get(row.zone) is not ComfortMode.COLD for row in scene.weather_hazards):
        raise ValueError('comfort-only cold Hazard needs its actual cold-mode Zone')


def active_environment_scene(scene):
    return scene is not None and bool(scene.environment_zones or scene.spring_sites
        or scene.weather_hazards or scene.water_needs)


def moon_boundary_reached(state, effect_round: int, moment: EnvironmentMoment) -> bool:
    scene = state.source.battlefield
    return scene is not None and any(row.moment is moment
        and effect_round < row.round_number <= state.round_state.round_number
        for row in scene.environment_boundaries)


def environment_expired(state, spell, creation_round):
    moments = {
        PcSpellId.COMFORT: (EnvironmentMoment.SUNRISE,EnvironmentMoment.SUNSET),
        PcSpellId.CREATE_SPRING: (EnvironmentMoment.DAWN,),
        PcSpellId.EYE_OF_THE_STORM: (EnvironmentMoment.SUNRISE,),
    }[spell]
    return any(creation_round < row.round_number <= state.round_state.round_number and row.moment in moments
        for row in state.source.battlefield.environment_boundaries)


def validate_initial_environment_zones(source, spell, zones) -> None:
    scene = source.battlefield
    valid = set()
    if scene is not None:
        if spell is PcSpellId.CREATE_SPRING:
            indices = (site.zone for site in scene.spring_sites)
        else:
            indices = (row.zone for row in scene.environment_zones if
                (row.comfort is not None if spell is PcSpellId.COMFORT else row.eye_of_the_storm))
        valid = {f'{source.facts.zone_id}:zone:{index}' for index in indices}
    if not set(zones) <= valid:
        raise ValueError(f'initial {spell.value} requires its actual declared ground Zones or spring site')


def environment_effect_groups(state, spell):
    """Keep target Zones grouped by actual spell instance (including before battle)."""
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects, pc_cast_spell_lifetimes
    if not active_environment_scene(state.source.battlefield):
        return ()
    definition = pc_spell_definition(spell)
    initial = tuple(effects for row in state.source.ongoing_spells
        if row.instance.preflight.definition == definition
        and (effects := active_initial_spell_effects(state,row)))
    if not any(cast.spell_id is spell for cast in completed_casting_proofs(state.history)):
        return initial
    return (*initial, *(row.active_effects for row in pc_cast_spell_lifetimes(state)
        if row.active and row.instance.preflight.definition == definition))


def comfort_mode(state, zone):
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    if not any(effect.target_id == zone for effects in environment_effect_groups(state,PcSpellId.COMFORT)
            for effect in effects):
        return None
    return next(row.comfort for row in state.source.battlefield.environment_zones if ground_zone_id(state,row.zone)==zone)


def storm_cover(state, origin, destination):
    if origin == destination:
        return False
    for effects in environment_effect_groups(state,PcSpellId.EYE_OF_THE_STORM):
        zones = {effect.target_id for effect in effects}
        if destination in zones and origin not in zones:
            return True
    return False


def weather_suppressed(state, fact):
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    zone = ground_zone_id(state,fact.zone)
    if fact.comfort_cold_only:
        return comfort_mode(state,zone) is not ComfortMode.COLD
    if any(effect.target_id == zone for effects in environment_effect_groups(state,PcSpellId.EYE_OF_THE_STORM)
            for effect in effects):
        return True
    mode = comfort_mode(state,zone)
    return mode is not None and fact.kind in (WeatherKind.COLD,WeatherKind.HEAT)


def _rain_round(state, area):
    return max((row.round_number for row in state.source.battlefield.environment_boundaries
        if row.moment is EnvironmentMoment.RAINFALL and row.area_id == area
        and row.round_number <= state.round_state.round_number),default=0)


def spring_area_locked(state, site):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    rain = _rain_round(state,site.area_id)
    if not rain and site.awaiting_rain:
        return True
    area = {ground_zone_id(state,row.zone) for row in state.source.battlefield.spring_sites
        if row.area_id == site.area_id}
    spring_definition = pc_spell_definition(PcSpellId.CREATE_SPRING)
    if not rain and any(row.instance.preflight.definition == spring_definition
            and row.instance.preflight.selected_target_id in area for row in state.source.ongoing_spells):
        return True
    return any(cast.spell_id is PcSpellId.CREATE_SPRING and cast.ongoing_origin.creation_round >= rain
        and cast.targets.selected_target_id in area for cast in completed_casting_proofs(state.history)
        if cast.ongoing_origin is not None)


def spring_supply(state, zone):
    """Highest effective Potency of actual fresh water reaching this Zone."""
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    scene = state.source.battlefield
    if scene is None or not scene.spring_sites:
        return 0
    sites = {ground_zone_id(state,row.zone):row for row in scene.spring_sites}
    return max((effect.potency for effects in environment_effect_groups(state,PcSpellId.CREATE_SPRING)
        for effect in effects if any(ground_zone_id(state,part)==zone
            for site in (sites[effect.target_id],) for part in (site.zone,*site.downhill_zones))),default=0)


def water_need_met(state, need):
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    return spring_supply(state,ground_zone_id(state,need.zone)) >= need.minimum_potency


def environment_probe_potency(state,spell):
    scene = state.source.battlefield
    if scene is None:
        return 1
    if spell is PcSpellId.CREATE_SPRING:
        return max((row.minimum_potency for row in scene.water_needs),default=1)
    return max(1,len(scene.environment_zones))


def environment_affected_actors(state,spell,zones):
    if state.battlefield is None:
        return ()
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    zones = set(zones)
    if spell is PcSpellId.CREATE_SPRING:
        sites = state.source.battlefield.spring_sites
        runoff = {ground_zone_id(state,index) for site in sites
            if ground_zone_id(state,site.zone) in zones for index in site.downhill_zones}
        zones.update(runoff)
    live = set(pc_active_actor_ids(state))
    return tuple(row.entity_id for row in state.battlefield.spatial.placements
        if row.zone_id in zones and row.entity_id in live)


def environment_plan(state, actor, spell, potency, targets, maximum_targets, *, recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_magic_models import SpellChoice

    scene = state.source.battlefield
    if not active_environment_scene(scene):
        return SpellChoice()
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    distance = 0 if spell is PcSpellId.CREATE_SPRING else 1
    already = set() if spell is PcSpellId.CREATE_SPRING else {
        effect.target_id for effects in environment_effect_groups(state,spell) for effect in effects}
    allies = set(pc_active_actor_ids(state,pc_actor_side(state,actor)))
    candidates = []
    for row in scene.spring_sites if spell is PcSpellId.CREATE_SPRING else scene.environment_zones:
        zone = ground_zone_id(state,row.zone)
        if (zone in already and not recast) or targets is not None and zone not in targets or _zone_distance(spatial.graph,origin,zone)>distance:
            continue
        if spell is PcSpellId.CREATE_SPRING:
            if spring_area_locked(state,row):
                continue
            affected = (row.zone,*row.downhill_zones)
            value = .2 + sum(.8 for need in scene.water_needs if need.zone in affected and potency >= need.minimum_potency
                and need.round_number >= state.round_state.round_number and not water_need_met(state,need))
        else:
            if spell is PcSpellId.COMFORT and row.comfort is None or spell is PcSpellId.EYE_OF_THE_STORM and not row.eye_of_the_storm:
                continue
            occupants = {item.entity_id for item in spatial.placements_in(zone)}
            friends = len(occupants & allies)
            enemies = len(occupants-allies)
            value = .18 + .4*friends-.15*enemies
            if spell is PcSpellId.EYE_OF_THE_STORM and friends:
                # Weather protection is useful even in a mixed Zone. Cover
                # itself is evaluated from the actual shot origin.
                value += .35 * sum(weather.zone == row.zone for weather in scene.weather_hazards)
            if row.comfort is ComfortMode.COLD and spell is PcSpellId.COMFORT:
                value = .18 + .4*enemies-.15*friends
        if value > 0 or recast:
            candidates.append((zone,value))
    quota = 1 if spell is PcSpellId.CREATE_SPRING else potency
    if maximum_targets is not None:
        quota = min(quota,maximum_targets)
    selected = sorted(candidates,key=lambda row:-row[1])[:quota]
    return SpellChoice(spell,tuple(zone for zone,_ in selected),sum(value for _,value in selected)) if selected else SpellChoice()
