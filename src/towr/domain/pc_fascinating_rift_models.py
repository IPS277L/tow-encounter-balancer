"""Native Fascinating Rift declarations and continuations (PG1.4 VIII159)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_creature_source_models import _id
from towr.domain.miscast_effect_models import (
    MiscastFascinatingRiftCloseTrigger, MiscastFascinatingRiftPortal,
    MiscastFascinatingRiftRequest,
)
from towr.domain.test_models import Skill, TestResult

if TYPE_CHECKING:
    from towr.domain.pc_magic_miscast_plan import PcMagicTask
    from towr.domain.pc_mount_models import PcMountedState


@dataclass(frozen=True, slots=True)
class PcRiftRestraint:
    witness_id: str
    holder_id: str

    def __post_init__(self):
        _id(self.witness_id, 'Fascinating Rift restrained witness')
        _id(self.holder_id, 'Fascinating Rift holder')
        if self.witness_id == self.holder_id:
            raise ValueError('Fascinating Rift restraint requires another actor')


@dataclass(frozen=True, slots=True)
class PcRiftEmergence:
    id: str
    round_number: int

    def __post_init__(self):
        _id(self.id, 'Fascinating Rift emergence')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Fascinating Rift emergence requires a positive round')


@dataclass(frozen=True, slots=True)
class PcFascinatingRift:
    caster_id: str
    gm_confirmation_id: str
    zone: int
    witness_ids: tuple[str, ...]
    restraints: tuple[PcRiftRestraint, ...] = ()
    emergence: PcRiftEmergence | None = None

    def __post_init__(self):
        _id(self.caster_id, 'Fascinating Rift caster')
        _id(self.gm_confirmation_id, 'Fascinating Rift confirmation')
        if type(self.zone) is not int or type(self.witness_ids) is not tuple:
            raise TypeError('Fascinating Rift requires a Zone index and immutable witnesses')
        for witness in self.witness_ids:
            _id(witness, 'Fascinating Rift witness')
        if len(set(self.witness_ids)) != len(self.witness_ids):
            raise ValueError('Fascinating Rift witnesses must be distinct')
        if type(self.restraints) is not tuple or any(type(row) is not PcRiftRestraint
                or row.witness_id not in self.witness_ids for row in self.restraints):
            raise ValueError('Fascinating Rift restraints require declared witnesses and actual holders')
        if len(set(self.restraints)) != len(self.restraints):
            raise ValueError('Fascinating Rift restraints must be distinct')
        for restraint in self.restraints:
            replace(restraint)
        if self.emergence is not None and type(self.emergence) is not PcRiftEmergence:
            raise TypeError('Fascinating Rift emergence requires its typed scene fact')
        if self.emergence is not None:
            replace(self.emergence)


def validate_fascinating_rift_scene(scene, last_zone):
    rows = scene.fascinating_rifts
    if type(rows) is not tuple or any(type(row) is not PcFascinatingRift for row in rows):
        raise TypeError('fascinating_rifts must contain immutable typed declarations')
    for row in rows:
        replace(row)
    if len({row.caster_id for row in rows}) != len(rows):
        raise ValueError('each caster may have one Fascinating Rift declaration')
    if any(not -3 <= row.zone <= last_zone for row in rows):
        raise ValueError('Fascinating Rift Zone lies outside the battlefield')


def validate_fascinating_rift_actors(scene, actors, max_rounds):
    roster = frozenset(actors)
    for row in () if scene is None else scene.fascinating_rifts:
        if not {row.caster_id, *row.witness_ids, *(item.holder_id for item in row.restraints)} <= roster:
            raise ValueError('Fascinating Rift requires actual scene participants')
        if row.emergence is not None and row.emergence.round_number > max_rounds:
            raise ValueError('Fascinating Rift emergence lies beyond the battle')


def validate_fascinating_rift_profiles(scene, pcs, npcs):
    from towr.domain.pc_distraction_models import distract_skill_profile

    witnesses = {actor for row in (() if scene is None else scene.fascinating_rifts) for actor in row.witness_ids}
    for member in pcs:
        if member.actor_id in witnesses:
            member.pc.willpower_profile
    for snapshot in npcs:
        definition = snapshot.definition
        if snapshot.state.actor_id in witnesses:
            distract_skill_profile(definition.generated_components, Skill.WILLPOWER, definition=definition)


def fascinating_rift_declaration(state, caster):
    scene = state.source.battlefield
    return None if scene is None else next((row for row in scene.fascinating_rifts if row.caster_id == caster), None)


@dataclass(frozen=True, slots=True)
class PcFascinatingRiftOpening:
    declaration: PcFascinatingRift
    portal: MiscastFascinatingRiftPortal | None
    opened_round: int


@dataclass(frozen=True, slots=True)
class PcFascinatingRiftClose:
    portal_id: str
    trigger: MiscastFascinatingRiftCloseTrigger
    subject_id: str
    parked_bilocation_id: str | None = None
    carpet_mount: PcMountedState | None = None

    @property
    def id(self):
        return self.portal_id + ':close'

    @property
    def entrant_id(self):
        return self.subject_id if self.trigger is MiscastFascinatingRiftCloseTrigger.SOMEONE_ENTERED else None

    @property
    def departed_placements(self):
        return tuple(actor for actor in (self.entrant_id, self.parked_bilocation_id) if actor is not None)


def build_fascinating_rift(state, task, rng):
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.rules.miscast_effect_resolution import resolve_fascinating_rift

    declaration = fascinating_rift_declaration(state, task.target_id)
    roll = state.magic_pending.miscast_roll
    spatial = state.battlefield.spatial
    zone = ground_zone_id(state, declaration.zone)
    caster = spatial.placement_for(task.target_id).zone_id
    portal = None
    if _zone_distance(spatial.graph, caster, zone) <= 2:
        portal = resolve_fascinating_rift(MiscastFascinatingRiftRequest(task.id,
            replace(roll.effect_request, target_id=task.target_id), roll.state, zone), rng).portal
    return PcFascinatingRiftOpening(declaration, portal, state.round_state.round_number)


def fascinating_rift_witness_tasks(state, opening) -> tuple[PcMagicTask, ...]:
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind

    if opening.portal is None:
        return ()
    from towr.domain.pc_platter_models import platter_violent_targets
    active = frozenset(platter_violent_targets(state,opening.declaration.caster_id,pc_active_actor_ids(state)))
    return tuple(PcMagicTask(f'{opening.portal.resolution_id}:{actor}:witness',
        PcMagicTaskKind.MISCAST_RIFT_WITNESS, actor, rift_id=opening.portal.resolution_id)
        for actor in opening.declaration.witness_ids if actor in active)


def fascinating_rift_test(state, task):
    from towr.domain.pc_illusion_spell_models import _mind_razor_immunities
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.rules.miscast_effect_resolution import fascinating_rift_application, fascinating_rift_difficult_test

    roll = state.magic_pending.miscast_roll
    if fascinating_rift_application(task.id, roll.effect_request.rule_id,
            _mind_razor_immunities(state, task.target_id)).blocked:
        return None
    test = _social_test(state, task.target_id, task.id + ':willpower', Skill.WILLPOWER,
        state.magic_pending.caster_id, sight_required=False, honour=False)
    return fascinating_rift_difficult_test(test, roll.effect_request.rule_id)


def project_fascinating_rift_test(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_magic_models import PcMagicEffectProof

    test = fascinating_rift_test(state, proof.task)
    if test is None:
        _same(proof, PcMagicEffectProof(proof.task), 'immune Rift witness does not roll')
        return {}
    if (type(proof.result) is not TestResult or proof.result.honour_bound is not None
            or proof.previous_injury is not None or proof.decision is not None or proof.gm_disposition is not None):
        raise ValueError('Fascinating Rift requires its actual Willpower Test only')
    changes = {}
    project_distract_test(state, changes, proof.task.target_id, Skill.WILLPOWER, test, proof.result,
        proof.fate_decline, proof.glorious, allow_honour=False)
    return changes


def _rift_history(state):
    scene = state.source.battlefield
    return () if scene is None or not scene.fascinating_rifts else state.history


def rift_departed_actor_ids(state):
    return tuple(row.entrant_id for row in _rift_history(state)
        if type(row) is PcFascinatingRiftClose and row.entrant_id is not None)


def _openings(state):
    from towr.domain.pc_magic_models import PcMagicEffectProof

    history = _rift_history(state)
    closed = {row.portal_id for row in history if type(row) is PcFascinatingRiftClose}
    return tuple(row.result for row in history if type(row) is PcMagicEffectProof
        and type(row.result) is PcFascinatingRiftOpening and row.result.portal is not None
        and row.result.portal.resolution_id not in closed)


def _restrained(state, opening, actor):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    holders = tuple(row.holder_id for row in opening.declaration.restraints if row.witness_id == actor)
    return bool(holders) and any(holder in pc_active_actor_ids(state)
        and not pc_actor_injury(state, holder).conditions.has(Condition.DEFENCELESS)
        and battlefield_range(state.battlefield, actor, holder) is RangedWeaponRange.CLOSE for holder in holders)


def _compelled(state, actor, opening):
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_models import PcMagicEffectProof

    return any(type(row) is PcMagicEffectProof and row.task.kind is PcMagicTaskKind.MISCAST_RIFT_WITNESS
        and row.task.rift_id == opening.portal.resolution_id and row.task.target_id == actor
        and row.result is not None and not row.result.succeeded for row in state.history)


def active_fascinating_rift(state, actor, portal_id=None):
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    return next((row.portal for row in _openings(state)
        if (portal_id is None or row.portal.resolution_id == portal_id)
        and _compelled(state, actor, row) and not _restrained(state, row, actor)), None)


def _can_approach(state, actor):
    from towr.domain.pc_battlefield_movement_models import _conditions
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    from towr.domain.pc_portal_prayer_models import pc_portal_failed_voluntary_intent

    conditions = _conditions(state, actor)
    faith = actor_faith(state, actor)
    if faith is not None and faith.current_consciousness is not None and not faith.current_consciousness.conscious:
        return False
    return not any(conditions.has(item) for item in (Condition.PRONE, Condition.DEFENCELESS, Condition.BROKEN)) and (
        returned_body_allows_actions(state, actor) and pc_portal_failed_voluntary_intent(state, actor) is None)


def rift_approach_route(state, actor, portal, limit, field=None):
    from collections import deque
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_portal_prayer_models import PortalPhysicalView, pc_portal_positioning_path_known

    field = state.battlefield if field is None else field
    graph = field.spatial.graph
    origin = field.spatial.placement_for(actor).zone_id
    target = portal.zone_id
    if origin == target or limit < 1:
        return ()
    view = MorrPhysicalView(state, {'battlefield': field})
    if type(state) is PortalPhysicalView:
        view = PortalPhysicalView(view, state.histories, state.sides)
    pending = deque(((origin, ()),))
    best = ()
    distance = _zone_distance(graph, origin, target)
    while pending:
        current, path = pending.popleft()
        for zone in graph.adjacent_zone_ids(current):
            if zone == origin or zone in path:
                continue
            route = (*path, zone)
            if not (battlefield_path_available(state, actor, route, battlefield=field)
                    and pc_portal_positioning_path_known(view, actor, route, ())):
                continue
            remaining = _zone_distance(graph, zone, target)
            if remaining < distance:
                best, distance = route, remaining
            if remaining == 0:
                return route
            if len(route) < limit:
                pending.append((zone, route))
    return best


def expected_rift_free_move(state, portal):
    from towr.domain.movement_models import FreeMovementRequest
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_battlefield_models import with_actor_placement
    from towr.domain.pc_battlefield_movement_models import (
        PcBattlefieldMoveProof, _conditions, actor_acrobatic_source, pc_enemy_path_blockers,
    )
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_terrain_models import terrain_test_required_for_route
    from towr.rules.free_movement_resolution import resolve_free_movement

    turn = state.round_state.active_turn
    actor = turn.actor_id
    field = state.battlefield
    if turn.action_slots or actor in field.spatial.free_move_used_entity_ids or not _can_approach(state, actor):
        return None
    speed = pc_battlefield_actor_speed(state, actor)
    route = rift_approach_route(state, actor, portal, speed.free_move_zone_limit)
    if not route:
        return None
    conditions = _conditions(state, actor)
    action_id = pc_melee_action_id(state, actor) + ':battlefield:move'
    terrain = terrain_test_required_for_route(state, actor, route)
    request = FreeMovementRequest(action_id, state.round_state, field.spatial, actor, speed, conditions,
        route, crosses_difficult_terrain=terrain, terrain_resolution_deferred=terrain,
        acrobatic=actor_acrobatic_source(state, actor), path_entity_ids=pc_enemy_path_blockers(state, actor, route))
    result = resolve_free_movement(request)
    after = replace(with_actor_placement(field, actor, route[-1]), spatial=result.state)
    return PcBattlefieldMoveProof(actor, action_id, portal.resolution_id, state.round_state,
        field, conditions, speed, (), request, result, after)


def expected_rift_run(state, portal):
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldManoeuvreProposal, pc_battlefield_actor_speed
    from towr.domain.pc_battlefield_movement_models import _conditions
    from towr.domain.turn_models import CombatActionKind, ManoeuvreKind
    from towr.domain.movement_models import MovementSpeed

    turn = state.round_state.active_turn
    actor = turn.actor_id
    if (len(turn.action_slots) > 1 or any(slot.closed or slot.declaration.kind is not CombatActionKind.MANOEUVRE
            or slot.declaration.manoeuvre is not ManoeuvreKind.RUN for slot in turn.action_slots)
            or not _can_approach(state, actor) or _conditions(state, actor).has(Condition.BURDENED)
            or pc_battlefield_actor_speed(state, actor) is MovementSpeed.SLOW
            or expected_rift_free_move(state, portal) is not None
            or not rift_approach_route(state, actor, portal, 1)):
        return None
    return PcBattlefieldManoeuvreProposal(actor, portal.resolution_id, ManoeuvreKind.RUN)


def rift_run_selected(state):
    turn = state.round_state.active_turn
    rift = None if turn is None else active_fascinating_rift(state, turn.actor_id)
    return rift is not None and expected_rift_run(state, rift) is not None


def expected_fascinating_rift_close(state):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available

    if not _rift_history(state) or state.pending or state.pending_wound is not None or state.magic_pending is not None or (
            state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    openings = _openings(state)
    if not openings:
        return None
    from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
    from towr.domain.pc_water_hazard_models import expected_pc_water_hazard, water_hazard_completion
    from towr.domain.pc_water_manoeuvre_models import pending_pc_water_manoeuvre
    from towr.domain.pc_water_route_models import pending_pc_water_route
    from towr.domain.pc_petty_hazard_models import expected_petty_hazard_exposure
    if any(query(state) is not None for query in (expected_pc_terrain_traversal, expected_petty_hazard_exposure,
            expected_pc_water_hazard, water_hazard_completion, pending_pc_water_route, pending_pc_water_manoeuvre)):
        return None
    turn = state.round_state.active_turn
    for opening in openings:
        portal = opening.portal
        emergence = opening.declaration.emergence
        if emergence is not None and state.round_state.round_number >= max(opening.opened_round, emergence.round_number):
            return PcFascinatingRiftClose(portal.resolution_id,
                MiscastFascinatingRiftCloseTrigger.SOMETHING_EMERGED, emergence.id)
        if turn is None:
            continue
        actor = turn.actor_id
        if (actor in pc_combatant_actor_ids(state) and _can_approach(state, actor)
                and state.battlefield.spatial.placement_for(actor).zone_id == portal.zone_id
                and battlefield_path_available(state, actor, ())
                and _compelled(state, actor, opening) and not _restrained(state, opening, actor)):
            from towr.domain.pc_bilocation_combat import bilocation_body_targets
            from towr.domain.pc_carpet_models import carpet_after_rift_departure
            parked = next((body for body in bilocation_body_targets(state, actor) if body != actor), None)
            return PcFascinatingRiftClose(portal.resolution_id,
                MiscastFascinatingRiftCloseTrigger.SOMEONE_ENTERED, actor, parked,
                carpet_after_rift_departure(state,actor))
    return None


def project_fascinating_rift_close(state, proof):
    from towr.domain._pc_warped_form_projection import _exclude
    from towr.domain.pc_summon_models import summon_expired_battlefield

    actor = proof.entrant_id
    if actor is None:
        return {}
    clock = _exclude(replace(state.round_state, active_turn=None), actor)
    updates=dict(round_state=clock, battlefield=summon_expired_battlefield(state.battlefield, proof.departed_placements))
    if proof.carpet_mount is not None:
        updates['mounts']=tuple(proof.carpet_mount if row.actor_id==actor else row for row in state.mounts)
    return updates
