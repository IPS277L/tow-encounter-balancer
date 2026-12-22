"""Source-bound incidental movement in the explicit open encounter battlefield."""
from __future__ import annotations
from towr.domain.pc_acrobatic_models import actor_acrobatic_source
from towr.domain.pc_movement_block_models import pc_enemy_path_blockers, pc_physical_path_blockers

from collections import deque
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.injury_models import ProfileInjuryState, WoundRestriction
from towr.domain.magic_models import WizardMagicState
from towr.domain.movement_models import FreeMovementRequest, FreeMovementResult, MovementSpeed
from towr.domain.pc_battlefield_models import (
    PcBattlefieldState, battlefield_range, build_pc_initial_battlefield, with_actor_placement,
    battlefield_is_midair,
)
from towr.domain.ranged_weapon_profiles import (
    RangedWeaponId, RangedWeaponRange, RangedWeaponHands, ranged_weapon_combat_profile,
)
from towr.domain.recover_models import (
    RecoverActionExecutionRequest, RecoverActionExecutionResult,
    RecoverConditionTarget, RecoverMode, RecoverStandardChoice,
)
from towr.domain.reload_models import ranged_weapon_is_loaded
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind, CombatRoundAdvanceResult, CombatRoundState
from towr.rules.free_movement_resolution import resolve_free_movement
from towr.rules.spatial_resolution import start_next_spatial_round

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _rank(value):
    return tuple(RangedWeaponRange).index(value)


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('battlefield transition needs exact nonempty identifiers')


def _conditions(state, actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    return pc_actor_injury(state, actor).conditions


def _enemies(state, actor):
    from towr.domain.pc_actor_models import pc_opponent_ids
    from towr.domain.pc_gullet_models import gullet_target_allowed
    opponents = tuple(target for target in pc_opponent_ids(state, actor)
        if gullet_target_allowed(state,actor,target))
    if getattr(state,'reinforcements',()):
        from towr.domain.pc_raise_dead_models import skeleton_order_targets
        opponents = skeleton_order_targets(state, actor, opponents)
    from towr.domain.pc_mounted_monster_target_models import declared_mounted_monster_rider
    declared=declared_mounted_monster_rider(state,actor)
    if actor in state.source.pc_activation_order:
        priority = state.source.participant(actor).target_priority
        if declared in opponents:priority=(declared,*tuple(target for target in priority if target!=declared))
        return tuple(target for target in priority if target in opponents) + tuple(
            target for target in opponents if target not in priority)
    if actor in state.source.npc_activation_order:
        priority = state.source.enemy_target_priority
        if declared in opponents:priority=(declared,*tuple(target for target in priority if target!=declared))
        return tuple(target for target in priority if target in opponents) + tuple(
            target for target in opponents if target not in priority)
    return opponents


def _has_close_enemy(state, actor):
    if state.battlefield is None:
        from towr.domain.pc_short_opening_models import pc_has_close_enemy
        return pc_has_close_enemy(state,actor)
    from towr.domain.pc_actor_models import pc_opponent_ids
    return any(battlefield_range(state.battlefield, actor, target) is RangedWeaponRange.CLOSE
        for target in pc_opponent_ids(state, actor))


def aerialmovement_permission(state, actor: str, path: tuple[str, ...], *, battlefield=None, monstrous_retreat=False) -> bool:
    """Validate an entire actual move, not just its destination or turn start.

    ``battlefield`` supplies the current route origin for a Run extension. The
    original owner's battlefield still supplies that Run's beginning: crossing
    one ground Zone does not launder a forbidden takeoff in its second phase.
    A separately paid Run after an earlier free move has its own actual source.
    """
    _identifier(actor)
    from towr.domain.pc_actor_models import pc_actor_side
    pc_actor_side(state, actor)
    if type(path) is not tuple or any(type(zone) is not str or not zone.strip() for zone in path):
        raise TypeError('aerial movement requires an exact ordered Zone path')
    original = state.battlefield
    current = original if battlefield is None else battlefield
    if type(current) is not PcBattlefieldState or type(original) is not PcBattlefieldState:
        return False
    if current.air_to_ground != original.air_to_ground or current.spatial.graph != original.spatial.graph:
        raise ValueError('aerial route cannot replace the actual airspace geometry')
    origin = current.spatial.placement_for(actor).zone_id
    previous = origin
    for zone in path:
        if not current.spatial.graph.contains(zone):
            raise ValueError('aerial route names a Zone outside the actual battlefield')
        if not current.spatial.graph.are_adjacent(previous, zone):
            return False
        previous = zone
    needs_flight = battlefield_is_midair(current, origin, zone=True) or any(
        battlefield_is_midair(current, zone, zone=True) for zone in path)
    if not needs_flight:
        return True
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state, actor) is not None:
        return False
    from towr.domain.pc_mount_models import actor_can_fly
    if not actor_can_fly(state, actor):
        return False
    from towr.domain.pc_monstrosity_models import effective_actor_monstrosity
    from towr.domain.monstrosity_models import MonstrosityReactionKind
    monster = effective_actor_monstrosity(state,actor)
    monster_flight = monster is not None and monster.reaction is MonstrosityReactionKind.FLIGHT
    if monstrous_retreat and not monster_flight:
        raise ValueError('Monstrous Flight retreat requires its actual creature source')
    if any(battlefield_is_midair(current, zone, zone=True) for zone in path) and not monstrous_retreat:
        from towr.domain.pc_carpet_models import rides_flying_carpet
        if ((monster is not None or rides_flying_carpet(state,actor) or actor_acrobatic_source(state,actor) is None) and any(not battlefield_is_midair(original, target)
                and battlefield_range(original, actor, target) is RangedWeaponRange.CLOSE
                for target in _enemies(state, actor))):
            return False
    return True


def movement_keeps_briarroot_close(state, actor, after):
    from towr.domain.pc_gauntlet_models import gauntlet_movement_keeps_close
    if not gauntlet_movement_keeps_close(state,actor,after):
        return False
    if not getattr(state, 'briarroot_bindings', ()):
        return True
    from towr.domain.pc_briarroot_models import briarroot_movement_keeps_close
    return briarroot_movement_keeps_close(state, actor, after)


def battlefield_path_available(state, actor, path, *, battlefield=None, close_to_ids=(), monstrous_retreat=False):
    """Actual route/body permission; does not spend movement or fake owner state."""
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.pc_gullet_models import gullet_containment
    if pit_burial(state,actor) is not None or gullet_containment(state,actor) is not None:
        return False
    from towr.domain.pc_npc_champion_models import is_npc_champion
    if actor in state.source.pc_activation_order or is_npc_champion(state,actor):
        from towr.domain.pc_terminal_body_models import terminal_body_allows_movement
        from towr.domain.pc_actor_models import pc_actor_character_body
        if not terminal_body_allows_movement(pc_actor_character_body(state,actor)):
            return False
    else:
        from towr.domain.pc_miracle_life_models import returned_profile_function
        function=returned_profile_function(state,actor)
        if function is not None and (not function.conscious or not function.voluntary_movement_allowed):
            return False
    current = state.battlefield if battlefield is None else battlefield
    from towr.domain.pc_spatial_illusion_models import column_path_allowed
    if not column_path_allowed(state,actor,path,current,close_to_ids):
        return False
    from towr.domain.short_size_models import short_size_path_allowed
    if not short_size_path_allowed(state, actor, path, current):
        return False
    from towr.domain.pc_water_movement_models import water_path_permitted
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    water_view=state if battlefield is None else MorrPhysicalView(state,{'battlefield':current})
    if not water_path_permitted(water_view,actor,path):
        return False
    if not aerialmovement_permission(state, actor, path, battlefield=current, monstrous_retreat=monstrous_retreat):
        return False
    if pc_physical_path_blockers(state, actor, path, battlefield=current):
        return False
    if pc_enemy_path_blockers(state,actor,path,battlefield=current) and actor_acrobatic_source(state,actor) is None:
        return False
    destination = path[-1] if path else current.spatial.placement_for(actor).zone_id
    after = with_actor_placement(current, actor, destination, close_to_ids=close_to_ids)
    return movement_keeps_briarroot_close(state, actor, after)


def _ranged_flight_preference(state, actor):
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state, actor) is not None:
        return False
    if not state.battlefield.air_to_ground:
        return False
    from towr.domain.pc_mount_models import mounted_can_fly
    if not mounted_can_fly(state, actor):
        return False
    from towr.domain.pc_mount_attack_models import pc_mount_primary_needed
    if pc_mount_primary_needed(state, actor):
        return False
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import pc_attack_skill
        return pc_attack_skill(state, actor) is Skill.SHOOTING
    from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile
    return pc_selected_npc_attack_profile(state, actor).skill is Skill.SHOOTING


def pc_battlefield_allows_outnumbering(state: PcMeleeState, actor: str, *,target_id:str|None=None) -> bool:
    """Compare able participants in the actor's actual Zone, or the legacy arena."""
    from towr.domain.pc_actor_models import pc_combatant_actor_ids, pc_actor_side, pc_actor_injury, pc_companion
    from towr.domain.turn_models import CombatSide
    if target_id is not None and state.faith_actors:
        from towr.domain.pc_faith_models import actor_faith
        from towr.domain.pc_actor_models import pc_actor_inventory
        from towr.domain.pc_hand_use_models import pc_actor_usable_hands
        from towr.domain.faith_favour_models import myrmidia_prevents_outnumbering
        owner=actor_faith(state,target_id)
        if owner is not None and myrmidia_prevents_outnumbering(owner.observance,target_id,
                pc_actor_inventory(state,target_id),pc_actor_usable_hands(state,target_id)):
            return False
    from towr.domain.pc_swarm_models import actor_swarm_spreads
    if actor_swarm_spreads(state,actor):
        return True
    def same_zone(actor_id):
        return (state.battlefield is None or state.battlefield.spatial.placement_for(actor_id).zone_id
            == state.battlefield.spatial.placement_for(actor).zone_id)
    counts = {side: 0 for side in CombatSide}
    for candidate in pc_combatant_actor_ids(state):
        companion = pc_companion(state,candidate)
        if (companion is not None and companion.snapshot.definition.monstrosity is None
                and not state.source.battlefield.dismounted_mounts_are_combatants):
            continue
        if not pc_actor_injury(state, candidate).conditions.has(Condition.DEFENCELESS) and same_zone(candidate):
            from towr.domain.pc_familiar_models import pc_familiar
            from towr.domain.familiar_models import familiar_outnumbering_weight
            familiar=pc_familiar(state,candidate)
            weight=1 if familiar is None else familiar_outnumbering_weight(familiar.access,familiar.facts)
            counts[pc_actor_side(state, candidate)] += weight
    from towr.domain.pc_bilocation_combat import parked_bilocation_bodies
    for owner, body, conditions in parked_bilocation_bodies(state):
        if not conditions.has(Condition.DEFENCELESS) and same_zone(body):
            counts[pc_actor_side(state, owner)] += 1
    side = pc_actor_side(state, actor)
    return counts[side] > counts[CombatSide.OPPOSITION if side is CombatSide.PLAYERS_AND_ALLIES
        else CombatSide.PLAYERS_AND_ALLIES]


def _ranges(state, actor, weapon=None):
    """Return preferred min/max, legal max and whether Close shooting is allowed."""
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state, actor) is not None:
        if weapon is not None:
            raise ValueError('a summoned creature cannot substitute an equipped weapon')
        return (RangedWeaponRange.CLOSE,)*3 + (True,)
    from towr.domain.pc_mount_attack_models import pc_mount_primary_needed
    if weapon is None and pc_mount_primary_needed(state, actor):
        return (RangedWeaponRange.CLOSE,)*3 + (True,)
    from towr.domain.pc_melee_models import PC_RANGED_WEAPONS, PC_THROWING_WEAPONS, PcMeleeWeapon
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_backup_weapon_models import pc_active_weapon
        selected = pc_active_weapon(state, actor) if weapon is None else weapon
        if weapon is None:
            from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
            use=pc_attack_weapon_use(state,actor)
            if use is not None:selected=use.kind
        if selected in PC_THROWING_WEAPONS:
            from towr.domain.pc_potion_models import pc_effective_definition
            from towr.domain.weapon_range_models import weapon_optimum_range
            minimum,maximum=weapon_optimum_range(selected,strength=pc_effective_definition(state,actor).strength)
            return minimum,maximum,maximum,True
        if selected not in PC_RANGED_WEAPONS:
            from towr.domain.weapon_catalog import weapon_profile
            maximum = weapon_profile(selected).maximum_range
            return RangedWeaponRange.CLOSE, maximum, maximum, True
        profile = ranged_weapon_combat_profile(RangedWeaponId(selected.value))
    else:
        from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile
        selected = pc_selected_npc_attack_profile(state, actor)
        if selected.skill is not Skill.SHOOTING:
            return selected.range_min, selected.range_max, selected.range_max, True
        from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
        profile = ranged_weapon_combat_profile(pc_npc_ranged_weapon(state,actor).weapon_id)
    maximum = profile.maximum_range or state.source.battlefield.two_handed_max_range
    if profile.hands is RangedWeaponHands.TWO_HANDED:
        maximum=min(maximum,state.source.battlefield.two_handed_max_range,key=_rank)
    preferred_max = min(profile.optimum_range_max, maximum, key=_rank)
    preferred_min = min(profile.optimum_range_min, preferred_max, key=_rank)
    return preferred_min, preferred_max, maximum, profile.optimum_range_min is RangedWeaponRange.CLOSE


def pc_battlefield_attack_available(state: PcMeleeState, actor: str, target: str,
        *, weapon=None) -> bool:
    """Range eligibility only; actual tests/hands/charge still belong to their owners."""
    from towr.domain.pc_gullet_models import gullet_target_allowed
    if not gullet_target_allowed(state,actor,target):return False
    from towr.domain.pc_actor_models import pc_spatial_actor_id, pc_attack_target_ids
    spatial_target = pc_spatial_actor_id(state,target)
    if spatial_target != target and target not in pc_attack_target_ids(state,actor):
        return False
    from towr.domain.pc_pit_of_despair_models import pit_burial
    burial = pit_burial(state,actor)
    if burial is not None and not burial.monstrosity:
        return False
    from towr.domain.weapon_catalog import WeaponKind,weapon_profile
    from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile
    if weapon is not None:
        selected_kind=WeaponKind(weapon.value)
        actual_skill=weapon_profile(selected_kind).skill
    elif actor in state.source.pc_activation_order:
        from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
        use=pc_attack_weapon_use(state,actor)
        selected_kind=None if use is None else use.kind
        actual_skill=pc_attack_skill(state,actor)
    else:
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        inventory=pc_actor_npc_snapshot(state,actor).state.weapon_inventory
        selected_kind=None if inventory is None or inventory.active is None else inventory.active.kind
        selected_profile=pc_selected_npc_attack_profile(state,actor)
        from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
        if not monster_attack_enabled(state,actor,selected_profile):
            return False
        from towr.domain.pc_monstrosity_attack_models import natural_attack_source,natural_target_available
        if natural_attack_source(state,actor,selected_profile) is not None:
            return natural_target_available(state,actor,target,selected_profile)
        actual_skill=selected_profile.skill
    if actual_skill in (Skill.SHOOTING,Skill.THROWING):
        from towr.domain.pc_vehicle_models import vehicle_passenger_blocks_ranged
        if vehicle_passenger_blocks_ranged(state,actor,target):return False
    if actual_skill is Skill.SHOOTING and selected_kind is WeaponKind.DRAGON_BOW:
        from towr.domain.pc_scene_feature_models import scene_attack_visibility
        from towr.domain.pc_glamourweave_models import committed_glamour_target
        if not scene_attack_visibility(state,actor,target,actual_skill).visible and not committed_glamour_target(state,actor,target):return False
    if state.battlefield is not None and state.source.battlefield.crystal_columns:
        from towr.domain.pc_scene_feature_models import scene_attack_visibility
        if scene_attack_visibility(state,actor,target,actual_skill).column_blocks_attack:
            return False
    if state.source.battlefield is None:
        from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile
        skill=(pc_attack_skill(state,actor) if actor in state.source.pc_activation_order
            else pc_selected_npc_attack_profile(state,actor).skill)
        if skill is Skill.THROWING:
            from towr.domain.weapon_range_models import weapon_optimum_range
            if actor in state.source.pc_activation_order:
                from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
                from towr.domain.pc_potion_models import pc_effective_definition
                use=pc_attack_weapon_use(state,actor,target)
                if use is None:return False
                minimum,_=weapon_optimum_range(use.kind,strength=pc_effective_definition(state,actor).strength)
            else:
                minimum=pc_selected_npc_attack_profile(state,actor).range_min
            if minimum is not RangedWeaponRange.CLOSE:return False
        # A carried bow is a legal source item in a stationary melee scene.
        # Its presence does not make a two-handed shot legal beside an enemy.
        if actor in state.source.pc_activation_order:
            from towr.domain.pc_backup_weapon_models import pc_active_weapon
            from towr.domain.pc_melee_models import PC_RANGED_WEAPONS
            from towr.domain.pc_weapon_models import pc_weapon_allows_close_shooting
            selected=pc_active_weapon(state,actor) if weapon is None else weapon
            if (selected in PC_RANGED_WEAPONS and not pc_weapon_allows_close_shooting(selected)
                    and _has_close_enemy(state,actor)):
                return False
        elif actor in state.source.npc_activation_order:
            from towr.domain.pc_melee_result_models import pc_selected_npc_attack_profile
            selected=pc_selected_npc_attack_profile(state,actor)
            if (selected.skill is Skill.SHOOTING and selected.range_min is not RangedWeaponRange.CLOSE
                    and _has_close_enemy(state,actor)):
                return False
        return True
    if state.battlefield is None:
        raise ValueError('configured battlefield must retain its actual spatial state')
    if spatial_target not in _enemies(state, actor):
        from towr.domain.pc_beast_command_models import pc_beast_command
        from towr.domain.faith_beast_goal_models import BeastGoalKind
        command=pc_beast_command(state,actor)
        if command is None or command.goal.kind is not BeastGoalKind.ATTACK or command.goal.target_id!=target:
            return False
    minimum, _, maximum, allows_close = _ranges(state, actor, weapon)
    actual = battlefield_range(state.battlefield, pc_spatial_actor_id(state,actor), spatial_target)
    from towr.domain.pc_melee_result_models import pc_attack_skill,pc_selected_npc_attack_profile
    skill=(pc_attack_skill(state,actor) if actor in state.source.pc_activation_order
        else pc_selected_npc_attack_profile(state,actor).skill)
    if skill is Skill.THROWING and _rank(actual)<_rank(minimum):
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        charge=current_pc_charge(state,actor)
        return charge is not None and charge.target_id==spatial_target
    return (_rank(actual) <= _rank(maximum)
        and (allows_close or not _has_close_enemy(state, actor)))


def _zone_distance(graph, first, second):
    if first == second:
        return 0
    seen = {first}
    queue = deque(((first, 0),))
    while queue:
        current, count = queue.popleft()
        for adjacent in graph.adjacent_zone_ids(current):
            if adjacent in seen:
                continue
            if adjacent == second:
                return count+1
            seen.add(adjacent)
            queue.append((adjacent, count+1))
    raise ValueError('battlefield route requires connected Zones')


@dataclass(frozen=True, slots=True)
class PcBattlefieldMoveProof:
    actor_id: str
    action_id: str
    target_id: str
    source_round: CombatRoundState
    previous: PcBattlefieldState
    actor_conditions: ConditionState
    speed: MovementSpeed
    close_to_ids: tuple[str, ...]
    movement_request: FreeMovementRequest | None
    movement_result: FreeMovementResult | None
    state: PcBattlefieldState

    def __post_init__(self):
        for value in (self.actor_id, self.action_id, self.target_id):
            _identifier(value)
        if (type(self.source_round) is not CombatRoundState or type(self.previous) is not PcBattlefieldState
                or type(self.state) is not PcBattlefieldState or type(self.actor_conditions) is not ConditionState
                or type(self.speed) is not MovementSpeed):
            raise TypeError('movement proof requires exact round, battlefield, Conditions and Speed')
        replace(self.source_round); replace(self.previous); replace(self.state)
        turn = self.source_round.active_turn
        if (turn is None or turn.actor_id != self.actor_id or turn.action_slots
                or self.source_round.round_number != self.previous.spatial.round_number):
            raise ValueError('movement belongs to its active unreserved turn and spatial round')
        if type(self.close_to_ids) is not tuple or self.close_to_ids not in ((), (self.target_id,)):
            raise ValueError('movement declares only its one chosen Close target')
        if self.actor_conditions.has(Condition.DEFENCELESS):
            raise ValueError('Defenceless forbids movement')
        if self.movement_request is None:
            if self.movement_result is not None:
                raise ValueError('within-Zone approach is distinct from a K1 Zone move')
            distance=battlefield_range(self.previous,self.actor_id,self.target_id)
            if not ((distance is RangedWeaponRange.SHORT and self.close_to_ids==(self.target_id,))
                    or (distance is RangedWeaponRange.CLOSE and not self.close_to_ids)):
                raise ValueError('within-Zone reposition must bind actual Short/Close separation')
            spatial = self.previous.spatial
            destination = spatial.placement_for(self.actor_id).zone_id
        else:
            if type(self.movement_request) is not FreeMovementRequest or type(self.movement_result) is not FreeMovementResult:
                raise TypeError('cross-Zone movement requires its complete K1 source and result')
            request = self.movement_request
            replace(request)
            if (request.id != self.action_id or request.actor_id != self.actor_id
                    or request.round_state != self.source_round or request.state != self.previous.spatial
                    or request.actor_conditions != self.actor_conditions or request.speed is not self.speed
                    or self.movement_result != resolve_free_movement(request)):
                raise ValueError('movement changed its actual K1 source, route, Conditions or result')
            spatial = self.movement_result.state
            destination = request.destination_zone_id
        expected = replace(with_actor_placement(self.previous,
            self.actor_id, destination, close_to_ids=self.close_to_ids), spatial=spatial)
        if self.state != expected:
            raise ValueError('movement changed another placement, Close link or usage')


def expected_pc_action_positioning(state: PcMeleeState) -> PcBattlefieldMoveProof | None:
    from towr.domain.pc_pit_of_despair_models import pit_restricts_preparation
    turn = state.round_state.active_turn
    if turn is not None:
        from towr.domain.pc_vehicle_models import vehicle_blocks_ordinary_move,vehicle_turn_declaration
        if vehicle_blocks_ordinary_move(state,turn.actor_id) or vehicle_turn_declaration(state) is not None:return None
    if turn is not None and pit_restricts_preparation(state, turn.actor_id):
        return None
    from towr.domain.pc_bilocation_combat import active_bilocation_channel, expected_channel_movement
    if active_bilocation_channel(state) is not None:
        return expected_channel_movement(state)
    from towr.domain.pc_fascinating_rift_models import active_fascinating_rift, expected_rift_free_move
    active_turn = state.round_state.active_turn
    if active_turn is not None and (rift := active_fascinating_rift(state, active_turn.actor_id)) is not None:
        return expected_rift_free_move(state, rift)
    from towr.domain.pc_apparition_models import apparition_fleeing, selected_apparition_help
    turn = state.round_state.active_turn
    if turn is not None and (apparition_fleeing(state,turn.actor_id) or selected_apparition_help(state) is not None):
        return None
    from towr.domain.pc_screaming_skull_models import selected_skull_strike
    from towr.domain.pc_vitae_models import selected_vitae
    from towr.domain.pc_spectral_steed_models import spectral_mount_available
    if (selected_vitae(state) is not None or selected_skull_strike(state) is not None
            or spectral_mount_available(state) is not None):
        return None
    from towr.domain.pc_spatial_illusion_models import selected_beast_action
    if selected_beast_action(state,paid=True) is not None:
        return None
    from towr.domain.pc_broken_battlefield_models import selected_broken_rally
    if selected_broken_rally(state) is not None:
        return None
    from towr.domain.pc_chariot_models import selected_pc_chariot_crossing
    if selected_pc_chariot_crossing(state) is not None:
        return None
    from towr.domain.pc_short_size_hiding import selected_short_size_hiding
    if selected_short_size_hiding(state) is not None:
        return None
    from towr.domain.pc_silver_horn_models import selected_silver_horn_use
    if selected_silver_horn_use(state) is not None:
        return None
    from towr.domain.pc_crystal_ball_models import selected_crystal_ball_study
    if selected_crystal_ball_study(state) is not None:
        return None
    from towr.domain.pc_whistleblower_models import selected_whistleblower_call
    if selected_whistleblower_call(state) is not None:return None
    from towr.domain.pc_innate_priest_models import selected_innate_beacon
    if selected_innate_beacon(state) is not None:return None
    from towr.domain.pc_taal_priest_models import selected_innate_tanglefoot
    if selected_innate_tanglefoot(state) is not None:return None
    from towr.domain.pc_swarm_environment_models import selected_swarm_environment_test
    if selected_swarm_environment_test(state) is not None:return None
    from towr.domain.pc_cooler_heads_models import selected_cooler_heads
    if selected_cooler_heads(state) is not None:return None
    from towr.domain.pc_persuade_models import selected_persuade
    if selected_persuade(state) is not None:return None
    from towr.domain.pc_distraction_models import selected_pc_distract, selected_distract_recovery
    if selected_pc_distract(state) is not None or selected_distract_recovery(state) is not None:
        return None
    from towr.domain.pc_beast_command_models import pc_beast_command
    if (state.round_state.active_turn is not None
            and pc_beast_command(state,state.round_state.active_turn.actor_id) is not None):return None
    from towr.domain.pc_summon_registry_models import pc_summon
    turn = state.round_state.active_turn
    if turn is not None and pc_summon(state, turn.actor_id) is not None:
        return expected_pc_battlefield_move(state)
    from towr.domain.pc_oath_models import lady_prayer_selected
    if lady_prayer_selected(state):
        return None
    """Shared execution gate after equipment/approach work, before the action.

    A possible Shield pickup is not necessarily the selected action: a mount
    Attack can take priority. Keep physical movement queries independent of
    this action ordering so tactical forecasts do not recurse through it.
    """
    from towr.domain.pc_musician_tactics import committed_musician_intent
    if committed_musician_intent(state) is not None:
        return None
    from towr.domain.pc_melee_result_models import (
        pc_melee_briarroot_recovery, pc_melee_selected_action,
    )
    from towr.domain.pc_npc_shield_models import build_npc_shield_pickup
    if pc_melee_briarroot_recovery(state) is not None:
        return None
    if (build_npc_shield_pickup(state) is not None
            and pc_melee_selected_action(state) is CombatActionKind.RECOVER):
        return None
    from towr.domain.pc_condition_recover_models import selected_transient_recover
    if (selected_transient_recover(state) is not None
            and pc_melee_selected_action(state) is CombatActionKind.RECOVER):
        return None
    return expected_pc_battlefield_move(state)


def expected_pc_battlefield_move(state: PcMeleeState) -> PcBattlefieldMoveProof | None:
    """One deterministic incidental positioning choice; no tactical/RNG recursion."""
    if (state.source.battlefield is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None):
        return None
    turn = state.round_state.active_turn
    if turn is None or turn.action_slots:
        return None
    from towr.domain.npc_spellcasting_models import intrinsic_spell_position_selected
    if intrinsic_spell_position_selected(state,turn.actor_id):
        return None
    from towr.domain.pc_portal_prayer_models import pc_portal_failed_voluntary_intent
    if pc_portal_failed_voluntary_intent(state,turn.actor_id) is not None:
        return None
    from towr.domain.pc_actor_models import pc_combatant_actor_ids
    from towr.domain.turn_models import CombatSide
    if not all(pc_combatant_actor_ids(state,side) for side in CombatSide):return None
    if turn.actor_id not in pc_combatant_actor_ids(state):return None
    from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre
    from towr.domain.turn_models import ManoeuvreKind
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    channel = active_bilocation_channel(state)
    proposal = proposed_pc_battlefield_manoeuvre(state) if channel is None else None
    if proposal is not None and proposal.kind in (ManoeuvreKind.CHARGE,ManoeuvreKind.MOVE_CAREFULLY):
        return None
    actor = turn.actor_id
    from towr.domain.pc_summoned_attack_models import pc_wolf_current_body,pc_wolf_turn_eligible
    summoned = pc_wolf_current_body(state, actor)
    if summoned is not None and not pc_wolf_turn_eligible(state, actor):
        raise ValueError('a summoned creature cannot move during an unadmitted early turn')
    from towr.domain.pc_mount_attack_models import pc_mount_primary_needed
    mount_attack = False if summoned is not None else pc_mount_primary_needed(state, actor)
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
        if not mount_attack and pc_attack_weapon_use(state,actor) is None:
            return None  # A missing/unusable held weapon cannot supply a ranged shot.
    from towr.domain.pc_weighted_net_models import weighted_net_has_usable_attack
    from towr.domain.pc_actor_models import pc_companion
    companion = pc_companion(state,actor)
    if summoned is None and companion is None and not mount_attack and not weighted_net_has_usable_attack(state,actor):
        return None
    conditions = _conditions(state, actor)
    if any(conditions.has(condition) for condition in (Condition.DEFENCELESS, Condition.PRONE, Condition.BROKEN)):
        return None  # This approach policy recovers/follows mandatory work first.
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action_id = pc_melee_action_id(state, actor)+':battlefield:move'
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    if any((type(proof) is PcBattlefieldMoveProof and proof.action_id == action_id)
            or (type(proof) is PcPortalMovementProof and type(proof.request.intent) is PcBattlefieldMoveProof
                and proof.request.intent.action_id == action_id) for proof in state.history):
        return None  # One positioning decision, not a fabricated K1 movement spend.
    close_enemy=_has_close_enemy(state,actor)
    targets = _enemies(state, actor)
    if not targets:
        return None
    low, high, _, allows_close = _ranges(state, actor)
    seek_air = _ranged_flight_preference(state, actor) and not battlefield_is_midair(state.battlefield, actor)
    retreat=close_enemy and not allows_close
    if close_enemy and not retreat and not (seek_air and actor_acrobatic_source(state,actor) is not None):
        return None
    if not retreat and not seek_air and any(_rank(low) <= _rank(battlefield_range(state.battlefield, actor, target)) <= _rank(high)
            for target in targets):
        return None
    from towr.domain.pc_raise_dead_models import current_skeleton_order
    order=current_skeleton_order(state,actor)
    if retreat and order is not None and order.target_id is None:
        return None
    if retreat and order is not None:
        from towr.domain.pc_actor_models import pc_opponent_ids
        target=next(target for target in (*targets,*pc_opponent_ids(state,actor))
            if battlefield_range(state.battlefield,actor,target) is RangedWeaponRange.CLOSE)
    elif retreat:
        target=next(target for target in targets
            if battlefield_range(state.battlefield,actor,target) is RangedWeaponRange.CLOSE)
    else:
        target=targets[0]
    previous = state.battlefield
    spatial = previous.spatial
    origin = spatial.placement_for(actor).zone_id
    target_zone = spatial.placement_for(target).zone_id
    from towr.domain.pc_portal_prayer_models import pc_portal_positioning_path_known, pc_portal_touches_route
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    bilocated = current_bilocation_target(state,actor) is not None
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    speed=pc_battlefield_actor_speed(state,actor)
    if retreat and high is RangedWeaponRange.SHORT:
        if (bilocated and pc_portal_touches_route(state,actor)
                or not battlefield_path_available(state, actor, ())):
            return None
        return PcBattlefieldMoveProof(actor,action_id,target,state.round_state,
            previous,conditions,speed,(),None,None,with_actor_placement(previous,actor,origin))
    if origin == target_zone and high is RangedWeaponRange.CLOSE:
        if (bilocated and pc_portal_touches_route(state,actor)
                and (actor in spatial.free_move_used_entity_ids
                    or not pc_portal_positioning_path_known(state,actor,(),(target,)))
                or not battlefield_path_available(state, actor, (), close_to_ids=(target,))):
            return None
        return PcBattlefieldMoveProof(actor, action_id, target, state.round_state,
            previous, conditions, speed, (target,), None, None,
            with_actor_placement(previous, actor, origin, close_to_ids=(target,)))
    if actor in spatial.free_move_used_entity_ids:
        return None
    def deviation(zone):
        distance = _zone_distance(spatial.graph, zone, target_zone)+1
        if distance == 1 and high is RangedWeaponRange.CLOSE:
            distance = 0  # Arriving at this chosen melee target establishes Close explicitly.
        return max(_rank(low)-distance, 0, distance-_rank(high))
    def preference(zone):
        mismatch = deviation(zone)
        return (mismatch, 0 if seek_air and mismatch == 0
            and battlefield_is_midair(previous, zone, zone=True) else 1)
    options=[]
    queue=deque(((origin,()),))
    while queue:
        current,route=queue.popleft()
        if len(route)==speed.free_move_zone_limit:
            continue
        for adjacent in spatial.graph.adjacent_zone_ids(current):
            if adjacent==origin or adjacent in route:
                continue
            extended=(*route,adjacent)
            close = (target,) if adjacent == target_zone and high is RangedWeaponRange.CLOSE else ()
            if not battlefield_path_available(state, actor, extended, close_to_ids=close):
                continue
            if bilocated and not pc_portal_positioning_path_known(state,actor,extended,close):
                continue
            options.append(extended)
            queue.append((adjacent,extended))
    if not options:
        return None
    route=min(options,key=lambda path:preference(path[-1]))
    destination=route[-1]
    origin_deviation=(max(_rank(low),0,-_rank(high)) if retreat else deviation(origin))
    if preference(destination) >= (origin_deviation, 1):
        return None
    from towr.domain.pc_terrain_models import terrain_test_required_for_route
    terrain=terrain_test_required_for_route(state,actor,route)
    request = FreeMovementRequest(action_id, state.round_state, spatial, actor,
        speed, conditions, route,crosses_difficult_terrain=terrain,terrain_resolution_deferred=terrain,acrobatic=actor_acrobatic_source(state,actor),path_entity_ids=pc_enemy_path_blockers(state,actor,route))
    result = resolve_free_movement(request)
    close = (target,) if destination == target_zone and high is RangedWeaponRange.CLOSE else ()
    after = replace(with_actor_placement(previous, actor,
        destination, close_to_ids=close), spatial=result.state)
    return PcBattlefieldMoveProof(actor, action_id, target, state.round_state,
        previous, conditions, speed, close, request, result, after)


def pc_battlefield_after_proof(current: PcBattlefieldState,proof) -> PcBattlefieldState:
    from towr.domain.pc_thieving_blighter_models import PcStolenItemDropProof,PcStolenItemPickupProof
    if type(proof) is PcStolenItemDropProof:
        if proof.ground is not None:
            from towr.domain.pc_briarroot_weapon_models import _add_marker
            current=_add_marker(current,proof.ground)
        if proof.net_after is not None:
            from towr.domain.pc_weighted_net_models import _add_marker as add_net_marker
            current=add_net_marker(current,proof.net_after)
        if current!=proof.battlefield:raise ValueError('stolen item drop changed actual spatial prefix')
        return current
    if type(proof) is PcStolenItemPickupProof:
        if proof.ground is not None:
            from towr.domain.pc_briarroot_weapon_models import _remove_marker
            current=_remove_marker(current,proof.ground)
        if proof.net_before is not None:
            from towr.domain.pc_weighted_net_models import _remove_marker as remove_net_marker
            current=remove_net_marker(current,proof.net_before)
        if current!=proof.battlefield:raise ValueError('stolen pickup changed actual spatial prefix')
        return current
    from towr.domain.pc_changeling_models import ChangelingTransformationProof
    if type(proof) is ChangelingTransformationProof:
        from towr.domain.pc_briarroot_weapon_models import _add_marker
        if proof.battlefield_before!=current:raise ValueError('Changeling changed its actual ground prefix')
        for item in proof.weapon_drops:current=_add_marker(current,item)
        if proof.shield_drop is not None:
            from towr.domain.pc_npc_shield_models import _add_marker as shield_marker
            current=shield_marker(current,proof.shield_drop)
        if current!=proof.battlefield:raise ValueError('Changeling changed its actual weapon drops')
        return current
    """Fold actual spatial receipts; shared by the owner and HIT snapshots."""
    from towr.domain.pc_vehicle_models import VEHICLE_PROOFS
    if type(proof) in VEHICLE_PROOFS:
        if proof.battlefield_before!=current:raise ValueError('vehicle changed its actual battlefield prefix')
        return proof.battlefield_after
    from towr.domain.pc_persuade_models import PcPersuadeProof
    if type(proof) is PcPersuadeProof and proof.withdrew:
        from towr.domain.pc_summon_models import summon_expired_battlefield
        return summon_expired_battlefield(current,(proof.offer.target_id,))
    from towr.domain.pc_group_retreat_models import PcRetreatCoverProof
    if type(proof) is PcRetreatCoverProof and proof.materiel is not None:
        if proof.source.battlefield!=current:raise ValueError('Retreat materiel changed its actual battlefield prefix')
        return proof.battlefield
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    if type(proof) is PcWyvernStenchProof and proof.drop is not None:
        if proof.drop.battlefield_before!=current:
            raise ValueError('Foul Stench drop must retain its actual battlefield')
        return proof.drop.battlefield_after
    from towr.domain.pc_carpet_models import PcCarpetMoveProof
    if type(proof) is PcCarpetMoveProof:
        replace(proof)
        if proof.previous_battlefield!=current:
            raise ValueError('Flying Carpet moved from an invented battlefield prefix')
        return proof.battlefield
    from towr.domain.pc_bilocation_combat import battlefield_after_bilocation
    from towr.domain.pc_spectral_steed_models import PcSpectralArrival, PcSpectralEnd, PcSpectralMountProof
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
    if type(proof) is PcFascinatingRiftClose and proof.entrant_id is not None:
        from towr.domain.pc_summon_models import summon_expired_battlefield
        return summon_expired_battlefield(current, proof.departed_placements)
    from towr.domain.pc_spatial_miscast_models import miscast_transport_from_proof
    if (transport := miscast_transport_from_proof(proof)) is not None:
        if transport.previous_battlefield != current:
            raise ValueError('Random Transport changed its actual battlefield prefix')
        return transport.battlefield
    from towr.domain.pc_mount_models import PcDismountProof
    if type(proof) is PcDismountProof:
        if proof.spectral_field is not None:
            if proof.spectral_previous_field != current:
                raise ValueError('spectral dismount changed its actual physical prefix')
            return proof.spectral_field
        from towr.domain.pc_battlefield_models import detach_battlefield_alias
        return detach_battlefield_alias(current,proof.actor_id)
    spectral = proof.result if type(proof) is PcMagicEffectProof else proof
    if type(spectral) in (PcSpectralArrival, PcSpectralEnd, PcSpectralMountProof):
        if spectral.previous_battlefield != current:
            raise ValueError('Spectral Steed changed the actual battlefield prefix')
        return spectral.battlefield
    bilocation = battlefield_after_bilocation(current, proof)
    if bilocation is not None:
        return bilocation
    from towr.domain.pc_chariot_models import PcChariotControlProof, field_after_chariot_proof
    if type(proof) is PcChariotControlProof:
        return field_after_chariot_proof(current,proof)
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof, field_after_quiet_hiding
    if type(proof) is PcShortSizeHidingProof:
        if proof.battlefield != current or proof.result.previous_spatial_state != current.spatial:
            raise ValueError('Short Size hiding requires its actual spatial prefix')
        return field_after_quiet_hiding(proof)
    from towr.domain.pc_silver_horn_models import PcSilverHornEffectProof
    if type(proof) is PcSilverHornEffectProof:
        if proof.source.battlefield!=current:raise ValueError('Silver Horn movement changed its physical prefix')
        return proof.battlefield
    from towr.domain.pc_interceptor_movement_models import PcInterceptorMovementProof
    if type(proof) is PcInterceptorMovementProof:
        replace(proof)
        if proof.source.battlefield!=current:raise ValueError('Interceptor changed its actual preceding physical field')
        return proof.battlefield
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_beast_movement_models import PcBeastMovementProof
    from towr.domain.pc_beast_command_models import PcBeastDepartureProof,PcBeastDepartureIntentProof
    if type(proof) in (PcBeastMovementProof,PcBeastDepartureProof,PcBeastDepartureIntentProof):
        replace(proof)
        if proof.source.battlefield!=current:raise ValueError('beast movement changed its actual spatial prefix')
        return proof.state if type(proof) is PcBeastMovementProof else proof.battlefield
    from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof
    if type(proof) is PcWhistleblowerArrivalProof:
        for arrival in proof.arrivals:
            if arrival.battlefield != current:
                raise ValueError('Whistleblower changed its actual spatial arrival prefix')
            current=arrival.battlefield_after
        return current
    from towr.domain.pc_miracle_models import PcMiracleProof
    from towr.domain.pc_raise_dead_models import raised_skeleton_arrival,PcSkeletonExpiryProof
    from towr.domain.pc_daemon_rift_models import PcDaemonDeparture, daemon_arrival_from_proof
    daemon = daemon_arrival_from_proof(proof)
    if daemon is not None:
        if daemon.battlefield != current:
            raise ValueError('Daemon Rift changed its actual spatial arrival prefix')
        return daemon.battlefield_after
    if type(proof) is PcDaemonDeparture:
        from towr.domain.pc_summon_models import summon_expired_battlefield
        return summon_expired_battlefield(current, (proof.actor_id,))
    raised=raised_skeleton_arrival(proof)
    if raised is not None:
        if raised.battlefield != current:
            raise ValueError('Raise the Dead changed its actual spatial arrival prefix')
        return raised.battlefield_after
    if type(proof) is PcMiracleProof and proof.reinforcements:
        for arrival in proof.reinforcements:
            if arrival.battlefield!=current:
                raise ValueError('Miracle reinforcement changed its actual spatial arrival prefix')
            current=arrival.battlefield_after
        return current
    from towr.domain.pc_summon_models import PcSummonPrayerEffect,PcSummonBattleEndProof,summon_battlefield,summon_expired_battlefield
    if type(proof) is PcSkeletonExpiryProof:
        return summon_expired_battlefield(current,proof.skeleton_ids)
    from towr.domain.pc_reinforcement_end_models import PcReinforcementBattleEndProof
    if type(proof) is PcReinforcementBattleEndProof:
        if proof.source.battlefield!=current:
            raise ValueError('reinforcement ending changed its actual spatial prefix')
        return summon_expired_battlefield(current,proof.departed_actor_ids)
    if type(proof) is PcPrayerEffectProof and type(proof.effect) is PcSummonPrayerEffect:
        return summon_battlefield(current,proof.effect.creature)
    if type(proof) is PcSummonBattleEndProof:
        if proof.source.battlefield!=current:
            raise ValueError('summon expiry changed its actual spatial prefix')
        return summon_expired_battlefield(current,tuple(row.source.actor_id for row in proof.source.summons))
    from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof
    if type(proof) is PcFeignedFlightProof:
        replace(proof)
        if proof.source.battlefield!=current:raise ValueError('Feigned Flight changed its actual spatial prefix')
        return proof.battlefield
    from towr.domain.pc_bitter_stagger_models import PcBitterGiveGroundProof
    from towr.domain.pc_bitter_hand_models import PcBitterHandPreparationProof
    from towr.domain.pc_morr_hand_models import PcMorrHandPreparationProof
    from towr.domain.pc_grimoire_models import PcGrimoireEquipmentProof,PcGrimoireRecoverProof
    from towr.domain.faith_prayer_test_models import _same
    if type(proof) is PcBitterGiveGroundProof:
        replace(proof)
        if not _same(proof.source.battlefield,current):
            raise ValueError('Bitter Give Ground changed its actual frozen spatial prefix')
        return proof.battlefield
    if type(proof) in (PcBitterHandPreparationProof,PcMorrHandPreparationProof,
            PcGrimoireEquipmentProof,PcGrimoireRecoverProof):
        replace(proof)
        if not _same(proof.equipment.previous_battlefield,current):
            raise ValueError('Bitter hand preparation changed its actual item/Shield ground prefix')
        return proof.equipment.battlefield
    from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
    if type(proof) is PcFaithFreeMoveResult:
        # Full canonical move/source validation belongs to the Faith owner.
        if proof.request.source.battlefield!=current:
            raise ValueError('Faith free movement changed its actual spatial prefix')
        return proof.battlefield
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof,pc_portal_phase_proof_types
    if type(proof) in pc_portal_phase_proof_types():
        if proof.source.battlefield!=current:
            raise ValueError('Portal phase changed its actual spatial prefix')
        return proof.battlefield
    if type(proof) is PcPortalMovementProof:
        if proof.source.battlefield!=current:
            raise ValueError('Portal movement changed its actual spatial prefix')
        return proof.result.battlefield
    from towr.domain.pc_portal_dismount_models import PcPortalDismountMovementProof
    if type(proof) is PcPortalDismountMovementProof:
        if proof.source.battlefield!=current:
            raise ValueError('Portal dismount changed its actual spatial prefix')
        return proof.battlefield
    from towr.domain.pc_companion_landing_models import PcCompanionLandingProof
    from towr.domain.pc_monster_landing_models import PcMonsterLandingProof
    if type(proof) in (PcCompanionLandingProof,PcMonsterLandingProof):
        replace(proof)
        if proof.previous_battlefield != current:
            raise ValueError('Pegasus landing changed its actual airborne prefix')
        return proof.battlefield
    from towr.domain.pc_companion_departure_models import PcCompanionDepartureProof
    if type(proof) is PcCompanionDepartureProof:
        replace(proof)
        if proof.previous_battlefield != current:
            raise ValueError('companion departure changed its actual physical presence')
        return proof.battlefield
    from towr.domain.pc_mount_retention_models import PcMountRetentionProof
    if type(proof) is PcMountRetentionProof:
        replace(proof)
        if proof.previous_battlefield != current:
            raise ValueError('mount retention changed its actual physical dismount prefix')
        return proof.battlefield
    from towr.domain.pc_back_in_saddle_models import BACK_IN_SADDLE_REMOUNT_PROOFS
    if type(proof) in BACK_IN_SADDLE_REMOUNT_PROOFS:
        replace(proof)
        if proof.previous_battlefield != current:
            raise ValueError('remount changed its actual detached creature position')
        return proof.battlefield
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof,PcBrokenRunProof
    if type(proof) in (PcBrokenMoveProof,PcBrokenRunProof):
        if proof.previous!=current:
            raise ValueError('Broken movement changed its actual frozen spatial prefix')
        return proof.state
    from towr.domain.pc_give_ground_models import PcGiveGroundProof
    if type(proof) is PcGiveGroundProof:
        if proof.previous!=current:
            raise ValueError('Give Ground changed its actual frozen spatial prefix')
        return proof.state
    from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof
    if type(proof) is PcHammerRetrievalProof:
        if proof.previous!=current:
            raise ValueError('Hammer retrieval changed its actual frozen spatial prefix')
        return proof.state
    if type(proof) is PcTerrainTraversalProof:
        replace(proof.request);replace(proof.result)
        if proof.request.previous!=current:
            raise ValueError('terrain Test changed its completed movement prefix')
        return replace(current,spatial=proof.result.state)
    from towr.domain.pc_weighted_net_models import NET_PROOFS
    from towr.domain.pc_npc_shield_models import (
        PcNpcShieldDropProof, PcNpcShieldRecoverProof, _add_marker, _remove_marker,
    )
    from towr.domain.pc_briarroot_weapon_models import (
        PcBriarrootWeaponDropProof, PcBriarrootWeaponPickupProof,
        PcBriarrootWeaponApproachProof, PcBriarrootWeaponPickup,
    )
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_shield_models import PcShieldDropProof, PcShieldApproachProof, PcShieldPickup
    if type(proof) in (PcShieldDropProof, PcShieldApproachProof):
        if proof.previous != current:
            raise ValueError('Shield interaction changed its actual spatial prefix')
        return proof.state
    shield_pickup = getattr(proof, 'pc_shield_pickup', None)
    if shield_pickup is not None:
        if type(shield_pickup) is not PcShieldPickup or shield_pickup.previous != current:
            raise ValueError('Shield Recover changed its actual spatial prefix')
        current = shield_pickup.state
    if type(proof) is PcFallingProof:
        replace(proof.request)
        if proof.request.previous_battlefield != current:
            raise ValueError('falling changed its actual airborne spatial prefix')
        return proof.request.battlefield
    pickup = getattr(proof, 'briarroot_weapon_pickup', None)
    if pickup is not None:
        if type(pickup) is not PcBriarrootWeaponPickup:
            raise TypeError('Recover must retain its exact physical weapon pickup')
        replace(pickup)
        if pickup.previous != current:
            raise ValueError('weapon pickup changed its actual spatial prefix')
        current = pickup.state
    if type(proof) in (PcBriarrootWeaponDropProof, PcBriarrootWeaponPickupProof, PcBriarrootWeaponApproachProof):
        replace(proof)
        if proof.previous != current:
            raise ValueError('weapon interaction changed its actual spatial prefix')
        return proof.state
    if type(proof) is PcNpcShieldDropProof:
        replace(proof)
        return _add_marker(current, proof.state)
    if type(proof) is PcNpcShieldRecoverProof:
        replace(proof)
        return _remove_marker(current, proof.previous)
    for drop in getattr(proof,'weighted_net_drops',()):
        replace(drop)
        if drop.previous!=current:
            raise ValueError('Net drop changed its actual spatial prefix')
        current=drop.state
    landing=getattr(proof,'weighted_net_landing',None)
    if landing is not None:
        replace(landing)
        if landing.previous!=current:
            raise ValueError('Net throw changed its actual spatial prefix')
        current=landing.state
    thrown=getattr(proof,'throwing_inventory',None)
    if thrown is not None:
        replace(thrown)
        if thrown.previous!=current:
            raise ValueError('Throwing changed its actual frozen battlefield prefix')
        current=thrown.state
    magical=getattr(proof,'magic_weapon',None)
    if magical is not None:
        if magical.previous!=current:
            raise ValueError('Magic Weapon consequence changed its actual frozen battlefield prefix')
        current=magical.state
    from towr.domain.pc_brawn_displacement_models import PcBrawnShoveProof
    if type(proof) is PcBrawnShoveProof:
        if proof.previous!=current:
            raise ValueError('Brawn shove changed its actual frozen battlefield prefix')
        return proof.state
    if type(proof) in NET_PROOFS:
        replace(proof)
        if proof.previous!=current:
            raise ValueError('Net interaction changed its actual spatial prefix')
        return proof.state
    if type(proof) in (PcBattlefieldMoveProof,*BATTLEFIELD_MANOEUVRE_PROOFS):
        replace(proof)
        if proof.previous != current:
            raise ValueError('movement must extend the complete actual spatial prefix')
        return proof.state
    from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
    if type(proof) in (CombatRoundAdvanceResult,PcSpellRoundAdvanceProof):
        return replace(current,spatial=start_next_spatial_round(current.spatial))
    return current


def validate_pc_battlefield_history(state: PcMeleeState) -> None:
    from towr.domain.pc_battlefield_manoeuvre_models import BATTLEFIELD_MANOEUVRE_PROOFS
    if state.source.battlefield is None:
        if state.battlefield is not None or any(type(p) in (PcBattlefieldMoveProof,*BATTLEFIELD_MANOEUVRE_PROOFS)
                for p in state.history):
            raise ValueError('legacy encounter cannot acquire battlefield state or movement')
        return
    initial = build_pc_initial_battlefield(state.source)
    expected = initial
    from towr.domain.pc_terminal_equipment_models import native_terminal_equipment_changes
    terminal=native_terminal_equipment_changes(state)
    for index,proof in enumerate(state.history):
        expected=pc_battlefield_after_history_entry(state,expected,index,proof,terminal.get(index,()))
    if expected.air_to_ground != initial.air_to_ground or expected.spatial.graph != initial.spatial.graph:
        raise ValueError('battlefield transition lost or replaced the source airspace geometry')
    if (type(state.battlefield) is not PcBattlefieldState or state.battlefield != expected
            or state.battlefield.spatial.round_number != state.round_state.round_number):
        raise ValueError('battlefield differs from its source, movement history or round usage')


def pc_battlefield_after_history_entry(state,current,index,proof,terminal_equipment):
    current=pc_battlefield_after_proof(current,proof)
    if state.source.battlefield is not None and state.source.battlefield.rust_objects:
        from towr.domain.pc_rust_models import field_after_rust
        current=field_after_rust(state,current,proof,history=state.history[:index])
    if terminal_equipment:
        from towr.domain.pc_miracle_models import PcMiracleProof
        before=(proof.source if type(proof) is PcMiracleProof else
            next(row.source for row in state.faith_combat_steps if row.after_step_count==index))
        prior=(proof.reinforcements[-1].battlefield_after
            if type(proof) is PcMiracleProof and proof.reinforcements else before.battlefield)
        if current!=prior:
            raise ValueError('terminal item loss changed its actual spatial prefix')
        for _,equipment in terminal_equipment:
            current=equipment.state_updates.get('battlefield',current)
    from towr.domain.pc_gullet_models import project_gullet_positions
    from towr.domain.pc_water_movement_models import refresh_dry_water_positions
    return refresh_dry_water_positions(project_gullet_positions(state,proof,{'history':state.history[:index+1],'battlefield':current})['battlefield'])


def pc_battlefield_npc_recover_selected(state: PcMeleeState) -> bool:
    if state.round_state.active_turn is None:
        return False
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_whistleblower_models import selected_whistleblower_call
    if selected_whistleblower_call(state) is not None:return True
    from towr.domain.pc_hold_line_models import pending_pc_hold_line_intent
    if pending_pc_hold_line_intent(state,actor) is not None:return True
    from towr.domain.pc_beast_command_models import pc_beast_selected_action
    commanded=pc_beast_selected_action(state)
    if commanded is not None:return commanded is CombatActionKind.RECOVER
    from towr.domain.pc_summoned_attack_models import pc_wolf_current_body
    if pc_wolf_current_body(state, actor) is not None:
        from towr.domain.pc_summon_tactics_models import pc_summon_selected_action
        return pc_summon_selected_action(state) is CombatActionKind.RECOVER
    from towr.domain.pc_actor_models import pc_companion
    companion = pc_companion(state,actor)
    if companion is not None and companion.snapshot.definition.monstrosity is not None:
        conditions = companion.snapshot.state.injury.conditions
        if conditions.has(Condition.DEFENCELESS):
            return False
        if conditions.has(Condition.PRONE) or conditions.has(Condition.STAGGERED):
            return True
        from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre
        return (proposed_pc_battlefield_manoeuvre(state) is None
            and not any(pc_battlefield_attack_available(state,actor,target) for target in _enemies(state,actor)))
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_creature_source
    if actor not in pc_npc_actor_ids(state):
        return False
    from towr.domain.pc_back_in_saddle_models import available_remount
    if available_remount(state, actor) is not None:
        return True
    if state.source.battlefield is not None and _conditions(state,actor).has(Condition.BROKEN):
        from towr.domain.pc_broken_battlefield_models import pc_broken_standard_recover_selected
        return pc_broken_standard_recover_selected(state)
    from towr.domain.pc_weighted_net_models import weighted_net_actor_waits
    net_wait=weighted_net_actor_waits(state,actor)
    conditions = _conditions(state, actor)
    if conditions.has(Condition.DEFENCELESS):
        return False
    from towr.domain.pc_careful_aim_advice import npc_careful_aim_action
    if npc_careful_aim_action(state, actor) is CombatActionKind.RECOVER:
        return True
    from towr.domain.pc_oath_models import npc_oath_attack_blocked
    if npc_oath_attack_blocked(state, actor):
        return True  # No allowed ready attack: a real standard action, not Flagellant healing.
    from towr.domain.pc_briarroot_weapon_models import briarroot_weapon_on_ground
    enemy=state.enemy(actor)
    from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
    natural=any(profile.hands is None and profile.id in enemy.state.available_attack_ids
        and monster_attack_enabled(state,actor,profile) for profile in enemy.definition.attacks)
    from towr.domain.pc_changeling_models import changeling_transformation
    if (not enemy.state.wields_weapon and briarroot_weapon_on_ground(state,actor) is not None
            and changeling_transformation(state,actor) is None):
        return True  # A real approach/pickup precedes this standard waiting action.
    if pc_npc_creature_source(state,actor) is not None and not natural:
        from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
        if npc_attack_weapon_use(state,actor) is None:
            return True  # No held unit/Brawn: spend a genuine action, never refill stock.
    if state.source.battlefield is None and not net_wait:
        return ((enemy.definition.generated_components is not None or enemy.definition.monstrosity is not None)
            and not any(pc_battlefield_attack_available(state,actor,target) for target in _enemies(state,actor)))
    if conditions.has(Condition.PRONE):
        return True  # Stand before the existing empty-weapon Reload cycle.
    if net_wait:
        return True
    from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
    weapon = pc_npc_ranged_weapon(state, actor)
    if weapon is not None and not ranged_weapon_is_loaded(weapon):
        return False  # The existing real Reload action remains available.
    from towr.domain.pc_battlefield_manoeuvre_models import proposed_pc_battlefield_manoeuvre
    if proposed_pc_battlefield_manoeuvre(state) is not None:
        return False
    return not any(
        pc_battlefield_attack_available(state, actor, target) for target in _enemies(state, actor))


def build_pc_battlefield_npc_recover(state: PcMeleeState) -> RecoverActionExecutionRequest:
    turn = state.round_state.active_turn
    from towr.domain.pc_summoned_attack_models import pc_wolf_current_body
    if turn is not None and pc_wolf_current_body(state, turn.actor_id) is not None:
        from towr.domain.pc_summon_tactics_models import build_pc_summon_recover
        return build_pc_summon_recover(state)
    if not pc_battlefield_npc_recover_selected(state):
        raise ValueError('no actual battlefield NPC Recover is selected')
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    actor = state.round_state.active_turn.actor_id
    conditions = _conditions(state,actor)
    def target(condition):
        return RecoverConditionTarget(actor, conditions, None) if conditions.has(condition) else None
    from towr.domain.pc_hold_line_models import hold_line_standard_staggered_target
    choice = RecoverStandardChoice(WizardMagicState(),
        staggered_target=hold_line_standard_staggered_target(state,target(Condition.STAGGERED)), prone_target=target(Condition.PRONE))
    from towr.domain.pc_back_in_saddle_models import configure_back_in_saddle_recover
    choice = configure_back_in_saddle_recover(state, actor, pc_melee_action_id(state, actor), choice)
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    enemy_in_zone,valour = recover_enemy_zone_source(state,actor,conditions,_has_close_enemy(state,actor))
    return RecoverActionExecutionRequest(pc_melee_action_id(state, actor)+':battlefield:recover',
        state.round_state, actor, conditions, enemy_in_zone, 1, RecoverMode.STANDARD, choice,valour=valour)


def battlefield_recovered_injury(before, result):
    """Apply this actor's actual benefits and removable Wound sources."""
    conditions = before.conditions
    removed=set()
    for change in result.resolution.condition_changes:
        if change.entity_id!=result.source_request.actor_id:continue
        conditions = change.conditions
        removed.update(change.removed_conditions)
    changes={'conditions':conditions}
    from towr.domain.injury_models import CharacterInjuryState,WoundConditionEffect,WoundEffectDuration
    if type(before) is CharacterInjuryState:
        changes['active_wound_effects']=tuple(effect for effect in before.active_wound_effects
            if not (type(effect) is WoundConditionEffect and effect.duration is WoundEffectDuration.UNTIL_REMOVED
                and effect.condition in removed))
    return replace(before,**changes)


@dataclass(frozen=True, slots=True)
class PcBattlefieldRecoverProof:
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    previous_injury: ProfileInjuryState
    injury: ProfileInjuryState

    @property
    def actor_id(self):
        return self.request.actor_id

    def __post_init__(self):
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        if (type(self.request) is not RecoverActionExecutionRequest
                or type(self.result) is not RecoverActionExecutionResult
                or type(self.previous_injury) is not ProfileInjuryState or type(self.injury) is not ProfileInjuryState):
            raise TypeError('battlefield Recover requires exact action and profile injury witnesses')
        replace(self.request)
        if (self.request.actor_conditions != self.previous_injury.conditions
                or self.result != expected_pc_standard_recover(self.request)
                or self.request.choice.object_interaction is not None
                or self.injury != battlefield_recovered_injury(self.previous_injury, self.result)):
            raise ValueError('battlefield Recover changed its source, receipt or non-healing benefits')
