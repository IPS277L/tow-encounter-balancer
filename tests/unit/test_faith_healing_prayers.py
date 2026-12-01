from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.faith_prayers import prepared_prayer
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourTestPurpose,faith_favour_test
from towr.domain.faith_healing_prayer_models import (
    ShallyaTearsAttempt,ShallyaTearsOutcome,ShallyaHealingHistory,
    FaithHealingMoment,FaithHealingBoundary,ShallyaDeferredHealing,
)
from towr.domain.faith_prayer_action_models import execute_faith_prayer
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult
from towr.domain.injury_models import (
    CharacterInjuryState,WoundRecord,WoundEntryId,WoundEffectRequest,
    WoundConditionEffect,WoundRestrictionEffect,WoundRestriction,WoundEffectDuration,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.test_models import Skill,TestRequest,TestProfile
from towr.rules.test_resolution import resolve_test,KeepAllFailures
from towr.rules.wound_effect_resolution import resolve_wound_effect
from towr.rules.wound_table import lookup_wound


def injury(total=8):
    values=tuple([10]*(total//10)+([total%10] if total%10 else []))
    entry=lookup_wound(total)
    body=CharacterInjuryState((WoundRecord(1,entry.id,total,values),))
    return resolve_wound_effect(WoundEffectRequest('wound:effect',1,entry.id,'RULE-WOUND-TABLE:'+entry.id.value),body).state


def attempt(successes,*,actor='pc',target='patient',body=None,action='prayer',period='day:1',sequence=1,external=frozenset(),round_number=1):
    request=prepared_prayer(PrayerId.SHALLYAS_TEARS,actor=actor)
    activation=replace(request.activation,instance_id='instance:'+actor+':'+action,
        activation_action_id=action,target_ids=(target,),activation_round=round_number)
    start=replace(request.turn_start,state=replace(request.turn_start.state,round_number=round_number))
    request=replace(request,id=action,activation=activation,turn_start=start,
        round_state=replace(request.round_state,round_number=round_number))
    field=PcBattlefieldState(SpatialBattleState(ZoneGraph(('near',)),tuple(
        SpatialEntityPlacement(name,'allies','near') for name in dict.fromkeys(('pc','npc',target))),round_number=round_number),((actor,target),))
    paid=execute_faith_prayer(request)
    source=PaidPrayerEffectSource(paid,paid.observance,field)
    test=TestRequest(action+':willpower',TestProfile(3,5))
    test=faith_favour_test(source.observance.effective_favour_source,test,
        FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS,request.actor_conditions)
    result=PrayerTestResult(PrayerTestRequest(actor,Skill.WILLPOWER,test),
        resolve_test(test,SequenceRandom([1]*successes+[10]*(3-successes)),decisions=KeepAllFailures()))
    return ShallyaTearsAttempt(source,target,'injury:'+target+':'+str(sequence),period,
        injury() if body is None else body,sequence,result,external)


class FaithHealingPrayerTests(TestCase):
    def test_four_printed_outcomes_come_from_real_paid_tests_for_both_sides(self):
        for actor in ('pc','npc'):
            for count,outcome in enumerate((ShallyaTearsOutcome.RETRY_AFTER_DAWN,
                    ShallyaTearsOutcome.NEXT_DOWNTIME,ShallyaTearsOutcome.AFTER_ONE_NIGHT,ShallyaTearsOutcome.IMMEDIATE)):
                with self.subTest(actor=actor,count=count):
                    value=attempt(count,actor=actor)
                    self.assertIs(value.outcome,outcome)
                    self.assertEqual(value.after.wounds[0].healed,count==3)
                    self.assertTrue(value.source.payment.slot.executed)
                    self.assertFalse(value.before.wounds[0].healed)
                    ShallyaHealingHistory((value,))

    def test_immediate_healing_removes_only_the_chosen_wounds_causes(self):
        body=injury(15)
        value=attempt(3,body=body,external=frozenset((Condition.STAGGERED,)))
        self.assertTrue(value.after.conditions.has(Condition.STAGGERED))
        self.assertFalse(any(row.wound_sequence==1 for row in value.after.active_wound_effects))
        self.assertFalse(attempt(3,body=body).after.conditions.has(Condition.STAGGERED))
        self.assertEqual(value.after.wounds[0].roll_values,body.wounds[0].roll_values)

    def test_severed_arms_and_legs_are_not_regrown(self):
        for total,restriction in ((20,WoundRestriction.ARM_LOST),(21,WoundRestriction.LEG_LOST)):
            with self.subTest(total=total):
                value=attempt(3,body=injury(total))
                self.assertTrue(value.after.wounds[0].healed)
                self.assertTrue(any(type(row) is WoundRestrictionEffect and row.restriction is restriction
                    for row in value.after.active_wound_effects))
                if total==21:self.assertTrue(any(row.restriction is WoundRestriction.SPEED_IS_SLOW
                    for row in value.after.active_wound_effects if type(row) is WoundRestrictionEffect))

    def test_zero_only_blocks_this_priest_for_this_injury_until_actual_dawn(self):
        failed=attempt(0)
        with self.assertRaises(ValueError):ShallyaHealingHistory((failed,attempt(3,action='retry')))
        ShallyaHealingHistory((failed,attempt(3,actor='npc',action='other-priest')))
        night=FaithHealingBoundary('night','gm:night','day:1','night:1',FaithHealingMoment.NIGHT)
        with self.assertRaises(ValueError):ShallyaHealingHistory((failed,night,attempt(3,action='retry',period='night:1')))
        dawn=FaithHealingBoundary('dawn','gm:dawn','day:1','day:2',FaithHealingMoment.DAWN)
        ShallyaHealingHistory((failed,dawn,attempt(3,action='retry',period='day:2',round_number=2)))

    def test_success_is_shared_across_priests_and_cannot_be_evaded_by_renaming_injury(self):
        first=attempt(1)
        with self.assertRaises(ValueError):ShallyaHealingHistory((first,attempt(3,actor='npc')))
        renamed=replace(attempt(3,action='renamed'),injury_id='new-name')
        with self.assertRaises(ValueError):ShallyaHealingHistory((first,renamed))
        with self.assertRaises(ValueError):ShallyaHealingHistory((first,first))

    def test_deferred_healing_requires_its_real_completed_night_or_downtime(self):
        for count,moment in ((1,FaithHealingMoment.DOWNTIME),(2,FaithHealingMoment.NIGHT)):
            with self.subTest(count=count):
                value=attempt(count)
                boundary=FaithHealingBoundary('boundary','gm:boundary','day:1','next',moment)
                result=ShallyaDeferredHealing(value,boundary,value.after)
                self.assertTrue(result.after.wounds[0].healed)
                ShallyaHealingHistory((value,boundary,result))
                with self.assertRaises(ValueError):ShallyaHealingHistory((boundary,result))
                with self.assertRaises(ValueError):ShallyaHealingHistory((value,boundary,result,result))
                later=FaithHealingBoundary('later','gm:later','next','after-dawn',FaithHealingMoment.DAWN)
                with self.assertRaises(ValueError):ShallyaHealingHistory((value,boundary,later,result))
                other=FaithHealingBoundary('dawn','gm:dawn','day:1','day:2',FaithHealingMoment.DAWN)
                with self.assertRaises(ValueError):ShallyaDeferredHealing(value,other,value.after)

    def test_wrong_actor_skill_test_quality_close_and_dead_body_are_rejected(self):
        value=attempt(3)
        for kwargs in (dict(target_id='npc'),dict(before=replace(value.before,dead=True)),
                dict(wound_sequence=True),dict(before=value.after)):
            with self.subTest(kwargs=kwargs),self.assertRaises((ValueError,TypeError)):replace(value,**kwargs)
        field=replace(value.source.activation_battlefield,close_pairs=())
        with self.assertRaisesRegex(ValueError,'actual Close'):
            replace(value,source=replace(value.source,activation_battlefield=field))
        no_favour=TestRequest('prayer:willpower',TestProfile(3,5))
        roll=PrayerTestResult(PrayerTestRequest('pc',Skill.WILLPOWER,no_favour),
            resolve_test(no_favour,SequenceRandom([1,1,1])))
        with self.assertRaisesRegex(ValueError,'Favour quality'):replace(value,test=roll)

    def test_delayed_cure_retains_actual_intervening_calendar_prefix(self):
        value=attempt(1)
        dawn=FaithHealingBoundary('dawn','gm:dawn','day:1','day:2',FaithHealingMoment.DAWN)
        night=FaithHealingBoundary('night','gm:night','day:2','night:2',FaithHealingMoment.NIGHT)
        rest=FaithHealingBoundary('rest','gm:rest','night:2','rested',FaithHealingMoment.DOWNTIME)
        result=ShallyaDeferredHealing(value,rest,value.after,prior_boundaries=(dawn,night))
        ShallyaHealingHistory((value,dawn,night,rest,result))
        self.assertTrue(result.after.wounds[0].healed)
        with self.assertRaisesRegex(ValueError,'prefix|period|calendar'):
            ShallyaDeferredHealing(value,rest,value.after)
        with self.assertRaises(ValueError):
            ShallyaDeferredHealing(value,rest,value.after,prior_boundaries=(night,dawn))
        earlier=replace(dawn,moment=FaithHealingMoment.DOWNTIME)
        with self.assertRaisesRegex(ValueError,'first|due|matching'):
            ShallyaDeferredHealing(value,rest,value.after,prior_boundaries=(earlier,night))

    def test_delayed_cure_preserves_a_real_wound_received_after_the_successful_prayer(self):
        from towr.domain.injury_models import CharacterWoundRequest
        from towr.rules.injury_resolution import resolve_character_wound
        value=attempt(2,body=injury(10))
        wound=resolve_character_wound(CharacterWoundRequest('actual:later-wound',value.after),SequenceRandom((7,8)))
        record=wound.state.wounds[-1]
        current=resolve_wound_effect(WoundEffectRequest('actual:later-effect',record.sequence,record.entry_id,
            'RULE-WOUND-TABLE:'+record.entry_id.value),wound.state).state
        boundary=FaithHealingBoundary('night','gm:night','day:1','night',FaithHealingMoment.NIGHT)
        completed=ShallyaDeferredHealing(value,boundary,current)
        self.assertTrue(completed.after.wounds[0].healed)
        self.assertEqual(completed.after.wounds[1],current.wounds[1])
        self.assertFalse(completed.after.wounds[1].healed)
        self.assertEqual(tuple(row for row in completed.after.active_wound_effects if row.wound_sequence==2),
            tuple(row for row in current.active_wound_effects if row.wound_sequence==2))
        self.assertTrue(completed.after.conditions.has(Condition.STAGGERED))
        self.assertFalse(completed.after.conditions.has(Condition.DRAINED))

    def test_cold_readmission_rejects_forged_derived_healing(self):
        value=attempt(3)
        forged=deepcopy(value)
        object.__setattr__(forged,'after',value.before)
        with self.assertRaises(TypeError):ShallyaHealingHistory((forged,))

    def test_renamed_prayer_cannot_use_the_same_real_slot_to_heal_another_injury(self):
        one=injury(8)
        second=replace(one.wounds[0],sequence=2)
        body=replace(one,wounds=(*one.wounds,second),active_wound_effects=(*one.active_wound_effects,
            *(replace(row,wound_sequence=2) for row in one.active_wound_effects)))
        first=attempt(3,body=body)
        alias=attempt(3,body=first.after,sequence=2,action='renamed')
        with self.assertRaises(ValueError):ShallyaHealingHistory((first,alias))
        later=attempt(3,body=first.after,sequence=2,action='later',round_number=2)
        ShallyaHealingHistory((first,later))
