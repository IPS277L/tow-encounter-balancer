"""One actual ground dismount and its committed on-foot Portal movement.

PG124 permits dismounting as part of movement. The real animal stays before
the threshold under the accepted C47 waiting/Recover policy. This adapter
neither manufactures Prone nor grants a second free move, action or mount HP.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent,PortalMovementPlan,PortalMovementBudget,PortalPhysicalView,
    PortalRouteSegmentRequest,PortalRouteSegmentResult,_id,_scene,_voluntary_portal_actor,
    pc_portal_physical_subjects,pc_portal_histories,pc_portal_sides,_portal_movement_body_price,
    execute_pc_portal_segment,pc_portal_shared_sides,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_mount_models import PcMountedState
    from towr.domain.pc_companion_models import PcMountCompanionState
    from towr.domain.pc_battlefield_models import PcBattlefieldState


def _mounted_sides(before,actor,body_id,identifier):
    """One actual mounted location can witness both bodies' physical side."""
    return pc_portal_shared_sides(pc_portal_sides(before),actor,body_id,identifier+':side')


def _prepare(request):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    from towr.domain.pc_mount_retention_models import _retained_battlefield
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available
    from towr.domain.movement_models import FreeMovementRequest
    from towr.rules.free_movement_resolution import resolve_free_movement
    from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
    from towr.domain.pc_acrobatic_models import actor_acrobatic_source
    before=request.source;actor=request.actor_id
    original_field,_,_=_voluntary_portal_actor(before,actor)
    _scene(before)
    if battlefield_is_midair(original_field,actor):
        raise ValueError('airborne voluntary dismount needs its actual falling/landing continuation before Portal movement')
    subjects=pc_portal_physical_subjects(before,actor)
    if len(subjects)!=2:raise ValueError('voluntary Portal dismount requires the actual still-ridden animal')
    body_id,attached=subjects[1]
    body=replace(attached.current_body,retained_since_round=before.round_state.round_number)
    mount=replace(attached.mounted,mounted=False)
    battlefield=_retained_battlefield(original_field,actor,body_id,body.stored_spatial_usage)
    changes=dict(mounts=tuple(mount if row.actor_id==actor else row for row in before.mounts),
        companions=tuple(body if row.rider_id==actor else row for row in before.companions),
        battlefield=battlefield,morr_protections=before.morr_protections)
    if actor in before.source.npc_activation_order:
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        current=MorrPhysicalView(before,changes)
        resilience=npc_current_resilience(current,actor,mounted=False)
        changes['enemies']=tuple(replace(row,state=replace(row.state,current_resilience=resilience))
            if row.state.actor_id==actor else row for row in current.enemies)
    _portal_movement_body_price(before,changes,actor,request.id+':dismount-body-use')
    current=MorrPhysicalView(before,dict(changes));injury=pc_actor_injury(current,actor)
    speed=pc_battlefield_actor_speed(current,actor)
    intent=request.intent
    if type(intent) is PcPortalLocalMoveIntent:
        replace(intent)
        if (intent.id!=request.id+':local' or intent.actor_id!=actor
                or intent.zone_id!=battlefield.spatial.placement_for(actor).zone_id):
            raise ValueError('on-foot local intent changed its actual dismount source, actor or Zone')
        path=();close=intent.close_to_ids
        local=(intent.boundary_id,intent.from_side,intent.to_side)
    elif type(intent) is tuple:
        path=intent;close=();local=(None,None,None)
        if not path or any(type(zone) is not str or not zone.strip() for zone in path):
            raise TypeError('on-foot Portal dismount needs an exact nonempty Zone route or a concrete local side intent')
        movement=FreeMovementRequest(request.id+':foot',before.round_state,battlefield.spatial,
            actor,speed,injury.conditions,path,path_entity_ids=pc_enemy_path_blockers(current,actor,path),
            acrobatic=actor_acrobatic_source(current,actor))
        resolve_free_movement(movement)
    else:raise TypeError('Portal dismount retains only its finite local or actual Zone-route intent')
    if not battlefield_path_available(current,actor,path,close_to_ids=close):
        raise ValueError('the actual on-foot dismount route is blocked independently of Portal permissions')
    plan=PortalMovementPlan(actor,before.round_state,battlefield,injury.conditions,speed,path,close,
        PortalMovementBudget.FREE,*local)
    view=PortalPhysicalView(current,pc_portal_histories(before),_mounted_sides(before,actor,body_id,request.id))
    segment=PortalRouteSegmentRequest(request.id+':foot',view,plan)
    return dict(previous_mount=attached.mounted,mount=mount,previous_body=attached.current_body,body=body,
        plan=plan,updates=changes,segment_request=segment)


@dataclass(frozen=True,slots=True)
class PcPortalDismountRequest:
    id:str
    source:PcMeleeState
    actor_id:str
    intent:PcPortalLocalMoveIntent|tuple[str,...]
    previous_mount:PcMountedState=field(init=False)
    mount:PcMountedState=field(init=False)
    previous_body:PcMountCompanionState=field(init=False)
    body:PcMountCompanionState=field(init=False)
    plan:PortalMovementPlan=field(init=False)
    updates:dict=field(init=False,repr=False,compare=False)
    segment_request:PortalRouteSegmentRequest=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,pc_melee_action_id
        if type(self.source) is not PcMeleeState:raise TypeError('Portal dismount retains its actual full preceding native frame')
        _id(self.id);_id(self.actor_id)
        expected=pc_melee_action_id(self.source,self.actor_id)+':portal-dismount:'+str(len(self.source.history))
        if self.id!=expected:raise ValueError('Portal dismount changed its actual current turn/history identity')
        for name,value in _prepare(self).items():object.__setattr__(self,name,value)


@dataclass(frozen=True,slots=True)
class PcPortalDismountMovementProof:
    request:PcPortalDismountRequest
    result:PortalRouteSegmentResult

    def __post_init__(self):
        if type(self.request) is not PcPortalDismountRequest or type(self.result) is not PortalRouteSegmentResult:
            raise TypeError('actual Portal dismount retains its concrete request and complete on-foot result')
        canonical=replace(self.request)
        if (not _same(self.request,canonical) or type(self.request.updates) is not dict
                or self.request.updates.keys()!=canonical.updates.keys()
                or any(not _same(self.request.updates[key],canonical.updates[key]) for key in canonical.updates)):
            raise ValueError('Portal dismount changed its actual source-bound animal, price or prepared foot phase')
        if not _same(self.result.request,canonical.segment_request):
            raise ValueError('Portal dismount changed its committed on-foot phase after the actual physical separation')
        checked=replace(self.result)
        if (not _same(self.result,checked) or type(self.result.updates) is not dict
                or self.result.updates.keys()!=checked.updates.keys()
                or any(not _same(self.result.updates[key],checked.updates[key]) for key in checked.updates)):
            raise ValueError('Portal dismount changed its actual foot crossings, body or resource updates')

    @property
    def source(self):return self.request.source
    @property
    def id(self):return self.request.id
    @property
    def actor_id(self):return self.request.actor_id
    @property
    def history_index(self):return len(self.source.history)
    @property
    def previous_mount(self):return self.request.previous_mount
    @property
    def mount(self):return self.request.mount
    @property
    def previous_body(self):return self.request.previous_body
    @property
    def body(self):return self.request.body
    @property
    def battlefield(self):
        field=self.result.battlefield;used=field.spatial.free_move_used_entity_ids
        return (field if self.actor_id in used else replace(field,spatial=replace(field.spatial,
            free_move_used_entity_ids=(*used,self.actor_id))))
    @property
    def updates(self):return {**self.request.updates,**self.result.updates,'battlefield':self.battlefield}


def build_pc_portal_dismount(source,actor_id,intent):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier=pc_melee_action_id(source,actor_id)+':portal-dismount:'+str(len(source.history))
    return PcPortalDismountRequest(identifier,source,actor_id,intent)


def execute_pc_portal_dismount(request,rng,decisions=None):
    if type(request) is not PcPortalDismountRequest:raise TypeError('Portal dismount needs its actual typed preparation')
    return PcPortalDismountMovementProof(request,execute_pc_portal_segment(request.segment_request,rng,decisions))


def apply_pc_portal_dismount(before,proof,updates):
    if type(proof) is not PcPortalDismountMovementProof or proof.source is not before:
        raise ValueError('Portal dismount extends only its exact actual preceding native frame')
    canonical=replace(proof)
    if not _same(proof,canonical):raise ValueError('Portal dismount changed its actual canonical source/result')
    updates.update(canonical.updates)


@dataclass(frozen=True,slots=True)
class PortalRetainedBodySource:
    """The actual C47 dismount, not an invented Back in the Saddle Talent."""
    proof:PcPortalDismountMovementProof

    def __post_init__(self):
        if type(self.proof) is not PcPortalDismountMovementProof or not _same(self.proof,replace(self.proof)):
            raise TypeError('retained Portal animal keeps its complete actual voluntary dismount receipt')

    @property
    def actor_id(self):return self.proof.actor_id
    @property
    def mount_id(self):return self.proof.body.snapshot.state.actor_id
