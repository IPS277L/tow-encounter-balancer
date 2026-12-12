"""Automatic selection of a real covered destination for Vanguard."""
from dataclasses import dataclass

from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_vanguard_models import VanguardMovement, actor_vanguard_movement
from towr.domain.turn_models import ManoeuvreKind


@dataclass(frozen=True, slots=True)
class VanguardHiding:
    movement: VanguardMovement
    route: tuple[str, ...]
    observer_ids: tuple[str, ...]

    @property
    def actor_id(self):
        return self.movement.actor_id

    @property
    def position_id(self):
        return 'vanguard:cover:'+self.route[-1]


def vanguard_hiding(state, actor, speed, used_positions):
    from towr.domain.pc_actor_models import pc_opponent_ids, pc_actor_injury
    from towr.domain.pc_aim_source_models import actor_awareness_profile
    from towr.domain.condition_models import Condition
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available, _ranges, _rank
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    from towr.domain.pc_scene_feature_models import scene_zone_features, scene_sight_clear
    from towr.domain.pc_water_movement_models import water_touches_route

    movement = actor_vanguard_movement(state,actor,ManoeuvreKind.MOVE_QUIETLY)
    if movement is None:
        return None
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    observers = tuple(enemy for enemy in pc_opponent_ids(state,actor)
        if not pc_actor_injury(state,enemy).conditions.has(Condition.DEFENCELESS)
        and scene_sight_clear(state,enemy,actor))
    if not observers or any(actor_awareness_profile(state,enemy) is None for enemy in observers):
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
    limit = speed.free_move_zone_limit + 1
    for current, route in routes:
        for zone in spatial.graph.adjacent_zone_ids(current):
            if zone == origin or zone in route:
                continue
            path = (*route,zone)
            if not battlefield_path_available(state,actor,path):
                continue
            if len(path) < limit:
                routes.append((zone,path))
                continue
            cover = scene_zone_features(state,zone)
            intent = VanguardHiding(movement,path,observers)
            if (cover is not None and (cover.cover or cover.concealment)
                    and intent.position_id not in used_positions and deviation(zone) <= deviation(origin)
                    and not pc_portal_touches_route(state,actor,path)
                    and not water_touches_route(state,actor,path)):
                choices.append(intent)
    return min(choices,key=lambda item: deviation(item.route[-1])) if choices else None
