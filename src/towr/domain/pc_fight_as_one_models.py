"""Actual mounted Talent follow-ups after all primary Attack consequences."""
from __future__ import annotations

from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import injury_is_defeated
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_fight_as_one_models import (FightAsOneGrant,MountedCrownGrant,
    FightAsOneThirdActionGrant,FIGHT_AS_ONE_RULE_ID,FIGHT_AS_ONE_THIRD_RULE_ID)
from towr.domain.turn_models import CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant


def pending_fight_as_one(state,actor=None):
    turn=state.round_state.active_turn
    if turn is None or actor is not None and turn.actor_id!=actor or not turn.action_slots:return None
    slot=turn.action_slots[-1]
    return None if slot.closed else slot.fight_as_one


def pending_mounted_extra(state,actor=None):
    turn=state.round_state.active_turn
    if turn is None or actor is not None and turn.actor_id!=actor or not turn.action_slots:return None
    slot=turn.action_slots[-1]
    if slot.closed:return None
    return slot.fight_as_one or (slot.crown_of_antlers if type(slot.crown_of_antlers) is MountedCrownGrant else None)


def _talent(state,actor):
    from towr.domain.talent_actor_models import actor_acquired_talents
    return next((row for row in actor_acquired_talents(state,actor) if row.id is TalentId.FIGHT_AS_ONE),None)


def _fight_grant(state,identifier):
    from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_action_id
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
    from towr.domain.pc_mount_attack_models import available_pc_attack_mount,pc_mount_attack_abilities
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_side
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    turn=state.round_state.active_turn
    if (turn is None or not 1<=len(turn.action_slots)<=2 or not turn.action_slots[0].executed
            or turn.action_slots[0].declaration.kind is not CombatActionKind.ATTACK
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):return None
    actor=turn.actor_id
    acquired=_talent(state,actor)
    if acquired is None:return None
    mount=available_pc_attack_mount(state,actor)
    if mount is None:return None
    injury=pc_actor_injury(state,actor)
    if injury_is_defeated(injury) or injury.conditions.has(Condition.BROKEN):return None
    receipt=turn.action_slots[0].execution
    first=next((proof for proof in reversed(state.history) if type(proof) is PcAttackProof
        and proof.request.actor_id==actor and proof.execution.slot.execution==receipt),None)
    if first is None:raise ValueError('Fight As One lost the actual completed first Attack source')
    used=tuple(proof.mount_attack.ability for proof in state.history if type(proof) is PcAttackProof
        and proof.request.actor_id==actor and proof.request.state.round_number==state.round_state.round_number
        and proof.execution.slot.execution in tuple(slot.execution for slot in turn.action_slots)
        and proof.mount_attack is not None)
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant
    monster_strikes=tuple(proof for proof in state.history if type(proof) is PcImmediateStrikeProof
        and type(proof.request.grant) is MonstrosityStrikeGrant and proof.request.actor_id==actor
        and proof.request.grant.source_execution==receipt and proof.weapon_intent.mount_attack)
    used=(*used,*(proof.weapon_intent.mount_weapon for proof in monster_strikes))
    targeted={first.request.target_id,*(proof.request.target_id for proof in monster_strikes)}
    weapons=tuple(ability for ability in pc_mount_attack_abilities(mount.mount) if ability not in used)
    if any(type(proof) is PcDemigryphStrikeProof and proof.request.parent_receipt==receipt
            and proof.request.weapon_instance_id==actor+':mount:demigryph:wicked-claws' for proof in state.history):
        return None  # The mount's only natural weapon was already used by its paired Ability.
    from towr.domain.pc_mount_attack_models import PcMountAttackAbility
    choices=tuple((target,weapon) for target in _enemies(state,actor) for weapon in weapons
        if target not in targeted and pc_enemy_range(state,actor,target) is RangedWeaponRange.CLOSE
        and (weapon is not PcMountAttackAbility.TRAMPLE or pc_actor_injury(state,target).conditions.has(Condition.PRONE)))
    from towr.domain.pc_mount_models import mounted_monster_body
    body=mounted_monster_body(state,actor)
    if body is not None:
        from towr.domain.pc_mount_attack_models import mounted_monster_natural_available
        choices=tuple((target,weapon) for target,weapon in choices if mounted_monster_natural_available(state,actor,target,
            next(row for row in body.snapshot.definition.attacks if row.id==weapon.value),body=body))
    if not choices:return None
    from towr.domain.pc_mount_attack_models import _mount_weapon_utility
    target,weapon=max(choices,key=lambda row:_mount_weapon_utility(state,actor,row[0],row[1]))
    grant=FightAsOneGrant(actor,state.round_state.round_number,identifier,acquired,
        first.request,first.execution,first.weapon_intent,mount,target,weapon,pc_actor_side(state,target),first.mount_attack)
    return grant


def _crown_grant(state,identifier,slot_index):
    from towr.domain.pc_melee_result_models import PcAttackProof,PcWoundCompletionProof,PcEnduranceProof
    from towr.domain.pc_mount_attack_models import available_pc_attack_mount
    from towr.domain.pc_mount_models import CombatMount
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_side,pc_companion
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.attack_models import AttackOutcome
    from towr.domain.injury_models import WoundEnduranceFailure
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
    turn=state.round_state.active_turn
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    companion=pc_companion(state,turn.actor_id)
    if companion is not None:
        from towr.domain.pc_companion_effect_models import companion_profile
        if (companion.retained_since_round is None or companion_profile(state,turn.actor_id).kind is not CombatMount.GREAT_STAG
                or any(companion.snapshot.state.injury.conditions.has(row) for row in (Condition.PRONE,Condition.DEFENCELESS))):return None
        mount=companion
    else:
        if turn.actor_id not in (*state.source.pc_activation_order,*pc_npc_actor_ids(state)):return None
        mount=available_pc_attack_mount(state,turn.actor_id)
        if mount is None or mount.mount is not CombatMount.GREAT_STAG:return None
    receipt=turn.action_slots[slot_index-1].execution
    indexed=next(((index,proof) for index,proof in reversed(tuple(enumerate(state.history)))
        if type(proof) is PcAttackProof and proof.execution.slot.execution==receipt),None)
    if indexed is None:return None
    index,first=indexed;target=first.request.target_id
    before=first.request.kernel_request.target_state
    current=pc_actor_injury(state,target)
    if pc_actor_side(state,target) is turn.side:return None
    if (before.conditions.has(Condition.PRONE) or injury_is_defeated(current)
            or not current.conditions.has(Condition.PRONE)
            or pc_enemy_range(state,turn.actor_id,target) is not RangedWeaponRange.CLOSE
            or first.execution.resolution.attack.outcome is not AttackOutcome.HIT):return None
    caused=first.execution.resolution.target_state.conditions.has(Condition.PRONE)
    pending=first.execution.resolution.pending_character_wound
    if not caused and pending is not None:
        completed=next(((offset,proof.completion) for offset,proof in enumerate(state.history[index+1:],index+1)
            if type(proof) is PcWoundCompletionProof and proof.completion.source_request.roll==pending),None)
        if completed is not None:
            offset,completion=completed
            if completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED and completion.wound_effect is not None:
                effect=completion.wound_effect
                caused=effect.state.conditions.has(Condition.PRONE) or any(type(proof) is PcEnduranceProof
                    and proof.request in effect.follow_ups and proof.request.failure is WoundEnduranceFailure.FALL_PRONE
                    and not proof.result.succeeded and proof.result.state.conditions.has(Condition.PRONE)
                    for proof in state.history[offset+1:])
    if not caused:return None
    return MountedCrownGrant(turn.actor_id,state.round_state.round_number,identifier,first.request,
        first.execution,mount,target,pc_actor_side(state,target),current.conditions)


def build_pc_fight_as_one_slot(state):
    """One actual mount action, or the sole printed Fight/Crown third action."""
    from towr.domain.pc_melee_result_models import PcAttackProof,pc_melee_action_id
    from towr.domain.turn_models import CROWN_OF_ANTLERS_RULE_ID
    turn=state.round_state.active_turn
    if (turn is None or len(turn.action_slots) not in (1,2) or not all(slot.executed for slot in turn.action_slots)
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):return None
    index=len(turn.action_slots)+1
    identifier=pc_melee_action_id(state,turn.actor_id)+f':attack{index}:reserve'
    if index==2:
        crown=_crown_grant(state,identifier,1)
        if crown is not None:
            return CombatActionSlotRequest(identifier,state.round_state,turn.actor_id,
                CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,
                CROWN_OF_ANTLERS_RULE_ID,crown_of_antlers=crown)
        fight=_fight_grant(state,identifier)
        if fight is None:return None
        return CombatActionSlotRequest(identifier,state.round_state,turn.actor_id,
            CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,FIGHT_AS_ONE_RULE_ID,
            fight_as_one=fight)
    second_slot=turn.action_slots[1]
    if type(second_slot.crown_of_antlers) is MountedCrownGrant and second_slot.crown_of_antlers.is_companion:return None
    if type(second_slot.crown_of_antlers) is MountedCrownGrant:
        crown=second_slot.crown_of_antlers
        fight=_fight_grant(state,identifier)
        if fight is None:return None
    elif type(second_slot.fight_as_one) is FightAsOneGrant:
        fight=second_slot.fight_as_one
        crown=_crown_grant(state,identifier,2)
        if crown is None:return None
    else:return None
    if fight.first_mount_intent is not None or fight.first_weapon_intent.mount_attack:return None
    second=next((proof for proof in reversed(state.history) if type(proof) is PcAttackProof
        and proof.execution.slot.execution==second_slot.execution),None)
    if second is None:raise ValueError('Fight/Crown third action lost its actual second Attack')
    grant=FightAsOneThirdActionGrant(identifier,fight,crown,second.request,second.execution)
    return CombatActionSlotRequest(identifier,state.round_state,turn.actor_id,
        CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.ABILITY,FIGHT_AS_ONE_THIRD_RULE_ID,
        fight_as_one=grant)


def pc_prefers_fight_over_demigryph_pair(state,actor,target):
    """Commit the different-target Talent route before either paired Test."""
    from towr.domain.pc_battlefield_movement_models import _enemies
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    return _talent(state,actor) is not None and any(other!=target
        and pc_enemy_range(state,actor,other) is RangedWeaponRange.CLOSE for other in _enemies(state,actor))


def pc_crown_give_ground_destination(state,retreater,attacker,candidates):
    """Crown owner chooses among actual legal destinations, preferring isolation."""
    if attacker is None:return None
    from towr.domain.pc_mount_models import CombatMount
    from towr.domain.pc_mount_attack_models import available_pc_attack_mount
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_side,pc_companion,pc_active_actor_ids
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    mounted=(available_pc_attack_mount(state,attacker) if attacker in
        (*state.source.pc_activation_order,*pc_npc_actor_ids(state)) else None)
    mounted=mounted is not None and mounted.mount is CombatMount.GREAT_STAG
    natural=False
    if not mounted and attacker not in state.source.pc_activation_order:
        source=pc_actor_npc_snapshot(state,attacker).definition
        companion=pc_companion(state,attacker)
        if companion is not None:
            from towr.domain.pc_companion_effect_models import companion_profile
            natural=companion_profile(state,attacker).kind is CombatMount.GREAT_STAG
        elif source.id=='pc-book-npc:great_stag':
            from towr.domain.pc_npc_catalog import PcBookNpcProfile,get_pc_book_npc_entry
            from towr.domain.faith_prayer_test_models import _same
            canonical=get_pc_book_npc_entry(PcBookNpcProfile.GREAT_STAG).definition
            natural=_same(replace(source,talents=(),talent_facts=None),canonical)
        else:
            from towr.domain.pc_crown_models import crown_of_antlers_source
            natural=crown_of_antlers_source(source)
    if not mounted and not natural:return None
    # The legal candidate bank authenticates routes, blockers and water.
    # Prefer separation from the retreater's living allies, then a zone with enemies.
    friends=tuple(actor for actor in pc_active_actor_ids(state,pc_actor_side(state,retreater)) if actor!=retreater)
    def key(candidate):
        zone=candidate[1]
        nearby=sum(state.battlefield.spatial.placement_for(actor).zone_id==zone for actor in friends)
        return nearby,not candidate[0],zone
    return min(candidates,key=key)[1] if candidates else None


def pc_fight_as_one_advice_value(state,actor,first_target):
    """Current lawful second-target value; no future rolls or simulated state."""
    if not pc_prefers_fight_over_demigryph_pair(state,actor,first_target):return None
    from towr.domain.pc_mount_attack_models import available_pc_attack_mount,pc_best_mount_attack
    if available_pc_attack_mount(state,actor) is None:return None
    return pc_best_mount_attack(state,actor,exclude_target=first_target)[0]
