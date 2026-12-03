"""Finite trait body witnesses replay their actual existing canonical owners."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from towr.domain.condition_models import Condition
from towr.domain.faith_morr_npc_effect_models import MorrNpcTraitBody,npc_trait_body_types
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
from towr.domain.pc_flagellant_models import PcFlagellantMissWoundProof,PcNpcRecoverProof
from towr.domain.pc_generated_talents import PcDefensiveStanceProof
from towr.domain.pc_warped_form_models import PcWarpedFormActivationProof


class NpcTraitWitnessTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.unit.test_pc_combat_talent_execution import stance_result
        from tests.unit.test_m47_pc_flagellant_execution import scene as flag_scene,execute as flag_execute
        from tests.unit.test_m48_pc_warped_form_execution import scene as wolf_scene,execute as wolf_execute,SINGLE
        _,stance=stance_result()
        flag=flag_execute(flag_scene(rounds=2),[10]*3+[1]*3+[10]*3+[1]*3+[10]*3+[1]*3)
        rage=wolf_execute(replace(wolf_scene(),npc_blood_rage_actor_ids=('skin_wolf1',)),
            [1]*3+[10]*4+[1]*6+[10]*3+[1])
        heal=wolf_execute(wolf_scene(),SINGLE)
        cls.steps=tuple(step for result in (stance,flag,rage,heal) for step in result.steps
            if type(step.proof) in npc_trait_body_types())

    def test_all_five_closed_owners_retain_the_literal_body_without_new_rolls(self):
        self.assertEqual({type(step.proof) for step in self.steps},set(npc_trait_body_types()))
        for step in self.steps:
            with self.subTest(kind=type(step.proof).__name__):
                original=deepcopy(step.source)
                receipt=MorrNpcTraitBody(step.source,step.proof)
                self.assertEqual(receipt.previous_state,pc_actor_injury(step.source,receipt.target_id))
                self.assertEqual(receipt.state,pc_actor_injury(step.state,receipt.target_id))
                self.assertEqual(step.source,original)
                self.assertEqual(replace(receipt),receipt)
                if type(step.proof) is PcDefensiveStanceProof:
                    self.assertTrue(receipt.previous_state.conditions.has(Condition.STAGGERED))
                    self.assertFalse(receipt.state.conditions.has(Condition.STAGGERED))
                elif type(step.proof) is PcNpcBloodRageProof:
                    self.assertTrue(receipt.state.conditions.has(Condition.STAGGERED))
                elif type(step.proof) is PcFlagellantMissWoundProof:
                    self.assertEqual((receipt.previous_state.wounds,receipt.state.wounds),(0,1))
                elif type(step.proof) in (PcNpcRecoverProof,PcWarpedFormActivationProof):
                    self.assertEqual((receipt.previous_state.wounds,receipt.state.wounds),(1,0))

    def test_alias_or_changed_canonical_trait_cannot_supply_a_replacement_body(self):
        step=next(step for step in self.steps if type(step.proof) is PcWarpedFormActivationProof)
        with self.assertRaises((ValueError,TypeError)):
            MorrNpcTraitBody(step.source,replace(step.proof,activation_id='foreign'))
        with self.assertRaises((ValueError,TypeError)):
            MorrNpcTraitBody(step.source,replace(step.proof,injury=step.proof.previous_injury))
