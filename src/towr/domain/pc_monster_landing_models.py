"""Wound-triggered compulsory landing of actual Monstrosities (GM1.1 VII174/177/179/180)."""
from dataclasses import dataclass, replace

from towr.domain.pc_battlefield_models import PcBattlefieldState, battlefield_is_midair
from towr.domain.turn_models import CombatTurnStartResult


@dataclass(frozen=True, slots=True)
class PcMonsterFlightLoss:
    actor_id: str
    wound_index: int
    due_round: int

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise ValueError('flight loss requires its actual creature')
        if type(self.wound_index) is not int or self.wound_index < 0 or type(self.due_round) is not int or self.due_round < 1:
            raise ValueError('flight loss requires its actual Wound and next turn')


def _flight_source(definition):
    from towr.domain.brute_wound_models import brute_wound_source
    return definition.monstrosity or brute_wound_source(definition)


def monster_flight_losses_after(before, after):
    """Record changes at the canonical injury transition, including healing."""
    if (before.enemies is after.enemies and before.reinforcements is after.reinforcements
            and before.companions is after.companions):
        return before.monster_flight_losses
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_monster_regeneration_models import _next_turn_round
    sources = (*before.source.npc_sources, *(row.source.initial_snapshot for row in before.reinforcements),
        *(row.snapshot for row in before.companions if row.snapshot.definition.monstrosity is not None))
    rows = {row.actor_id: row for row in before.monster_flight_losses}
    for snapshot in sources:
        monster = _flight_source(snapshot.definition)
        if monster is None or monster.flight_lost_from_wounds is None:
            continue
        actor = snapshot.state.actor_id
        threshold = monster.flight_lost_from_wounds
        injury = pc_actor_injury(after, actor)
        if injury.defeated or injury.wounds < threshold:
            rows.pop(actor, None)
        else:
            previous = pc_actor_injury(before, actor)
            if previous.defeated or previous.wounds < threshold:
                rows[actor] = PcMonsterFlightLoss(actor, len(after.history)-1, _next_turn_round(before,flight_turn_actor(before,actor)))
    result = tuple(rows.values())
    return before.monster_flight_losses if result == before.monster_flight_losses else result


def validate_monster_flight_losses(state):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_actor_models import pc_actor_injury
    rows = state.monster_flight_losses
    if type(rows) is not tuple or any(type(row) is not PcMonsterFlightLoss for row in rows):
        raise TypeError('flight loss requires immutable typed sources')
    if len({row.actor_id for row in rows}) != len(rows):
        raise ValueError('flight loss cannot repeat a creature')
    for row in rows:
        replace(row)
        monster = _flight_source(pc_actor_npc_snapshot(state,row.actor_id).definition)
        injury = pc_actor_injury(state,row.actor_id)
        if (monster is None or monster.flight_lost_from_wounds is None or injury.defeated
                or injury.wounds < monster.flight_lost_from_wounds or row.wound_index >= len(state.history)):
            raise ValueError('flight loss requires its surviving wounded creature and accepted transition')
    sources = (*state.source.npc_sources, *(row.source.initial_snapshot for row in state.reinforcements),
        *(row.snapshot for row in state.companions if row.snapshot.definition.monstrosity is not None))
    for snapshot in sources:
        monster = _flight_source(snapshot.definition)
        if monster is None or monster.flight_lost_from_wounds is None:
            continue
        actor = snapshot.state.actor_id
        injury = pc_actor_injury(state,actor)
        if not injury.defeated and injury.wounds >= monster.flight_lost_from_wounds and not any(
                row.actor_id == actor for row in rows):
            raise ValueError('wounded flying Monstrosity requires its actual threshold crossing')


@dataclass(frozen=True, slots=True)
class PcMonsterLandingProof:
    loss: PcMonsterFlightLoss
    turn_start: CombatTurnStartResult
    history_index: int
    previous_battlefield: PcBattlefieldState
    battlefield: PcBattlefieldState

    @property
    def actor_id(self):
        return self.turn_start.turn.actor_id

    def __post_init__(self):
        from towr.domain.pc_companion_landing_models import _landing_battlefield, _turn_start
        replace(self.loss)
        _turn_start(self.turn_start)
        if (self.turn_start.turn.actor_id != self.actor_id or self.turn_start.state.round_number < self.loss.due_round
                or self.loss.actor_id not in (self.actor_id,self.actor_id+':mount')
                or type(self.history_index) is not int or self.history_index <= self.loss.wound_index
                or self.previous_battlefield.spatial.round_number != self.turn_start.state.round_number
                or self.battlefield != _landing_battlefield(self.previous_battlefield,self.actor_id)):
            raise ValueError('Monstrosity landing requires its actual next turn and one free movement')


def flight_turn_actor(state,actor):
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_mount_models import mounted_monster_body
    body = pc_companion(state,actor)
    return body.rider_id if body is not None and mounted_monster_body(state,body.rider_id) is not None else actor


def expected_monster_landing(state):
    turn = state.round_state.active_turn
    if (not state.monster_flight_losses or turn is None or state.battlefield is None
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):
        return None
    loss = next((row for row in state.monster_flight_losses if flight_turn_actor(state,row.actor_id) == turn.actor_id),None)
    if (loss is None or state.round_state.round_number < loss.due_round
            or not any(row.entity_id == turn.actor_id for row in state.battlefield.spatial.placements)
            or not battlefield_is_midair(state.battlefield,turn.actor_id)):
        return None
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    from towr.domain.pc_companion_landing_models import _landing_battlefield
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    for proof in reversed(state.history[loss.wound_index+1:]):
        start = pc_turn_start_evidence(pc_melee_proof_event(proof))
        if start is not None and start.turn.actor_id == turn.actor_id:
            return PcMonsterLandingProof(loss,start,len(state.history),state.battlefield,
                _landing_battlefield(state.battlefield,turn.actor_id))
    return None


def project_monster_landing(state, proof):
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    if type(proof) is not PcMonsterLandingProof or not _same(proof,expected_monster_landing(state)):
        raise ValueError('Monstrosity landing changed its actual Wound, clock or geometry')
    if pc_portal_touches_route(state,proof.actor_id,(proof.battlefield.spatial.placement_for(proof.actor_id).zone_id,)):
        raise ValueError('mandatory Monstrosity landing requires its actual Portal route')
    return dict(battlefield=proof.battlefield)
