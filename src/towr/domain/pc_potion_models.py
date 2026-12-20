"""Source-bound potion Recover for PC melee encounters."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.pc_heavy_wound_models import usable_hands, injured_hands
from towr.domain.pc_melee_models import PcWeaponHand, PcMeleeDefinition
from towr.domain.potion_models import (ConsumableKind, heal_potion_wound,
    HEALING_POTION_RULE_ID, ENHANCEMENT_POTION_RULE_ID, ENHANCEMENT_CHARACTERISTICS)
from towr.domain.recover_models import RecoverActionExecutionResult

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState, PcMeleeParticipantState



@dataclass(frozen=True, slots=True)
class PcPotionSelection:
    item_id: str
    wound_sequence: int | None
    hand: PcWeaponHand


@dataclass(frozen=True, slots=True)
class PcPotionRecoverProof:
    selection: PcPotionSelection
    result: RecoverActionExecutionResult
    before: PcMeleeParticipantState
    after: PcMeleeParticipantState

    @property
    def actor_id(self) -> str:
        return self.before.actor_id

    @property
    def item_id(self) -> str:
        return self.selection.item_id

    @property
    def applied_rule_ids(self) -> tuple[str, ...]:
        rule = HEALING_POTION_RULE_ID if self.selection.wound_sequence is not None else ENHANCEMENT_POTION_RULE_ID
        return tuple(dict.fromkeys((*self.result.applied_rule_ids, rule)))


def pc_potion_hand(member: PcMeleeParticipantState) -> PcWeaponHand | None:
    hands = usable_hands(member)
    return next((hand for hand in hands if hand not in injured_hands(member)), next(iter(hands), None))


def pc_enhancement_available(pc: PcMeleeDefinition, characteristic: str) -> bool:
    if characteristic not in ENHANCEMENT_CHARACTERISTICS:
        return False
    if characteristic == 'ballistic_skill':
        return pc.ranged is not None or pc.ballistic_skill is not None
    return getattr(pc, characteristic) is not None


def enhance_pc_definition(pc: PcMeleeDefinition, characteristic: str) -> PcMeleeDefinition:
    """Increase the actual Characteristic, including both representations of BS."""
    if not pc_enhancement_available(pc, characteristic):
        raise ValueError('Enhancement Potion requires its authored Characteristic')
    if characteristic == 'ballistic_skill':
        return replace(pc,
            ranged=replace(pc.ranged, ballistic_skill=pc.ranged.ballistic_skill+1) if pc.ranged else None,
            ballistic_skill=pc.ballistic_skill+1 if pc.ballistic_skill is not None else None)
    return replace(pc, **{characteristic: getattr(pc, characteristic)+1})


def pc_effective_definition(state: PcMeleeState, actor: str) -> PcMeleeDefinition:
    pc = state.source.participant(actor).pc
    for characteristic in state.participant(actor).enhancements:
        pc = enhance_pc_definition(pc, characteristic)
    from towr.domain.pc_armour_models import pc_effective_armour_ratings
    return pc_effective_armour_ratings(state.source.participant(actor),pc)


def potion_options(member: PcMeleeParticipantState) -> tuple[PcPotionSelection, ...]:
    hand = pc_potion_hand(member)
    if hand is None or member.injury.dead:
        return ()
    options = []
    for item in member.potions:
        if item.kind is ConsumableKind.HEALING:
            wounds = sorted((w for w in member.injury.wounds
                if not w.healed and w.effect_resolved and w.table_total < 24),
                key=lambda w: (-w.table_total, w.sequence))
            options.extend(PcPotionSelection(item.id, w.sequence, hand) for w in wounds)
        elif (not member.injury.conditions.has(Condition.DEFENCELESS)
                and item.characteristic not in member.enhancements):
            options.append(PcPotionSelection(item.id, None, hand))
    return tuple(options)


def selected_pc_potion(state: PcMeleeState) -> PcPotionSelection | None:
    from towr.domain.pc_melee_models import PcMeleePolicy
    from towr.domain.pc_tactical_models import select_pc_tactic
    actor = state.round_state.active_turn.actor_id
    if actor not in state.source.pc_activation_order:
        return None
    if state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:
        return None
    if not state.participant(actor).potions:
        return None
    return select_pc_tactic(state).potion


def build_pc_potion_recover(state: PcMeleeState) -> PcPotionRecoverProof:
    """Resolve a deterministic Recover and its one actual consumable, no RNG."""
    from towr.domain.pc_melee_result_models import build_pc_melee_recover
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover, pc_after_standard_recover
    selection = selected_pc_potion(state)
    if selection is None:
        raise ValueError('this source did not select potion Recover')
    actor = state.round_state.active_turn.actor_id
    before = state.participant(actor)
    if selection not in potion_options(before):
        raise ValueError('potion use has no current supply, hand or eligible effect')
    item = next(item for item in before.potions if item.id == selection.item_id)
    request = build_pc_melee_recover(state)
    result = expected_pc_standard_recover(request)
    after = next(member for member in pc_after_standard_recover(state, request, result)
        if member.actor_id == actor)
    if item.kind is ConsumableKind.HEALING:
        after = heal_pc_member(state,actor,before,after,selection.wound_sequence)
    else:
        after = replace(after, enhancements=(*after.enhancements, item.characteristic))
        from towr.domain.pc_armour_models import pc_after_armour_enhancement
        after=pc_after_armour_enhancement(state,actor,after)
    from towr.domain.pc_inventory_conditions import reconcile_pc_inventory_burden
    after = reconcile_pc_inventory_burden(state,after)
    after = replace(after, potions=tuple(replace(current, quantity=current.quantity-1)
        if current.id == item.id else current for current in after.potions
        if current.id != item.id or current.quantity > 1))
    return PcPotionRecoverProof(selection, result, before, after)


def heal_pc_member(state,actor,before,after,sequence):
    """Heal one actual Wound, retaining unrelated item/Condition causes."""
    other_sources = frozenset((Condition.DRAINED,) if after.hit_condition_sources else ())
    from towr.domain.pc_magic_models import external_magic_conditions
    other_sources |= external_magic_conditions(state,actor)
    from towr.domain.pc_prayer_condition_models import pc_prayer_blinded_conditions
    other_sources |= pc_prayer_blinded_conditions(state,actor)
    from towr.domain.pc_armour_models import external_armour_conditions
    other_sources |= external_armour_conditions(state,actor)
    from towr.domain.pc_briarroot_models import external_briarroot_conditions
    other_sources |= external_briarroot_conditions(state,actor)
    from towr.domain.pc_inventory_conditions import external_inventory_conditions,_ProposedPartyView
    proposal=_ProposedPartyView(state,tuple(after if member.actor_id==actor else member for member in state.party))
    other_sources |= external_inventory_conditions(proposal,actor)
    if after.net_condition_sources:
        other_sources |= frozenset((Condition.BURDENED,))
    injury = heal_potion_wound(after.injury, sequence, other_sources)
    after = replace(after, injury=injury,
        timed_wounds=tuple(t for t in after.timed_wounds if t.effect.wound_sequence != sequence),
        body_facts=tuple(f for f in after.body_facts if f.wound_sequence != sequence))
    # UNAVAILABLE is the existing attached-shield state from an injured or
    # severed arm. Healing removes that cause; an actually DROPPED shield
    # remains on the ground and needs its own later pickup.
    from towr.domain.pc_shield_models import PcShieldLocation, PcShieldState
    if (after.shield is not None and after.shield.location is PcShieldLocation.UNAVAILABLE
            and after.shield.hand in usable_hands(after)
            and any(f.wound_sequence == sequence and f.side is after.shield.hand
                for f in before.body_facts)):
        after = replace(after, shield=PcShieldState(PcShieldLocation.HELD, after.shield.hand))
    return after


def expire_pc_potion_enhancements(state, round_number: int) -> tuple[PcMeleeParticipantState, ...]:
    """End Enhancement effects at an actual scene sunset and reconcile weight."""
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    scene = state.source.battlefield
    if scene is None or not any(row.moment is EnvironmentMoment.SUNSET
            and state.round_state.round_number < row.round_number <= round_number
            for row in scene.environment_boundaries):
        return state.party
    from towr.domain.pc_armour_models import pc_after_armour_enhancement
    from towr.domain.pc_inventory_conditions import reconcile_pc_inventory_burden
    party = []
    for member in state.party:
        if member.enhancements:
            member = replace(member, enhancements=())
            member = pc_after_armour_enhancement(state, member.actor_id, member)
            member = reconcile_pc_inventory_burden(state, member)
        party.append(member)
    return tuple(party)


def pc_potion_horizon(state) -> int:
    """Number of future own turns before the next confirmed sunset."""
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    current = state.round_state.round_number
    last = state.source.max_rounds
    scene = state.source.battlefield
    if scene is not None:
        last = min((last, *(row.round_number-1 for row in scene.environment_boundaries
            if row.moment is EnvironmentMoment.SUNSET and row.round_number > current)))
    return min(3, max(0, last-current))


def pc_potion_skill_gain(state, actor, characteristic) -> float:
    """Bounded tactical benefit for authored non-attack Skill opportunities."""
    from towr.domain.pc_melee_result_models import _pc_test, pc_melee_action_id
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.test_models import Skill
    pc = pc_effective_definition(state, actor)
    scene = state.source.battlefield
    if characteristic == 'strength':
        from towr.domain.pc_armour_models import pc_after_armour_enhancement
        from towr.domain.pc_inventory_conditions import reconcile_pc_inventory_burden
        member = state.participant(actor)
        if not member.injury.conditions.has(Condition.BURDENED):
            return 0.0
        enhanced = replace(member, enhancements=(*member.enhancements, characteristic))
        enhanced = pc_after_armour_enhancement(state, actor, enhanced)
        enhanced = reconcile_pc_inventory_burden(state, enhanced)
        return 0.15 if not enhanced.injury.conditions.has(Condition.BURDENED) else 0.0
    if characteristic == 'reason':
        from towr.domain.pc_improvised_spell_models import casting_spells
        from towr.domain.pc_magic_models import magic_hand, casting_lore_choice
        from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
        if (casting_spells(state, actor, preparable=True)
                and magic_hand(state, actor) is not None and not actor_bound_to_chivalric_combat(state,actor)):
            from towr.domain.pc_casting_intent_models import prepare_casting_intent, casting_choice_value
            from towr.domain.pc_casting_choice_models import apply_mixing_winds
            from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
            request = _pc_test(state, actor, pc_melee_action_id(state,actor)+':willpower', Skill.WILLPOWER, casting=True)
            request = apply_mixing_winds(state, actor, request)
            lore = casting_lore_choice(state, actor)
            intent, request = prepare_casting_intent(state, actor, lore, request, preparable=True)
            request = replace(request, reroll_locks=(*request.reroll_locks, rule_of_nine_reroll_lock()))
            boosted = replace(request, profile=enhance_pc_definition(pc, characteristic).willpower_profile)
            return max(0.0, casting_choice_value(state, actor, _distribution(boosted), lore,
                intent=intent, preparable=True)-casting_choice_value(state, actor, _distribution(request), lore,
                intent=intent, preparable=True))
        return 0.0
    if characteristic == 'initiative':
        skills = ((Skill.AWARENESS, 'awareness_profile') if pc.ranged is not None and pc.awareness is not None else None,
            (Skill.DEXTERITY, 'dexterity_profile') if pc.ranged is not None and pc.ranged.reload_hand_policy is not None else None)
    elif characteristic == 'fellowship':
        from towr.domain.pc_battlefield_musician_models import held_musician_source
        verbal = set() if scene is None else {row.skill for row in scene.distract_opportunities
            if row.actor_id == actor and state.round_state.round_number < row.round_number
                <= state.round_state.round_number+pc_potion_horizon(state)}
        skills = ((Skill.LEADERSHIP, 'leadership_profile') if pc.leadership is not None and
            (Skill.LEADERSHIP in verbal or held_musician_source(state, actor) is not None) else None,
            (Skill.CHARM, 'charm_profile') if pc.charm is not None and Skill.CHARM in verbal else None)
    else:
        return 0.0
    boosted = enhance_pc_definition(pc, characteristic)
    benefit = 0.0
    for option in skills:
        if option is None:
            continue
        skill, profile_name = option
        request = _pc_test(state, actor, pc_melee_action_id(state,actor)+':enhance:'+skill.value, skill)
        improved = replace(request, profile=getattr(boosted, profile_name))
        benefit = max(benefit, _distribution(request)[0]-_distribution(improved)[0])
    return benefit
