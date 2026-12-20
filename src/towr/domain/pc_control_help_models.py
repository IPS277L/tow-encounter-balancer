"""Ordinary Help for one actual vehicle or mounted Manoeuvre Test."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.pc_help_models import (
    SCENE_HELP_SKILLS, build_scene_help_action, scene_help_available, upcoming_help_turn,
)
from towr.domain.test_models import Skill, TestRequest

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


class ControlCheck(str, Enum):
    CHARIOT = 'chariot'
    CHARGE = 'charge'
    RUN = 'run'
    TERRAIN = 'terrain'


@dataclass(frozen=True, slots=True)
class PcControlHelp:
    helper_id: str
    recipient_id: str
    round_number: int
    skill: Skill
    control: ControlCheck
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id, self.recipient_id, self.gm_confirmation_id)):
            raise TypeError('control Help requires actors and GM confirmation')
        if self.helper_id == self.recipient_id:
            raise ValueError('control Help requires another actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('control Help requires a positive round')
        if type(self.skill) is not Skill or self.skill not in SCENE_HELP_SKILLS:
            raise ValueError('control Help requires a supported Skill without weapon use')
        if type(self.control) is not ControlCheck:
            raise TypeError('control Help requires a specific control Test')


def validate_control_help_scene(scene):
    rows = scene.control_help
    if type(rows) is not tuple or any(type(row) is not PcControlHelp for row in rows):
        raise TypeError('control Help requires immutable typed GM announcements')
    drivers = {(row.driver_id, row.round_number) for row in scene.chariot_crossings}
    for row in rows:
        replace(row)
        if row.control is ControlCheck.CHARIOT and (row.recipient_id, row.round_number) not in drivers:
            raise ValueError('chariot Help requires the actual crossing for its driver and round')


def validate_control_help_actors(rows, ids, player_ids, descriptions, max_rounds, *, generated_mounts=()):
    from towr.domain.pc_distraction_models import distract_skill_profile
    for row in rows:
        if row.round_number > max_rounds or row.helper_id not in ids or row.recipient_id not in ids:
            raise ValueError('control Help requires actual source actors and round')
        if (row.helper_id in player_ids) != (row.recipient_id in player_ids):
            raise ValueError('control Help requires an actual ally')
        if row.helper_id in descriptions:
            helper = descriptions[row.helper_id]
            distract_skill_profile(getattr(helper, 'pc', helper), row.skill)
        if row.control is ControlCheck.CHARIOT:
            continue
        if row.recipient_id in descriptions:
            # A generated opponent in a concrete replay may have drawn no steed.
            if row.recipient_id in player_ids and getattr(descriptions[row.recipient_id], 'mount', None) is None:
                raise ValueError('mounted control Help requires a fixed rider with a steed')
        elif not any(generated_mounts):
            raise ValueError('generated mounted control Help requires a steed in the permitted pool')


def _mounted_help_test_id(state, actor, control, test_id, route, target):
    from towr.domain.pc_mount_models import _active_mount
    mount = _active_mount(state, actor)
    if mount is None:
        return None
    # Bind the movement phase and its physical route, without a journal index
    # that depends on what happens between the helper's and recipient's turns.
    fields = (mount.value, target, *route)
    binding = ':'.join(f'{len(value)}:{value}' for value in fields)
    return f'{test_id}:control:{control.value}:{binding}'


def _control_is_declared(state, actor, control):
    scene = state.source.battlefield
    return scene is not None and any(row.recipient_id == actor and row.control is control
        and row.round_number == state.round_state.round_number for row in scene.control_help)


def _assisted_athletics(state, actor, base, identifier):
    from towr.domain.pc_help_models import apply_skill_help
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_actor_injury
    drained = pc_actor_injury(state, actor).conditions.has(Condition.DRAINED)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,apply_skill_help(state, actor, Skill.ATHLETICS, replace(base, id=identifier), drained=drained))


def mounted_control_test(state, actor: str, control: ControlCheck, base: TestRequest,
                         route: tuple[str, ...], *, target: str) -> TestRequest:
    if not _control_is_declared(state, actor, control):
        return base
    identifier = _mounted_help_test_id(state, actor, control, base.id, route, target)
    return base if identifier is None else _assisted_athletics(state, actor, base, identifier)


def mounted_terrain_test(state, actor, base, clock, origin, path, movement) -> TestRequest:
    turn = clock.active_turn
    if turn is None or not turn.action_slots or not _control_is_declared(state, actor, ControlCheck.TERRAIN):
        return base
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof, PcBattlefieldRunProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof, water_route_original_producer
    if type(movement) in (PcWaterManoeuvreCompletionProof, PcWaterRouteContinuationProof):
        movement = water_route_original_producer(movement.source,movement.producer_index)
    if type(movement) not in (PcBattlefieldChargeProof,PcBattlefieldRunProof,PcPortalManoeuvreProof):
        return base
    from towr.domain.turn_models import CombatActionKind, ManoeuvreKind
    slot = turn.action_slots[-1]
    declaration = slot.declaration
    if (slot.index != 1 or declaration.kind is not CombatActionKind.MANOEUVRE
            or declaration.manoeuvre not in (ManoeuvreKind.CHARGE, ManoeuvreKind.RUN)):
        return base
    identifier = _mounted_terrain_test_id(state, actor, declaration.manoeuvre, origin, path)
    if identifier is None:
        return base
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    if any(type(proof := pc_melee_proof_event(entry)) is PcTerrainTraversalProof
            and proof.result.athletics_test_result.trace.request_id == identifier for entry in state.history):
        return base
    return _assisted_athletics(state, actor, base, identifier)


def _upcoming_mount_test(state, row):
    from towr.domain.pc_battlefield_models import battlefield_is_midair
    from towr.domain.pc_battlefield_manoeuvre_models import (
        build_pc_battlefield_charge, build_pc_battlefield_run, build_pc_battlefield_run_extension,
        proposed_pc_battlefield_manoeuvre,
    )
    from towr.domain.pc_battlefield_movement_models import expected_pc_battlefield_move
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_portal_manoeuvre_models import _parts
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    from towr.domain.pc_scene_feature_models import difficult_terrain_crossed
    from towr.domain.turn_models import (
        ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest, ManoeuvreKind,
    )
    from towr.rules.run_action_execution import execute_run_action
    from towr.rules.turn_resolution import reserve_combat_action_slot

    actor = row.recipient_id
    if not pc_is_mounted(state, actor) or not _available_body(state, actor):
        return None
    view = upcoming_help_turn(state, actor)
    if view is None:
        return None
    move = expected_pc_battlefield_move(view)
    if move is not None:
        request = move.movement_request
        path = () if request is None else request.traversed_zone_ids
        if (request is not None and request.crosses_difficult_terrain
                or pc_portal_touches_route(view, actor, path)):
            return None
        view = MorrPhysicalView(view, {'battlefield': move.state})
    proposal = proposed_pc_battlefield_manoeuvre(view)
    if proposal is None or proposal.kind not in (ManoeuvreKind.CHARGE, ManoeuvreKind.RUN):
        return None
    if ((row.control is ControlCheck.CHARGE and proposal.kind is not ManoeuvreKind.CHARGE)
            or (row.control is ControlCheck.RUN and proposal.kind is not ManoeuvreKind.RUN)):
        return None
    clock = reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(view, actor)+':control-forecast', view.round_state, actor,
        CombatActionDeclaration(CombatActionKind.MANOEUVRE, manoeuvre=proposal.kind),
        ActionSlotGrant.STANDARD)).state
    view = MorrPhysicalView(view, {'round_state': clock})
    target = proposal.target_id
    origin = view.battlefield.spatial.placement_for(actor).zone_id
    if proposal.kind is ManoeuvreKind.CHARGE:
        intent = build_pc_battlefield_charge(view, target)
        if row.control is ControlCheck.CHARGE:
            return None if intent.athletics_test is None else intent.athletics_test.id
        _, _, path, _ = _parts(intent)
    else:
        intent = build_pc_battlefield_run(view, target)
        if row.control is ControlCheck.RUN:
            extension = build_pc_battlefield_run_extension(view, execute_run_action(intent), target)
            return None if extension is None else extension.athletics_test.id
        path = (intent.destination_zone_id,)
    flying = any(battlefield_is_midair(view.battlefield, zone, zone=True) for zone in (origin, *path))
    if not difficult_terrain_crossed(view, actor, view.battlefield, path, moved=True, flying=flying):
        return None
    return _mounted_terrain_test_id(view, actor, proposal.kind, origin, path)


def _mounted_terrain_test_id(state, actor, manoeuvre, origin, path):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier = f'{pc_melee_action_id(state, actor)}:terrain:{manoeuvre.value}:athletics'
    return _mounted_help_test_id(state, actor, ControlCheck.TERRAIN, identifier, (origin, *path), '')


def selected_control_help(state: PcMeleeState) -> tuple[PcControlHelp, str] | None:
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.control_help or turn is None or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    row = next((row for row in scene.control_help if row.helper_id == turn.actor_id
        and row.round_number == state.round_state.round_number), None)
    if row is None or not scene_help_available(state, row.helper_id, row.recipient_id, row.skill):
        return None
    if row.control is ControlCheck.CHARIOT:
        from towr.domain.pc_chariot_models import attainable_chariot_crossing, chariot_control_test_id
        crossing = attainable_chariot_crossing(state, row.recipient_id)
        return None if crossing is None else (row, chariot_control_test_id(state, crossing))
    identifier = _upcoming_mount_test(state, row)
    return None if identifier is None else (row, identifier)


def build_control_help_action(state, selection):
    row, test_id = selection
    recipient_skill = Skill.DEXTERITY if row.control is ControlCheck.CHARIOT else Skill.ATHLETICS
    return build_scene_help_action(state, row.helper_id, row.recipient_id, row.skill, recipient_skill, test_id)
