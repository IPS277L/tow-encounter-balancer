"""GM1.1 VII103/105 components through generated native combat."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.book_people_sources import dwarf_miner_source,halfling_thief_source
from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import PcAttackProof,initial_pc_melee_state
from towr.domain.pc_npc_grudge_policy_models import PcNpcGrudgePolicy,GRUDGES_TO_SETTLE_RULE_ID
from towr.domain.pc_npc_grudge_models import PcNpcGrudgeEncounterProof
from towr.domain.pc_npc_ability_models import pc_npc_allows_enemy_higher_ground
from towr.domain.pc_scene_feature_models import PcZoneFeatures,difficult_terrain_crossed
from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
from towr.domain.pc_thieving_blighter_models import (PcThievableItem,PcThievingBlighterAttempt,
    ThievableItemKind,PcThievingBlighterTheftProof,thievable_item_owner,THIEVING_BLIGHTER_RULE_ID)
from towr.domain.protection_models import NOW_YOU_SEE_ME_RULE_ID
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_catalog import WeaponKind
from towr.engine.pc_melee_runner import complete_pc_melee_step,run_pc_melee_scenario


def people_battle(person,*,rounds=1,distance='close'):
    source=magic_battle('sword',rounds=rounds,distance=distance,pc_strength=1,pc_ws=1)
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,initiative=1,awareness=2))
    actor=source.enemy_activation_order[0]
    return replace(source,party=(member,),enemies=(person.participant(actor),))


def thief_battle():
    source=people_battle(halfling_thief_source('gm:thief'),rounds=2)
    actor=source.enemy_activation_order[0]
    item=PcThievableItem('coins','pc',ThievableItemKind.COIN,'gm:unheld-coins')
    attempt=PcThievingBlighterAttempt(actor,'pc',1,item.id,'gm:steal-coins')
    return replace(source,battlefield=replace(source.battlefield,thievable_items=(item,),
        thieving_blighter_attempts=(attempt,)))


class MinerThiefTests(PcPreparedAssertions, TestCase):
    def test_composed_miner_grudge_and_independent_terrain(self):
        source=people_battle(dwarf_miner_source('gm:miner'))
        actor=source.enemy_activation_order[0]
        source=replace(source,npc_grudge_policies=(PcNpcGrudgePolicy(actor,'pc'),),
            battlefield=replace(source.battlefield,zone_features=(PcZoneFeatures(0,False,False,False,True),)))
        state=initial_pc_melee_state(source)
        origin=state.battlefield.spatial.placement_for(actor).zone_id
        self.assertFalse(difficult_terrain_crossed(state,actor,state.battlefield,(),moved=True))
        self.assertTrue(difficult_terrain_crossed(state,'pc',state.battlefield,(),moved=True))
        mixed=replace(source,battlefield=replace(source.battlefield,zone_features=(PcZoneFeatures(0,True,False,False,True),)))
        state=initial_pc_melee_state(mixed)
        self.assertEqual(difficult_terrain_crossed(state,actor,state.battlefield,(),moved=True),(origin,))
        self.assertFalse(pc_npc_allows_enemy_higher_ground(source.enemies[0].definition))
        result=run_native(self,source,Constant(3))
        self.assertTrue(any(type(row) is PcNpcGrudgeEncounterProof for row in result.state.history))
        attack=next(row for row in result.state.history if type(row) is PcAttackProof and row.request.actor_id==actor)
        self.assertTrue(any(row.rule_id==GRUDGES_TO_SETTLE_RULE_ID for row in attack.request.kernel_request.attack.attacker_test.dice_modifiers))

    def test_miner_actual_charge_uses_existing_consumable_area(self):
        source=people_battle(dwarf_miner_source('gm:miner',blasting_charge_held=True),distance='medium')
        source=replace(source,party=(replace(source.party[0],pc=replace(source.party[0].pc,toughness=3,endurance=2,agility=1,athletics=2)),),facts=replace(source.facts,no_ambush=False),battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        result=run_pc_melee_scenario(source,Constant(3))
        attack=next(row for row in result.state.history if type(row) is PcAttackProof and row.weapon_area is not None)
        self.assertIs(attack.weapon_area.weapon,WeaponKind.BLASTING_CHARGE)
        self.assertIsNotNone(attack.throwing_inventory)

    def test_thief_aware_protection_hiding_theft_and_cold(self):
        source=thief_battle()
        actor=source.enemy_activation_order[0]
        result=run_native(self,source,Constant(2))
        defence=next(row for row in result.state.history if type(row) is PcAttackProof and row.request.target_id==actor)
        self.assertEqual(defence.protection.source_request.selected_skill,Skill.STEALTH)
        self.assertIn(NOW_YOU_SEE_ME_RULE_ID,defence.protection.applied_rule_ids)
        hidden=next(step for step in result.steps if type(step.proof) is PcShortSizeHidingProof)
        self.assertIn(THIEVING_BLIGHTER_RULE_ID,hidden.proof.result.applied_rule_ids)
        self.assertIsNotNone(hidden.proof.result.hidden_attack_opportunity)
        theft,=(step for step in result.steps if type(step.proof) is PcThievingBlighterTheftProof)
        self.assertTrue(theft.proof.successful)
        self.assertEqual(theft.proof.quiet_id,hidden.proof.id)
        self.assertEqual(theft.source.round_state,theft.state.round_state)
        self.assertEqual(thievable_item_owner(theft.source,'coins'),'pc')
        self.assertEqual(thievable_item_owner(theft.state,'coins'),actor)
        self.assertEqual(thievable_item_owner(result.state,'coins'),actor)
        self.assertEqual(theft.proof.request.initiator.profile.base_dice,5)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(theft.state,theft.proof)
        self.assert_same(source,factory=lambda _:Constant(2))

    def test_thief_actual_agility_enhancement_in_protection(self):
        from towr.domain.potion_models import ConsumableItem,ConsumableKind
        from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
        from towr.domain.pc_elemental_weather_models import PcEnvironmentBoundary,EnvironmentMoment
        person=halfling_thief_source('gm:thief')
        person=replace(person,support=replace(person.support,thieving_blighter=False),
            consumables=(ConsumableItem('agile',ConsumableKind.ENHANCEMENT,1,'agility'),))
        source=people_battle(person,rounds=4)
        actor=source.enemy_activation_order[0]
        # Only the actual drink on round 1 changes the defence profile. The
        # declared sunset in round 4 returns the original printed profile.
        source=replace(source,battlefield=replace(source.battlefield,environment_boundaries=(
            PcEnvironmentBoundary('sunset','gm:sunset',4,EnvironmentMoment.SUNSET),)))
        result=run_pc_melee_scenario(source,Constant(10))
        potion,=(row for row in result.state.history if type(row) is PcNpcPotionRecoverProof)
        attacks=tuple(row for row in result.state.history if type(row) is PcAttackProof and row.request.target_id==actor)
        self.assertEqual(len(attacks),2)
        self.assertEqual(attacks[1].protection.source_request.halfling_stealth_permission.enhancement,potion)
        self.assertEqual(attacks[1].protection.attack.defender_test.profile.dice,4)
        from towr.domain.protection_models import halfling_stealth_permission
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        paid=next(step.state for step in result.steps if step.proof is potion)
        active=halfling_stealth_permission(paid,actor,source.enemies[0].definition)
        self.assertEqual(active.profile.dice,4)
        self.assertEqual(active.enhancement,potion)
        expired=halfling_stealth_permission(MorrPhysicalView(paid,{
            'round_state':replace(paid.round_state,round_number=4,active_turn=None)}),actor,source.enemies[0].definition)
        self.assertEqual(expired.profile.dice,3)
        self.assertIsNone(expired.enhancement)
        with self.assertRaisesRegex(ValueError,'owner potion'):
            replace(active,defender_id='other')

    def test_thief_both_fail_does_not_change_item_custody(self):
        source=thief_battle()
        result=run_pc_melee_scenario(source,Constant(10))
        theft,=(row for row in result.state.history if type(row) is PcThievingBlighterTheftProof)
        self.assertFalse(theft.successful)
        self.assertEqual(thievable_item_owner(result.state,'coins'),'pc')

    def test_thievable_item_cannot_duplicate_weapon_or_unconfirmed_source(self):
        source=thief_battle()
        scene=source.battlefield
        from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
        item=initial_pc_weapon_inventory(source.party[0]).items[0]
        with self.assertRaisesRegex(ValueError,'duplicate'):
            initial_pc_melee_state(replace(source,battlefield=replace(scene,thievable_items=(replace(scene.thievable_items[0],id=item.id),))))
        with self.assertRaisesRegex(ValueError,'confirmed ability'):
            initial_pc_melee_state(replace(source,enemies=(dwarf_miner_source('gm:not-thief').participant(source.enemy_activation_order[0]),)))
