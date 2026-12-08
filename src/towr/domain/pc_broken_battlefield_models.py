"""PG122 mandatory Broken movement in the actual PC/generated battlefield.

Safety is a Zone containing no living enemy actor. Ground-object markers do
not count as enemies. Reaching safety is not an exit, defeat or recovery from
Broken. Valour permits Recover with an actual ally and uses the actor's
supplied Willpower when removing Broken.
"""
from __future__ import annotations
from towr.domain.pc_acrobatic_models import actor_acrobatic_source
from towr.domain.pc_movement_block_models import pc_enemy_path_blockers

from collections import deque
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.movement_models import (
    FreeMovementRequest,FreeMovementResult,RunActionExecutionRequest,RunActionExecutionResult,MovementSpeed,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement
from towr.domain.pc_battlefield_movement_models import _conditions,_enemies,battlefield_path_available
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverActionExecutionResult, RecoverConditionRemovalChoice,
    RecoverConditionTarget, RecoverMode, ValourRecoverSource, _expected_recover_execution,
)
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatRoundState,CombatActionDeclaration,CombatActionKind,ManoeuvreKind
from towr.domain.fate_models import FateGloriousSpendResult
if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline
from towr.rules.free_movement_resolution import resolve_free_movement
from towr.rules.run_action_execution import execute_run_action


class PcBrokenBlockReason(str,Enum):
    PRONE='prone'
    DEFENCELESS='defenceless'
    NO_LEGAL_ROUTE='no_legal_route'
    ACTION_UNAVAILABLE='action_unavailable'
    SLOW='slow'
    BURDENED='burdened'


@dataclass(frozen=True,slots=True)
class PcBrokenMoveProof:
    actor_id: str
    source_round: CombatRoundState
    previous: PcBattlefieldState
    state: PcBattlefieldState
    enemy_ids: tuple[str,...]
    safe_zone_id: str
    request: FreeMovementRequest
    result: FreeMovementResult


@dataclass(frozen=True,slots=True)
class PcBrokenRunProof:
    actor_id: str
    source_round: CombatRoundState
    previous: PcBattlefieldState
    state: PcBattlefieldState
    enemy_ids: tuple[str,...]
    safe_zone_id: str
    request: RunActionExecutionRequest
    result: RunActionExecutionResult


@dataclass(frozen=True,slots=True)
class PcBrokenBlockedProof:
    actor_id: str
    source_round: CombatRoundState
    previous: PcBattlefieldState
    enemy_ids: tuple[str,...]
    reason: PcBrokenBlockReason


PC_BROKEN_BATTLEFIELD_PROOFS=(PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof)


def _actor(state):
    if state.source.battlefield is None or state.battlefield is None:return None
    turn=state.round_state.active_turn
    if turn is None:return None
    actor=turn.actor_id
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury,pc_active_actor_ids
    side=pc_actor_side(state,actor)
    if turn.side is not side:
        raise ValueError('Broken turn differs from the actual actor side')
    if actor not in pc_active_actor_ids(state,side):return None
    if not pc_actor_injury(state,actor).conditions.has(Condition.BROKEN):return None
    return actor


def pc_broken_has_enemy_in_zone(state,actor):
    spatial=state.battlefield.spatial
    zone=spatial.placement_for(actor).zone_id
    return any(spatial.placement_for(enemy).zone_id==zone for enemy in _enemies(state,actor))


def valour_recover_source(state, actor):
    from towr.domain.pc_give_ground_models import give_ground_allies_in_zone
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_catalog import TalentId
    if state.battlefield is None:
        return None
    talent = next((row for row in actor_acquired_talents(state, actor)
        if row.id is TalentId.VALOUR_OF_AGES), None)
    if talent is None:
        return None
    zone = state.battlefield.spatial.placement_for(actor).zone_id
    allies = give_ground_allies_in_zone(state, actor, zone)
    return ValourRecoverSource(actor, talent, state.battlefield.spatial, allies) if allies else None


def pc_broken_must_leave_zone(state, actor):
    return pc_broken_has_enemy_in_zone(state, actor) and valour_recover_source(state, actor) is None


def recover_enemy_zone_source(state, actor, conditions, default_enemy_presence):
    if state.battlefield is None or not conditions.has(Condition.BROKEN):
        return default_enemy_presence, None
    occupied = pc_broken_has_enemy_in_zone(state, actor)
    return occupied, valour_recover_source(state, actor) if occupied else None


def pc_broken_turn_blocked(state):
    actor=_actor(state)
    if actor is None:return False
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    for proof in state.history:
        if (type(proof) is PcBrokenBlockedProof and proof.actor_id==actor
                and proof.source_round.round_number==state.round_state.round_number):return True
        if (type(proof) is PcPortalManoeuvreProof and proof.actor_id==actor
                and proof.source.round_state.round_number==state.round_state.round_number
                and type(proof.request.intent) in (PcBrokenMoveProof,PcBrokenRunProof)
                and any(segment.blocked for segment in proof.segments)):
            return True
    return False


def pc_broken_standard_recover_selected(state):
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:return False
    actor=_actor(state)
    if actor is None or pc_broken_turn_blocked(state) or pc_broken_must_leave_zone(state,actor):return False
    if _conditions(state,actor).has(Condition.DEFENCELESS):return False
    turn=state.round_state.active_turn
    return not turn.action_slots or not turn.action_slots[-1].closed


def build_valour_broken_recover(state):
    """Use the real Willpower option when the actor's source provides it."""
    if not pc_broken_standard_recover_selected(state):
        return None
    actor = state.round_state.active_turn.actor_id
    valour = valour_recover_source(state, actor)
    if valour is None:
        return None
    turn = state.round_state.active_turn
    if (not turn.action_slots or turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration != CombatActionDeclaration(CombatActionKind.RECOVER)):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.injury_models import CharacterInjuryState
    injury = pc_actor_injury(state, actor)
    if (Condition.BROKEN in (pc_prayer_ongoing_conditions(state, actor) | external_magic_conditions(state, actor))
            or type(injury) is CharacterInjuryState and has_ongoing_condition(injury, Condition.BROKEN)):
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    identifier = pc_melee_action_id(state, actor) + ':valour-recover'
    if actor in state.source.pc_activation_order:
        profile = state.source.participant(actor).pc
        has_profile = profile.willpower is not None and profile.reason is not None
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        profile = pc_npc_creature_source(state, actor)
        has_profile = (profile.skill_rating(Skill.WILLPOWER) is not None if type(profile) is FullCreatureSource
            else profile is not None and profile.willpower is not None and profile.reason is not None)
    if not has_profile:
        return None
    test = actor_willpower_test(state, actor, identifier + ':willpower')
    choice = RecoverConditionRemovalChoice(RecoverConditionTarget(actor, injury.conditions, None),
        Condition.BROKEN, test, Skill.WILLPOWER, True)
    return RecoverActionExecutionRequest(identifier, state.round_state, actor, injury.conditions,
        pc_broken_has_enemy_in_zone(state, actor), len(turn.action_slots), RecoverMode.REMOVE_CONDITION,
        choice, valour=valour)


@dataclass(frozen=True, slots=True)
class PcValourRecoverProof:
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):
        return self.request.actor_id


def project_valour_broken_recover(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_npc_update
    from towr.domain.pc_melee_result_models import _ready, _party_update, _test_result, pc_after_test
    from towr.rules.recover_resolution import _complete_condition_removal_after_test
    if (type(proof) is not PcValourRecoverProof or type(proof.request) is not RecoverActionExecutionRequest
            or type(proof.result) is not RecoverActionExecutionResult):
        raise TypeError('Valour Recover requires its exact source and execution')
    _ready(state)
    request = build_valour_broken_recover(state)
    if request is None:
        raise ValueError('Valour Recover lost its actual ally or removable Broken condition')
    _same(proof.request, request, 'Valour Recover changed its actual Test or ally source')
    actor = request.actor_id
    roll = proof.result.resolution.test_result
    pc = actor in state.source.pc_activation_order
    if pc:
        from towr.domain.pc_fate_test_models import validate_pc_test_fate
        test, fate = validate_pc_test_fate(state, actor, Skill.WILLPOWER, request.choice.test,
            roll, proof.fate_decline, proof.glorious)
    else:
        if proof.fate_decline is not None or proof.glorious is not None:
            raise ValueError('NPC Valour Recover cannot spend PC Fate')
        test = request.choice.test
        _test_result(test, roll)
    choice = replace(request.choice, test=test)
    canonical = _expected_recover_execution(replace(request, choice=choice),
        _complete_condition_removal_after_test(choice, roll))
    _same(proof.result, canonical, 'Valour Recover changed its completed Test or action')
    injury = pc_actor_injury(state, actor)
    changes = dict(conditions=canonical.resolution.conditions)
    from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect, WoundEffectDuration
    if type(injury) is CharacterInjuryState and canonical.resolution.removed:
        changes['active_wound_effects'] = tuple(effect for effect in injury.active_wound_effects
            if not (type(effect) is WoundConditionEffect and effect.condition is Condition.BROKEN
                and effect.duration is WoundEffectDuration.UNTIL_REMOVED))
    injury = replace(injury, **changes)
    updates = dict(round_state=canonical.round_state)
    from towr.domain.pc_heavy_wound_models import critical_for_action
    if pc:
        injury = pc_after_test(state, actor, critical_for_action(replace(state.participant(actor), injury=injury),
            CombatActionKind.RECOVER))
        updates['party'] = _party_update(state, actor, injury=injury, fate=fate)
    else:
        from towr.domain.pc_npc_champion_models import (
            is_npc_champion, npc_champion_after_test, npc_champion_body, npc_champion_updates,
        )
        if is_npc_champion(state, actor):
            body = replace(npc_champion_body(state, actor), injury=injury)
            injury = npc_champion_after_test(state, actor, critical_for_action(body, CombatActionKind.RECOVER))
            updates.update(npc_champion_updates(state, actor, injury=injury))
        else:
            updates.update(pc_actor_npc_update(state, actor, injury=injury))
    return updates


def _route(state,actor,limit):
    """Shortest safe destination, with the fastest legal current movement prefix."""
    spatial=state.battlefield.spatial
    origin=spatial.placement_for(actor).zone_id
    unsafe={spatial.placement_for(enemy).zone_id for enemy in _enemies(state,actor)}
    from towr.domain.pc_battlefield_manoeuvre_models import _portal_route_preference
    def search(avoid_known):
        pending=deque(((origin,()),));visited={origin}
        while pending:
            current,path=pending.popleft()
            if path and current not in unsafe:
                return path[:limit],current
            for zone in spatial.graph.adjacent_zone_ids(current):
                if zone in visited:continue
                route=(*path,zone)
                # Future phases recheck their own source; this query only
                # prefers an actual current legal prefix over a known ward.
                if not battlefield_path_available(state,actor,route[:limit]):continue
                if avoid_known and _portal_route_preference(state,actor,route[:limit]):continue
                visited.add(zone);pending.append((zone,route))
        return None
    preferred=search(True)
    if preferred is not None:return preferred
    # No legal alternative is known. Preserve the existing actual attempt;
    # neither invent a Recover nor label unknown geometry as permission.
    return search(False)


def _plan(state):
    actor=_actor(state)
    if actor is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    if pc_broken_turn_blocked(state):return None
    conditions=_conditions(state,actor)
    if conditions.has(Condition.DEFENCELESS):return actor,'blocked',PcBrokenBlockReason.DEFENCELESS
    if not pc_broken_must_leave_zone(state,actor):return None
    if conditions.has(Condition.PRONE):return actor,'blocked',PcBrokenBlockReason.PRONE
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    speed=pc_battlefield_actor_speed(state,actor)
    if actor not in state.battlefield.spatial.free_move_used_entity_ids:
        route=_route(state,actor,speed.free_move_zone_limit)
        return (actor,'free',route) if route is not None else (actor,'blocked',PcBrokenBlockReason.NO_LEGAL_ROUTE)
    if speed is MovementSpeed.SLOW:return actor,'blocked',PcBrokenBlockReason.SLOW
    if conditions.has(Condition.BURDENED):return actor,'blocked',PcBrokenBlockReason.BURDENED
    turn=state.round_state.active_turn
    if turn.action_slots:
        slot=turn.action_slots[-1]
        if (slot.closed or slot.declaration.kind is not CombatActionKind.MANOEUVRE
                or slot.declaration.manoeuvre is not ManoeuvreKind.RUN):
            return actor,'blocked',PcBrokenBlockReason.ACTION_UNAVAILABLE
    route=_route(state,actor,1)
    return (actor,'run',route) if route is not None else (actor,'blocked',PcBrokenBlockReason.NO_LEGAL_ROUTE)


def pc_broken_run_selected(state):
    plan=_plan(state)
    return plan is not None and plan[1]=='run'


def build_pc_broken_run(state):
    plan=_plan(state)
    if plan is None or plan[1]!='run':raise ValueError('Broken actor has no required Run phase')
    actor,_,(path,safe)=plan
    turn=state.round_state.active_turn
    if not turn.action_slots:raise ValueError('Broken Run requires its real reserved Manoeuvre slot')
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_terrain_models import terrain_test_required_for_route
    terrain=terrain_test_required_for_route(state,actor,path)
    return RunActionExecutionRequest(pc_melee_action_id(state,actor)+':broken:run',state.round_state,
        state.battlefield.spatial,actor,len(turn.action_slots),pc_battlefield_actor_speed(state,actor),
        _conditions(state,actor),path[0],crosses_difficult_terrain=terrain,terrain_resolution_deferred=terrain,acrobatic=actor_acrobatic_source(state,actor),path_entity_ids=pc_enemy_path_blockers(state,actor,(path[0],)))


def expected_pc_broken_battlefield_step(state):
    plan=_plan(state)
    if plan is None:return None
    actor,kind,detail=plan
    before=state.battlefield
    enemies=_enemies(state,actor)
    if kind=='blocked':
        return PcBrokenBlockedProof(actor,state.round_state,before,enemies,detail)
    path,safe=detail
    if kind=='free':
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.pc_terrain_models import terrain_test_required_for_route
        terrain=terrain_test_required_for_route(state,actor,path)
        request=FreeMovementRequest(pc_melee_action_id(state,actor)+':broken:move',state.round_state,
            before.spatial,actor,pc_battlefield_actor_speed(state,actor),_conditions(state,actor),path,
            crosses_difficult_terrain=terrain,terrain_resolution_deferred=terrain,acrobatic=actor_acrobatic_source(state,actor),path_entity_ids=pc_enemy_path_blockers(state,actor,path))
        result=resolve_free_movement(request)
        after=with_actor_placement(before,actor,request.destination_zone_id)
        from dataclasses import replace
        after=replace(after,spatial=result.state)
        return PcBrokenMoveProof(actor,state.round_state,before,after,enemies,safe,request,result)
    if not state.round_state.active_turn.action_slots:return None
    request=build_pc_broken_run(state)
    result=execute_run_action(request)
    from dataclasses import replace
    after=replace(with_actor_placement(before,actor,request.destination_zone_id),spatial=result.spatial_state)
    return PcBrokenRunProof(actor,state.round_state,before,after,enemies,safe,request,result)


def project_pc_broken_battlefield(state,proof):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types,_party_update
    if type(proof) not in PC_BROKEN_BATTLEFIELD_PROOFS:
        raise TypeError('Broken movement needs its exact typed actual phase')
    expected=expected_pc_broken_battlefield_step(state)
    if expected is None or proof!=expected:
        raise ValueError('Broken movement changed its actor, clock, fastest legal path, safety or actual result')
    validate_pc_melee_source_types(proof,expected)
    if type(proof) is PcBrokenBlockedProof:return {}
    updates=dict(battlefield=proof.state)
    if type(proof) is PcBrokenRunProof:
        updates['round_state']=proof.result.round_state
    if proof.actor_id in state.source.pc_activation_order:
        from towr.domain.pc_heavy_wound_models import critical_for_action
        updates['party']=_party_update(state,proof.actor_id,injury=critical_for_action(
            state.participant(proof.actor_id),CombatActionKind.MANOEUVRE
                if type(proof) is PcBrokenRunProof else None))
    else:
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_body,npc_champion_updates
        if is_npc_champion(state,proof.actor_id):
            from towr.domain.pc_heavy_wound_models import critical_for_action
            body=npc_champion_body(state,proof.actor_id)
            updates.update(npc_champion_updates(state,proof.actor_id,injury=critical_for_action(
                body,CombatActionKind.MANOEUVRE if type(proof) is PcBrokenRunProof else None)))
    return updates
