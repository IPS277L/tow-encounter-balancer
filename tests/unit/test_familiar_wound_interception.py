"""Combatant replaces one actual Wound before table/Martyr, retaining real residual harm."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_familiar_models import familiar_talent
from tests.unit.test_k1_kernel import kernel_request,FixedKernelDecisions
from tests.unit.test_k1_hazard_resolution import exposure,avoidance_test
from tests.unit.test_k1_wound_lifecycle_resolution import roll_request
from tests.unit.test_k1_miscast_effect_resolution import effect_request
from towr.domain.condition_models import Condition,ConditionState,StaggerChoice
from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,FamiliarPresence
from towr.domain.familiar_lifecycle_models import FamiliarDestructionRequest,FamiliarDestructionResult
from towr.domain.familiar_wound_interception_models import intercept_familiar_wound,canonical_familiar_hazard
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundType,FixedCharacterWoundRequest,ProfileInjuryState,
    ProfileWoundRequest,ProfileNpcType,AdditionalProfileWound,WoundEntryId,WoundNegationOption,
    validate_profile_wound_result_provenance,
)
from towr.domain.magic_models import WizardMagicState
from towr.domain.miscast_effect_models import MiscastEarsRingingRequest,MiscastEffectTarget,MiscastInternalDamageRequest
from towr.domain.resolution_models import HazardResolutionRequest,StaggerImpactRequest,TargetInjuryPolicy
from towr.domain.talent_catalog import FamiliarEffect as E
from towr.domain.wound_lifecycle_models import FixedCharacterWoundLifecycleRequest
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.kernel import resolve_kernel_attack,profile_wound_request_for_kernel
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle,begin_fixed_character_wound_lifecycle
from towr.rules.miscast_effect_resolution import resolve_ears_ringing,resolve_internal_damage


class NoDice:
    def randint(self,*args):raise AssertionError('Familiar sacrifice cannot invent Wounds Table dice')


class CombatantDecisions(FixedKernelDecisions):
    def __init__(self,*,negation=None):
        super().__init__(negation=negation)
        self.access=FamiliarAccess((familiar_talent(E.COMBATANT),))
        self.facts=FamiliarFacts('familiar','gm:familiar',True,FamiliarPresence.MANIFESTED,True,True)
        self.calls=[];self.defer_calls=0
    def intercept_familiar_wound(self,*,request):
        self.calls.append(request)
        if not self.facts.alive or self.negation is not None:return None
        result=FamiliarDestructionResult(FamiliarDestructionRequest('replace:'+request.id,
            request.target_id,self.access,self.facts,wound=request))
        self.facts=result.state
        return result
    def defer_character_wound(self,*,request):
        self.defer_calls+=1
        return True
    def choose_profile_wound_negation(self,**kwargs):return self.negation


class FamiliarWoundInterceptionTests(TestCase):
    def test_character_intercepts_before_real_table_martyr_and_near_miss(self):
        for kind in CharacterWoundType:
            with self.subTest(kind=kind):
                request=roll_request(subject_type=kind)
                decisions=CombatantDecisions()
                result=roll_character_wound_lifecycle(request,NoDice(),decisions=decisions)
                self.assertIs(type(result),FamiliarDestructionResult)
                self.assertEqual(result.source.wound,request)
                self.assertEqual(request.wound.state,CharacterInjuryState())
                self.assertFalse(result.state.alive)
                self.assertFalse(hasattr(result,'table_roll'))
                self.assertEqual(decisions.defer_calls,0)
                self.assertEqual(replace(result),result)

    def test_fixed_wound_retains_its_real_entry_source_without_applying_it(self):
        request=FixedCharacterWoundLifecycleRequest('fixed','owner',FixedCharacterWoundRequest(
            'fixed:wound',CharacterInjuryState(),WoundEntryId.EARS_RINGING,11,'RULE-MAGIC:test'))
        result=begin_fixed_character_wound_lifecycle(request,decisions=CombatantDecisions())
        self.assertIs(type(result),FamiliarDestructionResult)
        self.assertEqual(result.source.wound,request)
        self.assertFalse(result.state.alive)
        self.assertEqual(request.wound.state.wounds,())

    def test_profile_sacrifice_replaces_exactly_one_count_and_preserves_full_original_request(self):
        request=ProfileWoundRequest('profile',ProfileNpcType.BRUTE,ProfileInjuryState(0,10),
            (AdditionalProfileWound('actual:trait',2),),base_wounds=3,target_id='owner')
        decisions=CombatantDecisions()
        result=resolve_profile_wound(request,decisions=decisions)
        self.assertEqual((result.wounds_requested,result.wounds_inflicted,result.wounds_negated),(5,4,0))
        self.assertEqual(result.state.wounds,4)
        self.assertEqual(result.familiar_destruction.source.wound,request)
        self.assertIsNone(result.negated_by_rule_id)
        validate_profile_wound_result_provenance(request,result)
        second=resolve_profile_wound(replace(request,id='next',state=result.state),decisions=decisions)
        self.assertIsNone(second.familiar_destruction)
        self.assertEqual(second.wounds_inflicted,5)
        forged=deepcopy(result);object.__setattr__(forged,'wounds_inflicted',5)
        with self.assertRaises(ValueError):validate_profile_wound_result_provenance(request,forged)

    def test_selected_cancellation_precedes_profile_sacrifice(self):
        request=ProfileWoundRequest('profile',ProfileNpcType.MINION,ProfileInjuryState(0,1),
            negation_options=(WoundNegationOption('selected:cancel'),),target_id='owner')
        decisions=CombatantDecisions(negation='selected:cancel')
        result=resolve_profile_wound(request,decisions=decisions)
        self.assertEqual(result.wounds_inflicted,0)
        self.assertEqual(decisions.calls,[])
        self.assertTrue(decisions.facts.alive)

    def test_kernel_keeps_actual_attack_and_body_without_a_fake_pending_wound(self):
        for policy,body in ((TargetInjuryPolicy.PLAYER,CharacterInjuryState()),
                (TargetInjuryPolicy.CHAMPION,CharacterInjuryState()),
                (TargetInjuryPolicy.MINION,ProfileInjuryState(0,1))):
            with self.subTest(policy=policy):
                request=kernel_request(policy=policy,state=body,base_damage=10)
                result=resolve_kernel_attack(request,SequenceRandom((1,1,1)),decisions=CombatantDecisions())
                self.assertEqual(result.target_state,body)
                self.assertIsNotNone(result.familiar_destruction)
                self.assertIsNone(result.character_wound)
                self.assertIsNone(result.pending_character_wound)
                self.assertIsNone(result.deferred_character_wound)
                self.assertEqual(result.follow_ups,())
                if policy is TargetInjuryPolicy.MINION:
                    self.assertEqual(profile_wound_request_for_kernel(request,result),result.familiar_destruction.source.wound)

    def test_repeated_stagger_uses_a_real_sacrifice_and_preserves_its_selected_choice(self):
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.STAGGERED,))))
        request=StaggerImpactRequest('repeat','owner',TargetInjuryPolicy.PLAYER,body,False,False)
        result=resolve_stagger_impact(request,NoDice(),decisions=CombatantDecisions())
        self.assertEqual(result.state,body)
        self.assertIs(result.stagger.selected_choice,StaggerChoice.SUFFER_WOUND)
        self.assertIsNotNone(result.familiar_destruction)
        self.assertIsNone(result.pending_character_wound)
        from towr.domain.faith_stagger_impact_models import canonical_faith_stagger_impact
        from towr.domain.pc_warped_form_models import canonical_warped_form_impact
        self.assertEqual(canonical_faith_stagger_impact(request,result),result)
        self.assertEqual(canonical_warped_form_impact(request,result),result)

    def test_hazard_preserves_independent_failure_condition_and_real_profile_remainder(self):
        hazard=exposure(rating=3,failure_conditions=(Condition.DRAINED,))
        for policy,body in ((TargetInjuryPolicy.PLAYER,CharacterInjuryState()),
                (TargetInjuryPolicy.BRUTE,ProfileInjuryState(0,10))):
            with self.subTest(policy=policy):
                request=HazardResolutionRequest('hazard','owner',hazard,avoidance_test(hazard,[10]),policy,body)
                result=resolve_hazard(request,NoDice(),decisions=CombatantDecisions())
                self.assertTrue(result.state.conditions.has(Condition.DRAINED))
                self.assertIsNotNone(result.familiar_destruction)
                self.assertIsNone(result.pending_character_wound)
                self.assertEqual(result.state.wounds,() if policy is TargetInjuryPolicy.PLAYER else 2)
                self.assertEqual(canonical_familiar_hazard(request,result),result)
                forged=replace(result,shortfall=1)
                with self.assertRaises(ValueError):canonical_familiar_hazard(request,forged)

    def test_fixed_miscast_and_internal_damage_propagate_actual_receipts(self):
        for policy,body in ((TargetInjuryPolicy.PLAYER,CharacterInjuryState()),
                (TargetInjuryPolicy.MINION,ProfileInjuryState(0,1))):
            with self.subTest(policy=policy):
                target=MiscastEffectTarget('wizard',policy,body)
                ears=MiscastEarsRingingRequest('ears',effect_request((8,9,9,9)),WizardMagicState(miscast_dice=4),(target,))
                result=resolve_ears_ringing(ears,decisions=CombatantDecisions()).targets[0]
                self.assertEqual(result.state,body)
                self.assertIsNotNone(result.familiar_destruction)
                self.assertIsNone(result.pending_fixed_character_wound)
                internal=MiscastInternalDamageRequest('internal',effect_request((7,8,8,8)),WizardMagicState(miscast_dice=4),target)
                result=resolve_internal_damage(internal,NoDice(),decisions=CombatantDecisions())
                self.assertEqual(result.state,body)
                self.assertIsNotNone(result.familiar_destruction)
                self.assertIsNone(result.pending_character_wound)

    def test_borrowed_or_untyped_receipt_cannot_replace_the_actual_preparation(self):
        request=roll_request();other=replace(request,id='another')
        actual=CombatantDecisions().intercept_familiar_wound(request=other)
        class Borrowed:
            def intercept_familiar_wound(self,**kwargs):return actual
        with self.assertRaisesRegex(ValueError,'complete actual'):
            intercept_familiar_wound(request,Borrowed())
        class Wrong:
            def intercept_familiar_wound(self,**kwargs):return True
        with self.assertRaises(TypeError):intercept_familiar_wound(request,Wrong())
