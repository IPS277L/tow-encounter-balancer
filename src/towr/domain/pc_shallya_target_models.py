"""PG1.4 VII149 / accepted C59A: concrete Human mercy, never immunity.

The attack owner supplies ordered, actually legal victims for this weapon,
range and committed source. This query cannot manufacture another candidate,
change an explicit command or exclude collateral from an area effect.
"""
from towr.domain.talent_models import DeityId


def canonical_nonhuman_creature(source)->bool:
    """The actual canonical White Wolf packet, not an identifier heuristic."""
    from towr.domain.faith_creature_source_models import FullCreatureSource, validate_creature_source
    if type(source) is not FullCreatureSource: return False
    validate_creature_source(source)
    return source.white_wolf_abilities is not None


def pc_shallya_merciful_attacker(state, actor_id:str)->bool:
    """Current original or genuinely arrived GM source; no guessed birth ID."""
    from towr.domain.pc_actor_models import pc_actor_side, pc_companion
    pc_actor_side(state,actor_id)
    if pc_companion(state,actor_id) is not None:return False
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor_id) is not None:return False
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    arrival=pc_reinforcement(state,actor_id)
    if arrival is not None:
        from towr.domain.pc_raise_dead_models import RaisedSkeletonArrival
        from towr.domain.pc_daemon_rift_models import PcDaemonArrival
        if type(arrival.source.arrival) in (RaisedSkeletonArrival, PcDaemonArrival):return False
        spec=arrival.source.arrival.spec
        if canonical_nonhuman_creature(spec.npc):return False
        if spec.shallya_merciful is None:
            raise ValueError('Shallya target preference requires this actual reinforcement GM mercy classification')
        return spec.shallya_merciful
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    if context is None or context.shallya_merciful_actor_ids is None:
        raise ValueError('Shallya target preference requires the explicit initial GM merciful attacker list')
    return actor_id in context.shallya_merciful_actor_ids


def pc_shallya_favoured_target(state, actor_id:str)->bool:
    from towr.domain.pc_faith_models import actor_faith
    owner=actor_faith(state,actor_id)
    return (owner is not None and owner.observance.benefits_active
        and owner.observance.source.access.has_favour
        and owner.observance.source.access.deity is DeityId.SHALLYA)


def pc_shallya_preferred_targets(state, actor_id:str, candidate_ids:tuple[str,...])->tuple[str,...]:
    """Preserve actual order; prefer another victim only if one is legal now."""
    if type(candidate_ids) is not tuple:
        raise TypeError('Shallya preference retains an exact ordered legal candidate tuple')
    if any(type(actor) is not str or not actor.strip() for actor in candidate_ids):
        raise TypeError('Shallya preference retains actual nonempty victim identifiers')
    if len(set(candidate_ids))!=len(candidate_ids):
        raise ValueError('Shallya legal victims cannot repeat')
    from towr.domain.pc_actor_models import pc_actor_side
    pc_actor_side(state,actor_id)
    for candidate in candidate_ids:pc_actor_side(state,candidate)
    if not getattr(state,'faith_actors',()):return candidate_ids
    alternatives=tuple(candidate for candidate in candidate_ids if not pc_shallya_favoured_target(state,candidate))
    if not alternatives or len(alternatives)==len(candidate_ids):return candidate_ids
    return alternatives if pc_shallya_merciful_attacker(state,actor_id) else candidate_ids
