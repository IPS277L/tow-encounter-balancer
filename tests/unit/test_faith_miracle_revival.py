"""Morr returns a new life without erasing its actual former body/history."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_miracle_healing_models import MiracleBodyFunction
from towr.domain.faith_miracle_revival_models import MorrMiracleReturn,resolve_morr_miracle_return
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,ProfileDirectDeathCause,ProfileDecapitationCause,
    WoundRecord,WoundEffectRequest,WoundRestrictionEffect,WoundRestriction,
)
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.wound_effect_resolution import resolve_wound_effect
from towr.rules.wound_table import lookup_wound


def dead_body(*totals):
    body=CharacterInjuryState()
    for sequence,total in enumerate(totals,1):
        dice=tuple([10]*(total//10)+([total%10] if total%10 else []))
        entry=lookup_wound(total).id
        body=replace(body,wounds=(*body.wounds,WoundRecord(sequence,entry,total,dice)))
        body=resolve_wound_effect(WoundEffectRequest('actual:effect:'+str(sequence),sequence,entry,
            'RULE-WOUND-TABLE:'+entry.value),body).state
    return replace(body,dead=True)


def restoration(*,sequences=(),profile=0,regrown=(),hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT)):
    return MorrMiracleReturn('actual:morr:return','fallen:hero',sequences,profile,regrown,
        MiracleBodyFunction(True,hands,True,True),True)


def resolve(spec,body,independent=frozenset(),lost=(),sources=()):
    return resolve_morr_miracle_return(spec,body,independent,lost,limb_sources=sources,
        death_source_id='actual:confirmed:death')


def restrictions(body,sequence):
    return frozenset(effect.restriction for effect in body.active_wound_effects
        if type(effect) is WoundRestrictionEffect and effect.wound_sequence==sequence)


class MorrMiracleRevivalTests(TestCase):
    def test_next_own_turn_wound_keeps_its_source_until_the_real_returned_turn(self):
        from tests.unit.test_faith_morr_death import fatal_wound
        from towr.domain.pc_melee_result_models import PcWoundCompletionProof
        from towr.domain.pc_miracle_life_models import returned_wound_clock
        from towr.domain.wound_expiry_models import TimedWoundCondition
        completion=fatal_wound(6)
        effect=completion.state.active_wound_effects[0]
        row=TimedWoundCondition(effect,completion.request_id,1)
        history=(PcWoundCompletionProof(completion,None),)
        injury=replace(completion.state,dead=False)
        after,timed=returned_wound_clock(history,'hero',(row,),injury,frozenset(),4)
        self.assertEqual(after,injury)
        self.assertTrue(after.conditions.has(Condition.DRAINED))
        self.assertEqual(timed,(replace(row,deadline_round=4),))
        self.assertEqual(timed[0].source_id,row.source_id)
        self.assertEqual(timed[0].effect,row.effect)

    def test_recorded_own_turn_end_fulfils_wound_deadline_without_healing_the_wound(self):
        from tests.unit.test_faith_morr_death import fatal_wound
        from tests.unit.test_pc_terminal_turn import end_component
        from towr.domain.pc_melee_result_models import PcWoundCompletionProof
        from towr.domain.pc_miracle_life_models import returned_wound_clock
        from towr.domain.wound_expiry_models import TimedWoundCondition
        completion=fatal_wound(6)
        row=TimedWoundCondition(completion.state.active_wound_effects[0],completion.request_id,1)
        _,closing=end_component()
        history=(PcWoundCompletionProof(completion,None),closing)
        for independent in (frozenset(),frozenset((Condition.DRAINED,))):
            after,timed=returned_wound_clock(history,'hero',(row,),completion.state,independent,4)
            self.assertEqual(timed,())
            self.assertEqual(after.active_wound_effects,())
            self.assertEqual(after.wounds,completion.state.wounds)
            self.assertEqual(after.conditions.has(Condition.DRAINED),bool(independent))

    def test_wound_clock_ignores_turn_before_acquisition_and_requires_its_real_origin(self):
        from tests.unit.test_faith_morr_death import fatal_wound
        from tests.unit.test_pc_terminal_turn import end_component
        from towr.domain.pc_melee_result_models import PcWoundCompletionProof
        from towr.domain.pc_miracle_life_models import returned_wound_clock
        from towr.domain.wound_expiry_models import TimedWoundCondition
        completion=fatal_wound(6)
        row=TimedWoundCondition(completion.state.active_wound_effects[0],completion.request_id,1)
        _,closing=end_component()
        history=(closing,PcWoundCompletionProof(completion,None))
        after,timed=returned_wound_clock(history,'hero',(row,),completion.state,frozenset(),4)
        self.assertEqual(after,completion.state)
        self.assertEqual(timed[0].deadline_round,4)
        with self.assertRaisesRegex(ValueError,'original application'):
            returned_wound_clock((),'hero',(row,),completion.state,frozenset(),4)

    def test_explicit_restored_body_does_not_override_printed_catastrophic_death_ban(self):
        body=ProfileInjuryState(1,3,defeated=True,defeat_cause=ProfileDirectDeathCause('actual:catastrophic'))
        with self.assertRaisesRegex(ValueError,'beyond salvation'):
            resolve(restoration(profile=1),body)

    def test_character_ban_uses_the_real_catastrophic_receipt_not_just_a_dead_flag(self):
        from dataclasses import dataclass
        from tests.unit.test_faith_morr_miscast import actual
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.pc_miracle_life_models import morr_return_forbidden
        @dataclass(frozen=True)
        class MortalityView:
            morr_protections:tuple
            history:tuple=()
        ward=protection(target_id='caster')
        actual_death=append_morr_mortality(ward,actual())
        old_entries=actual_death.entries
        self.assertTrue(actual_death.dead)
        self.assertTrue(morr_return_forbidden(MortalityView((actual_death,)),'caster'))
        self.assertEqual(actual_death.entries,old_entries)
        self.assertFalse(morr_return_forbidden(MortalityView((ward,)),'caster'))

    def test_return_without_healing_retains_terminal_injury_and_actual_dead_source(self):
        body=dead_body(27)
        spec=restoration()
        result=resolve(spec,body)
        self.assertTrue(result.before.dead)
        self.assertFalse(result.after.dead)
        self.assertEqual(result.after,replace(body,dead=False))
        self.assertEqual(result.after.wounds,body.wounds)
        self.assertIs(result.before,body)
        self.assertIs(result.spec,spec)
        self.assertEqual(result.death_source_id,'actual:confirmed:death')
        self.assertFalse(hasattr(result,'fate'))
        self.assertFalse(hasattr(result,'daily_wounds'))
        self.assertFalse(hasattr(result,'prayer'))
        self.assertEqual(replace(pickle.loads(pickle.dumps(result))),result)

    def test_selected_repairs_preserve_other_records_and_independent_conditions(self):
        body=dead_body(15,15,27)
        independent=frozenset((Condition.STAGGERED,))
        result=resolve(restoration(sequences=(2,)),body,independent)
        self.assertEqual(tuple(wound.healed for wound in result.after.wounds),(False,True,False))
        self.assertEqual(result.after.wounds[0],body.wounds[0])
        self.assertEqual(result.after.wounds[2],body.wounds[2])
        self.assertEqual(result.after.wounds[1].roll_values,body.wounds[1].roll_values)
        self.assertTrue(result.after.conditions.has(Condition.STAGGERED))
        self.assertFalse(result.after.dead)
        self.assertTrue(body.dead)

    def test_stump_healing_retains_actual_missing_limb_without_automatic_regrowth(self):
        body=dead_body(20,27)
        spec=restoration(sequences=(1,),hands=(WeaponGrip.RIGHT,))
        result=resolve(spec,body,lost=(MorrLimb.LEFT_ARM,),sources=((1,MorrLimb.LEFT_ARM),))
        self.assertTrue(result.after.wounds[0].healed)
        self.assertEqual(restrictions(result.after,1),frozenset((WoundRestriction.ARM_LOST,)))
        self.assertEqual(result.spec.regrown_limbs,())
        self.assertEqual(result.lost_limbs,(MorrLimb.LEFT_ARM,))

    def test_selected_real_side_regrowth_preserves_unselected_loss_and_body_function(self):
        body=dead_body(20,21,27)
        spec=restoration(sequences=(1,),regrown=(MorrLimb.LEFT_ARM,))
        result=resolve(spec,body,lost=(MorrLimb.LEFT_ARM,MorrLimb.RIGHT_LEG),
            sources=((1,MorrLimb.LEFT_ARM),(2,MorrLimb.RIGHT_LEG)))
        self.assertEqual(restrictions(result.after,1),frozenset())
        self.assertEqual(restrictions(result.after,2),restrictions(body,2))
        self.assertEqual(result.after.wounds[1:],body.wounds[1:])
        self.assertEqual(result.spec.body_function,spec.body_function)

    def test_profile_numeric_repair_clears_previous_death_cause_without_inventing_table(self):
        for cause in (ProfileDecapitationCause('actual:attack','fallen:hero'),):
            body=ProfileInjuryState(1,3,defeated=True,defeat_cause=cause)
            with self.subTest(cause=cause):
                result=resolve(restoration(profile=1),body)
                self.assertEqual(result.after.wounds,0)
                self.assertIsNone(result.after.defeat_cause)
                self.assertFalse(result.after.defeated)
                self.assertEqual(result.before.defeat_cause,cause)
                self.assertFalse(hasattr(result.after,'dead'))
                self.assertFalse(hasattr(result.after,'fate'))

    def test_profile_new_life_does_not_automatically_repair_numeric_wounds(self):
        for body in (ProfileInjuryState(2,2,defeated=True),
                ProfileInjuryState(1,3,defeated=True,defeat_cause=ProfileDecapitationCause('actual:attack','fallen:hero'))):
            with self.subTest(body=body):
                result=resolve(restoration(),body)
                self.assertEqual(result.after.wounds,body.wounds)
                self.assertIsNone(result.after.defeat_cause)
                self.assertEqual(result.after.defeated,body.wounds>=body.wound_limit)
        body=ProfileInjuryState(2,2,conditions=ConditionState(frozenset((Condition.DRAINED,))),defeated=True)
        result=resolve(restoration(profile=1),body,frozenset((Condition.DRAINED,)))
        self.assertEqual(result.after.conditions,body.conditions)

    def test_body_function_keeps_explicit_unconscious_outcome(self):
        spec=replace(restoration(),body_function=MiracleBodyFunction(False,(),False,False))
        result=resolve(spec,dead_body(27))
        self.assertFalse(result.spec.body_function.conscious)
        self.assertFalse(result.spec.body_function.voluntary_actions_allowed)
        self.assertFalse(result.after.dead)

    def test_return_rejects_living_body_replay_and_missing_death_source(self):
        spec=restoration()
        body=dead_body(27)
        for living in (replace(body,dead=False),ProfileInjuryState(1,3)):
            with self.subTest(living=living),self.assertRaises(ValueError):resolve(spec,living)
        result=resolve(spec,body)
        with self.assertRaises(ValueError):resolve(spec,result.after)
        for source in ('',' ',True,1,None):
            with self.subTest(source=source),self.assertRaises((TypeError,ValueError)):
                resolve_morr_miracle_return(spec,body,frozenset(),death_source_id=source)

    def test_foreign_injuries_and_limb_mappings_cannot_supply_returned_body(self):
        body=dead_body(20,21,27)
        for spec,lost,sources in (
                (restoration(sequences=(4,)),(),()),
                (restoration(profile=1),(),()),
                (restoration(sequences=(1,),regrown=(MorrLimb.LEFT_ARM,)),(),()),
                (restoration(sequences=(1,),regrown=(MorrLimb.LEFT_ARM,)),(MorrLimb.LEFT_ARM,),((2,MorrLimb.LEFT_ARM),)),
                (restoration(sequences=(2,),regrown=(MorrLimb.LEFT_ARM,)),(MorrLimb.LEFT_ARM,),((1,MorrLimb.LEFT_ARM),)),
                (restoration(),(MorrLimb.LEFT_ARM,),((True,MorrLimb.LEFT_ARM),))):
            with self.subTest(spec=spec,lost=lost),self.assertRaises((TypeError,ValueError)):
                resolve(spec,body,lost=lost,sources=sources)
        with self.assertRaises(ValueError):resolve(restoration(profile=3),ProfileInjuryState(2,2,defeated=True))

    def test_return_cannot_borrow_an_unregrown_missing_hand_even_without_healing(self):
        with self.assertRaisesRegex(ValueError,'unregrown missing arm'):
            resolve(restoration(),dead_body(20,27),lost=(MorrLimb.LEFT_ARM,),sources=((1,MorrLimb.LEFT_ARM),))

    def test_exact_sources_reject_boolean_counters_aliases_and_unconfirmed_restoration(self):
        for change in ({'wound_sequences':[1]},{'wound_sequences':(True,)},{'wound_sequences':(1,1)},
                {'wound_sequences':(1,),'profile_wounds':1},{'profile_wounds':True},
                {'body_restoration_confirmed':1},{'body_restoration_confirmed':False},
                {'regrown_limbs':('left_arm',)},{'regrown_limbs':(MorrLimb.LEFT_ARM,MorrLimb.LEFT_ARM)},
                {'body_function':None},{'id':' '}):
            with self.subTest(change=change),self.assertRaises((TypeError,ValueError)):replace(restoration(),**change)
        forged=deepcopy(restoration())
        object.__setattr__(forged.body_function,'conscious',1)
        with self.assertRaises((TypeError,ValueError)):resolve(forged,dead_body(27))

    def test_canonical_result_rederives_all_selected_repair_and_before_source(self):
        body=dead_body(15,27)
        result=resolve(restoration(sequences=(1,)),body)
        with self.assertRaises(ValueError):replace(result,after=replace(body,dead=False))
        with self.assertRaises(ValueError):replace(result,after=replace(result.after,dead=True))
        with self.assertRaises(ValueError):replace(result,before=replace(body,dead=False))
        with self.assertRaises((TypeError,ValueError)):replace(result,independent_conditions=())
        forged=deepcopy(result)
        object.__setattr__(forged.before.wounds[0],'table_total',True)
        with self.assertRaises((TypeError,ValueError)):replace(forged)
