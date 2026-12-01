"""Actual Champion anatomy and pre-materialization bridge for native Morr.

Body fixtures use real paid Prayer/Wound kernels. They test the pure physical
projection, without pretending those kernels are already native journals.
"""
from dataclasses import fields,replace
from unittest import TestCase
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.unit.test_c24_champion_native import champion_scenario
from tests.unit.test_faith_morr_death import protection,fixed_wound
from towr.domain.armour_models import BodyArmour,ArmourLoadout
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.pc_npc_champion_models import (
    NpcChampionBody,NpcChampionMetadata,npc_champion_body,npc_champion_updates,
    project_npc_champion_step,project_npc_champion_step_updates,_UpdatedView,
    npc_champion_aftermath,npc_champion_aftermath_updates,
)
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_npc_shield_models import NpcShieldLocation
from towr.domain.pc_terminal_equipment_models import project_terminal_equipment
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.turn_models import CombatSide
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.weapon_inventory_models import WeaponItemLocation as L,WeaponGrip as G,WeaponItemSource
from towr.domain.weapon_catalog import WeaponKind
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def source(*,allied=False,shield=False,tools=(),strength=3,armour=None,weapons=None):
    base=champion_scenario(weapon=GeneratedWeapon.AXE,shield=shield)
    npc=base.enemies[0].definition.generated_components
    npc=replace(npc,strength=strength,tools=tools,
        **({} if armour is None else {'armour':armour}),
        **({} if weapons is None else {'weapons':weapons}))
    if not allied:return replace(base,enemies=(npc.participant('minion1'),))
    ally=npc.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
    return replace(base,npc_allies=(ally,),player_side_activation_order=('pc','ally'),
        enemy_target_priority=('pc','ally'))


def accepted_body(state,actor,total=24):
    body=npc_champion_body(state,actor)
    wound=fixed_wound(total,body.injury,target_id=actor,daily_wounds=body.daily_wounds)
    ledger=append_morr_mortality(protection(body.injury,battle_id=state.source.id,
        target_id=actor),MorrFixedCharacterWound(wound))
    return replace(body,injury=ledger.state,daily_wounds=ledger.daily_wounds,
        terminal_body=ledger.terminal_wounds)


class ChampionMorrBridgeTests(TestCase):
    def test_ordinary_champion_recover_matches_morr_condition_and_until_removed_effect_cleanup(self):
        from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
        from towr.domain.faith_morr_recover_models import MorrStandardRecover
        from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
        from towr.domain.injury_models import WoundConditionEffect,WoundEffectDuration
        result=run_pc_melee_scenario(champion_scenario(),
            SequenceRandom([1,1,1,10,10,5]+[10]*800))
        step=next(step for step in result.steps if type(step.proof) is PcNpcChampionRecoverProof)
        before=npc_champion_body(step.source,'minion1')
        after=npc_champion_body(step.state,'minion1')
        self.assertTrue(before.injury.conditions.has(Condition.PRONE))
        self.assertTrue(any(type(effect) is WoundConditionEffect and effect.condition is Condition.PRONE
            and effect.duration is WoundEffectDuration.UNTIL_REMOVED for effect in before.injury.active_wound_effects))
        receipt=MorrStandardRecover('minion1',before.injury,step.proof.result,body_facts=before.body_facts)
        self.assertEqual(after.injury,receipt.state)
        self.assertEqual(after.injury,battlefield_recovered_injury(before.injury,step.proof.result))
        self.assertFalse(after.injury.conditions.has(Condition.PRONE))
        self.assertFalse(any(type(effect) is WoundConditionEffect and effect.condition is Condition.PRONE
            for effect in after.injury.active_wound_effects))
        self.assertEqual(after.injury.wounds,before.injury.wounds)
        self.assertEqual(after.daily_wounds,before.daily_wounds)

    def test_action_aftermath_updates_share_actual_attack_prices_and_test_consumption_without_a_frame(self):
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect
        cases=((champion_scenario(),[1,1,1,10,10,10]),
            (champion_scenario(party_size=2),[1]*4+[10]*2+[1]+[1]*4+[10]*2+[7,8]))
        for description,values in cases:
            calls=[]
            def record(before,after,proof):
                if type(proof) is PcAttackProof and proof.request.actor_id=='minion1' and not calls:
                    calls.append((before,after,proof))
                return npc_champion_aftermath(before,after,proof)
            with patch('towr.domain.pc_npc_champion_models.npc_champion_aftermath',side_effect=record):
                run_pc_melee_scenario(description,SequenceRandom([*values,*([10]*800)]))
            self.assertEqual(len(calls),1)
            before,after,proof=calls[0]
            expected=npc_champion_aftermath(before,after,proof)
            proposed={item.name:getattr(after,item.name) for item in fields(after)}
            def no_frame(value,**changes):
                if value is before or value is after:
                    self.fail('Champion aftermath bridge materialized a combat frame')
                return replace(value,**changes)
            with patch('towr.domain.pc_npc_champion_models.replace',side_effect=no_frame):
                updates=npc_champion_aftermath_updates(before,proposed,proof)
            self.assertEqual(replace(after,**updates),expected)
            if len(description.party)==1:
                pending=lambda injury:any(type(effect) is WoundRestrictionEffect
                    and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                    for effect in injury.active_wound_effects)
                self.assertTrue(pending(before.enemy('minion1').state.injury))
                self.assertFalse(pending(expected.enemy('minion1').state.injury))
            else:
                self.assertFalse(before.enemy('minion1').state.injury.conditions.has(Condition.CRITICALLY_INJURED))
                self.assertTrue(expected.enemy('minion1').state.injury.conditions.has(Condition.CRITICALLY_INJURED))

    def test_canonical_step_updates_keep_real_sources_without_materializing_a_frame(self):
        result=run_pc_melee_scenario(champion_scenario(party_size=2),
            SequenceRandom([1]*4+[10]*2+[1]+[1]*4+[10]*2+[10,10,1]+[10]*800))
        checked=0
        for step in result.steps:
            ordinary=project_npc_champion_step_updates(step.source,step.proof)
            if ordinary is None:continue
            checked+=1
            self.assertEqual(ordinary['history'],(*step.source.history,step.proof))
            self.assertEqual(replace(step.source,**ordinary),step.state)
            self.assertEqual(project_npc_champion_step(step.source,step.proof),step.state)
            def no_frame(value,**changes):
                if value is step.source:
                    self.fail('Champion update bridge materialized the intermediate combat frame')
                return replace(value,**changes)
            with patch('towr.domain.pc_npc_champion_models.replace',side_effect=no_frame):
                self.assertEqual(project_npc_champion_step_updates(step.source,step.proof),ordinary)
        self.assertGreaterEqual(checked,3)
        self.assertTrue(npc_champion_body(result.state,'minion1').injury.dead)

    def test_terminal_anatomy_roundtrips_through_the_real_metadata_without_fate_or_surrogate_wounds(self):
        state=initial_pc_melee_state(source())
        body=accepted_body(state,'minion1')
        updates=npc_champion_updates(state,body.actor_id,injury=body.injury,
            daily_wounds=body.daily_wounds,terminal_body=body.terminal_body)
        current=npc_champion_body(_UpdatedView(state,updates),body.actor_id)
        self.assertEqual(current.terminal_body,body.terminal_body)
        self.assertEqual(current.injury,body.injury)
        self.assertEqual(current.body_facts,())
        self.assertFalse(hasattr(current,'fate'))
        from towr.domain.pc_heavy_wound_models import usable_hands
        self.assertEqual(tuple(hand.value for hand in usable_hands(current)),('right',))
        self.assertEqual(updates['npc_champions'][0].terminal_body,body.terminal_body)

    def test_terminal_bank_rejects_foreign_sources_and_forged_current_wounds(self):
        state=initial_pc_melee_state(source());body=accepted_body(state,'minion1')
        with self.assertRaises((TypeError,ValueError)):
            replace(body,actor_id='foreign')
        with self.assertRaises((TypeError,ValueError)):
            replace(body,injury=state.enemy('minion1').state.injury)
        with self.assertRaises((TypeError,ValueError)):
            replace(body,terminal_body=(body.terminal_body[0],body.terminal_body[0]))
        with self.assertRaises(TypeError):
            replace(body,terminal_body=list(body.terminal_body))
        with self.assertRaises(ValueError):
            npc_champion_updates(state,'minion1',body=body,terminal_body=())
        self.assertEqual(NpcChampionMetadata('minion1',body.daily_wounds).terminal_body,())

    def test_equipment_loss_works_for_both_sides_with_real_weapon_and_shield_identity(self):
        for allied in (False,True):
            for total in (24,25):
                with self.subTest(allied=allied,total=total):
                    state=initial_pc_melee_state(source(allied=allied,shield=True))
                    actor='ally' if allied else 'minion1'
                    body=accepted_body(state,actor,total)
                    result=project_terminal_equipment(state,body)
                    after=replace(body,**result.member_updates)
                    self.assertIs(after.weapon_inventory.active.location,L.DROPPED)
                    self.assertEqual(after.weapon_inventory.active.id,body.weapon_inventory.active.id)
                    self.assertEqual(after.injury.wounds,body.injury.wounds)
                    self.assertEqual(after.daily_wounds,body.daily_wounds)
                    self.assertEqual(result.weapon_drops[0].available_attack_ids,
                        state.enemy(actor).state.available_attack_ids)
                    if total==25:
                        shield=next(s for s in result.state_updates['npc_shields'] if s.actor_id==actor)
                        self.assertIs(shield.location,NpcShieldLocation.DROPPED)
                        self.assertEqual(shield.ground.zone_id,state.source.facts.zone_id)
                        self.assertEqual(shield.item_id,actor+':shield')
                        self.assertIsNone(after.weapon_inventory.shield_hand)
                    else:self.assertNotIn('npc_shields',result.state_updates)
                    again=project_terminal_equipment(_UpdatedView(state,result.state_updates),after)
                    self.assertEqual(again.member_updates,{})
                    self.assertEqual(again.state_updates,{})

    def test_unusable_tool_hand_releases_its_actual_tool_without_mutating_other_gear(self):
        tool=ToolItemSource('music',ToolKind.MUSICIANS_GEAR,1,L.HELD,G.RIGHT,'Flute')
        state=initial_pc_melee_state(source(tools=(tool,)))
        body=accepted_body(state,'minion1',25)
        result=project_terminal_equipment(state,body)
        self.assertEqual(len(result.tool_drops),1)
        receipt=result.tool_drops[0]
        self.assertEqual(receipt.before,body.tool_inventory)
        self.assertEqual(receipt.after,result.member_updates['tool_inventory'])
        self.assertEqual(receipt.after.items[0].id,body.tool_inventory.items[0].id)
        self.assertIs(receipt.after.items[0].location,L.DROPPED)
        self.assertEqual(receipt.after.items[0].dropped_zone_id,state.source.facts.zone_id)

    def test_npc_losses_have_actual_spatial_ground_markers_on_both_sides(self):
        from tests.unit.test_pc_terminal_equipment import spatial
        for allied in (False,True):
            with self.subTest(allied=allied):
                state=initial_pc_melee_state(spatial(source(allied=allied,shield=True)))
                actor='ally' if allied else 'minion1'
                body=accepted_body(state,actor,25)
                result=project_terminal_equipment(state,body)
                zone=state.battlefield.spatial.placement_for(actor).zone_id
                shield=next(row for row in result.state_updates['npc_shields'] if row.actor_id==actor)
                self.assertEqual(shield.ground.zone_id,zone)
                self.assertEqual(result.weapon_drops[0].ground.zone_id,zone)
                battlefield=result.state_updates['battlefield']
                for item in (shield,result.weapon_drops[0]):
                    self.assertEqual(battlefield.spatial.placement_for(item.marker_id).zone_id,zone)
                after=replace(body,**result.member_updates)
                again=project_terminal_equipment(_UpdatedView(state,result.state_updates),after)
                self.assertEqual(again.state_updates,{})

    def test_terminal_clutch_reuses_the_real_champion_stomach_wound_and_remaining_hand(self):
        from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
        state=initial_pc_melee_state(source())
        initial=npc_champion_body(state,'minion1')
        ledger=protection(initial.injury,battle_id=state.source.id,target_id=initial.actor_id)
        previous=None
        for index,total in enumerate((18,24)):
            wound=fixed_wound(total,ledger.state,'champion-clutch:'+str(index),target_id=initial.actor_id,
                daily_wounds=ledger.daily_wounds,consumed=() if previous is None else previous.consumed_pending_ids)
            ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(wound));previous=wound
        body=replace(initial,injury=ledger.state,daily_wounds=ledger.daily_wounds,
            terminal_body=ledger.terminal_wounds,body_facts=(PcBodyFact(PcBodyFactKind.CLUTCH_STOMACH,1,
                PcWeaponHand.LEFT),))
        result=project_terminal_equipment(state,body)
        self.assertIsNotNone(result.clutch)
        self.assertIs(type(result.clutch.body),NpcChampionBody)
        after=replace(body,**result.member_updates)
        self.assertEqual(after.body_facts[0].side.value,'right')
        self.assertEqual(after.injury.wounds,body.injury.wounds)
        self.assertEqual(after.daily_wounds,body.daily_wounds)
        self.assertEqual(result.clutch.previous_state,result.carrying.state)

    def test_carrying_reconciles_actual_npc_strength_and_preserves_independent_armour_burden(self):
        weapons=(WeaponItemSource('axe',WeaponKind.AXE,L.HELD,G.LEFT),
            WeaponItemSource('dagger',WeaponKind.DAGGER,L.HELD,G.RIGHT),
            WeaponItemSource('staff',WeaponKind.STAFF,L.CARRIED,None))
        for armour in (ArmourLoadout(),ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY)):
            with self.subTest(armour=armour):
                state=initial_pc_melee_state(source(strength=1,armour=armour,weapons=weapons))
                body=accepted_body(state,'minion1',25)
                self.assertTrue(body.injury.conditions.has(Condition.BURDENED))
                result=project_terminal_equipment(state,body)
                self.assertEqual(result.carrying.strength,1)
                self.assertEqual(result.carrying.previous_state,body.injury)
                self.assertEqual(result.carrying.state.conditions.has(Condition.BURDENED),
                    BodyArmour.HEAVY in armour.body)
