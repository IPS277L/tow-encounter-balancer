"""Witness actual catastrophic Miscasts without introducing protection rules."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import pickle
from unittest import TestCase

from tests.helpers import SequenceRandom
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_morr_miscast_models import MorrCatastrophicMiscast
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.magic_models import MiscastRollRequest,WizardMagicState
from towr.domain.miscast_effect_models import MiscastCatastrophicDeathRequest,MiscastEffectTarget
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.rules.miscast_effect_resolution import resolve_catastrophic_death
from towr.rules.miscast_resolution import resolve_miscast_roll


def actual(*,policy=TargetInjuryPolicy.PLAYER,body=None,bonus=0):
    if body is None:
        body=(CharacterInjuryState() if policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION)
              else ProfileInjuryState(0,1 if policy is TargetInjuryPolicy.MINION else 3))
    magic=WizardMagicState(miscast_dice=4-bonus)
    request=MiscastRollRequest('actual:miscast','actual:casting','caster',4-bonus,bonus)
    roll=resolve_miscast_roll(request,magic,SequenceRandom((10,10,10,9)))
    effect=MiscastCatastrophicDeathRequest('actual:catastrophe',roll.effect_request,magic,
        MiscastEffectTarget('caster',policy,body))
    result=resolve_catastrophic_death(effect)
    return MorrCatastrophicMiscast(request,roll,effect,result)


def changed(value,field,replacement):
    copy=deepcopy(value)
    object.__setattr__(copy,field,replacement)
    return copy


class MorrCatastrophicMiscastTests(TestCase):
    def test_actual_character_death_preserves_destruction_and_original_body(self):
        conditions=ConditionState(frozenset((Condition.PRONE,)))
        body=CharacterInjuryState(conditions=conditions)
        witness=actual(body=body)
        self.assertIs(witness.previous_state,body)
        self.assertFalse(body.dead)
        self.assertTrue(witness.state.dead)
        self.assertEqual(witness.state.conditions,conditions)
        self.assertEqual(witness.state.wounds,body.wounds)
        self.assertEqual(witness.target_id,'caster')
        self.assertEqual(witness.source_id,'actual:miscast')
        self.assertEqual(witness.cause_key,('catastrophic_miscast','actual:miscast'))
        self.assertTrue(witness.fatal)
        self.assertTrue(witness.body_destroyed)
        self.assertFalse(witness.can_be_reanimated)
        self.assertEqual(witness.result.magic_state,WizardMagicState())
        self.assertEqual(witness.roll.state.miscast_dice,4)

    def test_all_actual_injury_policies_retain_their_own_transition(self):
        for policy in TargetInjuryPolicy:
            with self.subTest(policy=policy):
                witness=actual(policy=policy)
                self.assertTrue(witness.fatal)
                self.assertTrue(witness.body_destroyed)
                self.assertFalse(witness.can_be_reanimated)
                if policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION):
                    self.assertTrue(witness.state.dead)
                else:
                    self.assertTrue(witness.state.defeated)
                    self.assertEqual(witness.state.wounds,witness.state.wound_limit)
                    self.assertEqual(witness.previous_state.wounds,0)

    def test_bonus_die_replays_the_actual_trace_not_a_synthetic_total(self):
        witness=actual(bonus=1)
        self.assertEqual(witness.roll_request.pool_dice_count,3)
        self.assertEqual(witness.roll.roll_values,(10,10,10,9))
        self.assertEqual(witness.roll.total,39)
        self.assertEqual(witness.roll.effect_request.bonus_dice,1)

    def test_rejects_changed_roll_source_and_trace(self):
        witness=actual()
        mutations=(('request_id','other'),('target_id','other'),('roll_values',(10,10,10,10)),
            ('roll_values',[10,10,10,9]),('total',40),('total',True),
            ('applied_rule_ids',('invented',)),('state',WizardMagicState(miscast_dice=3)),
            ('entry',replace(witness.roll.entry,minimum=38)),
            ('effect_request',replace(witness.roll.effect_request,resolution_id='other')))
        for field,value in mutations:
            with self.subTest(field=field,value=value),self.assertRaises((TypeError,ValueError)):
                replace(witness,roll=changed(witness.roll,field,value))

    def test_rejects_changed_effect_target_source_pool_and_policy(self):
        witness=actual()
        mutations=(('source',replace(witness.effect_request.source,target_id='other')),
            ('source',changed(witness.effect_request.source,'bonus_dice',False)),
            ('magic_state',WizardMagicState(miscast_dice=3)),
            ('caster',replace(witness.effect_request.caster,target_id='other')),
            ('caster',changed(witness.effect_request.caster,'policy','player')))
        for field,value in mutations:
            with self.subTest(field=field,value=value),self.assertRaises((TypeError,ValueError)):
                replace(witness,effect_request=changed(witness.effect_request,field,value))

    def test_rejects_fabricated_death_destruction_or_reanimation_outcomes(self):
        witness=actual()
        mutations=(('request_id','other'),('caster_id','other'),('dead',False),('dead',1),
            ('body_destroyed',False),('can_be_reanimated',True),
            ('state',witness.previous_state),('magic_state',witness.roll.state),
            ('applied_rule_ids',('invented',)))
        for field,value in mutations:
            with self.subTest(field=field,value=value),self.assertRaises((TypeError,ValueError)):
                replace(witness,result=changed(witness.result,field,value))

    def test_actual_lower_row_cannot_be_relabelled_catastrophic(self):
        witness=actual()
        lower=resolve_miscast_roll(witness.roll_request,witness.roll.state,SequenceRandom((10,10,10,8)))
        with self.assertRaises(ValueError):replace(witness,roll=lower)

    def test_no_resurrection_of_an_already_dead_or_defeated_source(self):
        witness=actual()
        dead_target=replace(witness.effect_request.caster,state=replace(witness.previous_state,dead=True))
        with self.assertRaises(ValueError):
            replace(witness,effect_request=replace(witness.effect_request,caster=dead_target))
        profile=actual(policy=TargetInjuryPolicy.MINION)
        defeated=replace(profile.effect_request.caster,state=profile.state)
        with self.assertRaises(ValueError):
            replace(profile,effect_request=replace(profile.effect_request,caster=defeated))

    def test_effect_alias_retains_original_roll_identity(self):
        witness=actual()
        alias=replace(witness.effect_request,id='another:effect-alias')
        second=replace(witness,effect_request=alias,result=resolve_catastrophic_death(alias))
        self.assertNotEqual(witness.result.request_id,second.result.request_id)
        self.assertEqual(witness.source_id,second.source_id)
        self.assertEqual(witness.cause_key,second.cause_key)
        self.assertEqual(witness.state,second.state)

    def test_rejects_mutable_body_banks_and_noncanonical_rule(self):
        witness=actual()
        body=changed(witness.previous_state,'wounds',[])
        caster=changed(witness.effect_request.caster,'state',body)
        with self.assertRaises((TypeError,ValueError)):
            replace(witness,effect_request=changed(witness.effect_request,'caster',caster))
        with self.assertRaises(ValueError):
            replace(witness,roll_request=replace(witness.roll_request,rule_id='invented'))

    def test_witness_is_immutable_picklable_and_does_not_grant_protection(self):
        witness=actual()
        self.assertEqual(pickle.loads(pickle.dumps(witness)),witness)
        with self.assertRaises(FrozenInstanceError):witness.roll=None
        self.assertFalse(hasattr(witness,'protected'))
        self.assertFalse(hasattr(witness,'contact'))
