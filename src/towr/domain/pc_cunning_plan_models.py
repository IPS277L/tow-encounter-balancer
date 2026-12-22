"""Goblin Boss's one signal and its actual Give Ground sequence (GM1.1 VII164)."""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.resolution_models import GiveGroundRequest,GiveGroundResolutionResult
from towr.rules.spatial_resolution import resolve_give_ground

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult

CUNNING_PLAN_RULE_ID='BOOK-GM-GUIDE:1.1:p164:goblin-boss:cunning-plan'


@dataclass(frozen=True,slots=True)
class CunningPlanDeclaration:
    actor_id: str
    round_number: int
    zone_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.zone_id,self.gm_confirmation_id)):
            raise ValueError('Cunning Plan requires its actual source, Zone and confirmed signal')
        if type(self.round_number) is not int or self.round_number<1:
            raise ValueError('Cunning Plan requires an actual positive combat round')


@dataclass(frozen=True,slots=True)
class PcCunningPlanSignalProof:
    id: str
    declaration: CunningPlanDeclaration
    recipient_ids: tuple[str,...]

    def __post_init__(self):
        if type(self.declaration) is not CunningPlanDeclaration or type(self.id) is not str or not self.id.strip():
            raise TypeError('Cunning Plan signal retains its actual declaration and identity')
        if (type(self.recipient_ids) is not tuple or len(set(self.recipient_ids))!=len(self.recipient_ids)
                or any(type(value) is not str or not value.strip() for value in self.recipient_ids)):
            raise ValueError('Cunning Plan signal retains the ordered actual hearing Goblins')

    @property
    def actor_id(self):return self.declaration.actor_id
    @property
    def applied_rule_ids(self):return (CUNNING_PLAN_RULE_ID,)


def _events(state):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return (pc_melee_proof_event(row) for row in state.history)


def _busy(state):
    return bool(state.pending or state.pending_wound is not None or state.magic_pending is not None
        or state.interceptions or state.casting_window is not None or state.ongoing_dispel_window is not None)


def expected_cunning_plan_signal(state):
    scene=state.source.battlefield
    if scene is None or not scene.cunning_plans or _busy(state):return None
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots:return None
    actor=turn.actor_id
    declaration=next((row for row in scene.cunning_plans if row.actor_id==actor
        and row.round_number==state.round_state.round_number),None)
    if declaration is None:return None
    if any(type(row) is PcCunningPlanSignalProof and row.actor_id==actor for row in _events(state)):return None
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    source=actor_npc_support(state,actor)
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_seance_models import has_spoken_voice
    if source is None or not source.cunning_plan or not _available_body(state,actor) or not has_spoken_voice(state,actor):
        return None
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_hold_line_models import hearing_from_zone
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_actor_side,pc_spatial_actor_id
    from towr.domain.pc_skulking_models import actor_is_goblin
    spatial=state.battlefield.spatial
    zone=spatial.placement_for(actor).zone_id
    if _zone_distance(spatial.graph,zone,declaration.zone_id)>2:return None
    recipients=tuple(other for other in pc_combatant_actor_ids(state,pc_actor_side(state,actor))
        if actor_is_goblin(state,other)
        and spatial.placement_for(pc_spatial_actor_id(state,other)).zone_id==declaration.zone_id
        and (actor==other or hearing_from_zone(state,zone,other)))
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return PcCunningPlanSignalProof(pc_melee_action_id(state,actor)+':cunning-plan',declaration,recipients)


def pending_cunning_plan(state):
    scene=state.source.battlefield
    if scene is None or not scene.cunning_plans:return None
    events=tuple(_events(state))
    for signal in reversed(events):
        if type(signal) is not PcCunningPlanSignalProof:continue
        consumed={row.actor_id for row in events if type(row) is PcCunningPlanRetreatProof and row.signal_id==signal.id}
        next_actor=next((actor for actor in signal.recipient_ids if actor not in consumed),None)
        if next_actor is not None:return signal,next_actor
    return None


def _ready(state):
    pending=pending_cunning_plan(state)
    if pending is None or _busy(state):return None
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
    from towr.domain.pc_water_route_models import pending_pc_water_route
    from towr.domain.water_scene_models import WaterHazardFrequency
    hazard=expected_pc_water_hazard(state)
    if (pending_pc_water_route(state) is not None or water_hazard_completion(state) is not None
        or hazard is not None and hazard.fact.frequency is WaterHazardFrequency.CROSSING):return None
    from towr.domain.pc_hazard_stagger_models import pending_pc_hazard_stagger,pending_pc_hazard_conditions
    if pending_pc_hazard_stagger(state) is not None or pending_pc_hazard_conditions(state) is not None:return None
    from towr.domain.pc_interceptor_models import new_interceptor_trigger
    if new_interceptor_trigger(state) is not None:return None
    return pending


def _retreat_source(state,signal,actor):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_opponent_ids,pc_spatial_actor_id
    from towr.domain.pc_battlefield_models import battlefield_range,_zone_distance
    from towr.domain.pc_battlefield_movement_models import _rank
    if actor not in pc_combatant_actor_ids(state):return None,None
    enemies=pc_opponent_ids(state,actor)
    if not enemies:return None,None
    spatial=state.battlefield.spatial
    origin=spatial.placement_for(pc_spatial_actor_id(state,actor)).zone_id
    nearest=min(enemies,key=lambda enemy:(_rank(battlefield_range(state.battlefield,actor,enemy)),
        _zone_distance(spatial.graph,origin,spatial.placement_for(pc_spatial_actor_id(state,enemy)).zone_id)))
    from towr.domain.pc_give_ground_models import pc_give_ground_context,give_ground_request
    context=pc_give_ground_context(state,actor,nearest)
    if not context.can_leave:return nearest,None
    return nearest,give_ground_request(state,GiveGroundRequest(signal.id+':'+actor,CUNNING_PLAN_RULE_ID),
        actor,nearest,context.destination_zone_id)


def _segment_request(state,ground):
    if ground is None:return None
    from towr.domain.pc_portal_prayer_models import (
        PortalMovementBudget,PortalMovementPlan,PortalRouteSegmentRequest,pc_portal_segment_view,
    )
    from towr.domain.pc_give_ground_models import give_ground_path
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    plan=PortalMovementPlan(ground.mover_id,state.round_state,state.battlefield,ground.mover_conditions,
        pc_battlefield_actor_speed(state,ground.mover_id),give_ground_path(ground),(),PortalMovementBudget.GIVE_GROUND)
    return PortalRouteSegmentRequest(ground.source.resolution_id+':route',pc_portal_segment_view(state),plan)


@dataclass(frozen=True,slots=True)
class PcCunningPlanRetreatProof:
    source: PcMeleeState
    signal_id: str
    actor_id: str
    segment: PortalRouteSegmentResult|None=None
    nearest_enemy_id: str|None=field(init=False)
    give_ground_result: GiveGroundResolutionResult|None=field(init=False)
    battlefield: PcBattlefieldState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
        if type(self.source) is not PcMeleeState:raise TypeError('Cunning Plan retreat requires its actual native source')
        pending=_ready(self.source)
        if pending is None or (pending[0].id,pending[1])!=(self.signal_id,self.actor_id):
            raise ValueError('Cunning Plan retreats exactly one actual signalled Goblin in order')
        nearest,ground=_retreat_source(self.source,*pending)
        expected=_segment_request(self.source,ground)
        field_value=self.source.battlefield
        actual=None
        if expected is None:
            if self.segment is not None:raise ValueError('an unavailable Give Ground route cannot move')
        else:
            if (type(self.segment) is not PortalRouteSegmentResult or not _same(self.segment,replace(self.segment))
                    or not _same(self.segment.request,expected)):
                raise ValueError('Cunning Plan changed the actual prepared physical route')
            field_value=self.segment.battlefield
            from towr.domain.pc_portal_give_ground_models import give_ground_segment_completed
            if give_ground_segment_completed(ground,self.segment):
                from towr.domain.pc_actor_models import pc_actor_injury
                from towr.domain.pc_morr_body_models import MorrPhysicalView
                view=MorrPhysicalView(self.source,self.segment.updates)
                injury=pc_actor_injury(view,self.actor_id)
                actual=resolve_give_ground(ground if self.target_dead else replace(ground,mover_conditions=injury.conditions))
                field_value=replace(field_value,spatial=replace(field_value.spatial,
                    gave_ground_entity_ids=actual.state.gave_ground_entity_ids))
                if not _same(actual.state,field_value.spatial):
                    raise ValueError('Cunning Plan changed unrelated movement resources')
        object.__setattr__(self,'nearest_enemy_id',nearest)
        object.__setattr__(self,'give_ground_result',actual)
        object.__setattr__(self,'battlefield',field_value)

    @property
    def id(self):return self.signal_id+':'+self.actor_id
    @property
    def after_give_ground_results(self):return ()
    @property
    def applied_rule_ids(self):return (CUNNING_PLAN_RULE_ID,)
    @property
    def target_dead(self):
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        view=MorrPhysicalView(self.source,{} if self.segment is None else self.segment.updates)
        return _confirmed_dead(view,self.actor_id,pc_actor_injury(view,self.actor_id))
    @property
    def segments(self):return () if self.segment is None else (self.segment,)
    @property
    def portal_histories(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_histories
        return pc_portal_histories(self.source) if self.segment is None else self.segment.histories
    @property
    def portal_sides(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_sides
        return pc_portal_sides(self.source) if self.segment is None else self.segment.sides
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return () if self.segment is None else pc_portal_test_spends(self.segment.ordered_test_fates)


def execute_pc_cunning_plan_retreat(state,rng,decisions=None):
    pending=_ready(state)
    if pending is None:return None
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    state=canonical_pc_bound_frame(state)
    _,ground=_retreat_source(state,*pending)
    request=_segment_request(state,ground)
    segment=None if request is None else execute_pc_portal_segment(request,rng,decisions)
    return PcCunningPlanRetreatProof(state,pending[0].id,pending[1],segment)


def project_cunning_plan_signal(state,proof):
    if type(proof) is not PcCunningPlanSignalProof or not _same(proof,expected_cunning_plan_signal(state)):
        raise ValueError('Cunning Plan signal changed its actual source, Zone, hearing or once/battle scope')
    return {}


def project_cunning_plan_retreat(state,proof):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    if (type(proof) is not PcCunningPlanRetreatProof or not _same(proof.source,canonical_pc_bound_frame(state))
        or not _same(proof,replace(proof))):raise ValueError('Cunning Plan retreat changed its actual source or movement')
    changes={} if proof.segment is None else dict(proof.segment.updates)
    if proof.segment is not None:changes['battlefield']=proof.battlefield
    if proof.give_ground_result is not None and not proof.target_dead:
        from towr.domain.faith_morr_portal_give_ground_models import append_optional_give_ground_mortality
        append_optional_give_ground_mortality(proof,changes)
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_drowned_prayer_models import _put_injury
        view=MorrPhysicalView(state,changes)
        _put_injury(view,changes,proof.actor_id,
            replace(pc_actor_injury(view,proof.actor_id),conditions=proof.give_ground_result.conditions))
    return changes


def validate_cunning_plan_order(state,proof):
    from towr.domain.pc_melee_result_models import pc_proof_executes_action,PcTurnEndProof,PcIncapacitatedTurnEndProof
    from towr.domain.turn_models import CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    if (type(proof) in (CombatActionSlotResult,CombatTurnStartResult,CombatRoundAdvanceResult,
            PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBattlefieldMoveProof,PcPortalMovementProof,
            PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof) or pc_proof_executes_action(proof)):
        if pending_cunning_plan(state) is not None or expected_cunning_plan_signal(state) is not None:
            raise ValueError('Cunning Plan must settle its actual signal and all retreats before ordinary action')


def validate_cunning_plans(scene,sources,max_rounds,field):
    rows = scene.cunning_plans
    if type(rows) is not tuple or any(type(row) is not CunningPlanDeclaration for row in rows):
        raise TypeError('Cunning Plan requires its exact ordered declarations')
    if len({row.actor_id for row in rows}) != len(rows):
        raise ValueError('Cunning Plan is once per battle')
    for row in rows:
        replace(row)
        if (row.round_number>max_rounds or not getattr(sources.get(row.actor_id),'cunning_plan',False)
                or row.zone_id not in field.spatial.graph.zone_ids):
            raise ValueError('Cunning Plan needs an actual Goblin Boss, Zone and round')
