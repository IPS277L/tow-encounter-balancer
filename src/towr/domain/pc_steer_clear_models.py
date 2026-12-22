"""Steer Clear consumes a successful, actor-owned control Test once."""
from __future__ import annotations

from dataclasses import dataclass

from towr.domain.condition_models import Condition
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind

STEER_CLEAR_RULE_ID = 'RULE-TALENT-002:steer-clear'


@dataclass(frozen=True, slots=True)
class PcSteerClearProof:
    actor_id: str
    passenger_id: str
    test_id: str
    skill: Skill

    @property
    def id(self):
        return self.test_id+':steer-clear'


def _control_tests(state, entry, actor, turn):
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof, PcBattlefieldRunProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    kind = type(entry)
    if kind is PcBattlefieldChargeProof and entry.actor_id == actor and entry.request.round_state.round_number == state.round_state.round_number:
        return (entry.result.athletics_test_result,)
    if kind is PcBattlefieldRunProof and entry.actor_id == actor and entry.request.round_state.round_number == state.round_state.round_number:
        return () if entry.extension_result is None else (entry.extension_result.athletics_test_result,)
    if kind is PcPortalManoeuvreProof and entry.actor_id == actor and entry.source.round_state.round_number == state.round_state.round_number:
        return tuple(receipt.result for receipt in entry.athletics_fates)
    if (kind is PcWaterManoeuvreCompletionProof and entry.actor_id == actor
            and entry.source.round_state.round_number == state.round_state.round_number):
        return () if entry.athletics is None else (entry.athletics.result,)
    if (kind is PcTerrainTraversalProof and entry.request.actor_id == actor
            and entry.request.round_state.round_number == state.round_state.round_number
            and len(entry.request.round_state.active_turn.action_slots) == len(turn.action_slots)):
        return (entry.result.athletics_test_result,)
    return ()


def steer_clear_passenger_available(state, passenger):
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    injury = pc_actor_injury(state,passenger)
    return (injury.conditions.has(Condition.STAGGERED)
        and not _confirmed_dead(state,passenger,injury)
        and Condition.STAGGERED not in pc_prayer_ongoing_conditions(state,passenger)
        and (type(injury) is not CharacterInjuryState or not has_ongoing_condition(injury,Condition.STAGGERED)))


def expected_pc_steer_clear(state):
    scene = state.source.battlefield
    if scene is None or not (scene.chariot_crossings or state.mounts or getattr(scene,'combat_vehicles',())):
        return None
    turn = state.round_state.active_turn
    if turn is None or not turn.action_slots or state.pending or state.pending_wound is not None:
        return None
    slot = turn.action_slots[-1]
    actor = turn.actor_id
    if slot.declaration.kind is not CombatActionKind.MANOEUVRE:
        return None
    from towr.domain.talent_actor_models import actor_has_talent
    if not actor_has_talent(state,actor,TalentId.STEER_CLEAR):
        return None
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_chariot_models import CHARIOT_MANOEUVRE, PcChariotControlProof
    from towr.domain.pc_vehicle_models import PcVehicleDriveProof,actor_combat_vehicle,VehicleDriveMode
    vehicle=actor_combat_vehicle(state,actor)
    driving = slot.declaration == CHARIOT_MANOEUVRE or vehicle is not None
    if not driving and (not pc_is_mounted(state,actor) or not steer_clear_passenger_available(state,actor)):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.turn_models import CombatActionSlotResult
    for event in reversed(state.history):
        proof = pc_melee_proof_event(event)
        if type(proof) is CombatActionSlotResult:
            break
        if type(proof) is PcSteerClearProof and proof.actor_id == actor:
            return None
        if driving:
            if (type(proof) is PcVehicleDriveProof and proof.actor_id==actor and proof.result is not None
                    and proof.result.succeeded and proof.drive.mode is not VehicleDriveMode.FREE):
                passenger=next((candidate for candidate in proof.after.occupant_ids if steer_clear_passenger_available(state,candidate)),None)
                if passenger is not None:return PcSteerClearProof(actor,passenger,proof.result.trace.request_id,Skill.DEXTERITY)
            if type(proof) is PcChariotControlProof and proof.actor_id == actor and proof.result.succeeded:
                passenger = next((candidate for candidate in (*proof.crossing.passenger_ids,actor)
                    if steer_clear_passenger_available(state,candidate)),None)
                if passenger is not None:
                    return PcSteerClearProof(actor,passenger,proof.result.trace.request_id,Skill.DEXTERITY)
            continue
        for test in _control_tests(state,proof,actor,turn):
            if test is not None and test.succeeded:
                return PcSteerClearProof(actor,actor,test.trace.request_id,Skill.ATHLETICS)
    return None


def project_pc_steer_clear(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_hold_line_models import _removed_injury
    _same(proof,expected_pc_steer_clear(state),'Steer Clear requires the actual successful unused control Test')
    updates = {}
    _put_injury(state,updates,proof.passenger_id,_removed_injury(pc_actor_injury(state,proof.passenger_id)))
    return updates
