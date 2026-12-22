"""Explicit spatial facts for the configured open encounter arena.

PG1.4 V114: equal Zones imply Short, not Close; Close is a separate relation
and may span the edge of adjacent Zones. The line graph below is one explicit
scenario layout, not a universal book geometry. These helpers do not execute
actions, spend movement or grant permission to move. Existing K1 owners remain
responsible for those rules and their source-bound receipts.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_group_retreat_models import PcGroupRetreatDeclaration
    from towr.domain.pc_trained_pet_models import TrainedPet
    from towr.domain.pc_professional_pride_models import PcProfessionalPridePurchase
    from towr.domain.pc_vehicle_models import PcCombatVehicleSource,PcVehicleDrive,PcVehicleAttack,PcVehicleLuggageFact
    from towr.domain.pc_vehicle_boarding_models import PcVehicleBoarding,PcVehicleDouse
    from towr.domain.pc_vehicle_traction_models import PcVehicleAnimalAttack,PcVehicleTractionLoss,PcVehicleSkittish,PcVehicleTractionRecovery
    from towr.domain.pc_prebattle_people_models import PcPrebattleSpot,PcPrebattlePickpocket,PcPrebattleBarter
    from towr.domain.pc_persuade_models import PcPersuadeOpportunity
    from towr.domain.pc_thieving_blighter_models import PcThievableItem,PcThievingBlighterAttempt,PcStolenItemPickup
    from towr.domain.pc_npc_grudge_policy_models import PcNpcGrudgePolicy
    from towr.domain.pc_taal_priest_models import PcWildernessZone,PcInnateTanglefoot
    from towr.domain.pc_npc_dwellers_models import NpcDwellersHazard
    from towr.domain.pc_vampire_weakness_models import VampireSunlight,VampireWeaknessExposure,VampireDarkMasterChoice
    from towr.domain.pc_charging_bull_models import ChargingBullDeclaration
    from towr.domain.pc_brayhorn_models import BrayhornUse
    from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalTest
    from towr.domain.pc_monster_breath_models import MonsterBreathDeclaration
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchDrop
    from towr.domain.pc_platter_models import PlatterOfPeace
    from towr.domain.pc_sunlight_blindness_models import PcZoneIllumination
    from towr.domain.pc_arcane_spill_models import PcArcaneSpill
    from towr.domain.pc_feared_foe_models import PcFearedFoe
    from towr.domain.pc_miscast_environment_models import PcFoodStock, PcUnnaturalWeather
    from towr.domain.pc_daemon_rift_models import PcDaemonRift
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRift
    from towr.domain.pc_spell_recast_models import PcMiscastRecastTarget
    from towr.domain.pc_miscast_object_models import PcMiscastSmallObject
    from towr.domain.pc_spatial_miscast_models import PcMiscastHazard
    from towr.domain.undead_creature_models import UndeadCreature
    from towr.domain.pc_bilocation_models import PcBilocation
    from towr.domain.pc_arcane_observation_models import PcArcaneObservation, PcSpite
    from towr.domain.pc_action_help_models import PcActionHelp
    from towr.domain.pc_arcane_observation_help_models import PcArcaneObservationHelp
    from towr.domain.pc_casting_help_models import PcCastingHelp
    from towr.domain.pc_casting_choice_models import PcMixingWinds, PcCastingAbandonment
    from towr.domain.pc_control_help_models import PcControlHelp
    from towr.domain.pc_medical_help_models import PcMedicalHelp
    from towr.domain.pc_reload_help_models import PcReloadHelp
    from towr.domain.pc_aim_help_models import PcAimHelp
    from towr.domain.pc_distract_help_models import PcDistractHelp
    from towr.domain.pc_scrutiny_help_models import PcScrutinyHelp
    from towr.domain.pc_insight_help_models import PcInsightHelp
    from towr.domain.pc_hold_line_help_models import PcHoldLineHelp
    from towr.domain.pc_move_quietly_help_models import PcMoveQuietlyHelp
    from towr.domain.pc_perception_help_models import PcPerceptionHelp
    from towr.domain.pc_spite_bargain_help_models import PcSpiteBargainHelp
    from towr.domain.pc_medical_tactics import PcSurgeryAttempt
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
    from towr.domain.pc_formal_spell_scene_models import PcCombustibleObject, PcFireZone, PcRuntimeDispelAccess, PcWindShelter
    from towr.domain.pc_ignite_missiles_models import PcIgniteMissilesBatch
    from towr.domain.pc_smash_models import PcSmashObject
    from towr.domain.pc_rust_models import PcRustObject
    from towr.domain.pc_initial_material_models import PcInitialBurningActor
    from towr.domain.pc_elemental_weather_models import (
        PcEnvironmentZone, PcEnvironmentBoundary, PcWeatherHazard, PcSpringSite, PcWaterNeed,
    )
    from towr.domain.pc_earth_spirit_models import PcEarthSpiritOrder
    from towr.domain.pc_spatial_illusion_models import PcCrystalColumn, PcShimmeringBeast, PcShimmeringBeastAction,PcShimmeringTwin
    from towr.domain.pc_apparition_models import PcApparition, PcApparitionHelp
    from towr.domain.pc_pit_of_despair_models import PcInitialPitFact
    from towr.domain.pc_throw_voice_models import PcThrowVoice
    from towr.domain.pc_necromancy_corpse_models import PcNecromancyCorpse
    from towr.domain.pc_curse_of_years_models import PcAgeFact, PcInitialAgeingFact
    from towr.domain.pc_seance_models import PcSeance, PcInitialStolenVoice
    from towr.domain.pc_spectral_steed_models import PcSpectralSteed
    from towr.domain.pc_necromancy_item_models import PcBloodVial, PcThinkingSkull, PcSkullOrder, PcSkullStrike
    from towr.domain.pc_raise_dead_models import RaiseDeadCorruption, RaiseDeadOrder
    from towr.domain.pc_social_illusion_models import (
        PcFriendlyFace, PcFoolsGold, PcGlamour, PcSocialIllusionCheck, PcSocialIllusionInspection,
    )
    from towr.domain.pc_aftermath_models import PcAftermathOpportunity
    from towr.domain.pc_social_expectation_models import PcSocialEncounter
    from towr.domain.pc_social_identity_models import PcQuickChangePreparation
    from towr.domain.pc_investigation_models import PcInvestigationOpportunity
    from towr.domain.water_scene_models import WaterScene
from itertools import combinations

from towr.domain.pc_chariot_models import ChariotCrossing
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatSide
from towr.domain.short_size_models import ShortSizePassage, ShortSizeHidingSpot
from towr.domain.npc_support_models import NobleServiceLink
from towr.domain.pc_cooler_heads_models import CoolerHeadsUse
from towr.domain.pc_whistleblower_models import WhistleblowerCall
from towr.domain.pc_battle_howl_models import BattleHowlDeclaration
from towr.domain.pc_cunning_plan_models import CunningPlanDeclaration
from towr.domain.giant_models import GiantThrowDeclaration
from towr.domain.ogre_models import OgreThrowDeclaration
from towr.domain.pc_changeling_models import ChangelingDisguise
from towr.domain.distraction_models import DistractOpportunity, GroupDistractOpportunity
from towr.domain.pc_companion_policy_models import DismountedMountPolicy
from towr.domain.pc_scene_feature_models import (
    PcPhysicalObstacle, PcZoneFeatures, PcVisibilityFact, validate_physical_obstacles,
    validate_scene_feature_source,
)
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.spatial_models import (
    AttachedEntityAlias,
    SpatialBattleState,
    SpatialEntityPlacement,
    ZoneConnection,
    ZoneGraph,
)


_INITIAL_ZONE_OFFSETS = {
    RangedWeaponRange.CLOSE: 0,
    RangedWeaponRange.SHORT: 0,
    RangedWeaponRange.MEDIUM: 1,
    RangedWeaponRange.LONG: 2,
    RangedWeaponRange.EXTREME: 3,
}


def _identifier(value: str, name: str) -> None:
    if type(value) is not str:
        raise TypeError(f'{name} must be an exact string')
    if not value.strip():
        raise ValueError(f'{name} must not be empty')


def _identifiers(values: tuple[str, ...], name: str, *, nonempty: bool = False) -> None:
    if type(values) is not tuple:
        raise TypeError(f'{name} must be an ordered tuple')
    if nonempty and not values:
        raise ValueError(f'{name} must not be empty')
    for value in values:
        _identifier(value, name)
    if len(set(values)) != len(values):
        raise ValueError(f'{name} must contain unique IDs')


def _zone_distance(graph: ZoneGraph, first: str, second: str) -> int:
    if first == second:
        return 0
    visited = {first}
    pending = deque(((first, 0),))
    while pending:
        zone_id, distance = pending.popleft()
        for adjacent in graph.adjacent_zone_ids(zone_id):
            if adjacent in visited:
                continue
            if adjacent == second:
                return distance + 1
            visited.add(adjacent)
            pending.append((adjacent, distance + 1))
    raise ValueError('battlefield participants must share connected Zones')


def _close_key(first: str, second: str) -> tuple[str, str]:
    return (first, second) if first < second else (second, first)


@dataclass(frozen=True, slots=True)
class PcAirspaceSpec:
    fall_hazard_rating: int = 2
    open_sky_confirmed: bool = True

    def __post_init__(self):
        if type(self.fall_hazard_rating) is not int or self.fall_hazard_rating < 1:
            raise ValueError('airspace requires an exact positive GM fall Hazard rating')
        if type(self.open_sky_confirmed) is not bool:
            raise TypeError('open sky confirmation must be an exact bool')
        if self.open_sky_confirmed is not True:
            raise ValueError('airspace requires the explicit open sky confirmation')


@dataclass(frozen=True, slots=True)
class PcBattlefieldSpec:
    initial_range: RangedWeaponRange
    two_handed_max_range: RangedWeaponRange
    airspace: PcAirspaceSpec | None = field(default=None, kw_only=True)
    zone_features: tuple[PcZoneFeatures,...] = field(default=(),kw_only=True)
    physical_obstacles: tuple[PcPhysicalObstacle, ...] = field(default=(), kw_only=True)
    monster_breaths: tuple[MonsterBreathDeclaration, ...] = field(default=(), kw_only=True)
    wyvern_stench_drops: tuple[PcWyvernStenchDrop, ...] = field(default=(), kw_only=True)
    visibility: tuple[PcVisibilityFact,...] = field(default=(),kw_only=True)
    darkness: bool = field(default=False,kw_only=True)
    illumination: tuple[PcZoneIllumination, ...] = field(default=(), kw_only=True)
    enemy_zone_blocking: bool = field(default=False,kw_only=True)
    dismounted_mount_policy: DismountedMountPolicy = field(default=DismountedMountPolicy.WAIT_AND_RECOVER,kw_only=True)
    dismounted_mounts_are_combatants: bool = field(default=False,kw_only=True)
    faith_context: FaithSceneContext|None = field(default=None,kw_only=True)
    water: WaterScene|None = field(default=None,kw_only=True)
    toxin_exposures: tuple[ToxinExposure,...] = field(default=(),kw_only=True)
    platter_of_peace: PlatterOfPeace | None = field(default=None,kw_only=True)
    ambushing_side: CombatSide | None = field(default=None, kw_only=True)
    short_size_passages: tuple[ShortSizePassage, ...] = field(default=(), kw_only=True)
    short_size_hiding: tuple[ShortSizeHidingSpot, ...] = field(default=(), kw_only=True)
    wilderness_zones: tuple[PcWildernessZone,...] = field(default=(),kw_only=True)
    innate_tanglefoot: tuple[PcInnateTanglefoot,...] = field(default=(),kw_only=True)
    npc_dwellers_hazards: tuple[NpcDwellersHazard,...] = field(default=(),kw_only=True)
    vampire_sunlight: tuple[VampireSunlight,...] = field(default=(),kw_only=True)
    vampire_weaknesses: tuple[VampireWeaknessExposure,...] = field(default=(),kw_only=True)
    vampire_dark_master_choices: tuple[VampireDarkMasterChoice,...] = field(default=(),kw_only=True)
    swarm_environmental_tests: tuple[PcSwarmEnvironmentalTest,...] = field(default=(),kw_only=True)
    trained_pets: tuple[TrainedPet,...] = field(default=(),kw_only=True)
    prebattle_spots: tuple[PcPrebattleSpot,...] = field(default=(),kw_only=True)
    prebattle_pickpockets: tuple[PcPrebattlePickpocket,...] = field(default=(),kw_only=True)
    prebattle_barters: tuple[PcPrebattleBarter,...] = field(default=(),kw_only=True)
    persuade_opportunities: tuple[PcPersuadeOpportunity,...] = field(default=(),kw_only=True)
    professional_pride_purchases: tuple[PcProfessionalPridePurchase,...] = field(default=(),kw_only=True)
    combat_vehicles: tuple[PcCombatVehicleSource,...] = field(default=(),kw_only=True)
    vehicle_drives: tuple[PcVehicleDrive,...] = field(default=(),kw_only=True)
    vehicle_attacks: tuple[PcVehicleAttack,...] = field(default=(),kw_only=True)
    vehicle_luggage: tuple[PcVehicleLuggageFact,...] = field(default=(),kw_only=True)
    vehicle_boardings: tuple[PcVehicleBoarding,...] = field(default=(),kw_only=True)
    vehicle_douses: tuple[PcVehicleDouse,...] = field(default=(),kw_only=True)
    vehicle_animal_attacks: tuple[PcVehicleAnimalAttack,...] = field(default=(),kw_only=True)
    vehicle_traction_losses: tuple[PcVehicleTractionLoss,...] = field(default=(),kw_only=True)
    vehicle_skittish: tuple[PcVehicleSkittish,...] = field(default=(),kw_only=True)
    vehicle_traction_recoveries: tuple[PcVehicleTractionRecovery,...] = field(default=(),kw_only=True)
    thievable_items: tuple[PcThievableItem,...] = field(default=(),kw_only=True)
    thieving_blighter_attempts: tuple[PcThievingBlighterAttempt,...] = field(default=(),kw_only=True)
    stolen_item_pickups: tuple[PcStolenItemPickup,...] = field(default=(),kw_only=True)
    npc_grudge_policies: tuple[PcNpcGrudgePolicy,...] = field(default=(),kw_only=True)
    group_retreat: PcGroupRetreatDeclaration|None = field(default=None,kw_only=True)
    ogre_throws: tuple[OgreThrowDeclaration,...] = field(default=(),kw_only=True)
    giant_throws: tuple[GiantThrowDeclaration,...] = field(default=(),kw_only=True)
    changelings: tuple[ChangelingDisguise,...] = field(default=(),kw_only=True)
    charging_bulls: tuple[ChargingBullDeclaration,...] = field(default=(),kw_only=True)
    brayhorn_uses: tuple[BrayhornUse,...] = field(default=(),kw_only=True)
    cunning_plans: tuple[CunningPlanDeclaration,...] = field(default=(),kw_only=True)
    battle_howls: tuple[BattleHowlDeclaration,...] = field(default=(), kw_only=True)
    whistleblower_calls: tuple[WhistleblowerCall, ...] = field(default=(), kw_only=True)
    cooler_heads_uses: tuple[CoolerHeadsUse, ...] = field(default=(), kw_only=True)
    noble_service_links: tuple[NobleServiceLink, ...] = field(default=(), kw_only=True)
    distract_opportunities: tuple[DistractOpportunity | GroupDistractOpportunity, ...] = field(default=(), kw_only=True)
    beasts_and_monsters: tuple[str, ...] = field(default=(), kw_only=True)
    chariot_crossings: tuple[ChariotCrossing, ...] = field(default=(),kw_only=True)
    social_encounters: tuple[PcSocialEncounter, ...] = field(default=(),kw_only=True)
    quick_changes: tuple[PcQuickChangePreparation, ...] = field(default=(),kw_only=True)
    investigation_opportunities: tuple[PcInvestigationOpportunity, ...] = field(default=(),kw_only=True)
    aftermath: tuple[PcAftermathOpportunity, ...] = field(default=(), kw_only=True)
    spites: tuple[PcSpite, ...] = field(default=(), kw_only=True)
    arcane_observations: tuple[PcArcaneObservation, ...] = field(default=(), kw_only=True)
    improvised_spells: tuple[PcImprovisedSpell, ...] = field(default=(), kw_only=True)
    wind_shelters: tuple[PcWindShelter, ...] = field(default=(), kw_only=True)
    combustible_objects: tuple[PcCombustibleObject, ...] = field(default=(), kw_only=True)
    initial_burning_actors: tuple[PcInitialBurningActor, ...] = field(default=(), kw_only=True)
    fire_zones: tuple[PcFireZone, ...] = field(default=(), kw_only=True)
    ignite_missiles: tuple[PcIgniteMissilesBatch, ...] = field(default=(), kw_only=True)
    smash_objects: tuple[PcSmashObject, ...] = field(default=(), kw_only=True)
    rust_objects: tuple[PcRustObject, ...] = field(default=(), kw_only=True)
    environment_zones: tuple[PcEnvironmentZone, ...] = field(default=(), kw_only=True)
    environment_boundaries: tuple[PcEnvironmentBoundary, ...] = field(default=(), kw_only=True)
    weather_hazards: tuple[PcWeatherHazard, ...] = field(default=(), kw_only=True)
    miscast_hazard: PcMiscastHazard | None = field(default=None, kw_only=True)
    miscast_small_objects: tuple[PcMiscastSmallObject, ...] = field(default=(), kw_only=True)
    arcane_spills: tuple[PcArcaneSpill, ...] = field(default=(), kw_only=True)
    feared_foes: tuple[PcFearedFoe, ...] = field(default=(), kw_only=True)
    food_stocks: tuple[PcFoodStock, ...] = field(default=(), kw_only=True)
    unnatural_weather: tuple[PcUnnaturalWeather, ...] = field(default=(), kw_only=True)
    daemon_rifts: tuple[PcDaemonRift, ...] = field(default=(), kw_only=True)
    fascinating_rifts: tuple[PcFascinatingRift, ...] = field(default=(), kw_only=True)
    miscast_recast_targets: tuple[PcMiscastRecastTarget, ...] = field(default=(), kw_only=True)
    earth_spirit_orders: tuple[PcEarthSpiritOrder, ...] = field(default=(), kw_only=True)
    crystal_columns: tuple[PcCrystalColumn, ...] = field(default=(), kw_only=True)
    bilocations: tuple[PcBilocation, ...] = field(default=(), kw_only=True)
    undead_creatures: tuple[UndeadCreature, ...] = field(default=(), kw_only=True)
    apparitions: tuple[PcApparition, ...] = field(default=(), kw_only=True)
    apparition_help: tuple[PcApparitionHelp, ...] = field(default=(), kw_only=True)
    throw_voices: tuple[PcThrowVoice, ...] = field(default=(), kw_only=True)
    necromancy_corpses: tuple[PcNecromancyCorpse, ...] = field(default=(), kw_only=True)
    raise_dead_orders: tuple[RaiseDeadOrder, ...] = field(default=(), kw_only=True)
    raise_dead_corruption: tuple[RaiseDeadCorruption, ...] = field(default=(), kw_only=True)
    age_facts: tuple[PcAgeFact, ...] = field(default=(), kw_only=True)
    initial_ageing: tuple[PcInitialAgeingFact, ...] = field(default=(), kw_only=True)
    initial_stolen_voices: tuple[PcInitialStolenVoice, ...] = field(default=(), kw_only=True)
    seances: tuple[PcSeance, ...] = field(default=(), kw_only=True)
    spectral_steeds: tuple[PcSpectralSteed, ...] = field(default=(), kw_only=True)
    blood_vials: tuple[PcBloodVial, ...] = field(default=(), kw_only=True)
    thinking_skulls: tuple[PcThinkingSkull, ...] = field(default=(), kw_only=True)
    skull_orders: tuple[PcSkullOrder, ...] = field(default=(), kw_only=True)
    skull_strikes: tuple[PcSkullStrike, ...] = field(default=(), kw_only=True)
    friendly_faces: tuple[PcFriendlyFace, ...] = field(default=(), kw_only=True)
    fools_gold: tuple[PcFoolsGold, ...] = field(default=(), kw_only=True)
    glamours: tuple[PcGlamour, ...] = field(default=(), kw_only=True)
    social_illusion_checks: tuple[PcSocialIllusionCheck, ...] = field(default=(), kw_only=True)
    social_illusion_inspections: tuple[PcSocialIllusionInspection, ...] = field(default=(), kw_only=True)
    shimmering_beasts: tuple[PcShimmeringBeast, ...] = field(default=(), kw_only=True)
    shimmering_twins: tuple[PcShimmeringTwin, ...] = field(default=(), kw_only=True)
    shimmering_beast_actions: tuple[PcShimmeringBeastAction, ...] = field(default=(), kw_only=True)
    spring_sites: tuple[PcSpringSite, ...] = field(default=(), kw_only=True)
    water_needs: tuple[PcWaterNeed, ...] = field(default=(), kw_only=True)
    initial_pit_burials: tuple[PcInitialPitFact, ...] = field(default=(), kw_only=True)
    pit_death_after_rounds: int | None = field(default=None,kw_only=True)
    runtime_dispel_access: tuple[PcRuntimeDispelAccess, ...] = field(default=(), kw_only=True)
    casting_help: tuple[PcCastingHelp, ...] = field(default=(), kw_only=True)
    mixing_winds: tuple[PcMixingWinds, ...] = field(default=(), kw_only=True)
    casting_abandonments: tuple[PcCastingAbandonment, ...] = field(default=(), kw_only=True)
    medical_help: tuple[PcMedicalHelp, ...] = field(default=(), kw_only=True)
    reload_help: tuple[PcReloadHelp, ...] = field(default=(), kw_only=True)
    aim_help: tuple[PcAimHelp, ...] = field(default=(), kw_only=True)
    distract_help: tuple[PcDistractHelp, ...] = field(default=(), kw_only=True)
    scrutiny_help: tuple[PcScrutinyHelp, ...] = field(default=(), kw_only=True)
    insight_help: tuple[PcInsightHelp, ...] = field(default=(), kw_only=True)
    perception_help: tuple[PcPerceptionHelp, ...] = field(default=(), kw_only=True)
    spite_bargain_help: tuple[PcSpiteBargainHelp, ...] = field(default=(), kw_only=True)
    hold_line_help: tuple[PcHoldLineHelp, ...] = field(default=(), kw_only=True)
    arcane_observation_help: tuple[PcArcaneObservationHelp, ...] = field(default=(), kw_only=True)
    move_quietly_help: tuple[PcMoveQuietlyHelp, ...] = field(default=(), kw_only=True)
    control_help: tuple[PcControlHelp, ...] = field(default=(), kw_only=True)
    action_help: tuple[PcActionHelp, ...] = field(default=(), kw_only=True)
    surgery_attempts: tuple[PcSurgeryAttempt, ...] = field(default=(), kw_only=True)

    def __post_init__(self) -> None:
        from towr.domain.pc_casting_help_models import validate_casting_help_scene
        validate_casting_help_scene(self.casting_help)
        from towr.domain.pc_casting_choice_models import validate_casting_choices
        validate_casting_choices(self)
        from towr.domain.pc_medical_help_models import validate_medical_help_scene
        from towr.domain.pc_reload_help_models import validate_reload_help_scene
        from towr.domain.pc_aim_help_models import validate_aim_help_scene
        validate_medical_help_scene(self.medical_help)
        validate_reload_help_scene(self.reload_help)
        validate_aim_help_scene(self.aim_help)
        from towr.domain.pc_medical_tactics import validate_surgery_attempts
        validate_surgery_attempts(self.surgery_attempts)
        from towr.domain.pc_aftermath_models import validate_aftermath_opportunities
        validate_aftermath_opportunities(self.aftermath)
        from towr.domain.pc_social_expectation_models import validate_social_encounters
        from towr.domain.pc_social_identity_models import validate_identity_preparations
        validate_social_encounters(self.social_encounters)
        validate_identity_preparations(self.quick_changes)
        prepared={(row.actor_id,row.id) for row in self.quick_changes}
        if any(row.quick_change_id is not None and (row.actor_id,row.quick_change_id) not in prepared
                for row in self.social_encounters):
            raise ValueError('social encounter refers to an undeclared Quick Change')
        if self.ambushing_side is not None and type(self.ambushing_side) is not CombatSide:
            raise TypeError('Ambush requires its actual side')
        if self.platter_of_peace is not None:
            from towr.domain.pc_platter_models import PlatterOfPeace
            if type(self.platter_of_peace) is not PlatterOfPeace:
                raise TypeError('Platter of Peace needs its exact scene source')
            replace(self.platter_of_peace)
        if type(self.toxin_exposures) is not tuple:
            raise TypeError('toxin exposures retain their exact immutable GM source bank')
        if self.toxin_exposures:
            from towr.domain.ingestion_models import ToxinExposure
            if any(type(row) is not ToxinExposure for row in self.toxin_exposures):
                raise TypeError('toxin exposures retain complete typed GM sources')
            for row in self.toxin_exposures:replace(row)
            if len({row.id for row in self.toxin_exposures})!=len(self.toxin_exposures):
                raise ValueError('one exposure ID cannot trigger twice in a scene')
        if self.water is not None:
            from towr.domain.water_scene_models import WaterScene
            if type(self.water) is not WaterScene or replace(self.water)!=self.water:
                raise TypeError('water scene retains its exact complete GM source')
        if self.faith_context is not None:
            if type(self.faith_context) is not FaithSceneContext:
                raise TypeError('Faith scene requires its explicit typed GM context')
            if replace(self.faith_context)!=self.faith_context:
                raise ValueError('Faith scene facts differ from their canonical source')
        if self.faith_context is not None:
            from towr.domain.ingestion_models import validate_scene_ailment_sources
            validate_scene_ailment_sources(self.faith_context,self.toxin_exposures)
        if type(self.enemy_zone_blocking) is not bool:
            raise TypeError('enemy_zone_blocking requires an exact GM boolean')
        if type(self.dismounted_mount_policy) is not DismountedMountPolicy:
            raise TypeError('dismounted mount policy requires its exact supported GM policy')
        if type(self.dismounted_mounts_are_combatants) is not bool:
            raise TypeError('dismounted mount combatant status requires an exact GM boolean')
        for name in ('initial_range', 'two_handed_max_range'):
            if type(getattr(self, name)) is not RangedWeaponRange:
                raise TypeError(f'{name} requires a typed Range')
        if self.two_handed_max_range is RangedWeaponRange.CLOSE:
            raise ValueError('two-handed shooting maximum must be Short or further')
        validate_scene_feature_source(self.zone_features,self.visibility,self.darkness,self.initial_range)
        if (type(self.noble_service_links) is not tuple
                or any(type(row) is not NobleServiceLink for row in self.noble_service_links)
                or len({row.helper_id for row in self.noble_service_links}) != len(self.noble_service_links)):
            raise ValueError('Noble Service requires distinct confirmed squire links')
        for row in self.noble_service_links:
            replace(row)
        if type(self.distract_opportunities) is not tuple or any(
                type(row) not in (DistractOpportunity, GroupDistractOpportunity) for row in self.distract_opportunities):
            raise TypeError('Distract needs exact immutable opportunities')
        for row in self.distract_opportunities:
            replace(row)
        if len({row.id for row in self.distract_opportunities}) != len(self.distract_opportunities):
            raise ValueError('Distract opportunity IDs must be unique')
        if (type(self.beasts_and_monsters) is not tuple or any(type(actor) is not str or not actor.strip()
                for actor in self.beasts_and_monsters)
                or len(set(self.beasts_and_monsters)) != len(self.beasts_and_monsters)):
            raise ValueError('beast and monster confirmations need unique immutable actor IDs')
        for rows, kind in ((self.short_size_passages, ShortSizePassage), (self.short_size_hiding, ShortSizeHidingSpot)):
            if type(rows) is not tuple or any(type(row) is not kind for row in rows):
                raise TypeError('Short Size scene facts require exact immutable typed rows')
            for row in rows:
                replace(row)
        if type(self.chariot_crossings) is not tuple or any(type(row) is not ChariotCrossing
                for row in self.chariot_crossings):
            raise TypeError('chariot crossings require immutable typed scene facts')
        for row in self.chariot_crossings:
            replace(row)
        keys = {(row.driver_id,row.round_number) for row in self.chariot_crossings}
        if len(keys) != len(self.chariot_crossings) or len({row.id for row in self.chariot_crossings}) != len(keys):
            raise ValueError('one declared chariot crossing per driver and round')
        offset = _INITIAL_ZONE_OFFSETS[self.initial_range]
        validate_physical_obstacles(self.physical_obstacles, offset + 3)
        from towr.domain.pc_monster_breath_models import validate_monster_breath_declarations
        from towr.domain.pc_wyvern_stench_models import PcWyvernStenchDrop
        validate_monster_breath_declarations(self.monster_breaths,self.initial_range)
        if type(self.wyvern_stench_drops) is not tuple or any(type(row) is not PcWyvernStenchDrop for row in self.wyvern_stench_drops):
            raise TypeError('Foul Stench drops require immutable declarations')
        for row in self.wyvern_stench_drops:replace(row)
        if len({(row.round_number,row.wyvern_id,row.target_id) for row in self.wyvern_stench_drops})!=len(self.wyvern_stench_drops):
            raise ValueError('one Foul Stench drop per Wyvern, target and round')
        from towr.domain.pc_sunlight_blindness_models import validate_zone_illumination
        validate_zone_illumination(self.illumination, offset + 3)
        from towr.domain.pc_formal_spell_scene_models import validate_formal_spell_scene
        validate_formal_spell_scene(self.wind_shelters,self.combustible_objects,self.fire_zones,
            self.runtime_dispel_access,offset+3)
        from towr.domain.pc_formal_spell_scene_models import validate_battle_object_spells
        validate_battle_object_spells(self.ignite_missiles,self.smash_objects,offset+3)
        from towr.domain.pc_rust_models import validate_rust_objects
        validate_rust_objects(self.rust_objects,offset+3)
        from towr.domain.pc_initial_material_models import validate_initial_burning_actors
        validate_initial_burning_actors(self.initial_burning_actors)
        from towr.domain.pc_elemental_weather_models import validate_elemental_weather
        validate_elemental_weather(self,offset+3)
        from towr.domain.pc_earth_spirit_models import validate_earth_spirit_orders
        validate_earth_spirit_orders(self,offset+3)
        from towr.domain.pc_spatial_illusion_models import validate_spatial_illusions
        validate_spatial_illusions(self,offset+3)
        from towr.domain.pc_trained_pet_models import validate_trained_pet_scene
        validate_trained_pet_scene(self,offset+3)
        from towr.domain.pc_bilocation_models import PcBilocation
        if type(self.bilocations) is not tuple or any(type(row) is not PcBilocation for row in self.bilocations):
            raise TypeError('Bilocation requires exact immutable scene declarations')
        for row in self.bilocations:
            replace(row)
        if len({row.caster_id for row in self.bilocations}) != len(self.bilocations):
            raise ValueError('one Bilocation declaration per caster')
        from towr.domain.undead_creature_models import UndeadCreature
        if type(self.undead_creatures) is not tuple or any(type(row) is not UndeadCreature for row in self.undead_creatures):
            raise TypeError('undeath requires exact immutable creature declarations')
        for row in self.undead_creatures:
            replace(row)
        if len({row.actor_id for row in self.undead_creatures}) != len(self.undead_creatures):
            raise ValueError('one undead creature declaration per actor')
        from towr.domain.pc_apparition_models import validate_apparition_scene
        from towr.domain.pc_throw_voice_models import validate_throw_voices
        validate_apparition_scene(self)
        validate_throw_voices(self,offset+3)
        from towr.domain.pc_necromancy_corpse_models import validate_necromancy_corpses
        validate_necromancy_corpses(self,offset+3)
        from towr.domain.pc_raise_dead_models import validate_raise_dead_scene
        validate_raise_dead_scene(self)
        from towr.domain.pc_necromancy_item_models import validate_necromancy_items
        validate_necromancy_items(self)
        from towr.domain.pc_seance_models import validate_late_necromancy_scene
        validate_late_necromancy_scene(self)
        from towr.domain.pc_spectral_steed_models import validate_spectral_scene
        validate_spectral_scene(self,offset+3)
        from towr.domain.pc_spatial_miscast_models import PcMiscastHazard
        if self.miscast_hazard is not None:
            if type(self.miscast_hazard) is not PcMiscastHazard:
                raise TypeError('Miscast Hazard requires its complete typed scene source')
            replace(self.miscast_hazard)
        from towr.domain.pc_miscast_object_models import PcMiscastSmallObject
        if type(self.miscast_small_objects) is not tuple or any(
                type(row) is not PcMiscastSmallObject for row in self.miscast_small_objects):
            raise TypeError('Miscast small objects require a finite immutable source')
        if len({row.id for row in self.miscast_small_objects}) != len(self.miscast_small_objects):
            raise ValueError('Miscast small object IDs must be unique')
        for row in self.miscast_small_objects:
            replace(row)
            if not -3 <= row.zone <= offset + 3:
                raise ValueError('Miscast small objects require actual ground Zones')
        from towr.domain.pc_daemon_rift_models import validate_daemon_rift_scene
        validate_daemon_rift_scene(self, offset + 3)
        from towr.domain.pc_fascinating_rift_models import validate_fascinating_rift_scene
        validate_fascinating_rift_scene(self, offset + 3)
        from towr.domain.pc_spell_recast_models import validate_spell_recast_scene
        validate_spell_recast_scene(self, offset + 3)
        from towr.domain.pc_arcane_spill_models import validate_arcane_spill_scene
        validate_arcane_spill_scene(self, offset + 3)
        from towr.domain.pc_feared_foe_models import validate_feared_foe_sources
        validate_feared_foe_sources(self.feared_foes)
        from towr.domain.pc_miscast_environment_models import validate_miscast_environment
        validate_miscast_environment(self,offset+3)
        from towr.domain.pc_social_illusion_models import validate_social_illusion_scene
        validate_social_illusion_scene(self,offset+3)
        from towr.domain.pc_pit_of_despair_models import validate_initial_pit_scene, validate_pit_deadline
        validate_initial_pit_scene(self.initial_pit_burials)
        validate_pit_deadline(self.pit_death_after_rounds)
        from towr.domain.pc_arcane_observation_models import validate_arcane_scene
        validate_arcane_scene(self, offset + 3)
        from towr.domain.pc_investigation_models import validate_investigation_scene
        validate_investigation_scene(self.investigation_opportunities,offset+3)
        from towr.domain.pc_distract_help_models import validate_distract_help_scene
        from towr.domain.pc_arcane_observation_help_models import validate_arcane_observation_help_scene
        from towr.domain.pc_help_models import validate_scene_help_turns
        from towr.domain.pc_control_help_models import validate_control_help_scene
        from towr.domain.pc_action_help_models import validate_action_help_scene
        from towr.domain.pc_hold_line_help_models import validate_hold_line_help_scene
        from towr.domain.pc_insight_help_models import validate_insight_help_scene
        from towr.domain.pc_move_quietly_help_models import validate_move_quietly_help_scene
        from towr.domain.pc_perception_help_models import validate_perception_help_scene
        from towr.domain.pc_scrutiny_help_models import validate_scrutiny_help_scene
        from towr.domain.pc_spite_bargain_help_models import validate_spite_bargain_help_scene
        distract_turns = validate_distract_help_scene(self.distract_help,self.distract_opportunities)
        validate_scrutiny_help_scene(self.scrutiny_help)
        validate_perception_help_scene(self.perception_help)
        validate_hold_line_help_scene(self.hold_line_help)
        validate_move_quietly_help_scene(self)
        validate_control_help_scene(self)
        validate_action_help_scene(self.action_help)
        insight_turns = validate_insight_help_scene(self)
        bargain_turns = validate_spite_bargain_help_scene(self)
        observation_turns = validate_arcane_observation_help_scene(self)
        validate_scene_help_turns(self.casting_help,self.medical_help,self.reload_help,self.aim_help,
            self.scrutiny_help,self.perception_help,self.hold_line_help,self.move_quietly_help,
            self.control_help,self.action_help,
            opportunity_turns=(*distract_turns,*insight_turns,*bargain_turns,*observation_turns))
        if any(not -3 <= zone <= offset+3 for row in self.chariot_crossings for zone in (row.from_zone,row.to_zone)):
            raise ValueError('chariot crossing must use actual ground Zones')
        for row in self.chariot_crossings:
            if not any(feature.difficult_terrain and feature.index in (row.from_zone,row.to_zone)
                    for feature in self.zone_features):
                raise ValueError('chariot control needs declared Difficult Terrain')
            if any({passage.first_zone,passage.second_zone} == {row.from_zone,row.to_zone}
                    for passage in self.short_size_passages):
                raise ValueError('a chariot cannot use a Short Size passage')
        if (len(set(self.short_size_passages)) != len(self.short_size_passages)
                or len({row.id for row in self.short_size_hiding}) != len(self.short_size_hiding)
                or any(not -3 <= row.first_zone < row.second_zone <= offset + 3 for row in self.short_size_passages)
                or any(not -3 <= row.zone <= offset + 3 for row in self.short_size_hiding)):
            raise ValueError('Short Size scene facts require unique reachable ground zones')
        if self.airspace is not None:
            if type(self.airspace) is not PcAirspaceSpec:
                raise TypeError('airspace requires its exact typed scene premise or None')
            replace(self.airspace)


@dataclass(frozen=True, slots=True)
class PcBattlefieldState:
    spatial: SpatialBattleState
    close_pairs: tuple[tuple[str, str], ...]
    air_to_ground: tuple[tuple[str, str], ...] = field(default=(), kw_only=True)
    swarm_actor_ids: tuple[str, ...] = field(default=(),kw_only=True)
    vehicle_swarm_actor_ids: tuple[str,...] = field(default=(),kw_only=True)
    dry_water_positions: tuple[tuple[str,str],...] = field(default=(),kw_only=True)

    def __post_init__(self) -> None:
        if type(self.spatial) is not SpatialBattleState:
            raise TypeError('battlefield requires a SpatialBattleState')
        # Keep the K1 placement/round/usage contract even for readmitted facts.
        replace(self.spatial)
        if (type(self.dry_water_positions) is not tuple or any(type(row) is not tuple or len(row)!=2
                or any(type(value) is not str or not value.strip() for value in row)
                or not self.spatial.graph.contains(row[1]) for row in self.dry_water_positions)
                or len({actor for actor,_ in self.dry_water_positions})!=len(self.dry_water_positions)):
            raise ValueError('dry water positions retain actual distinct body and Zone identities')
        _identifiers(self.swarm_actor_ids,'Swarm movement owners')
        _identifiers(self.vehicle_swarm_actor_ids,'Embarked Swarm movement owners')
        if not set(self.vehicle_swarm_actor_ids)<=set(self.swarm_actor_ids):
            raise ValueError('only an actual Swarm can embark as a vehicle crew')
        if type(self.air_to_ground) is not tuple:
            raise TypeError('airspace mapping must retain its source-ordered tuple')
        air_ids, ground_ids = [], []
        for pair in self.air_to_ground:
            if type(pair) is not tuple or len(pair) != 2:
                raise TypeError('airspace mapping requires exact air/ground Zone pairs')
            air, ground = pair
            _identifier(air, 'midair Zone'); _identifier(ground, 'ground Zone')
            if (not self.spatial.graph.contains(air) or not self.spatial.graph.contains(ground)
                    or not self.spatial.graph.are_adjacent(air, ground)):
                raise ValueError('each midair Zone must connect to its actual ground below')
            air_ids.append(air); ground_ids.append(ground)
        if (len(set(air_ids)) != len(air_ids) or len(set(ground_ids)) != len(ground_ids)
                or set(air_ids) & set(ground_ids)):
            raise ValueError('air/ground layers must be disjoint and map one-to-one')
        if type(self.close_pairs) is not tuple:
            raise TypeError('Close pairs must be a tuple')
        normalised = set()
        for pair in self.close_pairs:
            if type(pair) is not tuple or len(pair) != 2:
                raise TypeError('a Close pair must be a tuple of two actor IDs')
            first, second = pair
            _identifier(first, 'Close actor ID')
            _identifier(second, 'Close actor ID')
            if (self.spatial.placement_owner(first) != first
                    or self.spatial.placement_owner(second) != second):
                raise ValueError('Close relations require their actual movement owners')
            if first == second:
                raise ValueError('a Close pair must name two different actors')
            first_placement = self.spatial.placement_for(first)
            second_placement = self.spatial.placement_for(second)
            key = _close_key(first, second)
            if key in normalised:
                raise ValueError('Close pairs must be unique unordered links')
            first_zone = first_placement.zone_id
            second_zone = second_placement.zone_id
            if first_zone != second_zone and not self.spatial.graph.are_adjacent(
                    first_zone, second_zone):
                raise ValueError('Close actors must share a Zone or adjacent Zone edges')
            normalised.add(key)
        object.__setattr__(self, 'close_pairs', tuple(sorted(normalised)))


def initial_mounted_monster_aliases(source) -> tuple[AttachedEntityAlias,...]:
    from towr.domain.pc_mount_models import initial_pc_mounts, MONSTROSITY_MOUNTS
    from towr.domain.pc_companion_models import mount_companion_actor_id
    return tuple(AttachedEntityAlias(mount_companion_actor_id(row.actor_id),row.actor_id)
        for row in initial_pc_mounts(source) if row.mount in MONSTROSITY_MOUNTS)


def add_arriving_mount_aliases(field, actor, creature_source):
    from towr.domain.faith_creature_source_models import FullCreatureSource
    swarm=creature_source.definition.swarm if type(creature_source) is FullCreatureSource else creature_source.swarm
    if swarm is not None:
        field=replace(field,swarm_actor_ids=(*field.swarm_actor_ids,actor))
    from towr.domain.pc_mount_models import MONSTROSITY_MOUNTS, actor_source_mount
    from towr.domain.pc_companion_models import mount_companion_actor_id
    if actor_source_mount(creature_source) not in MONSTROSITY_MOUNTS:
        return field
    alias = AttachedEntityAlias(mount_companion_actor_id(actor),actor)
    return replace(field,spatial=replace(field.spatial,attached_aliases=(
        *field.spatial.attached_aliases,alias)))


def build_pc_battlefield(spec: PcBattlefieldSpec, party_ids: tuple[str, ...],
        enemy_ids: tuple[str, ...], arena_id: str, *,
        attached_aliases: tuple[AttachedEntityAlias,...]=()) -> PcBattlefieldState:
    """Place two explicitly clustered sides in one configured open line arena.

    Party starts at index0 and the opposition at0/1/2/3, with three Zones of
    margin at both ends. Stable arena-prefixed Zone IDs bind the generated graph
    to its scenario source; actual actor IDs are preserved unchanged.
    """
    if type(spec) is not PcBattlefieldSpec:
        raise TypeError('battlefield requires a PcBattlefieldSpec')
    replace(spec)
    _identifiers(party_ids, 'party actor IDs', nonempty=True)
    _identifiers(enemy_ids, 'enemy actor IDs', nonempty=True)
    if set(party_ids) & set(enemy_ids):
        raise ValueError('party and enemy actor IDs must be disjoint')
    _identifier(arena_id, 'arena ID')
    offset = _INITIAL_ZONE_OFFSETS[spec.initial_range]
    zone_ids = tuple(f'{arena_id}:zone:{index}' for index in range(-3, offset + 4))
    ground_edges = tuple(ZoneConnection(first, second) for first, second in zip(zone_ids, zone_ids[1:]))
    air_ids = tuple(f'{arena_id}:air:{index}' for index in range(-3, offset + 4)) if spec.airspace else ()
    mapping = tuple(zip(air_ids, zone_ids)) if air_ids else ()
    graph = ZoneGraph((*zone_ids, *air_ids), (*ground_edges,
        *(ZoneConnection(air, ground) for air, ground in mapping),
        *(ZoneConnection(first, second) for first, second in zip(air_ids, air_ids[1:]))))
    if spec.water is not None:
        spec.water.validate_geometry(graph)
        spec.water.validate_world(None if spec.faith_context is None else spec.faith_context.world)
        spec.water.validate_actors((*party_ids,*enemy_ids),offers=(
            () if spec.faith_context is None else spec.faith_context.miracle_offers))
    if spec.faith_context is not None and spec.faith_context.world is not None:
        world=spec.faith_context.world
        # Explicit world actors may be outside the battle. Their registry is
        # GM evidence, never permission to add a combat side, placement or turn.
        world.validate_scene(spec.faith_context.gm_confirmation_id,
            tuple(dict.fromkeys((*party_ids,*enemy_ids,*world.actor_ids))),graph.zone_ids,
            portal_scene=spec.faith_context.portal_scene)
    placements = tuple(
        SpatialEntityPlacement(actor_id, 'players_and_allies', f'{arena_id}:zone:0')
        for actor_id in party_ids) + tuple(
        SpatialEntityPlacement(actor_id, 'opposition', f'{arena_id}:zone:{offset}')
        for actor_id in enemy_ids)
    dry=() if spec.water is None else tuple((actor,row.zone_id) for row in spec.water.zones
        for actor in row.initial_dry_actor_ids)
    if not set(dry)<={(row.entity_id,row.zone_id) for row in placements}:
        raise ValueError('initial dry position must match its actual initial battlefield Zone')
    groups = ((party_ids + enemy_ids,) if spec.initial_range is RangedWeaponRange.CLOSE
        else (party_ids, enemy_ids))
    close_pairs = tuple(pair for group in groups for pair in combinations(group, 2))
    return PcBattlefieldState(SpatialBattleState(graph, placements, attached_aliases=attached_aliases),
        close_pairs, air_to_ground=mapping,dry_water_positions=dry)


def detach_battlefield_alias(field, rider):
    aliases = tuple(row for row in field.spatial.attached_aliases if row.owner_id != rider)
    return field if aliases == field.spatial.attached_aliases else replace(
        field,spatial=replace(field.spatial,attached_aliases=aliases))


def build_pc_initial_battlefield(source):
    """Canonical initial geometry, including all actual exceptional bodies."""
    field = build_pc_battlefield(source.battlefield,source.player_activation_order,
        source.enemy_activation_order,source.facts.zone_id,
        attached_aliases=initial_mounted_monster_aliases(source))
    from towr.domain.pc_vehicle_models import CombatVehicleKind
    return replace(field,swarm_actor_ids=tuple(row.state.actor_id for row in source.npc_sources
        if row.definition.swarm is not None),vehicle_swarm_actor_ids=tuple(row.driver_id for row in
        getattr(source.battlefield,'combat_vehicles',()) if row.kind is CombatVehicleKind.PUMP_WAGON))


def _state(value: PcBattlefieldState) -> None:
    if type(value) is not PcBattlefieldState:
        raise TypeError('battlefield requires a PcBattlefieldState')


def battlefield_is_midair(state: PcBattlefieldState, entity_or_zone: str, *, zone: bool = False) -> bool:
    """Query actual placement; an explicit Zone query avoids ID-name heuristics."""
    _state(state); _identifier(entity_or_zone, 'airspace query ID')
    if type(zone) is not bool:
        raise TypeError('airspace Zone-query selector must be an exact bool')
    if zone:
        zone_id = entity_or_zone
        if not state.spatial.graph.contains(zone_id):
            raise ValueError('airspace query requires an actual battlefield Zone')
    else:
        owner_id = state.spatial.placement_owner(entity_or_zone)
        placement = next((item for item in state.spatial.placements if item.entity_id == owner_id), None)
        if placement is not None:
            zone_id = placement.zone_id
        elif state.spatial.graph.contains(entity_or_zone):
            zone_id = entity_or_zone
        else:
            raise ValueError('airspace query requires an actual entity or Zone')
    return any(air == zone_id for air, _ in state.air_to_ground)


def battlefield_ground_below(state: PcBattlefieldState, zone_id: str) -> str:
    _state(state); _identifier(zone_id, 'falling source Zone')
    if not state.spatial.graph.contains(zone_id):
        raise ValueError('ground below requires an actual battlefield Zone')
    return next((ground for air, ground in state.air_to_ground if air == zone_id), zone_id)


def battlefield_range(state: PcBattlefieldState, first_id: str,
        second_id: str) -> RangedWeaponRange:
    """Read explicit Close first, then the graph distance; no transitive closure."""
    _state(state)
    _identifier(first_id, 'first actor ID')
    _identifier(second_id, 'second actor ID')
    first_id = state.spatial.placement_owner(first_id)
    second_id = state.spatial.placement_owner(second_id)
    first = state.spatial.placement_for(first_id)
    second = state.spatial.placement_for(second_id)
    if first_id == second_id or _close_key(first_id, second_id) in state.close_pairs:
        return RangedWeaponRange.CLOSE
    if first.zone_id == second.zone_id and any(actor in state.swarm_actor_ids and actor not in state.vehicle_swarm_actor_ids
            for actor in (first_id,second_id)):
        return RangedWeaponRange.CLOSE
    distance = _zone_distance(state.spatial.graph, first.zone_id, second.zone_id)
    if distance == 0:
        return RangedWeaponRange.SHORT
    if distance == 1:
        return RangedWeaponRange.MEDIUM
    if distance == 2:
        return RangedWeaponRange.LONG
    return RangedWeaponRange.EXTREME


def battlefield_nearby(state: PcBattlefieldState, actor_id: str,
        living_ids: tuple[str, ...]) -> tuple[str, ...]:
    """Return other living actors explicitly Close to the anchor, in caller order.

    The anchor may have just died: a hit's mandatory nearby effects still need
    the established position of that actor. This helper never invents liveness.
    """
    _state(state)
    _identifier(actor_id, 'nearby anchor ID')
    state.spatial.placement_for(actor_id)
    actor_id = state.spatial.placement_owner(actor_id)
    _identifiers(living_ids, 'living actor IDs')
    for living_id in living_ids:
        state.spatial.placement_for(living_id)
    return tuple(living_id for living_id in living_ids if state.spatial.placement_owner(living_id) != actor_id
        and battlefield_range(state,actor_id,living_id) is RangedWeaponRange.CLOSE)


def with_actor_placement(state: PcBattlefieldState, actor_id: str, zone_id: str,
        *, close_to_ids: tuple[str, ...] = ()) -> PcBattlefieldState:
    """Project chosen facts only; clear this actor's old links and set explicit ones.

    Conditions, movement availability, path length and costs are deliberately
    absent. The action owner must obtain the actual K1 result and preserve its
    usage/proof before accepting this projection as a battle transition.
    """
    _state(state)
    _identifier(actor_id, 'moving actor ID')
    _identifier(zone_id, 'destination Zone ID')
    if actor_id != state.spatial.placement_owner(actor_id):
        raise ValueError('attached body cannot move separately from its movement owner')
    state.spatial.placement_for(actor_id)
    if not state.spatial.graph.contains(zone_id):
        raise ValueError('destination is not a battlefield Zone')
    _identifiers(close_to_ids, 'new Close actor IDs')
    close_to_ids = tuple(dict.fromkeys(state.spatial.placement_owner(row) for row in close_to_ids))
    if actor_id in close_to_ids:
        raise ValueError('an actor cannot be Close to itself through a pair')
    for other_id in close_to_ids:
        state.spatial.placement_for(other_id)
    placements = tuple(replace(item, zone_id=zone_id) if item.entity_id == actor_id
        else item for item in state.spatial.placements)
    close_pairs = tuple(pair for pair in state.close_pairs if actor_id not in pair) + tuple(
        (actor_id, other_id) for other_id in close_to_ids)
    return replace(state, spatial=replace(state.spatial, placements=placements), close_pairs=close_pairs)
