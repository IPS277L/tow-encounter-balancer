"""Actual terminal drops update Carrying without healing a protected body.

Initial PC frames supply real finite inventory sources. The paid Prayer and
accepted Wounds below are core receipts; no late native frame is fabricated.
Independent Burdened is an explicit core fact, not a native Armour/Net claim.
"""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
from unittest import TestCase
import pickle

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_shield_scenarios import make_pc_shield_scenario
from tests.unit.test_faith_morr_death import protection,fixed_wound,released
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
from towr.domain.pc_combat_equipment_models import PcWeaponItem
from towr.domain.pc_melee_models import PcMeleeWeapon as W,PcMeleePolicy,PcWeaponHand as H
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.weapon_inventory_models import WeaponItemLocation as L,carrying_burden_rule_ids


def setup(*,carried_count=1,strength=1,total=25,wound_burden=False):
    source=make_pc_melee_scenario(weapon=W.SWORD);actor=source.party[0]
    weapons=(PcWeaponItem('sword',W.SWORD,L.HELD,H.LEFT),
        PcWeaponItem('knife',W.SCARAB_KNIFE,L.HELD,H.RIGHT,initial_charges=3),
        *(PcWeaponItem('staff:'+str(index),W.STAFF,L.CARRIED,None) for index in range(carried_count)))
    source=replace(source,party=(replace(actor,pc=replace(actor.pc,strength=strength),
        policy=PcMeleePolicy.AUTOMATIC_COMBAT,combat_equipment=weapons),))
    native=initial_pc_melee_state(source);body=native.party[0]
    ledger=protection(body.injury,battle_id=source.id,target_id=body.actor_id)
    previous=None
    if wound_burden:
        previous=fixed_wound(17,ledger.state,'knee',target_id=body.actor_id)
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(previous))
    wound=fixed_wound(total,ledger.state,'terminal',target_id=body.actor_id,
        daily_wounds=None if previous is None else previous.daily_wounds,
        consumed=() if previous is None else previous.consumed_pending_ids)
    ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(wound))
    before=body.weapon_inventory
    # The fixture's row25 has no usable hands; row24 retains the right hand.
    dropped=(H.LEFT,H.RIGHT) if total==25 else (H.LEFT,)
    items=tuple(replace(item,location=L.DROPPED,grip=None)
        if item.location is L.HELD and H(item.grip.value) in dropped else item for item in before.items)
    inventory=replace(before,items=items)
    receipt=MorrTerminalCarrying(body.actor_id,ledger.state,ledger.terminal_wounds,before,inventory,strength)
    return ledger,receipt


class MorrTerminalCarryingTests(TestCase):
    def test_dropping_held_items_removes_the_last_real_carrying_cause(self):
        ledger,receipt=setup()
        self.assertTrue(carrying_burden_rule_ids(receipt.previous_inventory,1))
        self.assertEqual(carrying_burden_rule_ids(receipt.inventory,1),())
        self.assertTrue(ledger.state.conditions.has(Condition.BURDENED))
        self.assertFalse(receipt.state.conditions.has(Condition.BURDENED))
        self.assertEqual(receipt.source_id,ledger.terminal_wounds[-1].source.source_id+':terminal-carrying')
        self.assertEqual(receipt.state.wounds,ledger.state.wounds)
        self.assertEqual(receipt.state.active_wound_effects,ledger.state.active_wound_effects)
        self.assertEqual(receipt.state.dead,ledger.state.dead)
        after=append_morr_mortality(ledger,receipt)
        self.assertEqual(after.state,receipt.state)
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertEqual(after.daily_wounds,ledger.daily_wounds)
        self.assertEqual(after.terminal_wounds,ledger.terminal_wounds)
        self.assertFalse(after.dead)
        self.assertTrue(append_morr_mortality(after,released(after.current_contact)).dead)
        self.assertEqual(pickle.loads(pickle.dumps(receipt)),receipt)
        with self.assertRaises(FrozenInstanceError):receipt.strength=100

    def test_remaining_carried_items_keep_the_actual_carrying_cause(self):
        ledger,receipt=setup(carried_count=2)
        self.assertTrue(carrying_burden_rule_ids(receipt.inventory,1))
        self.assertTrue(receipt.state.conditions.has(Condition.BURDENED))
        self.assertEqual(receipt.state,ledger.state)
        after=append_morr_mortality(ledger,receipt)
        self.assertEqual(after.pending_causes,ledger.pending_causes)

    def test_explicit_independent_burdened_fact_survives_removal_of_carrying(self):
        ledger,receipt=setup()
        retained=replace(receipt,independent_conditions=frozenset((Condition.BURDENED,)))
        self.assertTrue(retained.state.conditions.has(Condition.BURDENED))
        self.assertEqual(retained.state,ledger.state)
        after=append_morr_mortality(ledger,retained)
        self.assertEqual(after.pending_causes,ledger.pending_causes)

    def test_actual_wound_owned_burdened_is_not_removed_with_carrying(self):
        ledger,receipt=setup(wound_burden=True)
        self.assertTrue(any(getattr(effect,'condition',None) is Condition.BURDENED
            for effect in ledger.state.active_wound_effects))
        self.assertFalse(carrying_burden_rule_ids(receipt.inventory,1))
        self.assertTrue(receipt.state.conditions.has(Condition.BURDENED))
        self.assertEqual(receipt.state.active_wound_effects,ledger.state.active_wound_effects)
        self.assertEqual(append_morr_mortality(ledger,receipt).state.wounds,ledger.state.wounds)

    def test_partial_hand_loss_preserves_healthy_held_and_carried_items(self):
        _,receipt=setup(total=24)
        self.assertIs(receipt.inventory.items[0].location,L.DROPPED)
        self.assertEqual(receipt.inventory.items[1:],receipt.previous_inventory.items[1:])
        self.assertEqual(receipt.inventory.items[1].charges,3)
        self.assertEqual(receipt.inventory.active_item_id,receipt.previous_inventory.active_item_id)

    def test_unusable_shield_hand_is_part_of_the_complete_physical_transition(self):
        native=initial_pc_melee_state(make_pc_shield_scenario(weapon_hand=H.RIGHT))
        member=native.party[0]
        wound=fixed_wound(24,member.injury,target_id=member.actor_id)
        ledger=append_morr_mortality(protection(member.injury,target_id=member.actor_id),
            MorrFixedCharacterWound(wound))
        before=member.weapon_inventory
        after=replace(before,shield_hand=None)
        receipt=MorrTerminalCarrying(member.actor_id,ledger.state,ledger.terminal_wounds,before,after,3)
        self.assertEqual(receipt.inventory.items,before.items)
        self.assertEqual(append_morr_mortality(ledger,receipt).state,ledger.state)
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,inventory=before)

    def test_stale_foreign_and_repeated_receipts_cannot_rewrite_the_ledger(self):
        ledger,receipt=setup()
        stale=replace(receipt,previous_state=replace(receipt.previous_state,
            conditions=receipt.previous_state.conditions.with_condition(Condition.STAGGERED)))
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(ledger,stale)
        with self.assertRaises((ValueError,TypeError)):replace(receipt,target_id='foreign')
        foreign=MorrFixedCharacterWound(fixed_wound(25,target_id='foreign'))
        foreign_ledger=append_morr_mortality(protection(target_id='foreign'),foreign)
        with self.assertRaises((ValueError,TypeError)):
            replace(receipt,terminal_wounds=foreign_ledger.terminal_wounds)
        after=append_morr_mortality(ledger,receipt)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(after,receipt)
        renamed=deepcopy(receipt)
        with self.assertRaises((ValueError,TypeError,AttributeError)):
            object.__setattr__(renamed,'source_id','renamed:carrying')
            append_morr_mortality(ledger,renamed)

    def test_incomplete_excess_or_carried_item_drops_are_rejected(self):
        _,receipt=setup(total=24)
        before=receipt.previous_inventory;after=receipt.inventory
        illegal=(before,replace(after,items=tuple(replace(item,location=L.DROPPED,grip=None)
            if item.id==before.items[1].id else item for item in after.items)),
            replace(after,items=tuple(replace(item,location=L.DROPPED,grip=None)
                if item.id==before.items[-1].id else item for item in after.items)))
        for inventory in illegal:
            with self.subTest(inventory=inventory),self.assertRaises((ValueError,TypeError)):
                replace(receipt,inventory=inventory)
        _,both=setup()
        partially_dropped=replace(both.inventory,items=(both.previous_inventory.items[0],*both.inventory.items[1:]))
        with self.assertRaises((ValueError,TypeError)):replace(both,inventory=partially_dropped)

    def test_resources_identity_membership_and_selection_cannot_change_with_the_drop(self):
        _,receipt=setup()
        after=receipt.inventory
        changed_charges=replace(after,items=tuple(replace(item,charges=2) if item.source_item_id=='knife'
            else item for item in after.items))
        changed_selection=replace(after,active_item_id=after.items[-1].id)
        changed_membership=replace(after,items=after.items[:-1])
        changed_order=replace(after,items=tuple(reversed(after.items)))
        changed_origin=replace(after,items=(replace(after.items[0],
            source=replace(after.items[0].source,kind=W.AXE)),*after.items[1:]))
        for inventory in (changed_charges,changed_selection,changed_membership,changed_order,changed_origin):
            with self.subTest(inventory=inventory),self.assertRaises((ValueError,TypeError)):
                replace(receipt,inventory=inventory)

    def test_drop_preserves_the_actual_reload_state_without_a_free_shot_or_refill(self):
        from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario
        from towr.domain.reload_models import begin_reload_cycle
        from towr.domain.weapon_inventory_models import weapon_reload_cycle_id
        native=initial_pc_melee_state(make_pc_pistol_scenario());member=native.party[0]
        wound=fixed_wound(25,member.injury,target_id=member.actor_id)
        ledger=append_morr_mortality(protection(member.injury,target_id=member.actor_id),MorrFixedCharacterWound(wound))
        before=member.weapon_inventory;unit=before.active
        inventory=replace(before,items=(replace(unit,location=L.DROPPED,grip=None),))
        receipt=MorrTerminalCarrying(member.actor_id,ledger.state,ledger.terminal_wounds,before,inventory,3)
        self.assertEqual(receipt.inventory.active.reload,unit.reload)
        self.assertEqual(append_morr_mortality(ledger,receipt).state,ledger.state)
        emptied=replace(inventory.active,reload=begin_reload_cycle(unit.reload,weapon_reload_cycle_id(unit.id,1)))
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,inventory=replace(inventory,items=(emptied,)))

    def test_exact_source_types_and_cached_state_are_readmitted(self):
        ledger,receipt=setup()
        for changes in ({'strength':True},{'strength':0},{'terminal_wounds':list(receipt.terminal_wounds)},
                {'terminal_wounds':()},{'terminal_wounds':receipt.terminal_wounds*2},
                {'independent_conditions':{Condition.BURDENED}},
                {'independent_conditions':frozenset((Condition.DRAINED,))}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):
                replace(receipt,**changes)
        forged=deepcopy(receipt)
        object.__setattr__(forged.state,'dead',True)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(ledger,forged)
        forged=deepcopy(receipt)
        object.__setattr__(forged.inventory.items[0],'charges',True)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(ledger,forged)
