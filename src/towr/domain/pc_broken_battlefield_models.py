"""PG122 mandatory Broken movement in the actual PC/generated battlefield.

Safety is a Zone containing no living enemy actor. Ground-object markers do
not count as enemies. Reaching safety is not an exit, defeat or recovery from
Broken. Recover uses one's own Willpower or a Close ally's Leadership.
Valour permits one's own Recover in the presence of both ally and enemy.
"""
from __future__ import annotations
from towr.domain.pc_acrobatic_models import actor_acrobatic_source
from towr.domain.pc_movement_block_models import pc_enemy_path_blockers

from collections import deque
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.movement_models import (
    FreeMovementRequest,FreeMovementResult,RunActionExecutionRequest,RunActionExecutionResult,MovementSpeed,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement
from towr.domain.pc_battlefield_movement_models import _conditions,_enemies,battlefield_path_available
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverConditionRemovalChoice, RecoverConditionTarget, RecoverMode, ValourRecoverSource,
)
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatRoundState,CombatActionDeclaration,CombatActionKind,ManoeuvreKind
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


def _actor(state,*,include_apparition=False):
    turn=state.round_state.active_turn
    if turn is None:return None
    actor=turn.actor_id
    from towr.domain.pc_actor_models import pc_actor_side,pc_actor_injury,pc_active_actor_ids
    side=pc_actor_side(state,actor)
    if turn.side is not side:
        raise ValueError('Broken turn differs from the actual actor side')
    if actor not in pc_active_actor_ids(state,side):return None
    if not pc_actor_injury(state,actor).conditions.has(Condition.BROKEN):
        from towr.domain.pc_apparition_models import apparition_fleeing
        if not include_apparition or not apparition_fleeing(state,actor):return None
    if state.battlefield is None and rally_recover_source(state,actor) is None:return None
    return actor


def pc_broken_has_enemy_in_zone(state,actor):
    if state.battlefield is None:
        return bool(_enemies(state,actor))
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
    return (pc_broken_has_enemy_in_zone(state, actor) and valour_recover_source(state, actor) is None
        and rally_recover_source(state,actor) is None)


def rally_recover_source(state,actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_condition_recover_models import _recovery_profile_available
    from towr.domain.pc_formal_buff_models import active_formal_effects
    from towr.domain.pc_magic_source_models import PcSpellId
    effects=active_formal_effects(state,PcSpellId.RALLY,actor)
    if (effects and _recovery_profile_available(state,actor,Skill.WILLPOWER)
            and _broken_removable(state,actor,pc_actor_injury(state,actor))):
        return effects[0]
    return None


def rally_recover_selected(state, actor):
    from towr.domain.pc_golden_voice_models import _available_body
    return (state.round_state.active_turn is not None
        and state.round_state.active_turn.actor_id == actor
        and _available_body(state, actor) and rally_recover_source(state, actor) is not None)


def recover_enemy_zone_source(state, actor, conditions, default_enemy_presence):
    if state.battlefield is None or not conditions.has(Condition.BROKEN):
        return default_enemy_presence, None
    occupied = pc_broken_has_enemy_in_zone(state, actor)
    return occupied, valour_recover_source(state, actor) if occupied else None


def pc_broken_turn_blocked(state):
    actor=_actor(state,include_apparition=True)
    if actor is None:
        turn=state.round_state.active_turn
        scene=state.source.battlefield
        if turn is None or scene is None or not scene.apparitions:return False
        actor=turn.actor_id
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_bilocation_combat import PcBilocationChannelStart, PcBilocationChannelEnd
    for proof in reversed(state.history):
        if (type(proof) is PcBilocationChannelStart and proof.focus.turn_actor_id==actor
                or type(proof) is PcBilocationChannelEnd and proof.focus is not None
                and proof.focus.turn_actor_id==actor):
            break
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


def _broken_removable(state, target, injury):
    from towr.domain.injury_models import CharacterInjuryState, injury_is_defeated
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    if injury_is_defeated(injury) or not injury.conditions.has(Condition.BROKEN):
        return False
    if type(injury) is CharacterInjuryState:
        if has_ongoing_condition(injury, Condition.BROKEN):
            return False
    elif injury.wounds:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        from towr.domain.pc_npc_wound_models import OFFICIAL_DEFINITION_IDS
        if pc_actor_npc_snapshot(state,target).definition.id in OFFICIAL_DEFINITION_IDS:
            return False
    return Condition.BROKEN not in (
        pc_prayer_ongoing_conditions(state,target) | external_magic_conditions(state,target)
        | pc_ailment_conditions(state,target))


def broken_recovery_test(state, actor, identifier):
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_falling_models import prepare_physical_test
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    from towr.domain.pc_summon_registry_models import pc_summon
    test = (prepare_physical_test(state, actor, identifier, Skill.WILLPOWER)
        if pc_companion(state, actor) is not None or pc_summon(state, actor) is not None
        else actor_willpower_test(state, actor, identifier))
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,longbeard_recovery_test(state, actor, test))


def recovered_broken_injury(injury):
    from towr.domain.injury_models import CharacterInjuryState, WoundConditionEffect, WoundEffectDuration
    conditions = injury.conditions.without_condition(Condition.BROKEN)
    if type(injury) is not CharacterInjuryState:
        return replace(injury, conditions=conditions)
    effects = tuple(effect for effect in injury.active_wound_effects
        if not (type(effect) is WoundConditionEffect and effect.condition is Condition.BROKEN
            and effect.duration is WoundEffectDuration.UNTIL_REMOVED))
    return replace(injury, conditions=conditions, active_wound_effects=effects)


def selected_self_broken_recover(state):
    from towr.domain.pc_condition_recover_models import _recovery_profile_available
    if not pc_broken_standard_recover_selected(state):
        return False
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_golden_voice_models import _available_body
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_companion(state,actor) is not None or pc_summon(state,actor) is not None:
        return rally_recover_selected(state, actor)
    return (_available_body(state,actor) and _recovery_profile_available(state,actor,Skill.WILLPOWER)
        and _broken_removable(state,actor,pc_actor_injury(state,actor)))


def selected_broken_rally(state):
    """Pick a Close ally in activation order for an alternative Recover."""
    from towr.domain.pc_condition_recover_models import _recovery_profile_available
    turn = state.round_state.active_turn
    if (turn is None or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None
            or turn.action_slots and (turn.action_slots[-1].closed
                or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER)):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_golden_voice_models import _available_body, _voice_owner
    from towr.domain.pc_hold_line_models import _heard
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_battlefield_models import battlefield_range
    actor = turn.actor_id
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:
        return None
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_companion(state,actor) is not None or pc_summon(state,actor) is not None:
        return None
    if (not _recovery_profile_available(state,actor,Skill.LEADERSHIP) or not _available_body(state,actor)
            or pc_actor_injury(state,actor).conditions.has(Condition.BROKEN)
                and not pc_broken_standard_recover_selected(state)):
        return None
    voice = _voice_owner(state,actor)
    if voice is not None and not voice.voice_available_confirmed:
        return None
    roster = {row.entity_id for row in state.round_state.participants} - set(state.round_state.excluded_turn_entity_ids)
    for ally in pc_active_actor_ids(state,turn.side):
        if ally == actor or ally not in roster:
            continue
        if state.battlefield is not None and battlefield_range(state.battlefield,actor,ally) is not RangedWeaponRange.CLOSE:
            continue
        if _broken_removable(state,ally,pc_actor_injury(state,ally)) and _heard(state,actor,ally):
            return ally
    return None


def build_broken_recover(state):
    from towr.domain.pc_condition_recover_models import _reserved_condition_recover
    turn = _reserved_condition_recover(state)
    if turn is None:
        return None
    actor = turn.actor_id
    self_recover = selected_self_broken_recover(state)
    target = actor if self_recover else selected_broken_rally(state)
    if target is None:
        return None
    from towr.domain.pc_action_help_models import apply_condition_recover_help
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.pc_extinguish_models import _enemy_in_zone
    actor_conditions = pc_actor_injury(state,actor).conditions
    target_conditions = actor_conditions if self_recover else pc_actor_injury(state,target).conditions
    occupied, valour = recover_enemy_zone_source(state,actor,actor_conditions,_enemy_in_zone(state,actor))
    rally=rally_recover_source(state,actor) if self_recover and occupied and valour is None else None
    from towr.domain.pc_bilocation_combat import current_bilocation_target, surviving_bilocation_target
    body = (current_bilocation_target(state,actor) or surviving_bilocation_target(state,actor)) if rally is not None and rally.target_id != actor else None
    identifier = pc_melee_action_id(state,actor) + ':broken-recover'
    if self_recover:
        skill = Skill.WILLPOWER
        test = broken_recovery_test(state, actor, identifier+':willpower')
    else:
        from towr.domain.pc_scrutiny_models import _social_test
        skill = Skill.LEADERSHIP
        test = longbeard_recovery_test(state,actor,
            _social_test(state,actor,f'{identifier}:leadership:{target}',skill,target,sight_required=False))
    test = apply_condition_recover_help(state,actor,Condition.BROKEN,skill,test)
    choice = RecoverConditionRemovalChoice(RecoverConditionTarget(target,target_conditions,None if self_recover else True),
        Condition.BROKEN,test,skill,True)
    return RecoverActionExecutionRequest(identifier,state.round_state,actor,actor_conditions,
        occupied,len(turn.action_slots),RecoverMode.REMOVE_CONDITION,choice,valour=valour,rally=rally,rally_body=body)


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
    if state.battlefield is None:return None
    actor=_actor(state,include_apparition=True)
    if actor is None or state.pending or state.pending_wound is not None or state.magic_pending is not None:return None
    from towr.domain.pc_pit_of_despair_models import pit_burial
    if pit_burial(state,actor) is not None:return None
    if pc_broken_turn_blocked(state):return None
    conditions=_conditions(state,actor)
    if conditions.has(Condition.DEFENCELESS):return actor,'blocked',PcBrokenBlockReason.DEFENCELESS
    from towr.domain.pc_apparition_models import apparition_fleeing
    must_leave = (pc_broken_has_enemy_in_zone(state,actor) if apparition_fleeing(state,actor)
        else pc_broken_must_leave_zone(state,actor))
    if not must_leave:return None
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
