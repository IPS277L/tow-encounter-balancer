"""Actual successful opposition and optional, once-per-round physical retreat."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.unit.test_talent_actor_source import npc,paid_talent
from tests.integration.test_familiar_combatant_native import native_prefix
from tests.integration.test_casting_window_native import PrefixDice
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_feigned_flight_models import PcFeignedFlightProof,feigned_flight_trigger,execute_pc_feigned_flight
from towr.domain.pc_melee_result_models import PcMeleeStep,PcAttackProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.engine.pc_melee_runner import complete_pc_melee_step


def scene():
    source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
    enemy=replace(npc(),talents=(paid_talent(TalentId.FEIGNED_FLIGHT),)).participant('minion1')
    return replace(source,enemies=(enemy,),battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG),
        facts=replace(source.facts,can_leave_zone=True,outnumbering_bonus_approved=False))


def raw(step):
    from towr.domain.pc_faith_combat_models import PcFaithCombatProof
    return step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof


class FeignedFlightNativeTests(TestCase):
    def test_two_failed_tests_do_not_count_as_successful_opposition(self):
        rows=native_prefix(scene(),PrefixDice(()),
            predicate=lambda step:type(raw(step)) is PcAttackProof)
        step=rows[-1]
        result=raw(step).execution.resolution.attack
        self.assertFalse(result.attacker_test.succeeded)
        self.assertFalse(result.defender_test.succeeded)
        self.assertIsNone(feigned_flight_trigger(step.state))
        self.assertIsNone(execute_pc_feigned_flight(step.state,PrefixDice(())))

    def test_a_lost_opposition_does_not_open_a_retreat_window(self):
        rows=native_prefix(scene(),PrefixDice((1,1,1,10,10,10)),
            predicate=lambda step:type(raw(step)) is PcAttackProof)
        step=rows[-1]
        self.assertFalse(raw(step).execution.resolution.attack.defender_test.succeeded)
        self.assertIsNone(feigned_flight_trigger(step.state))

    def test_generated_target_really_retreats_after_successful_defence_without_a_stagger_price(self):
        rows=native_prefix(scene(),PrefixDice((10,10,10,1,1,1)),
            predicate=lambda step:type(step.proof) is PcFeignedFlightProof)
        step=rows[-1];proof=step.proof
        self.assertTrue(proof.retreat)
        self.assertIsNotNone(proof.ground)
        self.assertEqual(step.state.round_state,step.source.round_state)
        self.assertEqual(step.state.pending,())
        self.assertFalse(step.state.faith_actors)
        self.assertEqual(step.state.faith_combat_steps,())
        self.assertIsNone(step.state.pending_wound)
        self.assertEqual(step.state.enemy('minion1').state.injury.wounds,0)
        self.assertNotEqual(proof.battlefield.spatial.placement_for('minion1').zone_id,
            step.source.battlefield.spatial.placement_for('minion1').zone_id)
        self.assertEqual(proof.battlefield.spatial.gave_ground_entity_ids,('minion1',))
        self.assertEqual(proof.battlefield.spatial.free_move_used_entity_ids,
            step.source.battlefield.spatial.free_move_used_entity_ids)
        from towr.domain.pc_give_ground_models import pc_give_ground_context
        self.assertFalse(pc_give_ground_context(step.state,proof.actor_id,proof.attack.request.actor_id).can_leave)
        self.assertIsNone(feigned_flight_trigger(step.state))
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(step.state,step.proof)
        with self.assertRaises((ValueError,TypeError)):replace(proof,attack_index=proof.attack_index-1)
        with self.assertRaises((ValueError,TypeError)):replace(proof,segment=None)
        from towr.engine.pc_turn_completion import resolve_pc_turn_end
        # A caller cannot silently skip a live optional reaction by ending the
        # attacker's turn. A recorded decline is required as well as a retreat.
        with self.assertRaises((ValueError,TypeError)):
            complete_pc_melee_step(step.source,resolve_pc_turn_end(step.source,PrefixDice(()),None))

    def test_explicit_decline_records_the_same_window_without_spending_movement(self):
        rows=native_prefix(scene(),PrefixDice((10,10,10,1,1,1)),
            predicate=lambda step:type(step.proof) is PcFeignedFlightProof)
        before=rows[-1].source
        proof=execute_pc_feigned_flight(before,PrefixDice(()),retreat=False)
        after=complete_pc_melee_step(before,proof).state
        self.assertFalse(proof.retreat)
        self.assertIsNone(proof.ground)
        self.assertEqual(after.battlefield,before.battlefield)
        self.assertEqual(after.round_state,before.round_state)
        self.assertIsNone(feigned_flight_trigger(after))
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(after,proof)
