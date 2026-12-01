"""Only actual before-Wound/after-impact Conditions enter the shared body."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_morr_profile_harm import defeated
from towr.domain.attack_models import (
    AttackRequest,DamageImpactSpec,DamageProfile,ResilienceProfile,ProneBeforeGiveGroundSpec,ConditionOnHitSpec,
)
from towr.domain.condition_models import Condition,ConditionState,StaggerChoice
from towr.domain.faith_morr_attack_conditions_models import MorrAttackConditions,MorrAttackConditionsPhase
from towr.domain.injury_models import CharacterInjuryState,WoundDiceModifier
from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
from towr.domain.resolution_models import KernelAttackRequest,TargetInjuryPolicy
from towr.domain.test_models import TestProfile,TestRequest
from towr.rules.kernel import resolve_kernel_attack


def kernel(body=None,*,damage=7,effects=()):
    body=CharacterInjuryState() if body is None else body
    attack=AttackRequest('attack',TestRequest('attack:test',TestProfile(1,5)),None,
        DamageImpactSpec(DamageProfile(damage),ResilienceProfile(3)),True,False,secondary_effects=effects)
    return KernelAttackRequest('impact','hero',attack,TargetInjuryPolicy.PLAYER,body,False,False)


class FallProne:
    def choose_repeated_stagger(self,**_):return StaggerChoice.FALL_PRONE


class MorrAttackConditionsTests(TestCase):
    def test_first_stagger_and_recorded_fall_prone_do_not_add_a_wound(self):
        source=kernel(damage=0)
        result=resolve_kernel_attack(source,SequenceRandom((1,)))
        receipt=MorrAttackConditions(source,result,source.target_state,MorrAttackConditionsPhase.AFTER_IMPACT)
        self.assertEqual(receipt.state,result.target_state)
        self.assertTrue(receipt.state.conditions.has(Condition.STAGGERED))
        self.assertEqual(receipt.state.wounds,())
        source=kernel(receipt.state,damage=0)
        result=resolve_kernel_attack(source,SequenceRandom((1,)),decisions=FallProne())
        receipt=MorrAttackConditions(source,result,source.target_state,MorrAttackConditionsPhase.AFTER_IMPACT)
        self.assertTrue(receipt.state.conditions.has(Condition.PRONE))
        self.assertTrue(receipt.state.conditions.has(Condition.STAGGERED))
        self.assertEqual(receipt.state.wounds,())

    def test_character_early_prone_and_post_wound_drained_keep_the_actual_injury(self):
        effects=(ProneBeforeGiveGroundSpec('RULE-PROFILE-CREATURE-010:crushing-weight-prone'),
            ConditionOnHitSpec(Condition.DRAINED,'RULE-TEST:venom'))
        source=replace(kernel(effects=effects),wound_dice_modifiers=(WoundDiceModifier('RULE-TEST:extra-dice',2),))
        result=resolve_kernel_attack(source,SequenceRandom((1,8,8,8)))
        self.assertTrue(result.character_wound.state.dead)
        before=MorrAttackConditions(source,result,source.target_state,MorrAttackConditionsPhase.BEFORE_WOUND)
        self.assertTrue(before.state.conditions.has(Condition.PRONE))
        self.assertEqual(before.state.wounds,())
        self.assertFalse(before.state.dead)
        living=replace(result.character_wound.state,dead=False)
        after=MorrAttackConditions(source,result,living,MorrAttackConditionsPhase.AFTER_IMPACT)
        self.assertEqual(after.state.wounds,living.wounds)
        self.assertEqual(after.state.active_wound_effects,living.active_wound_effects)
        self.assertFalse(after.state.dead)
        self.assertTrue(after.state.conditions.has(Condition.DRAINED))
        self.assertTrue(after.state.conditions.has(Condition.PRONE))
        self.assertNotEqual(before.source_id,after.source_id)
        self.assertEqual(after.target_id,'hero')

    def test_profile_raw_wound_and_final_conditions_keep_defeat_and_clamped_hp(self):
        ledger=defeated()
        effects=(ProneBeforeGiveGroundSpec('RULE-PROFILE-CREATURE-010:crushing-weight-prone'),
            ConditionOnHitSpec(Condition.DRAINED,'RULE-TEST:venom'))
        base=kernel(effects=effects)
        source=replace(base,target_policy=TargetInjuryPolicy.MINION,target_state=ledger.state,
            living_profile_harm=MorrProfileHarmPermission(ledger,'impact:wound'))
        result=resolve_kernel_attack(source,SequenceRandom((1,)))
        before=MorrAttackConditions(source,result,ledger.state,MorrAttackConditionsPhase.BEFORE_WOUND)
        self.assertTrue(before.state.conditions.has(Condition.PRONE))
        self.assertFalse(before.state.conditions.has(Condition.DRAINED))
        after=MorrAttackConditions(source,result,result.profile_wound.state,MorrAttackConditionsPhase.AFTER_IMPACT)
        self.assertTrue(after.state.conditions.has(Condition.DRAINED))
        self.assertEqual(after.state.wounds,1)
        self.assertTrue(after.state.defeated)

    def test_changed_counts_conditions_source_and_types_are_rejected(self):
        source=kernel(damage=0)
        result=resolve_kernel_attack(source,SequenceRandom((1,)))
        receipt=MorrAttackConditions(source,result,source.target_state,MorrAttackConditionsPhase.AFTER_IMPACT)
        forged_result=replace(result,target_state=replace(result.target_state,
            conditions=result.target_state.conditions.with_condition(Condition.DRAINED)))
        for changes in ({'resolution':forged_result},{'phase':'after_impact'},
                {'kernel':replace(source,id='other')},{'state':CharacterInjuryState()},
                {'resolution':replace(result,attack=None)}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):
                replace(receipt,**changes)
        forged=deepcopy(source)
        object.__setattr__(forged.target_state,'dead',0)
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,kernel=forged)
        with self.assertRaises(ValueError):
            MorrAttackConditions(source,result,source.target_state,MorrAttackConditionsPhase.BEFORE_WOUND)

    def test_character_pending_roll_cannot_borrow_another_wound_source(self):
        source=kernel()
        result=resolve_kernel_attack(source,SequenceRandom((1,2,3,4)))
        changed=deepcopy(result)
        object.__setattr__(changed.pending_character_wound.source_request,'target_id','foreign')
        with self.assertRaises((TypeError,ValueError)):
            MorrAttackConditions(source,changed,source.target_state,MorrAttackConditionsPhase.BEFORE_WOUND)
