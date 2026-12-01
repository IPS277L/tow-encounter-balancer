"""Actual Ranald session-start game, without a combat action or NPC Fate.

The GM supplies the already played game and session boundary. This prelude
binds them to the actual participating PC's acquired Prayer and Fate session;
no probability, artificial dice or new session is manufactured.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_fate_models import RanaldFateGrantResult
from towr.domain.faith_world_prayer_models import RanaldLuckResult,RanaldLuckHistory
from towr.domain.faith_prayer_test_models import _same

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def scenario_validate_initial_fate_credits(scenario)->None:
    """Bind historical spend-only gifts without inventing past observance.

    Acquisition and the actual already-won game remain required. Current
    suspension does not revoke a resource previously granted for this session.
    This source check never prepares native Faith (which readmits the scene).
    """
    from towr.domain.faith_battle_source_models import validate_faith_battle_source
    from towr.domain.faith_catalog import PrayerId
    from towr.domain.faith_world_context_models import FaithWorldContext
    from towr.domain.faith_world_models import RanaldGameOutcome,world_source
    from towr.domain.talent_actor_models import pc_talent_owner_facts
    from towr.domain.talent_models import DeityId
    context=None if scenario.battlefield is None else scenario.battlefield.faith_context
    world=None if context is None else context.world
    for member in scenario.party:
        if not member.fate.temporary_credits:continue
        if world is None or world.session_start is None:
            raise ValueError('initial temporary Fate requires its actual GM world session and won game')
        world_source(world,FaithWorldContext)
        session=world.session_start
        if set(session.pc_actor_ids)&set(scenario.npc_activation_order):
            raise ValueError('an actual NPC cannot borrow the world session PC role or Fate')
        if (member.actor_id not in session.pc_actor_ids or member.fate.session_id!=session.session_id):
            raise ValueError('initial temporary Fate belongs to this actual PC and Fate session')
        access=validate_faith_battle_source(member.talents,member.faith,
            owner_facts=pc_talent_owner_facts(member),caster_capable=member.wizard is not None)
        if access is None or access.deity is not DeityId.RANALD or PrayerId.RANALDS_LUCK not in access.prayers:
            raise ValueError('initial temporary Fate requires the actual acquired Ranald Prayer')
        for credit in member.fate.temporary_credits:
            game=next((game for game in world.ranald_games if game.id==credit.id),None)
            if (game is None or game.outcome is not RanaldGameOutcome.WON
                    or game.actor_id!=member.actor_id or game.session_id!=member.fate.session_id
                    or game.session_start_id!=session.id):
                raise ValueError('initial temporary Fate cannot borrow or invent a won session-start game')


def scenario_ranald_luck_results(scenario)->tuple[RanaldLuckResult,...]:
    from towr.domain.pc_faith_models import initial_pc_faith
    from towr.domain.faith_catalog import PrayerId
    context=None if scenario.battlefield is None else scenario.battlefield.faith_context
    world=None if context is None else context.world
    if world is None or world.session_start is None:return ()
    scenario_validate_initial_fate_credits(scenario)
    session=world.session_start
    if set(session.pc_actor_ids)&set(scenario.npc_activation_order):
        raise ValueError('an actual NPC cannot borrow the world session PC role or Fate')
    owners={row.actor_id:row for row in initial_pc_faith(scenario)}
    results=[]
    for game in world.ranald_games:
        if game.actor_id not in scenario.pc_activation_order:continue
        if scenario.participant(game.actor_id).fate.temporary_credits:continue
        actor=owners.get(game.actor_id)
        if actor is None or not actor.observance.benefits_active or PrayerId.RANALDS_LUCK not in actor.observance.source.access.prayers:
            continue
        if scenario.participant(game.actor_id).fate.session_id!=session.session_id:
            raise ValueError('the actual game belongs to a different PC Fate session')
        results.append(RanaldLuckResult(actor.observance,session,game))
    RanaldLuckHistory(tuple(results))
    return tuple(results)


def scenario_pc_fate_source(scenario,actor_id):
    """Initial resource budget from the same real game as the native prelude."""
    fate=scenario.participant(actor_id).fate
    if fate.temporary_credits:
        scenario_validate_initial_fate_credits(scenario)
        return fate
    result=next((row for row in scenario_ranald_luck_results(scenario) if row.game.actor_id==actor_id),None)
    return fate if result is None or result.grant is None else RanaldFateGrantResult(result,fate).state


@dataclass(frozen=True,slots=True)
class PcRanaldLuckPreludeProof:
    source:PcMeleeState
    results:tuple[RanaldLuckResult,...]=field(init=False)
    grants:tuple[RanaldFateGrantResult,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        if type(self.source) is not PcMeleeState:raise TypeError('Ranald prelude retains its full actual native before-frame')
        before=self.source
        validate_pc_melee_state_source(before)
        if (before.history or before.round_state.round_number!=1 or before.round_state.active_turn is not None
                or before.round_state.completed_turn_entity_ids or before.pending or before.pending_wound is not None):
            raise ValueError('the session-start game must precede actual combat events, not replay during a battle')
        context=None if before.source.battlefield is None else before.source.battlefield.faith_context
        world=None if context is None else context.world
        if world is None or world.session_start is None:
            raise ValueError('Ranald prelude needs the actual explicit GM world session-start boundary')
        results=scenario_ranald_luck_results(before.source)
        grants=tuple(RanaldFateGrantResult(luck,before.participant(luck.game.actor_id).fate)
            for luck in results if luck.grant is not None)
        if not results:raise ValueError('no actual participating acquired Ranald Prayer has a session-start game')
        RanaldLuckHistory(tuple(results))
        object.__setattr__(self,'results',tuple(results));object.__setattr__(self,'grants',tuple(grants))

    @property
    def id(self):return self.source.source.id+':faith:ranald-session-start'


def apply_pc_ranald_prelude(before,proof,updates):
    if type(proof) is not PcRanaldLuckPreludeProof or not _same(replace(proof),proof):
        raise TypeError('Ranald prelude requires its complete canonical actual game and Fate grants')
    if not _same(proof.source,before):raise ValueError('Ranald prelude replaced its actual preceding source')
    grants={row.previous_state.actor_id:row for row in proof.grants}
    updates['party']=tuple(replace(row,fate=grants[row.actor_id].state) if row.actor_id in grants else row
        for row in before.party)


def pc_ranald_fate_after_proof(actor_id,previous,proof):
    """Native resource-history replay; a game loss is still recorded once."""
    if type(proof) is not PcRanaldLuckPreludeProof:return previous
    grant=next((row for row in proof.grants if row.previous_state.actor_id==actor_id),None)
    if grant is None:return previous
    if not _same(grant.previous_state,previous):raise ValueError('Ranald credit must extend this actual PC Fate history')
    return grant.state


def expected_pc_ranald_prelude(state):
    if state.history or not scenario_ranald_luck_results(state.source):return None
    return PcRanaldLuckPreludeProof(state)
