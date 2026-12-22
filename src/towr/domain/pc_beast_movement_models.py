"""Physical free movement and paid Run towards an actual C57 beast goal.

No actor surrogate supplies a Zone destination. Terrain and Portal owners
consume the same literal route, body, Speed and action budget.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_beast_goal_models import BeastGoalKind,BeastCommandBinding
from towr.domain.faith_prayer_test_models import _same
from towr.domain.condition_models import Condition
from towr.domain.movement_models import FreeMovementRequest,RunActionExecutionRequest,FreeMovementResult,RunActionExecutionResult
from towr.domain.pc_beast_command_models import pc_beast_command
from towr.domain.pc_battlefield_models import with_actor_placement,battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatActionKind,ManoeuvreKind
from towr.rules.free_movement_resolution import resolve_free_movement
from towr.rules.run_action_execution import execute_run_action

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_battlefield_models import PcBattlefieldState


def beast_destination(state,binding):
    goal=binding.goal
    if goal.kind in (BeastGoalKind.ATTACK,BeastGoalKind.FOLLOW):
        from towr.domain.pc_beast_command_models import beast_goal_target_present
        if not beast_goal_target_present(state, binding):return None
        return state.battlefield.spatial.placement_for(goal.target_id).zone_id
    if goal.kind is BeastGoalKind.MOVE:return goal.zone_id
    if goal.kind is BeastGoalKind.LEAVE:return goal.exit.zone_id
    return None


def _close_ids(state,binding,zone):
    goal=binding.goal
    if goal.kind not in (BeastGoalKind.ATTACK,BeastGoalKind.FOLLOW):return ()
    if state.battlefield.spatial.placement_for(goal.target_id).zone_id!=zone:return ()
    if goal.kind is BeastGoalKind.FOLLOW:return (goal.target_id,)
    from towr.domain.pc_battlefield_movement_models import _ranges
    return (goal.target_id,) if _ranges(state,binding.beast_id)[1] is RangedWeaponRange.CLOSE else ()


def _needs_movement(state,binding):
    target=beast_destination(state,binding)
    if target is None:return False
    actor=binding.beast_id
    if binding.goal.kind is BeastGoalKind.ATTACK:
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
        return not pc_battlefield_attack_available(state,actor,binding.goal.target_id)
    origin=state.battlefield.spatial.placement_for(actor).zone_id
    return origin!=target or (binding.goal.kind is BeastGoalKind.FOLLOW
        and battlefield_range(state.battlefield,actor,binding.goal.target_id) is not RangedWeaponRange.CLOSE)


def _route(state,binding,limit):
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available,_zone_distance
    from towr.domain.pc_portal_prayer_models import pc_portal_known_route_blocked
    field=state.battlefield;actor=binding.beast_id
    origin=field.spatial.placement_for(actor).zone_id
    destination=beast_destination(state,binding)
    if destination is None:return None
    if origin==destination:
        close=_close_ids(state,binding,origin)
        return ((),close) if close and battlefield_path_available(state,actor,(),close_to_ids=close) else None
    queue=deque(((origin,()),));options=[]
    while queue:
        current,path=queue.popleft()
        if len(path)>=limit:continue
        for zone in field.spatial.graph.adjacent_zone_ids(current):
            if zone==origin or zone in path:continue
            route=(*path,zone);close=_close_ids(state,binding,zone)
            if not battlefield_path_available(state,actor,route,close_to_ids=close):continue
            distance=_zone_distance(field.spatial.graph,zone,destination)
            if distance<_zone_distance(field.spatial.graph,origin,destination):
                # Unknown Portal geometry is resolved by its full preflight,
                # never treated as proof that a route may skip the boundary.
                try:blocked=pc_portal_known_route_blocked(state,actor,route)
                except ValueError:blocked=False
                options.append((int(blocked),distance,len(route),route,close))
            queue.append((zone,route))
    best=min(options) if options else None
    return None if best is None else (best[3],best[4])


def beast_movement_choice(state,*,run=False):
    turn=state.round_state.active_turn
    if turn is None or state.battlefield is None or state.pending or state.pending_wound is not None:return None
    binding=pc_beast_command(state,turn.actor_id)
    if binding is None or not _needs_movement(state,binding):return None
    if not run:
        from towr.domain.pc_beast_command_models import beast_charge_proposal
        if beast_charge_proposal(state) is not None:return None
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions=pc_actor_injury(state,turn.actor_id).conditions
    if any(conditions.has(row) for row in (Condition.PRONE,Condition.DEFENCELESS,Condition.BROKEN)):
        return None
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    speed=pc_battlefield_actor_speed(state,turn.actor_id)
    from towr.domain.movement_models import MovementSpeed
    if run and (speed is MovementSpeed.SLOW or conditions.has(Condition.BURDENED)):return None
    if not run and (turn.action_slots or turn.actor_id in state.battlefield.spatial.free_move_used_entity_ids):return None
    route=_route(state,binding,1 if run else speed.free_move_zone_limit)
    if route is None or run and not route[0]:return None
    return binding,route[0],route[1]


@dataclass(frozen=True,slots=True)
class PcBeastMovementIntent:
    source:PcMeleeState
    actor_id:str
    run:bool=False
    binding:BeastCommandBinding=field(init=False)
    traversed_zone_ids:tuple[str,...]=field(init=False)
    close_to_ids:tuple[str,...]=field(init=False)
    request:FreeMovementRequest|RunActionExecutionRequest|None=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,pc_melee_action_id
        if type(self.source) is not PcMeleeState or type(self.run) is not bool:
            raise TypeError('beast movement needs its exact native frame and movement budget')
        selected=beast_movement_choice(self.source,run=self.run)
        if selected is None or selected[0].beast_id!=self.actor_id:
            raise ValueError('beast movement is not the current real goal route')
        binding,path,close=selected
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.pc_terrain_models import terrain_test_required_for_route
        from towr.domain.pc_acrobatic_models import actor_acrobatic_source
        from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
        state=self.source;actor=self.actor_id;turn=state.round_state.active_turn
        speed=pc_battlefield_actor_speed(state,actor);injury=pc_actor_injury(state,actor)
        terrain=terrain_test_required_for_route(state,actor,path,moved=bool(path or close))
        shared=dict(crosses_difficult_terrain=terrain,terrain_resolution_deferred=terrain,
            acrobatic=actor_acrobatic_source(state,actor),path_entity_ids=pc_enemy_path_blockers(state,actor,path))
        identifier=pc_melee_action_id(state,actor)+(':beast:run' if self.run else ':beast:move')
        if self.run:
            if (not turn.action_slots or turn.action_slots[-1].closed
                    or turn.action_slots[-1].declaration.kind is not CombatActionKind.MANOEUVRE
                    or turn.action_slots[-1].declaration.manoeuvre is not ManoeuvreKind.RUN):
                raise ValueError('beast Run needs its real reserved ordinary Run action')
            request=RunActionExecutionRequest(identifier,state.round_state,state.battlefield.spatial,
                actor,len(turn.action_slots),speed,injury.conditions,path[0],**shared)
        else:
            request=(FreeMovementRequest(identifier,state.round_state,state.battlefield.spatial,actor,
                speed,injury.conditions,path,**shared) if path else None)
        object.__setattr__(self,'binding',binding);object.__setattr__(self,'traversed_zone_ids',path)
        object.__setattr__(self,'close_to_ids',close);object.__setattr__(self,'request',request)

    @property
    def id(self):
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        return pc_melee_action_id(self.source,self.actor_id)+(':beast:run' if self.run else ':beast:move')


def beast_movement_geometry(intent):
    replace(intent)
    state=intent.source;actor=intent.actor_id
    result=(execute_run_action(intent.request) if intent.run else
        None if intent.request is None else resolve_free_movement(intent.request))
    spatial=(state.battlefield.spatial if result is None else result.spatial_state if intent.run else result.state)
    if result is None:
        spatial=replace(spatial,free_move_used_entity_ids=(*spatial.free_move_used_entity_ids,actor))
    destination=intent.traversed_zone_ids[-1] if intent.traversed_zone_ids else spatial.placement_for(actor).zone_id
    after=replace(with_actor_placement(state.battlefield,actor,destination,close_to_ids=intent.close_to_ids),spatial=spatial)
    return result,after


@dataclass(frozen=True,slots=True)
class PcBeastMovementProof:
    intent:PcBeastMovementIntent
    result:FreeMovementResult|RunActionExecutionResult|None
    state:PcBattlefieldState

    def __post_init__(self):
        expected=beast_movement_geometry(self.intent)
        if not _same((self.result,self.state),expected):
            raise ValueError('beast movement changed its actual K1 path, budget or placement')

    @property
    def source(self):return self.intent.source
    @property
    def actor_id(self):return self.intent.actor_id
    @property
    def previous(self):return self.source.battlefield
    @property
    def source_round(self):return self.source.round_state
    @property
    def request(self):return self.intent.request
    @property
    def id(self):return self.intent.id


def build_beast_movement(state,*,run=False):
    selected=beast_movement_choice(state,run=run)
    return None if selected is None else PcBeastMovementIntent(state,selected[0].beast_id,run)


def execute_beast_movement(intent):return PcBeastMovementProof(intent,*beast_movement_geometry(intent))


def beast_exit_path_completed(state,actor,binding):
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor:return False
    for proof in reversed(state.history):
        if type(proof) is not PcPortalMovementProof:continue
        intent=proof.request.intent
        if type(intent) is not PcBeastExitPathIntent or intent.actor_id!=actor:continue
        if intent.source.round_state.round_number!=state.round_state.round_number:continue
        return (intent.binding.instance_id==binding.instance_id and not proof.result.blocked
            and not proof.result.interrupted and intent.path_id==binding.goal.exit.portal_path_id)
    return False


@dataclass(frozen=True,slots=True)
class PcBeastExitPathIntent:
    source:PcMeleeState
    actor_id:str
    binding:BeastCommandBinding=field(init=False)
    path_id:str=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_beast_command_models import validate_pc_beast_offer
        if type(self.source) is not PcMeleeState:raise TypeError('exit path retains its actual full native source')
        state=self.source;binding=pc_beast_command(state,self.actor_id);turn=state.round_state.active_turn
        if (binding is None or binding.goal.kind is not BeastGoalKind.LEAVE or turn is None
                or turn.actor_id!=self.actor_id or turn.action_slots or binding.goal.exit.portal_path_id is None
                or state.battlefield.spatial.placement_for(self.actor_id).zone_id!=binding.goal.exit.zone_id
                or self.actor_id in state.battlefield.spatial.free_move_used_entity_ids):
            raise ValueError('beast exit path needs its actual local route and unused own-turn free movement')
        validate_pc_beast_offer(state,binding.offer)
        if beast_exit_path_completed(state,self.actor_id,binding):raise ValueError('beast already traversed this actual exit path')
        from towr.domain.pc_portal_prayer_models import pc_portal_failed_voluntary_intent
        if pc_portal_failed_voluntary_intent(state,self.actor_id) is not None:
            raise ValueError('a refused Portal attempt cannot be retried in this own turn')
        object.__setattr__(self,'binding',binding);object.__setattr__(self,'path_id',binding.goal.exit.portal_path_id)

    @property
    def id(self):
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        return pc_melee_action_id(self.source,self.actor_id)+':beast:exit-path'


def build_beast_exit_path(state):
    turn=state.round_state.active_turn
    if turn is None:return None
    try:return PcBeastExitPathIntent(state,turn.actor_id)
    except ValueError:return None
