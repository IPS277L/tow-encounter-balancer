"""Finite outside-battle ability contests and actual purchase use, GM1.1 VII96/97/107."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_prebattle_people_models import (PcPrebattleSpot,PcPrebattlePickpocket,PcPrebattleBarter,
    PcPrebattlePeopleProof,BarterHiddenCost,STREETWISE_RULE_ID,LURKER_RULE_ID,HARD_BARGAIN_RULE_ID)
from towr.domain.pc_professional_pride_models import PcProfessionalPridePurchase,PROFESSIONAL_PRIDE_RULE_ID
from towr.domain.pc_thieving_blighter_models import PcThievableItem,ThievableItemKind,thievable_item_owner
from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.test_models import Skill,TestQuality
from towr.domain.talent_catalog import TalentStatusTier
from towr.domain.turn_models import CombatTurnStartResult
from towr.engine.pc_melee_runner import complete_pc_melee_step,run_pc_melee_scenario


def people_scene(*flags, rounds=1,weapon='sword'):
    source=magic_battle(weapon,count=len(flags),rounds=rounds,pc_ws=1,pc_strength=1,npc_ws=1)
    player=source.party[0]
    player=replace(player,pc=replace(player.pc,initiative=5,awareness=5,dexterity=5,fellowship=5,charm=5))
    foes=tuple(replace(row.definition.generated_components,initiative=2,awareness=2,stealth=3,
        reason=2,willpower=3,fellowship=2,charm=3,support=NpcSupportSource('gm:'+flag,**{flag:True})).participant(row.state.actor_id)
        for row,flag in zip(source.enemies,flags,strict=True))
    return replace(source,party=(player,),enemies=foes)


class PrebattlePeopleTests(PcPreparedAssertions, TestCase):
    def test_confirmed_outside_battle_contests_before_turn(self):
        source=people_scene('lurker','streetwise','hard_bargain')
        footpad,town,merchant=source.enemy_activation_order
        item=PcThievableItem('coins',town,ThievableItemKind.COIN,'gm:unheld')
        scene=replace(source.battlefield,thievable_items=(item,),
            prebattle_spots=(PcPrebattleSpot('spot','pc',footpad,'gm:lurking'),),
            prebattle_pickpockets=(PcPrebattlePickpocket('lift','pc',town,item.id,'gm:pickpocket'),),
            prebattle_barters=(PcPrebattleBarter('barter','pc',merchant,'gm:barter',TalentStatusTier.SILVER,TalentStatusTier.GOLD,BarterHiddenCost.FAVOUR,'purchase'),))
        source=replace(source,battlefield=scene)
        result=run_native(self,source,Constant(2))
        spot,pick,barter=(step for step in result.steps if type(step.proof) is PcPrebattlePeopleProof)
        self.assertEqual(spot.proof.initiator_result.trace.quality,TestQuality.GRIM)
        self.assertIn(LURKER_RULE_ID,spot.proof.initiator_result.trace.applied_rule_ids)
        self.assertEqual(pick.proof.opposed_result.opponent.trace.regular_dice_delta,1)
        self.assertIn(STREETWISE_RULE_ID,pick.proof.opposed_result.opponent.trace.applied_rule_ids)
        self.assertEqual(barter.proof.initiator_result.trace.regular_dice_delta,-1)
        self.assertIn(HARD_BARGAIN_RULE_ID,barter.proof.initiator_result.trace.applied_rule_ids)
        self.assertTrue(pick.proof.successful)
        self.assertEqual(barter.proof.barter_price,TalentStatusTier.SILVER)
        self.assertIs(barter.proof.barter_hidden_cost,BarterHiddenCost.FAVOUR)
        self.assertEqual(thievable_item_owner(pick.source,'coins'),town)
        self.assertEqual(thievable_item_owner(pick.state,'coins'),'pc')
        self.assertEqual(spot.source.round_state,barter.state.round_state)
        self.assertLess(result.steps.index(barter),next(index for index,step in enumerate(result.steps)
            if type(step.proof) is CombatTurnStartResult))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(pick.state,pick.proof)
        self.assert_same(source,factory=lambda _:Constant(2))

    def test_pride_drained_actual_use_consumes_without_bonus(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.condition_models import Condition
        from towr.domain.iron_gut_models import IngestionKind
        source=people_scene('professional_pride','professional_pride',rounds=1)
        source=replace(source,party=(replace(source.party[0],pc=replace(source.party[0].pc,weapon_skill=6,melee=5)),))
        actor='pc'
        unit=initial_pc_weapon_inventory(source.party[0]).items[0]
        purchase=PcProfessionalPridePurchase('purchase',actor,source.enemy_activation_order[1],unit.id,'gm:artisan-extra-coin')
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind
        toxin=exposure('drain',target=actor,kind=IngestionKind.OTHER_POISON,anchor_actor_id=actor,
            failure_conditions=(),acquired_ailment=FaithAilment('drained','gm:ongoing-poison',FaithAilmentKind.POISON,frozenset((Condition.DRAINED,))))
        source=replace(source,battlefield=replace(source.battlefield,professional_pride_purchases=(purchase,),toxin_exposures=(toxin,)))
        result=run_pc_melee_scenario(source,Constant(10))
        attacks=tuple(step for step in result.steps if type(step.proof) is PcAttackProof and step.proof.request.actor_id==actor)
        self.assertGreaterEqual(len(attacks),1)
        first=attacks[0]
        self.assertTrue(first.source.participant(actor).injury.conditions.has(Condition.DRAINED))
        marker,=first.proof.request.kernel_request.attack.attacker_test.professional_pride
        self.assertFalse(marker.bonus_allowed)
        self.assertIn(marker.rule_id,first.proof.execution.resolution.attack.attacker_test.trace.applied_rule_ids)
        from towr.domain.pc_professional_pride_models import weapon_pride_test
        from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
        from towr.domain.test_models import TestRequest,TestProfile
        later=weapon_pride_test(first.state,actor,TestRequest('later',TestProfile(4,4)),pc_attack_weapon_use(first.state,actor))
        self.assertFalse(later.professional_pride)

    def test_pride_actual_first_weapon_test_only(self):
        source=people_scene('professional_pride',rounds=3)
        member=source.party[0]
        unit=initial_pc_weapon_inventory(member).items[0]
        purchase=PcProfessionalPridePurchase('purchase','pc',source.enemy_activation_order[0],unit.id,'gm:artisan-extra-coin')
        source=replace(source,battlefield=replace(source.battlefield,professional_pride_purchases=(purchase,)))
        result=run_native(self,source,Constant(10))
        attacks=tuple(row for row in result.state.history if type(row) is PcAttackProof and row.request.actor_id=='pc')
        self.assertGreaterEqual(len(attacks),2)
        active,other=attacks[:2]
        self.assertEqual(active.request.kernel_request.attack.attacker_test.professional_pride[0].item_id,unit.id)
        self.assertTrue(active.request.kernel_request.attack.attacker_test.professional_pride[0].bonus_allowed)
        self.assertIn(PROFESSIONAL_PRIDE_RULE_ID+':purchase',active.execution.resolution.attack.attacker_test.trace.applied_rule_ids)
        self.assertFalse(other.request.kernel_request.attack.attacker_test.professional_pride)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_pride_actual_grooming_kit_and_bookrest_use(self):
        from tests.integration.test_social_talents_native import identity_request,public_scenario
        from tests.integration.test_distract_native import first_step
        from towr.domain.pc_social_identity_models import PcQuickChangeProof
        from towr.domain.tool_inventory_models import tool_item_id
        raw=identity_request(voucher=False)
        actor='pc'
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:artisan',professional_pride=True)]
        raw['scene']['professional_pride_purchases']=[dict(id='veil-purchase',buyer_id=actor,artisan_id='generated-npc:1',
            item_id=tool_item_id(actor,'kit'),gm_confirmation_id='gm:extra-coin')]
        source=public_scenario(raw)
        step=first_step(source,PcQuickChangeProof,rng=Constant(2))
        self.assertIn(PROFESSIONAL_PRIDE_RULE_ID+':veil-purchase',step.proof.result.trace.applied_rule_ids)
        self.assertEqual(step.proof.request.test.professional_pride[0].item_id,tool_item_id(actor,'kit'))
        from tests.unit.test_pc_grimoire import source as spell_source
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.pc_countercasting_models import PcCastingTestProof
        source=spell_source(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True)
        actor='pc1'; foe=source.enemies[0]
        enemy=replace(foe,definition=replace(foe.definition,support=NpcSupportSource('gm:artisan',professional_pride=True)))
        purchase=PcProfessionalPridePurchase('book-purchase',actor,enemy.state.actor_id,tool_item_id(actor,'book'),'gm:extra-coin')
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source=replace(source,enemies=(enemy,*source.enemies[1:]),facts=replace(source.facts,can_leave_zone=True),battlefield=PcBattlefieldSpec(
            RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,professional_pride_purchases=(purchase,)))
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        casting=first_step(source,PcCastingTestProof,rng=Constant(2))
        proof=pc_melee_proof_event(casting.proof)
        self.assertEqual(proof.request.casting_request.test.professional_pride[0].item_id,purchase.item_id)
        from towr.domain.pc_professional_pride_models import professional_pride_test
        from towr.domain.test_models import TestRequest,TestProfile
        test=professional_pride_test(casting.state,actor,TestRequest('later',TestProfile(4,4)),(purchase.item_id,))
        self.assertFalse(test.professional_pride)
