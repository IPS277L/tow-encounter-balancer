"""GM-confirmed shelter and object ignition for the PG1.4 VIII166 spells."""
from dataclasses import dataclass, replace

from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS, PcSpellId


@dataclass(frozen=True, slots=True)
class PcRuntimeDispelAccess:
    caster_id: str
    spell: PcSpellId
    accessible_actor_ids: tuple[str, ...]
    gm_confirmation_id: str

    def __post_init__(self):
        if type(self.spell) is not PcSpellId or self.spell not in (
                PcSpellId.HAMMERHAND, PcSpellId.OAKEN_SHIELD, PcSpellId.FLEETFOOT, PcSpellId.RALLY,
                PcSpellId.IGNITE_MISSILES,PcSpellId.FIERY_AEGIS,PcSpellId.FLAMING_SWORD,
                PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.GLITTERING_ROBE,PcSpellId.COLUMN_OF_CRYSTAL,
                PcSpellId.SHIMMERING_BEAST,PcSpellId.SHIMMERING_TWIN,PcSpellId.FOOLS_GOLD,PcSpellId.GLAMOUR,PcSpellId.MORRS_APPARITION,
                PcSpellId.BILOCATION,PcSpellId.VANHELS_DANSE_MACABRE,
                PcSpellId.NPC_VANHELS_DANSE_MACABRE,PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,
                PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION,PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.NIGHTS_DARK_MASTER,PcSpellId.DEVOLVE,
                PcSpellId.TROLL_BRAINZ,PcSpellId.FOETID_WHIRLPOOL,
                PcSpellId.THE_DWELLERS_BELOW,PcSpellId.FACE_OF_DEATH,PcSpellId.RAISE_THE_DEAD,
                PcSpellId.INVIGORATING_VITAE,PcSpellId.SCREAMING_SKULL,PcSpellId.SPECTRAL_STEED,*ENVIRONMENT_SPELLS):
            raise ValueError('runtime Dispelling requires a supported ongoing formal spell')
        if type(self.accessible_actor_ids) is not tuple or not self.accessible_actor_ids:
            raise ValueError('runtime Dispelling requires an ordered list of explicitly allowed actors')
        if any(type(value) is not str or not value.strip()
                for value in (self.caster_id, self.gm_confirmation_id, *self.accessible_actor_ids)):
            raise ValueError('runtime Dispelling requires actual actor IDs and GM confirmation')
        if len(set(self.accessible_actor_ids)) != len(self.accessible_actor_ids):
            raise ValueError('runtime Dispelling access cannot repeat an actor')


@dataclass(frozen=True, slots=True)
class PcWindShelter:
    actor_id: str
    zone: int
    gm_confirmation_id: str

    def __post_init__(self):
        _identity(self.actor_id, self.zone, self.gm_confirmation_id)


@dataclass(frozen=True, slots=True)
class PcCombustibleObject:
    id: str
    zone: int
    minimum_potency: int
    gm_confirmation_id: str
    hazard: PettyHazard | None = None
    initially_burning: bool = False

    def __post_init__(self):
        _identity(self.id, self.zone, self.gm_confirmation_id)
        if type(self.minimum_potency) is not int or self.minimum_potency not in (1, 2, 3):
            raise ValueError('object ignition requires a minimum Potency of 1, 2 or 3')
        if type(self.initially_burning) is not bool:
            raise TypeError('initial object ignition requires an explicit bool')
        if self.hazard is not None:
            if type(self.hazard) is not PettyHazard or not self.hazard.triggers:
                raise ValueError('burning object Hazard requires explicit exposure triggers')
            replace(self.hazard)


@dataclass(frozen=True, slots=True)
class PcFireZone:
    id: str
    zone: int
    gm_confirmation_id: str
    hazard: PettyHazard

    def __post_init__(self):
        _identity(self.id, self.zone, self.gm_confirmation_id)
        if (type(self.hazard) is not PettyHazard or not self.hazard.triggers
                or PettyHazardTrigger.APPEARANCE in self.hazard.triggers):
            raise ValueError('existing fire or heat requires entry or end-of-turn exposure')
        replace(self.hazard)


def _identity(identifier, zone, confirmation):
    if any(type(value) is not str or not value.strip() for value in (identifier, confirmation)) or type(zone) is not int:
        raise TypeError('formal spell scene facts require an exact identity, Zone and GM confirmation')


def validate_formal_spell_scene(shelters, objects, fire_zones, dispel_access, maximum_zone):
    for rows, kind in ((shelters, PcWindShelter), (objects, PcCombustibleObject), (fire_zones,PcFireZone)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('formal spell scene requires immutable GM facts')
        for row in rows:
            replace(row)
            if not -3 <= row.zone <= maximum_zone:
                raise ValueError('formal spell scene fact references an absent Zone')
    if len({(row.actor_id, row.zone) for row in shelters}) != len(shelters):
        raise ValueError('Wind Blast shelter cannot repeat an actor and Zone')
    if len({row.id for row in objects}) != len(objects):
        raise ValueError('combustible object identities must be distinct')
    ambient_fires = (*fire_zones,*(obj for obj in objects if obj.initially_burning))
    if len({row.id for row in ambient_fires}) != len(ambient_fires):
        raise ValueError('fire Zone and initial burning object Hazard identities must be distinct')
    if type(dispel_access) is not tuple or any(type(row) is not PcRuntimeDispelAccess for row in dispel_access):
        raise TypeError('runtime Dispelling requires immutable GM access facts')
    for row in dispel_access:
        replace(row)
    if len({(row.caster_id, row.spell) for row in dispel_access}) != len(dispel_access):
        raise ValueError('runtime Dispelling access cannot repeat a caster and spell')


def validate_battle_object_spells(batches,smash_objects,maximum_zone):
    from towr.domain.pc_ignite_missiles_models import PcIgniteMissilesBatch
    from towr.domain.pc_smash_models import PcSmashObject
    for rows, kind in ((batches,PcIgniteMissilesBatch),(smash_objects,PcSmashObject)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('object spells require immutable declared objects')
        for row in rows:
            replace(row)
    if len({row.id for row in (*batches,*smash_objects)}) != len(batches)+len(smash_objects):
        raise ValueError('object spells require distinct target IDs')
    if any(row.zone is not None and not -3 <= row.zone <= maximum_zone for row in smash_objects):
        raise ValueError('Smash requires an existing scene Zone')
    weapons = [row.weapon_id for row in smash_objects if row.weapon_id is not None]
    if len(set(weapons)) != len(weapons):
        raise ValueError('Smash cannot declare the same physical unit twice')


def validate_formal_spell_actors(scene, actor_ids):
    if scene is None:
        return
    if any(row.actor_id not in actor_ids for row in scene.wind_shelters):
        raise ValueError('Wind Blast shelter requires an actual scene participant')
    if any(row.actor_id not in actor_ids for row in scene.initial_burning_actors):
        raise ValueError('initial fire requires an actual scene participant')
    if any(row.id in actor_ids for row in scene.combustible_objects):
        raise ValueError('combustible object identity collides with a combatant')
    if any(row.id in actor_ids or row.recipient_id not in actor_ids for row in scene.ignite_missiles):
        raise ValueError('Ignite Missiles requires a separate batch ID and an actual scene recipient')
    if any(row.id in actor_ids or row.caster_id not in actor_ids
            or row.owner_id is not None and row.owner_id not in actor_ids for row in scene.smash_objects):
        raise ValueError('Smash requires a separate target ID and actual scene participants')
    if any(row.caster_id not in actor_ids or not set(row.accessible_actor_ids) <= set(actor_ids)
            for row in scene.runtime_dispel_access):
        raise ValueError('runtime Dispelling access requires actual scene participants')


def validate_formal_fire_profiles(scenario):
    from towr.domain.condition_models import Condition
    from towr.domain.pc_magic_source_models import PcSpellId, wizard_knows_spell
    from towr.domain.test_models import Skill

    wizards = (*(row.wizard for row in scenario.party),
        *(row.definition.generated_components.wizard for row in scenario.npc_sources
            if row.definition.generated_components is not None))
    needed = set()
    fire_spells = [PcSpellId.SPONTANEOUS_COMBUSTION,PcSpellId.FLAMING_SWORD]
    if scenario.battlefield is not None and scenario.battlefield.ignite_missiles:
        fire_spells.append(PcSpellId.IGNITE_MISSILES)
    if (scenario.battlefield is not None and scenario.battlefield.initial_burning_actors
            or any(row.spell_id in (PcSpellId.FLAMING_SWORD,PcSpellId.IGNITE_MISSILES) for row in scenario.ongoing_spells)
            or any(wizard_knows_spell(wizard,spell) for wizard in wizards for spell in fire_spells)):
        needed.add(Skill.ENDURANCE)
    for row in () if scenario.battlefield is None else (
            *scenario.battlefield.combustible_objects,*scenario.battlefield.fire_zones,
            *scenario.battlefield.weather_hazards,*scenario.battlefield.water_needs):
        if row.hazard is not None:
            needed.add(row.hazard.avoidance_skill)
            if Condition.ABLAZE in row.hazard.failure_conditions:
                needed.add(Skill.ENDURANCE)
    if Skill.ENDURANCE not in needed:
        return
    from towr.domain.pc_book_npc_test_sources import book_prayer_endurance_profile
    for row in scenario.npc_sources:
        if not any(protection.skill is Skill.ENDURANCE for protection in row.definition.protection):
            if book_prayer_endurance_profile(row.definition) is None:
                raise ValueError('formal fire requires its actual NPC Endurance source')


def ground_zone_id(state, zone):
    return f'{state.source.facts.zone_id}:zone:{zone}'


def wind_blast_occupants(state, zones,*,origin=None):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone
    if state.battlefield is None:
        return pc_active_actor_ids(state)
    protected = {(row.actor_id, ground_zone_id(state, row.zone)) for row in state.source.battlefield.wind_shelters}
    owners = bilocation_body_owners(state)
    return tuple(actor for actor in physical_area_targets(state,pc_active_actor_ids(state),origin=origin)
        if (zone:=area_target_zone(state,actor)) in zones and (owners.get(actor,actor),zone) not in protected)


def wind_blast_areas(state, actor, potency, committed_zones=()):
    if state.battlefield is None:
        return ((state.source.facts.zone_id,),)
    from towr.domain.pc_battlefield_models import _zone_distance
    spatial = state.battlefield.spatial
    graph = spatial.graph
    origin = spatial.placement_for(actor).zone_id
    allowed = frozenset(zone for zone in graph.zone_ids if _zone_distance(graph, origin, zone) <= 2)
    if committed_zones:
        area = []
        for zone in committed_zones[:potency]:
            if zone not in allowed or area and not any(graph.are_adjacent(zone, prior) for prior in area):
                break
            area.append(zone)
        return (tuple(area),) if area else ()
    # Each expansion remains connected. In the native line and airspace graph
    # only a handful of Zones are within Long; collapse duplicate zone sets.
    areas = {(zone,): None for zone in graph.zone_ids if zone in allowed}
    seen = {frozenset(area) for area in areas}
    frontier = tuple(areas)
    for _ in range(1, min(potency, len(allowed))):
        expanded = []
        for area in frontier:
            for zone in dict.fromkeys(adjacent for prior in area for adjacent in graph.adjacent_zone_ids(prior)):
                if zone not in allowed or zone in area:
                    continue
                extension = (*area, zone)
                key = frozenset(extension)
                if key not in seen:
                    seen.add(key)
                    areas[extension] = None
                    expanded.append(extension)
        frontier = tuple(expanded)
    return tuple(areas)


def combustible_objects_in_range(state, actor, potency):
    if state.battlefield is None:
        return ()
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_models import PcMagicEffectProof
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    from towr.domain.pc_smash_models import blocked_scene_objects
    from towr.domain.pc_rust_models import rust_object_disabled
    burning = {row.task.target_id for row in state.history
        if type(row) is PcMagicEffectProof and row.task.kind is PcMagicTaskKind.IGNITE_OBJECT}
    unavailable = burning | blocked_scene_objects(state) | {row.id for row in state.source.battlefield.combustible_objects if row.initially_burning}
    return tuple(row for row in state.source.battlefield.combustible_objects
        if row.id not in unavailable and not rust_object_disabled(state,row.id) and potency >= row.minimum_potency
        and _zone_distance(spatial.graph, origin, ground_zone_id(state, row.zone)) <= 1)


def combustible_hazard_task(cast, hazard, actor, event, *, body=None):
    from towr.domain.pc_fire_spell_models import MUNDANE_FIRE_HAZARD_RULE_ID
    from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
    subject = actor if body is None else body.body_id
    identifier = f'{cast.source_id}:object-fire:{event}:{len(subject)}:{subject}'
    return PcMagicTask(identifier,PcMagicTaskKind.SPELL_HAZARD,actor,spell_hazard=hazard,
        hazard_cast_id=cast.source_id,hazard_defeat_disposition=hazard.profile_defeat_disposition,
        hazard_rule_id=MUNDANE_FIRE_HAZARD_RULE_ID,bilocation_target=body)


def combustible_appearance_tasks(state, pending, ignition):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import freeze_bilocation_spell_tasks
    from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_improvised_spell_models import PettyHazardTrigger
    source = next(row for row in state.source.battlefield.combustible_objects if row.id==ignition.target_id)
    if source.hazard is None or PettyHazardTrigger.APPEARANCE not in source.hazard.triggers:
        return ()
    cast = next(row for row in reversed(completed_casting_proofs(state.history)) if row.source_id==pending.spell_source_id)
    zone = ground_zone_id(state,source.zone)
    tasks = tuple(combustible_hazard_task(cast,source.hazard,actor,'appearance')
        for actor in physical_area_targets(state,pc_active_actor_ids(state)) if area_target_zone(state,actor)==zone)
    return freeze_bilocation_spell_tasks(state,tasks)


def validate_intrinsic_dispel_access(source):
    """GM-specific ongoing targets must belong to the actual intrinsic caster."""
    from towr.domain.pc_magic_source_models import NPC_ONLY_SPELLS,wizard_knows_spell
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    scene=source.battlefield
    if scene is None:
        return
    for row in scene.runtime_dispel_access:
        if row.spell in NPC_ONLY_SPELLS and not wizard_knows_spell(source_actor_wizard(source,row.caster_id),row.spell):
            raise ValueError('runtime NPC spell access requires the actual intrinsic caster and known spell')
