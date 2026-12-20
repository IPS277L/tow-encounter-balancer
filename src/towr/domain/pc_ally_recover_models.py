"""Bounded standard Recover choices and exact multi-PC consequences; no RNG."""
from towr.domain.pc_weapon_inventory import replace_pc_member
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import WoundConditionEffect, WoundEffectDuration, WoundRestriction
from towr.domain.pc_heavy_wound_models import (
    add_critical, critical_for_action, has_ongoing_condition,
    restriction_sources,
)
from towr.domain.recover_models import (
    RecoverConditionTarget, RecoverStandardChoice, RecoverStandardResult,
    _expected_standard_changes,
)
from towr.domain.turn_models import CombatActionKind


def pc_recover_removable(member, condition,*,state=None):
    if state is not None:
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
        from towr.domain.pc_necromancy_battlefield_models import dwellers_prevent_standing
        if condition is Condition.PRONE and dwellers_prevent_standing(state, member.actor_id):
            return False
        if condition in pc_prayer_ongoing_conditions(state,member.actor_id):return False
    return (not member.injury.dead and member.injury.conditions.has(condition)
        and not has_ongoing_condition(member.injury,condition))


def pc_ally_recover_beneficiary(state):
    actor = state.round_state.active_turn.actor_id
    from towr.domain.pc_melee_models import PcMeleePolicy
    if state.source.participant(actor).policy is PcMeleePolicy.AUTOMATIC_COMBAT:
        from towr.domain.pc_tactical_models import select_pc_tactic
        choice = select_pc_tactic(state)
        return choice.target_id if choice.action is CombatActionKind.RECOVER and choice.target_id != actor else None
    strategy = state.source.participant(actor).ally_recover_policy
    if strategy is None:
        return None
    member = state.participant(actor)
    ally = state.participant(strategy.beneficiary_id)
    if member.injury.dead or member.injury.conditions.has(Condition.DEFENCELESS):
        return None
    if any(pc_recover_removable(ally,condition,state=state) for condition in (Condition.STAGGERED,Condition.PRONE)):
        return ally.actor_id
    return None


def pc_recover_targets(state):
    """Self-required turns stay self-first; otherwise the explicit ally is first."""
    from towr.domain.pc_melee_result_models import _pc_recover_needed
    actor = state.round_state.active_turn.actor_id
    member = state.participant(actor)
    ally_id = pc_ally_recover_beneficiary(state)
    ally = state.participant(ally_id) if ally_id is not None else None
    candidates = ((member,ally) if _pc_recover_needed(member) else (ally,member))
    result = []
    for condition in (Condition.STAGGERED,Condition.PRONE):
        selected = next((candidate for candidate in candidates
            if candidate is not None and pc_recover_removable(candidate,condition,state=state)),None)
        result.append(None if selected is None else RecoverConditionTarget(selected.actor_id,
            selected.injury.conditions,None if selected.actor_id==actor else True))
    from towr.domain.pc_hold_line_models import hold_line_standard_staggered_target
    result[0]=hold_line_standard_staggered_target(state,result[0])
    return tuple(result)


def expected_pc_standard_recover(request):
    """Build the complete K1 receipt from canonical choices, without executing."""
    from towr.domain.recover_models import _expected_recover_execution
    choice = request.choice
    if type(choice) is not RecoverStandardChoice:
        raise TypeError('bounded PC Recover requires standard choices')
    removed = min(1,choice.magic_state.miscast_dice)
    resolution = RecoverStandardResult(choice,_expected_standard_changes(choice),choice.magic_state,
        replace(choice.magic_state,miscast_dice=choice.magic_state.miscast_dice-removed),removed,
        choice.mount,choice.object_interaction)
    return _expected_recover_execution(request,resolution)


@dataclass(frozen=True,slots=True)
class PcStandardRecoverProjection:
    party:tuple
    used_hands:tuple


def pc_after_standard_recover(state,request,result):
    return project_pc_standard_recover(state,request,result).party


def project_pc_standard_recover(state, request, result):
    """Only actual recipients lose effects; receiving aid is not their action."""
    actor = request.actor_id
    updated = {}
    for change in result.resolution.condition_changes:
        if change.entity_id not in state.source.pc_activation_order:
            from towr.domain.pc_hold_line_models import pending_pc_hold_line_intent
            if pending_pc_hold_line_intent(state) is None:
                raise ValueError('non-PC Recover recipient requires its actual cross-body command source')
            continue  # The shared native finalizer retains this real NPC bank.
        member = state.participant(change.entity_id)
        effects = tuple(effect for effect in member.injury.active_wound_effects
            if not (isinstance(effect,WoundConditionEffect)
                and effect.condition in change.removed_conditions
                and effect.duration is WoundEffectDuration.UNTIL_REMOVED))
        injury = replace(member.injury,conditions=change.conditions,active_wound_effects=effects)
        if member.actor_id != actor and Condition.PRONE in change.removed_conditions:
            injury = add_critical(injury,restriction_sources(injury,
                WoundRestriction.REMOVING_PRONE_CAUSES_CRITICAL))
        updated[member.actor_id] = injury
    member = state.participant(actor)
    from towr.domain.pc_shield_models import pc_shield_recover_hand,PcShieldState,PcShieldLocation
    interaction = request.choice.object_interaction
    from towr.domain.pc_potion_models import selected_pc_potion
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    selection = (selected_pc_potion(state) if interaction is not None
        and interaction.id == pc_melee_action_id(state, actor)+':drink' else None)
    drinking = selection is not None and interaction.object_id == selection.item_id
    scarab=interaction is not None and interaction.id==pc_melee_action_id(state,actor)+':scarab-heal'
    tool_pickup=interaction is not None and interaction.id==pc_melee_action_id(state,actor)+':pickup-tool'
    shield_pickup = not drinking and not scarab and interaction is not None and interaction.object_id==actor+':shield'
    picked=None
    if tool_pickup:
        from towr.domain.pc_musician_equipment_models import plan_musician_equipment
        plan=plan_musician_equipment(state,actor,interaction.object_id,pickup=True)
        if plan is None:
            raise ValueError('tool Recover must retrieve its actual dropped instrument here')
        picked=plan.state
    elif not drinking and not scarab and not shield_pickup and interaction is not None and member.weapon_inventory is not None:
        from towr.domain.pc_weapon_inventory import pc_weapon_pickup_member
        picked=pc_weapon_pickup_member(state,actor,interaction.object_id,
            injury=updated.get(actor,member.injury))
        if picked is None:
            raise ValueError('weapon Recover must interact with its actually dropped item')
    from towr.domain.pc_potion_models import pc_potion_hand
    if shield_pickup and pc_shield_recover_hand(member, state=state) is None:
        raise ValueError('Recover cannot pick up a distant or unavailable Shield')
    from towr.domain.pc_weapon_inventory import pc_hand
    used_hand = (pc_hand(picked.tool_inventory.item(interaction.object_id).grip) if tool_pickup else
        pc_hand(member.weapon_inventory.item(interaction.object_id).grip) if scarab else
        pc_potion_hand(member) if drinking else pc_shield_recover_hand(member, state=state) if shield_pickup else
        picked.weapon_hand if picked is not None else None)
    shield = PcShieldState(PcShieldLocation.HELD,used_hand) if shield_pickup else picked.shield if tool_pickup else member.shield
    injury = picked.injury if picked is not None else updated.get(actor,member.injury)
    if tool_pickup:
        injury=updated.get(actor,member.injury)
        extra=tuple(effect for effect in picked.injury.active_wound_effects if effect not in member.injury.active_wound_effects)
        injury=replace(injury,active_wound_effects=(*injury.active_wound_effects,*extra),
            conditions=injury.conditions.with_condition(Condition.CRITICALLY_INJURED) if extra else injury.conditions)
    updated[actor] = critical_for_action(replace(picked if picked is not None else member,injury=injury),CombatActionKind.RECOVER,
        removes_prone=(request.choice.prone_target is not None
            and request.choice.prone_target.entity_id==actor),
        used_hand=used_hand)
    party=tuple(replace_pc_member(picked if picked is not None and member.actor_id==actor else member,
        injury=updated.get(member.actor_id,member.injury),
        shield=shield if member.actor_id==actor else member.shield,
        magic=result.resolution.magic_state if member.actor_id==actor and member.magic is not None else member.magic)
        for member in state.party)
    from towr.domain.weapon_inventory_models import WeaponGrip
    hands=(() if used_hand is None else (WeaponGrip.LEFT,WeaponGrip.RIGHT)
        if used_hand.value=='both' else (WeaponGrip(used_hand.value),))
    return PcStandardRecoverProjection(party,hands)
