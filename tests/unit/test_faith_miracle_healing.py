"""Selected Miracle recovery and real loss sources, without native admission."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_healing_prayer_models import _heal
from towr.domain.faith_miracle_healing_models import (
    MiracleBodyFunction,ShallyaMiracleRecovery,MiracleHealingTransition,resolve_shallya_miracle_recovery,
)
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,WoundRecord,WoundEffectRequest,
    WoundRestrictionEffect,WoundRestriction,WoundEffectDuration,ProfileDirectDeathCause,ProfileDecapitationCause,
)
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.wound_effect_resolution import resolve_wound_effect
from towr.rules.wound_table import lookup_wound


def injuries(*totals):
    body=CharacterInjuryState()
    for sequence,total in enumerate(totals,1):
        values=tuple([10]*(total//10)+([total%10] if total%10 else []))
        entry=lookup_wound(total).id
        body=replace(body,wounds=(*body.wounds,WoundRecord(sequence,entry,total,values)))
        body=resolve_wound_effect(WoundEffectRequest('actual:effect:'+str(sequence),sequence,entry,
            'RULE-WOUND-TABLE:'+entry.value),body).state
    return body


def recovery(*,sequences=(1,),profile=0,regrown=(),function=None):
    return ShallyaMiracleRecovery('actual:miracle:recovery','patient',sequences,profile,regrown,True,True,function)


def function(*,hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT)):
    return MiracleBodyFunction(True,hands,True,True)


def restrictions(body,sequence):
    return frozenset(effect.restriction for effect in body.active_wound_effects
        if type(effect) is WoundRestrictionEffect and effect.wound_sequence==sequence)


class ShallyaMiracleHealingTests(TestCase):
    def test_previously_healed_terminal_stump_retains_real_regrowth_source(self):
        # Prepared living body input; the native owner proves the actual
        # protection and the C38 sequence/side facts, not this unit fixture.
        body=_heal(injuries(24),1,frozenset())
        spec=recovery(regrown=(MorrLimb.RIGHT_LEG,),function=function())
        result=resolve_shallya_miracle_recovery(spec,body,frozenset(),(MorrLimb.RIGHT_LEG,),
            limb_sources=((1,MorrLimb.RIGHT_LEG),))
        self.assertEqual(result.after,body)
        self.assertEqual(result.spec.regrown_limbs,(MorrLimb.RIGHT_LEG,))
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.domain.faith_morr_miracle_models import MorrTerminalMiracleRestoration
        facts=terminal_facts('patient')[0]
        restored=MorrTerminalMiracleRestoration(facts,result,1)
        self.assertEqual(restored.severed_limbs,())
        self.assertEqual(restored.usable_hands,(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        with self.assertRaises((TypeError,ValueError)):
            replace(restored,original_facts=terminal_facts('other')[0])
    def test_only_selected_injuries_heal_and_independent_conditions_survive(self):
        body=injuries(15,15,20)
        spec=recovery(sequences=(2,))
        external=frozenset((Condition.STAGGERED,))
        result=resolve_shallya_miracle_recovery(spec,body,external)
        self.assertEqual(tuple(wound.healed for wound in result.after.wounds),(False,True,False))
        self.assertTrue(result.after.conditions.has(Condition.STAGGERED))
        self.assertEqual(result.after.wounds[0],body.wounds[0])
        self.assertEqual(result.after.wounds[2],body.wounds[2])
        self.assertEqual(result.after.wounds[1].roll_values,body.wounds[1].roll_values)
        self.assertTrue(result.after.wounds[1].treated)
        self.assertEqual(restrictions(result.after,3),restrictions(body,3))
        self.assertIs(result.before,body)
        self.assertIs(result.spec,spec)
        self.assertEqual(body.wounds[1].healed,False)
        self.assertFalse(hasattr(result,'daily_wounds'))
        self.assertFalse(hasattr(result,'fate'))
        self.assertEqual(replace(pickle.loads(pickle.dumps(result))),result)

    def test_healing_a_stump_does_not_implicitly_regrow_it(self):
        body=injuries(21)
        result=resolve_shallya_miracle_recovery(recovery(),body,frozenset(),
            (MorrLimb.LEFT_LEG,),limb_sources=((1,MorrLimb.LEFT_LEG),))
        self.assertTrue(result.after.wounds[0].healed)
        self.assertEqual(restrictions(result.after,1),frozenset((WoundRestriction.LEG_LOST,WoundRestriction.SPEED_IS_SLOW)))
        self.assertIsNone(result.spec.body_function)

    def test_actual_side_bound_regrowth_removes_only_its_selected_permanent_loss(self):
        body=injuries(21,21,20)
        lost=(MorrLimb.LEFT_LEG,MorrLimb.RIGHT_LEG,MorrLimb.LEFT_ARM)
        sources=((1,MorrLimb.LEFT_LEG),(2,MorrLimb.RIGHT_LEG),(3,MorrLimb.LEFT_ARM))
        spec=recovery(sequences=(1,),regrown=(MorrLimb.LEFT_LEG,),function=function(hands=(WeaponGrip.RIGHT,)))
        result=resolve_shallya_miracle_recovery(spec,body,frozenset(),lost,limb_sources=sources)
        self.assertEqual(restrictions(result.after,1),frozenset())
        self.assertEqual(restrictions(result.after,2),restrictions(body,2))
        self.assertEqual(restrictions(result.after,3),restrictions(body,3))
        self.assertEqual(result.after.wounds[1:],body.wounds[1:])
        self.assertEqual(result.limb_sources,sources)
        self.assertEqual(result.lost_limbs,lost)
        self.assertEqual(result.spec.body_function,spec.body_function)

    def test_previously_healed_stump_can_regrow_but_same_result_cannot_replay(self):
        body=_heal(injuries(20),1,frozenset())
        spec=recovery(regrown=(MorrLimb.RIGHT_ARM,),function=function())
        result=resolve_shallya_miracle_recovery(spec,body,frozenset(),(MorrLimb.RIGHT_ARM,),
            limb_sources=((1,MorrLimb.RIGHT_ARM),))
        self.assertEqual(result.after.wounds,body.wounds)
        self.assertEqual(result.after.active_wound_effects,())
        with self.assertRaises(ValueError):
            resolve_shallya_miracle_recovery(spec,result.after,frozenset(),(MorrLimb.RIGHT_ARM,),
                limb_sources=result.limb_sources)
        with self.assertRaises(ValueError):resolve_shallya_miracle_recovery(recovery(),body,frozenset())

    def test_terminal_selected_recovery_needs_explicit_function_without_inferred_actions(self):
        # A living component body may have a terminal injury under Morr.
        # Native code must prove its real protected life and physical facts.
        body=injuries(24)
        with self.assertRaisesRegex(ValueError,'body-function'):
            resolve_shallya_miracle_recovery(recovery(),body,frozenset())
        outcome=MiracleBodyFunction(False,(WeaponGrip.LEFT,),False,False)
        spec=recovery(regrown=(MorrLimb.RIGHT_LEG,),function=outcome)
        result=resolve_shallya_miracle_recovery(spec,body,frozenset(),(MorrLimb.RIGHT_LEG,),
            limb_sources=((1,MorrLimb.RIGHT_LEG),))
        self.assertTrue(result.after.wounds[0].healed)
        self.assertEqual(result.spec.body_function,outcome)
        self.assertEqual(result.after.conditions,body.conditions)
        self.assertFalse(result.after.dead)

    def test_profile_heals_its_numeric_count_without_table_or_character_resources(self):
        for body,count in ((ProfileInjuryState(3,4),2),(ProfileInjuryState(2,2,defeated=True),2)):
            with self.subTest(body=body):
                body=replace(body,conditions=ConditionState(frozenset((Condition.DRAINED,))))
                spec=recovery(sequences=(),profile=count)
                result=resolve_shallya_miracle_recovery(spec,body,frozenset((Condition.DRAINED,)))
                self.assertEqual(result.after.wounds,body.wounds-count)
                self.assertEqual(result.after.wound_limit,body.wound_limit)
                self.assertEqual(result.after.conditions,body.conditions)
                self.assertFalse(result.after.defeated)
                self.assertFalse(hasattr(result,'roll'))
                self.assertFalse(hasattr(result,'fate'))
        with self.assertRaises(ValueError):
            resolve_shallya_miracle_recovery(recovery(sequences=(),profile=2),ProfileInjuryState(1,3),frozenset())
        with self.assertRaises(ValueError):
            resolve_shallya_miracle_recovery(recovery(),ProfileInjuryState(1,3),frozenset())

    def test_full_numeric_healing_removes_only_the_explicit_profile_wound_drained(self):
        owned=frozenset((Condition.DRAINED,))
        body=ProfileInjuryState(1,2,conditions=ConditionState(frozenset((Condition.DRAINED,Condition.STAGGERED))))
        spec=recovery(sequences=(),profile=1)
        result=resolve_shallya_miracle_recovery(spec,body,frozenset(),profile_wound_conditions=owned)
        self.assertEqual(result.after.wounds,0)
        self.assertEqual(result.after.wound_limit,2)
        self.assertEqual(result.after.conditions.conditions,frozenset((Condition.STAGGERED,)))
        self.assertEqual(result.profile_wound_conditions,owned)
        self.assertEqual(result.before,body)
        self.assertTrue(body.conditions.has(Condition.DRAINED))
        self.assertEqual(replace(pickle.loads(pickle.dumps(result))),result)
        with self.assertRaises((TypeError,ValueError)):
            resolve_shallya_miracle_recovery(spec,result.after,frozenset(),profile_wound_conditions=owned)
        with self.assertRaises(ValueError):replace(result,after=body)
        with self.assertRaises(ValueError):replace(result,profile_wound_conditions=frozenset())

    def test_partial_numeric_healing_keeps_the_still_active_profile_wound_drained(self):
        body=ProfileInjuryState(2,3,conditions=ConditionState(frozenset((Condition.DRAINED,))))
        result=resolve_shallya_miracle_recovery(recovery(sequences=(),profile=1),body,frozenset(),
            profile_wound_conditions=frozenset((Condition.DRAINED,)))
        self.assertEqual(result.after.wounds,1)
        self.assertTrue(result.after.conditions.has(Condition.DRAINED))
        self.assertEqual(result.before.wounds,2)

    def test_independent_drained_survives_healing_its_coincident_profile_wound_source(self):
        drained=frozenset((Condition.DRAINED,))
        body=ProfileInjuryState(1,3,conditions=ConditionState(drained))
        spec=recovery(sequences=(),profile=1)
        result=resolve_shallya_miracle_recovery(spec,body,drained,profile_wound_conditions=drained)
        self.assertEqual(result.after.wounds,0)
        self.assertEqual(result.after.conditions,body.conditions)
        # No supplied profile source preserves the previous pure-owner contract:
        # native admission must identify an actual printed wound-band source.
        default=resolve_shallya_miracle_recovery(spec,body,frozenset())
        self.assertTrue(default.after.conditions.has(Condition.DRAINED))

    def test_profile_wound_condition_source_requires_exact_present_profile_drained(self):
        drained=frozenset((Condition.DRAINED,))
        body=ProfileInjuryState(1,3,conditions=ConditionState(drained))
        spec=recovery(sequences=(),profile=1)
        for malformed in ({Condition.DRAINED},[Condition.DRAINED],(Condition.DRAINED,),
                frozenset(('drained',)),frozenset((True,))):
            with self.subTest(malformed=malformed),self.assertRaises(TypeError):
                resolve_shallya_miracle_recovery(spec,body,frozenset(),profile_wound_conditions=malformed)
        for invalid in (frozenset((Condition.STAGGERED,)),frozenset((Condition.DRAINED,Condition.STAGGERED))):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                resolve_shallya_miracle_recovery(spec,body,frozenset(),profile_wound_conditions=invalid)
        for absent in (ProfileInjuryState(1,3),ProfileInjuryState(0,3,conditions=ConditionState(drained))):
            with self.subTest(absent=absent),self.assertRaises(ValueError):
                resolve_shallya_miracle_recovery(spec,absent,frozenset(),profile_wound_conditions=drained)
        with self.assertRaisesRegex(ValueError,'Character injuries'):
            resolve_shallya_miracle_recovery(recovery(),injuries(10),frozenset(),profile_wound_conditions=drained)

    def test_numeric_profile_healing_cannot_erase_an_independent_defeat_source(self):
        for cause in (ProfileDirectDeathCause('actual:catastrophic-miscast'),
                ProfileDecapitationCause('actual:headsman','patient')):
            body=ProfileInjuryState(1,3,defeated=True,defeat_cause=cause)
            with self.subTest(cause=cause),self.assertRaisesRegex(ValueError,'independent printed defeat cause'):
                resolve_shallya_miracle_recovery(recovery(sequences=(),profile=1),body,frozenset())

    def test_dead_body_unconfirmed_facts_and_missing_or_wrong_limb_sources_are_rejected(self):
        body=injuries(20,21,26)
        for changes in ({'still_breathing_confirmed':False},{'body_recoverable_confirmed':False}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):replace(recovery(),**changes)
        with self.assertRaisesRegex(ValueError,'dead patient'):
            resolve_shallya_miracle_recovery(recovery(),replace(body,dead=True),frozenset())
        spec=recovery(regrown=(MorrLimb.LEFT_ARM,),function=function())
        for lost,sources in (((),()),((MorrLimb.LEFT_ARM,),()),
                ((MorrLimb.LEFT_ARM,),((2,MorrLimb.LEFT_ARM),)),
                ((MorrLimb.LEFT_ARM,),((3,MorrLimb.LEFT_ARM),)),
                ((MorrLimb.RIGHT_ARM,),((1,MorrLimb.LEFT_ARM),))):
            with self.subTest(lost=lost,sources=sources),self.assertRaises(ValueError):
                resolve_shallya_miracle_recovery(spec,body,frozenset(),lost,limb_sources=sources)
        with self.assertRaises(ValueError):
            resolve_shallya_miracle_recovery(recovery(sequences=(2,),regrown=(MorrLimb.LEFT_ARM,),function=function()),
                body,frozenset(),(MorrLimb.LEFT_ARM,),limb_sources=((1,MorrLimb.LEFT_ARM),))

    def test_restored_function_cannot_borrow_a_still_missing_arm(self):
        body=injuries(20,21)
        spec=recovery(sequences=(2,),regrown=(MorrLimb.LEFT_LEG,),function=function())
        with self.assertRaisesRegex(ValueError,'unregrown missing arm'):
            resolve_shallya_miracle_recovery(spec,body,frozenset(),(MorrLimb.LEFT_ARM,MorrLimb.LEFT_LEG),
                limb_sources=((1,MorrLimb.LEFT_ARM),(2,MorrLimb.LEFT_LEG)))

    def test_exact_immutable_sources_reject_boolean_counters_aliases_and_forged_cache(self):
        for changes in ({'wound_sequences':[1]},{'wound_sequences':(True,)},{'wound_sequences':(1,1)},
                {'profile_wounds':True},{'still_breathing_confirmed':1},{'regrown_limbs':('left_arm',)},
                {'wound_sequences':(),'profile_wounds':0},{'profile_wounds':1}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):replace(recovery(),**changes)
        for changes in ({'conscious':1},{'usable_hands':(WeaponGrip.BOTH,)},
                {'usable_hands':(WeaponGrip.LEFT,WeaponGrip.LEFT)},{'conscious':False}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):replace(function(),**changes)
        body=injuries(20)
        spec=recovery(regrown=(MorrLimb.LEFT_ARM,),function=function())
        for sources in (((True,MorrLimb.LEFT_ARM),),([1,MorrLimb.LEFT_ARM],),
                ((1,MorrLimb.LEFT_ARM),(1,MorrLimb.LEFT_ARM)),
                ((1,MorrLimb.LEFT_ARM),(1,MorrLimb.RIGHT_ARM))):
            lost=tuple(dict.fromkeys(limb for _,limb in sources))
            with self.subTest(sources=sources),self.assertRaises((TypeError,ValueError)):
                resolve_shallya_miracle_recovery(spec,body,frozenset(),lost,limb_sources=sources)
        result=resolve_shallya_miracle_recovery(recovery(),injuries(15),frozenset())
        with self.assertRaises(ValueError):replace(result,after=result.before)
        forged=deepcopy(result)
        object.__setattr__(forged.spec,'wound_sequences',(True,))
        with self.assertRaises((TypeError,ValueError)):replace(forged)
        with self.assertRaises(ValueError):
            resolve_shallya_miracle_recovery(result.spec,result.after,frozenset())
        with self.assertRaises(TypeError):
            MiracleHealingTransition(result.spec,result.before,result.after,(),())
