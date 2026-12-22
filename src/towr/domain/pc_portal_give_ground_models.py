"""C48: one actual retreat attempt and the original impact's unpaid price.

Portal Tests never reroll the strike. A refused retreat returns to the
existing repeated-Stagger owner with Give Ground excluded for that impact.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, StaggerChoice, StaggerResult
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, ProfileStateChangeRequest
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.pc_portal_prayer_models import (
    PortalMovementPlan, PortalMovementBudget, PortalRouteSegmentRequest,
    PortalRouteSegmentResult, pc_portal_segment_view, execute_pc_portal_segment,
)
from towr.domain.resolution_models import (
    GiveGroundRequest, GiveGroundResolutionRequest, GiveGroundResolutionResult,
    ConditionAfterGiveGroundRequest, ConditionAfterGiveGroundResult,
    StaggerImpactRequest, StaggerImpactResult, MonstrosityReactionResolutionRequest,
    MonstrosityReactionResolutionResult, MonstrousFlightReactionContext,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState, PcAttackProof
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.fate_models import FateGloriousSpendResult


@dataclass(frozen=True, slots=True)
class PendingPortalGiveGround:
    history_index: int
    producer: PcAttackProof | PcDemigryphStrikeProof | PcImmediateStrikeProof | PcBitterStaggerProof | PcHazardStaggerProof | PcCleavingTargetProof | PcWarpedFormTargetProof | PcBlunderbussTargetProof | PcRiposteProof | PcMagicEffectProof
    impact: StaggerImpactRequest | None
    selected_stagger: StaggerResult | None
    inflictor_id: str | None
    friendly_source: bool
    reaction: MonstrosityReactionResolutionRequest | None = None

    @property
    def actor_id(self):
        if self.reaction is not None:return self.reaction.source.target_id
        return self.producer.task.target_id if self.impact is None else self.impact.target_id

    @property
    def source_id(self):
        if self.reaction is not None:return self.reaction.source.resolution_id
        return self.producer.task.id if self.impact is None else self.impact.id


def _actual_toxin_producer(proof):
    """An ordinary toxin retreat retains its actual admitted Hazard source."""
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,hazard_stagger_origin
    if type(proof) is not PcHazardStaggerProof:return False
    from towr.domain.pc_ingestion_models import PcIngestionProof
    original,_=hazard_stagger_origin(proof.source,proof.hazard_id)
    return type(original) is PcIngestionProof


def _admitted_retreat(state,proof):
    from towr.domain.pc_water_movement_models import water_scene
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    return (proof.request.pending.reaction is not None or pc_attached_monstrosity(proof.source,proof.actor_id) is not None or bool(getattr(state,'faith_actors',())) or water_scene(state) is not None
        or _actual_toxin_producer(proof.request.pending.producer)
        or type(proof.request.pending.producer) in (PcRiposteProof,PcMagicEffectProof))


def pending_pc_portal_give_ground(state):
    """Finite actual producers; neither an actor name nor a raw flag is proof."""
    from towr.domain.pc_water_movement_models import water_scene
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    physical_routes=bool(getattr(state,'faith_actors',())) or water_scene(state) is not None or (
        state.pending_actor_id is not None and pc_attached_monstrosity(state,state.pending_actor_id) is not None)
    if state.pending_wound is not None or not state.pending or type(state.pending[0]) is not GiveGroundRequest:
        return None
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof, _paid_for_impact
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof, PcCleavingStartProof
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof, STAGGER_WAVE_ACTIVATION_TYPES
    from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_magic_models import PcMagicEffectProof, magic_damage_ground_context, magic_effect_stagger_request
    from towr.rules.kernel import stagger_impact_request_for_kernel
    wanted = state.pending[0]
    from towr.domain.pc_monstrosity_models import current_monstrosity_reaction, magic_reaction_attacker
    from towr.domain.resolution_models import GiveGroundDestinationPreference
    reaction = current_monstrosity_reaction(state)
    has_magic_reaction=any(type(row) is PcMagicEffectProof and row.monstrosity_reaction is not None
        and wanted in row.monstrosity_reaction.follow_ups for row in state.history)
    if reaction is not None or has_magic_reaction or wanted.destination_preference is GiveGroundDestinationPreference.VERTICAL_MIDAIR_IF_ABLE:
        if reaction is not None and wanted in reaction.result.follow_ups:
            from towr.domain.pc_give_ground_models import _source_attack
            index, attack, _ = _source_attack(state,wanted.resolution_id)
            return PendingPortalGiveGround(index,attack,None,None,attack.request.actor_id,False,reaction.request)
        for index in range(len(state.history)-1,-1,-1):
            proof=state.history[index]
            if type(proof) is PcMagicEffectProof and proof.monstrosity_reaction is not None and wanted in proof.monstrosity_reaction.follow_ups:
                request=proof.monstrosity_request
                return PendingPortalGiveGround(index,proof,None,None,
                    magic_reaction_attacker(state,proof.task),True,request)
        raise ValueError('Monstrous Flight lost its actual paid reaction')
    for index in range(len(state.history)-1, -1, -1):
        proof = state.history[index]
        if not physical_routes and type(proof) not in (PcRiposteProof,PcMagicEffectProof) and not _actual_toxin_producer(proof):continue
        owner = None
        friendly = False
        if type(proof) in pc_kernel_attack_types():
            result = pc_kernel_resolution(proof)
            if result.request_id != wanted.resolution_id: continue
            if result.stagger is None or not result.stagger.gave_ground: continue
            kernel = proof.request.kernel_request
            impact = stagger_impact_request_for_kernel(kernel,
                replace(kernel.target_state, conditions=result.stagger.state))
            owner = proof.request.actor_id
        elif type(proof) is PcMagicEffectProof:
            result=proof.result
            from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
            if proof.task.kind in (PcMagicTaskKind.CURSE_RETREAT,PcMagicTaskKind.STENCH_RESPONSE):
                if _same(wanted, result) and proof.task.target_id == state.pending_actor_id:
                    return PendingPortalGiveGround(index, proof, None, None, None, True)
                continue
            if proof.task.id!=wanted.resolution_id or type(result) is not StaggerImpactResult or not result.stagger.gave_ground:
                continue
            context=magic_damage_ground_context(state,proof.task)
            if context is None:
                raise ValueError('magical retreat lost its actual damage source')
            impact=magic_effect_stagger_request(state,proof.task)
            owner,friendly=context.attacker_id,True
        elif type(proof) in (PcRiposteProof, PcBitterStaggerProof, PcHazardStaggerProof, PcCleavingTargetProof,
                PcWarpedFormTargetProof, PcBlunderbussTargetProof):
            result = proof.result
            if proof.request.id != wanted.resolution_id: continue
            if result.stagger is None or not result.stagger.gave_ground: continue
            impact = proof.request
            if type(proof) is PcRiposteProof:
                owner = proof.defender_id
            elif type(proof) is PcHazardStaggerProof:
                # The actual environmental source has no creature inflictor.
                owner, friendly = None, True
            elif type(proof) is PcBitterStaggerProof:
                paid = _paid_for_impact(proof.source, proof)
                if paid is None: raise ValueError('Portal retreat lost its paid Bitter transfer')
                owner, friendly = proof.request.target_id, True
            elif type(proof) is PcCleavingTargetProof:
                wave = next((p for p in reversed(state.history[:index])
                    if type(p) is PcCleavingStartProof and p.wave_id == proof.wave_id), None)
                if wave is None: raise ValueError('Portal retreat lost its actual Cleaving wave')
                owner = wave.trigger.actor_id
            elif type(proof) is PcWarpedFormTargetProof:
                wave = next((p for p in reversed(state.history[:index])
                    if type(p) in STAGGER_WAVE_ACTIVATION_TYPES and p.activation_id == proof.activation_id), None)
                if wave is None: raise ValueError('Portal retreat lost its actual Warped Form wave')
                owner, friendly = wave.actor_id, True
            else:
                attack = next((p for p in reversed(state.history[:index])
                    if type(p) in pc_kernel_attack_types()
                    and p.request.kernel_request.id == proof.resolution_id), None)
                if attack is None: raise ValueError('Portal retreat lost its actual nearby shot')
                owner, friendly = attack.request.actor_id, True
        else:
            continue
        if impact.target_id != state.pending_actor_id or wanted not in result.follow_ups:
            raise ValueError('Portal retreat changed its actual pending target or selected price')
        return PendingPortalGiveGround(index, proof, impact, result.stagger, owner, friendly)
    if physical_routes:raise ValueError('Portal retreat has no connected actual Give Ground producer')
    return None


def _ground_request(state, pending):
    from towr.domain.pc_give_ground_models import pc_give_ground_context, give_ground_request
    actor = pending.actor_id
    origin = pending.producer.task.stench_origin_zone_id if pending.impact is None and pending.reaction is None else None
    context = pc_give_ground_context(state, actor, pending.inflictor_id,
        allow_friendly_source=pending.friendly_source, away_from_zone_id=origin,
        destination_preference=state.pending[0].destination_preference)
    if not context.can_leave:
        raise ValueError('the selected Portal retreat requires its actual legal route')
    return give_ground_request(state, state.pending[0], actor, pending.inflictor_id,
        context.destination_zone_id, away_from_zone_id=origin)


def portal_give_ground_route_unavailable(state, actor, destination):
    """Reject unproved routes and known bans without testing a future outcome."""
    from towr.domain.pc_portal_prayer_models import (pc_portal_touches_route,
        _segment_paths, _current_source, _portal_creature, pc_portal_physical_subjects)
    path = () if state.battlefield.spatial.placement_for(actor).zone_id == destination else (destination,)
    if not pc_portal_touches_route(state, actor, path): return False
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_portal_scene_models import PortalRouteRelation
    from towr.domain.faith_undead_prayer_models import UndeadMind, PortalDawnBoundary
    view = pc_portal_segment_view(state)
    plan = PortalMovementPlan(actor, state.round_state, state.battlefield,
        pc_actor_injury(state, actor).conditions, pc_battlefield_actor_speed(state, actor),
        path, (), PortalMovementBudget.GIVE_GROUND)
    segment = PortalRouteSegmentRequest('query:portal-give-ground:' + actor, view, plan)
    try:
        paths = _segment_paths(segment)
    except ValueError as error:
        if str(error) != 'Portal route needs actual GM path relations and the current physical side': raise
        return True  # Another actual declared candidate may still be legal.
    for _, _, path in paths:
        for offer, route in path:
            if route.relation is not PortalRouteRelation.CROSSING: continue
            active = any(history.threshold.shape.boundary_id == offer.shape.boundary_id
                and not any(type(event) is PortalDawnBoundary for event in history.events)
                and _current_source(view, history.threshold.source).active for history in view.histories)
            if not active: continue
            for subject, attached in pc_portal_physical_subjects(view, actor):
                creature = _portal_creature(view, subject, attached, effective=True)
                if creature is not None and creature.mind is UndeadMind.MINDLESS: return True
    return False


@dataclass(frozen=True, slots=True)
class PcPortalGiveGroundRequest:
    source: PcMeleeState
    pending: PendingPortalGiveGround
    ground: GiveGroundResolutionRequest
    segment: PortalRouteSegmentRequest

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Portal retreat retains its actual complete preceding frame')
        expected = _request_values(self.source)
        if not _same((self.pending, self.ground, self.segment), expected):
            raise ValueError('Portal retreat replaced its actual pending impact, route or physical source')

    @property
    def id(self): return self.segment.id
    @property
    def actor_id(self): return self.pending.actor_id


def _request_values(state):
    from towr.domain.pc_give_ground_models import give_ground_path
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    pending = pending_pc_portal_give_ground(state)
    if pending is None: raise ValueError('Portal retreat requires its actual still-unpaid Give Ground')
    ground = _ground_request(state, pending)
    path = give_ground_path(ground)
    if (not pc_portal_touches_route(state, ground.mover_id, path)
            and not _physical_retreat_owner(state,pending)):
        raise ValueError('ordinary retreat needs no Portal phase')
    identifier = state.source.id + ':portal-give-ground:' + str(len(state.history)) + ':' + pending.source_id
    plan = PortalMovementPlan(ground.mover_id, state.round_state, state.battlefield,
        pc_actor_injury(state, ground.mover_id).conditions, pc_battlefield_actor_speed(state, ground.mover_id),
        path, (), PortalMovementBudget.GIVE_GROUND)
    return pending, ground, PortalRouteSegmentRequest(identifier, pc_portal_segment_view(state), plan)


def build_pc_portal_give_ground(state):
    from towr.domain.pc_give_ground_models import give_ground_path
    pending = pending_pc_portal_give_ground(state)
    if pending is None: return None
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    ground = _ground_request(state, pending)
    if (not pc_portal_touches_route(state, ground.mover_id, give_ground_path(ground))
            and not _physical_retreat_owner(state,pending)):
        return None
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    state=canonical_pc_bound_frame(state)
    return PcPortalGiveGroundRequest(state, *_request_values(state))


def _physical_retreat_owner(state,pending):
    """Reuse the complete physical/condition phase for actual added bodies."""
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
    from towr.domain.pc_riposte_models import PcRiposteProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_actor_models import pc_attached_monstrosity
    if pending.reaction is not None or pc_attached_monstrosity(state,pending.actor_id) is not None or type(pending.producer) in (PcHazardStaggerProof, PcRiposteProof, PcMagicEffectProof):return True
    from towr.domain.pc_summon_defeat_models import summon_attack_pair
    return pending.inflictor_id is not None and summon_attack_pair(
        state,pending.inflictor_id,pending.actor_id)


def _remaining_queue(source, resolution_id):
    return tuple(p for p in source.pending[1:] if not (
        type(p) is ConditionAfterGiveGroundRequest and p.resolution_id == resolution_id))


def _queue_actor(request, pending, wound=None):
    if wound is not None: return request.actor_id
    if not pending: return None
    from towr.domain.resolution_models import NearbyTargetsStaggerRequest
    if type(pending[0]) is NearbyTargetsStaggerRequest:
        return request.pending.inflictor_id
    return request.actor_id


def portal_give_ground_phase_updates(request, segment):
    """Actual cumulative Tests, movement price and contact settlement."""
    return dict(segment.updates)


def portal_give_ground_target_dead(request, segment):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    view = MorrPhysicalView(request.source, segment.updates)
    return _confirmed_dead(view, request.actor_id, pc_actor_injury(view, request.actor_id))


def _fallback_request(request, segment):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    view = MorrPhysicalView(request.source, portal_give_ground_phase_updates(request, segment))
    body = pc_actor_injury(view, request.actor_id)
    identifier = request.id + ':unpaid-price'
    permission = None
    if type(body) is ProfileInjuryState and body.defeated:
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        ledger = next((p for p in view.morr_protections if p.target_id == request.actor_id), None)
        if ledger is None or ledger.dead:
            raise ValueError('a refused retreat cannot invent harm to a confirmed dead profile')
        permission = MorrProfileHarmPermission(ledger, identifier + ':wound')
    return replace(request.pending.impact, id=identifier, target_state=body,
        can_target_leave_zone=False,
        target_has_given_ground_this_round=request.ground.mover_id in view.battlefield.spatial.gave_ground_entity_ids,
        living_profile_harm=permission)


def _completed(request, segment):
    if request.pending.impact is None and request.pending.reaction is None and segment.blocked:
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        if request.pending.producer.task.kind is PcMagicTaskKind.STENCH_RESPONSE:
            return False
    return give_ground_segment_completed(request.ground, segment)


def _refused_monstrosity_request(request, segment):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    view = MorrPhysicalView(request.source, segment.updates)
    from towr.domain.resolution_models import UndeadMonstrosityReactionContext
    context=request.pending.reaction.context
    context=replace(context,can_give_ground=False) if type(context) is UndeadMonstrosityReactionContext else MonstrousFlightReactionContext(False,False)
    return replace(request.pending.reaction, state=pc_actor_injury(view,request.actor_id),
        context=context,id=request.id+':reaction-price')


def give_ground_segment_completed(ground, segment):
    if ground.within_zone and (segment.blocked or segment.interrupted or segment.paused_water):
        return False
    return segment.battlefield.spatial.placement_for(ground.mover_id).zone_id == ground.destination_zone_id


@dataclass(frozen=True, slots=True)
class RefusedGiveGroundPrice:
    """K1 price linkage; the native phase separately proves the actual refusal.

    This literal component admits no movement or actor state. It preserves
    the original impact's effects/options while the enclosing Portal owner
    binds the current after-Test body and mortality permission.
    """
    original: StaggerImpactRequest
    selected_stagger: StaggerResult
    request: StaggerImpactRequest
    result: StaggerImpactResult

    def __post_init__(self):
        from dataclasses import fields
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
        class NoRolls:
            def randint(self, a, b): raise ValueError('the already chosen retreat cannot invent a Wound roll')
        class GiveGround:
            def choose_repeated_stagger(self, **kwargs): return StaggerChoice.GIVE_GROUND
        original = resolve_stagger_impact(self.original, NoRolls(), decisions=GiveGround())
        if (original.stagger is None or not original.stagger.gave_ground
                or not _same(original.stagger, self.selected_stagger)):
            raise ValueError('replacement price lost its actual earlier Give Ground choice')
        allowed = {'id', 'target_state', 'can_target_leave_zone', 'target_has_given_ground_this_round', 'living_profile_harm'}
        if self.request.can_target_leave_zone or self.request.id == self.original.id:
            raise ValueError('replacement price has its own identity and excludes Give Ground')
        for item in fields(self.original):
            if item.name not in allowed and not _same(getattr(self.original, item.name), getattr(self.request, item.name)):
                raise ValueError('replacement price changed an original impact effect or Wound option')
        canonical_faith_stagger_impact(self.request, self.result)
        if self.result.stagger is None or self.result.stagger.selected_choice is StaggerChoice.GIVE_GROUND:
            raise ValueError('replacement price cannot become a fresh Staggered application or another retreat')


@dataclass(frozen=True, slots=True)
class PcPortalGiveGroundProof:
    source: PcMeleeState
    request: PcPortalGiveGroundRequest
    segment: PortalRouteSegmentResult
    fallback_result: StaggerImpactResult | None = None
    reaction_price: MonstrosityReactionResolutionResult | None = field(default=None,kw_only=True)
    fallback_request: StaggerImpactRequest | None = field(init=False)
    give_ground_result: GiveGroundResolutionResult | None = field(init=False)
    after_give_ground_results: tuple[ConditionAfterGiveGroundResult, ...] = field(init=False)
    battlefield: PcBattlefieldState = field(init=False)

    def __post_init__(self):
        if (type(self.request) is not PcPortalGiveGroundRequest
                or not _same(self.source, self.request.source)
                or type(self.segment) is not PortalRouteSegmentResult
                or not _same(self.segment.request, self.request.segment)):
            raise ValueError('Portal retreat changed its actual complete preceding source or segment')
        replace(self.request)
        checked = replace(self.segment)
        if (not _same(self.segment, checked) or type(self.segment.updates) is not dict
                or self.segment.updates.keys() != checked.updates.keys()
                or any(not _same(self.segment.updates[key], checked.updates[key]) for key in checked.updates)):
            raise ValueError('Portal retreat changed a derived segment or cached typed physical update')
        ground, after, fallback, field = _outcome(self.request, self.segment, self.fallback_result)
        needs_price = (self.request.pending.reaction is not None and ground is None
            and not self.target_dead)
        if needs_price != (self.reaction_price is not None):
            raise ValueError('refused Monstrous Flight retains its actual Wound price')
        if needs_price:
            from towr.rules.monstrosity_reaction_resolution import resolve_monstrosity_reaction
            from towr.domain.talisman_protection_models import RecordedTalismanProtection
            from towr.rules.kernel import _NoProfileImpactDice
            from towr.domain.pc_talisman_protection import validate_native_protection
            price = self.reaction_price
            validate_native_protection(self.source,price,self.actor_id)
            class RecordedReaction(RecordedTalismanProtection):
                def choose_profile_wound_negation(self, **_):
                    return self.result.negated_by_rule_id
                def choose_undead_monstrosity_reaction(self,**_):
                    from towr.domain.resolution_models import UndeadMonstrosityReactionChoice
                    return UndeadMonstrosityReactionChoice.SUFFER_WOUND
            expected=resolve_monstrosity_reaction(_refused_monstrosity_request(self.request,self.segment),
                _NoProfileImpactDice(),decisions=RecordedReaction(price.profile_wound))
            if not _same(price,expected):raise ValueError('refused Monstrous Flight changed its actual Wound price')
        object.__setattr__(self, 'give_ground_result', ground)
        object.__setattr__(self, 'after_give_ground_results', after)
        object.__setattr__(self, 'fallback_request', fallback)
        object.__setattr__(self, 'battlefield', field)

    @property
    def id(self): return self.request.id
    @property
    def actor_id(self): return self.request.actor_id
    @property
    def target_dead(self): return portal_give_ground_target_dead(self.request, self.segment)
    @property
    def segments(self): return (self.segment,)
    @property
    def portal_histories(self): return self.segment.histories
    @property
    def portal_sides(self): return self.segment.sides
    @property
    def fate_spends(self):
        from towr.domain.pc_portal_prayer_models import pc_portal_test_spends
        return pc_portal_test_spends(self.segment.ordered_test_fates)
    @property
    def updates(self): return _updates(self)


def _outcome(request, segment, fallback):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.rules.spatial_resolution import resolve_give_ground
    from towr.rules.condition_effect_resolution import resolve_condition_after_give_ground
    view = MorrPhysicalView(request.source, portal_give_ground_phase_updates(request, segment))
    body = pc_actor_injury(view, request.actor_id)
    if _completed(request, segment):
        if fallback is not None: raise ValueError('a physically completed retreat owes no replacement price')
        dead = portal_give_ground_target_dead(request, segment)
        # A completed physical retreat precedes the contact-loss death at
        # its boundary. Its original lawful movement source proves geometry;
        # a later Defenceless/dead body cannot retroactively forbid that move.
        ground = resolve_give_ground(request.ground if dead else
            replace(request.ground, mover_conditions=body.conditions))
        # The actual Portal prefix must prove the whole physical destination;
        # only the once-per-round Give Ground limit is added by this owner.
        field = replace(segment.battlefield, spatial=replace(segment.battlefield.spatial,
            gave_ground_entity_ids=ground.state.gave_ground_entity_ids))
        if not _same(field.spatial, ground.state):
            raise ValueError('Portal retreat changed an independent movement resource or physical placement')
        if dead:
            return ground, (), None, field
        body = replace(body, conditions=ground.conditions)
        results = []
        for item in request.source.pending[1:]:
            if type(item) is ConditionAfterGiveGroundRequest and item.resolution_id == request.pending.source_id:
                result = resolve_condition_after_give_ground(item, body)
                results.append(result); body = result.state
        return ground, tuple(results), None, field
    if portal_give_ground_target_dead(request, segment):
        if fallback is not None: raise ValueError('confirmed dead retreat target owes no postmortem price')
        return None, (), None, segment.battlefield
    if not segment.blocked:
        raise ValueError('an unfinished Portal retreat needs its real refusal')
    if request.pending.impact is None:
        if fallback is not None:
            raise ValueError('a refused compulsory retreat has no Staggered replacement price')
        return None, (), None, segment.battlefield
    actual = _fallback_request(request, segment)
    if type(fallback) is not StaggerImpactResult:
        raise TypeError('a refused retreat must retain the actual original impact price')
    from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
    RefusedGiveGroundPrice(request.pending.impact, request.pending.selected_stagger, actual, fallback)
    from towr.domain.pc_martyr_models import validate_pc_martyr_interception
    validate_pc_martyr_interception(request.source,fallback,actual.target_id)
    if (fallback.stagger is None or fallback.stagger.selected_choice is StaggerChoice.GIVE_GROUND
            or fallback.minion_stagger_defeat is not None):
        raise ValueError('replacement price cannot be another retreat or a new Minion application')
    from towr.domain.pc_give_ground_models import automatic_pc_stagger_reaction
    if automatic_pc_stagger_reaction(request.source, request.actor_id):
        expected = next(choice for choice in (StaggerChoice.FALL_PRONE, StaggerChoice.SUFFER_WOUND)
            if choice in fallback.stagger.allowed_choices)
        if fallback.stagger.selected_choice is not expected:
            raise ValueError('the automatic reaction must retain its existing lawful Prone/Wound priority')
    return None, (), actual, segment.battlefield


class _FallbackDecisions:
    def __init__(self, base, automatic): self.base, self.automatic = base, automatic
    def choose_repeated_stagger(self, *, request, allowed_choices):
        if self.automatic:
            return next(choice for choice in (StaggerChoice.FALL_PRONE, StaggerChoice.SUFFER_WOUND)
                if choice in allowed_choices)
        choose = getattr(self.base, 'choose_repeated_stagger', None)
        return choose(request=request, allowed_choices=allowed_choices) if choose else allowed_choices[0]
    def __getattr__(self, name): return getattr(self.base, name)


def execute_pc_portal_give_ground(request, rng, decisions=None):
    replace(request)
    segment = execute_pc_portal_segment(request.segment, rng, decisions)
    fallback = None
    if (request.pending.impact is not None and not _completed(request, segment)
            and not portal_give_ground_target_dead(request, segment)):
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        from towr.domain.pc_oath_models import LadyWoundDecisions
        from towr.domain.pc_warped_form_models import WarpedFormDecisions
        base = LadyWoundDecisions(decisions if decisions is not None else WarpedFormDecisions())
        from towr.domain.pc_martyr_models import pc_martyr_decisions
        base = pc_martyr_decisions(request.source,base)
        from towr.domain.pc_give_ground_models import automatic_pc_stagger_reaction
        fallback = resolve_stagger_impact(_fallback_request(request, segment), rng,
            decisions=_FallbackDecisions(base, automatic_pc_stagger_reaction(request.source, request.actor_id)))
    reaction_price=None
    if (request.pending.reaction is not None and not _completed(request,segment)
            and not portal_give_ground_target_dead(request,segment)):
        from towr.rules.monstrosity_reaction_resolution import resolve_monstrosity_reaction
        from towr.domain.pc_talisman_protection import pc_talisman_protection_decisions
        from towr.domain.pc_oath_models import LadyWoundDecisions
        from towr.domain.pc_martyr_models import pc_martyr_decisions
        base=pc_martyr_decisions(request.source,LadyWoundDecisions(decisions))
        from towr.domain.pc_monstrosity_models import NativeMonstrosityDecisions
        reaction_price=resolve_monstrosity_reaction(_refused_monstrosity_request(request,segment),rng,
            decisions=NativeMonstrosityDecisions(request.source,pc_talisman_protection_decisions(request.source,base)))
    return PcPortalGiveGroundProof(request.source, request, segment, fallback,reaction_price=reaction_price)


def _updates(proof):
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    updates = portal_give_ground_phase_updates(proof.request, proof.segment)
    updates['battlefield'] = proof.battlefield
    from towr.domain.faith_morr_portal_give_ground_models import (
        append_portal_give_ground_mortality,
    )
    append_portal_give_ground_mortality(proof, updates)
    remaining = _remaining_queue(proof.source, proof.request.pending.source_id)
    if proof.target_dead:
        pending, wound = remaining, None
    elif proof.give_ground_result is not None:
        injury = pc_actor_injury(MorrPhysicalView(proof.source, updates), proof.actor_id)
        injury = replace(injury, conditions=proof.give_ground_result.conditions)
        for result in proof.after_give_ground_results: injury = result.state
        _put_injury(proof.source, updates, proof.actor_id, injury)
        pending, wound = remaining, None
    elif proof.reaction_price is not None:
        _put_injury(proof.source,updates,proof.actor_id,proof.reaction_price.state)
        pending,wound=(*proof.reaction_price.follow_ups,*remaining),None
    elif proof.fallback_result is not None:
        result = proof.fallback_result
        _put_injury(proof.source, updates, proof.actor_id, result.state)
        pending, wound = (*result.follow_ups, *remaining), result.pending_character_wound
    else:
        pending, wound = remaining, None
        if proof.request.pending.impact is None and proof.request.pending.reaction is None:
            from towr.domain.pc_hideous_stench_models import stench_next_test_penalty
            from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
            task = proof.request.pending.producer.task
            if task.kind is PcMagicTaskKind.STENCH_RESPONSE:
                modifiers = updates.get('magic_modifiers',proof.source.magic_modifiers)
                updates['magic_modifiers'] = (*modifiers, stench_next_test_penalty(task))
    updates.update(pending=pending, pending_wound=wound,
        pending_actor_id=_queue_actor(proof.request, pending, wound))
    return updates


def apply_pc_portal_give_ground(before, proof, updates):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    if (type(proof) is not PcPortalGiveGroundProof or not _same(proof.source, canonical_pc_bound_frame(before))
            or not _same(proof, replace(proof))):
        raise ValueError('Portal retreat replaced its actual source, outcome, price or ordered Tests')
    updates.update(proof.updates)


def pc_portal_give_ground_wound_source(state, roll):
    return next((p for p in reversed(state.history) if type(p) is PcPortalGiveGroundProof
        and _admitted_retreat(state,p) and p.fallback_result is not None
        and _same(p.fallback_result.pending_character_wound, roll)), None)


def pc_portal_give_ground_pending_actor(state):
    if state.pending_actor_id is None: return None
    if state.pending_wound is not None:
        proof = pc_portal_give_ground_wound_source(state, state.pending_wound)
        return None if proof is None else proof.actor_id
    for proof in reversed(state.history):
        if type(proof) is not PcPortalGiveGroundProof or proof.actor_id != state.pending_actor_id: continue
        if not _admitted_retreat(state,proof):continue
        if proof.reaction_price is not None:
            original=(*proof.reaction_price.follow_ups,*_remaining_queue(proof.source,proof.request.pending.source_id))
            if any(_same(state.pending,original[i:]) for i in range(len(proof.reaction_price.follow_ups))):
                return proof.actor_id
        if proof.fallback_result is not None:
            original = (*proof.fallback_result.follow_ups,
                *_remaining_queue(proof.source, proof.request.pending.source_id))
            if any(_same(state.pending, original[i:]) for i in range(len(proof.fallback_result.follow_ups))):
                return proof.actor_id
    return None


def _pending_price(state, identifier):
    proof = next((p for p in reversed(state.history)
        if type(p) is PcPortalGiveGroundProof and p.id == identifier), None)
    if proof is None or (proof.fallback_result is None and proof.reaction_price is None) or state.pending_actor_id != proof.actor_id:
        raise ValueError('Portal price continuation lost its actual refused retreat')
    index = next(i for i, p in enumerate(state.history) if p is proof)
    if not _same(proof.source.history, state.history[:index]):
        raise ValueError('Portal price continuation replaced its actual preceding history')
    return proof


def pc_portal_give_ground_profile_decision(proof):
    """Use the original actual causer and existing agreed GM disposition."""
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
    original = proof.request.pending
    target, actor = proof.actor_id, original.inflictor_id
    if pc_companion(proof.source, target) is not None or type(original.producer) in (PcBitterStaggerProof,PcHazardStaggerProof):
        return None
    result = (proof.reaction_price or proof.fallback_result).profile_wound
    if result is None or not result.wounds_inflicted or not result.state.defeated: return None
    from towr.domain.pc_magic_models import PcMagicEffectProof, _magic_profile_defeat
    if type(original.producer) is PcMagicEffectProof:
        return _magic_profile_defeat(proof.source,target,task=original.producer.task)[0]
    from towr.domain.pc_raise_dead_models import raised_skeleton, skeleton_defeat_decision
    if actor is not None and (raised_skeleton(proof.source,actor) is not None
            or raised_skeleton(proof.source,target) is not None):
        return skeleton_defeat_decision(proof.source,actor,target)
    from towr.domain.pc_summon_defeat_models import summon_attack_pair,_outcome
    if actor is not None and summon_attack_pair(proof.source,actor,target):
        from towr.domain.minion_defeat_models import MinionDefeatDecision
        return MinionDefeatDecision(actor,target,_outcome(proof.source, actor, target),True)
    if actor in proof.source.source.pc_activation_order:
        return proof.source.source.participant(actor).defeat_decision(target)
    decision = next((d for d in proof.source.source.npc_defeat_decisions
        if d.attacker_id == actor and d.target_id == target), None)
    return decision


def pc_portal_give_ground_profile_disposition(proof):
    from towr.domain.pc_bitter_stagger_models import PcBitterStaggerProof, _paid_for_impact
    from towr.domain.pc_ailment_prayer_models import pc_bitter_treatment
    original = proof.request.pending.producer
    from towr.domain.pc_magic_models import PcMagicEffectProof, _magic_profile_defeat
    if type(original) is PcMagicEffectProof:
        result=(proof.reaction_price or proof.fallback_result).profile_wound
        if result is not None and result.wounds_inflicted and result.state.defeated:
            return _magic_profile_defeat(proof.source,proof.actor_id,task=original.task)[1]
        return None
    from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof,hazard_stagger_disposition
    if type(original) is PcHazardStaggerProof:
        return hazard_stagger_disposition(original,proof.fallback_result)
    if type(original) is PcBitterStaggerProof:
        paid = _paid_for_impact(original.source, original)
        result = paid.effect.result
        return pc_bitter_treatment(original.source, result.priest.actor_id, result.patient.actor_id,
            result.selected_ids, paid.action.source_request.bitter_treatment_id).priest_defeat_disposition
    decision = pc_portal_give_ground_profile_decision(proof)
    return None if decision is None else decision.disposition


@dataclass(frozen=True, slots=True)
class PcPortalGiveGroundProfileAck:
    source: PcMeleeState
    price_id: str
    change: ProfileStateChangeRequest

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Portal price ACK retains its actual complete preceding frame')
        proof = _pending_price(self.source, self.price_id)
        result = (proof.reaction_price or proof.fallback_result).profile_wound
        if (result is None or not self.source.pending or self.source.pending_wound is not None
                or not _same(self.change, result.state_change) or not _same(self.source.pending[0], self.change)):
            raise ValueError('Portal price ACK changed its actual pending Profile Wound')

    @property
    def id(self): return self.price_id + ':profile-ack'
    @property
    def target_id(self): return _pending_price(self.source, self.price_id).actor_id
    @property
    def decision(self): return pc_portal_give_ground_profile_decision(_pending_price(self.source, self.price_id))
    @property
    def disposition(self): return pc_portal_give_ground_profile_disposition(_pending_price(self.source, self.price_id))


def expected_pc_portal_give_ground_profile_ack(state):
    if state.pending_wound is not None or not state.pending: return None
    for proof in reversed(state.history):
        if (type(proof) is not PcPortalGiveGroundProof or proof.actor_id != state.pending_actor_id
                or not _admitted_retreat(state,proof)):continue
        price=proof.reaction_price or proof.fallback_result
        if price is not None and price.profile_wound is not None and _same(state.pending[0],price.profile_wound.state_change):
            from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
            return PcPortalGiveGroundProfileAck(canonical_pc_bound_frame(state), proof.id, price.profile_wound.state_change)
    return None


def pc_portal_give_ground_profile_receipt(history, ack):
    """Authenticate the actual price ACK against its complete prior prefix."""
    if type(ack) is not PcPortalGiveGroundProfileAck or not _same(history, ack.source.history):
        raise ValueError('Portal price receipt lost its actual accepted ACK history')
    replace(ack)
    proof = _pending_price(ack.source, ack.price_id)
    return proof, (proof.reaction_price or proof.fallback_result).profile_wound


def pc_portal_give_ground_profile_aftermath(before, proof):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_snapshot, pc_companion
    target = proof.target_id
    injury = pc_actor_injury(before, target)
    cause = None
    if pc_companion(before, target) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile_wound_injury
        injury = companion_profile_wound_injury(before, target, proof.change)
    elif not proof.change.defeated:
        from towr.domain.pc_npc_wound_models import (official_profile_wound_state,
            elf_merchant_profile_wound_state, pc_npc_drained_profile_wound_state,
            pc_npc_prone_profile_wound_state)
        definition = pc_actor_npc_snapshot(before, target).definition
        for owner in (official_profile_wound_state, elf_merchant_profile_wound_state,
                pc_npc_drained_profile_wound_state, pc_npc_prone_profile_wound_state):
            injury = owner(definition, injury, proof.change)
        from towr.domain.pc_npc_wound_models import pc_creature_stagger_wound_state
        price=_pending_price(before,proof.price_id)
        if price.reaction_price is not None:return injury,None
        injury=pc_creature_stagger_wound_state(before,target,injury,price.fallback_request,price.fallback_result)
        from towr.domain.pc_npc_distraction_models import portal_price_distraction_from_ack
        cause = portal_price_distraction_from_ack(before.source, _pending_price(before, proof.price_id), proof,state=before)
        if cause is not None:
            injury = replace(injury, conditions=injury.conditions.with_condition(Condition.DISTRACTED))
    return injury, cause


def apply_pc_portal_give_ground_profile_ack(before, proof, updates):
    from towr.domain._pc_runtime_frame import canonical_pc_bound_frame
    if not _same(proof.source, canonical_pc_bound_frame(before)) or not _same(proof, expected_pc_portal_give_ground_profile_ack(before)):
        raise ValueError('Portal price ACK changed its actual complete pending source')
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_npc_distraction_models import replace_npc_distraction
    target = proof.target_id
    injury, cause = pc_portal_give_ground_profile_aftermath(before, proof)
    if cause is not None:
        updates['npc_distractions'] = replace_npc_distraction(before,before.npc_distractions,cause)
    from towr.domain.faith_morr_portal_give_ground_models import MorrPortalGiveGroundProfileAftermath
    from towr.domain.faith_morr_death_models import append_morr_mortality
    bank = list(updates.get('morr_protections', before.morr_protections))
    for index, ledger in enumerate(bank):
        if ledger.target_id != target: continue
        receipt = MorrPortalGiveGroundProfileAftermath(proof, ledger.state)
        if not _same(receipt.state, ledger.state): ledger = append_morr_mortality(ledger, receipt)
        bank[index] = ledger
    updates['morr_protections'] = tuple(bank)
    _put_injury(before, updates, target, injury)
    updates['pending'] = before.pending[1:]
    price = _pending_price(before, proof.price_id)
    updates['pending_actor_id'] = _queue_actor(price.request, updates['pending'])
    clock = updates.get('round_state', before.round_state)
    if (proof.change.defeated and (clock.active_turn is None or clock.active_turn.actor_id != target)
            and target in tuple(row.entity_id for row in clock.participants)
            and target not in (*clock.completed_turn_entity_ids, *clock.excluded_turn_entity_ids)):
        updates['round_state'] = replace(clock, excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids, target))


def pc_portal_give_ground_character_completion(before, proof, updates):
    """Complete the existing Character lifecycle before its on-Wound effects."""
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    if type(proof) is not PcWoundCompletionProof: return
    price = pc_portal_give_ground_wound_source(before, proof.completion.source_request.roll)
    if price is None: return
    from towr.domain.faith_morr_portal_give_ground_models import (
        MorrPortalGiveGroundCompletion, portal_price_outcome_conditions,
    )
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    view = MorrPhysicalView(before, updates)
    injury, _ = portal_price_outcome_conditions(price, pc_actor_injury(view, price.actor_id), proof.completion)
    _put_injury(before, updates, price.actor_id, injury)
    bank = list(updates.get('morr_protections', before.morr_protections))
    for index, ledger in enumerate(bank):
        if ledger.target_id != price.actor_id: continue
        receipt = MorrPortalGiveGroundCompletion(price, ledger.state, proof.completion)
        if not _same(receipt.state, ledger.state): ledger = append_morr_mortality(ledger, receipt)
        bank[index] = ledger
    updates['morr_protections'] = tuple(bank)
    # The original strike may still owe a nearby wave after this price's own
    # anatomy/negation work. Completion never drops that independent tail.
    tail = _remaining_queue(price.source, price.request.pending.source_id)
    pending = tuple(updates.get('pending', ()))
    if tail and not (len(pending) >= len(tail) and _same(pending[-len(tail):], tail)):
        pending = (*pending, *tail)
        updates['pending'] = pending
    updates['pending_actor_id'] = _queue_actor(price.request, pending, updates.get('pending_wound'))
