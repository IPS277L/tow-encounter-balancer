"""Deterministic C54 life expiry; no native frames or Wounds are fabricated."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_miracle_healing_models import MiracleBodyFunction
from towr.domain.faith_miracle_revival_models import MorrMiracleReturn,resolve_morr_miracle_return
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,ProfileDirectDeathCause,ProfileDecapitationCause,ProfileMiracleLifeEndCause,
    WoundRecord,WoundEffectRequest,
)
from towr.domain.pc_miracle_end_models import (
    MiracleLifeEndTransition,PcMiracleBattleEndProof,resolve_miracle_life_end,
)
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.wound_effect_resolution import resolve_wound_effect
from towr.rules.wound_table import lookup_wound


def returned(body):
    spec=MorrMiracleReturn('actual:morr:return','fallen:hero',(),0,(),
        MiracleBodyFunction(True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,True),True)
    return resolve_morr_miracle_return(spec,body,frozenset(),death_source_id='actual:prior:death')


def wounded_body(total):
    entry=lookup_wound(total).id
    dice=tuple([10]*(total//10)+([total%10] if total%10 else []))
    body=CharacterInjuryState((WoundRecord(1,entry,total,dice),))
    return resolve_wound_effect(WoundEffectRequest('actual:injury:effect',1,entry,
        'RULE-WOUND-TABLE:'+entry.value),body).state


class MiracleLifeEndTests(TestCase):
    def test_expiry_preserves_all_injuries_and_conditions_without_an_additional_wound(self):
        life=returned(replace(wounded_body(15),dead=True))
        before=replace(life.after,conditions=life.after.conditions.with_condition(Condition.DRAINED))
        result=resolve_miracle_life_end(life,before,'actual:battle:end')
        self.assertTrue(result.after.dead)
        self.assertEqual(result.after,replace(before,dead=True))
        self.assertIs(result.before,before)
        self.assertIs(result.returned,life)
        self.assertTrue(result.returned.before.dead)
        self.assertFalse(result.returned.after.dead)
        self.assertEqual(result.after.wounds,before.wounds)
        self.assertEqual(result.after.active_wound_effects,before.active_wound_effects)
        self.assertEqual(result.after.conditions,before.conditions)
        self.assertFalse(hasattr(result,'roll'))
        self.assertFalse(hasattr(result,'fate'))
        self.assertFalse(hasattr(result,'daily_wounds'))
        self.assertEqual(replace(pickle.loads(pickle.dumps(result))),result)

    def test_new_injuries_acquired_after_return_survive_expiry(self):
        life=returned(CharacterInjuryState(dead=True))
        before=wounded_body(15)
        result=resolve_miracle_life_end(life,before,'actual:battle:end')
        self.assertEqual(result.after.wounds,before.wounds)
        self.assertEqual(result.after.active_wound_effects,before.active_wound_effects)
        self.assertTrue(result.after.dead)

    def test_profile_expiry_is_a_distinct_death_cause_without_filling_wound_counter(self):
        life=returned(ProfileInjuryState(1,3,defeated=True,
            defeat_cause=ProfileDecapitationCause('actual:prior:decapitation','fallen:hero')))
        before=replace(life.after,conditions=ConditionState(frozenset((Condition.DRAINED,))))
        result=resolve_miracle_life_end(life,before,'actual:battle:end')
        self.assertEqual(result.after.wounds,1)
        self.assertEqual(result.after.wound_limit,3)
        self.assertEqual(result.after.conditions,before.conditions)
        self.assertTrue(result.after.defeated)
        self.assertIs(type(result.after.defeat_cause),ProfileMiracleLifeEndCause)
        self.assertEqual(result.after.defeat_cause.source_id,'actual:battle:end:life-end:fallen:hero')
        self.assertEqual(life.before.defeat_cause.source_id,'actual:prior:decapitation')
        self.assertIsNone(life.after.defeat_cause)

    def test_profile_already_at_numeric_capacity_gets_only_the_new_mortal_cause(self):
        life=returned(ProfileInjuryState(2,2,defeated=True))
        result=resolve_miracle_life_end(life,life.after,'actual:battle:end')
        self.assertEqual(result.after.wounds,2)
        self.assertTrue(result.after.defeated)
        self.assertIs(type(result.after.defeat_cause),ProfileMiracleLifeEndCause)

    def test_a_character_or_profile_life_cannot_expire_twice(self):
        for life in (returned(CharacterInjuryState(dead=True)),
                returned(ProfileInjuryState(1,3,defeated=True,defeat_cause=ProfileDecapitationCause('actual:death','fallen:hero')))):
            result=resolve_miracle_life_end(life,life.after,'actual:battle:end')
            with self.subTest(life=life),self.assertRaises(ValueError):
                resolve_miracle_life_end(life,result.after,'other:battle:end')

    def test_expiry_cannot_replace_the_actual_returned_injury_family_or_capacity(self):
        character=returned(CharacterInjuryState(dead=True))
        profile=returned(ProfileInjuryState(1,3,defeated=True,defeat_cause=ProfileDecapitationCause('actual:death','fallen:hero')))
        for life,before in ((character,profile.after),(profile,character.after),
                (profile,replace(profile.after,wound_limit=4))):
            with self.subTest(life=life,before=before),self.assertRaises(ValueError):
                resolve_miracle_life_end(life,before,'actual:battle:end')

    def test_intrinsic_old_injury_source_cannot_be_discarded_or_replaced(self):
        life=returned(replace(wounded_body(15),dead=True))
        for before in (CharacterInjuryState(),wounded_body(14)):
            with self.subTest(before=before),self.assertRaises(ValueError):
                resolve_miracle_life_end(life,before,'actual:battle:end')

    def test_canonical_transition_rejects_extra_damage_healing_or_missing_death(self):
        life=returned(replace(wounded_body(15),dead=True))
        result=resolve_miracle_life_end(life,life.after,'actual:battle:end')
        with self.assertRaises(ValueError):replace(result,after=life.after)
        healed=replace(result.after,wounds=tuple(replace(wound,healed=True,treated=True) for wound in result.after.wounds),
            active_wound_effects=())
        with self.assertRaises(ValueError):replace(result,after=healed)
        profile=returned(ProfileInjuryState(1,3,defeated=True,defeat_cause=ProfileDecapitationCause('actual:death','fallen:hero')))
        result=resolve_miracle_life_end(profile,profile.after,'actual:battle:end')
        with self.assertRaises(ValueError):replace(result,after=replace(result.after,wounds=2))
        with self.assertRaises(ValueError):replace(result,after=replace(result.after,
            defeat_cause=ProfileDirectDeathCause('actual:battle:end')))

    def test_exact_life_and_ending_sources_reject_boolean_aliases_and_forged_cache(self):
        life=returned(CharacterInjuryState(dead=True))
        for ending in ('',' ',True,1,None):
            with self.subTest(ending=ending),self.assertRaises((TypeError,ValueError)):
                resolve_miracle_life_end(life,life.after,ending)
        with self.assertRaises(TypeError):resolve_miracle_life_end(object(),life.after,'actual:battle:end')
        forged=deepcopy(life)
        object.__setattr__(forged.after,'dead',True)
        with self.assertRaises((TypeError,ValueError)):
            resolve_miracle_life_end(forged,life.after,'actual:battle:end')
        with self.assertRaises(TypeError):PcMiracleBattleEndProof(object())

    def test_profile_cause_accepts_only_its_actual_source_and_canonical_rule(self):
        cause=ProfileMiracleLifeEndCause('actual:battle:end:life-end:fallen:hero')
        self.assertIn('miracle',cause.rule_id)
        for changes in ({'source_id':True},{'source_id':' '},{'rule_id':'RULE-MISCAST-TABLE:catastrophic_death'}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):replace(cause,**changes)
        life=returned(CharacterInjuryState(dead=True))
        with self.assertRaises(ValueError):
            MiracleLifeEndTransition(life,life.after,life.after,'actual:battle:end')
