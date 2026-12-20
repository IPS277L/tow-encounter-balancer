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
    turn = state.round_state.active_turn
    if turn is None:
        return None
    if turn.action_slots and (len(turn.action_slots) != 1 or turn.action_slots[0].closed
            or turn.action_slots[0].declaration != SHORT_SIZE_HIDING):
        return None
    return attainable_short_size_hiding(state, turn.actor_id)


def attainable_short_size_hiding(state, actor):
    scene = state.source.battlefield
    if (scene is None or not (scene.short_size_hiding or scene.zone_features)
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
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
    talent = next((row for row in actor_acquired_talents(state, actor) if row.id is TalentId.SHORT_SIZE), None)
    from towr.domain.pc_bilocation_combat import bilocation_body_history, current_bilocation_target
    from towr.domain.pc_vanguard_models import covered_hiding
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    has_cover = any(row.cover or row.concealment for row in scene.zone_features)
    if ((talent is None and not has_cover) or not _available_body(state,actor)
            or pc_is_mounted(state,actor) or pc_companion(state,actor) is not None
            or pc_summon(state,actor) is not None):
        return None
    description = (state.source.participant(actor).pc if actor in state.source.pc_activation_order
        else pc_npc_creature_source(state, actor))
    try:
        declared_perception_stealth_profile(description)
    except ValueError:
        return None
    speed = pc_battlefield_actor_speed(state,actor)
    if (actor in state.battlefield.spatial.free_move_used_entity_ids
            or speed is MovementSpeed.SLOW
            or any(pc_actor_injury(state, actor).conditions.has(condition)
                for condition in (Condition.BURDENED, Condition.PRONE, Condition.BROKEN))):
        return None
    zone = state.battlefield.spatial.placement_for(actor).zone_id
    bilocated = current_bilocation_target(state,actor) is not None
    used = {row.request.hiding_position_id for _,row in bilocation_body_history(state,actor,since_creation=True)
        if type(row) is PcShortSizeHidingProof and row.actor_id == actor
        and (row.request.short_size_hiding is not None or row.result.hidden_attack_opportunity is not None)}
    if has_cover:
        quiet = covered_hiding(state,actor,speed,used,ordinary_cover=bilocated)
        if quiet is not None:
            return quiet
    if talent is None:
        return None
    opponents = pc_opponent_ids(state, actor)
    return next((ShortSizeHidingPermission(actor, talent, spot) for spot in scene.short_size_hiding
        if spot.id not in used and zone == f'{state.source.facts.zone_id}:zone:{spot.zone}'
        and spot.larger_observer_id in opponents
        and state.battlefield.spatial.placement_for(spot.larger_observer_id).zone_id == zone
        and actor_awareness_profile(state, spot.larger_observer_id) is not None
        and _available_body(state, spot.larger_observer_id)), None)


def move_quietly_id(state, permission):
    from towr.domain.pc_vanguard_models import CoveredHiding
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    actor = permission.actor_id
    return (pc_melee_action_id(state,actor)+':move-quietly:'+permission.position_id
        if type(permission) is CoveredHiding or current_bilocation_target(state,actor) is not None
        else state.source.id+':short-size:'+actor+':'+permission.position_id)


def move_quietly_opposition(state, permission):
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.pc_vanguard_models import CoveredHiding
    actor = permission.actor_id
    covered = type(permission) is CoveredHiding
    identifier = move_quietly_id(state,permission)
    candidates = permission.observer_ids if covered else (permission.larger_observer_id,)
    tests = tuple((enemy,_social_test(state,enemy,identifier+':awareness'+(':'+enemy if covered else ''),Skill.AWARENESS,actor))
        for enemy in candidates)
    observer,awareness = max(tests,key=lambda row: sum(number*chance
        for number,chance in enumerate(_distribution(row[1]))))
    from towr.domain.pc_distraction_talent_models import select_snake_charmer_test
    snake,awareness = select_snake_charmer_test(state,actor,observer,awareness)
    resistance = Skill.AWARENESS if snake is None else snake.opportunity.skill
    observers = tuple(MoveQuietlyObserver(enemy,awareness,1,resistance,snake_charmer=snake) if enemy==observer
        else MoveQuietlyObserver(enemy,test,0) for enemy,test in tests)
    return observer, awareness, observers


def build_short_size_hiding(state):
    permission = selected_short_size_hiding(state)
    if permission is None:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_vanguard_models import CoveredHiding
    from towr.domain.movement_models import FreeMovementRequest
    from towr.domain.pc_acrobatic_models import actor_acrobatic_source
    from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
    from towr.domain.pc_terrain_models import terrain_test_required_for_route
    from towr.domain.pc_move_quietly_help_models import move_quietly_help_test_id
    actor = permission.actor_id
    conditions = pc_actor_injury(state,actor).conditions
    speed = pc_battlefield_actor_speed(state,actor)
    covered = type(permission) is CoveredHiding
    route = permission.route if covered else ()
    identifier = move_quietly_id(state,permission)
    observer, awareness, observers = move_quietly_opposition(state,permission)
    stealth = _social_test(state,actor,move_quietly_help_test_id(state,permission,observer),
        Skill.STEALTH,observer,sight_required=False,assisted=True)
    terrain = bool(route) and terrain_test_required_for_route(state,actor,route)
    movement = (FreeMovementRequest(identifier+':movement',state.round_state,state.battlefield.spatial,actor,
        speed,conditions,route,vanguard=permission.movement,acrobatic=actor_acrobatic_source(state,actor),
        crosses_difficult_terrain=terrain,terrain_resolution_deferred=terrain,
        path_entity_ids=pc_enemy_path_blockers(state,actor,route)) if route else None)
    return MoveQuietlyActionExecutionRequest(identifier,actor,1,speed,conditions,observers,
        OpposedTestRequest(identifier+':opposed', stealth, awareness, TieBreak(MOVE_QUIETLY_TIE_RULE_ID, OpposedSide.INITIATOR)),
        state.round_state,state.battlefield.spatial,covered,
        MoveQuietlyHidingChoice.HIDE_ALONG_ROUTE if route else MoveQuietlyHidingChoice.HIDE_IN_CURRENT_ZONE,
        free_movement=movement,hiding_position_id=permission.position_id,short_size_hiding=None if covered else permission)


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
    if state.source.battlefield is None or not (state.source.battlefield.short_size_hiding
            or any(row.cover or row.concealment for row in state.source.battlefield.zone_features)):
        return False
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_perception_models import PcPerceptionProof
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance, bilocation_body_history
    history = getattr(state,'history',())
    defender_history = {index for index,_ in bilocation_body_history(state,defender,since_creation=True)}
    current = None
    for index,row in reversed(tuple(bilocation_body_history(state,attacker,since_creation=True))):
        if type(row) in pc_kernel_attack_types() and row.request.actor_id == attacker:
            break
        if (type(row) is PcTerrainTraversalProof and row.request.actor_id == attacker
                and row.result.prone_application is not None):
            break
        if (type(row) is PcPerceptionProof and row.actor_id == defender and index in defender_history
                and row.request.opportunity.target_id == attacker and row.result.revealed_target):
            break
        if type(row) is PcShortSizeHidingProof and row.actor_id == attacker:
            current = row
            break
    if current is None or index not in defender_history or current.result.hidden_attack_opportunity is None:
        return False
    opportunity = current.result.hidden_attack_opportunity
    if defender not in opportunity.unaware_enemy_ids:
        return False
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_after_history_entry
    from towr.domain.pc_terminal_equipment_models import native_terminal_equipment_changes
    field = field_after_quiet_hiding(current)
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_bilocation_combat import (
        PcBilocationChannelEnd, PcBilocationChannelStart, PcBilocationEnd,
        PcBilocationFocus, PcBilocationRevealProof, _survivor_after_reveal,
    )
    poses = (attacker, defender)
    appearances = {row.cast_id: row.bodies.source.caster_id for row in history
        if type(row) is PcBilocationAppearance}
    focused = {}

    def follow(proof, poses):
        if type(proof) in (PcBilocationChannelStart, PcBilocationChannelEnd):
            proof = proof.focus
        if type(proof) is PcBilocationFocus:
            caster = appearances[proof.cast_id]
            parked = proof.cast_id+':bilocation-body'
            focused[proof.cast_id] = proof.body
            if proof.before != proof.after:
                swapped = {caster:parked,parked:caster}
                return tuple(swapped.get(actor,actor) for actor in poses)
        if type(proof) in (PcBilocationRevealProof,PcBilocationEnd):
            from towr.domain.pc_bilocation_models import BilocationBody
            survivor = _survivor_after_reveal(proof) if type(proof) is PcBilocationRevealProof else proof.survivor
            caster = survivor.effect.caster_id
            cast_id = survivor.effect.source_cast_id
            parked = cast_id+':bilocation-body'
            first_focused = focused.get(cast_id,BilocationBody.FIRST) is BilocationBody.FIRST
            keep, lost = (caster,parked) if (survivor.body_id == caster) == first_focused else (parked,caster)
            if lost in poses:
                return None
            return tuple(caster if actor == keep else actor for actor in poses)
        return poses

    def position(battlefield, ids):
        placements = {row.entity_id:row for row in battlefield.spatial.placements}
        if any(actor not in placements for actor in ids):
            return None
        return (tuple((placements[actor].zone_id,placements[actor].side_id) for actor in ids),
            battlefield_range(battlefield,*ids) is RangedWeaponRange.CLOSE)

    for proof in history[:index+1]:
        follow(proof,())
    terminal = native_terminal_equipment_changes(state)
    for offset in range(index+1, len(history)):
        proof = pc_melee_proof_event(history[offset])
        next_poses = follow(proof,poses)
        if next_poses is None:
            return False
        updated = pc_battlefield_after_history_entry(state, field, offset, proof,
            terminal.get(offset, ()))
        if position(updated,next_poses) != position(field,poses):
            return False
        field = updated
        poses = next_poses
    return poses == (attacker,defender) and position(field,poses) == position(state.battlefield,poses)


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
            (expected.selected_observer.entity_id, expected.selected_observer.awareness_skill, expected.opposed_test.opponent, opposed.opponent,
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
    observers = tuple(observer if row.entity_id == observer.entity_id else row for row in expected.observers)
    expected = replace(expected, observers=observers, opposed_test=replace(expected.opposed_test,
        initiator=effective[0], opponent=effective[1]))
    slot, movement = prepare_move_quietly(expected)
    _same(proof.result, complete_move_quietly(expected, opposed, slot, movement),
        'Short Size hiding changed its canonical clock or outcome')
    return dict(updates, party=tuple(party.values()), round_state=proof.result.round_state,
        battlefield=field_after_quiet_hiding(proof))


def field_after_quiet_hiding(proof):
    from towr.domain.pc_battlefield_models import with_actor_placement
    field = proof.battlefield
    movement = proof.result.free_movement_result
    if movement is not None:
        field = with_actor_placement(field,proof.actor_id,movement.destination_zone_id)
    return replace(field,spatial=proof.result.spatial_state)
