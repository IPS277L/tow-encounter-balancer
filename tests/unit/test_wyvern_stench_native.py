"""Actual mounted Wyvern movement, target choices and cold source receipts."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_mount_companion_owner import source
from tests.support.pc_shield_scenarios import shield_loadout
from tests.unit.test_pc_battlefield_manoeuvre import NoRoll
from towr.domain.condition_models import Condition
from towr.domain.npc_effect_models import FoulStenchOutcome
from towr.domain.pc_battlefield_manoeuvre_models import build_pc_battlefield_charge, PcBattlefieldChargeProof
from towr.domain.pc_melee_models import PcMeleeWeapon, PcWeaponHand
from towr.domain.pc_melee_result_models import PcMeleeStep, initial_pc_melee_state, pc_melee_action_id
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.pc_wyvern_stench_models import PcWyvernStenchDrop, expected_wyvern_stench
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
from towr.domain.turn_models import (CombatTurnStartRequest, CombatActionSlotRequest, CombatActionDeclaration,
    CombatActionKind, ActionSlotGrant, ManoeuvreKind)
from towr.rules.charge_action_execution import execute_charge_movement
from towr.rules.turn_resolution import start_combat_turn, reserve_combat_action_slot


def wyvern_source(*,occupied=False, drop=None):
    original=source()
    pc=replace(original.party[0],mount=None,rider_kind=None,
        shield=shield_loadout(PcWeaponHand.RIGHT) if occupied else None,
        pc=replace(original.party[0].pc,weapon=PcMeleeWeapon.SWORD),initial_weapon_hand=PcWeaponHand.LEFT)
    npc=replace(original.enemies[0].definition.generated_components,mount=CombatMount.WYVERN,rider_kind=RiderKind.ORC_BOSS)
    return replace(original,party=(pc,),enemies=(npc.participant('minion1'),),
        facts=replace(original.facts,all_opponents_close=False),
        battlefield=replace(original.battlefield,initial_range=R.MEDIUM,
            wyvern_stench_drops=() if drop is None else (PcWyvernStenchDrop(1,'minion1','pc1',drop),)))


def actual_charge(src,actor='minion1',target='pc1'):
    state=initial_pc_melee_state(src)
    # The prepared round already contains the player's completed initiative.
    if actor == 'minion1':
        state=replace(state,round_state=replace(state.round_state,completed_turn_entity_ids=('pc1',)))
    state=PcMeleeStep(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',
        state.round_state,actor))).state
    state=PcMeleeStep(state,reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(state,actor)+':reserve',
        state.round_state,actor,CombatActionDeclaration(CombatActionKind.MANOEUVRE,manoeuvre=ManoeuvreKind.CHARGE),
        ActionSlotGrant.STANDARD))).state
    request=build_pc_battlefield_charge(state,target)
    result=execute_charge_movement(request,NoRoll())
    from towr.domain.pc_battlefield_manoeuvre_models import battlefield_after_manoeuvre
    proof=PcBattlefieldChargeProof(request,result,state.battlefield,battlefield_after_manoeuvre(state,result,target))
    return PcMeleeStep(state,proof).state


class WyvernStenchTests(TestCase):
    def test_free_hand_prevents_condition_and_does_not_consume_action(self):
        state=actual_charge(wyvern_source())
        proof=expected_wyvern_stench(state)
        self.assertIs(proof.result.outcome,FoulStenchOutcome.COVERED_NOSE_WITH_FREE_HAND)
        self.assertEqual(proof.actor_id,'minion1:mount')
        after=PcMeleeStep(state,proof).state
        self.assertEqual(after.round_state,state.round_state)
        self.assertFalse(after.party[0].injury.conditions.has(Condition.DISTRACTED))
        self.assertIsNone(expected_wyvern_stench(after))
        with self.assertRaises(ValueError):PcMeleeStep(after,proof)

    def test_occupied_hands_default_to_actual_wyvern_distraction(self):
        from towr.domain.pc_distraction_models import active_distract_source,distract_test_modifiers
        state=actual_charge(wyvern_source(occupied=True))
        proof=expected_wyvern_stench(state)
        self.assertIs(proof.result.outcome,FoulStenchOutcome.SUFFERED_DISTRACTED)
        after=PcMeleeStep(state,proof).state
        self.assertTrue(after.party[0].injury.conditions.has(Condition.DISTRACTED))
        self.assertEqual(active_distract_source(after,'pc1'),proof)
        self.assertEqual(distract_test_modifiers(after,'pc1','minion1:mount'),())
        self.assertEqual(distract_test_modifiers(after,'pc1',None)[0].amount,-1)

    def test_declared_shield_drop_is_a_real_finite_item(self):
        from towr.domain.pc_shield_models import PcShieldLocation
        state=actual_charge(wyvern_source(occupied=True,drop='shield'))
        proof=expected_wyvern_stench(state)
        self.assertIs(proof.result.outcome,FoulStenchOutcome.DROP_HELD_HAND_ITEM_REQUESTED)
        after=PcMeleeStep(state,proof).state
        self.assertIs(after.party[0].shield.location,PcShieldLocation.DROPPED)
        self.assertFalse(after.party[0].injury.conditions.has(Condition.DISTRACTED))
        self.assertIsNone(after.party[0].weapon_inventory.shield_hand)
        self.assertIsNone(expected_wyvern_stench(after))
        self.assertEqual(replace(after),after)

    def test_declared_weapon_drop_uses_actual_ground_inventory_bank(self):
        from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        src=wyvern_source(occupied=True)
        weapon=initial_pc_weapon_inventory(src.party[0]).active.id
        state=actual_charge(wyvern_source(occupied=True,drop=weapon))
        proof=expected_wyvern_stench(state)
        self.assertEqual(proof.drop.weapon.weapon_id,weapon)
        after=PcMeleeStep(state,proof).state
        self.assertEqual(after.briarroot_dropped_weapons,(proof.drop.weapon,))
        self.assertIs(after.party[0].weapon_inventory.active.location,WeaponItemLocation.DROPPED)
        self.assertEqual(replace(after),after)

    def test_invalid_declaration_and_invented_entry_rejected(self):
        with self.assertRaises(ValueError):
            wyvern_source(occupied=True,drop='invented')
        state=actual_charge(wyvern_source())
        entry=state.wyvern_stench_entries[0]
        with self.assertRaises(ValueError):
            replace(state,wyvern_stench_entries=(replace(entry,zone_id='invented'),))

    def test_generated_enemy_can_drop_its_actual_shield(self):
        from tests.support.generated_weapon_sources import initial_generated_weapons
        from tests.support.armour_fixtures import light_loadout
        from towr.domain.generated_npc_models import GeneratedWeapon
        from towr.domain.pc_npc_shield_models import NpcShieldLocation
        src=wyvern_source()
        rider=replace(src.party[0],mount=CombatMount.WYVERN,rider_kind=RiderKind.ORC_BOSS)
        npc=replace(src.enemies[0].definition.generated_components,mount=None,rider_kind=None,
            weapons=initial_generated_weapons(GeneratedWeapon.SWORD),armour=light_loadout(shield=True))
        src=replace(src,party=(rider,),enemies=(npc.participant('minion1'),),
            battlefield=replace(src.battlefield,wyvern_stench_drops=(PcWyvernStenchDrop(1,'pc1','minion1','shield'),)))
        state=actual_charge(src,'pc1','minion1')
        proof=expected_wyvern_stench(state)
        self.assertIs(proof.result.outcome,FoulStenchOutcome.DROP_HELD_HAND_ITEM_REQUESTED)
        after=PcMeleeStep(state,proof).state
        self.assertFalse(after.enemies[0].state.holds_shield)
        self.assertIs(after.npc_shields[0].location,NpcShieldLocation.DROPPED)
        self.assertEqual(replace(after),after)

    def test_native_faith_journal_keeps_real_movement_stench(self):
        from random import Random
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.talent_models import DeityId,TalentOwnerFacts
        from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
        original=wyvern_source(occupied=True)
        actor=replace(original.party[0],mount=CombatMount.WYVERN,rider_kind=RiderKind.ORC_BOSS)
        npc=replace(original.enemies[0].definition.generated_components,mount=None,rider_kind=None,
            talents=faith_talents(1,deity=DeityId.TAAL),talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
            faith=FaithBattleSource('gm:faith',True,0))
        original=replace(original,party=(actor,),enemies=(npc.participant('minion1'),),
            battlefield=replace(original.battlefield,faith_context=FaithSceneContext('gm:scene',(
                FaithConsciousnessFact('gm:awake','minion1',True),),())))
        result=run_pc_melee_scenario(original,Random(123))
        self.assertTrue(result.state.wyvern_stench_entries)
        self.assertTrue(any(type(row) is PcWyvernStenchProof for row in result.state.history))
        self.assertEqual(replace(result.state),result.state)

    def test_declared_tool_drop_replays_real_tool_bank(self):
        from towr.domain.tool_inventory_models import ToolItemSource,ToolKind,initial_tool_inventory
        from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
        src=wyvern_source()
        tool=ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.HELD,WeaponGrip.RIGHT)
        actor=replace(src.party[0],pc=replace(src.party[0].pc,tools=(tool,)))
        item=initial_tool_inventory(actor.actor_id,(tool,)).items[0]
        src=replace(src,party=(actor,),battlefield=replace(src.battlefield,wyvern_stench_drops=(
            PcWyvernStenchDrop(1,'minion1','pc1',item.id),)))
        state=actual_charge(src)
        proof=expected_wyvern_stench(state)
        self.assertEqual(proof.drop.tool.item_id,item.id)
        after=PcMeleeStep(state,proof).state
        self.assertIs(after.party[0].tool_inventory.item(item.id).location,WeaponItemLocation.DROPPED)
        self.assertEqual(replace(after),after)
