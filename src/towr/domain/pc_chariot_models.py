"""A declared chariot crossing with real driver and passenger bodies (PG V125–126)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.test_models import Skill, TestRequest, TestResult
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind, ManoeuvreKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline, PcMeleeState

CHARIOT_CONTROL_RULE_ID = 'RULE-VEHICLE-001:chariot-control'
CHARIOT_MANOEUVRE = CombatActionDeclaration(CombatActionKind.MANOEUVRE,manoeuvre=ManoeuvreKind.CHARIOT_CONTROL)


@dataclass(frozen=True, slots=True)
class ChariotCrossing:
    id: str
    driver_id: str
    passenger_ids: tuple[str, ...]
    traction_confirmed: bool
    round_number: int
    from_zone: int
    to_zone: int

    def __post_init__(self):
        if type(self.passenger_ids) is not tuple or not 1 <= len(self.passenger_ids) <= 2:
            raise ValueError('the chariot has one driver and one or two actual passengers')
        ids = (self.driver_id,*self.passenger_ids)
        if any(type(value) is not str or not value.strip() for value in (self.id,*ids)) or len(set(ids)) != len(ids):
            raise ValueError('the chariot needs distinct actual occupants')
        if self.traction_confirmed is not True:
            raise ValueError('a chariot needs its actual full animal team confirmed')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('chariot manoeuvre needs an actual positive round')
        if any(type(zone) is not int for zone in (self.from_zone,self.to_zone)) or abs(self.from_zone-self.to_zone) != 1:
            raise ValueError('the chariot crossing requires one actual adjacent ground zone')


def validate_chariot_scene(spec, player_ids, enemy_ids, max_rounds, *, descriptions=None):
    if spec is None:
        return
    sides = (set(player_ids),set(enemy_ids))
    used = set()
    for crossing in spec.chariot_crossings:
        occupants = {crossing.driver_id,*crossing.passenger_ids}
        if not any(occupants <= side for side in sides) or crossing.round_number > max_rounds:
            raise ValueError('chariot needs one side of actual occupants and an admitted round')
        keys = {(crossing.round_number,occupant) for occupant in occupants}
        if keys.intersection(used):
            raise ValueError('an occupant cannot be assigned to two chariot crossings in a round')
        used.update(keys)
        if descriptions is not None:
            for occupant in occupants.intersection(descriptions):
                if getattr(descriptions[occupant],'mount',None) is not None:
                    raise ValueError('chariot occupants cannot simultaneously ride a steed')
            if crossing.driver_id in descriptions:
                from towr.domain.pc_distraction_models import distract_skill_profile
                driver = descriptions[crossing.driver_id]
                distract_skill_profile(getattr(driver,'pc',driver),Skill.DEXTERITY)


def selected_pc_chariot_crossing(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.chariot_crossings or turn is None or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration != CHARIOT_MANOEUVRE):
        return None
    return attainable_chariot_crossing(state, turn.actor_id)


def attainable_chariot_crossing(state, driver_id):
    scene = state.source.battlefield
    crossing = next((row for row in scene.chariot_crossings
        if row.driver_id == driver_id and row.round_number == state.round_state.round_number),None)
    if crossing is None:
        return None
    from towr.domain.pc_smash_models import smash_scene_object_disabled
    from towr.domain.pc_rust_models import rust_object_disabled
    if smash_scene_object_disabled(state,crossing.id) or rust_object_disabled(state,crossing.id):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury, pc_active_actor_ids
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    from towr.domain.pc_water_movement_models import water_touches_route
    actor = crossing.driver_id
    body = pc_actor_injury(state,actor)
    if not _available_body(state,actor) or any(body.conditions.has(condition)
            for condition in (Condition.BURDENED,Condition.BROKEN,Condition.PRONE)):
        return None
    occupants = (actor,*crossing.passenger_ids)
    spatial = state.battlefield.spatial
    origin, destination = (_chariot_zone(state,zone) for zone in (crossing.from_zone,crossing.to_zone))
    active = set(pc_active_actor_ids(state))
    if (any(occupant not in active or pc_is_mounted(state,occupant)
            or spatial.placement_for(occupant).zone_id != origin for occupant in occupants)
            or actor in spatial.free_move_used_entity_ids):
        return None
    if (pc_enemy_path_blockers(state,actor,(destination,))
            or any(not battlefield_path_available(state,occupant,(destination,))
            or pc_portal_touches_route(state,occupant,(destination,))
            or water_touches_route(state,occupant,(destination,)) for occupant in occupants)):
        return None
    return crossing


def _chariot_zone(state, index):
    return f'{state.source.facts.zone_id}:zone:{index}'


def chariot_control_test_id(state, crossing):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return pc_melee_action_id(state,crossing.driver_id)+':chariot:'+crossing.id


def chariot_control_test(state, crossing):
    from towr.domain.pc_scrutiny_models import _social_test
    return _social_test(state,crossing.driver_id,chariot_control_test_id(state,crossing),
        Skill.DEXTERITY,None,assisted=bool(state.source.battlefield.control_help))


@dataclass(frozen=True, slots=True)
class PcChariotControlProof:
    crossing: ChariotCrossing
    test: TestRequest
    result: TestResult
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):
        return self.crossing.driver_id

    @property
    def id(self):
        return self.test.id

    @property
    def tests(self):
        return ((self.actor_id,self.test,self.result),)


def chariot_after_control(field, crossing, destination):
    from towr.domain.pc_battlefield_models import with_actor_placement
    occupants = (crossing.driver_id,*crossing.passenger_ids)
    for occupant in occupants:
        field = with_actor_placement(field,occupant,destination)
    pairs = tuple((actor,other) for index,actor in enumerate(occupants) for other in occupants[index+1:])
    return replace(field,close_pairs=(*field.close_pairs,*pairs))


def field_after_chariot_proof(field, proof):
    if proof.result.succeeded:
        origin = field.spatial.placement_for(proof.actor_id).zone_id
        prefix, _, _ = origin.rpartition(':zone:')
        destination = f'{prefix}:zone:{proof.crossing.to_zone}'
        field = chariot_after_control(field,proof.crossing,destination)
    spatial = replace(field.spatial,free_move_used_entity_ids=(*field.spatial.free_move_used_entity_ids,proof.actor_id))
    return replace(field,spatial=spatial)


def project_chariot_control(state: PcMeleeState, proof: PcChariotControlProof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    crossing = selected_pc_chariot_crossing(state)
    turn = state.round_state.active_turn
    if crossing is None or turn is None or not turn.action_slots:
        raise ValueError('chariot control needs its actual unused manoeuvre and occupants')
    _same(proof.crossing,crossing,'chariot control changed its actual crossing or occupants')
    request = chariot_control_test(state,crossing)
    actor = crossing.driver_id
    updates = {}
    actual = project_distract_test(state,updates,actor,Skill.DEXTERITY,request,proof.result,
        proof.decline,proof.glorious,action=CombatActionKind.MANOEUVRE)
    _same(proof.test,actual,'chariot control changed the actual Driving Test')
    slot = turn.action_slots[0]
    receipt = ActionExecutionReceipt(request.id,CHARIOT_CONTROL_RULE_ID,request.id,proof.result.trace.request_id,
        actor,state.round_state.round_number,slot.index,slot.declaration)
    updates.update(round_state=replace(state.round_state,active_turn=replace(turn,
        action_slots=(replace(slot,execution=receipt),))),battlefield=field_after_chariot_proof(state.battlefield,proof))
    return updates
