"""Prepared impact/Portal component boundaries, not complete native journals."""
from copy import copy, deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.portal_give_ground import paid_portal_retreat
from tests.unit.test_pc_give_ground import SufferWound
from towr.domain.condition_models import Condition, StaggerOutcome
from towr.domain.pc_give_ground_models import pc_attack_decisions
from towr.domain.pc_melee_result_models import PcAttackProof, build_pc_melee_attack
from towr.domain.pc_portal_give_ground_models import (
    build_pc_portal_give_ground, execute_pc_portal_give_ground,
)
from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
from towr.domain.test_models import _expected_initial_roll_parameters
from towr.domain.turn_models import CombatTurnStartRequest, CombatActionSlotRequest, CombatActionDeclaration, CombatActionKind, ActionSlotGrant
from towr.rules.attack_action_execution import execute_attack_action
from towr.rules.protection_preparation import prepare_protection
from towr.rules.turn_resolution import start_combat_turn, reserve_combat_action_slot


def prepared_retreat(paid, injury=None, *, after_effect=False):
    """The real K1 strike tests the continuation independently of earlier combat."""
    state = copy(paid)
    member = state.participant('pc')
    actual = member.injury if injury is None else injury
    object.__setattr__(state, 'party', tuple(replace(p, injury=replace(actual,
        conditions=actual.conditions.with_condition(Condition.STAGGERED))) if p.actor_id == 'pc' else p
        for p in state.party))
    clock = replace(state.round_state, active_turn=None, completed_turn_entity_ids=('ally', 'pc'))
    clock = start_combat_turn(CombatTurnStartRequest('prepared:npc:start', clock, 'minion1')).state
    clock = reserve_combat_action_slot(CombatActionSlotRequest('prepared:npc:slot', clock, 'minion1',
        CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.STANDARD)).state
    object.__setattr__(state, 'round_state', clock)
    intent = build_pc_attack_weapon_intent(state)
    request, protection = build_pc_melee_attack(state, weapon_intent=intent)
    if after_effect:
        from towr.domain.attack_models import ConditionAfterGiveGroundSpec
        from towr.domain.pc_mount_models import DEMIGRYPH_FEARSOME_RULE_ID
        request = replace(request, kernel_request=replace(request.kernel_request,
            attack=replace(request.kernel_request.attack, secondary_effects=(
                ConditionAfterGiveGroundSpec(Condition.BROKEN, DEMIGRYPH_FEARSOME_RULE_ID),))))
    attack = request.kernel_request.attack
    count = _expected_initial_roll_parameters(attack.attacker_test)[5]
    defend = _expected_initial_roll_parameters(attack.defender_test)[5]
    result = execute_attack_action(request, SequenceRandom((1,)*count+(10,)*defend),
        decisions=pc_attack_decisions(state, request, SufferWound()))
    if result.resolution.stagger is None or not result.resolution.stagger.gave_ground:
        raise AssertionError(('the source fixture must actually choose Give Ground', request.target_id,
            request.kernel_request.can_target_leave_zone, result.resolution.stagger,
            result.resolution.attack.outcome))
    proof = PcAttackProof(request, prepare_protection(protection), result, None, weapon_intent=intent)
    object.__setattr__(state, 'party', tuple(replace(p, injury=result.resolution.target_state)
        if p.actor_id == 'pc' else p for p in state.party))
    object.__setattr__(state, 'round_state', result.state)
    object.__setattr__(state, 'history', (*state.history, proof))
    object.__setattr__(state, 'pending', result.resolution.follow_ups)
    object.__setattr__(state, 'pending_actor_id', 'pc')
    return state


class PortalGiveGroundTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paid, cls.destination = paid_portal_retreat()

    def test_refused_first_line_keeps_original_strike_and_prices_prone_without_spending_limit(self):
        before = prepared_retreat(self.paid)
        request = build_pc_portal_give_ground(before)
        proof = execute_pc_portal_give_ground(request, SequenceRandom((10,10,10,1,1,1)))
        self.assertTrue(proof.segment.blocked)
        self.assertIsNone(proof.give_ground_result)
        self.assertIs(proof.fallback_result.stagger.outcome, StaggerOutcome.FELL_PRONE)
        self.assertFalse(proof.fallback_request.can_target_leave_zone)
        self.assertEqual(proof.battlefield, before.battlefield)
        self.assertEqual(proof.updates['round_state'] if 'round_state' in proof.updates else before.round_state, before.round_state)
        self.assertFalse(proof.battlefield.spatial.gave_ground_entity_ids)
        self.assertEqual(before.history[-1], proof.request.pending.producer)
        self.assertEqual(len(proof.segments), 1)
        altered = replace(proof.segment)
        altered.updates['battlefield'] = replace(altered.battlefield, spatial=replace(
            altered.battlefield.spatial, free_move_used_entity_ids=('pc',)))
        with self.assertRaisesRegex(ValueError, 'cached typed physical update|derived segment'):
            replace(proof, segment=altered)
        used = copy(before)
        for name, value in proof.updates.items(): object.__setattr__(used, name, value)
        object.__setattr__(used, 'history', (*before.history, proof))
        self.assertIsNone(build_pc_portal_give_ground(used))
        with self.assertRaises(ValueError): replace(request, source=used)

    def test_real_adjacent_prefix_finishes_give_ground_even_if_later_line_refuses(self):
        before = prepared_retreat(self.paid)
        proof = execute_pc_portal_give_ground(build_pc_portal_give_ground(before),
            SequenceRandom((1,1,1,10,10,10,10,10,10,1,1,1)))
        self.assertTrue(proof.segment.blocked)
        self.assertEqual(proof.segment.completed_zone_ids, (self.destination,))
        self.assertIsNotNone(proof.give_ground_result)
        self.assertIsNone(proof.fallback_result)
        self.assertEqual(proof.battlefield.spatial.gave_ground_entity_ids, ('pc',))
        self.assertEqual(proof.battlefield.spatial.free_move_used_entity_ids,
            before.battlefield.spatial.free_move_used_entity_ids)
        self.assertEqual(proof.updates['pending'], ())
        with self.assertRaises((ValueError, TypeError)):
            replace(proof, source=deepcopy(self.paid))

    def test_real_w14_price_requires_an_actual_moved_prefix_not_only_a_refused_test(self):
        from tests.unit.test_faith_morr_death import fixed_wound
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_injury
        body = fixed_wound(14, target_id='pc').state
        self.assertFalse(body.conditions.has(Condition.CRITICALLY_INJURED))
        for moved, dice in ((False, (10,10,10,1,1,1)),
                (True, (1,1,1,10,10,10,10,10,10,1,1,1))):
            with self.subTest(moved=moved):
                before = prepared_retreat(self.paid, body)
                proof = execute_pc_portal_give_ground(build_pc_portal_give_ground(before), SequenceRandom(dice))
                after = pc_actor_injury(MorrPhysicalView(before, proof.updates), 'pc')
                self.assertEqual(after.conditions.has(Condition.CRITICALLY_INJURED), moved)
                self.assertEqual(after.wounds, body.wounds)
                from towr.domain.injury_models import WoundConditionEffect, WoundEffectDuration
                expected_effects = (*body.active_wound_effects, WoundConditionEffect(
                    1, Condition.CRITICALLY_INJURED, WoundEffectDuration.UNTIL_TREATED)) if moved else body.active_wound_effects
                self.assertEqual(after.active_wound_effects, expected_effects)
                self.assertEqual(before.participant('pc').fate, self.paid.participant('pc').fate)
                if proof.fallback_request is not None:
                    self.assertFalse(proof.fallback_request.target_state.conditions.has(Condition.CRITICALLY_INJURED))

    def test_original_after_retreat_condition_waits_for_real_completed_retreat(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        for moved, dice in ((False, (10,10,10,1,1,1)),
                (True, (1,1,1,10,10,10,10,10,10,1,1,1))):
            with self.subTest(moved=moved):
                # The actual K1 typed property isolates continuation ordering;
                # this prepared phase is not an authored mounted native scene.
                before = prepared_retreat(self.paid, after_effect=True)
                proof = execute_pc_portal_give_ground(build_pc_portal_give_ground(before), SequenceRandom(dice))
                body = pc_actor_injury(MorrPhysicalView(before, proof.updates), 'pc')
                self.assertEqual(body.conditions.has(Condition.BROKEN), moved)
                self.assertEqual(bool(proof.after_give_ground_results), moved)
                self.assertFalse(proof.updates['pending'])

    def test_partial_same_zone_crossing_pays_movement_price_before_remaining_original_price(self):
        from tests.unit.test_faith_morr_death import fixed_wound
        paid, _ = paid_portal_retreat(first_crossing_at_origin=True)
        body = fixed_wound(14, target_id='pc').state
        before = prepared_retreat(paid, body)
        proof = execute_pc_portal_give_ground(build_pc_portal_give_ground(before),
            SequenceRandom((1,1,1,10,10,10,10,10,10,1,1,1)))
        self.assertTrue(proof.segment.blocked)
        self.assertIsNone(proof.give_ground_result)
        self.assertFalse(proof.battlefield.spatial.gave_ground_entity_ids)
        self.assertEqual(proof.battlefield.spatial.placement_for('pc').zone_id,
            before.battlefield.spatial.placement_for('pc').zone_id)
        self.assertNotEqual(proof.segment.sides, proof.request.segment.view.sides)
        self.assertTrue(proof.fallback_request.target_state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(proof.fallback_result.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(proof.fallback_result.state.conditions.has(Condition.PRONE))
        self.assertEqual(proof.fallback_result.state.wounds, body.wounds)

    def test_completed_retreat_into_actual_enemy_zone_keeps_its_broken_condition(self):
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        paid, destination=paid_portal_retreat(extra_enemy=True)
        before=prepared_retreat(paid)
        # A prepared current physical observation isolates the destination
        # enemy. The second actual NPC belongs to the complete source roster.
        object.__setattr__(before,'battlefield',with_actor_placement(before.battlefield,'minion2',destination))
        proof=execute_pc_portal_give_ground(build_pc_portal_give_ground(before),
            SequenceRandom((1,1,1,10,10,10,1,1,1,10,10,10)))
        self.assertTrue(proof.give_ground_result.entered_enemy_zone)
        self.assertFalse(proof.after_give_ground_results)
        self.assertTrue(pc_actor_injury(MorrPhysicalView(before,proof.updates),'pc').conditions.has(Condition.BROKEN))

    def test_completion_receipt_cannot_borrow_a_foreign_same_body_protection_or_battle(self):
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.faith_morr_portal_give_ground_models import (
            MorrPortalGiveGroundCompletion, MorrPortalGiveGroundConditions,
        )
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_actor_models import pc_actor_injury
        before=prepared_retreat(self.paid)
        proof=execute_pc_portal_give_ground(build_pc_portal_give_ground(before),
            SequenceRandom((10,10,10,1,1,1)))
        previous=pc_actor_injury(MorrPhysicalView(before,proof.segment.updates),'pc')
        with self.assertRaisesRegex(ValueError,'actual price Wound'):
            MorrPortalGiveGroundCompletion(proof,previous)
        receipt=MorrPortalGiveGroundConditions(proof,previous)
        # A true paid phase and a numerically identical body do not supply
        # an earlier Wound or the native phase's actual Morr protection.
        same_body=protection(previous,battle_id=before.source.id,target_id='pc')
        with self.assertRaisesRegex(ValueError,'actual preceding Morr protection'):
            append_morr_mortality(same_body,receipt)
        other_battle=protection(previous,battle_id='foreign:battle',target_id='pc')
        with self.assertRaisesRegex(ValueError,'canonical source or body'):
            append_morr_mortality(other_battle,receipt)

