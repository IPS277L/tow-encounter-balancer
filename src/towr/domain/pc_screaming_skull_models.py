"""Declared orders and attacks against physical Screaming Skulls, PG VIII173."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.attack_models import AttackOutcome, AttackRequest, AttackResult, DamageImpactSpec, DamageProfile
from towr.domain.condition_models import Condition
from towr.domain.pc_necromancy_item_models import (
    SKULL, SKULL_RULE_ID, PcLiveNecromancyItem, PcSkullOrder, PcSkullStrike, live_necromancy_items,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.reload_models import ReloadableWeaponState
from towr.domain.test_models import InlineProfile, Skill, TestRequest, TestResult
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline


@dataclass(frozen=True, slots=True)
class PcSkullAttackProof:
    order: PcSkullOrder
    item: PcLiveNecromancyItem
    request: AttackRequest
    result: AttackResult
    decline: PcFateDecline | None
    defender_glorious: FateGloriousSpendResult | None

    @property
    def id(self):
        return self.request.id

    @property
    def destroyed(self):
        return self.result.outcome is AttackOutcome.HIT


@dataclass(frozen=True, slots=True)
class PcSkullBreakProof:
    offer: PcSkullStrike
    item: PcLiveNecromancyItem
    test: TestRequest
    result: TestResult
    decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None
    weapon_id: str | None
    previous_reload: ReloadableWeaponState | None
    reload: ReloadableWeaponState | None
    receipt: ActionExecutionReceipt
    ammunition_rule_id: str | None

    @property
    def actor_id(self):
        return self.offer.actor_id

    @property
    def id(self):
        return self.receipt.id

    @property
    def destroyed(self):
        return self.result.effective_successes > 0


@dataclass(frozen=True, slots=True)
class SkullPosition:
    zone_id: str


def _skull_turn(state, *, strike):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not (scene.skull_strikes if strike else scene.skull_orders)
            or turn is None or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    from towr.domain.pc_actor_models import pc_combatant_actor_ids, pc_actor_injury
    from towr.domain.pc_apparition_models import apparition_fleeing
    from towr.domain.pc_broken_battlefield_models import pc_broken_must_leave_zone, pc_broken_turn_blocked
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    from towr.domain.pc_pit_of_despair_models import pit_burial

    actor = turn.actor_id
    if (actor not in pc_combatant_actor_ids(state) or not state.live_party or not state.live_enemies
            or apparition_fleeing(state, actor) or active_bilocation_channel(state) is not None
            or not returned_body_allows_actions(state, actor)):
        return None
    conditions = pc_actor_injury(state, actor).conditions
    if conditions.has(Condition.DEFENCELESS) or conditions.has(Condition.BROKEN) and (
            pc_broken_must_leave_zone(state, actor) or pc_broken_turn_blocked(state)):
        return None
    if strike and (conditions.has(Condition.BROKEN) or pit_burial(state, actor) is not None
            or turn.action_slots and (turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.ATTACK)):
        return None
    return turn


def _skull_order_target(state):
    turn = _skull_turn(state, strike=False)
    if turn is None:
        return None
    from towr.domain.pc_actor_models import pc_opponent_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_bilocation_combat import (
        physical_spell_targets, bilocation_targets_by_placement, bilocation_body_view,
    )
    from towr.domain.pc_scene_feature_models import scene_attack_visibility

    actor = turn.actor_id
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state, actor):
        return None
    order = next((row for row in state.source.battlefield.skull_orders if row.caster_id == actor
        and row.round_number == state.round_state.round_number), None)
    if order is None or any(type(proof) is PcSkullAttackProof and proof.order == order for proof in state.history):
        return None
    item = next((row for row in live_necromancy_items(state, SKULL)
        if row.item_id == order.skull_id and row.caster_id == actor), None)
    if item is None or order.target_id not in pc_opponent_ids(state, actor):
        return None
    bodies = bilocation_targets_by_placement(state)
    for placement in physical_spell_targets(state,(order.target_id,),origin=actor,reachable=True):
        if battlefield_range(state.battlefield,actor,placement) is RangedWeaponRange.EXTREME:
            continue
        body = bodies.get(placement)
        view = state if body is None else bilocation_body_view(state,body)
        sight = scene_attack_visibility(view,actor,order.target_id,Skill.SHOOTING)
        if sight.visible or sight.known_column_shot:
            return (order,item,sight),body
    return None


def expected_skull_bilocation_focus(state):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target

    choice = _skull_order_target(state)
    return None if choice is None else focus_for_bilocation_target(state,choice[1])


def selected_skull_order(state):
    from towr.domain.pc_bilocation_combat import focus_for_bilocation_target

    choice = _skull_order_target(state)
    if choice is None or focus_for_bilocation_target(state,choice[1]) is not None:
        return None
    return choice[0]


def prepare_skull_attack(state, selected):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_generated_equipment import npc_protection_test
    from towr.domain.pc_generated_ranged_advice import pc_shooting_protection
    from towr.domain.pc_magic_models import _magic_resilience
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_musician_effect_models import pc_attack_tie_break
    from towr.domain.pc_opening_models import pc_protection_aware
    from towr.domain.test_models import QualityModifier, TestQuality

    order, _, sight = selected
    actor, target = order.caster_id, order.target_id
    identifier = pc_melee_action_id(state, actor) + ':screaming-skull'
    quality = (QualityModifier(SKULL_RULE_ID + ':known-shot', TestQuality.GRIM),) if sight.known_column_shot else ()
    attack = TestRequest(identifier + ':attack', InlineProfile(3, 3), sight.modifiers, quality)
    from towr.domain.pc_platter_models import platter_attack_test
    from towr.domain.pc_npc_psychology_models import npc_psychology_attack_test
    attack = npc_psychology_attack_test(state,target,attack)
    attack = platter_attack_test(state,actor,target,attack)
    skill = protection = None
    if not pc_actor_injury(state, target).conditions.has(Condition.DEFENCELESS):
        if target in state.source.pc_activation_order:
            skill, protection = pc_shooting_protection(state, target, actor, identifier + ':protection')
        else:
            profile, protection = npc_protection_test(state, target, actor, identifier + ':protection',
                attack_skill=Skill.SHOOTING)
            skill = profile.skill
        if not pc_protection_aware(state, actor, target, skill):
            skill = protection = None
    impact = DamageImpactSpec(DamageProfile(6), _magic_resilience(state, target), magical_source=True)
    return AttackRequest(identifier, attack, protection, impact, False, False,
        tie_break=pc_attack_tie_break(state, actor, target, attack_skill=Skill.SHOOTING, protection_skill=skill)), skill


def project_skull_attack(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_bilocation_combat import freeze_bilocation_spell_tasks
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_fire_spell_models import spell_damage_after_fire_ward
    from towr.domain.pc_magic_models import PcMagicPending, PcMagicTask, PcMagicTaskKind, consume_magic_modifiers
    from towr.rules.attack_resolution import _resolve_attack_after_tests

    selected = selected_skull_order(state)
    if selected is None:
        raise ValueError('Screaming Skull requires its actual live skull and unused own-turn order')
    order, item, _ = selected
    request, skill = prepare_skull_attack(state, selected)
    updates = {}
    if request.defender_test is not None:
        test = project_distract_test(state, updates, order.target_id, skill, request.defender_test,
            proof.result.defender_test, proof.decline, proof.defender_glorious)
        request = replace(request, defender_test=test)
    elif proof.decline is not None or proof.defender_glorious is not None:
        raise ValueError('unopposed Skull Bash cannot spend Fate for Protection')
    result = _resolve_attack_after_tests(request, proof.result.attacker_test, proof.result.defender_test)
    _same(proof, PcSkullAttackProof(order, item, request, result, proof.decline, proof.defender_glorious),
        'Skull Bash changed its order, target, Tests or attack outcome')
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers, proof)
    if result.outcome is AttackOutcome.HIT:
        target = order.target_id
        damage = spell_damage_after_fire_ward(state, SKULL, target, result.damage)
        tasks = [PcMagicTask(proof.id + ':ablaze', PcMagicTaskKind.SPELL_CONDITION, target,
            spell_condition=Condition.ABLAZE, spell_condition_rule_id=SKULL_RULE_ID, fire_hazard_rating=2)]
        if damage:
            tasks.append(PcMagicTask(proof.id + ':damage', PcMagicTaskKind.DAMAGE, target, damage))
        updates['magic_pending'] = PcMagicPending(order.caster_id, proof.id,
            freeze_bilocation_spell_tasks(state, tuple(tasks)))
    return updates


def committed_skull_hit(state, task):
    phase = state.magic_pending
    if phase is None or task.id != phase.source_id + ':damage':
        return None
    return next((proof for proof in reversed(state.history) if type(proof) is PcSkullAttackProof
        and proof.id == phase.source_id and proof.destroyed and proof.order.target_id == task.target_id), None)


def selected_skull_strike(state):
    turn = _skull_turn(state, strike=True)
    if turn is None:
        return None
    from towr.domain.pc_spatial_illusion_models import scene_target_attack_use, scene_target_visible

    actor = turn.actor_id
    offer = next((row for row in state.source.battlefield.skull_strikes if row.actor_id == actor
        and row.round_number == state.round_state.round_number), None)
    if offer is None or any(type(proof) is PcSkullBreakProof and proof.offer == offer for proof in state.history):
        return None
    item = next((row for row in live_necromancy_items(state, SKULL)
        if row.item_id == offer.skull_id), None)
    if item is None:
        return None
    placement = next((row for row in state.battlefield.spatial.placements if row.entity_id == item.caster_id), None)
    if placement is None:
        return None
    position = SkullPosition(placement.zone_id)
    use = scene_target_attack_use(state, actor, position) if scene_target_visible(state, actor, position) else None
    return None if use is None else (offer, item, position, use)


def skull_strike_test(state, selected):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_spatial_illusion_models import scene_target_attack_test

    offer, _, position, use = selected
    identifier = pc_melee_action_id(state, offer.actor_id) + ':skull-strike'
    return scene_target_attack_test(state, offer.actor_id, position, use, identifier)


def complete_skull_strike(state, selected, test, result, decline, glorious):
    from towr.domain.pc_spatial_illusion_models import scene_target_attack_resources

    offer, item, _, use = selected
    previous, current, receipt, ammunition = scene_target_attack_resources(
        state, offer.actor_id, use, test, SKULL_RULE_ID, test.id + ':execute')
    return PcSkullBreakProof(offer, item, test, result, decline, glorious, use.primary_item_id,
        previous, current, receipt, ammunition)


def project_skull_strike(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_spatial_illusion_models import apply_scene_target_attack

    selected = selected_skull_strike(state)
    if selected is None:
        raise ValueError('Screaming Skull strike requires an available physical target and declared attack')
    offer, _, _, use = selected
    updates = {}
    test = project_distract_test(state, updates, offer.actor_id, use.skill, skull_strike_test(state, selected),
        proof.result, proof.decline, proof.glorious, action=CombatActionKind.ATTACK,
        hands=use.used_hands, allow_honour=False)
    _same(proof, complete_skull_strike(state, selected, test, proof.result, proof.decline, proof.glorious),
        'Screaming Skull strike changed its Test, action or resources')
    return apply_scene_target_attack(state, updates, offer.actor_id, use, proof)
