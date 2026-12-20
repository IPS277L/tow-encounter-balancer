"""Resume one source-bound physical prefix after its real water consequences.

This is the already-paid movement's continuation, never a new movement grant.
The original native producer and each actual paused segment remain immutable.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.pc_portal_prayer_models import (
    PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,PortalRouteSegmentResult,
    pc_portal_segment_view,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _paused_segments(proof):
    from towr.domain.pc_water_hazard_models import _movement_segments
    return tuple(row for row in _movement_segments(proof)
        if (row.paused_water or row.paused_stand_and_shoot) and not row.blocked and not row.interrupted)


def pending_pc_water_route(state):
    """The latest unsettled prefix; consumed/cancelled sources cannot retry."""
    used={row.producer_index for row in state.history if type(row) is PcWaterRouteContinuationProof}
    for index,proof in enumerate(state.history):
        if index in used:continue
        if type(proof) is PcWaterRouteContinuationProof:
            if (proof.result is not None and (proof.result.paused_water or proof.result.paused_stand_and_shoot)
                    and not proof.result.blocked and not proof.result.interrupted):
                return index,proof.result
        else:
            segments=_paused_segments(proof)
            if segments:return index,segments[-1]
    return None


def water_route_original_producer(state,index):
    """Follow only the finite retained-movement chain, never arbitrary sources."""
    seen=set()
    while True:
        if type(index) is not int or index in seen or not 0<=index<len(state.history):
            raise ValueError('water route lost its finite actual original movement producer')
        seen.add(index);proof=state.history[index]
        if type(proof) is not PcWaterRouteContinuationProof:return proof
        index=proof.producer_index


def water_mounted_body_can_continue(state,actor):
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.condition_models import Condition
    for subject in water_physical_subjects(state,actor)[1:]:
        injury=pc_actor_injury(state,subject)
        if (_confirmed_dead(state,subject,injury) or injury.conditions.has(Condition.DEFENCELESS)
                or injury.conditions.has(Condition.PRONE)):return False
    return True


def _cancelled(state,segment,producer_index):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.condition_models import Condition
    from towr.domain.pc_miracle_patient_models import miracle_patient_present
    actor=segment.request.plan.actor_id
    from towr.domain.pc_bilocation_combat import current_bilocation_target, frozen_bilocation_body_present
    body=current_bilocation_target(segment.request.view,actor)
    if body is not None and not frozen_bilocation_body_present(state,body):return True
    if not miracle_patient_present(state,actor):return True
    if state.battlefield.spatial.placement_for(actor).zone_id!=segment.battlefield.spatial.placement_for(actor).zone_id:
        return True  # A genuine Hazard retreat/displacement ends the old route.
    injury=pc_actor_injury(state,actor)
    if _confirmed_dead(state,actor,injury):return True
    if segment.request.plan.budget is not PortalMovementBudget.FORCED:
        if injury.conditions.has(Condition.DEFENCELESS) or injury.conditions.has(Condition.PRONE):return True
        if segment.paused_stand_and_shoot and injury.conditions.has(Condition.BURDENED):return True
        if not water_mounted_body_can_continue(state,actor):return True
        if injury.conditions.has(Condition.BROKEN):
            from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
            from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
            original=water_route_original_producer(state,producer_index)
            if (type(original) is not PcPortalManoeuvreProof
                    or type(original.request.intent) not in (PcBrokenMoveProof,PcBrokenRunProof)):return True
        from towr.domain.pc_faith_models import actor_faith
        owner=actor_faith(state,actor)
        if owner is not None and owner.current_consciousness is not None and not owner.current_consciousness.conscious:return True
        from towr.domain.pc_miracle_life_models import returned_body_allows_actions
        if not returned_body_allows_actions(state,actor):return True
        from towr.domain.pc_npc_champion_models import is_npc_champion
        if actor in state.source.pc_activation_order or is_npc_champion(state,actor):
            from towr.domain.pc_actor_models import pc_actor_character_body
            from towr.domain.pc_terminal_body_models import terminal_body_allows_movement
            if not terminal_body_allows_movement(pc_actor_character_body(state,actor)):return True
        else:
            from towr.domain.pc_miracle_life_models import returned_profile_function
            function=returned_profile_function(state,actor)
            if function is not None and (not function.conscious or not function.voluntary_movement_allowed):return True
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        if not battlefield_path_available(state,actor,segment.remaining_zone_ids,close_to_ids=()):return True
    return False


def _prepared(source,index,segment):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard,water_hazard_completion
    if (source.pending or source.pending_wound is not None or source.magic_pending is not None
            or water_hazard_completion(source) is not None or expected_pc_water_hazard(source) is not None):
        raise ValueError('movement continuation waits for its actual Hazard, Wound and condition acknowledgements')
    from towr.domain.pc_hazard_stagger_models import pending_pc_hazard_stagger,pending_pc_hazard_conditions
    if pending_pc_hazard_stagger(source) is not None or pending_pc_hazard_conditions(source) is not None:
        raise ValueError('movement continuation waits for its actual repeated-Condition price')
    plan=segment.request.plan;actor=plan.actor_id
    actual=source.battlefield.spatial.placement_for(actor).zone_id
    expected=segment.battlefield.spatial.placement_for(actor).zone_id
    if actual!=expected:
        raise ValueError('water route cannot resume after an independent displacement changed its actual prefix')
    remaining=segment.remaining_zone_ids
    path_ids=plan.physical_path_ids[len(segment.completed_zone_ids):] if plan.physical_path_ids else ()
    budget=PortalMovementBudget.FORCED if plan.budget is PortalMovementBudget.FORCED else PortalMovementBudget.WATER_CONTINUATION
    shooting_stop = None if segment.paused_stand_and_shoot else plan.stand_and_shoot_stop
    continuation=PortalMovementPlan(actor,source.round_state,source.battlefield,
        pc_actor_injury(source,actor).conditions,pc_battlefield_actor_speed(source,actor),
        remaining,plan.close_to_ids,budget,physical_path_ids=path_ids,
        stand_and_shoot_stop=shooting_stop)
    return PortalRouteSegmentRequest(source.source.id+':water-resume:'+str(index)+':'+str(len(source.history)),
        pc_portal_segment_view(source),continuation)


@dataclass(frozen=True,slots=True)
class PcWaterRouteContinuationProof:
    source:PcMeleeState
    producer_index:int
    result:PortalRouteSegmentResult|None=None
    cancelled:bool=field(init=False)
    previous_segment:PortalRouteSegmentResult=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.producer_index) is not int:
            raise TypeError('water continuation retains its complete genuine current source and actual producer index')
        pending=pending_pc_water_route(self.source)
        if pending is None or pending[0]!=self.producer_index:
            raise ValueError('water continuation is detached, reordered or already consumed')
        segment=pending[1];cancelled=_cancelled(self.source,segment,self.producer_index)
        if segment.paused_stand_and_shoot:
            from towr.domain.pc_stand_and_shoot_models import build_stand_and_shoot
            if build_stand_and_shoot(self.source) is not None:
                raise ValueError('the actual reaction shot precedes the remaining Charge route')
        if cancelled:
            if self.result is not None:raise ValueError('an unavailable body cannot execute or teleport a retained water route')
        else:
            expected=_prepared(self.source,self.producer_index,segment)
            if type(self.result) is not PortalRouteSegmentResult or not _same(self.result.request,expected):
                raise ValueError('water continuation must resume exactly its retained literal route and current actual body')
            canonical=replace(self.result)
            if (not _same(canonical,self.result) or canonical.updates.keys()!=self.result.updates.keys()
                    or any(not _same(canonical.updates[key],self.result.updates[key]) for key in canonical.updates)):
                raise ValueError('water continuation changed its actual physical/Test resource result')
        object.__setattr__(self,'cancelled',cancelled)
        object.__setattr__(self,'previous_segment',segment)

    @property
    def actor_id(self):return self.previous_segment.request.plan.actor_id
    @property
    def id(self):return self.source.source.id+':water-continuation:'+str(self.producer_index)+':'+str(len(self.source.history))
    @property
    def portal_histories(self):
        return pc_portal_segment_view(self.source).histories if self.result is None else self.result.histories
    @property
    def portal_sides(self):return pc_portal_segment_view(self.source).sides if self.result is None else self.result.sides
    @property
    def battlefield(self):return self.source.battlefield if self.result is None else self.result.battlefield
    @property
    def updates(self):return {} if self.result is None else self.result.updates
    @property
    def segments(self):return () if self.result is None else (self.result,)
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return () if self.result is None else pc_portal_test_spends(self.result.ordered_test_fates)


def execute_pc_water_continuation(source,rng,decisions=None):
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    if source.pending or source.pending_wound is not None or source.magic_pending is not None:
        return None
    pending=pending_pc_water_route(source)
    if pending is None:return None
    index,segment=pending
    if segment.paused_stand_and_shoot:
        from towr.domain.pc_blunderbuss_models import current_pc_blunderbuss_wave
        from towr.domain.pc_cleaving_blow_models import current_cleaving_wave, expected_cleaving_start
        if (current_pc_blunderbuss_wave(source) is not None or current_cleaving_wave(source) is not None
                or expected_cleaving_start(source) is not None):
            return None
        from towr.domain.pc_stand_and_shoot_models import build_stand_and_shoot
        from towr.engine.pc_free_strike_execution import execute_immediate_strike
        shot = build_stand_and_shoot(source)
        if shot is not None:
            return execute_immediate_strike(source, *shot, rng, decisions)
    if _cancelled(source,segment,index):return PcWaterRouteContinuationProof(source,index)
    prepared=_prepared(source,index,segment)
    return PcWaterRouteContinuationProof(source,index,execute_pc_portal_segment(prepared,rng,decisions))


def apply_pc_water_continuation(before,proof,updates):
    if type(proof) is not PcWaterRouteContinuationProof or proof.source is not before:
        raise ValueError('water continuation changed its complete preceding source')
    canonical=replace(proof)
    if not _same(canonical,proof):raise ValueError('water continuation changed its derived prior-source/cancellation result')
    updates.update(canonical.updates)
