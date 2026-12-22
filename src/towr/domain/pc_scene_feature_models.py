"""Explicit line-arena GM features and pure PG115 queries, ADR-0140D.

Cover/concealment confirms impeded fire at occupants, not hidden status.
Visibility facts are directed; neither those facts nor a weapon erases Blinded.
Consumers only describe real geometry. Tests, movement and Conditions retain
their existing action owners.
"""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import DiceModifier, QualityModifier, Skill, TestQuality


SCENE_COVER_RULE_ID='RULE-COMBAT-013:cover-and-concealment'


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('scene visibility needs exact nonempty actor identifiers')


@dataclass(frozen=True,slots=True)
class PcZoneFeatures:
    index: int
    difficult_terrain: bool = False
    cover: bool = False
    concealment: bool = False
    underground_difficult_terrain: bool = False

    def __post_init__(self):
        if type(self.index) is not int:
            raise TypeError('scene Zone index must be an exact integer')
        for name in ('difficult_terrain','cover','concealment','underground_difficult_terrain'):
            if type(getattr(self,name)) is not bool:
                raise TypeError('scene Zone features require exact booleans')


@dataclass(frozen=True, slots=True)
class PcPhysicalObstacle:
    id: str
    first_zone: int
    second_zone: int
    size: int
    gm_confirmation_id: str
    fly_over: bool = False

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.id, self.gm_confirmation_id)):
            raise ValueError('physical obstacle requires its actual identifier and GM confirmation')
        if (type(self.first_zone) is not int or type(self.second_zone) is not int
                or self.second_zone != self.first_zone + 1):
            raise ValueError('physical obstacle requires adjacent ground indices in ascending order')
        if type(self.size) is not int or self.size < 1:
            raise ValueError('physical obstacle requires a positive confirmed size category')
        if type(self.fly_over) is not bool:
            raise TypeError('physical obstacle flight permission requires an exact GM boolean')


def validate_physical_obstacles(obstacles: tuple[PcPhysicalObstacle, ...], maximum_zone: int) -> None:
    if type(obstacles) is not tuple or any(type(row) is not PcPhysicalObstacle for row in obstacles):
        raise TypeError('physical obstacles require exact immutable typed GM facts')
    for row in obstacles:
        replace(row)
    if len({row.id for row in obstacles}) != len(obstacles):
        raise ValueError('physical obstacle IDs must be unique')
    if any(not -3 <= row.first_zone < row.second_zone <= maximum_zone for row in obstacles):
        raise ValueError('physical obstacles require actual ground Zones of the configured battlefield')


@dataclass(frozen=True,slots=True)
class PcVisibilityFact:
    observer_id: str
    target_id: str
    visible: bool

    def __post_init__(self):
        _id(self.observer_id);_id(self.target_id)
        if self.observer_id==self.target_id:
            raise ValueError('scene visibility must refer to two distinct actors')
        if type(self.visible) is not bool:
            raise TypeError('scene visibility requires an exact bool')


def validate_scene_feature_source(features,visibility,darkness,initial_range):
    for values,cls in ((features,PcZoneFeatures),(visibility,PcVisibilityFact)):
        if type(values) is not tuple or any(type(value) is not cls for value in values):
            raise TypeError('scene features require exact ordered tuples of typed facts')
        for value in values:replace(value)
    if type(darkness) is not bool:
        raise TypeError('scene darkness requires an exact bool')
    from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS
    offset=_INITIAL_ZONE_OFFSETS[initial_range]
    if any(not -3<=feature.index<=offset+3 for feature in features):
        raise ValueError('scene feature Zone must exist in the actual configured line')
    if len({feature.index for feature in features})!=len(features):
        raise ValueError('scene feature Zones must be unique')
    if len({(fact.observer_id,fact.target_id) for fact in visibility})!=len(visibility):
        raise ValueError('directed scene visibility facts must be unique')


def validate_scene_visibility_actors(spec,actor_ids):
    if spec is None:return
    from towr.domain.pc_battlefield_models import PcBattlefieldSpec
    if type(spec) is not PcBattlefieldSpec:
        raise TypeError('scene visibility needs the exact battlefield source')
    replace(spec)
    known=set(actor_ids)
    from towr.domain.pc_trained_pet_models import TrainedPetKind
    bird_ids={row.actor_id for row in spec.trained_pets if row.owner_id in known
        and row.kind is TrainedPetKind.HUNTING_BIRD}
    if any(fact.observer_id not in known|bird_ids or fact.target_id not in known for fact in spec.visibility):
        raise ValueError('scene visibility requires actual actors at every admitted NPC count')
    if not set(spec.beasts_and_monsters) <= known:
        raise ValueError('Distract scene facts require actual actors at every admitted NPC count')

    from towr.domain.distraction_models import GroupDistractOpportunity
    offers = () if spec.faith_context is None else spec.faith_context.miracle_offers
    for opportunity in spec.distract_opportunities:
        if opportunity.actor_id not in known:
            raise ValueError('Distract scene facts require actual actors at every admitted NPC count')
        if type(opportunity) is GroupDistractOpportunity:
            if any(member.target_id not in known for member in opportunity.audience):
                raise ValueError('Distract audience requires actual actors at every admitted NPC count')
        elif opportunity.target_id is not None and opportunity.target_id not in known:
            raise ValueError('Distract scene facts require actual actors at every admitted NPC count')
        elif opportunity.target_source is not None:
            opportunity.target_source.validate_actors(known)
            opportunity.target_source.validate_offers(offers)


def scene_zone_features(state,zone_id):
    """Combine the scene and active effects in this ground Zone."""
    _id(zone_id)
    spec=state.source.battlefield
    if spec is None:return None
    feature = next((feature for feature in spec.zone_features
        if f'{state.source.facts.zone_id}:zone:{feature.index}'==zone_id),None)
    difficult,cover=scene_magical_terrain(state,zone_id)
    difficult=difficult or feature is not None and feature.underground_difficult_terrain
    from towr.domain.pc_taal_priest_models import wilderness_zone
    wilderness=wilderness_zone(state,zone_id)
    difficult=difficult or wilderness is not None and (wilderness.woodland_difficult_terrain
        or wilderness.ruins_difficult_terrain or wilderness.vertical_difficult_terrain)
    if not (difficult or cover):
        return feature
    if feature is None:
        return PcZoneFeatures(int(zone_id.rsplit(':',1)[1]),difficult,cover)
    return replace(feature,difficult_terrain=feature.difficult_terrain or difficult,cover=feature.cover or cover)


def scene_magical_terrain(state,zone_id,*,actor=None):
    """Keep independent magically created difficulty and cover distinct."""
    spec=state.source.battlefield
    from towr.domain.pc_necromancy_battlefield_models import dwellers_in_zone
    from towr.domain.pc_npc_dwellers_models import npc_dwellers_in_zone
    from towr.domain.pc_troll_hag_models import whirlpool_in_zone,whirlpool_route_in_zone
    whirlpool=whirlpool_in_zone(state,zone_id) if actor is None else whirlpool_route_in_zone(state,actor,zone_id)
    difficult = bool(dwellers_in_zone(state,zone_id) or npc_dwellers_in_zone(state,zone_id) or whirlpool)
    cover = False
    from towr.domain.pc_earth_spirit_models import EarthSpiritOrderKind, live_earth_spirits
    if spec.earth_spirit_orders:
        effects = {row.order.kind for row in live_earth_spirits(state) if row.zone_id == zone_id and row.order is not None}
        difficult = difficult or EarthSpiritOrderKind.DIFFICULT_TERRAIN in effects
        cover = EarthSpiritOrderKind.COVER in effects
    return difficult,cover


@dataclass(frozen=True,slots=True)
class PcSceneAttackVisibility:
    actor_id: str
    target_id: str
    target_zone_id: str | None
    visible: bool
    cover: bool
    concealment: bool
    modifiers: tuple[DiceModifier,...]
    column_blocks_attack: bool = False
    known_column_shot: bool = False
    arcane_sight_obstruction: str | None = None


def scene_sight_clear(state, observer, target, *, ignore_column=False):
    """Check line of sight independently of the observer's awareness or Attack Skill."""
    if observer == target:
        return True
    spec = state.source.battlefield
    if spec is None:
        return True
    fact = next((row for row in spec.visibility if row.observer_id == observer
        and row.target_id == target), None)
    if fact is not None and not fact.visible:
        return False
    from towr.domain.pc_actor_models import pc_spatial_actor_id
    spatial_observer = pc_spatial_actor_id(state,observer)
    spatial_target = pc_spatial_actor_id(state,target)
    if spatial_observer != observer or spatial_target != target:
        shared = next((row for row in spec.visibility if row.observer_id == spatial_observer
            and row.target_id == spatial_target), None)
        if shared is not None and not shared.visible:
            return False
    if not ignore_column and spec.crystal_columns:
        from towr.domain.pc_spatial_illusion_models import columns_between
        spatial = state.battlefield.spatial
        if columns_between(state,spatial.placement_for(spatial_observer).zone_id,
                spatial.placement_for(spatial_target).zone_id):
            return False
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_sunlight_blindness_models import scene_dark_for
    zone = state.battlefield.spatial.placement_for(spatial_target).zone_id
    if not scene_dark_for(state,observer,zone):
        return True
    return _darkness_allows_sight(state,observer,battlefield_range(
        state.battlefield,spatial_observer,spatial_target))


def scene_light_allows_sight(state, observer, target_zone_id, distance):
    from towr.domain.pc_sunlight_blindness_models import scene_dark_for
    return not scene_dark_for(state,observer,target_zone_id) or _darkness_allows_sight(state,observer,distance)


def _darkness_allows_sight(state, observer, distance):
    if distance is RangedWeaponRange.EXTREME:
        return False
    if distance is RangedWeaponRange.LONG:
        from towr.domain.talent_actor_models import actor_has_talent
        from towr.domain.talent_catalog import TalentId
        return actor_has_talent(state, observer, TalentId.NIGHT_DWELLER)
    return True


def scene_target_hidden(state, observer, target):
    from towr.domain.pc_perception_models import pc_perception_target_hidden
    from towr.domain.pc_short_size_hiding import hidden_from_short_size
    return (pc_perception_target_hidden(state, observer, target)
        or hidden_from_short_size(state, target, observer))


def scene_attack_visibility(state,actor,target,skill,*,check_arcane_sight=True):
    """Read actual placements and source facts without changing awareness."""
    _id(actor);_id(target)
    if type(skill) is not Skill:
        raise TypeError('scene attack visibility requires the actual typed Skill')
    from towr.domain.pc_actor_models import pc_actor_side, pc_actor_injury, pc_spatial_actor_id
    pc_actor_side(state, actor); pc_actor_side(state, target)
    if actor==target:
        raise ValueError('scene attack visibility requires two actual encounter actors')
    ranged=skill in (Skill.SHOOTING,Skill.THROWING)
    conditions=pc_actor_injury(state, actor).conditions
    from towr.domain.pc_arcane_sight_models import pc_arcane_sight
    arcane_sight = pc_arcane_sight(state,actor) if ranged and check_arcane_sight else None
    cannot_see = ranged and (conditions.has(Condition.BLINDED) or arcane_sight is not None)
    visible=(not cannot_see
        and scene_sight_clear(state,actor,target) and not scene_target_hidden(state,actor,target))
    zone=None;cover=concealment=False
    spec=state.source.battlefield
    if spec is not None:
        battlefield=state.battlefield
        spatial_actor=pc_spatial_actor_id(state,actor)
        spatial_target=pc_spatial_actor_id(state,target)
        zone=battlefield.spatial.placement_for(spatial_target).zone_id
        feature=scene_zone_features(state,zone)
        cover=feature.cover if feature else False
        concealment=feature.concealment if feature else False
        if ranged:
            from towr.domain.pc_vehicle_models import vehicle_passenger_cover
            cover=cover or vehicle_passenger_cover(state,actor,target)
        if ranged and not (cover and concealment):
            from towr.domain.pc_elemental_weather_models import storm_cover
            ward = storm_cover(state,battlefield.spatial.placement_for(spatial_actor).zone_id,zone)
            cover,concealment = cover or ward,concealment or ward
    modifiers=(DiceModifier(SCENE_COVER_RULE_ID,-1),) if ranged and (cover or concealment) else ()
    blocked = known_shot = False
    if spec is not None and spec.crystal_columns:
        from towr.domain.pc_spatial_illusion_models import columns_between
        columns = columns_between(state,battlefield.spatial.placement_for(spatial_actor).zone_id,zone)
        known_shot = (bool(columns) and ranged and not conditions.has(Condition.BLINDED)
            and scene_sight_clear(state,actor,target,ignore_column=True)
            and not scene_target_hidden(state,actor,target)
            and all((actor,target) in fact.known_shots for fact in columns))
        blocked = bool(columns) and not known_shot
    return PcSceneAttackVisibility(actor,target,zone,visible,cover,concealment,modifiers,blocked,known_shot,
        None if arcane_sight is None else arcane_sight.rule_id)


def unseen_attack_quality(visibility):
    from towr.domain.pc_spatial_illusion_models import COLUMN_RULE_ID

    rule = (COLUMN_RULE_ID if visibility.known_column_shot
        else visibility.arcane_sight_obstruction or 'RULE-HEALTH-008:blinded')
    return QualityModifier(rule,TestQuality.GRIM)


def difficult_terrain_crossed(state,actor,before,path,*,moved,move_carefully=False,flying=False):
    """Describe the real frozen route; no bypass can be invented by a flag.

    ``moved`` also covers actual repositioning inside one Zone, whose route is
    empty. Ground features at departure and arrival both belong to that move.
    The caller owns its movement proof and the ensuing K1 Athletics Test.
    """
    from towr.domain.pc_battlefield_models import PcBattlefieldState,battlefield_is_midair
    from towr.domain.pc_mount_models import actor_can_fly as mounted_can_fly
    from towr.domain.turn_models import CombatActionKind,ManoeuvreKind
    _id(actor)
    if type(before) is not PcBattlefieldState:
        raise TypeError('terrain crossing requires the frozen actual battlefield')
    replace(before)
    from towr.domain.pc_actor_models import pc_actor_side
    pc_actor_side(state, actor)
    for flag in (moved,move_carefully,flying):
        if type(flag) is not bool:
            raise TypeError('terrain crossing uses exact movement facts')
    if type(path) is not tuple or any(type(zone) is not str or not zone.strip() for zone in path):
        raise TypeError('terrain crossing requires its actual ordered Zone path')
    if state.battlefield is None or (before.spatial.graph,before.air_to_ground)!=(
            state.battlefield.spatial.graph,state.battlefield.air_to_ground):
        raise ValueError('terrain crossing cannot replace the configured geometry')
    origin=before.spatial.placement_for(actor).zone_id
    previous=origin
    for zone in path:
        if not before.spatial.graph.contains(zone) or not before.spatial.graph.are_adjacent(previous,zone):
            raise ValueError('terrain crossing requires a connected actual movement route')
        previous=zone
    if path and not moved:
        raise ValueError('a route cannot claim no movement')
    if move_carefully:
        turn=state.round_state.active_turn
        if turn is None or turn.actor_id!=actor or not turn.action_slots or (
                turn.action_slots[-1].declaration.kind is not CombatActionKind.MANOEUVRE
                or turn.action_slots[-1].declaration.manoeuvre is not ManoeuvreKind.MOVE_CAREFULLY):
            raise ValueError('terrain bypass requires the real Move Carefully action')
    if flying and (not mounted_can_fly(state,actor) or not any(
            battlefield_is_midair(before,zone,zone=True) for zone in (origin,*path))):
        raise ValueError('terrain flight bypass requires the actual aerial movement')
    from towr.domain.pc_talisman_models import actor_has_talisman
    from towr.domain.talisman_models import TalismanKind
    from towr.domain.pc_mount_models import pc_is_mounted
    if not moved or move_carefully or flying or (actor_has_talisman(state, actor, TalismanKind.RUNIC_PASSKEY)
            and not pc_is_mounted(state,actor)):
        return ()
    from towr.domain.pc_prayer_terrain_models import pc_prayer_terrain_difficult
    from towr.domain.pc_taal_priest_models import (
        wilderness_zone,wilderness_static_terrain_ignored,innate_tanglefoot_difficult,
    )
    from towr.domain.pc_mount_models import actor_has_scitter_scatter
    def difficult(zone):
        wilderness=wilderness_zone(state,zone)
        static=next((feature for feature in state.source.battlefield.zone_features
            if zone==f'{state.source.facts.zone_id}:zone:{feature.index}'),None)
        woodland_difficulty=(wilderness is not None and wilderness.woodland_difficult_terrain
            and not wilderness_static_terrain_ignored(state,actor,wilderness,woodland_cause=True))
        other_difficulty=(static is not None and static.difficult_terrain
            and not wilderness_static_terrain_ignored(state,actor,wilderness,woodland_cause=False))
        from towr.domain.pc_npc_psychology_models import actor_npc_support
        underground_difficulty=(static is not None and static.underground_difficult_terrain
            and (pc_is_mounted(state,actor) or not getattr(actor_npc_support(state,actor),'down_in_the_dark',False)))
        climbing_difficulty=(wilderness is not None and (wilderness.ruins_difficult_terrain
            or wilderness.vertical_difficult_terrain) and not actor_has_scitter_scatter(state,actor))
        return (woodland_difficulty or other_difficulty or underground_difficulty or climbing_difficulty or scene_magical_terrain(state,zone,actor=actor)[0]
            or pc_prayer_terrain_difficult(state,actor,zone) or innate_tanglefoot_difficult(state,actor,zone))
    return tuple(dict.fromkeys(zone for zone in (origin,*path)
        if not battlefield_is_midair(before,zone,zone=True)
        and difficult(zone)))
