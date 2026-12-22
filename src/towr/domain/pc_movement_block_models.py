"""Actual route obstacles and enemy path IDs under explicit GM scene facts.

PG114 leaves physical within-Zone possibilities to the GM. Occupancy blocks
only under enemy_zone_blocking. Physical obstacles are independent scene facts.
"""
from towr.domain.pc_battlefield_models import battlefield_ground_below, battlefield_is_midair, battlefield_range
from towr.domain.pc_scene_feature_models import PcPhysicalObstacle
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


def pc_physical_path_blockers(state, actor, path, *, battlefield=None) -> tuple[PcPhysicalObstacle, ...]:
    """GM1.1 VII92: compare actual creature size; air passage needs its own fact."""
    source = state.source.battlefield
    if source is None or not source.physical_obstacles or not path:
        return ()
    if type(path) is not tuple or any(type(zone) is not str or not zone.strip() for zone in path):
        raise TypeError('physical obstacles require an exact ordered Zone route')
    current = state.battlefield if battlefield is None else battlefield
    if (current.spatial.graph, current.air_to_ground) != (state.battlefield.spatial.graph, state.battlefield.air_to_ground):
        raise ValueError('physical obstacles require the actual battlefield geometry')
    previous = current.spatial.placement_for(actor).zone_id
    prefix = state.source.facts.zone_id + ':zone:'
    from towr.domain.pc_monstrosity_models import effective_actor_monstrosity
    monster = effective_actor_monstrosity(state, actor)
    blockers = []
    for zone in path:
        if not current.spatial.graph.are_adjacent(previous, zone):
            raise ValueError('physical obstacles require a connected actual route')
        edge = {battlefield_ground_below(current, previous), battlefield_ground_below(current, zone)}
        airborne = battlefield_is_midair(current, previous, zone=True) and battlefield_is_midair(current, zone, zone=True)
        for row in source.physical_obstacles:
            if edge != {prefix + str(row.first_zone), prefix + str(row.second_zone)}:
                continue
            permitted = row.fly_over if airborne else monster is not None and row.size <= monster.size
            if not permitted:
                blockers.append(row)
        previous = zone
    return tuple(dict.fromkeys(blockers))


def pc_enemy_path_blockers(state,actor,path,*,battlefield=None):
    source=state.source.battlefield
    if source is None or not source.enemy_zone_blocking:return ()
    from towr.domain.pc_actor_models import pc_actor_side, pc_opponent_ids
    pc_actor_side(state, actor)
    if type(path) is not tuple or any(type(zone) is not str or not zone.strip() for zone in path):
        raise TypeError('enemy path blockers require the actual ordered Zone route')
    current=state.battlefield if battlefield is None else battlefield
    if not path:return ()  # No claimed within-Zone microscopic route.
    origin=current.spatial.placement_for(actor).zone_id
    previous=origin
    for zone in path:
        if not current.spatial.graph.contains(zone) or not current.spatial.graph.are_adjacent(previous,zone):
            raise ValueError('enemy path blockers cannot invent route geometry')
        previous=zone
    enemies=pc_opponent_ids(state, actor)
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    opposing = set(enemies)
    placed = {row.entity_id for row in current.spatial.placements}
    enemies = (*enemies, *(body for body,owner in bilocation_body_owners(state).items()
        if owner in opposing and body in placed))
    enemies = tuple(enemy for enemy in enemies if enemy not in current.swarm_actor_ids
        or enemy in current.vehicle_swarm_actor_ids)
    from towr.domain.pc_monstrosity_models import effective_actor_monstrosity
    monster = effective_actor_monstrosity(state,actor)
    if monster is not None:
        enemies = tuple(enemy for enemy in enemies if (other := effective_actor_monstrosity(state,enemy)) is not None
            and other.size >= monster.size)
    intermediates=set(path[:-1])
    return tuple(enemy for enemy in enemies
        if battlefield_range(current,actor,enemy) is RangedWeaponRange.CLOSE
        or current.spatial.placement_for(enemy).zone_id in intermediates)
