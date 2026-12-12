"""Shared JSON1 mapping for finite spirit and improvised magic opportunities."""
from dataclasses import asdict

from towr.adapters._json_common import build_value
from towr.domain.condition_models import Condition
from towr.domain.magic_models import SpellRange
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_arcane_observation_models import ArcaneObservationKind, PcArcaneObservation, PcSpite, SpiteBargain
from towr.domain.pc_formal_spell_scene_models import PcCombustibleObject, PcFireZone, PcRuntimeDispelAccess, PcWindShelter
from towr.domain.pc_ignite_missiles_models import PcAmmunitionKind, PcIgniteMissilesBatch
from towr.domain.pc_smash_models import PcSmashDamage, PcSmashObject, PcSmashThreshold
from towr.domain.pc_rust_models import PcRustObject, RustObjectKind
from towr.domain.pc_elemental_weather_models import (
    ComfortMode, EnvironmentMoment, WeatherKind, PcEnvironmentBoundary, PcEnvironmentZone,
    PcSpringSite, PcWaterNeed, PcWeatherHazard,
)
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_earth_spirit_models import EarthSpiritOrderKind, PcEarthSpiritOrder
from towr.domain.pc_improvised_spell_models import (
    PcPettySpell, PettyAreaTargets, PettyDuration, PettyEffect, PettyHazard, PettyHazardTrigger,
)
from towr.domain.test_models import Skill, TestProfile


def _spite(row):
    return PcSpite(**dict(row, willpower=TestProfile(**row['willpower']) if 'willpower' in row else None))


def _observation(row):
    return PcArcaneObservation(**dict(row, kind=ArcaneObservationKind(row['kind']),
        skill=Skill(row['skill']) if 'skill' in row else None,
        bargain=SpiteBargain(**row['bargain']) if 'bargain' in row else None))


def _spell(row):
    hazard = row.get('hazard')
    duration = row.get('duration')
    return PcPettySpell(**dict(row, effect=PettyEffect(row['effect']), range=SpellRange(row['range']),
        extra_zones=tuple(row.get('extra_zones', ())),
        area_targets=PettyAreaTargets(row['area_targets']) if 'area_targets' in row else None,
        profile_defeat_disposition=NpcDefeatDisposition(row['profile_defeat_disposition'])
            if 'profile_defeat_disposition' in row else None,
        hazard=None if hazard is None else _hazard(hazard),
        duration=None if duration is None else PettyDuration(**dict(duration,
            accessible_actor_ids=tuple(duration.get('accessible_actor_ids', ())))),
        condition=Condition(row['condition']) if 'condition' in row else None))


def _hazard(row):
    return PettyHazard(**dict(row, avoidance_skill=Skill(row['avoidance_skill']),
        failure_conditions=tuple(Condition(value) for value in row.get('failure_conditions', ())),
        profile_defeat_disposition=NpcDefeatDisposition(row['profile_defeat_disposition'])
            if row.get('profile_defeat_disposition') is not None else None,
        triggers=tuple(PettyHazardTrigger(value) for value in row.get('triggers', ()))))


def _combustible(row):
    return PcCombustibleObject(**dict(row,hazard=_hazard(row['hazard']) if 'hazard' in row else None))


def _fire_zone(row):
    return PcFireZone(**dict(row,hazard=_hazard(row['hazard'])))


def _wind_shelter(row):
    return PcWindShelter(**row)


def _dispel_access(row):
    return PcRuntimeDispelAccess(**dict(row, spell=PcSpellId(row['spell']),
        accessible_actor_ids=tuple(row['accessible_actor_ids'])))


def _ignite_missiles(row):
    return PcIgniteMissilesBatch(**dict(row, ammunition=PcAmmunitionKind(row['ammunition'])))


def _smash(row):
    return PcSmashObject(**dict(row, thresholds=tuple(
        PcSmashThreshold(item['minimum_potency'],PcSmashDamage(item['damage'])) for item in row['thresholds'])))


def _rust(row):
    return PcRustObject(**dict(row,kind=RustObjectKind(row['kind'])))


def _environment_zone(row):
    return PcEnvironmentZone(**dict(row,comfort=ComfortMode(row['comfort']) if 'comfort' in row else None))


def _environment_boundary(row):
    return PcEnvironmentBoundary(**dict(row,moment=EnvironmentMoment(row['moment'])))


def _weather_hazard(row):
    return PcWeatherHazard(**dict(row,kind=WeatherKind(row['kind']),hazard=_hazard(row['hazard'])))


def _spring_site(row):
    return PcSpringSite(**dict(row,downhill_zones=tuple(row.get('downhill_zones',()))))


def _water_need(row):
    return PcWaterNeed(**dict(row,hazard=_hazard(row['hazard']) if 'hazard' in row else None))


def _earth_spirit_order(row):
    disposition = row.get('profile_defeat_disposition')
    return PcEarthSpiritOrder(**dict(row,kind=EarthSpiritOrderKind(row['kind']),
        hazard_triggers=tuple(PettyHazardTrigger(value) for value in row.get('hazard_triggers',())),
        profile_defeat_disposition=NpcDefeatDisposition(disposition) if disposition is not None else None))


ARCANE_SCENE_FIELDS = (('spites', _spite), ('arcane_observations', _observation), ('petty_spells', _spell),
    ('wind_shelters', _wind_shelter), ('combustible_objects', _combustible), ('fire_zones', _fire_zone),
    ('runtime_dispel_access', _dispel_access), ('ignite_missiles', _ignite_missiles), ('smash_objects', _smash),
    ('rust_objects', _rust), ('environment_zones', _environment_zone),
    ('environment_boundaries', _environment_boundary), ('weather_hazards', _weather_hazard),
    ('spring_sites', _spring_site), ('water_needs', _water_need), ('earth_spirit_orders', _earth_spirit_order))


def parse_arcane_scene(raw, *, path, error_type):
    return {key: tuple(build_value(error_type, f'{path}/{key}/{index}', parser, row)
        for index, row in enumerate(raw.get(key, ())))
        for key, parser in ARCANE_SCENE_FIELDS}


def arcane_scene_document(scene):
    return {key: [{name: value for name, value in asdict(row).items()
        if value is not None and (name not in ('fire','hazard_triggers') or value)}
        for row in getattr(scene, key)] for key, _ in ARCANE_SCENE_FIELDS
        if getattr(scene, key)}
