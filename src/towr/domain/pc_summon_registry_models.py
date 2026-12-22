"""Typed actor membership for independently summoned NPC bodies.

The native Faith journal owns invocation order, payment and lifetime evidence.
These queries retain that source bank; physical presence grants no current
turn, action, mount relationship or Fate resource.
"""
from towr.domain.faith_summon_models import SummonedNpcState
from towr.domain.injury_models import injury_is_defeated
from towr.domain.turn_models import CombatSide


def pc_summon_bank(state) -> tuple[SummonedNpcState, ...]:
    # Component-only ordinary views may omit this disabled mechanism. The
    # complete public frame owner unconditionally requires its actual bank.
    rows = getattr(state,'summons',())
    if type(rows) is not tuple or any(type(row) is not SummonedNpcState for row in rows):
        raise TypeError('summoned actors require their exact immutable source-ordered bank')
    if not rows:
        return rows
    from towr.domain.pc_actor_models import _companions, _readmit_actor_summon
    originals = (*state.source.pc_activation_order, *state.source.npc_activation_order)
    from towr.domain.pc_reinforcement_models import pc_reinforcement_bank
    arrivals=pc_reinforcement_bank(state)
    arrival_sources={row.source.actor_id:row.source.initial_snapshot for row in arrivals}
    parents=(*originals,*arrival_sources)
    occupied = {*parents, *(row.snapshot.state.actor_id for row in _companions(state))}
    slots = set()
    for row in rows:
        _readmit_actor_summon(row)
        source = row.source
        if source.actor_id in occupied:
            raise ValueError('a summoned actor cannot alias an original, companion or another summon')
        occupied.add(source.actor_id)
        if source.summoner_id not in parents or source.prayer.activation.battle_id != state.source.id:
            raise ValueError('a summoned actor must retain its actual encounter and paid summoner')
        side = (CombatSide.PLAYERS_AND_ALLIES if source.summoner_id in state.source.pc_activation_order
            else arrival_sources[source.summoner_id].state.side if source.summoner_id in arrival_sources
            else next(original.state.side for original in state.source.npc_sources
                if original.state.actor_id == source.summoner_id))
        if row.snapshot.state.side is not side:
            raise ValueError('a summoned actor cannot replace its actual summoner side')
        activation = source.prayer.activation
        slot = (activation.battle_id, source.summoner_id, activation.activation_round,
            source.prayer.payment.slot.index)
        if slot in slots:
            raise ValueError('one actually paid Prayer slot cannot introduce several creatures')
        slots.add(slot)
    return rows


def pc_summon(state, actor: str) -> SummonedNpcState | None:
    if type(actor) is not str or not actor.strip():
        raise TypeError('summoned actor requires an exact nonempty identifier')
    return next((row for row in pc_summon_bank(state) if row.source.actor_id == actor), None)


def pc_summon_turn_eligible(state, actor: str) -> bool:
    row = pc_summon(state, actor)
    if row is None or row.vanished or injury_is_defeated(row.snapshot.state.injury):
        return False
    current = state.round_state.round_number
    if type(current) is not int:
        raise TypeError('a summoned actor turn requires its exact actual combat round')
    if current < 1:
        raise ValueError('a summoned actor turn requires a positive actual combat round')
    return row.source.first_turn_round <= current


def pc_creature_undead_status(state, actor: str) -> bool | None:
    """The paid full White Wolf source supplies its own creature nature."""
    from towr.domain.pc_brute_ability_models import actor_is_undead_warlord
    from towr.domain.pc_nehekharan_models import nehekharan_immortal
    from towr.domain.pc_vampire_models import actor_vampire
    if actor_is_undead_warlord(state,actor) or nehekharan_immortal(state,actor) or actor_vampire(state,actor):return True
    if pc_summon(state,actor) is not None:return False
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,actor) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile
        # A species can supply undeath itself. An explicit scene fact about
        # this individual also survives separation from its rider (PG VII145).
        if companion_profile(state,actor).undead:
            return True
        scene = state.source.battlefield
        context = None if scene is None else scene.faith_context
        return context is not None and context.undead_status(actor) is True
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.faith_creature_source_models import FullCreatureSource
    row=pc_reinforcement(state,actor)
    if row is not None:
        npc=row.source.npc
        if type(npc) is FullCreatureSource:
            return npc.undead
        from towr.domain.pc_daemon_rift_models import PcDaemonArrival
        from towr.domain.pc_whistleblower_models import WhistleblowerArrival
        if type(row.source.arrival) in (PcDaemonArrival,WhistleblowerArrival):
            return False
        return row.source.arrival.spec.undead
    from towr.domain.pc_necromancy_models import scene_undead_creature
    if scene_undead_creature(state.source.battlefield, actor) is not None:
        return True
    original = next((row for row in state.source.npc_sources if row.state.actor_id == actor), None)
    if original is not None:
        from towr.domain.monstrosity_models import MonstrosityReactionKind
        monster=original.definition.monstrosity
        if monster is not None and monster.reaction is MonstrosityReactionKind.UNDEAD:
            return True
        source = original.definition.generated_components
        if type(source) is FullCreatureSource:
            return source.undead
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    return None if context is None else context.undead_status(actor)
