"""A completed recorded Test consumes actual Wound10 next-Test sources once."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
from unittest import TestCase
import pickle

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_death import protection,fixed_wound
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_morr_test_models import MorrTestConsumption
from towr.domain.crushed_rib_test_models import CRUSHED_RIB_TEST_RULE_ID
from towr.domain.drained_test_models import DRAINED_TEST_PREPARATION_RULE_ID
from towr.domain.injury_models import WoundRestrictionEffect,WoundRestriction,WoundEffectDuration
from towr.domain.test_models import (
    TestRequest,TestProfile,InlineProfile,TestQuality,QualityModifier,DiceModifier,
)
from towr.rules.test_resolution import resolve_test,KeepAllFailures


def source(*,more_ribs=False,cancel=False,profile=None):
    ledger=protection();previous=None
    for index,total in enumerate((6,10,*((10,) if more_ribs else ()))):
        wound=fixed_wound(total,ledger.state,'wound:'+str(index),daily_wounds=ledger.daily_wounds,
            consumed=() if previous is None else previous.consumed_pending_ids)
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(wound));previous=wound
    qualities=tuple(QualityModifier(CRUSHED_RIB_TEST_RULE_ID,TestQuality.GRIM)
        for _ in range(2 if more_ribs else 1))
    if cancel:qualities+=(QualityModifier('authored:glorious',TestQuality.GLORIOUS),)
    request=TestRequest('hero:actual-test',TestProfile(2,5) if profile is None else profile,
        dice_modifiers=(DiceModifier(DRAINED_TEST_PREPARATION_RULE_ID,-1),),quality_modifiers=qualities)
    result=resolve_test(request,SequenceRandom((1,) if cancel else (1,10)))
    return ledger,request,result


def receipt(**kwargs):
    ledger,request,result=source(**kwargs)
    return ledger,MorrTestConsumption('hero',ledger.state,request,result)


class MorrTestConsumptionTests(TestCase):
    def test_actual_paid_prayer_wound_and_completed_grim_test_consume_only_the_next_test_restriction(self):
        ledger,actual=receipt()
        self.assertIs(actual.result.trace.quality,TestQuality.GRIM)
        self.assertEqual(actual.result.trace.initial_values,(1,))
        self.assertEqual(actual.result.trace.final_values,(10,))
        self.assertEqual(actual.source_id,actual.request.id+':wound-test-consumption')
        self.assertTrue(actual.state.conditions.has(Condition.DRAINED))
        self.assertEqual(actual.state.conditions,ledger.state.conditions)
        self.assertEqual(actual.state.wounds,ledger.state.wounds)
        self.assertEqual(actual.state.dead,ledger.state.dead)
        self.assertEqual(len(actual.state.active_wound_effects),len(ledger.state.active_wound_effects)-1)
        self.assertTrue(all(effect in ledger.state.active_wound_effects for effect in actual.state.active_wound_effects))
        self.assertFalse(any(type(effect) is WoundRestrictionEffect
            and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for effect in actual.state.active_wound_effects))
        self.assertEqual(pickle.loads(pickle.dumps(actual)),actual)
        with self.assertRaises(FrozenInstanceError):actual.target_id='other'

    def test_actual_glorious_cancellation_consumes_the_restriction_without_a_grim_reroll(self):
        _,actual=receipt(cancel=True)
        self.assertIs(actual.result.trace.quality,TestQuality.NORMAL)
        self.assertEqual(actual.result.trace.rerolls,())
        self.assertEqual(actual.state.conditions,actual.previous_state.conditions)
        self.assertFalse(any(type(effect) is WoundRestrictionEffect
            and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM for effect in actual.state.active_wound_effects))

    def test_multiple_actual_ribs_require_all_modifiers_and_consume_all_pending_sources_once(self):
        _,actual=receipt(more_ribs=True)
        self.assertEqual(len(actual.previous_state.active_wound_effects)-len(actual.state.active_wound_effects),2)
        request=replace(actual.request,quality_modifiers=actual.request.quality_modifiers[:1])
        result=resolve_test(request,SequenceRandom((1,10)))
        with self.assertRaises((ValueError,TypeError)):replace(actual,request=request,result=result)

    def test_inline_character_test_preserves_its_actual_pool_cap(self):
        _,actual=receipt(profile=InlineProfile(2,5,3))
        self.assertEqual(actual.result.trace.pool_cap,3)
        self.assertEqual(actual.request.profile,InlineProfile(2,5,3))

    def test_absent_or_non_wound10_restriction_cannot_be_consumed(self):
        ledger,actual=receipt()
        with self.assertRaises((ValueError,TypeError)):replace(actual,previous_state=actual.state)
        false_effect=WoundRestrictionEffect(1,WoundRestriction.NEXT_TEST_IS_GRIM,WoundEffectDuration.NEXT_TEST)
        wrong=replace(ledger.state,active_wound_effects=(*ledger.state.active_wound_effects,false_effect))
        with self.assertRaises((ValueError,TypeError)):replace(actual,previous_state=wrong)
        effect=next(effect for effect in ledger.state.active_wound_effects if type(effect) is WoundRestrictionEffect)
        wrong=replace(ledger.state,active_wound_effects=(*ledger.state.active_wound_effects,effect))
        with self.assertRaises((ValueError,TypeError)):replace(actual,previous_state=wrong)
        wrong=replace(ledger.state,active_wound_effects=tuple(replace(effect,duration=WoundEffectDuration.UNTIL_TREATED)
            if type(effect) is WoundRestrictionEffect else effect for effect in ledger.state.active_wound_effects))
        with self.assertRaises((ValueError,TypeError)):replace(actual,previous_state=wrong)

    def test_missing_extra_or_wrong_canonical_quality_modifiers_are_rejected(self):
        _,actual=receipt()
        for qualities in ((),actual.request.quality_modifiers*2,
                (QualityModifier(CRUSHED_RIB_TEST_RULE_ID,TestQuality.GLORIOUS),),
                (QualityModifier('authored:other-grim',TestQuality.GRIM),)):
            request=replace(actual.request,quality_modifiers=qualities)
            result=resolve_test(request,SequenceRandom((1,10)),decisions=KeepAllFailures())
            with self.subTest(qualities=qualities),self.assertRaises((ValueError,TypeError)):
                replace(actual,request=request,result=result)

    def test_recorded_test_cannot_be_missing_renamed_or_change_its_actual_roll(self):
        _,actual=receipt()
        invalid=(None,replace(actual.result,trace=replace(actual.result.trace,request_id='renamed')),
            replace(actual.result,trace=replace(actual.result.trace,final_values=(1,))),
            replace(actual.result,trace=replace(actual.result.trace,successes=1)),
            replace(actual.result,trace=replace(actual.result.trace,rerolls=())))
        for result in invalid:
            with self.subTest(result=result),self.assertRaises((ValueError,TypeError)):
                replace(actual,result=result)

    def test_cached_source_scalar_and_collection_types_are_readmitted(self):
        _,actual=receipt()
        invalid=deepcopy(actual);object.__setattr__(invalid.result.trace,'successes',False)
        with self.assertRaises((ValueError,TypeError)):replace(invalid)
        invalid=deepcopy(actual);object.__setattr__(invalid.previous_state.wounds[-1],'effect_resolved',1)
        with self.assertRaises((ValueError,TypeError)):replace(invalid)
        invalid=deepcopy(actual);object.__setattr__(invalid.request,'quality_modifiers',list(actual.request.quality_modifiers))
        with self.assertRaises((ValueError,TypeError)):replace(invalid)

    def test_ledger_binds_actor_actual_body_and_once_only_test_source(self):
        ledger,actual=receipt()
        after=append_morr_mortality(ledger,actual)
        self.assertEqual(after.state,actual.state)
        self.assertEqual(after.daily_wounds,ledger.daily_wounds)
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertEqual(after.terminal_wounds,ledger.terminal_wounds)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(after,actual)
        with self.assertRaises((ValueError,TypeError)):
            append_morr_mortality(ledger,replace(actual,target_id='foreign'))
        stale=replace(actual,previous_state=replace(actual.previous_state,
            conditions=actual.previous_state.conditions.with_condition(Condition.STAGGERED)))
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(ledger,stale)
        forged=deepcopy(actual);object.__setattr__(forged.state,'dead',True)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(ledger,forged)
