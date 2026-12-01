"""C39 physical projection from actual paid Prayer/Wound core sources.

Only initial native frames are constructed here. New bodies and the narrow
equipment context exercise the pure projection, not fabricated late journals.
The full mortality owner has separate actual-transition integration coverage.
"""
from dataclasses import dataclass,replace
from unittest import TestCase

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_shield_scenarios import make_pc_shield_scenario
from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario
from tests.unit.test_faith_morr_death import protection,fixed_wound
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.pc_melee_models import PcMeleeWeapon as W,PcWeaponHand as H,PcMeleePolicy
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
from towr.domain.pc_combat_equipment_models import PcWeaponItem
from towr.domain.pc_shield_models import PcShieldLocation
from towr.domain.pc_terminal_equipment_models import project_terminal_equipment
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.weapon_inventory_models import WeaponItemLocation as L,WeaponGrip as G


@dataclass(frozen=True,slots=True)
class EquipmentContext:
    source:object
    battlefield:object
    briarroot_dropped_weapons:tuple
    exited_npc_ids:tuple

    @classmethod
    def from_state(cls,state):
        return cls(state.source,state.battlefield,state.briarroot_dropped_weapons,state.exited_npc_ids)


def accepted_body(state,total=24):
    member=state.party[0]
    wound=fixed_wound(total,member.injury,target_id=member.actor_id)
    ledger=append_morr_mortality(protection(member.injury,battle_id=state.source.id,
        target_id=member.actor_id),MorrFixedCharacterWound(wound))
    return replace(member,injury=ledger.state,daily_wounds=ledger.daily_wounds,
        terminal_body=ledger.terminal_wounds)


def accepted_clutch_body(state,total=24):
    """Actual W18 and terminal Wound cores plus the prior anatomical fact.

    This remains a body/equipment projection fixture, not a late native frame.
    """
    from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
    member=state.party[0]
    ledger=protection(member.injury,battle_id=state.source.id,target_id=member.actor_id)
    previous=None
    for index,value in enumerate((18,total)):
        wound=fixed_wound(value,ledger.state,'clutch-body:'+str(index),target_id=member.actor_id,
            daily_wounds=ledger.daily_wounds,
            consumed=() if previous is None else previous.consumed_pending_ids)
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(wound))
        previous=wound
    return replace(member,injury=ledger.state,daily_wounds=ledger.daily_wounds,
        terminal_body=ledger.terminal_wounds,
        body_facts=(PcBodyFact(PcBodyFactKind.CLUTCH_STOMACH,1,H.LEFT),))


def spatial(source):
    return replace(source,facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True),
        party=tuple(replace(row,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for row in source.party),
        battlefield=PcBattlefieldSpec(R.SHORT,R.LONG))


class TerminalEquipmentTests(TestCase):
    def test_terminal_clutch_drops_the_healthy_hand_weapon_with_one_actual_ground_item(self):
        source=make_pc_melee_scenario(weapon=W.SCARAB_KNIFE)
        actor=source.party[0]
        source=replace(source,party=(replace(actor,initial_weapon_hand=H.RIGHT,
            combat_equipment=(PcWeaponItem('knife',W.SCARAB_KNIFE,L.HELD,H.RIGHT,initial_charges=2),)),))
        state=initial_pc_melee_state(spatial(source))
        body=accepted_clutch_body(state)
        before=body.weapon_inventory.active
        projected=project_terminal_equipment(state,body)
        self.assertIsNone(projected.carrying)
        self.assertIsNotNone(projected.clutch)
        self.assertEqual(projected.clutch.body,body)
        after=replace(body,**projected.member_updates)
        self.assertEqual(after.body_facts[0].side,H.RIGHT)
        self.assertIs(after.weapon_inventory.active.location,L.DROPPED)
        self.assertEqual(after.weapon_inventory.active.id,before.id)
        self.assertEqual(after.weapon_inventory.active.charges,2)
        self.assertEqual(after.injury.wounds,body.injury.wounds)
        self.assertEqual(after.daily_wounds,body.daily_wounds)
        self.assertEqual(len(projected.weapon_drops),1)
        marker=projected.state_updates['battlefield'].spatial.placement_for(projected.weapon_drops[0].marker_id)
        self.assertEqual(marker.zone_id,state.battlefield.spatial.placement_for(body.actor_id).zone_id)
        context=replace(EquipmentContext.from_state(state),**projected.state_updates)
        again=project_terminal_equipment(context,after)
        self.assertIsNone(again.clutch)
        self.assertEqual(again.weapon_drops,())
        self.assertEqual(again.member_updates,{})

    def test_terminal_clutch_has_real_shield_and_tool_ground_without_extra_health_change(self):
        from tests.support.pc_shield_scenarios import shield_loadout
        from towr.domain.test_models import Skill
        for kind in ('shield','tool'):
            with self.subTest(kind=kind):
                source=make_pc_melee_scenario()
                actor=source.party[0]
                tools=((ToolItemSource('flute',ToolKind.MUSICIANS_GEAR,1,L.HELD,G.RIGHT,'Flute'),)
                    if kind=='tool' else ())
                actor=replace(actor,pc=replace(actor.pc,weapon=W.UNARMED,brawn=4,tools=tools),
                    initial_weapon_hand=None,combat_equipment=(),
                    shield=shield_loadout(H.RIGHT) if kind=='shield' else None)
                enemies=tuple(replace(row,definition=replace(row.definition,protection=tuple(
                    replace(protection,skill=Skill.ATHLETICS) for protection in row.definition.protection)))
                    for row in source.enemies)
                state=initial_pc_melee_state(spatial(replace(source,party=(actor,),enemies=enemies)))
                body=accepted_clutch_body(state)
                result=project_terminal_equipment(state,body)
                self.assertIsNotNone(result.clutch)
                self.assertIsNone(result.carrying)
                after=replace(body,**result.member_updates)
                self.assertEqual(after.injury,result.clutch.state)
                self.assertEqual(after.body_facts[0].side,H.RIGHT)
                self.assertEqual(after.daily_wounds,body.daily_wounds)
                zone=state.battlefield.spatial.placement_for(body.actor_id).zone_id
                if kind=='shield':
                    self.assertIs(after.shield.location,PcShieldLocation.DROPPED)
                    self.assertEqual(after.shield.ground.zone_id,zone)
                    self.assertIsNone(after.weapon_inventory.shield_hand)
                    self.assertIsNone(result.clutch.after.shield.ground)
                else:
                    self.assertEqual(len(result.tool_drops),1)
                    self.assertEqual(result.tool_drops[0].before,body.tool_inventory)
                    self.assertEqual(result.tool_drops[0].after,after.tool_inventory)
                    self.assertIs(after.tool_inventory.items[0].location,L.DROPPED)
                    self.assertEqual(after.tool_inventory.items[0].dropped_zone_id,zone)
                    self.assertEqual(result.clutch.after.tool_inventory,body.tool_inventory)

    def test_c39_carrying_precedes_terminal_clutch_without_healing_or_extra_action(self):
        source=make_pc_melee_scenario()
        source=replace(source,party=(replace(source.party[0],initial_weapon_hand=H.RIGHT),))
        state=initial_pc_melee_state(spatial(source))
        body=accepted_clutch_body(state,25)
        result=project_terminal_equipment(state,body)
        self.assertIsNotNone(result.carrying)
        self.assertIsNotNone(result.clutch)
        self.assertEqual(result.carrying.previous_state,body.injury)
        self.assertEqual(result.clutch.previous_state,result.carrying.state)
        self.assertEqual(result.clutch.body.weapon_inventory,result.carrying.inventory)
        after=replace(body,**result.member_updates)
        self.assertEqual(after.injury,result.clutch.state)
        self.assertEqual(after.body_facts,())
        self.assertEqual(after.daily_wounds,body.daily_wounds)
        self.assertEqual(after.fate,body.fate)
        self.assertEqual(after.injury.wounds,body.injury.wounds)

    def test_native_sync_removes_only_actual_carrying_with_a_retained_mortality_receipt(self):
        from towr.domain.pc_morr_combat_models import sync_morr_native_death
        from towr.domain.condition_models import Condition
        source=make_pc_melee_scenario(weapon=W.SWORD);actor=source.party[0]
        weapons=(PcWeaponItem('sword',W.SWORD,L.HELD,H.LEFT),
            PcWeaponItem('dagger',W.DAGGER,L.HELD,H.RIGHT),PcWeaponItem('staff',W.STAFF,L.CARRIED,None))
        source=replace(source,party=(replace(actor,pc=replace(actor.pc,strength=1),
            policy=PcMeleePolicy.AUTOMATIC_COMBAT,combat_equipment=weapons),))
        state=initial_pc_melee_state(source);body=state.party[0]
        self.assertTrue(body.injury.conditions.has(Condition.BURDENED))
        wound=fixed_wound(25,body.injury,target_id=body.actor_id)
        ledger=append_morr_mortality(protection(body.injury,battle_id=source.id,target_id=body.actor_id),
            MorrFixedCharacterWound(wound))
        updates=sync_morr_native_death(state,{'morr_protections':(ledger,)})
        current=updates['morr_protections'][0]
        from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
        self.assertIs(type(current.entries[-1]),MorrTerminalCarrying)
        self.assertFalse(current.state.conditions.has(Condition.BURDENED))
        self.assertEqual(updates['party'][0].injury,current.state)
        self.assertEqual(current.state.wounds,ledger.state.wounds)
        self.assertEqual(current.pending_causes,ledger.pending_causes)
        self.assertEqual(current.daily_wounds,ledger.daily_wounds)
        self.assertIs(state.party[0].weapon_inventory.active.location,L.HELD)

    def test_empty_terminal_bank_does_not_release_any_actual_equipment(self):
        state=initial_pc_melee_state(make_pc_shield_scenario())
        result=project_terminal_equipment(state,state.party[0])
        self.assertEqual(result.member_updates,{})
        self.assertEqual(result.state_updates,{})
        self.assertEqual(result.tool_drops,())
        self.assertEqual(result.weapon_drops,())

    def test_left_weapon_drops_once_and_healthy_right_shield_remains(self):
        state=initial_pc_melee_state(make_pc_shield_scenario(weapon_hand=H.LEFT))
        member=accepted_body(state)
        result=project_terminal_equipment(state,member)
        item=member.weapon_inventory.active
        inventory=result.member_updates['weapon_inventory']
        self.assertEqual(inventory.active,replace(item,location=L.DROPPED,grip=None))
        self.assertNotIn('shield',result.member_updates)
        self.assertIs(inventory.shield_hand,G.RIGHT)
        self.assertEqual(len(result.weapon_drops),1)
        self.assertEqual(result.weapon_drops[0].weapon_id,item.id)
        self.assertEqual(result.weapon_drops[0].ground.zone_id,state.source.facts.zone_id)
        self.assertIn(member.actor_id,result.weapon_drops[0].ground.initial_close_actor_ids)
        self.assertEqual(result.state_updates['briarroot_dropped_weapons'],result.weapon_drops)
        context=replace(EquipmentContext.from_state(state),**result.state_updates)
        after=replace(member,**result.member_updates)
        again=project_terminal_equipment(context,after)
        self.assertEqual(again.member_updates,{})
        self.assertEqual(again.state_updates,{})
        self.assertEqual(again.weapon_drops,())

    def test_left_shield_falls_at_real_position_without_releasing_healthy_weapon(self):
        state=initial_pc_melee_state(spatial(make_pc_shield_scenario(weapon_hand=H.RIGHT)))
        member=accepted_body(state)
        result=project_terminal_equipment(state,member)
        shield=result.member_updates['shield']
        self.assertIs(shield.location,PcShieldLocation.DROPPED)
        self.assertIsNone(shield.hand)
        self.assertEqual(shield.ground.zone_id,state.battlefield.spatial.placement_for(member.actor_id).zone_id)
        self.assertEqual(result.member_updates['weapon_inventory'].active,member.weapon_inventory.active)
        self.assertIsNone(result.member_updates['weapon_inventory'].shield_hand)
        marker=result.state_updates['battlefield'].spatial.placement_for(member.actor_id+':shield:ground')
        self.assertEqual(marker.zone_id,shield.ground.zone_id)
        self.assertEqual(result.weapon_drops,())
        context=replace(EquipmentContext.from_state(state),**result.state_updates)
        again=project_terminal_equipment(context,replace(member,**result.member_updates))
        self.assertEqual(again.state_updates,{})

    def test_two_handed_weapon_falls_after_one_lost_hand_without_touching_carried_items(self):
        source=make_pc_melee_scenario(weapon=W.GREATAXE)
        member=source.party[0]
        from towr.domain.pc_melee_models import PcTwoHandedGrip
        items=(PcWeaponItem('axe',W.GREATAXE,L.HELD,PcTwoHandedGrip.BOTH),
            PcWeaponItem('knife',W.SCARAB_KNIFE,L.CARRIED,None,initial_charges=2))
        source=replace(source,party=(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT,
            combat_equipment=items),))
        state=initial_pc_melee_state(spatial(source));member=accepted_body(state)
        result=project_terminal_equipment(state,member)
        self.assertIs(result.member_updates['weapon_inventory'].active.location,L.DROPPED)
        self.assertEqual(result.member_updates['weapon_inventory'].items[1],member.weapon_inventory.items[1])
        self.assertEqual(result.member_updates['weapon_inventory'].items[1].charges,2)
        item=result.weapon_drops[0]
        battlefield=result.state_updates['battlefield']
        self.assertEqual(battlefield.spatial.placement_for(item.marker_id).zone_id,item.ground.zone_id)
        self.assertEqual(len(battlefield.spatial.placements),len(state.battlefield.spatial.placements)+1)

    def test_loaded_gun_drops_with_identical_reload_and_source_identity(self):
        state=initial_pc_melee_state(make_pc_pistol_scenario())
        member=accepted_body(state);before=member.weapon_inventory.active
        result=project_terminal_equipment(state,member)
        after=result.member_updates['weapon_inventory'].active
        self.assertEqual(after,replace(before,location=L.DROPPED,grip=None))
        self.assertEqual(after.reload,before.reload)
        self.assertTrue(after.reload.loaded)
        self.assertEqual(after.id,before.id)

    def test_held_tool_drops_with_real_transition_while_other_hand_and_carried_tool_survive(self):
        source=make_pc_melee_scenario(weapon=W.SWORD);member=source.party[0]
        tools=(ToolItemSource('music',ToolKind.MUSICIANS_GEAR,1,L.HELD,G.LEFT,'Flute'),
            ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,L.CARRIED,None))
        source=replace(source,party=(replace(member,initial_weapon_hand=H.RIGHT,
            pc=replace(member.pc,tools=tools)),))
        state=initial_pc_melee_state(spatial(source));member=accepted_body(state)
        result=project_terminal_equipment(state,member)
        self.assertNotIn('weapon_inventory',result.member_updates)
        self.assertEqual(len(result.tool_drops),1)
        receipt=result.tool_drops[0]
        self.assertEqual(receipt.before,member.tool_inventory)
        self.assertEqual(receipt.after,result.member_updates['tool_inventory'])
        self.assertIs(receipt.after.items[0].location,L.DROPPED)
        self.assertEqual(receipt.after.items[0].dropped_zone_id,
            state.battlefield.spatial.placement_for(member.actor_id).zone_id)
        self.assertEqual(receipt.after.items[1],member.tool_inventory.items[1])
        again=project_terminal_equipment(state,replace(member,**result.member_updates))
        self.assertEqual(again.tool_drops,())

    def test_loss_of_both_hands_drops_each_real_weapon_and_preserves_source_order(self):
        source=make_pc_melee_scenario(weapon=W.SWORD);member=source.party[0]
        weapons=(PcWeaponItem('sword',W.SWORD,L.HELD,H.LEFT),
            PcWeaponItem('knife',W.SCARAB_KNIFE,L.HELD,H.RIGHT,initial_charges=3))
        state=initial_pc_melee_state(replace(source,party=(replace(member,
            policy=PcMeleePolicy.AUTOMATIC_COMBAT,combat_equipment=weapons),)))
        member=accepted_body(state,25)
        result=project_terminal_equipment(state,member)
        self.assertEqual(tuple(item.weapon_id for item in result.weapon_drops),
            tuple(item.id for item in member.weapon_inventory.items))
        self.assertTrue(all(item.location is L.DROPPED for item in result.member_updates['weapon_inventory'].items))
        self.assertEqual(result.member_updates['weapon_inventory'].items[1].charges,3)

    def test_two_handed_instrument_falls_once_after_one_lost_hand(self):
        source=make_pc_melee_scenario(weapon=W.SWORD);member=source.party[0]
        tool=ToolItemSource('music',ToolKind.MUSICIANS_GEAR,2,L.HELD,G.BOTH,'Drum')
        member=replace(member,pc=replace(member.pc,weapon=W.UNARMED,brawn=4,tools=(tool,)),
            initial_weapon_hand=None,policy=PcMeleePolicy.AUTOMATIC_COMBAT,combat_equipment=())
        from towr.domain.test_models import Skill
        enemies=tuple(replace(row,definition=replace(row.definition,protection=tuple(
            replace(protection,skill=Skill.ATHLETICS) for protection in row.definition.protection)))
            for row in source.enemies)
        state=initial_pc_melee_state(replace(source,party=(member,),enemies=enemies))
        body=accepted_body(state)
        result=project_terminal_equipment(state,body)
        self.assertEqual(len(result.tool_drops),1)
        self.assertIs(result.member_updates['tool_inventory'].items[0].location,L.DROPPED)
        self.assertEqual(result.member_updates['tool_inventory'].items[0].dropped_zone_id,state.source.facts.zone_id)
        self.assertEqual(result.weapon_drops,())
