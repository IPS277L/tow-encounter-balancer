"""Finite NPC potion supply, paid Recover and effective Characteristics (GM1.1 VI90)."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, injury_is_defeated
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_npc_champion_models import NpcChampionBody
from towr.domain.pc_potion_models import PcPotionSelection
from towr.domain.potion_models import ConsumableItem, ConsumableKind, heal_potion_wound
from towr.domain.potion_models import HEALING_POTION_RULE_ID, ENHANCEMENT_POTION_RULE_ID
from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverActionExecutionResult
from towr.domain.test_models import InlineProfile, TestProfile


def _source(state, actor):
    # The complete native admission owns these banks; numeric statblocks cannot
    # acquire potion stock merely because they have an attack profile.
    for npc in state.source.npc_sources:
        if npc.state.actor_id == actor:
            return npc.definition.generated_components
    for arrival in state.reinforcements:
        if arrival.source.actor_id == actor:
            return arrival.source.npc
    return None


@dataclass(frozen=True, slots=True)
class PcNpcPotionRecoverProof:
    request: RecoverActionExecutionRequest
    result: RecoverActionExecutionResult
    item: ConsumableItem
    selection: PcPotionSelection
    previous_injury: CharacterInjuryState | ProfileInjuryState
    injury: CharacterInjuryState | ProfileInjuryState
    independent_conditions: frozenset[Condition]
    body: NpcChampionBody | None

    @property
    def actor_id(self):
        return self.request.actor_id

    @property
    def item_id(self):
        return self.item.id

    @property
    def applied_rule_ids(self):
        rule = HEALING_POTION_RULE_ID if self.item.kind is ConsumableKind.HEALING else ENHANCEMENT_POTION_RULE_ID
        return tuple(dict.fromkeys((*self.result.applied_rule_ids, rule)))


def npc_potion_stock(state, actor):
    source = _source(state, actor)
    stock = getattr(source, 'consumables', ())
    if not stock:
        return ()
    for proof in state.history:
        if type(proof) is PcNpcPotionRecoverProof and proof.actor_id == actor:
            stock = tuple(replace(item, quantity=item.quantity-1) if item.id == proof.item_id else item
                for item in stock if item.id != proof.item_id or item.quantity > 1)
    return stock


def npc_potion_enhancements(state, actor):
    if not any(item.kind is ConsumableKind.ENHANCEMENT for item in getattr(_source(state, actor), 'consumables', ())):
        return ()
    from towr.domain.pc_elemental_weather_models import moon_boundary_reached, EnvironmentMoment
    return tuple(proof.item.characteristic for proof in state.history
        if type(proof) is PcNpcPotionRecoverProof and proof.actor_id == actor
        and proof.item.kind is ConsumableKind.ENHANCEMENT
        and not moon_boundary_reached(state, proof.request.round_state.round_number, EnvironmentMoment.SUNSET))


def npc_potion_bonus(state, actor, characteristic):
    return int(characteristic in npc_potion_enhancements(state, actor))


def npc_enhanced_profile(state, actor, skill, profile):
    from towr.domain.faith_creature_source_models import _CHARACTERISTIC_FOR_SKILL
    characteristic = _CHARACTERISTIC_FOR_SKILL.get(skill)
    if not npc_potion_bonus(state, actor, characteristic):
        return profile
    if characteristic=='weapon_skill':
        from towr.domain.armour_models import active_agilulf
        if active_agilulf(_source(state,actor).armour):
            return profile
    if type(profile) is TestProfile:
        return replace(profile, characteristic=profile.characteristic+1)
    if type(profile) is InlineProfile:
        return replace(profile, dice=profile.dice+1,
            pool_cap=None if profile.pool_cap is None else profile.pool_cap+2)
    raise TypeError('Enhancement requires the actual typed NPC Test profile')


def selected_npc_potion(state, actor=None):
    turn = state.round_state.active_turn
    if turn is None or (actor is not None and actor != turn.actor_id):
        return None
    actor = turn.actor_id
    stock = npc_potion_stock(state, actor)
    if not stock:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_npc_champion_models import npc_champion_body
    from towr.domain.pc_heavy_wound_models import injured_hands
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    from towr.domain.pc_medical_models import medical_effective_body
    from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    from towr.domain.pc_faith_models import actor_faith
    injury = pc_actor_injury(state, actor)
    if injury_is_defeated(injury) or not returned_body_allows_actions(state, actor) or actor in pc_justice_defeated_actor_ids(state):
        return None
    owner = actor_faith(state,actor)
    protected = next((row for row in state.morr_protections if row.target_id==actor),None)
    if ((owner is not None and owner.current_consciousness is not None and not owner.current_consciousness.conscious)
            or (protected is not None and protected.consciousness_fact is not None and not protected.consciousness_fact.conscious)):
        return None
    if injury.conditions.has(Condition.BROKEN):
        occupied, valour = recover_enemy_zone_source(state, actor, injury.conditions, state.source.facts.all_opponents_close)
        if occupied and valour is None:
            return None
    from towr.domain.pc_pit_of_despair_models import pit_burial
    if pit_burial(state,actor) is not None:
        return None
    permitted = tuple(PcWeaponHand(hand.value) for hand in pc_actor_usable_hands(state,actor))
    if type(injury) is CharacterInjuryState:
        body = npc_champion_body(state, actor)
        if not terminal_body_allows_actions(body):
            return None
        injured = injured_hands(medical_effective_body(state,actor))
        hand = next((hand for hand in permitted if hand not in injured), next(iter(permitted),None))
    else:
        hand = next(iter(permitted), None)
    if hand is None:
        return None
    for item in stock:
        if item.kind is ConsumableKind.HEALING:
            if type(injury) is ProfileInjuryState:
                if injury.wounds:
                    return PcPotionSelection(item.id, 0, hand)
            else:
                wounds = tuple(w for w in injury.wounds if not w.healed and w.effect_resolved and w.table_total < 24)
                if wounds:
                    return PcPotionSelection(item.id, max(wounds,key=lambda w: (w.table_total,-w.sequence)).sequence, hand)
    if not injury.conditions.has(Condition.DEFENCELESS):
        active = npc_potion_enhancements(state, actor)
        for item in stock:
            if item.kind is ConsumableKind.ENHANCEMENT and item.characteristic not in active:
                return PcPotionSelection(item.id, None, hand)
    return None


def build_npc_potion_recover(state):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
    from towr.domain.pc_npc_champion_models import npc_champion_body, npc_champion_recover_request
    from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
    from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
    from towr.domain.pc_hold_line_models import hold_line_standard_staggered_target
    from towr.domain.pc_necromancy_battlefield_models import dwellers_prone_target
    from towr.domain.pc_magic_actor_models import actor_magic_state, actor_magic_capable
    from towr.domain.magic_models import WizardMagicState
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    from towr.domain.pc_condition_recover_models import active_transient_conditions
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources
    from towr.domain.pc_staunch_models import _profile_drained
    from towr.domain.pc_heavy_wound_models import critical_for_action
    from towr.domain.turn_models import CombatActionKind
    from towr.domain.recover_models import RecoverObjectInteractionFollowUp, RecoverStandardChoice, RecoverMode, RecoverConditionTarget
    from towr.domain.potion_recover_models import HealingPotionRecoverSource
    turn = state.round_state.active_turn
    if (turn is None or not turn.action_slots or turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.RECOVER
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        raise ValueError('NPC potion requires its actual reserved Recover after mandatory consequences')
    selection = selected_npc_potion(state)
    if selection is None:
        raise ValueError('NPC potion Recover has no actual eligible source')
    actor = turn.actor_id
    injury = pc_actor_injury(state, actor)
    item = next(item for item in npc_potion_stock(state, actor) if item.id == selection.item_id)
    character = type(injury) is CharacterInjuryState
    action_id = pc_melee_action_id(state, actor)+':npc-potion'
    interaction = RecoverObjectInteractionFollowUp(action_id+':drink', actor, item.id, True)
    permission = HealingPotionRecoverSource(actor,item,injury,selection.wound_sequence) if item.kind is ConsumableKind.HEALING else None
    if character:
        request = npc_champion_recover_request(state)
        request = replace(request,id=action_id,choice=replace(request.choice,object_interaction=interaction),healing_potion=permission)
    else:
        def target(condition):
            return RecoverConditionTarget(actor,injury.conditions,None) if injury.conditions.has(condition) else None
        occupied,valour = recover_enemy_zone_source(state, actor, injury.conditions, state.source.facts.all_opponents_close)
        magic = actor_magic_state(state,actor) if actor_magic_capable(state,actor) else WizardMagicState()
        from towr.domain.pc_bilocation_combat import active_bilocation_channel, channel_recover_target
        channel = active_bilocation_channel(state)
        staggered = (hold_line_standard_staggered_target(state,target(Condition.STAGGERED)) if channel is None
            else channel_recover_target(state,actor,Condition.STAGGERED))
        prone = (dwellers_prone_target(state,target(Condition.PRONE)) if channel is None
            else channel_recover_target(state,actor,Condition.PRONE))
        choice = RecoverStandardChoice(magic,staggered,prone,object_interaction=interaction)
        request = RecoverActionExecutionRequest(action_id,state.round_state,actor,injury.conditions,occupied,1,
            RecoverMode.STANDARD,choice,valour=valour,healing_potion=permission)
    result = expected_pc_standard_recover(request)
    after = battlefield_recovered_injury(injury,result)
    independent = (_independent_conditions(state,actor)|active_transient_conditions(state,actor)
        |frozenset(row.condition for row in active_hit_condition_sources(state,{actor})))
    body = None
    if character:
        body = npc_champion_body(state,actor)
        after = critical_for_action(replace(body,injury=after),CombatActionKind.RECOVER,
            removes_prone=injury.conditions.has(Condition.PRONE) and not after.conditions.has(Condition.PRONE),used_hand=selection.hand)
        body = replace(body,injury=after)
        if item.kind is ConsumableKind.HEALING:
            sequence = selection.wound_sequence
            after = heal_potion_wound(after,sequence,independent)
            body = replace(body,injury=after,timed_wounds=tuple(row for row in body.timed_wounds if row.effect.wound_sequence!=sequence),
                body_facts=tuple(row for row in body.body_facts if row.wound_sequence!=sequence))
    elif item.kind is ConsumableKind.HEALING:
        after = replace(after,wounds=after.wounds-1)
        if _profile_drained(state,actor,injury) and not _profile_drained(state,actor,after) and Condition.DRAINED not in independent:
            after = replace(after,conditions=after.conditions.without_condition(Condition.DRAINED))
    return PcNpcPotionRecoverProof(request,result,item,selection,injury,after,independent,body)


def project_npc_potion(state, proof):
    from towr.domain.pc_actor_models import pc_actor_npc_update
    from towr.domain.pc_npc_champion_models import npc_champion_updates
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    from towr.domain.pc_magic_actor_models import actor_magic_capable, actor_magic_update
    from towr.domain.pc_hold_line_models import project_hold_line_standard_recipients
    expected = build_npc_potion_recover(state)
    if proof != expected:
        raise ValueError('NPC potion Recover changed its actual supply or consequence')
    validate_pc_melee_source_types(proof,expected)
    actor = proof.actor_id
    updates = npc_champion_updates(state,actor,body=proof.body) if proof.body is not None else pc_actor_npc_update(state,actor,injury=proof.injury)
    if actor_magic_capable(state,actor):
        updates.update(actor_magic_update(state,actor,proof.result.resolution.magic_state))
    updates.update(round_state=proof.result.round_state,history=(*state.history,proof))
    updates = project_hold_line_standard_recipients(state,proof,updates)
    return _refresh_actor(state,updates,actor) if proof.item.kind is ConsumableKind.ENHANCEMENT else updates


def _refresh_actor(state,updates,actor):
    from towr.domain.pc_npc_champion_models import _UpdatedView
    from towr.domain.pc_actor_models import pc_actor_npc_update
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.pc_inventory_conditions import external_inventory_conditions
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    from towr.domain.pc_heavy_wound_models import has_ongoing_condition
    view = _UpdatedView(state,updates)
    current = view.enemy(actor)
    if npc_potion_bonus(state,actor,'strength') != npc_potion_bonus(view,actor,'strength'):
        before = external_armour_conditions(state,actor) | external_inventory_conditions(state,actor)
        after = external_armour_conditions(view,actor) | external_inventory_conditions(view,actor)
        conditions = current.state.injury.conditions
        if Condition.BURDENED in after:
            conditions = conditions.with_condition(Condition.BURDENED)
        elif Condition.BURDENED in before and Condition.BURDENED not in _independent_conditions(view,actor):
            if type(current.state.injury) is not CharacterInjuryState or not has_ongoing_condition(current.state.injury,Condition.BURDENED):
                conditions = conditions.without_condition(Condition.BURDENED)
        if conditions != current.state.injury.conditions:
            updates.update(pc_actor_npc_update(view,actor,injury=replace(current.state.injury,conditions=conditions)))
            view = _UpdatedView(state,updates)
            current = view.enemy(actor)
    resilience = npc_current_resilience(view,actor)
    if resilience != current.state.current_resilience:
        updates.update(pc_actor_npc_update(view,actor,snapshot=replace(current,state=replace(current.state,current_resilience=resilience))))
    return updates


def refresh_npc_potion_ratings(state, updates):
    """Refresh cached physical ratings at an actual calendar boundary."""
    from towr.domain.pc_npc_champion_models import _UpdatedView
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    scene = state.source.battlefield
    if scene is None or not any(row.moment is EnvironmentMoment.SUNSET and
            row.round_number==updates['round_state'].round_number for row in scene.environment_boundaries):
        return updates
    for actor in dict.fromkeys(proof.actor_id for proof in state.history if type(proof) is PcNpcPotionRecoverProof
            and proof.item.kind is ConsumableKind.ENHANCEMENT):
        if (actor not in state.exited_npc_ids
                and not any(row.source.actor_id==actor and row.departed for row in state.reinforcements)
                and npc_potion_enhancements(state,actor)!=npc_potion_enhancements(_UpdatedView(state,updates),actor)):
            updates = _refresh_actor(state,updates,actor)
    return updates
