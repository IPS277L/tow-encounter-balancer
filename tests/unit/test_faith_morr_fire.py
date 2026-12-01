"""Prepared alternate Recover sources preserve the same protected body."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_extinguish import prepared,proof_for
from tests.unit.test_faith_morr_shared_protection import body_ledger
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_fire_models import MorrFireRecovery
from towr.domain.faith_morr_death_models import append_morr_mortality


class MorrFireRecoveryTests(TestCase):
    def test_actual_alternate_recover_removes_only_fire_and_cannot_repeat(self):
        state,actor=prepared(conditions=(Condition.ABLAZE,Condition.STAGGERED,Condition.PRONE))
        proof=proof_for(state,[1,1])
        before=state.participant(actor).injury
        receipt=MorrFireRecovery(actor,before,proof.result)
        after=append_morr_mortality(body_ledger(body=before,target=actor),receipt)
        self.assertFalse(after.state.conditions.has(Condition.ABLAZE))
        self.assertTrue(after.state.conditions.has(Condition.STAGGERED))
        self.assertTrue(after.state.conditions.has(Condition.PRONE))
        self.assertEqual(after.state.wounds,before.wounds)
        self.assertEqual(after.pending_causes,())
        self.assertFalse(after.dead)
        with self.assertRaises(ValueError):append_morr_mortality(after,receipt)
        with self.assertRaises(ValueError):replace(receipt,target_id='another-patient')
        forged=deepcopy(receipt)
        object.__setattr__(forged.state,'dead',True)
        with self.assertRaises(ValueError):append_morr_mortality(body_ledger(body=before,target=actor),forged)

    def test_failed_actual_test_preserves_fire_and_the_other_conditions(self):
        state,actor=prepared(conditions=(Condition.ABLAZE,Condition.STAGGERED))
        proof=proof_for(state,[10,10])
        before=state.participant(actor).injury
        receipt=MorrFireRecovery(actor,before,proof.result)
        after=append_morr_mortality(body_ledger(body=before,target=actor),receipt)
        self.assertEqual(after.state,before)
        self.assertTrue(after.state.conditions.has(Condition.ABLAZE))
