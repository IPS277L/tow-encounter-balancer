"""Actual paid Last Rites preparations, without claiming native admission."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_prayer_action import description
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.faith_undead_prayer_models import (
    FaithCorpseFact,LastRitesConsecration,LastRitesMinionDestruction,LastRitesWoundPreparation,
)
from towr.domain.faith_world_context_models import FaithWorldContext
from towr.domain.injury_models import ProfileWoundResult,ProfileInjuryState
from towr.domain.pc_last_rites_models import (
    prepare_pc_last_rites,PcLastRitesPrayerEffect,PcLastRitesWoundImpact,validate_pc_last_rites_effect,
    execute_pc_last_rites_effect,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind
from towr.domain.test_models import Skill
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleRollResult
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle


def scene(*,policy=TargetInjuryPolicy.MINION,corpse=False,undead=True):
    initial=description(PrayerId.LAST_RITES)
    if policy is TargetInjuryPolicy.CHAMPION:
        enemy=replace(npc(),injury_policy=policy,endurance=4).participant('minion1')
        initial=replace(initial,enemies=(enemy,))
    elif policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
        from tests.support.pc_melee_fixtures import make_pc_melee_scenario
        old=make_pc_melee_scenario().enemies[0]
        protection=replace(old.definition.protection[0],skill=Skill.ATHLETICS,
            source_rule_id='authored:undead:athletics')
        enemy=replace(old,definition=replace(old.definition,injury_policy=policy,wound_limit=3,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:fixture-monster') if policy is TargetInjuryPolicy.MONSTROSITY else None,
            protection=(protection,)),
            state=replace(old.state,injury=ProfileInjuryState(0,3)))
        initial=replace(initial,enemies=(enemy,))
    field=prepare_pc_melee_state(initial).battlefield
    context=replace(initial.battlefield.faith_context,
        creatures=() if undead is None else (FaithCreatureFact('minion1',undead),))
    if corpse:
        body=FaithCorpseFact('corpse',field.spatial.placement_for('pc').zone_id,'gm:corpse','gm:death',('pc',))
        context=replace(context,world=FaithWorldContext(context.gm_confirmation_id,('pc','minion1'),corpses=(body,)))
    return replace(initial,battlefield=replace(initial.battlefield,faith_context=context))


def prepared(*,policy=TargetInjuryPolicy.MINION,corpse=False,undead=True):
    before=prepare_pc_melee_state(scene(policy=policy,corpse=corpse,undead=undead))
    target='corpse' if corpse else 'minion1'
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.LAST_RITES,(target,)))
    return before,action,prepare_pc_last_rites(before,action)


def wound_effect(preparation,values=(3,)):
    if preparation.policy is TargetInjuryPolicy.CHAMPION or preparation.policy is TargetInjuryPolicy.PLAYER:
        result=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest(
            preparation.wound.id+':lifecycle',preparation.creature.actor_id,preparation.wound),SequenceRandom(values))
    else:result=resolve_profile_wound(preparation.wound)
    return PcLastRitesPrayerEffect(PcLastRitesWoundImpact(preparation,result))


class PcLastRitesSourceTests(TestCase):
    def test_actual_portal_undead_fact_is_shared_without_duplicate_creature_declaration(self):
        from towr.domain.faith_portal_scene_models import FaithPortalScene
        from towr.domain.faith_undead_prayer_models import FaithUndeadCreatureFact,UndeadMind
        base=scene(undead=None);context=base.battlefield.faith_context
        portal=FaithPortalScene(context.gm_confirmation_id,
            undead_minds=(FaithUndeadCreatureFact('gm:actual-mind','minion1',UndeadMind.SENTIENT),))
        before=prepare_pc_melee_state(replace(base,battlefield=replace(base.battlefield,
            faith_context=replace(context,portal_scene=portal))))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.LAST_RITES,('minion1',)))
        value=prepare_pc_last_rites(before,action)
        self.assertEqual(value.creature.gm_confirmation_id,'gm:actual-mind')
        self.assertEqual(value.creature.actor_id,'minion1')
        self.assertEqual(context.creatures,())

    def test_runtime_corpse_observation_requires_actual_death_and_existing_physical_identity(self):
        from towr.domain.pc_last_rites_models import PcCorpseObservationProof,validate_pc_corpse_observation
        before=prepare_pc_melee_state(scene(corpse=True))
        original=before.source.battlefield.faith_context.world.corpses[0]
        false_body=replace(original,corpse_id='minion1')
        with self.assertRaisesRegex(ValueError,'known life'):
            validate_pc_corpse_observation(before,PcCorpseObservationProof('gm:observed-live',before,false_body))
        with self.assertRaisesRegex(ValueError,'overwrite'):
            validate_pc_corpse_observation(before,PcCorpseObservationProof('gm:duplicate-corpse',before,original))
        actual=replace(original,corpse_id='actual:later-corpse',gm_confirmation_id='gm:later-corpse',
            death_confirmation_id='gm:later-death')
        validate_pc_corpse_observation(before,PcCorpseObservationProof('gm:actual-later',before,actual))
        with self.assertRaisesRegex(ValueError,'ritual participants'):
            validate_pc_corpse_observation(before,PcCorpseObservationProof('gm:absent-ritual',before,
                replace(actual,ritual_access_actor_ids=('absent',))))

    def test_corpse_and_minion_effects_never_draw_wound_dice(self):
        class NoDice:
            def randint(self,*args):raise AssertionError('Last Rites corpse/Minion branch has no Wound roll')
        for corpse in (False,True):
            with self.subTest(corpse=corpse):
                before,action,prepared_effect=prepared(corpse=corpse)
                actual=execute_pc_last_rites_effect(before,action,NoDice())
                self.assertEqual(actual.effect,prepared_effect)
                validate_pc_last_rites_effect(before,action,actual)

    def test_external_corpse_keeps_the_original_gm_object_without_a_fake_actor(self):
        before,action,value=prepared(corpse=True)
        self.assertIs(type(value),LastRitesConsecration)
        self.assertEqual(value.corpse,before.source.battlefield.faith_context.world.corpses[0])
        self.assertNotIn('corpse',tuple(row.entity_id for row in before.battlefield.spatial.placements))
        validate_pc_last_rites_effect(before,action,PcLastRitesPrayerEffect(value))
        self.assertEqual(action.actor_fate,before.participant('pc').fate)

    def test_a_corpse_fact_cannot_overwrite_a_known_living_or_protected_body(self):
        initial=scene(corpse=True);context=initial.battlefield.faith_context
        body=replace(context.world.corpses[0],corpse_id='minion1')
        initial=replace(initial,battlefield=replace(initial.battlefield,
            faith_context=replace(context,world=replace(context.world,corpses=(body,)))))
        before=prepare_pc_melee_state(initial)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.LAST_RITES,('minion1',)))
        with self.assertRaisesRegex(ValueError,'known living'):
            prepare_pc_last_rites(before,action)

    def test_real_minion_destruction_needs_no_wound_dice_or_staggered(self):
        before,action,value=prepared()
        self.assertIs(type(value),LastRitesMinionDestruction)
        self.assertEqual(value.previous_state,before.enemy('minion1').state.injury)
        self.assertEqual(value.state.wounds,value.previous_state.wounds)
        self.assertEqual(value.state.conditions,value.previous_state.conditions)
        self.assertTrue(value.state.defeated)
        validate_pc_last_rites_effect(before,action,PcLastRitesPrayerEffect(value))
        self.assertFalse(hasattr(value,'wound'))

    def test_unknown_or_explicitly_non_undead_cannot_be_relabelled(self):
        for undead in (False,None):
            with self.subTest(undead=undead):
                before=prepare_pc_melee_state(scene(undead=undead))
                action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.LAST_RITES,('minion1',)))
                with self.assertRaises(ValueError):prepare_pc_last_rites(before,action)

    def test_ridden_non_monstrosity_does_not_gain_a_fake_independent_target_position(self):
        from towr.domain.pc_mount_models import CombatMount
        initial=scene()
        initial=replace(initial,party=(replace(initial.party[0],mount=CombatMount.SKELETAL_STEED),),
            facts=replace(initial.facts,unmounted=False))
        before=prepare_pc_melee_state(initial)
        target='pc:mount'
        self.assertNotIn(target,tuple(row.entity_id for row in before.battlefield.spatial.placements))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.LAST_RITES,(target,)))
        with self.assertRaisesRegex(ValueError,'not a separate Last Rites target'):
            prepare_pc_last_rites(before,action)

    def test_champion_retains_ordinary_pending_roll_and_brute_its_real_one_wound(self):
        for policy in (TargetInjuryPolicy.CHAMPION,TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
            with self.subTest(policy=policy):
                before,action,value=prepared(policy=policy)
                self.assertIs(type(value),LastRitesWoundPreparation)
                effect=wound_effect(value)
                validate_pc_last_rites_effect(before,action,effect)
                actual=effect.effect.result
                if policy is TargetInjuryPolicy.CHAMPION:
                    self.assertIs(type(actual),CharacterWoundLifecycleRollResult)
                    self.assertEqual(len(actual.wound_result.state.wounds),1)
                    self.assertFalse(actual.near_miss_eligible)
                else:
                    self.assertIs(type(actual),ProfileWoundResult)
                    self.assertEqual(actual.wounds_inflicted,1)
                    self.assertFalse(actual.state.defeated)

    def test_brute_monstrosity_admission_keeps_single_attack_and_protection_guards(self):
        for policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
            initial=scene(policy=policy)
            enemy=initial.enemies[0]
            with self.subTest(policy=policy):
                prepare_pc_melee_state(initial)
                extra=replace(enemy.definition.attacks[0],id='extra:attack')
                with self.assertRaises((TypeError,ValueError)):
                    definition=replace(enemy.definition,attacks=(*enemy.definition.attacks,extra))
                    replace(initial,enemies=(replace(enemy,definition=definition),))
                original=enemy.definition.protection[0]
                extra=replace(original,source_rule_id='extra:protection',
                    skill=Skill.ATHLETICS if original.skill is not Skill.ATHLETICS else Skill.DEFENCE)
                with self.assertRaises((TypeError,ValueError)):
                    definition=replace(enemy.definition,protection=(*enemy.definition.protection,extra))
                    replace(initial,enemies=(replace(enemy,definition=definition),))

    def test_numeric_monstrosity_keeps_explicit_profile_hp_and_injury_role(self):
        from towr.domain.injury_models import CharacterInjuryState
        initial=scene(policy=TargetInjuryPolicy.MONSTROSITY)
        enemy=initial.enemies[0]
        self.assertEqual(enemy.definition.wound_limit,3)
        self.assertIs(type(enemy.state.injury),ProfileInjuryState)
        for limit in (None,True,0,-1):
            with self.subTest(limit=limit),self.assertRaises((TypeError,ValueError)):
                replace(enemy.definition,wound_limit=limit)
        with self.assertRaises((TypeError,ValueError)):
            replace(enemy,state=replace(enemy.state,injury=CharacterInjuryState()))
        with self.assertRaises((TypeError,ValueError)):
            replace(enemy,state=replace(enemy.state,injury=ProfileInjuryState(0,2)))

    def test_foreign_gm_payment_body_and_corrupted_wound_are_not_repaired(self):
        before,action,value=prepared()
        with self.assertRaises(ValueError):
            validate_pc_last_rites_effect(before,action,PcLastRitesPrayerEffect(
                replace(value,creature=replace(value.creature,gm_confirmation_id='gm:foreign'))))
        forged=deepcopy(value);object.__setattr__(forged.state,'wounds',1)
        with self.assertRaises((TypeError,ValueError)):
            PcLastRitesPrayerEffect(forged)
        before,action,value=prepared(policy=TargetInjuryPolicy.CHAMPION)
        effect=wound_effect(value)
        with self.assertRaises(ValueError):
            replace(effect.effect,result=replace(effect.effect.result,
                source_request=replace(effect.effect.result.source_request,id='foreign')))
        with self.assertRaises(ValueError):
            replace(value,wound=replace(value.wound,base_dice=2))
