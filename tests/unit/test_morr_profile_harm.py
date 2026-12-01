"""Further harm uses a real living defeated body, never a reset profile."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_shared_protection import body_ledger
from towr.domain.attack_models import (
    AttackRequest,DamageImpactSpec,DamageProfile,ResilienceProfile,ProneBeforeGiveGroundSpec,ConditionOnHitSpec,
)
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_morr_death_models import MorrProfileWound,append_morr_mortality
from towr.domain.injury_models import (
    AdditionalProfileWound,ProfileInjuryState,ProfileNpcType,ProfileWoundRequest,
    WoundNegationOption,validate_profile_wound_result_provenance,
)
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
from towr.domain.resolution_models import KernelAttackRequest,StaggerImpactRequest,TargetInjuryPolicy
from towr.domain.test_models import TestProfile,TestRequest
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.kernel import resolve_kernel_attack,profile_wound_request_for_kernel
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


def defeated(*,limit=1,disposition=NpcDefeatDisposition.KILLED,conditions=None):
    initial=body_ledger(body=ProfileInjuryState(0,limit,ConditionState() if conditions is None else conditions))
    policy=ProfileNpcType.MINION if limit==1 else ProfileNpcType.BRUTE
    request=ProfileWoundRequest('first:wound',policy,initial.state,base_wounds=limit)
    return append_morr_mortality(initial,MorrProfileWound('hero',request,resolve_profile_wound(request),
        MinionDefeatDecision('foe','hero',disposition,True)))


def later_request(ledger,*,source='later:wound',additional=(),negations=()):
    return ProfileWoundRequest(source,ProfileNpcType.MINION if ledger.state.wound_limit==1 else ProfileNpcType.BRUTE,
        ledger.state,additional,negation_options=negations,target_id='hero',
        living_profile_harm=MorrProfileHarmPermission(ledger,source))


class Negate:
    def choose_profile_wound_negation(self,*,options,**_):return options[0].rule_id


class MorrProfileHarmTests(TestCase):
    def test_unchanged_hp_does_not_allow_reusing_a_stale_mortality_prefix(self):
        from tests.unit.test_faith_morr_death import released
        initial=defeated(disposition=NpcDefeatDisposition.DISARMED_AND_SURRENDERED)
        request=later_request(initial)
        receipt=MorrProfileWound('hero',request,resolve_profile_wound(request),
            MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True))
        current=append_morr_mortality(initial,released(initial.current_contact))
        self.assertEqual(current.state,initial.state)
        self.assertFalse(current.dead)
        with self.assertRaisesRegex(ValueError,'complete mortality prefix'):
            append_morr_mortality(current,receipt)

    def test_fully_negated_further_wound_preserves_the_existing_cause_without_new_death(self):
        ledger=defeated()
        request=later_request(ledger,negations=(WoundNegationOption('RULE-TEST:ward'),))
        result=resolve_profile_wound(request,decisions=Negate())
        updated=append_morr_mortality(ledger,MorrProfileWound('hero',request,result))
        self.assertEqual(updated.pending_causes,ledger.pending_causes)
        self.assertEqual(updated.state,ledger.state)
        self.assertFalse(updated.dead)
        with self.assertRaisesRegex(ValueError,'new defeat disposition'):
            MorrProfileWound('hero',request,result,
                MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True))

    def test_actual_further_wound_keeps_clamped_hp_defeat_and_each_mortal_source(self):
        for limit in (1,3):
            with self.subTest(limit=limit):
                original=defeated(limit=limit)
                request=later_request(original)
                result=resolve_profile_wound(request)
                validate_profile_wound_result_provenance(request,result)
                self.assertEqual(result.wounds_requested,1)
                self.assertEqual(result.wounds_inflicted,1)
                self.assertEqual(result.state.wounds,limit)
                self.assertEqual(result.state.wound_limit,limit)
                self.assertTrue(result.state.defeated)
                updated=append_morr_mortality(original,MorrProfileWound('hero',request,result,
                    MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True)))
                self.assertFalse(updated.dead)
                self.assertEqual(len(updated.pending_causes),2)
                self.assertEqual(tuple(cause.source_id for cause in updated.pending_causes),('first:wound','later:wound'))

    def test_additional_and_negated_wounds_have_real_accepted_counts_above_hp_capacity(self):
        ledger=defeated()
        option=WoundNegationOption('RULE-TEST:ward')
        request=later_request(ledger,additional=(AdditionalProfileWound('RULE-TEST:extra',2),),negations=(option,))
        result=resolve_profile_wound(request,decisions=Negate())
        self.assertEqual((result.wounds_requested,result.wounds_negated,result.wounds_inflicted),(3,1,2))
        self.assertEqual(result.state.wounds,1)
        self.assertTrue(result.state.defeated)
        request=later_request(ledger,negations=(option,))
        result=resolve_profile_wound(request,decisions=Negate())
        self.assertEqual(result.wounds_inflicted,0)
        self.assertEqual(result.state,ledger.state)
        validate_profile_wound_result_provenance(request,result)
        with self.assertRaises(ValueError):
            validate_profile_wound_result_provenance(request,replace(result,wounds_inflicted=1))

    def test_nonlethal_defeat_remains_alive_without_an_active_contact(self):
        from tests.unit.test_faith_morr_death import released
        ledger=defeated(disposition=NpcDefeatDisposition.DISARMED_AND_SURRENDERED)
        unprotected=append_morr_mortality(ledger,released(ledger.current_contact))
        self.assertFalse(unprotected.dead)
        self.assertFalse(unprotected.protected)
        request=later_request(unprotected)
        result=resolve_profile_wound(request)
        nonlethal=append_morr_mortality(unprotected,MorrProfileWound('hero',request,result,
            MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KNOCKED_OUT,True)))
        self.assertFalse(nonlethal.dead)
        killed=append_morr_mortality(unprotected,MorrProfileWound('hero',request,result,
            MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True)))
        self.assertTrue(killed.dead)
        with self.assertRaisesRegex(ValueError,'confirmed dead'):
            MorrProfileHarmPermission(killed,'after:death')

    def test_complete_body_target_source_and_exact_types_are_mandatory(self):
        ledger=defeated()
        request=later_request(ledger)
        for changes in ({'living_profile_harm':True},{'target_id':'other'},{'target_id':None},
                {'id':'different:wound'},{'state':replace(ledger.state,conditions=ConditionState(frozenset((Condition.PRONE,))))}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):
                replace(request,**changes)
        with self.assertRaises((TypeError,ValueError)):
            MorrProfileHarmPermission(ledger,'first:wound')
        with self.assertRaises((TypeError,ValueError)):
            MorrProfileHarmPermission(body_ledger(body=ProfileInjuryState(0,1)),'future:wound')
        forged=deepcopy(request.living_profile_harm)
        object.__setattr__(forged.ledger,'dead',1)
        with self.assertRaises((TypeError,ValueError)):
            replace(request,living_profile_harm=forged)
        with self.assertRaises(ValueError):
            resolve_profile_wound(replace(request,living_profile_harm=None))

    def test_kernel_direct_hit_forwards_permission_and_emits_actual_profile_change(self):
        ledger=defeated()
        attack=AttackRequest('attack',TestRequest('attack:test',TestProfile(1,5)),None,
            DamageImpactSpec(DamageProfile(7),ResilienceProfile(3)),True,False)
        request=KernelAttackRequest('later','hero',attack,TargetInjuryPolicy.MINION,ledger.state,False,False,
            living_profile_harm=MorrProfileHarmPermission(ledger,'later:wound'))
        result=resolve_kernel_attack(request,SequenceRandom((1,)))
        source=profile_wound_request_for_kernel(request,result)
        self.assertEqual(source,later_request(ledger))
        self.assertEqual(result.profile_wound.wounds_inflicted,1)
        self.assertEqual(result.target_state.wounds,1)
        self.assertTrue(result.target_state.defeated)
        self.assertIn(result.profile_wound.state_change,result.follow_ups)
        with self.assertRaises((TypeError,ValueError)):
            replace(request,target_id='foreign')
        forged=deepcopy(request)
        object.__setattr__(forged.living_profile_harm.ledger,'dead',True)
        with self.assertRaises((TypeError,ValueError)):
            resolve_kernel_attack(forged,SequenceRandom((1,)))

    def test_actual_repeated_stagger_can_harm_defeated_profile_without_reset(self):
        # The first real Wound clears Staggered. Build a separate actual
        # initial nonlethal profile body with Staggered for the next effect.
        from towr.domain.minion_defeat_models import MinionDefeatDecision
        from towr.domain.faith_morr_death_models import MorrMortalityLedger
        initial=body_ledger(body=ProfileInjuryState(0,1))
        state=ProfileInjuryState(1,1,ConditionState(frozenset((Condition.STAGGERED,Condition.PRONE))),True)
        ledger=MorrMortalityLedger('hero','battle',state,initial.prayer,initial.contact,
            initial_profile_decision=MinionDefeatDecision('foe','hero',NpcDefeatDisposition.DISARMED_AND_SURRENDERED,True))
        request=StaggerImpactRequest('later','hero',TargetInjuryPolicy.MINION,state,False,False,
            living_profile_harm=MorrProfileHarmPermission(ledger,'later:wound'))
        result=resolve_stagger_impact(request,SequenceRandom(()))
        self.assertTrue(result.stagger.wound_requested)
        self.assertEqual(result.profile_wound.wounds_inflicted,1)
        self.assertEqual(result.state.wounds,1)
        self.assertTrue(result.state.defeated)
        self.assertFalse(result.state.conditions.has(Condition.STAGGERED))
        self.assertTrue(result.state.conditions.has(Condition.PRONE))

        attack=AttackRequest('attack',TestRequest('attack:test',TestProfile(1,5)),None,
            DamageImpactSpec(DamageProfile(0),ResilienceProfile(3)),True,False)
        kernel=KernelAttackRequest('later','hero',attack,TargetInjuryPolicy.MINION,state,False,False,
            living_profile_harm=request.living_profile_harm)
        resolved=resolve_kernel_attack(kernel,SequenceRandom((1,)))
        self.assertTrue(resolved.stagger.wound_requested)
        self.assertEqual(resolved.profile_wound.wounds_inflicted,1)
        self.assertTrue(resolved.target_state.defeated)
        source=profile_wound_request_for_kernel(kernel,resolved)
        self.assertEqual(source.state,state)
        self.assertEqual(source.living_profile_harm,request.living_profile_harm)

    def test_pre_stagger_trait_retains_its_complete_source_when_preparing_the_wound(self):
        from towr.rules.kernel import _apply_pre_stagger_secondary
        ledger=defeated()
        trait=ProneBeforeGiveGroundSpec('RULE-TEST:crushing-weight')
        attack=AttackRequest('attack',TestRequest('attack:test',TestProfile(1,5)),None,
            DamageImpactSpec(DamageProfile(7),ResilienceProfile(3)),True,False,
            secondary_effects=(trait,ConditionOnHitSpec(Condition.DRAINED,'RULE-TEST:on-hit')))
        kernel=KernelAttackRequest('later','hero',attack,TargetInjuryPolicy.MINION,ledger.state,False,False,
            living_profile_harm=MorrProfileHarmPermission(ledger,'later:wound'))
        prepared,_=_apply_pre_stagger_secondary(kernel)
        self.assertEqual(prepared.living_profile_harm.pre_stagger_source,kernel)
        self.assertTrue(prepared.target_state.conditions.has(Condition.PRONE))
        self.assertEqual(prepared.living_profile_harm.state,prepared.target_state)
        result=resolve_kernel_attack(kernel,SequenceRandom((1,)))
        self.assertTrue(result.target_state.conditions.has(Condition.PRONE))
        self.assertTrue(result.target_state.conditions.has(Condition.DRAINED))
        self.assertEqual(result.profile_wound.wounds_inflicted,1)
        source=profile_wound_request_for_kernel(kernel,result)
        self.assertEqual(source.living_profile_harm,prepared.living_profile_harm)
        self.assertEqual(source.state,prepared.target_state)
        self.assertFalse(source.state.conditions.has(Condition.DRAINED))
        for changed in (replace(result,profile_wound=replace(result.profile_wound,wounds_inflicted=0)),
                replace(result,attack=replace(result.attack,success_margin=2)),
                replace(result,target_state=result.profile_wound.state)):
            with self.assertRaises((TypeError,ValueError)):
                profile_wound_request_for_kernel(kernel,changed)
        with self.assertRaises((TypeError,ValueError)):
            replace(prepared.living_profile_harm,pre_stagger_source=replace(kernel,
                attack=replace(attack,secondary_effects=())))
