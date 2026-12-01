"""A genuine no-Wound Hazard pays repeated Stagger before its later Conditions."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_hazard_profile_mortality import native_profile_hazard_before
from tests.integration.test_pc_morr_combat import Constant, commit
from towr.domain.condition_models import Condition, StaggerChoice
from towr.domain.faith_morr_hazard_models import MorrHazardProfileWound
from towr.domain.faith_morr_hazard_price_models import MorrHazardPriceWound
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof
from towr.domain.pc_falling_models import PcFallingProof, expected_pc_falling_request, falling_hazard_request
from towr.domain.pc_hazard_stagger_models import (
    PcHazardConditionsProof, expected_pc_hazard_conditions, expected_pc_hazard_profile_ack,
    pc_hazard_stagger_request, pending_pc_hazard_stagger, resolve_pc_hazard_stagger,
)
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test


class HazardRepeatedProfileNativeTests(TestCase):
    def test_actual_repeated_stagger_wound_defers_death_and_later_condition_until_ack(self):
        initial, before = native_profile_hazard_before(repeated=True)
        injury = pc_actor_injury(before, 'minion1')
        self.assertTrue(injury.conditions.has(Condition.PRONE))
        self.assertTrue(injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(injury.conditions.has(Condition.BLINDED))
        self.assertEqual(injury.wounds, 0)
        request = expected_pc_falling_request(before)
        self.assertFalse(request.exposure.inflicts_wound)
        self.assertEqual(request.exposure.failure_conditions, (Condition.STAGGERED, Condition.BLINDED))
        test = resolve_test(request.avoidance_test, Constant(10))
        result = resolve_hazard(falling_hazard_request(request, test), SequenceRandom(()))
        self.assertIsNone(result.profile_wound)
        hazard = PcFallingProof(request, test, result)
        phased = commit(before, hazard)
        self.assertEqual(pc_actor_injury(phased, 'minion1'), injury)
        ledger = next(row for row in phased.morr_protections if row.target_id == 'minion1')
        self.assertEqual(ledger.pending_causes, ())
        self.assertFalse(any(type(row) is MorrHazardProfileWound for row in ledger.entries))
        price_request = pc_hazard_stagger_request(phased)
        self.assertEqual(price_request.target_state, injury)
        self.assertFalse(price_request.can_target_leave_zone)
        price = resolve_pc_hazard_stagger(phased, SequenceRandom(()), _Decisions())
        self.assertEqual(price.result.stagger.allowed_choices, (StaggerChoice.SUFFER_WOUND,))
        self.assertIs(price.result.stagger.selected_choice, StaggerChoice.SUFFER_WOUND)
        self.assertFalse(price.result.stagger.gave_ground)
        self.assertEqual(price.result.profile_wound.wounds_inflicted, 1)
        self.assertFalse(price.result.state.conditions.has(Condition.BLINDED))
        with self.assertRaises((TypeError, ValueError)):
            replace(price, source=initial)
        priced = PcMeleeStep(phased, price).state
        ledger = next(row for row in priced.morr_protections if row.target_id == 'minion1')
        receipt, = (row for row in ledger.entries if type(row) is MorrHazardPriceWound)
        self.assertIs(receipt.proof, price)
        self.assertEqual(receipt.request.target_id, 'minion1')
        self.assertIs(receipt.disposition, NpcDefeatDisposition.KILLED)
        self.assertTrue(receipt.fatal)
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes), 1)
        self.assertEqual(ledger.pending_causes[0].cause_key, receipt.cause_key)
        self.assertEqual(pc_actor_injury(priced, 'minion1').wounds, 1)
        self.assertFalse(pc_actor_injury(priced, 'minion1').conditions.has(Condition.STAGGERED))
        self.assertFalse(pc_actor_injury(priced, 'minion1').conditions.has(Condition.BLINDED))
        self.assertIsNone(expected_pc_hazard_conditions(priced))
        with self.assertRaises((TypeError, ValueError)):
            PcHazardConditionsProof(priced, price.id)
        ack = expected_pc_hazard_profile_ack(priced)
        self.assertIsNotNone(ack)
        acknowledged = PcMeleeStep(priced, ack).state
        self.assertEqual(acknowledged.pending, ())
        self.assertIsNone(acknowledged.pending_actor_id)
        self.assertFalse(pc_actor_injury(acknowledged, 'minion1').conditions.has(Condition.BLINDED))
        tail = expected_pc_hazard_conditions(acknowledged)
        self.assertIsNotNone(tail)
        after = PcMeleeStep(acknowledged, tail).state
        ledger = next(row for row in after.morr_protections if row.target_id == 'minion1')
        self.assertEqual(pc_actor_injury(after, 'minion1').wounds, 1)
        self.assertTrue(pc_actor_injury(after, 'minion1').conditions.has(Condition.BLINDED))
        self.assertFalse(pc_actor_injury(after, 'minion1').conditions.has(Condition.STAGGERED))
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes), 1)
        self.assertIsNone(pending_pc_hazard_stagger(after))
        self.assertIsNone(expected_pc_hazard_profile_ack(after))
        self.assertIsNone(expected_pc_hazard_conditions(after))
        self.assertEqual(after.participant('pc').fate, before.participant('pc').fate)
        self.assertEqual(sum(type(row) is PcAttackProof for row in after.history),
            sum(type(row) is PcAttackProof for row in before.history))
        for preceding, proof in ((priced, price), (acknowledged, ack), (after, tail)):
            with self.subTest(proof=type(proof).__name__), self.assertRaises((TypeError, ValueError)):
                PcMeleeStep(preceding, proof)
        observation = PcFaithGmConsciousnessProof(
            FaithConsciousnessFact('gm:price-priest-now-unconscious', 'minion1', False),
            after.source.battlefield.faith_context.gm_confirmation_id, len(after.history))
        ended = PcMeleeStep(after, observation).state
        final = next(row for row in ended.morr_protections if row.target_id == 'minion1')
        self.assertTrue(final.dead)
        self.assertFalse(final.current_contact.active)
        self.assertEqual(pc_actor_injury(ended, 'minion1').wounds, 1)
        with self.assertRaises((TypeError, ValueError)):
            PcMeleeStep(ended, observation)
