"""Actual forced flight routes, followed by their ordinary Hazard owner.

A receipt commits movement and Portal prices, not an avoidance Test or Wound.
Only a subsequent actual falling receipt may settle the resulting Hazard.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_portal_forced_models import PortalForcedPhase,PortalForcedRouteOutcome
from towr.domain.faith_portal_scene_models import PortalRouteRelation
from towr.domain.faith_prayer_test_models import _same
from towr.domain.pc_battlefield_models import PcBattlefieldState,battlefield_is_midair,battlefield_ground_below
from towr.domain.pc_portal_prayer_models import (
    PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,PortalRouteSegmentResult,
    PortalPhysicalView,pc_portal_segment_view,pc_portal_touches_route,pc_portal_physical_subjects,
    _scene,_segment_paths,_current_source,_portal_creature,execute_pc_portal_segment,
)

if TYPE_CHECKING:
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_mount_models import PcDismountProof,CarpetMount
    from towr.domain.pc_companion_landing_models import PcCompanionLandingProof
    from towr.domain.pc_monster_landing_models import PcMonsterLandingProof
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd
    from towr.domain.pc_spatial_miscast_models import PcMiscastTransport


def _candidate(before):
    from towr.domain.pc_mount_models import PcDismountProof,CarpetMount
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_companion_landing_models import expected_companion_landing
    spec=before.source.battlefield
    if (spec is None or before.battlefield is None or before.pending or before.pending_wound is not None
            or spec.water is None and (spec.faith_context is None or spec.faith_context.portal_scene is None)):
        return None
    from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
    if expected_pc_mount_retention(before) is not None:return None
    completed={row.producer_index for row in before.history if type(row) is PcPortalForcedMovementProof
        and row.phase is PortalForcedPhase.FALL}
    completed.update(row.request.dismount_history_index for row in before.history if type(row) is PcFallingProof
        and row.request.pet is None)
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd
    from towr.domain.pc_spatial_miscast_models import miscast_transport_from_proof
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance,current_bilocation_target
    for index,row in enumerate(before.history):
        if index in completed:continue
        transport = miscast_transport_from_proof(row)
        if transport is not None:
            actor = transport.falling_actor_id
            if actor is None:continue
            row = transport
        elif type(row) is PcSpectralEnd:
            actor=row.falling_actor_id
            if actor is None:continue
        elif type(row) is PcDismountProof:
            actor=row.actor_id
            if row.state.mount is CarpetMount.FLYING_CARPET and not battlefield_is_midair(
                    before.battlefield,row.state.carpet_zone_id,zone=True):continue
        elif type(row) is PcBilocationAppearance and row.falling_body is not None:
            actor=row.bodies.source.caster_id
            if current_bilocation_target(before,actor)!=row.falling_body:continue
        else:continue
        if not battlefield_is_midair(before.battlefield,actor):continue
        origin=before.battlefield.spatial.placement_for(actor).zone_id
        path=(battlefield_ground_below(before.battlefield,origin),)
        if pc_portal_touches_route(before,actor,path):return actor,PortalForcedPhase.FALL,index,row,path
    from towr.domain.pc_monster_landing_models import expected_monster_landing
    landing=expected_companion_landing(before) or expected_monster_landing(before)
    if landing is not None:
        actor=landing.actor_id;path=(landing.battlefield.spatial.placement_for(actor).zone_id,)
        if pc_portal_touches_route(before,actor,path):
            return actor,PortalForcedPhase.COMPULSORY_LANDING,len(before.history),landing,path
    return None


def _plan(view,actor,path,*,path_ids=()):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    return PortalMovementPlan(actor,view.round_state,view.battlefield,pc_actor_injury(view,actor).conditions,
        pc_battlefield_actor_speed(view,actor),path,(),PortalMovementBudget.FORCED,physical_path_ids=path_ids)


def _outcomes(request):
    """Resolve every possibly refused physical crossing before any die."""
    segment=PortalRouteSegmentRequest(request.id+':route',pc_portal_segment_view(request.source),
        _plan(request.source,request.actor_id,request.path))
    outcomes=[]
    subjects=pc_portal_physical_subjects(request.source,request.actor_id)
    for first,last,relations in _segment_paths(segment):
        current=first
        ordered=sorted(((offer,route) for offer,route in relations if route.relation is PortalRouteRelation.CROSSING),
            key=lambda row:row[1].crossing_order)
        for offer,route in ordered:
            active=any(history.threshold.shape.boundary_id==offer.shape.boundary_id
                and history.active and _current_source(request.source,history.threshold.source).active
                for history in segment.view.histories)
            applicable=tuple(_portal_creature(request.source,actor,attached,effective=active)
                for actor,attached in subjects)
            if active and any(row is not None for row in applicable):
                outcome=next((row for row in _scene(request.source).forced_outcomes
                    if (row.boundary_id,row.route_id,row.phase,row.blocked_zone_id)==
                    (offer.shape.boundary_id,route.id,request.phase,current)),None)
                if outcome is None:
                    raise ValueError('forced Portal crossing needs its actual GM blocked-route outcome before any Test')
                if outcome.destination_zone_id in dict(request.source.battlefield.air_to_ground):
                    raise ValueError('a refused forced route cannot leave its body hovering in midair')
                if outcome.hazard is not None:
                    from towr.domain.pc_falling_models import validate_falling_companion_mortality,falling_hazard_rating
                    rating,_,_=falling_hazard_rating(request.source,request.actor_id,outcome.hazard)
                    validate_falling_companion_mortality(request.source,request.actor_id,rating,
                        outcome.hazard.failure_causes_wound,hazard=outcome.hazard)
                    from towr.domain.pc_falling_models import validate_concrete_hazard_mortality
                    validate_concrete_hazard_mortality(request.source,request.actor_id,outcome.hazard,rating)
                    from towr.domain.condition_models import Condition
                    if rating>0 and Condition.STAGGERED in outcome.hazard.failure_conditions:
                        validate_falling_companion_mortality(request.source,request.actor_id,1,
                            True,hazard=outcome.hazard,stagger_price=True)
                from towr.domain.condition_models import Condition
                if outcome.hazard is not None and Condition.ABLAZE in outcome.hazard.failure_conditions:
                    from towr.domain.pc_falling_models import prepare_hazard_avoidance
                    from towr.domain.pc_weapon_area_models import ABLAZE_HAZARD_RULE_ID
                    from towr.domain.resolution_models import HazardExposureRequest
                    from towr.domain.test_models import Skill
                    # The concrete future symptom needs a real Endurance
                    # source now, rather than discovering a missing Skill
                    # after a Portal Test or accepted Wound.
                    exposure=HazardExposureRequest(request.id+':fire-source',request.id+':fire-source:test',
                        2,Skill.ENDURANCE,ABLAZE_HAZARD_RULE_ID,True,())
                    prepare_hazard_avoidance(request.source,request.actor_id,exposure,environmental=True)
                outcomes.append(outcome)
            current=route.crossing_zone_id
    return segment,tuple(outcomes)


@dataclass(frozen=True,slots=True)
class PcPortalForcedMovementRequest:
    id:str
    source:PcMeleeState
    actor_id:str
    phase:PortalForcedPhase
    producer_index:int
    producer:PcDismountProof|PcCompanionLandingProof|PcMonsterLandingProof|PcSpectralEnd|PcMiscastTransport|PcBilocationAppearance
    path:tuple[str,...]

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('forced Portal movement retains its exact complete native preceding source')
        if type(self.id) is not str or self.id!=self.source.source.id+':portal-forced:'+str(len(self.source.history)):
            raise ValueError('forced Portal receipt retains its actual once-only source history identity')
        actual=_candidate(self.source)
        if actual is None or not _same(actual,(self.actor_id,self.phase,self.producer_index,self.producer,self.path)):
            raise ValueError('forced Portal route changed its actual dismount/landing clock or physical source')
        _outcomes(self)


def expected_pc_portal_forced_movement(before):
    actual=_candidate(before)
    if actual is None:return None
    return PcPortalForcedMovementRequest(before.source.id+':portal-forced:'+str(len(before.history)),before,*actual)


def pc_portal_forced_movement_pending(view):
    """Query actual mandatory work on either a native frame or its replay view."""
    return _candidate(view) is not None


def build_pc_portal_forced_movement(before):
    request=expected_pc_portal_forced_movement(before)
    if request is None:raise ValueError('no actual forced route touches this Portal scene')
    return request


def _materialize(request,segments):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    if type(segments) is not tuple or not segments or any(type(row) is not PortalRouteSegmentResult for row in segments):
        raise TypeError('forced Portal movement keeps its finite actual canonical segments')
    initial,outcomes=_outcomes(request)
    expected=initial;changes={};outcome=None
    for index,result in enumerate(segments):
        if not _same(expected,result.request):raise ValueError('forced Portal segment changed its actual phase source/path')
        canonical=replace(result)
        if (not _same(canonical,result) or result.updates.keys()!=canonical.updates.keys()
                or any(not _same(result.updates[key],canonical.updates[key]) for key in canonical.updates)):
            raise ValueError('forced Portal segment changed its derived body/field prices')
        changes.update(canonical.updates)
        if index:
            if result.blocked:raise ValueError('GM fallback cannot retry or cross a refused Portal')
            continue
        if result.blocked:
            failed=result.crossings[-1]
            zone=result.battlefield.spatial.placement_for(request.actor_id).zone_id
            outcome=next((row for row in outcomes if row.boundary_id==failed.request.geometry.boundary_id
                and row.blocked_zone_id==zone),None)
            if outcome is None:raise ValueError('forced route omitted its actual refused physical outcome')
            view=PortalPhysicalView(MorrPhysicalView(request.source,dict(changes)),result.histories,result.sides)
            expected=PortalRouteSegmentRequest(request.id+':blocked-outcome',view,
                _plan(view,request.actor_id,outcome.resolution_zone_ids,path_ids=outcome.resolution_path_ids))
        elif len(segments)!=1:raise ValueError('an unblocked forced route cannot apply an unused conditional GM outcome')
    if segments[0].blocked and len(segments)!=2 or not segments[0].blocked and len(segments)!=1:
        raise ValueError('forced route must apply exactly its actual blocked outcome, without omitted/replayed phases')
    field=segments[-1].battlefield
    if battlefield_is_midair(field,request.actor_id):
        raise ValueError('forced falling or compulsory landing must reach a real supported ground position')
    if request.phase is PortalForcedPhase.COMPULSORY_LANDING:
        used=field.spatial.free_move_used_entity_ids
        if request.actor_id in used:raise ValueError('mandatory landing cannot spend a second free movement')
        field=replace(field,spatial=replace(field.spatial,free_move_used_entity_ids=(*used,request.actor_id)))
        changes['battlefield']=field
    return changes,field,outcome


@dataclass(frozen=True,slots=True)
class PcPortalForcedMovementProof:
    request:PcPortalForcedMovementRequest
    segments:tuple[PortalRouteSegmentResult,...]
    updates:dict=field(init=False,repr=False,compare=False)
    battlefield:PcBattlefieldState=field(init=False)
    outcome:PortalForcedRouteOutcome|None=field(init=False)

    def __post_init__(self):
        if type(self.request) is not PcPortalForcedMovementRequest:
            raise TypeError('forced Portal proof keeps its actual typed preparation')
        replace(self.request)
        changes,field_value,outcome=_materialize(self.request,self.segments)
        object.__setattr__(self,'updates',changes);object.__setattr__(self,'battlefield',field_value)
        object.__setattr__(self,'outcome',outcome)

    @property
    def source(self):return self.request.source
    @property
    def id(self):return self.request.id
    @property
    def actor_id(self):return self.request.actor_id
    @property
    def phase(self):return self.request.phase
    @property
    def producer_index(self):return self.request.producer_index
    @property
    def producer(self):return self.request.producer
    @property
    def portal_histories(self):return self.segments[-1].histories
    @property
    def portal_sides(self):return self.segments[-1].sides
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return tuple(spend for segment in self.segments for spend in pc_portal_test_spends(segment.ordered_test_fates))


def execute_pc_portal_forced_movement(request,rng,decisions=None):
    if type(request) is not PcPortalForcedMovementRequest:raise TypeError('forced movement needs its actual request')
    replace(request)
    first,_=_outcomes(request)
    segments=(execute_pc_portal_segment(first,rng,decisions),)
    if segments[0].blocked:
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        result=segments[0];zone=result.battlefield.spatial.placement_for(request.actor_id).zone_id
        _,outcomes=_outcomes(request)
        boundary=result.crossings[-1].request.geometry.boundary_id
        outcome=next(row for row in outcomes if row.boundary_id==boundary and row.blocked_zone_id==zone)
        view=PortalPhysicalView(MorrPhysicalView(request.source,result.updates),result.histories,result.sides)
        fallback=PortalRouteSegmentRequest(request.id+':blocked-outcome',view,
            _plan(view,request.actor_id,outcome.resolution_zone_ids,path_ids=outcome.resolution_path_ids))
        segments=(*segments,execute_pc_portal_segment(fallback,rng,decisions))
    return PcPortalForcedMovementProof(request,segments)


def apply_pc_portal_forced_movement(before,proof,updates):
    if type(proof) is not PcPortalForcedMovementProof or proof.source is not before:
        raise ValueError('forced Portal movement must extend its exact full native preceding source')
    canonical=replace(proof)
    if (not _same(proof,canonical) or proof.updates.keys()!=canonical.updates.keys()
            or any(not _same(proof.updates[key],canonical.updates[key]) for key in canonical.updates)):
        raise ValueError('forced Portal receipt changed its actual canonical prices/field')
    updates.update(canonical.updates)
