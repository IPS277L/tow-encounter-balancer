"""Paid Portal, genuine Close miss, actual repeated-Stagger strike and retreat."""
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.portal_give_ground import paid_portal_retreat
from tests.integration.test_pc_morr_combat import finish_turn, start_attack, strike
from tests.integration.test_pc_world_prayers import miss_turn
from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import PcMeleeStep
from towr.domain.pc_portal_give_ground_models import build_pc_portal_give_ground, execute_pc_portal_give_ground
from towr.domain.resolution_models import GiveGroundRequest


def pending_native_retreat(*, fate=0):
    before, destination = paid_portal_retreat(lines=1,fate=fate)
    before = miss_turn(finish_turn(before))
    if not before.participant('pc').injury.conditions.has(Condition.STAGGERED):
        raise AssertionError('the real Close miss must establish the first Staggered source')
    before = strike(start_attack(before))
    if not before.pending or type(before.pending[0]) is not GiveGroundRequest:
        raise AssertionError('the real following strike must choose Give Ground')
    return before, destination


class PcPortalGiveGroundNativeTests(TestCase):
    def test_refused_real_retreat_pays_prone_without_another_strike_or_successful_limit(self):
        before, _ = pending_native_retreat(fate=2)
        proof = execute_pc_portal_give_ground(build_pc_portal_give_ground(before),
            SequenceRandom((10,10,10,10,10,10,1,1,1)))
        after = PcMeleeStep(before, proof).state
        self.assertTrue(proof.segment.blocked)
        self.assertIsNone(proof.give_ground_result)
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertEqual(after.participant('pc').injury.wounds, before.participant('pc').injury.wounds)
        self.assertEqual(after.battlefield, before.battlefield)
        self.assertFalse(after.battlefield.spatial.gave_ground_entity_ids)
        self.assertEqual(after.round_state, before.round_state)
        self.assertEqual(len(proof.fate_spends),1)
        spend=proof.fate_spends[0]
        self.assertEqual(spend.previous_state,before.participant('pc').fate)
        self.assertEqual(after.participant('pc').fate,spend.state)
        self.assertEqual(spend.state.remaining_spends,before.participant('pc').fate.remaining_spends-1)
        self.assertEqual(after.history[:-1], before.history)
        self.assertFalse(after.pending)
        self.assertIsNone(after.pending_wound)
        with self.assertRaises((ValueError, TypeError)):
            PcMeleeStep(after, proof)

    def test_successful_real_retreat_preserves_action_clock_and_owns_only_one_give_ground(self):
        before, destination = pending_native_retreat()
        proof = execute_pc_portal_give_ground(build_pc_portal_give_ground(before),
            SequenceRandom((1,1,1,10,10,10)))
        after = PcMeleeStep(before, proof).state
        self.assertFalse(proof.segment.blocked)
        self.assertIsNotNone(proof.give_ground_result)
        self.assertIsNone(proof.fallback_result)
        self.assertEqual(after.battlefield.spatial.placement_for('pc').zone_id, destination)
        self.assertEqual(after.battlefield.spatial.gave_ground_entity_ids, ('pc',))
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,
            before.battlefield.spatial.free_move_used_entity_ids)
        self.assertEqual(after.round_state, before.round_state)
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertFalse(after.pending)
        with self.assertRaises((ValueError, TypeError)):
            PcMeleeStep(after, proof)
