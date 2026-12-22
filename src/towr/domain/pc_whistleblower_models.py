"""Town Watch's paid signal and next-turn arrivals (GM1.1 VII97; PG1.4 V120)."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_npc_psychology_models import actor_npc_support
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionKind, CombatRoundState, CombatTurnParticipant, CombatSide

if TYPE_CHECKING:
    from towr.domain.faith_creature_source_models import CreatureSource
    from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide
    from towr.domain.npc_roster_models import NpcParticipantSnapshot
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.spatial_models import SpatialEntityPlacement

WHISTLEBLOWER_RULE_ID = 'RULE-PROFILE-TALABEC-006:whistleblower'
WHISTLEBLOWER_RETREAT_RULE_ID = WHISTLEBLOWER_RULE_ID + ':retreat'


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise ValueError('Whistleblower requires exact actual source IDs')


@dataclass(frozen=True, slots=True)
class WhistleblowerReinforcement:
    id: str
    npc: CreatureSource
    zone_id: str
    shallya_merciful: bool
    close_actor_ids: tuple[str, ...] = ()
    portal_sides: tuple[MiraclePortalSide, ...] = ()

    def __post_init__(self):
        _identifier(self.id)
        _identifier(self.zone_id)
        from towr.domain.faith_creature_source_models import FullCreatureSource
        from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide
        from towr.domain.pc_reinforcement_arrival_models import validate_reinforcement_creature_execution_source
        from towr.domain.npc_support_models import npc_support_source
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.talent_catalog import TalentId
        from towr.domain.pc_mount_models import actor_source_mount
        validate_reinforcement_creature_execution_source(self.npc)
        complete = type(self.npc) is FullCreatureSource
        source = npc_support_source(self.npc.definition) if complete else self.npc.support
        definition = self.npc.definition if complete else self.npc
        if (source is None or not source.whistleblower or definition.injury_policy is not TargetInjuryPolicy.MINION
                or complete and (self.npc.undead or self.npc.can_fly)
                or actor_source_mount(self.npc) is not None
                or getattr(self.npc,'familiar',None) is not None
                or any(row.id is TalentId.FAITH for row in definition.talents)):
            raise ValueError('Whistleblower calls an actual grounded Town Watch reinforcement')
        if type(self.shallya_merciful) is not bool:
            raise TypeError('Whistleblower retains actual mercy classification')
        if type(self.close_actor_ids) is not tuple or len(set(self.close_actor_ids)) != len(self.close_actor_ids):
            raise ValueError('Whistleblower retains distinct immutable Close participants')
        for actor in self.close_actor_ids:
            _identifier(actor)
        if (type(self.portal_sides) is not tuple or any(type(row) is not MiraclePortalSide for row in self.portal_sides)
                or len({row.boundary_id for row in self.portal_sides}) != len(self.portal_sides)):
            raise TypeError('Whistleblower retains exact applicable physical Portal sides')
        for row in self.portal_sides:
            replace(row)


@dataclass(frozen=True, slots=True)
class WhistleblowerCall:
    id: str
    gm_confirmation_id: str
    actor_id: str
    round_number: int
    reinforcements: tuple[WhistleblowerReinforcement, ...]
    profile_defeat_disposition: NpcDefeatDisposition

    def __post_init__(self):
        for value in (self.id,self.gm_confirmation_id,self.actor_id):
            _identifier(value)
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Whistleblower requires its actual declared turn')
        if (type(self.reinforcements) is not tuple or not self.reinforcements
                or any(type(row) is not WhistleblowerReinforcement for row in self.reinforcements)
                or len({row.id for row in self.reinforcements}) != len(self.reinforcements)):
            raise ValueError('Whistleblower requires actual finite distinct reinforcement sources')
        for row in self.reinforcements:
            replace(row)
        if type(self.profile_defeat_disposition) is not NpcDefeatDisposition or self.profile_defeat_disposition not in (
                NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            raise ValueError('Whistleblower requires an explicit GM outcome for actual reinforcement Attack pairs')


def validate_whistleblower_calls(scene,actor_sources,max_rounds):
    if scene is None:
        return
    from towr.domain.npc_support_models import npc_support_source
    rows = scene.whistleblower_calls
    if type(rows) is not tuple or any(type(row) is not WhistleblowerCall for row in rows):
        raise TypeError('Whistleblower calls retain exact immutable scene facts')
    keys, ids = set(),set()
    for row in rows:
        replace(row)
        key = (row.actor_id,row.round_number)
        if row.id in ids or key in keys or row.round_number > max_rounds:
            raise ValueError('Whistleblower permits one declared signal per actual own turn')
        keys.add(key)
        ids.add(row.id)
        owner = actor_sources.get(row.actor_id)
        source = getattr(owner,'support',None)
        if source is None and hasattr(owner,'definition'):
            source = npc_support_source(owner.definition)
        if source is None or not source.whistleblower:
            raise ValueError('Whistleblower call needs its actual source ability')
        if any(target not in actor_sources for spec in row.reinforcements for target in spec.close_actor_ids):
            raise ValueError('Whistleblower Close facts require actual original actors')


def validate_whistleblower_geometry(scene,battlefield):
    if scene is None:
        return
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    portal = None if scene.faith_context is None else scene.faith_context.portal_scene
    for call in scene.whistleblower_calls:
        for spec in call.reinforcements:
            if not battlefield.spatial.graph.contains(spec.zone_id) or battlefield_is_midair(battlefield,spec.zone_id,zone=True):
                raise ValueError('Whistleblower arrival needs an actual ground Zone')
            relevant = () if portal is None else tuple(row.shape.boundary_id for row in portal.boundaries
                if spec.zone_id in row.shape.zone_ids)
            if set(relevant) != {row.boundary_id for row in spec.portal_sides}:
                raise ValueError('Whistleblower requires explicit applicable Portal sides')


def _current_call(state):
    turn = state.round_state.active_turn
    scene = state.source.battlefield
    if turn is None or scene is None or not scene.whistleblower_calls:
        return None
    calls = (row for row in scene.whistleblower_calls
        if row.actor_id == turn.actor_id and row.round_number == state.round_state.round_number)
    used = {row.call.id for row in state.history if type(row) is PcWhistleblowerSignalProof}
    return next((row for row in calls if row.id not in used),None)


def _can_signal(state,call):
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_seance_models import has_spoken_voice
    from towr.domain.pc_hold_line_models import _can_command
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_apparition_models import apparition_fleeing
    actor = call.actor_id
    source = actor_npc_support(state,actor)
    return (source is not None and source.whistleblower and _available_body(state,actor)
        and _can_command(state,actor) and has_spoken_voice(state,actor)
        and (pit_burial(state,actor) is None or pit_burial(state,actor).monstrosity)
        and not apparition_fleeing(state,actor))


def selected_whistleblower_call(state):
    call = _current_call(state)
    if (call is None or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions
            or not _can_signal(state,call)):
        return None
    turn = state.round_state.active_turn
    if turn.action_slots and (turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER):
        return None
    return call


@dataclass(frozen=True, slots=True)
class PcWhistleblowerSignalProof:
    call: WhistleblowerCall
    source_execution: ActionExecutionReceipt

    def __post_init__(self):
        if type(self.call) is not WhistleblowerCall or type(self.source_execution) is not ActionExecutionReceipt:
            raise TypeError('Whistleblower signal retains its actual declared paid Recover')
        replace(self.call)
        replace(self.source_execution)
        if (self.source_execution.actor_id != self.call.actor_id
                or self.source_execution.round_number != self.call.round_number
                or self.source_execution.declaration.kind is not CombatActionKind.RECOVER):
            raise ValueError('Whistleblower signal must accompany its actual paid Recover')

    @property
    def id(self): return self.source_execution.id+':whistleblower:'+self.call.id

    @property
    def actor_id(self): return self.call.actor_id

    @property
    def applied_rule_ids(self): return (WHISTLEBLOWER_RULE_ID,)


def expected_whistleblower_signal(state):
    call = _current_call(state)
    if (call is None or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions
            or not _can_signal(state,call)):
        return None
    turn = state.round_state.active_turn
    if not turn.action_slots or turn.action_slots[-1].execution is None:
        return None
    receipt = turn.action_slots[-1].execution
    return PcWhistleblowerSignalProof(call,receipt) if receipt.declaration.kind is CombatActionKind.RECOVER else None


@dataclass(frozen=True, slots=True)
class WhistleblowerArrival:
    signal: PcWhistleblowerSignalProof
    spec: WhistleblowerReinforcement
    battle_id: str
    side: CombatSide
    battlefield: PcBattlefieldState
    close_actor_ids: tuple[str, ...]
    first_turn_round: int
    initial_snapshot: NpcParticipantSnapshot = field(init=False)
    initial_placement: SpatialEntityPlacement = field(init=False)
    battlefield_after: PcBattlefieldState = field(init=False)

    def __post_init__(self):
        from towr.domain.faith_creature_source_models import initial_creature_snapshot
        from towr.domain.pc_battlefield_models import PcBattlefieldState, battlefield_is_midair
        from towr.domain.spatial_models import SpatialEntityPlacement
        _identifier(self.battle_id)
        if (type(self.signal) is not PcWhistleblowerSignalProof or type(self.spec) is not WhistleblowerReinforcement
                or self.spec not in self.signal.call.reinforcements or type(self.side) is not CombatSide
                or type(self.battlefield) is not PcBattlefieldState):
            raise TypeError('Whistleblower arrival retains its actual signal, declared complete creature and geometry')
        if type(self.first_turn_round) is not int or self.first_turn_round not in (self.round_number,self.round_number+1):
            raise ValueError('Whistleblower arrival requires its first actual legal turn')
        actor = self.actor_id
        spatial = self.battlefield.spatial
        if any(row.entity_id == actor for row in spatial.placements):
            raise ValueError('Whistleblower arrival cannot alias a physical actor')
        if not spatial.graph.contains(self.spec.zone_id) or battlefield_is_midair(self.battlefield,self.spec.zone_id,zone=True):
            raise ValueError('Whistleblower arrives in its actual declared ground Zone')
        if (type(self.close_actor_ids) is not tuple or any(target not in self.spec.close_actor_ids
                or spatial.placement_for(target).zone_id != self.spec.zone_id for target in self.close_actor_ids)):
            raise ValueError('Whistleblower Close facts need actual present declared bodies in the destination Zone')
        snapshot = initial_creature_snapshot(self.spec.npc,actor,self.side)
        placement = SpatialEntityPlacement(actor,self.side.value,self.spec.zone_id)
        after = replace(self.battlefield,spatial=replace(spatial,placements=(*spatial.placements,placement)),
            close_pairs=(*self.battlefield.close_pairs,*((actor,target) for target in self.close_actor_ids)))
        object.__setattr__(self,'initial_snapshot',snapshot)
        object.__setattr__(self,'initial_placement',placement)
        object.__setattr__(self,'battlefield_after',after)

    @property
    def actor_id(self): return self.signal.id+':reinforcement:'+self.spec.id

    @property
    def summoner_id(self): return self.signal.actor_id

    @property
    def npc(self): return self.spec.npc

    @property
    def round_number(self): return self.battlefield.spatial.round_number

    @property
    def undead_mind(self): return None

    @property
    def undead_form(self): return None

    @property
    def undead(self): return False


@dataclass(frozen=True, slots=True)
class PcWhistleblowerArrivalProof:
    signal: PcWhistleblowerSignalProof
    arrivals: tuple[WhistleblowerArrival, ...]
    round_state: CombatRoundState

    def __post_init__(self):
        if (type(self.signal) is not PcWhistleblowerSignalProof or type(self.round_state) is not CombatRoundState
                or type(self.arrivals) is not tuple or any(type(row) is not WhistleblowerArrival for row in self.arrivals)
                or tuple(row.spec for row in self.arrivals) != self.signal.call.reinforcements
                or any(row.signal != self.signal for row in self.arrivals)):
            raise ValueError('Whistleblower arrival retains the actual complete prior signal and finite declared bodies')
        replace(self.signal)
        replace(self.round_state)
        for index,row in enumerate(self.arrivals):
            replace(row)
            if index and self.arrivals[index-1].battlefield_after != row.battlefield:
                raise ValueError('Whistleblower arrivals must retain successive physical placements')

    @property
    def id(self): return self.signal.id+':arrival'

    @property
    def actor_id(self): return self.signal.actor_id

    @property
    def applied_rule_ids(self): return (WHISTLEBLOWER_RULE_ID,)


def whistleblower_portal_sides(arrival,context):
    from towr.domain.faith_portal_scene_models import PortalActorSideFact
    scene = None if context is None else context.portal_scene
    supplied = {row.boundary_id:row.side for row in arrival.spec.portal_sides}
    zone = arrival.initial_placement.zone_id
    relevant = () if scene is None else tuple(row.shape.boundary_id for row in scene.boundaries if zone in row.shape.zone_ids)
    if set(supplied) != set(relevant):
        raise ValueError('Whistleblower arrival requires its applicable physical Portal sides')
    return tuple(PortalActorSideFact(arrival.actor_id+':arrival-side:'+boundary,
        context.gm_confirmation_id,boundary,arrival.actor_id,zone,supplied[boundary]) for boundary in relevant)


def expected_whistleblower_arrival(state):
    if (state.battlefield is None or state.source.battlefield is None or not state.source.battlefield.whistleblower_calls
            or state.round_state.active_turn is not None or state.pending
            or state.pending_wound is not None or state.magic_pending is not None or state.interceptions):
        return None
    clock = state.round_state
    if clock.round_complete and clock.round_number >= state.source.max_rounds:
        return None  # No next actual turn exists inside the requested encounter.
    arrivals = {row.signal.id for row in state.history if type(row) is PcWhistleblowerArrivalProof}
    signal = next((row for row in state.history if type(row) is PcWhistleblowerSignalProof and row.id not in arrivals),None)
    if signal is None:
        return None
    from towr.domain.pc_actor_models import pc_actor_side, pc_active_actor_ids
    side = pc_actor_side(state,signal.actor_id)
    other = CombatSide.OPPOSITION if side is CombatSide.PLAYERS_AND_ALLIES else CombatSide.PLAYERS_AND_ALLIES
    if not pc_active_actor_ids(state,other):
        return None
    if not clock.round_complete and signal.actor_id not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids):
        return None
    # The physical arrivals occur now, at the next actual turn boundary. They
    # may join this side's remaining turn phase; a completed phase never restarts.
    can_join = not clock.round_complete and any(row.side is side and row.entity_id not in (
        *clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids) for row in clock.participants)
    first_round = clock.round_number + int(not can_join)
    field = state.battlefield
    active = set(pc_active_actor_ids(state))
    from towr.domain.pc_reinforcement_arrival_models import _actors
    occupied = _actors(state)|{row.entity_id for row in field.spatial.placements}
    results=[]
    for spec in signal.call.reinforcements:
        close = tuple(target for target in spec.close_actor_ids if target in active
            and field.spatial.placement_for(target).zone_id == spec.zone_id)
        arrival = WhistleblowerArrival(signal,spec,state.source.id,side,field,close,first_round)
        if arrival.actor_id in occupied:
            raise ValueError('Whistleblower arrival aliases an existing retained actor')
        occupied.add(arrival.actor_id)
        whistleblower_portal_sides(arrival,state.source.battlefield.faith_context)
        results.append(arrival)
        field = arrival.battlefield_after
    if can_join:
        clock = replace(clock,participants=(*clock.participants,*(CombatTurnParticipant(row.actor_id,side) for row in results)))
    return PcWhistleblowerArrivalProof(signal,tuple(results),clock)


def project_whistleblower(state,proof):
    from towr.domain._pc_projection_common import _same
    if type(proof) is PcWhistleblowerSignalProof:
        _same(proof,expected_whistleblower_signal(state),'Whistleblower changed its actual paid Recover signal')
        return {}
    if type(proof) is PcWhistleblowerArrivalProof:
        _same(proof,expected_whistleblower_arrival(state),'Whistleblower changed its actual due next-turn arrival')
        from towr.domain.pc_reinforcement_models import PcReinforcementSource, register_pc_reinforcement
        updates={'round_state':proof.round_state}
        sources=tuple(PcReinforcementSource(proof,index,len(state.history)) for index in range(len(proof.arrivals)))
        register_pc_reinforcement(state,sources,updates)
        return updates
    raise TypeError('Whistleblower requires its actual signal or arrival proof')


def whistleblower_defeat_disposition(state,actor,target):
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    for subject in (target,actor):
        row=pc_reinforcement(state,subject)
        if row is not None and type(row.source.arrival) is WhistleblowerArrival:
            return row.source.arrival.signal.call.profile_defeat_disposition
    return None


def whistleblower_grim_pursuers(state,pursuing_ids):
    """Only a real signal and its actual living Watch arrivals make pursuit Grim."""
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    live=set(pc_combatant_actor_ids(state,CombatSide.OPPOSITION))
    signaled={row.actor_id for row in state.history if type(row) is PcWhistleblowerSignalProof}
    signaled.update(arrival.actor_id for row in state.history if type(row) is PcWhistleblowerArrivalProof
        for arrival in row.arrivals)
    return signaled & live & set(pursuing_ids)


def whistleblower_retreat_pursuit(state,request):
    """Apply the actual pursuit's Grim Athletics rule to the existing component request."""
    from towr.domain.retreat_models import RetreatPursuitResolutionRequest, RetreatEscapeMethod, _retreat_from_cover
    from towr.domain.test_models import QualityModifier,TestQuality
    if type(request) is not RetreatPursuitResolutionRequest:
        raise TypeError('Whistleblower retreat needs an actual typed Retreat pursuit')
    retreat = _retreat_from_cover(request.source_cover)
    if retreat.battle_id != state.source.id or retreat.round_state != state.round_state:
        raise ValueError('Whistleblower Retreat pursuit requires its actual battle clock')
    pursuers = whistleblower_grim_pursuers(state,request.pursuing_enemy_ids)
    if not pursuers:
        return request
    modifier = QualityModifier(WHISTLEBLOWER_RETREAT_RULE_ID,TestQuality.GRIM)
    def grim(test):
        return replace(test,quality_modifiers=tuple(dict.fromkeys((*test.quality_modifiers,modifier))))
    attempts=[]
    for attempt in request.attempts:
        if attempt.method is RetreatEscapeMethod.ATHLETICS_TEST:
            attempt = replace(attempt,test=grim(attempt.test))
        elif attempt.method is RetreatEscapeMethod.OPPOSED_ATHLETICS_TEST and attempt.opposing_enemy_id in pursuers:
            attempt = replace(attempt,test=replace(attempt.test,initiator=grim(attempt.test.initiator)))
        attempts.append(attempt)
    return replace(request,attempts=tuple(attempts))
