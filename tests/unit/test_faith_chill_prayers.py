from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_prayer_conditions import source
from towr.domain.condition_models import Condition,ConditionState,StaggerChoice,EffectClassification
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_chill_prayer_models import HoarfrostOwnedStagger,HoarfrostKernelStagger,HoarfrostReaction,HoarfrostReactionHistory
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult
from towr.domain.injury_models import ProfileInjuryState,CharacterInjuryState
from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
from towr.domain.test_models import Skill,TestRequest,TestProfile
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.test_resolution import resolve_test


class Choose:
    def __init__(self,choice):self.choice=choice
    def choose_repeated_stagger(self,*,request,allowed_choices):return self.choice
    def choose_wound_negation(self,*,request,table_roll,options):return None
    def choose_profile_wound_negation(self,*,request,options):return None


def impact(identifier='wave:non-melee',*,state=None,policy=TargetInjuryPolicy.BRUTE,values=(),choice=StaggerChoice.FALL_PRONE):
    state=ProfileInjuryState(0,3) if state is None else state
    request=StaggerImpactRequest(identifier,'npc',policy,state,False,False)
    result=resolve_stagger_impact(request,SequenceRandom(values),decisions=Choose(choice))
    return HoarfrostOwnedStagger(source(PrayerId.HOARFROSTS_CHILL),'pc',request,result)


def reaction(owned,value=10):
    test=PrayerTestRequest('npc',Skill.WILLPOWER,TestRequest(owned.impact_request.id+':hoarfrost-willpower',TestProfile(1,5)))
    return HoarfrostReaction(owned,PrayerTestResult(test,resolve_test(test.test,SequenceRandom((value,)))))


class FaithChillPrayerTests(TestCase):
    def test_self_wild_price_is_an_actual_distinct_source_and_cannot_repeat_or_change_its_owner(self):
        from towr.domain.pc_generated_talents import PcWildAttackProof,WildAttackBodyPrice
        from towr.domain.faith_chill_prayer_models import HoarfrostWildStagger
        paid=source(PrayerId.HOARFROSTS_CHILL)
        price=WildAttackBodyPrice(PcWildAttackProof('pc','actual:wild'),CharacterInjuryState())
        actual=HoarfrostWildStagger(paid,price)
        self.assertTrue(actual.triggered)
        self.assertEqual(actual.target_id,actual.inflictor_actor_id)
        self.assertEqual(actual.conditions.conditions,frozenset((Condition.STAGGERED,)))
        self.assertEqual(price.state.wounds,price.previous_state.wounds)
        self.assertFalse(hasattr(actual,'impact_request'))
        with self.assertRaises(ValueError):WildAttackBodyPrice(price.proof,price.state)
        with self.assertRaises(ValueError):HoarfrostWildStagger(paid,replace(price,
            proof=replace(price.proof,actor_id='foreign')))
        forged=deepcopy(price)
        object.__setattr__(forged,'state',price.previous_state)
        with self.assertRaises(TypeError):HoarfrostWildStagger(paid,forged)

    def test_self_wild_condition_and_failed_willpower_keep_actual_morr_body_alive_without_a_wound(self):
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.pc_generated_talents import PcWildAttackProof,WildAttackBodyPrice
        from towr.domain.faith_chill_prayer_models import HoarfrostWildStagger
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.faith_morr_talent_price_models import MorrWildAttackPrice
        from towr.domain.faith_morr_hoarfrost_models import MorrHoarfrostCondition
        protected=protection(target_id='pc')
        price=WildAttackBodyPrice(PcWildAttackProof('pc','actual:wild'),protected.state)
        priced=append_morr_mortality(protected,MorrWildAttackPrice(price))
        owned=HoarfrostWildStagger(source(PrayerId.HOARFROSTS_CHILL),price)
        test=PrayerTestRequest('pc',Skill.WILLPOWER,TestRequest(owned.impact_id+':hoarfrost-willpower',TestProfile(1,5)))
        result=HoarfrostReaction(owned,PrayerTestResult(test,resolve_test(test.test,SequenceRandom((10,)))))
        after=append_morr_mortality(priced,MorrHoarfrostCondition(result,priced.state))
        self.assertTrue(after.state.conditions.has(Condition.BROKEN))
        self.assertEqual(after.state.wounds,())
        self.assertFalse(after.dead)
        self.assertEqual(after.pending_causes,())
        self.assertTrue(after.current_contact.active)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(after,MorrWildAttackPrice(price))

    def test_recorded_kernel_reaction_keeps_the_same_protected_profile_body_alive(self):
        from tests.unit.test_faith_hammer_trigger import witness
        from tests.unit.test_faith_weapon_prayers import use_for
        from tests.unit.test_faith_morr_death import protection
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.faith_morr_attack_conditions_models import MorrAttackConditions,MorrAttackConditionsPhase
        from towr.domain.faith_morr_hoarfrost_models import MorrHoarfrostCondition
        actual=witness(use_for(WeaponKind.SWORD))
        owned=HoarfrostKernelStagger(source(PrayerId.HOARFROSTS_CHILL),'pc',actual.request,actual.resolution)
        willpower=PrayerTestRequest('victim',Skill.WILLPOWER,TestRequest(
            owned.impact_id+':hoarfrost-willpower',TestProfile(1,5)))
        reaction=HoarfrostReaction(owned,PrayerTestResult(willpower,
            resolve_test(willpower.test,SequenceRandom((10,)))))
        protected=protection(actual.request.target_state,target_id='victim')
        staggered=append_morr_mortality(protected,MorrAttackConditions(actual.request,actual.resolution,
            protected.state,MorrAttackConditionsPhase.AFTER_IMPACT))
        receipt=MorrHoarfrostCondition(reaction,staggered.state)
        after=append_morr_mortality(staggered,receipt)
        self.assertTrue(after.state.conditions.has(Condition.BROKEN))
        self.assertEqual(after.state.wounds,0)
        self.assertFalse(after.dead)
        self.assertTrue(after.current_contact.active)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(after,receipt)

    def test_real_kernel_stagger_uses_original_attack_without_a_second_impact_or_invented_wound(self):
        from tests.unit.test_faith_hammer_trigger import witness
        from tests.unit.test_faith_weapon_prayers import use_for
        from towr.domain.weapon_catalog import WeaponKind
        paid=source(PrayerId.HOARFROSTS_CHILL)
        use=use_for(WeaponKind.SWORD)
        actual=witness(use)
        owned=HoarfrostKernelStagger(paid,'pc',actual.request,actual.resolution)
        self.assertTrue(owned.triggered)
        self.assertIs(owned.request,actual.request)
        self.assertIs(owned.result,actual.resolution)
        test=PrayerTestRequest('victim',Skill.WILLPOWER,TestRequest(
            owned.impact_id+':hoarfrost-willpower',TestProfile(1,5)))
        reacted=HoarfrostReaction(owned,PrayerTestResult(test,resolve_test(test.test,SequenceRandom((10,)))))
        self.assertTrue(reacted.conditions.has(Condition.BROKEN))
        self.assertFalse(hasattr(owned,'impact_request'))
        self.assertFalse(hasattr(reacted,'attack'))
        for label,kwargs in (('miss',{'hit':False}),('direct-wound',{'damage':10})):
            with self.subTest(label=label):
                other=witness(use,label,**kwargs)
                inactive=HoarfrostKernelStagger(paid,'pc',other.request,other.resolution)
                self.assertFalse(inactive.triggered)
        with self.assertRaises((TypeError,ValueError)):
            replace(owned,result=replace(actual.resolution,target_state=actual.request.target_state))

    def test_owned_nonattack_wave_and_weapon_trait_trigger_real_immediate_willpower_without_extra_attack(self):
        for identifier in ('wave:non-melee','weapon:trait','bash:source'):
            with self.subTest(identifier=identifier):
                owned=impact(identifier)
                self.assertTrue(owned.triggered)
                result=reaction(owned)
                self.assertTrue(result.conditions.has(Condition.BROKEN))
                self.assertTrue(result.conditions.has(Condition.STAGGERED))
                self.assertEqual(result.broken_request.classification,EffectClassification.UNCLASSIFIED)
                self.assertFalse(hasattr(result,'attack'))
                self.assertFalse(hasattr(result,'action_slot'))
                self.assertFalse(reaction(owned,1).conditions.has(Condition.BROKEN))

    def test_repeated_stagger_price_is_canonical_but_does_not_create_a_new_stagger_trigger(self):
        before=ProfileInjuryState(0,3,conditions=ConditionState(frozenset((Condition.STAGGERED,))))
        owned=impact(state=before)
        self.assertFalse(owned.triggered)
        self.assertTrue(owned.impact_result.state.conditions.has(Condition.PRONE))
        with self.assertRaises(ValueError):reaction(owned)
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.STAGGERED,Condition.PRONE))))
        wound=impact(state=body,policy=TargetInjuryPolicy.PLAYER,values=(4,),choice=StaggerChoice.SUFFER_WOUND)
        self.assertFalse(wound.triggered)
        self.assertIsNotNone(wound.impact_result.pending_character_wound)

    def test_false_inflictor_foreign_test_forged_result_and_replayed_reactions_are_rejected(self):
        owned=impact()
        with self.assertRaises(ValueError):replace(owned,inflictor_actor_id='other')
        with self.assertRaises(ValueError):replace(owned,impact_result=replace(owned.impact_result,state=owned.impact_request.target_state))
        result=reaction(owned)
        with self.assertRaises(ValueError):HoarfrostReactionHistory((result,result))
        with self.assertRaises(ValueError):replace(result,willpower=replace(result.willpower,
            source=replace(result.willpower.source,actor_id='pc')))
        forged=deepcopy(result)
        object.__setattr__(forged,'broken_result',None)
        with self.assertRaises(TypeError):HoarfrostReactionHistory((forged,))
