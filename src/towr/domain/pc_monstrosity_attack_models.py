"""Ordered, separately opposed natural strikes within one paid Attack."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionKind, ManoeuvreKind


@dataclass(frozen=True, slots=True)
class MonstrosityStrikeGrant:
    id: str
    source_execution: ActionExecutionReceipt
    target_id: str
    natural: NpcAttackProfile
    mount_body_id: str | None = None

    def __post_init__(self):
        if type(self.source_execution) is not ActionExecutionReceipt or type(self.natural) is not NpcAttackProfile:
            raise TypeError('Monstrosity strike requires its actual paid source and profile')
        if type(self.id) is not str or not self.id.startswith(self.source_execution.source_request_id + ':natural:'):
            raise ValueError('Monstrosity strike requires its parent Attack identity')
        replace(self.source_execution)
        replace(self.natural)
        if not (self.source_execution.declaration.kind is CombatActionKind.ATTACK or
                self.source_execution.declaration.manoeuvre is ManoeuvreKind.CHARGE):
            raise ValueError('Monstrosity strike requires its actual Attack or Charge')
        if type(self.target_id) is not str or not self.target_id or self.natural.hands is not None:
            raise ValueError('Monstrosity strike requires an actual target and natural profile')
        if self.mount_body_id is not None:
            from towr.domain.pc_companion_models import mount_companion_actor_id
            if self.mount_body_id != mount_companion_actor_id(self.actor_id):
                raise ValueError('mounted strike requires its actual rider-owned body')

    @property
    def actor_id(self):
        return self.source_execution.actor_id


def natural_attack_source(state, actor, profile):
    if profile is None or actor in state.source.pc_activation_order:
        return None
    from towr.domain.pc_monstrosity_models import actor_monstrosity
    from towr.domain.brute_wound_models import brute_wound_source
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.npc_natural_combat_models import natural_combat_source
    definition=pc_actor_npc_snapshot(state,actor).definition
    natural=natural_combat_source(definition)
    if natural is not None:
        match=next((row for row in natural.attacks if row.id==profile.id),None)
        if match is not None:return match
    monster = actor_monstrosity(state,actor) or brute_wound_source(definition)
    return None if monster is None else next((row for row in monster.natural_attacks if row.id == profile.id),None)


def monster_attack_enabled(state, actor, profile):
    from towr.domain.pc_giant_models import actor_giant,giant_profile_enabled
    if actor_giant(state,actor):return giant_profile_enabled(state,actor,profile)
    source = natural_attack_source(state, actor, profile)
    if source is None or source.disabled_from_wounds is None:
        return True
    from towr.domain.pc_actor_models import pc_actor_injury
    return pc_actor_injury(state,actor).wounds < source.disabled_from_wounds


def natural_target_available(state, actor, target, profile):
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_platter_models import platter_prevents_violence
    from towr.domain.pc_gullet_models import edible_target
    if getattr(profile,'gullet_impact',False) and not edible_target(state,actor,target):return False
    source = natural_attack_source(state,actor,profile)
    actual = pc_enemy_range(state,actor,target)
    ranges = tuple(type(actual))
    return (monster_attack_enabled(state,actor,profile)
        and ranges.index(profile.range_min) <= ranges.index(actual) <= ranges.index(profile.range_max)
        and (source is None or not source.prone_only or pc_actor_injury(state,target).conditions.has(Condition.PRONE))
        and not scene_attack_visibility(state,actor,target,profile.skill).column_blocks_attack
        and oath_allows_attack(state,actor,profile.skill)
        and not platter_prevents_violence(state,actor,target))


def _natural_profiles(state, actor):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    enemy = pc_actor_npc_snapshot(state,actor)
    from towr.domain.brute_wound_models import brute_wound_source
    from towr.domain.npc_natural_combat_models import natural_combat_source
    monster = enemy.definition.monstrosity or brute_wound_source(enemy.definition)
    natural=natural_combat_source(enemy.definition)
    attacks=(*(natural.attacks if natural is not None else ()),
        *(monster.natural_attacks if monster is not None else ()))
    if not attacks:
        return ()
    profiles = {row.id:row for row in enemy.definition.attacks}
    return tuple((source,profiles[source.id]) for source in attacks
        if source.id in enemy.state.available_attack_ids and monster_attack_enabled(state,actor,profiles[source.id]))


def selected_natural_primary(state, actor):
    """A Brute may prefer a multi-target natural attack to its held weapon."""
    from towr.domain.pc_giant_models import giant_selected_profile
    giant=giant_selected_profile(state,actor)
    if giant is not None:return giant
    from towr.domain.pc_vampire_models import selected_vampire_fangs
    fangs=selected_vampire_fangs(state,actor)
    if fangs is not None:return fangs
    rows = _natural_profiles(state,actor)
    if not rows:
        return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_mounted_monster_target_models import declared_mounted_monster_target
    snapshot = pc_actor_npc_snapshot(state,actor)
    targets = tuple(dict.fromkeys(declared_mounted_monster_target(state,actor,target)
        for target in _enemies(state,actor)))
    from towr.domain.npc_natural_combat_models import natural_combat_source
    natural=natural_combat_source(snapshot.definition)
    if natural is not None and natural.crown_of_antlers:
        from towr.domain.turn_models import CrownOfAntlersGrant
        turn=state.round_state.active_turn
        grant=(turn.action_slots[-1].crown_of_antlers if turn is not None and turn.actor_id==actor
            and turn.action_slots else None)
        selected='trample' if type(grant) is CrownOfAntlersGrant else 'mighty_antlers'
        return next((profile for _,profile in rows if profile.id==selected),None)
    if natural is not None:
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        from towr.domain.condition_models import Condition
        from towr.domain.pc_actor_models import pc_actor_injury
        turn=state.round_state.active_turn
        from towr.domain.pc_ogre_combat_models import OgreChargeGrant
        if (turn is not None and turn.actor_id==actor and turn.action_slots
                and type(turn.action_slots[-1].furious_charge) is OgreChargeGrant):
            return None
        # A first Rough Shove Charge grants the separately paid other-weapon
        # Attack. Against a currently Staggered target Mighty Throw is useful
        # even without a Charge. Slot two must retain the actual weapon.
        if (turn is None or turn.actor_id!=actor or not turn.action_slots
                or turn.action_slots[-1].furious_charge is None):
            for source,profile in rows:
                if source.rough_shove and (current_pc_charge(state,actor) is not None or not any(
                        natural_target_available(state,actor,target,profile) for target in targets) or any(
                        natural_target_available(state,actor,target,profile)
                        and pc_actor_injury(state,target).conditions.has(Condition.STAGGERED) for target in targets)):
                    return profile
    if natural is not None and natural.pin_and_tear is not None:
        from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
        turn=state.round_state.active_turn
        jaws,claws=natural.pin_and_tear
        selected=jaws if current_pc_charge(state,actor) is not None else claws
        if turn is not None and turn.actor_id==actor and turn.action_slots and turn.action_slots[-1].pin_and_tear is not None:
            selected=claws
        profile=next((profile for _,profile in rows if profile.id==selected),None)
        if profile is not None:return profile
    if snapshot.definition.monstrosity is None:
        # GM VII148 permits Raking Claws as its own Attack against every
        # eligible Close enemy. Prefer that option if it reaches more than one.
        for source,profile in rows:
            if source.untargeted_enemies and sum(natural_target_available(state,actor,target,profile)
                    for target in targets) > 1:
                return profile
    inventory = snapshot.state.weapon_inventory
    if inventory is not None and inventory.active is not None:
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        if inventory.active.location is WeaponItemLocation.HELD:
            return None
    return next((profile for _,profile in rows if any(natural_target_available(state,actor,target,profile)
        for target in targets)),next((profile for _,profile in rows if not getattr(profile,'gullet_impact',False)),None))


def _mounted_monster_strike(state, actor, receipt, primary, previous):
    from towr.domain.pc_mount_models import CombatMount, mounted_monster_body
    from towr.domain.pc_mount_attack_models import (
        PcMountAttackAbility, available_pc_attack_mount, mounted_monster_natural_available,
        prepare_pc_mounted_attack,
    )
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeRequest
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    from towr.domain.pc_mounted_monster_target_models import declared_mounted_monster_target
    body = mounted_monster_body(state,actor)
    mount = available_pc_attack_mount(state,actor)
    if body is None or mount is None:
        return None
    slot = state.round_state.active_turn.action_slots[-1]
    if slot.fight_as_one is not None or slot.crown_of_antlers is not None or slot.quick_throw is not None:
        return None  # The granted extra action names one specific natural/rider attack.
    mixed = primary.mount_attack is None
    if mixed and previous:
        return None
    if not mixed and primary.mount_attack.source_mount != mount:
        return None
    attacks = body.snapshot.definition.attacks
    sources = body.snapshot.definition.monstrosity.natural_attacks
    targeted = {primary.request.target_id,*(proof.request.target_id for proof in previous)}
    last = None if mixed else primary.mount_attack.ability.value
    if previous:
        last = previous[-1].request.grant.natural.id
    if last is not None:
        index = next(i for i,row in enumerate(sources) if row.id == last)
        # A multi-target Stomp consumes each unvisited target, then advances.
        start = index + int(not sources[index].untargeted_enemies)
        attacks = attacks[start:]
    elif mixed and mount.mount is CombatMount.WYVERN:
        attacks = tuple(row for row in attacks if row.id == 'rancid_bite')
    targets = tuple(dict.fromkeys(declared_mounted_monster_target(state,actor,target) for target in _enemies(state,actor)))
    if slot.furious_charge is not None:
        targets = tuple(target for target in targets if target != slot.furious_charge.first_target_id)
    candidates = []
    for profile in attacks:
        source = next(row for row in sources if row.id == profile.id)
        legal = tuple(target for target in targets if mounted_monster_natural_available(state,actor,target,profile,body=body))
        fresh = tuple(target for target in legal if target not in targeted)
        selected = fresh if source.untargeted_enemies else fresh or legal
        if selected:
            candidates.append((profile,selected[0]))
            # Prefer a fresh target in the mixed mode, but preserve printed
            # weapon order in the all-natural series.
            if not mixed or fresh:
                break
    if not candidates:
        return None
    profile,target = candidates[-1] if mixed and candidates[-1][1] not in targeted else candidates[0]
    grant = MonstrosityStrikeGrant(receipt.source_request_id+f':natural:{len(previous)+1}',receipt,target,profile,
        body.snapshot.state.actor_id)
    ability = PcMountAttackAbility(profile.id)
    intent = build_pc_explicit_attack_weapon_intent(state,actor,target,grant.id,mount_attack=True,mount_weapon=ability)
    kernel,protection = prepare_pc_mounted_attack(state,actor,target,grant.id,mount_weapon=ability,
        weapon_intent=intent,is_charge=primary.request.charge_movement is not None)
    return PcImmediateStrikeRequest(grant,state.round_state,kernel,intent),protection


def build_pc_monstrosity_strike(state):
    """Re-evaluate targets after the full previous strike and all consequences."""
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    turn = state.round_state.active_turn
    if turn is None or not turn.action_slots:
        return None
    receipt = turn.action_slots[-1].execution
    if receipt is None:
        return None
    actor = turn.actor_id
    from towr.domain.pc_giant_models import actor_giant,build_giant_strike
    if actor_giant(state,actor):return build_giant_strike(state,receipt)
    from towr.domain.pc_mount_models import mounted_monster_body
    mounted = mounted_monster_body(state,actor)
    if actor in state.source.pc_activation_order and mounted is None:
        return None
    rows = () if mounted is not None else _natural_profiles(state,actor)
    from towr.domain.pc_swarm_models import actor_swarm_spreads, build_pc_swarm_strike
    swarm = actor_swarm_spreads(state,actor)
    if mounted is None and not rows and not swarm:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury, pc_combatant_actor_ids
    if actor not in pc_combatant_actor_ids(state) or not state.live_party or not state.live_enemies:
        return None
    injury = pc_actor_injury(state,actor)
    if injury.conditions.has(Condition.DEFENCELESS) or injury.conditions.has(Condition.BROKEN):
        return None
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    from towr.domain.pc_apparition_models import apparition_fleeing
    if not returned_body_allows_actions(state,actor) or apparition_fleeing(state,actor):
        return None
    from towr.domain.pc_melee_result_models import PcAttackProof, prepare_pc_weapon_kernel
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof, PcImmediateStrikeRequest
    primary = next((proof for proof in reversed(state.history) if type(proof) is PcAttackProof
        and proof.execution.slot.execution == receipt),None)
    if primary is None:
        return None
    if swarm:
        return build_pc_swarm_strike(state,receipt,primary)
    previous = tuple(proof for proof in state.history if type(proof) is PcImmediateStrikeProof
        and type(proof.request.decision) is MonstrosityStrikeGrant and proof.request.grant.source_execution == receipt)
    if mounted is not None:
        return _mounted_monster_strike(state,actor,receipt,primary,previous)
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_monstrosity_models import actor_monstrosity
    companion = pc_companion(state,actor)
    targeted = {primary.request.target_id,*(proof.request.target_id for proof in previous)}
    monster = actor_monstrosity(state,actor)
    if monster is None:
        # Brute profiles list alternative Attack options. Only an actually
        # selected multi-target attack supplies follow-up strikes.
        rows = tuple((source,profile) for source,profile in rows
            if source.untargeted_enemies and profile == primary.weapon_intent.natural_attack)
    elif (last := previous[-1].weapon_intent.natural_attack if previous else primary.weapon_intent.natural_attack) is not None:
        declared = monster.natural_attacks
        index = next(i for i,source in enumerate(declared) if source.id == last.id)
        allowed = {source.id for source in declared[index + int(not declared[index].untargeted_enemies):]}
        rows = tuple(row for row in rows if row[0].id in allowed)
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
    from towr.domain.pc_mounted_monster_target_models import declared_mounted_monster_target
    for source,profile in rows:
        targets = tuple(dict.fromkeys(declared_mounted_monster_target(state,actor,target) for target in _enemies(state,actor)))
        furious = turn.action_slots[-1].furious_charge
        if furious is not None:
            targets = tuple(target for target in targets if target != furious.first_target_id)
        legal = tuple(target for target in targets
            if natural_target_available(state,actor,target,profile))
        fresh = tuple(target for target in legal if target not in targeted)
        targets = fresh if source.untargeted_enemies else fresh or legal
        if not targets:
            continue
        target = targets[0]
        grant = MonstrosityStrikeGrant(receipt.source_request_id+f':natural:{len(previous)+1}',receipt,target,profile)
        intent = build_pc_explicit_attack_weapon_intent(state,actor,target,grant.id,natural_attack=profile)
        charge = primary.request.charge_movement
        if companion is not None:
            from towr.domain.pc_mount_attack_models import prepare_pc_mounted_attack,PcMountAttackAbility
            kernel,protection = prepare_pc_mounted_attack(state,actor,target,grant.id,weapon_intent=intent,
                mount_weapon=PcMountAttackAbility(profile.id),retained=True,is_charge=charge is not None)
        else:
            kernel,protection = prepare_pc_weapon_kernel(state,intent,grant.id,series_charge=charge)
        return PcImmediateStrikeRequest(grant,state.round_state,kernel,intent),protection
    return None


def monstrosity_extra_attack_budget(definition, actions, opponents):
    if definition is not None and definition.swarm is not None:
        return actions * max(0,opponents-1)
    monster = None if definition is None else definition.monstrosity
    if monster is None:
        from towr.domain.brute_wound_models import brute_wound_source
        brute = None if definition is None else brute_wound_source(definition)
        if brute is not None and any(row.untargeted_enemies for row in brute.natural_attacks):
            return actions * max(0, opponents - 1)
        return 0
    if monster.giant_attacks:
        return actions*max(1,opponents)
    return actions*sum(opponents if row.untargeted_enemies else 1 for row in monster.natural_attacks)


def mounted_monstrosity_extra_attack_budget(mount, actions, opponents):
    from towr.domain.pc_mount_models import MONSTROSITY_MOUNTS
    from towr.domain.pc_mount_companion_sources import mount_companion_profile
    if mount not in MONSTROSITY_MOUNTS:
        return 0
    return monstrosity_extra_attack_budget(mount_companion_profile(mount).definition,actions,opponents)
