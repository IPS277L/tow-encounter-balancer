"""Native Daemon Rift manifestation, action timing and return (PG1.4 VIII159)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.faith_creature_source_models import CreatureSource, initial_creature_snapshot
from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide
from towr.domain.miscast_effect_models import (
    MiscastDaemonInitialCourse, MiscastDaemonReturnTrigger, MiscastDaemonRiftRequest, MiscastDaemonRiftResult,
)
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.npc_roster_models import NpcParticipantSnapshot
from towr.domain.spatial_models import SpatialEntityPlacement
from towr.domain.turn_models import CombatRoundState, CombatSide, CombatTurnParticipant

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState


@dataclass(frozen=True, slots=True)
class PcDaemonRift:
    caster_id: str
    gm_confirmation_id: str
    npc: CreatureSource
    zone: int
    course: MiscastDaemonInitialCourse
    profile_defeat_disposition: NpcDefeatDisposition
    manifestation_defeat_disposition: NpcDefeatDisposition
    close_actor_ids: tuple[str, ...] = ()
    portal_sides: tuple[MiraclePortalSide, ...] = ()

    def __post_init__(self):
        from towr.domain.faith_creature_source_models import _id
        from towr.domain.pc_reinforcement_arrival_models import validate_reinforcement_creature_execution_source
        from towr.domain.talent_catalog import TalentId

        _id(self.caster_id, 'Daemon Rift caster')
        _id(self.gm_confirmation_id, 'Daemon Rift confirmation')
        if type(self.zone) is not int or type(self.course) is not MiscastDaemonInitialCourse:
            raise TypeError('Daemon Rift requires its actual zone and declared course')
        if any(type(outcome) is not NpcDefeatDisposition
                or outcome not in (NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT)
                for outcome in (self.profile_defeat_disposition, self.manifestation_defeat_disposition)):
            raise ValueError('Daemon Rift requires the GM outcomes for defeating the daemon and its opponents')
        if (type(self.close_actor_ids) is not tuple
                or len(set(self.close_actor_ids)) != len(self.close_actor_ids)):
            raise ValueError('Daemon Rift requires distinct immutable Close witnesses')
        for actor in self.close_actor_ids:
            _id(actor, 'Daemon Rift Close actor')
        if type(self.portal_sides) is not tuple or any(type(row) is not MiraclePortalSide for row in self.portal_sides):
            raise TypeError('Daemon Rift requires complete Portal side facts')
        if len({row.boundary_id for row in self.portal_sides}) != len(self.portal_sides):
            raise ValueError('Daemon Rift cannot repeat a Portal boundary')
        for row in self.portal_sides:
            replace(row)
        validate_reinforcement_creature_execution_source(self.npc)
        # Faith arrivals need a separate source of religious obligations.
        from towr.domain.generated_npc_models import GeneratedNpc
        if type(self.npc) is GeneratedNpc and (self.npc.mount is not None
                or any(row.id is TalentId.FAITH for row in self.npc.talents)):
            raise ValueError('Daemon Rift declares a single creature with no independent rider or Faith source')


def validate_daemon_rift_scene(scene, last_zone):
    rows = scene.daemon_rifts
    if type(rows) is not tuple or any(type(row) is not PcDaemonRift for row in rows):
        raise TypeError('Daemon Rift requires immutable GM declarations')
    if len({row.caster_id for row in rows}) != len(rows):
        raise ValueError('Daemon Rift requires one declaration per caster')
    portal = None if scene.faith_context is None else scene.faith_context.portal_scene
    for row in rows:
        replace(row)
        if not -3 <= row.zone <= last_zone:
            raise ValueError('Daemon Rift requires an actual ground Zone')
        if portal is None and row.portal_sides:
            raise ValueError('Daemon Rift cannot declare a side without a Portal scene')


def validate_daemon_rift_actors(scene, actors):
    if scene is None or not scene.daemon_rifts:
        return
    roster = frozenset(actors)
    if any(row.caster_id not in roster or not set(row.close_actor_ids) <= roster for row in scene.daemon_rifts):
        raise ValueError('Daemon Rift requires an actual initial caster and confirmed Close participants')


def daemon_rift_declaration(state, caster):
    scene = state.source.battlefield
    return None if scene is None else next((row for row in scene.daemon_rifts if row.caster_id == caster), None)


@dataclass(frozen=True, slots=True)
class PcDaemonArrival:
    result: MiscastDaemonRiftResult
    declaration: PcDaemonRift
    battle_id: str
    battlefield: PcBattlefieldState
    battlefield_after: PcBattlefieldState
    initial_snapshot: NpcParticipantSnapshot
    initial_placement: SpatialEntityPlacement
    clock_after: CombatRoundState

    def __post_init__(self):
        if (type(self.result) is not MiscastDaemonRiftResult or type(self.declaration) is not PcDaemonRift
                or type(self.initial_snapshot) is not NpcParticipantSnapshot
                or type(self.initial_placement) is not SpatialEntityPlacement):
            raise TypeError('Daemon arrival requires its exact roll, scene declaration and body')
        if (self.result.caster_id != self.declaration.caster_id
                or self.summoner_id != self.result.daemon_manifestation.rift_anchor_target_id
                or self.initial_snapshot.state.actor_id != self.actor_id
                or self.initial_snapshot.state.side.value != self.initial_placement.side_id
                or self.battlefield_after.spatial.placement_for(self.actor_id) != self.initial_placement
                or self.clock_after.round_number != self.round_number):
            raise ValueError('Daemon arrival changed its actual caster, body, placement or clock')

    @property
    def actor_id(self):
        return self.initial_placement.entity_id

    @property
    def summoner_id(self):
        return self.result.caster_id

    @property
    def npc(self):
        return self.declaration.npc

    @property
    def round_number(self):
        return self.battlefield.spatial.round_number

    @property
    def first_turn_round(self):
        return self.round_number + int(all(row.entity_id != self.actor_id for row in self.clock_after.participants))

    @property
    def undead_mind(self):
        return None

    @property
    def undead_form(self):
        return None


def _arrival_clock(clock, actor, side, course):
    if course is MiscastDaemonInitialCourse.FLEE_AND_PLOT:
        return clock
    turn = clock.active_turn
    priority = clock.opening_priority_entity_ids
    if turn is not None and turn.side is not side and turn.actor_id not in priority:
        if clock.side_order.index(side) < clock.side_order.index(turn.side):
            return clock
    if turn is None and not any(clock.participant_for(entity).side is side
            for entity in clock.next_turn_entity_ids):
        progressed = tuple(row.side for row in clock.participants if row.entity_id in clock.completed_turn_entity_ids
            and row.entity_id not in priority)
        if any(clock.side_order.index(acted) > clock.side_order.index(side) for acted in progressed):
            return clock
    return replace(clock, participants=(*clock.participants, CombatTurnParticipant(actor, side)))


def build_daemon_arrival(state, task):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_reinforcement_arrival_models import _actors
    from towr.rules.miscast_effect_resolution import resolve_daemon_rift

    declaration = daemon_rift_declaration(state, task.target_id)
    roll = state.magic_pending.miscast_roll
    result = resolve_daemon_rift(MiscastDaemonRiftRequest(task.id,
        replace(roll.effect_request, target_id=task.target_id), roll.state))
    field = state.battlefield
    actor = result.daemon_manifestation.resolution_id + ':actor'
    if actor in _actors(state) or any(row.entity_id == actor for row in field.spatial.placements):
        raise ValueError('Daemon Rift cannot replace an actual actor or marker')
    side = (CombatSide.OPPOSITION if pc_actor_side(state, task.target_id) is CombatSide.PLAYERS_AND_ALLIES
        else CombatSide.PLAYERS_AND_ALLIES)
    zone = ground_zone_id(state, declaration.zone)
    placement = SpatialEntityPlacement(actor, side.value, zone)
    close = tuple((actor, row.entity_id) for row in field.spatial.placements
        if row.zone_id == zone and row.entity_id in declaration.close_actor_ids)
    after = replace(field, spatial=replace(field.spatial, placements=(*field.spatial.placements, placement)),
        close_pairs=(*field.close_pairs, *close))
    from towr.domain.pc_battlefield_models import add_arriving_mount_aliases
    after = add_arriving_mount_aliases(after,actor,declaration.npc)
    arrival = PcDaemonArrival(result, declaration, state.source.id, field, after,
        initial_creature_snapshot(declaration.npc, actor, side), placement,
        _arrival_clock(state.round_state, actor, side, declaration.course))
    daemon_portal_sides(arrival, state.source.battlefield.faith_context)
    return arrival


def daemon_arrival_from_proof(proof):
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_models import PcMagicEffectProof

    return proof.result if (type(proof) is PcMagicEffectProof and proof.task.kind is PcMagicTaskKind.MISCAST_DAEMON
        and type(proof.result) is PcDaemonArrival) else None


def daemon_portal_sides(arrival, context):
    from towr.domain.faith_portal_scene_models import PortalActorSideFact

    scene = None if context is None else context.portal_scene
    supplied = {row.boundary_id: row.side for row in arrival.declaration.portal_sides}
    zone = arrival.initial_placement.zone_id
    relevant = () if scene is None else tuple(
        row.shape.boundary_id for row in scene.boundaries if zone in row.shape.zone_ids)
    if set(supplied) != set(relevant):
        raise ValueError('Daemon Rift arrival requires its applicable Portal sides')
    return tuple(PortalActorSideFact(arrival.actor_id + ':arrival-side:' + boundary,
        context.gm_confirmation_id, boundary, arrival.actor_id, zone, supplied[boundary]) for boundary in relevant)


@dataclass(frozen=True, slots=True)
class PcDaemonDeparture:
    actor_id: str
    manifestation_id: str
    cause: MiscastDaemonInitialCourse | MiscastDaemonReturnTrigger

    @property
    def id(self):
        return self.manifestation_id + ':departure'


def expected_daemon_departure(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_magic_minion_models import expected_magic_minion_ack

    scene = state.source.battlefield
    if (scene is None or not scene.daemon_rifts or not state.reinforcements or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or expected_magic_minion_ack(state) is not None):
        return None
    for row in state.reinforcements:
        arrival = row.source.arrival
        if row.departed or type(arrival) is not PcDaemonArrival:
            continue
        actor, caster = row.source.actor_id, row.source.summoner_id
        if _confirmed_dead(state, caster, pc_actor_injury(state, caster)):
            cause = MiscastDaemonReturnTrigger.CASTER_DESTROYED
        elif _confirmed_dead(state, actor, row.snapshot.state.injury):
            cause = MiscastDaemonReturnTrigger.DAEMON_DESTROYED
        elif arrival.declaration.course is MiscastDaemonInitialCourse.FLEE_AND_PLOT:
            cause = MiscastDaemonInitialCourse.FLEE_AND_PLOT
        else:
            continue
        return PcDaemonDeparture(actor, arrival.result.daemon_manifestation.resolution_id, cause)
    return None


def project_daemon_departure(state, proof):
    from towr.domain.pc_summon_models import summon_expired_battlefield
    from towr.domain._pc_warped_form_projection import _exclude

    clock = state.round_state
    if clock.active_turn is not None and clock.active_turn.actor_id == proof.actor_id:
        clock = replace(clock, active_turn=None)
    return dict(round_state=_exclude(clock, proof.actor_id),
        battlefield=summon_expired_battlefield(state.battlefield, (proof.actor_id,)),
        reinforcements=tuple(replace(row, daemon_departure=proof) if row.source.actor_id == proof.actor_id
            else row for row in state.reinforcements))


def manifested_daemon(state, actor):
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    scene = state.source.battlefield
    if scene is None or not scene.daemon_rifts:
        return None
    row = pc_reinforcement(state, actor)
    return row if row is not None and type(row.source.arrival) is PcDaemonArrival else None


def daemon_defeat_disposition(state, attacker, target):
    if (row := manifested_daemon(state, target)) is not None:
        return row.source.arrival.declaration.manifestation_defeat_disposition
    row = manifested_daemon(state, attacker)
    return None if row is None else row.source.arrival.declaration.profile_defeat_disposition
