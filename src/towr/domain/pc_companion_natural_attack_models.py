"""A commanded retained animal uses its own real weapon and action clock."""
from towr.domain.condition_models import Condition
from towr.domain.pc_actor_models import pc_companion
from towr.domain.pc_companion_effect_models import companion_profile
from towr.domain.pc_mount_attack_models import PcMountAttackAbility,prepare_pc_mounted_attack


def companion_natural_attack_profile(state,actor):
    body=pc_companion(state,actor)
    if body is None:return None
    profile=companion_profile(state,actor)
    from towr.domain.pc_fight_as_one_models import pending_mounted_extra
    grant=pending_mounted_extra(state,actor)
    selected='trample' if grant is not None and getattr(grant,'is_companion',False) else profile.definition.attacks[0].id
    return next(row for row in profile.definition.attacks if row.id==selected)


def build_companion_natural_attack(state,intent):
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
    if type(intent) is not PcAttackWeaponIntent:raise TypeError('own natural Attack retains its exact weapon intent')
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=intent.actor_id:raise ValueError('own natural Attack requires its actual active animal turn')
    from towr.domain.pc_beast_command_models import pc_beast_attack_command
    from towr.domain.pc_fight_as_one_models import pending_mounted_extra
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.action_execution_models import AttackActionExecutionRequest
    body=pc_companion(state,intent.actor_id)
    if body is None:return None
    if body.retained_since_round is None:raise ValueError('a ridden body has no independent Attack action')
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        raise ValueError('retained natural Attack must wait for actual mandatory work')
    profile=companion_natural_attack_profile(state,intent.actor_id)
    grant=pending_mounted_extra(state,intent.actor_id)
    if (pc_beast_attack_command(state,intent.actor_id,intent.target_id) is None
            and not (grant is not None and getattr(grant,'is_companion',False) and grant.target_id==intent.target_id)):
        raise ValueError('a passive retained animal cannot invent its own Attack')
    if any(body.snapshot.state.injury.conditions.has(row) for row in (Condition.PRONE,Condition.DEFENCELESS)):
        raise ValueError('an incapacitated retained animal cannot make an Attack')
    index=len(state.round_state.active_turn.action_slots) or 1
    identifier=pc_melee_action_id(state,intent.actor_id)+(f':attack{index}' if index>1 else '')
    from towr.domain.pc_mount_attack_models import pc_mount_attack_abilities
    abilities=pc_mount_attack_abilities(companion_profile(state,intent.actor_id).kind)
    ability=(PcMountAttackAbility.TRAMPLE if profile.id=='trample' else abilities[0])
    kernel,protection=prepare_pc_mounted_attack(state,intent.actor_id,intent.target_id,identifier,
        weapon_intent=intent,mount_weapon=ability,retained=True)
    return AttackActionExecutionRequest(identifier+':execute',state.round_state,intent.actor_id,
        intent.target_id,index,kernel),protection
