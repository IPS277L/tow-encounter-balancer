"""A genuine completed MISS can add only its unpaid first Staggered."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.unit.test_faith_morr_shared_protection import body_ledger
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_miss_models import MorrMissStagger
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class _Misses:
    def randint(self,minimum,maximum):return maximum


class MorrMissStaggerTests(TestCase):
    def test_recorded_miss_changes_only_its_actor_and_cannot_be_replayed(self):
        source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
        result=run_pc_melee_scenario(source,_Misses())
        actor=source.pc_activation_order[0]
        attack=next(step for step in result.steps
            if type(step.proof) is PcAttackProof and step.proof.request.actor_id==actor)
        body=attack.state.participant(actor).injury
        receipt=MorrMissStagger(attack.proof.request,attack.proof.execution,body)
        after=append_morr_mortality(body_ledger(body=body,target=actor),receipt)
        self.assertEqual(after.state.wounds,body.wounds)
        self.assertEqual(after.state.active_wound_effects,body.active_wound_effects)
        self.assertTrue(after.state.conditions.has(Condition.STAGGERED))
        self.assertFalse(after.dead)
        self.assertEqual(after.pending_causes,())
        with self.assertRaises(ValueError):append_morr_mortality(after,receipt)
        with self.assertRaises(ValueError):replace(receipt,previous_state=after.state)
