"""Automatic selection of a real covered destination for Move Quietly."""
from dataclasses import dataclass

from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_vanguard_models import VanguardMovement, actor_vanguard_movement
from towr.domain.turn_models import ManoeuvreKind


@dataclass(frozen=True, slots=True)
class CoveredHiding:
    actor_id: str
    route: tuple[str, ...]
    observer_ids: tuple[str, ...]
    movement: VanguardMovement | None
    zone_id: str

    @property
    def position_id(self):
        prefix = 'vanguard:cover:' if self.movement is not None else 'cover:'
        return prefix+self.zone_id


def covered_hiding(state, actor, speed, used_positions, *, ordinary_cover=False):
    from towr.domain.pc_actor_models import pc_opponent_ids, pc_actor_injury
    from towr.domain.pc_aim_source_models import actor_awareness_profile
    from towr.domain.condition_models import Condition
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available, _ranges, _rank
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    from towr.domain.pc_scene_feature_models import scene_zone_features, scene_sight_clear
    from towr.domain.pc_trained_pet_models import hunting_bird_available
    from towr.domain.pc_water_movement_models import water_touches_route
    from towr.domain.pc_my_will_be_done_models import my_will_manoeuvre_speed
    from towr.domain.movement_models import MovementSpeed

    movement = actor_vanguard_movement(state,actor,ManoeuvreKind.MOVE_QUIETLY)
    if movement is None and not ordinary_cover:
        return None
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    observers = tuple(enemy for enemy in pc_opponent_ids(state,actor)
        if not pc_actor_injury(state,enemy).conditions.has(Condition.DEFENCELESS)
        and (scene_sight_clear(state,enemy,actor) or hunting_bird_available(state,enemy,actor)))
    if not observers or any(actor_awareness_profile(state,enemy) is None and not hunting_bird_available(state,enemy,actor)
        for enemy in observers):
        return None

    low, high, _, _ = _ranges(state,actor)
    target_zone = spatial.placement_for(observers[0]).zone_id

    def deviation(zone):
        rank = _zone_distance(spatial.graph,zone,target_zone)+1
        if zone == target_zone and high is RangedWeaponRange.CLOSE:
            rank = 0
        return max(_rank(low)-rank,0,rank-_rank(high))

    routes = [(origin,())]
    choices = []
    limit = speed.free_move_zone_limit + int(movement is not None)
    if ordinary_cover and speed is not MovementSpeed.SLOW:
        local = CoveredHiding(actor,(),observers,None,origin)
        cover = scene_zone_features(state,origin)
        if cover is not None and (cover.cover or cover.concealment) and local.position_id not in used_positions:
            choices.append(local)
    for current, route in routes:
        for zone in spatial.graph.adjacent_zone_ids(current):
            if zone == origin or zone in route:
                continue
            path = (*route,zone)
            if not battlefield_path_available(state,actor,path):
                continue
            if len(path) < limit:
                routes.append((zone,path))
            if len(path) < limit and not ordinary_cover:
                continue
            cover = scene_zone_features(state,zone)
            extension = movement if len(path) > speed.free_move_zone_limit else None
            intent = CoveredHiding(actor,path,observers,extension,zone)
            if (cover is not None and (cover.cover or cover.concealment)
                    and intent.position_id not in used_positions and deviation(zone) <= deviation(origin)
                    and my_will_manoeuvre_speed(state,actor,speed,zone) is not MovementSpeed.SLOW
                    and not pc_portal_touches_route(state,actor,path)
                    and not water_touches_route(state,actor,path)):
                choices.append(intent)
    return min(choices,key=lambda item: deviation(item.zone_id)) if choices else None
