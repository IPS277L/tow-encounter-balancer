"""Battlefield uses of Miscast results from PG VIII159."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.magic_models import MiscastTableEntryId
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.miscast_effect_models import MiscastRandomTransportRequest, MiscastRandomTransportResult, MiscastZoneHazardRequest
from towr.domain.pc_battlefield_models import PcBattlefieldState, with_actor_placement
from towr.domain.pc_companion_models import PcMountCompanionState
from towr.domain.pc_mount_models import PcMountedState,CarpetMount
from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
from towr.domain.test_models import Skill


ZONE_HAZARD_RULE_ID = 'RULE-MISCAST-TABLE:zone_hazard'


@dataclass(frozen=True, slots=True)
class PcMiscastHazard:
    gm_confirmation_id: str
    triggers: tuple[PettyHazardTrigger, ...]
    profile_defeat_disposition: NpcDefeatDisposition
    failure_conditions: tuple[Condition, ...] = ()

    def __post_init__(self):
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip() or not self.triggers:
            raise ValueError('Miscast Hazard requires confirmed exposure triggers')
        if type(self.profile_defeat_disposition) is not NpcDefeatDisposition:
            raise TypeError('Miscast Hazard requires its confirmed profile defeat outcome')
        self.hazard(1, Skill.ENDURANCE)

    def hazard(self, rating, skill):
        return PettyHazard(skill, rating, True, self.failure_conditions, self.triggers,
            self.profile_defeat_disposition)


@dataclass(frozen=True, slots=True)
class PcMiscastHazardZone:
    id: str
    zone_id: str
    rating: int
    source: PcMiscastHazard
    caster_id: str | None = None


@dataclass(frozen=True, slots=True)
class PcMiscastTransport:
    actor_id: str
    result: MiscastRandomTransportResult | None
    previous_battlefield: PcBattlefieldState
    battlefield: PcBattlefieldState
    companion: PcMountCompanionState | None = None
    carpet_mount: PcMountedState | None = None

    @property
    def falling_actor_id(self):
        from towr.domain.pc_battlefield_models import battlefield_is_midair
        if self.result is not None and battlefield_is_midair(self.battlefield, self.actor_id):
            return self.actor_id
        return None


def spatial_miscast_supported(state, entry):
    if entry in (MiscastTableEntryId.RANDOM_TRANSPORT, MiscastTableEntryId.OBJECTS_TRANSFIGURED):
        return state.battlefield is not None
    scene = state.source.battlefield
    return entry is MiscastTableEntryId.ZONE_HAZARD and scene is not None and scene.miscast_hazard is not None


def build_miscast_hazard_zone(state, task):
    from towr.rules.miscast_effect_resolution import resolve_zone_hazard_effect

    source = state.source.battlefield.miscast_hazard
    roll = state.magic_pending.miscast_roll
    effect = resolve_zone_hazard_effect(MiscastZoneHazardRequest(task.id,
        replace(roll.effect_request, target_id=task.target_id), roll.state))
    zone = state.battlefield.spatial.placement_for(task.target_id).zone_id
    return PcMiscastHazardZone(task.id, zone, effect.zone_hazard.rating, source,state.magic_pending.caster_id)


def active_miscast_hazard_zones(state):
    if state.source.battlefield is None or state.source.battlefield.miscast_hazard is None:
        return ()
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
    if any(type(proof) is PcOngoingBattleEndProof for proof in state.history):
        return ()
    return tuple((index, proof.result) for index, proof in enumerate(state.history)
        if type(proof) is PcMagicEffectProof and type(proof.result) is PcMiscastHazardZone)


def miscast_hazard_skill(state, actor, identifier, rating):
    from towr.domain.pc_falling_models import prepare_physical_test
    from towr.domain.pc_tactical_models import _distribution

    scores = []
    for skill in (Skill.ENDURANCE, Skill.ATHLETICS):
        try:
            test = prepare_physical_test(state, actor, identifier, skill, environmental=True)
        except (KeyError, ValueError):
            continue
        distribution = _distribution(test)
        scores.append((sum(distribution[rating:]), sum(s * p for s, p in enumerate(distribution)), skill))
    if not scores:
        raise ValueError('Miscast Hazard requires a real Endurance or Athletics profile')
    return max(scores, key=lambda score: score[:2])[2]


def build_miscast_transport(state, task, rng):
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_mount_retention_models import _retained_battlefield
    from towr.rules.miscast_effect_resolution import resolve_random_transport

    actor = task.target_id
    before = state.battlefield
    origin = before.spatial.placement_for(actor).zone_id
    destinations = before.spatial.graph.adjacent_zone_ids(origin)
    if not destinations:
        return PcMiscastTransport(actor, None, before, before)
    rolled = state.magic_pending.miscast_roll
    effect = replace(rolled.effect_request, target_id=actor)
    outcome = resolve_random_transport(MiscastRandomTransportRequest(task.id, effect, rolled.state,
        origin, destinations), rng)
    if type(outcome.selected_index) is not int or not 0 <= outcome.selected_index < len(destinations):
        raise ValueError('transport must select an actual Medium Zone')
    companion = None
    carpet_mount = None
    field = before
    if pc_is_mounted(state, actor):
        mount=next(row for row in state.mounts if row.actor_id==actor)
        if mount.mount is CarpetMount.FLYING_CARPET:
            from towr.domain.pc_mount_models import detached_mount
            carpet_mount=detached_mount(state,mount)
        else:
            old = next(row for row in state.companions if row.rider_id == actor)
            field = _retained_battlefield(before, actor, old.snapshot.state.actor_id, old.stored_spatial_usage)
            companion = replace(old, retained_since_round=state.round_state.round_number)
    after = with_actor_placement(field, actor, outcome.selected_destination_zone_id)
    return PcMiscastTransport(actor, outcome, before, after, companion,carpet_mount)


def project_miscast_transport(state, transport):
    updates = {'battlefield': transport.battlefield}
    if transport.carpet_mount is not None:
        updates['mounts']=tuple(transport.carpet_mount if row.actor_id==transport.actor_id else row for row in state.mounts)
    if transport.companion is not None:
        actor = transport.actor_id
        updates['mounts'] = tuple(replace(row, mounted=False) if row.actor_id == actor else row for row in state.mounts)
        updates['companions'] = tuple(transport.companion if row.rider_id == actor else row for row in state.companions)
        from towr.domain.pc_spectral_steed_models import _refresh_rider_resilience
        _refresh_rider_resilience(state, updates, actor)
    return updates


def miscast_transport_from_proof(proof):
    from towr.domain.pc_magic_models import PcMagicEffectProof
    if type(proof) is PcMagicEffectProof and type(proof.result) is PcMiscastTransport:
        return proof.result
    return None


def portal_sides_after_transport(facts, transport, portal):
    """Rebase physical side evidence for a relocation without a route Test."""
    from towr.domain.faith_portal_scene_models import PortalActorSideFact, PortalRouteRelation

    if transport.result is None:
        return facts
    relocation = transport.result.relocation
    original = {row.boundary_id: row for row in facts if row.actor_id == transport.actor_id}
    remaining = [row for row in facts if row.actor_id != transport.actor_id]
    companion = transport.companion
    for offer in portal.boundaries:
        boundary = offer.shape.boundary_id
        prior = original.get(boundary)
        if companion is not None and prior is not None:
            body_id = companion.snapshot.state.actor_id
            remaining = [row for row in remaining if (row.boundary_id,row.actor_id) != (boundary,body_id)]
            remaining.append(replace(prior, id=relocation.resolution_id + ':companion:' + boundary,
                actor_id=body_id, zone_id=relocation.origin_zone_id))
        sides = {row.side for row in portal.initial_sides
            if row.boundary_id == boundary and row.actor_id == transport.actor_id
            and row.zone_id == relocation.destination_zone_id}
        for route in offer.routes:
            if route.relation is PortalRouteRelation.CROSSING and (
                    route.origin_zone_id, route.destination_zone_id) == (
                    relocation.origin_zone_id, relocation.destination_zone_id) and (
                    prior is None or route.from_side is prior.side):
                sides.add(route.to_side)
            if route.relation is PortalRouteRelation.CLEAR and (
                    route.origin_zone_id, route.destination_zone_id) == (
                    relocation.origin_zone_id, relocation.destination_zone_id) and prior is not None:
                sides.add(prior.side)
        if len(sides) == 1:
            remaining.append(PortalActorSideFact(relocation.resolution_id + ':portal:' + boundary,
                portal.gm_confirmation_id, boundary, transport.actor_id, relocation.destination_zone_id, sides.pop()))
    return tuple(remaining)


def miscast_hazard_task(state, zone, actor, event, *, body=None):
    from towr.domain.pc_bilocation_combat import bilocation_body_view
    from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind

    subject = actor if body is None else body.body_id
    identifier = f'{zone.id}:hazard:{event}:{len(subject)}:{subject}'
    view = state if body is None else bilocation_body_view(state, body)
    skill = miscast_hazard_skill(view, actor, identifier + ':avoidance', zone.rating)
    return PcMagicTask(identifier, PcMagicTaskKind.SPELL_HAZARD, actor,
        spell_hazard=zone.source.hazard(zone.rating, skill), ambient_hazard_id=zone.id,
        hazard_defeat_disposition=zone.source.profile_defeat_disposition,
        hazard_rule_id=ZONE_HAZARD_RULE_ID, bilocation_target=body)


def miscast_hazard_appearance_tasks(state, zone):
    if PettyHazardTrigger.APPEARANCE not in zone.source.triggers:
        return ()
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.pc_trained_pet_models import physically_present_pets,pet_zone

    alive = set(pc_active_actor_ids(state))
    bodies = bilocation_targets_by_placement(state)
    tasks = []
    for placement in state.battlefield.spatial.placements_in(zone.zone_id):
        body = bodies.get(placement.entity_id)
        actor = placement.entity_id if body is None else body.effect.caster_id
        if actor in alive:
            from towr.domain.pc_platter_models import platter_prevents_body_harm
            tasks.extend(miscast_hazard_task(state, zone, subject, 'appearance', body=body if subject == actor else None)
                for subject in water_physical_subjects(state, actor)
                if not platter_prevents_body_harm(state,zone.caster_id,subject,body=body if subject == actor else None))
    from towr.domain.pc_platter_models import platter_prevents_body_harm
    tasks.extend(miscast_hazard_task(state,zone,row.actor_id,'appearance') for row in physically_present_pets(state)
        if pet_zone(state,row)==zone.zone_id and not platter_prevents_body_harm(state,zone.caster_id,row.actor_id))
    return tuple(tasks)
