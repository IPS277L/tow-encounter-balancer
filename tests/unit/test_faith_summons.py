from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_prayer_conditions import source
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_summon_models import (SummonedNpcSource,SummonedNpcState,initial_summoned_npc_state,
    SummonedNpcWound,SummonedNpcHistory,SummonedNpcBattleEnd)
from towr.domain.injury_models import ProfileNpcType,ProfileWoundRequest
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.rules.injury_resolution import resolve_profile_wound


def summon(actor='pc'):
    return SummonedNpcSource(source(PrayerId.HOWL_OF_THE_WOLF,actor=actor,
        completed=('pc','ally') if actor=='npc' else ()))


class FaithSummonTests(TestCase):
    def test_full_printed_white_wolf_keeps_both_attacks_all_stats_skills_and_ability_sources(self):
        wolf=summon()
        profile=wolf.profile
        self.assertEqual((profile.weapon_skill,profile.ballistic_skill,profile.strength,profile.toughness,
            profile.initiative,profile.agility,profile.reason,profile.fellowship),(3,0,5,5,4,4,2,1))
        self.assertEqual(profile.skill_rating(Skill.WILLPOWER),4)
        self.assertEqual(profile.skill_rating(Skill.ENDURANCE),3)
        self.assertEqual(profile.skill_rating(Skill.CHARM),1)
        self.assertEqual(profile.characteristic_for_skill(Skill.BRAWN),5)
        self.assertEqual(tuple((attack.id,attack.test_profile.dice,attack.test_profile.threshold,attack.damage.base)
            for attack in wolf.definition.attacks),(('clamping_jaws',3,4,5),('rending_claws',3,4,6)))
        self.assertEqual(wolf.abilities.jaws_attack_id,'clamping_jaws')
        self.assertEqual(wolf.abilities.claws_attack_id,'rending_claws')
        self.assertTrue(wolf.abilities.pin_and_tear_rule_id)
        self.assertTrue(wolf.abilities.fearsome_rule_id)
        self.assertEqual(wolf.definition.wound_limit,2)

    def test_actual_owner_side_close_and_following_round_are_retained_without_free_turn_fate_or_mount(self):
        for actor,side in (('pc',CombatSide.PLAYERS_AND_ALLIES),('npc',CombatSide.OPPOSITION)):
            with self.subTest(actor=actor):
                wolf=summon(actor)
                state=initial_summoned_npc_state(wolf)
                self.assertEqual(state.snapshot.state.side,side)
                self.assertEqual(wolf.first_turn_round,wolf.prayer.activation.activation_round+1)
                self.assertIs(battlefield_range(wolf.initial_battlefield,actor,wolf.actor_id),RangedWeaponRange.CLOSE)
                self.assertEqual(state.snapshot.state.available_attack_ids,('clamping_jaws','rending_claws'))
                self.assertFalse(hasattr(state,'fate'))
                self.assertFalse(hasattr(state,'mount'))
                self.assertFalse(hasattr(state,'action_slots'))
                self.assertNotIn(wolf.actor_id,{row.entity_id for row in wolf.prayer.payment.round_state.participants})

    def test_each_real_wolf_has_its_own_wounds_and_first_wound_drained_through_the_existing_owner(self):
        one,two=initial_summoned_npc_state(summon()),initial_summoned_npc_state(summon('npc'))
        SummonedNpcHistory((one.source,two.source))
        request=ProfileWoundRequest('actual:one-wound',ProfileNpcType.BRUTE,one.snapshot.state.injury,target_id=one.source.actor_id)
        result=SummonedNpcWound(one,request,resolve_profile_wound(request))
        self.assertEqual(result.after.snapshot.state.injury.wounds,1)
        self.assertTrue(result.after.snapshot.state.injury.conditions.has(Condition.DRAINED))
        self.assertIsNotNone(result.drained_application)
        self.assertEqual(two.snapshot.state.injury.wounds,0)
        self.assertFalse(two.snapshot.state.injury.conditions.has(Condition.DRAINED))
        second=ProfileWoundRequest('actual:second-wound',ProfileNpcType.BRUTE,result.after.snapshot.state.injury,target_id=one.source.actor_id)
        defeated=SummonedNpcWound(result.after,second,resolve_profile_wound(second))
        self.assertTrue(defeated.after.snapshot.state.injury.defeated)
        self.assertFalse(defeated.after.vanished)

    def test_battle_end_and_exact_physical_source_cannot_be_forged_or_aliased(self):
        wolf=summon()
        state=initial_summoned_npc_state(wolf)
        terminal=SummonedNpcBattleEnd(wolf.prayer.activation.battle_id,'actual:battle-result',wolf.prayer.payment.round_state)
        self.assertTrue(replace(state,battle_end=terminal).vanished)
        with self.assertRaises(ValueError):replace(state,battle_end=replace(terminal,battle_id='foreign'))
        with self.assertRaises(ValueError):SummonedNpcHistory((wolf,wolf))
        with self.assertRaises(ValueError):replace(state,placement=replace(state.placement,entity_id='other'))
        forged=deepcopy(state)
        object.__setattr__(forged.snapshot.state,'available_attack_ids',('clamping_jaws',))
        with self.assertRaises((TypeError,ValueError)):replace(forged)
        forged=deepcopy(wolf)
        object.__setattr__(forged.profile,'strength',99)
        with self.assertRaises(TypeError):initial_summoned_npc_state(forged)
