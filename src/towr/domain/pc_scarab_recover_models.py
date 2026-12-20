"""The Scarab Knife's paid standard-Recover healing interaction, GM84."""
from __future__ import annotations

from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.domain.weapon_magic_lifecycle import WeaponScarabHealingResources,prepare_scarab_healing_resources
from towr.domain.recover_models import RecoverActionExecutionRequest,RecoverActionExecutionResult


@dataclass(frozen=True,slots=True)
class PcScarabHealingSelection:
    item_id: str
    wound_sequence: int | None


@dataclass(frozen=True,slots=True)
class PcScarabHealingProof:
    selection: PcScarabHealingSelection
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    resources: WeaponScarabHealingResources


def scarab_healing_options(state,actor):
    from towr.domain.pc_magic_weapon_models import actor_inventory,actor_injury
    inventory=actor_inventory(state,actor)
    injury=actor_injury(state,actor)
    if inventory is None or getattr(injury,'dead',False) or getattr(injury,'defeated',False):
        return ()
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    hands=pc_actor_usable_hands(state,actor)
    if type(injury) is CharacterInjuryState:
        wounds=[w.sequence for w in sorted(injury.wounds,key=lambda w:(-w.table_total,w.sequence))
            if not w.healed and w.effect_resolved and w.table_total<24]
    else:
        wounds=[None] if injury.wounds else []
    return tuple(PcScarabHealingSelection(item.id,wound) for item in inventory.items
        if item.kind is WeaponKind.SCARAB_KNIFE and item.location is WeaponItemLocation.HELD
        and item.grip in hands and item.charges>=3 for wound in wounds)


def selected_scarab_healing(state):
    actor=state.round_state.active_turn.actor_id
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        if state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:
            return None
        from towr.domain.pc_tactical_models import select_pc_tactic
        return select_pc_tactic(state).scarab_heal
    return next(iter(scarab_healing_options(state,actor)),None)


def _resources(state,actor,selection):
    from towr.domain.pc_magic_weapon_models import actor_inventory
    from towr.domain.weapon_use_models import build_weapon_use
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    inventory=actor_inventory(state,actor)
    hands=pc_actor_usable_hands(state,actor)
    use=build_weapon_use(actor,inventory,selection.item_id,usable_hands=hands)
    return prepare_scarab_healing_resources(use,selection.item_id)


def build_scarab_healing(state):
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
    from towr.domain.pc_melee_result_models import build_pc_melee_recover,pc_melee_action_id
    from towr.domain.recover_models import (RecoverMode,RecoverStandardChoice,RecoverObjectInteractionFollowUp,
        RecoverConditionTarget)
    from towr.domain.magic_models import WizardMagicState
    from towr.domain.pc_magic_actor_models import actor_magic_capable,actor_magic_state
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_recover_request
    actor=state.round_state.active_turn.actor_id
    selection=selected_scarab_healing(state)
    if selection is None or selection not in scarab_healing_options(state,actor):
        raise ValueError('Scarab healing requires a held charged item and an actual eligible Wound')
    if actor in state.source.pc_activation_order:
        request=build_pc_melee_recover(state)
    elif is_npc_champion(state,actor):
        request=npc_champion_recover_request(state)
        interaction=RecoverObjectInteractionFollowUp(pc_melee_action_id(state,actor)+':scarab-heal',
            actor,selection.item_id,True)
        request=replace(request,id=pc_melee_action_id(state,actor)+':scarab-recover',
            choice=replace(request.choice,object_interaction=interaction))
    else:
        conditions=state.enemy(actor).state.injury.conditions
        target=lambda condition: RecoverConditionTarget(actor,conditions,None) if conditions.has(condition) else None
        identifier=pc_melee_action_id(state,actor)+':scarab-recover'
        magic=actor_magic_state(state,actor) if actor_magic_capable(state,actor) else WizardMagicState()
        choice=RecoverStandardChoice(magic,staggered_target=target(Condition.STAGGERED),
            prone_target=dwellers_prone_target(state, target(Condition.PRONE)),object_interaction=RecoverObjectInteractionFollowUp(
                pc_melee_action_id(state,actor)+':scarab-heal',actor,selection.item_id,True))
        from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
        occupied,valour=recover_enemy_zone_source(state,actor,conditions,pc_has_close_enemy(state,actor))
        request=RecoverActionExecutionRequest(identifier,state.round_state,actor,conditions,
            occupied,1,RecoverMode.STANDARD,choice,valour=valour)
    return PcScarabHealingProof(selection,request,expected_pc_standard_recover(request),_resources(state,actor,selection))


def project_scarab_healing(state,proof):
    expected=build_scarab_healing(state)
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if proof!=expected:
        raise ValueError('Scarab healing changed its full actual Recover/Wound/charge source')
    validate_pc_melee_source_types(proof,expected)
    actor=proof.request.actor_id
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_ally_recover_models import pc_after_standard_recover
        from towr.domain.pc_potion_models import heal_pc_member
        before=state.participant(actor)
        party=pc_after_standard_recover(state,proof.request,proof.result)
        after=next(member for member in party if member.actor_id==actor)
        after=heal_pc_member(state,actor,before,after,proof.selection.wound_sequence)
        after=replace(after,weapon_inventory=proof.resources.after_inventory)
        return dict(round_state=proof.result.round_state,
            party=tuple(after if member.actor_id==actor else member for member in party))
    from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
    from towr.domain.pc_actor_models import pc_actor_npc_update
    from towr.domain.pc_npc_champion_models import npc_champion_body,npc_champion_updates,_UpdatedView
    from towr.domain.pc_magic_weapon_models import replace_actor_inventory
    from towr.domain.pc_magic_actor_models import actor_magic_capable,actor_magic_update
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    from towr.domain.pc_condition_recover_models import active_transient_conditions
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources
    from towr.domain.pc_staunch_models import _profile_drained
    from towr.domain.pc_hold_line_models import project_hold_line_standard_recipients
    original=state.enemy(actor).state.injury
    injury=battlefield_recovered_injury(original,proof.result)
    independent=(_independent_conditions(state,actor)|active_transient_conditions(state,actor)
        |frozenset(row.condition for row in active_hit_condition_sources(state,{actor})))
    if type(original) is CharacterInjuryState:
        from towr.domain.pc_heavy_wound_models import critical_for_action
        from towr.domain.pc_melee_models import PcWeaponHand
        from towr.domain.turn_models import CombatActionKind
        from towr.domain.potion_models import heal_potion_wound
        body=npc_champion_body(state,actor)
        hand=PcWeaponHand(body.weapon_inventory.item(proof.selection.item_id).grip.value)
        injury=critical_for_action(replace(body,injury=injury),CombatActionKind.RECOVER,
            removes_prone=original.conditions.has(Condition.PRONE) and not injury.conditions.has(Condition.PRONE),
            used_hand=hand)
        sequence=proof.selection.wound_sequence
        injury=heal_potion_wound(injury,sequence,independent)
        body=replace(body,injury=injury,weapon_inventory=proof.resources.after_inventory,
            timed_wounds=tuple(row for row in body.timed_wounds if row.effect.wound_sequence!=sequence),
            body_facts=tuple(row for row in body.body_facts if row.wound_sequence!=sequence))
        updates=npc_champion_updates(state,actor,body=body)
    else:
        injury=replace(injury,wounds=injury.wounds-1)
        if _profile_drained(state,actor,original) and not _profile_drained(state,actor,injury) and Condition.DRAINED not in independent:
            injury=replace(injury,conditions=injury.conditions.without_condition(Condition.DRAINED))
        updates=pc_actor_npc_update(state,actor,injury=injury)
        updates=replace_actor_inventory(_UpdatedView(state,updates),actor,proof.resources.after_inventory,updates)
    if actor_magic_capable(state,actor):
        updates.update(actor_magic_update(state,actor,proof.result.resolution.magic_state))
    updates['round_state']=proof.result.round_state
    return project_hold_line_standard_recipients(state,proof,updates)
