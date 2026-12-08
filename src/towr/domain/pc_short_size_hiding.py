"""Use the existing Move Quietly action at an actual confirmed Short Size spot."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.move_quietly_models import (
    MOVE_QUIETLY_TIE_RULE_ID, MoveQuietlyActionExecutionRequest, MoveQuietlyActionExecutionResult,
    MoveQuietlyHidingChoice, MoveQuietlyObserver,
)
from towr.domain.short_size_models import ShortSizeHidingPermission
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import OpposedSide, OpposedTestRequest, Skill, TieBreak
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ManoeuvreKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.pc_melee_result_models import PcFateDecline

SHORT_SIZE_HIDING = CombatActionDeclaration(CombatActionKind.MANOEUVRE, manoeuvre=ManoeuvreKind.MOVE_QUIETLY)


def selected_short_size_hiding(state):
    spot_bank = () if state.source.battlefield is None else state.source.battlefield.short_size_hiding
    turn = state.round_state.active_turn
    if not spot_bank or turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:
        return None
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration != SHORT_SIZE_HIDING):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury, pc_opponent_ids
    from towr.domain.pc_aim_source_models import actor_awareness_profile
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.movement_models import MovementSpeed
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.pc_perception_models import declared_perception_stealth_profile
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    actor = turn.actor_id
    talent = next((row for row in actor_acquired_talents(state, actor) if row.id is TalentId.SHORT_SIZE), None)
    if talent is None or not _available_body(state, actor) or pc_is_mounted(state, actor):
        return None
    description = (state.source.participant(actor).pc if actor in state.source.pc_activation_order
        else pc_npc_creature_source(state, actor))
    try:
        declared_perception_stealth_profile(description)
    except ValueError:
        return None
    if (actor in state.battlefield.spatial.free_move_used_entity_ids
            or pc_battlefield_actor_speed(state, actor) is MovementSpeed.SLOW
            or any(pc_actor_injury(state, actor).conditions.has(condition)
                for condition in (Condition.BURDENED, Condition.PRONE, Condition.BROKEN))):
        return None
    zone = state.battlefield.spatial.placement_for(actor).zone_id
    used = {row.request.hiding_position_id for row in state.history
        if type(row) is PcShortSizeHidingProof and row.actor_id == actor}
    opponents = pc_opponent_ids(state, actor)
    return next((ShortSizeHidingPermission(actor, talent, spot) for spot in spot_bank
        if spot.id not in used and zone == f'{state.source.facts.zone_id}:zone:{spot.zone}'
        and spot.larger_observer_id in opponents
        and state.battlefield.spatial.placement_for(spot.larger_observer_id).zone_id == zone
        and actor_awareness_profile(state, spot.larger_observer_id) is not None
        and _available_body(state, spot.larger_observer_id)), None)


def build_short_size_hiding(state):
    permission = selected_short_size_hiding(state)
    if permission is None:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_scrutiny_models import _social_test
    actor, observer = permission.actor_id, permission.larger_observer_id
    identifier = state.source.id + ':short-size:' + actor + ':' + permission.position_id
    stealth = _social_test(state, actor, identifier+':stealth', Skill.STEALTH, observer, sight_required=False)
    awareness = _social_test(state, observer, identifier+':awareness', Skill.AWARENESS, actor)
    return MoveQuietlyActionExecutionRequest(identifier, actor, 1, pc_battlefield_actor_speed(state, actor),
        pc_actor_injury(state, actor).conditions, (MoveQuietlyObserver(observer, awareness, 0),),
        OpposedTestRequest(identifier+':opposed', stealth, awareness, TieBreak(MOVE_QUIETLY_TIE_RULE_ID, OpposedSide.INITIATOR)),
        state.round_state, state.battlefield.spatial, False, MoveQuietlyHidingChoice.HIDE_IN_CURRENT_ZONE,
        hiding_position_id=permission.position_id, short_size_hiding=permission)


@dataclass(frozen=True, slots=True)
class PcShortSizeHidingProof:
    request: MoveQuietlyActionExecutionRequest
    result: MoveQuietlyActionExecutionResult
    decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None
    opposition_decline: PcFateDecline | None
    opposition_glorious: FateGloriousSpendResult | None
    battlefield: PcBattlefieldState

    @property
    def id(self): return self.request.id

    @property
    def actor_id(self): return self.request.actor_id

    @property
    def tests(self):
        source = self.result.source_request
        opposed = self.result.opposed_test_result
        return ((self.actor_id, source.opposed_test.initiator, opposed.initiator),
            (source.selected_observer.entity_id, source.opposed_test.opponent, opposed.opponent))


def hidden_from_short_size(state, attacker, defender):
    if state.source.battlefield is None or not state.source.battlefield.short_size_hiding:
        return False
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_perception_models import PcPerceptionProof
    current = None
    for index in range(len(state.history)-1, -1, -1):
        row = pc_melee_proof_event(state.history[index])
        if type(row) in pc_kernel_attack_types() and row.request.actor_id == attacker:
            break
        if (type(row) is PcPerceptionProof and row.actor_id == defender
                and row.request.opportunity.target_id == attacker and row.result.revealed_target):
            break
        if type(row) is PcShortSizeHidingProof and row.actor_id == attacker:
            current = row
            break
    if current is None or current.result.hidden_attack_opportunity is None:
        return False
    opportunity = current.result.hidden_attack_opportunity
    if defender not in opportunity.unaware_enemy_ids:
        return False
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_after_history_entry
    from towr.domain.pc_terminal_equipment_models import native_terminal_equipment_changes
    field = replace(current.battlefield, spatial=current.result.spatial_state)
    pair = frozenset((attacker, defender))
    def position(battlefield):
        return (tuple(row for row in battlefield.spatial.placements if row.entity_id in pair),
            any(frozenset(actors) == pair for actors in battlefield.close_pairs))
    terminal = native_terminal_equipment_changes(state)
    for offset in range(index+1, len(state.history)):
        updated = pc_battlefield_after_history_entry(state, field, offset, state.history[offset],
            terminal.get(offset, ()))
        if position(updated) != position(field):
            return False
        field = updated
    return position(field) == position(state.battlefield)


def project_short_size_hiding(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_melee_result_models import _test_result, pc_after_test
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_npc_champion_models import npc_champion_after_test
    from towr.rules.move_quietly_resolution import complete_move_quietly, prepare_move_quietly
    expected = build_short_size_hiding(state)
    if expected is None:
        raise ValueError('Short Size hiding requires its actual available spot')
    _same(proof.battlefield, state.battlefield, 'Short Size hiding changed its preceding physical field')
    _same(proof.request, expected, 'Short Size hiding changed its scene, actor or Test')
    _same(replace(proof.result), proof.result, 'Short Size hiding changed its actual result')
    updates = {}
    party = {member.actor_id: member for member in state.party}
    opposed = proof.result.opposed_test_result
    effective = []
    for actor, skill, test, result, decline, glorious in (
            (proof.actor_id, Skill.STEALTH, expected.opposed_test.initiator, opposed.initiator,
                proof.decline, proof.glorious),
            (expected.selected_observer.entity_id, Skill.AWARENESS, expected.opposed_test.opponent, opposed.opponent,
                proof.opposition_decline, proof.opposition_glorious)):
        if actor in party:
            test, fate = validate_pc_test_fate(state, actor, skill, test, result, decline, glorious)
            member = party[actor]
            party[actor] = replace(member, fate=fate, injury=pc_after_test(state, actor, member.injury))
        else:
            if decline is not None or glorious is not None:
                raise ValueError('NPC hiding and observation have no Fate')
            _test_result(test, result)
            if type(injury := pc_actor_injury(state, actor)) is CharacterInjuryState:
                updates.update(pc_actor_npc_update(MorrPhysicalView(state, updates),actor,
                    injury=npc_champion_after_test(state, actor, injury)))
        effective.append(test)
    if proof.actor_id in party:
        member = party[proof.actor_id]
        view = MorrPhysicalView(state, {'party':tuple(party.values())})
        party[proof.actor_id] = replace(member, injury=pc_injury_after_hand_use(
            view, proof.actor_id, CombatActionKind.MANOEUVRE, ()))
    elif type(pc_actor_injury(state, proof.actor_id)) is CharacterInjuryState:
        view = MorrPhysicalView(state, updates)
        updates.update(pc_actor_npc_update(view, proof.actor_id,
            injury=pc_injury_after_hand_use(view, proof.actor_id, CombatActionKind.MANOEUVRE, ())))
    observer = replace(expected.selected_observer, awareness_test=effective[1])
    expected = replace(expected, observers=(observer,), opposed_test=replace(expected.opposed_test,
        initiator=effective[0], opponent=effective[1]))
    slot, movement = prepare_move_quietly(expected)
    _same(proof.result, complete_move_quietly(expected, opposed, slot, movement),
        'Short Size hiding changed its canonical clock or outcome')
    return dict(updates, party=tuple(party.values()), round_state=proof.result.round_state,
        battlefield=replace(state.battlefield, spatial=proof.result.spatial_state))
