"""Printed priest abilities and actual native action/accepted Wound (GM1.1 VII124–125)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_npc_psychology_native import attacks, attack_rules
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_innate_priest_models import PcInnateSigmarProof, PcInnateBeaconProof
from towr.domain.pc_melee_result_models import PcWoundCompletionProof, pc_melee_proof_event
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.faith_ulric_favour_models import ULRIC_NEXT_MELEE_RULE_ID


def priest_battle(ability, *, count=1, rounds=1, wounds=False):
    source = magic_battle('sword', count=count, rounds=rounds, pc_ws=6, npc_ws=1,
        npc_toughness=1 if wounds else 20, pc_strength=8 if wounds else 1)
    member = source.enemies[-1]
    priest = replace(member.definition.generated_components,
        injury_policy=TargetInjuryPolicy.CHAMPION, reason=4, willpower=5,
        support=NpcSupportSource('gm:priest', **{ability: True}))
    return replace(source, enemies=(*source.enemies[:-1],priest.participant(member.state.actor_id)))


class InnatePriestTests(PcPreparedAssertions, TestCase):
    def test_sigmar_free_once_before_own_attack(self):
        source=priest_battle('sigmars_favour', rounds=2)
        result=run_native(self,source,Constant(1))
        proofs=tuple(pc_melee_proof_event(step.proof) for step in result.steps)
        recovery,=tuple(row for row in proofs if type(row) is PcInnateSigmarProof)
        self.assertTrue(recovery.previous_injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(recovery.injury.conditions.has(Condition.STAGGERED))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_beacon_paid_willpower_removes_actual_ally_stagger(self):
        source=priest_battle('beacon_of_righteous_virtue',count=2)
        result=run_native(self,source,Constant(1))
        recovery,=tuple(event for step in result.steps
            if type(event:=pc_melee_proof_event(step.proof)) is PcInnateBeaconProof)
        self.assertEqual(recovery.actor_id,source.enemy_activation_order[1])
        self.assertGreater(recovery.execution.test_result.effective_successes,0)
        self.assertIn(source.enemy_activation_order[0],recovery.staggered_removed)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_ulric_accepted_wound_provides_next_melee_glorious(self):
        source=priest_battle('ulrics_favour',wounds=True)
        result=run_native(self,source,Constant(1))
        self.assertTrue(any(type(pc_melee_proof_event(step.proof)) is PcWoundCompletionProof for step in result.steps))
        strike,=attacks(result,source.enemy_activation_order[0])
        self.assertIn(ULRIC_NEXT_MELEE_RULE_ID,attack_rules(strike))
        self.assert_same(source,factory=lambda _:Constant(1))
