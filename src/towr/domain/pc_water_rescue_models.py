"""Actual Manann drift-body bindings and conditional current-driven rescue.

A future-body template remains a separate explicit GM source. Binding it to
its real arriving body does not lend that body its summoner's observance.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_world_favour_models import ManannWaterFacts,ManannWaterProtection,manann_water_protection
from towr.domain.water_scene_models import ManannRescueEvent,WaterRescuePhase

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_portal_prayer_models import PortalRouteSegmentRequest,PortalRouteSegmentResult


def water_body_source_ids(state,reference):
    from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
    if type(reference) is not MiraclePatientSource or not _same(reference,replace(reference)):
        raise TypeError('water body permission retains its exact finite source identity')
    if reference.kind is MiraclePatientKind.MOUNT_COMPANION:
        from towr.domain.pc_actor_models import _companions
        pairs=tuple((row.snapshot.state.actor_id,row.rider_id) for row in _companions(state))
    elif reference.kind is MiraclePatientKind.PRAYER_SUMMON:
        from towr.domain.pc_summon_registry_models import pc_summon_bank
        pairs=tuple((row.source.actor_id,row.source.summoner_id) for row in pc_summon_bank(state))
    else:
        from towr.domain.pc_reinforcement_models import pc_reinforcement_bank
        from towr.domain.pc_miracle_models import PcMiracleProof
        pairs=tuple((row.source.actor_id,row.source.summoner_id) for row in pc_reinforcement_bank(state)
            if type(row.source.proof) is PcMiracleProof and row.source.proof.offer.id==reference.offer_id
            and row.source.arrival.spec.id==reference.reinforcement_id)
    from towr.domain.pc_actor_models import pc_actor_side
    return tuple(actor for actor,owner in pairs if (reference.owner_id is None or owner==reference.owner_id)
        and (not reference.same_side_only or pc_actor_side(state,actor) is pc_actor_side(state,owner)))


@dataclass(frozen=True,slots=True)
class BoundManannWaterFacts:
    source:PcMeleeState
    template:ManannWaterFacts
    actor_id:str
    facts:ManannWaterFacts=field(init=False)
    protection:ManannWaterProtection=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_faith_models import actor_faith
        if type(self.source) is not PcMeleeState or type(self.template) is not ManannWaterFacts:
            raise TypeError('Manann water binding retains its genuine current frame and original concrete GM template')
        context=self.source.source.battlefield.faith_context
        world=None if context is None else context.world
        if world is None or not any(_same(self.template,row) for row in world.manann_water):
            raise ValueError('Manann water binding cannot invent or replace its actual scene context')
        if self.template.body_source is None:
            if self.template.actor_id!=self.actor_id:raise ValueError('Manann water context belongs to another actual body')
            facts=self.template
        else:
            if self.actor_id not in water_body_source_ids(self.source,self.template.body_source):
                raise ValueError('Manann water context cannot borrow an unrelated future body or absent arrival')
            # The original typed permission is retained above and revalidated
            # against the actual bank. This is a named binding, not a frame or
            # a replacement of an existing participant/source description.
            facts=replace(self.template,actor_id=self.actor_id,body_source=None)
        owner=actor_faith(self.source,self.actor_id)
        if owner is None:raise ValueError('Manann water protection belongs to this body\'s own acquired Faith')
        object.__setattr__(self,'facts',facts)
        object.__setattr__(self,'protection',manann_water_protection(owner.observance,facts))


def bound_manann_water_facts(state,actor,*,context_id=None):
    from towr.domain.pc_faith_models import actor_faith
    if actor_faith(state,actor) is None:return ()
    context=state.source.battlefield.faith_context
    world=None if context is None else context.world
    if world is None:return ()
    return tuple(BoundManannWaterFacts(state,row,actor) for row in world.manann_water
        if (context_id is None or row.context_id==context_id) and (row.actor_id==actor
            or row.body_source is not None and actor in water_body_source_ids(state,row.body_source)))


def _phase_ready(state,event,actor):
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor or state.round_state.round_number!=event.round_number:return False
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return False
    if event.phase is WaterRescuePhase.END_OWN_TURN:
        from towr.domain.pc_water_hazard_models import _end_phase_ready
        return _end_phase_ready(state)
    # Native admission fences this obligatory phase before ordinary actions.
    # A later action/free move cannot retroactively become the turn's start.
    return not turn.action_slots and actor not in state.battlefield.spatial.free_move_used_entity_ids


def _eligible(state,event,actor):
    from towr.domain.pc_miracle_patient_models import miracle_patient_present
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    if not miracle_patient_present(state,actor) or _confirmed_dead(state,actor,pc_actor_injury(state,actor)):return False
    if not _phase_ready(state,event,actor):return False
    if state.battlefield.spatial.placement_for(actor).zone_id!=event.origin_zone_id:return False
    sources=bound_manann_water_facts(state,actor,context_id=event.context_id)
    return any(row.template.actor_id==event.actor_id and row.template.body_source==event.body_source
        and row.facts.cast_adrift and row.protection.eventual_rescue_destination_id==event.destination_zone_ids[-1]
        for row in sources)


def _candidate(state):
    from towr.domain.pc_water_movement_models import water_scene
    scene=water_scene(state)
    if scene is None:return None
    used={(row.event.id,row.actor_id) for row in state.history if type(row) is PcWaterRescueProof}
    for event in scene.rescues:
        actors=(event.actor_id,) if event.actor_id is not None else water_body_source_ids(state,event.body_source)
        for actor in actors:
            if (event.id,actor) not in used and _eligible(state,event,actor):return event,actor
    return None


@dataclass(frozen=True,slots=True)
class PcWaterRescueRequest:
    source:PcMeleeState
    event:ManannRescueEvent
    actor_id:str
    id:str=field(init=False)
    segment:PortalRouteSegmentRequest=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_portal_prayer_models import PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,pc_portal_segment_view
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        if type(self.source) is not PcMeleeState or type(self.event) is not ManannRescueEvent:
            raise TypeError('Manann rescue retains its complete genuine current source and concrete conditional event')
        if not _same(_candidate(self.source),(self.event,self.actor_id)):
            raise ValueError('Manann rescue is detached, late, repeated, absent or belongs to another body/context')
        identifier=self.source.source.id+':water-rescue:'+self.event.id+':'+self.actor_id
        route=(() if self.event.destination_zone_ids==(self.event.origin_zone_id,)
            else self.event.destination_zone_ids)
        plan=PortalMovementPlan(self.actor_id,self.source.round_state,self.source.battlefield,
            pc_actor_injury(self.source,self.actor_id).conditions,pc_battlefield_actor_speed(self.source,self.actor_id),
            route,(),PortalMovementBudget.FORCED,
            physical_path_ids=self.event.destination_path_ids)
        segment=PortalRouteSegmentRequest(identifier+':route',pc_portal_segment_view(self.source),plan)
        from towr.domain.pc_portal_prayer_models import _segment_paths
        _segment_paths(segment)  # all actual Portal/path facts exist before any die
        object.__setattr__(self,'id',identifier);object.__setattr__(self,'segment',segment)


@dataclass(frozen=True,slots=True)
class PcWaterRescueProof:
    request:PcWaterRescueRequest
    result:PortalRouteSegmentResult

    def __post_init__(self):
        from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult
        if type(self.request) is not PcWaterRescueRequest or type(self.result) is not PortalRouteSegmentResult:
            raise TypeError('actual Manann rescue retains its complete source and ordered physical result')
        canonical=replace(self.request)
        if not _same(canonical,self.request) or not _same(self.result.request,canonical.segment):
            raise ValueError('Manann rescue changed its original actual route/context/body source')
        checked=replace(self.result)
        if (not _same(checked,self.result) or checked.updates.keys()!=self.result.updates.keys()
                or any(not _same(checked.updates[key],self.result.updates[key]) for key in checked.updates)):
            raise ValueError('Manann rescue changed an actual ordered physical/Test result')

    @property
    def source(self):return self.request.source
    @property
    def actor_id(self):return self.request.actor_id
    @property
    def event(self):return self.request.event
    @property
    def id(self):return self.request.id
    @property
    def portal_histories(self):return self.result.histories
    @property
    def portal_sides(self):return self.result.sides
    @property
    def battlefield(self):return self.result.battlefield
    @property
    def segments(self):return (self.result,)
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return pc_portal_test_spends(self.result.ordered_test_fates)


def expected_pc_water_rescue(state):
    actual=_candidate(state)
    return None if actual is None else PcWaterRescueRequest(state,*actual)


def execute_pc_water_rescue(request,rng,decisions=None):
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    return PcWaterRescueProof(request,execute_pc_portal_segment(request.segment,rng,decisions))


def apply_pc_water_rescue(before,proof,updates):
    if type(proof) is not PcWaterRescueProof or proof.source is not before:
        raise ValueError('Manann rescue changed its complete preceding source')
    canonical=replace(proof)
    if not _same(canonical,proof):raise ValueError('Manann rescue changed its canonical actual source/result')
    updates.update(canonical.result.updates)
