"""Actual Interceptor route, hazards and off-turn Athletics, accepted C66."""
from __future__ import annotations
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, ConditionApplicationRequest
from towr.domain.faith_prayer_test_models import PrayerTestRequest, _same
from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult


def build_interceptor_segment(state):
    from towr.domain.pc_interceptor_models import interceptor_commitment
    commit=interceptor_commitment(state)
    if commit is None or state.interceptions[-1].movement_id is not None:return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_portal_prayer_models import (
        PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,pc_portal_segment_view,
    )
    from towr.domain.pc_detachment_models import DetachmentPermission
    close=() if type(commit.grant) is DetachmentPermission and not commit.grant.charge else (commit.grant.target_id,)
    plan=PortalMovementPlan(commit.actor_id,state.round_state,state.battlefield,
        pc_actor_injury(state,commit.actor_id).conditions,pc_battlefield_actor_speed(state,commit.actor_id),
        commit.path,close,PortalMovementBudget.INTERCEPTOR)
    return PortalRouteSegmentRequest(commit.id+':movement',pc_portal_segment_view(state),plan)


@dataclass(frozen=True,slots=True)
class PcInterceptorMovementProof:
    source:PcMeleeState
    result:PortalRouteSegmentResult

    def __post_init__(self):
        from towr.domain.pc_interceptor_models import require_interceptor_phase
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
        require_interceptor_phase(self.source)
        if type(self.result) is not PortalRouteSegmentResult or not _same(self.result,replace(self.result)):
            raise TypeError('Interceptor movement retains its actual completed physical route')
        if not _same(self.result.request,build_interceptor_segment(self.source)):
            raise ValueError('Interceptor movement changed its committed actual route or body')

    @property
    def id(self):return self.result.request.id
    @property
    def actor_id(self):return self.result.request.plan.actor_id
    @property
    def battlefield(self):return self.result.battlefield
    @property
    def segments(self):return (self.result,)
    @property
    def portal_histories(self):return self.result.histories
    @property
    def portal_sides(self):return self.result.sides
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return pc_portal_test_spends(self.result.ordered_test_fates)


def interceptor_route_segments(state):
    """The actual initial route and its source-bound water continuations."""
    from towr.domain.pc_interceptor_models import _history
    if not state.interceptions or state.interceptions[-1].movement_id is None:return ()
    initial=_history(state,state.interceptions[-1].movement_id,PcInterceptorMovementProof)
    from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof,water_route_original_producer
    segments=[initial.result]
    for row in state.history:
        if type(row) is PcWaterRouteContinuationProof:
            original=water_route_original_producer(state,row.producer_index)
            if type(original) is PcInterceptorMovementProof and original.id==initial.id:
                if row.result is not None:segments.append(row.result)
    return tuple(segments)


def interceptor_route_pending(state):
    from towr.domain.pc_interceptor_models import _history
    if not state.interceptions or state.interceptions[-1].movement_id is None:return False
    initial=_history(state,state.interceptions[-1].movement_id,PcInterceptorMovementProof)
    from towr.domain.pc_water_route_models import pending_pc_water_route,water_route_original_producer
    pending=pending_pc_water_route(state)
    if pending is None:return False
    producer=water_route_original_producer(state,pending[0])
    return type(producer) is PcInterceptorMovementProof and producer.id==initial.id


def interceptor_terrain_test(state):
    from towr.domain.pc_interceptor_models import interceptor_commitment,_history
    if not state.interceptions:return None
    window=state.interceptions[-1]
    if window.movement_id is None or window.terrain_id is not None:return None
    move=_history(state,window.movement_id,PcInterceptorMovementProof)
    if interceptor_route_pending(state):return None
    segments=interceptor_route_segments(state)
    if segments[-1].blocked or segments[-1].interrupted:return None
    commit=interceptor_commitment(state)
    from towr.domain.pc_terrain_models import terrain_test_required_for_route,_staff_support,_terrain_test
    completed=tuple(zone for segment in segments for zone in segment.completed_zone_ids)
    if not terrain_test_required_for_route(state,commit.actor_id,completed,
            battlefield=move.result.request.plan.previous,moved=state.battlefield!=move.result.request.plan.previous):return None
    from towr.domain.pc_golden_voice_models import _available_body
    if not _available_body(state,commit.actor_id):return None
    staff=_staff_support(state,commit.actor_id)
    from towr.domain.pc_battle_howl_models import battle_howl_quality
    from towr.domain.pc_detachment_models import DetachmentPermission
    test=_terrain_test(state,commit.actor_id,move.id+':terrain:athletics',staff)
    test=battle_howl_quality(state,commit.actor_id,test,
        charge=type(commit.grant) is DetachmentPermission and commit.grant.charge)
    return PrayerTestRequest(commit.actor_id,Skill.ATHLETICS,
        test)


@dataclass(frozen=True,slots=True)
class PcInterceptorTerrainProof:
    source:PcMeleeState
    fate:PcPrayerTestFate

    def __post_init__(self):
        from towr.domain.pc_interceptor_models import require_interceptor_phase
        require_interceptor_phase(self.source)
        if type(self.fate) is not PcPrayerTestFate or not _same(self.fate,replace(self.fate)):
            raise TypeError('Interceptor terrain retains its actual prepared Athletics and final Test/Fate')
        if not _same(self.fate.base,interceptor_terrain_test(self.source)):
            raise ValueError('Interceptor terrain changed its actual crossing, actor or Test')

    @property
    def id(self):return self.fate.base.test.id
    @property
    def actor_id(self):return self.fate.base.actor_id
    @property
    def glorious(self):return self.fate.glorious
    @property
    def fate_decline(self):return self.fate.decline
    @property
    def result(self):return self.fate.result.test


def interceptor_terrain_body(proof):
    """The concrete Test's one-shot injury and actual Staff hand use."""
    from towr.domain.pc_actor_models import pc_actor_injury
    state,actor=proof.source,proof.actor_id
    injury=pc_actor_injury(state,actor)
    from towr.domain.injury_models import CharacterInjuryState
    if type(injury) is CharacterInjuryState:
        from towr.domain.pc_terrain_models import _staff_support
        from towr.domain.pc_weapon_intent_models import weapon_use_hand
        staff=_staff_support(state,actor)
        from towr.domain.pc_actor_models import pc_actor_character_body
        from towr.domain.pc_heavy_wound_models import critical_for_hand
        injury=critical_for_hand(pc_actor_character_body(state,actor),weapon_use_hand(staff))
        if actor in state.source.pc_activation_order:
            from towr.domain.pc_melee_result_models import pc_after_test
            injury=pc_after_test(state,actor,injury)
        else:
            from towr.domain.pc_npc_champion_models import npc_champion_after_test
            injury=npc_champion_after_test(state,actor,injury)
    from towr.domain.pc_troll_hag_models import offturn_whirlpool
    whirlpool=offturn_whirlpool(proof)
    if proof.result.effective_successes<(1 if whirlpool is None else whirlpool.minimum_successes):
        from towr.rules.condition_effect_resolution import resolve_condition_application
        applied=resolve_condition_application(ConditionApplicationRequest(proof.id+':prone',injury.conditions,
            Condition.PRONE,'RULE-COMBAT-013:difficult-terrain-traversal'))
        injury=replace(injury,conditions=applied.state)
    return injury


def project_interceptor_movement(state,proof):
    if type(proof) is PcInterceptorMovementProof:
        return dict(proof.result.updates)
    if type(proof) is not PcInterceptorTerrainProof:return {}
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
    updates=pc_prayer_test_resource_updates(state,proof.fate)
    injury=interceptor_terrain_body(proof)
    from towr.domain.pc_morr_body_models import put_morr_body
    from towr.domain.injury_models import CharacterInjuryState
    if type(injury) is CharacterInjuryState:put_morr_body(state,updates,proof.actor_id,injury=injury)
    else:
        from towr.domain.pc_actor_models import pc_actor_npc_update
        updates.update(pc_actor_npc_update(state,proof.actor_id,injury=injury))
    from towr.domain.pc_troll_hag_models import offturn_whirlpool_wound
    offturn_whirlpool_wound(state,proof,updates)
    # Off-turn terrain does not spend the actor's later own-turn Run/Charge
    # allowance. An actual own-turn crossing keeps the existing spatial fact.
    if state.round_state.active_turn is not None and state.round_state.active_turn.actor_id==proof.actor_id:
        usage=state.battlefield.spatial.difficult_terrain_tested_entity_ids
        if proof.actor_id not in usage:
            updates['battlefield']=replace(state.battlefield,spatial=replace(state.battlefield.spatial,
                difficult_terrain_tested_entity_ids=(*usage,proof.actor_id)))
    from towr.domain.faith_morr_interceptor_models import MorrInterceptorTerrain
    from towr.domain.faith_morr_death_models import append_morr_mortality
    updates['morr_protections']=tuple(append_morr_mortality(ledger,MorrInterceptorTerrain(proof))
        if not ledger.dead and ledger.target_id==proof.actor_id else ledger for ledger in state.morr_protections)
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof.result)
    return updates


INTERCEPTOR_MOVEMENT_PROOFS=(PcInterceptorMovementProof,PcInterceptorTerrainProof)
