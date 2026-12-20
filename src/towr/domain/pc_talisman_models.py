"""Read an actual active talisman from its immutable owner description."""
from towr.domain.talisman_models import TalismanKind, validate_talisman


def actor_talisman(state, actor):
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    actor = bilocation_body_owners(state).get(actor, actor)
    if actor in state.source.pc_activation_order:
        source = state.source.participant(actor).talisman
    elif pc_summon(state, actor) is not None:
        return None
    else:
        from towr.domain.pc_actor_models import pc_companion
        if pc_companion(state, actor) is not None:
            return None
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        source = getattr(pc_npc_creature_source(state, actor), 'talisman', None)
    validate_talisman(source)
    return source


def actor_has_talisman(state, actor, kind):
    source = actor_talisman(state, actor)
    return source is not None and source.kind is kind
