"""Real paid Recover prices and finite physical pickup under Morr protection.

These are pure core receipts and physical inventories, not invented late
native frames. Anatomical sides and independent conditions are explicit facts.
"""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_death import protection,fixed_wound,released
from tests.unit.test_faith_morr_recover import standard_recover
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_morr_recover_models import MorrStandardRecover
from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.injury_models import WoundConditionEffect
from towr.domain.magic_models import WizardMagicState
from towr.domain.recover_models import (
    RecoverActionExecutionRequest,RecoverMode,RecoverStandardChoice,RecoverObjectInteractionFollowUp,
)
from towr.domain.turn_models import (
    CombatRoundState,CombatTurnParticipant,CombatSide,CombatTurnStartRequest,
    CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant,
)
from towr.domain.weapon_catalog import WeaponKind as W
from towr.domain.weapon_inventory_models import (
    WeaponItemSource,WeaponItemLocation as L,WeaponGrip as G,initial_weapon_inventory,carrying_burden_rule_ids,
)
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def wounded(*totals):
    ledger=protection();previous=None
    for index,total in enumerate(totals):
        wound=fixed_wound(total,ledger.state,'wound:'+str(index),daily_wounds=ledger.daily_wounds,
            consumed=() if previous is None else previous.consumed_pending_ids)
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(wound));previous=wound
    return ledger


def pickup_action(body,object_id,*,label='pickup'):
    clock=CombatRoundState(2,(CombatTurnParticipant('hero',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('foe',CombatSide.OPPOSITION)))
    clock=start_combat_turn(CombatTurnStartRequest(label+':start',clock,'hero')).state
    clock=reserve_combat_action_slot(CombatActionSlotRequest(label+':reserve',clock,'hero',
        CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD)).state
    choice=RecoverStandardChoice(WizardMagicState(),object_interaction=RecoverObjectInteractionFollowUp(
        label+':object','hero',object_id,True))
    request=RecoverActionExecutionRequest(label,clock,'hero',body.conditions,True,1,RecoverMode.STANDARD,choice)
    return execute_recover_action(request,SequenceRandom(()))


def dropped_weapon(kind=W.SCARAB_KNIFE,*,charges=3):
    two_handed=kind is W.CROSSBOW
    source=WeaponItemSource('owned',kind,L.HELD,G.BOTH if two_handed else G.LEFT,
        initially_loaded=True if two_handed else None,initial_charges=0 if two_handed else charges)
    original=initial_weapon_inventory('hero',(source,))
    item=original.items[0]
    original=replace(original,active_item_id=item.id)
    return replace(original,items=(replace(item,location=L.DROPPED,grip=None),))


def physical_receipt(ledger,inventory,*,hand=G.LEFT,facts=(),strength=3,label='pickup'):
    unit=inventory.active or inventory.items[0]
    following=replace(inventory,items=tuple(replace(item,location=L.HELD,grip=hand)
        if item.id==unit.id else item for item in inventory.items),active_item_id=unit.id)
    actual=pickup_action(ledger.state,unit.id,label=label)
    return MorrStandardRecover('hero',ledger.state,actual,body_facts=facts,
        inventory_before=inventory,inventory_after=following,strength=strength)


class MorrRecoverPriceTests(TestCase):
    def test_actual_self_recover_removes_prone13_and_pays_its_critical_price(self):
        ledger=wounded(13)
        actual=MorrStandardRecover('hero',ledger.state,standard_recover(ledger.state))
        self.assertTrue(actual.recover.slot.executed)
        self.assertFalse(actual.state.conditions.has(Condition.PRONE))
        self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(actual.state.wounds,ledger.state.wounds)
        self.assertEqual(actual.used_hands,())
        after=append_morr_mortality(ledger,actual)
        self.assertEqual(after.daily_wounds,ledger.daily_wounds)
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertFalse(after.state.wounds[0].healed)

    def test_ally_prone13_aid_pays_only_patient_standing_price_without_patient_voluntary_action(self):
        ledger=wounded(13,15)
        paid=standard_recover(ledger.state,actor='helper',remove_staggered=False)
        actual=MorrStandardRecover('hero',ledger.state,paid)
        self.assertEqual(actual.recover.source_request.actor_id,'helper')
        self.assertFalse(actual.state.conditions.has(Condition.PRONE))
        self.assertTrue(actual.state.conditions.has(Condition.STAGGERED))
        critical=tuple(effect.wound_sequence for effect in actual.state.active_wound_effects
            if type(effect) is WoundConditionEffect and effect.condition is Condition.CRITICALLY_INJURED)
        self.assertEqual(critical,(1,)) # Wound15's voluntary action price belongs to the helper, not patient.
        self.assertEqual(actual.used_hands,())
        self.assertEqual(append_morr_mortality(ledger,actual).state,actual.state)

    def test_face15_prices_even_an_actual_no_benefit_self_recover(self):
        ledger=wounded(15)
        paid=standard_recover(ledger.state,remove_staggered=False,remove_prone=False)
        self.assertEqual(paid.resolution.condition_changes,())
        actual=MorrStandardRecover('hero',ledger.state,paid)
        self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertTrue(actual.state.conditions.has(Condition.STAGGERED))
        self.assertEqual(actual.state.wounds,ledger.state.wounds)

    def test_real_injured_hand12_pickup_preserves_scarab_charges_and_adds_critical(self):
        ledger=wounded(12);before=dropped_weapon()
        fact=PcBodyFact(PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.LEFT)
        actual=physical_receipt(ledger,before,facts=(fact,))
        self.assertEqual(actual.used_hands,(G.LEFT,))
        self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(actual.inventory_after.active.charges,3)
        self.assertEqual(actual.inventory_after.active,
            replace(before.active,location=L.HELD,grip=G.LEFT))
        self.assertEqual(append_morr_mortality(ledger,actual).state,actual.state)

    def test_healthy_pickup_hand_does_not_charge_the_other_injured_hand(self):
        ledger=wounded(12);fact=PcBodyFact(PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.LEFT)
        actual=physical_receipt(ledger,dropped_weapon(),hand=G.RIGHT,facts=(fact,))
        self.assertEqual(actual.used_hands,(G.RIGHT,))
        self.assertFalse(actual.state.conditions.has(Condition.CRITICALLY_INJURED))

    def test_two_hand_pickup_keeps_loaded_reload_state_and_pays_the_actual_injured_hand(self):
        ledger=wounded(12);before=dropped_weapon(W.CROSSBOW)
        fact=PcBodyFact(PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.LEFT)
        actual=physical_receipt(ledger,before,hand=G.BOTH,facts=(fact,))
        self.assertEqual(actual.used_hands,(G.LEFT,G.RIGHT))
        self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(actual.inventory_after.active.reload,before.active.reload)
        self.assertTrue(actual.inventory_after.active.reload.loaded)

    def test_paid_shield_pickup_has_its_actual_hand_and_wound12_price(self):
        ledger=wounded(12)
        inventory=initial_weapon_inventory('hero',(),shield_hand=G.LEFT)
        before=replace(inventory,shield_hand=None)
        fact=PcBodyFact(PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.LEFT)
        paid=pickup_action(ledger.state,'hero:shield')
        actual=MorrStandardRecover('hero',ledger.state,paid,body_facts=(fact,),
            inventory_before=before,inventory_after=inventory,strength=3)
        self.assertEqual(actual.used_hands,(G.LEFT,))
        self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(actual.inventory_after.items,())

    def test_carrying_reacquisition_adds_burdened_and_the_ledger_keeps_observed_inventory_continuity(self):
        ledger=wounded(12)
        initial=initial_weapon_inventory('hero',(
            WeaponItemSource('sword',W.SWORD,L.HELD,G.LEFT),
            WeaponItemSource('knife',W.SCARAB_KNIFE,L.HELD,G.RIGHT,initial_charges=3),
            WeaponItemSource('staff',W.STAFF,L.CARRIED,None)))
        sword,knife,staff=initial.items
        before=replace(initial,items=(replace(sword,location=L.DROPPED,grip=None),knife,
            replace(staff,location=L.DROPPED)),active_item_id=sword.id)
        self.assertEqual(carrying_burden_rule_ids(before,1),())
        actual=physical_receipt(ledger,before,strength=1)
        self.assertTrue(actual.state.conditions.has(Condition.BURDENED))
        self.assertTrue(carrying_burden_rule_ids(actual.inventory_after,1))
        after=append_morr_mortality(ledger,actual)
        next_before=actual.inventory_after
        next_after=replace(next_before,items=(next_before.items[0],replace(knife,location=L.CARRIED,grip=None),
            replace(staff,location=L.HELD,grip=G.RIGHT)),active_item_id=staff.id)
        paid=pickup_action(after.state,staff.id,label='pickup:next')
        second=MorrStandardRecover('hero',after.state,paid,inventory_before=next_before,
            inventory_after=next_after,strength=1)
        self.assertEqual(append_morr_mortality(after,second).state,second.state)
        forged_before=replace(next_before,items=tuple(replace(item,charges=2) if item.id==knife.id else item
            for item in next_before.items))
        forged_after=replace(next_after,items=tuple(replace(item,charges=2) if item.id==knife.id else item
            for item in next_after.items))
        forged=replace(second,inventory_before=forged_before,inventory_after=forged_after)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(after,forged)

    def test_recover_prices_never_heal_or_clear_a_real_deferred_terminal_cause(self):
        ledger=wounded(13,24)
        actual=MorrStandardRecover('hero',ledger.state,standard_recover(ledger.state))
        after=append_morr_mortality(ledger,actual)
        self.assertTrue(after.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(after.state.conditions.has(Condition.PRONE))
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertEqual(after.daily_wounds,ledger.daily_wounds)
        self.assertEqual(after.state.wounds,ledger.state.wounds)
        self.assertTrue(append_morr_mortality(after,released(after.current_contact)).dead)

    def test_forged_hands_wrong_wound_sources_and_changed_resources_are_rejected(self):
        ledger=wounded(12);fact=PcBodyFact(PcBodyFactKind.INJURED_HAND,1,PcWeaponHand.LEFT)
        actual=physical_receipt(ledger,dropped_weapon(),facts=(fact,))
        wrong=PcBodyFact(PcBodyFactKind.LOST_ARM,1,PcWeaponHand.LEFT)
        with self.assertRaises((TypeError,ValueError)):replace(actual,body_facts=(wrong,))
        changed=replace(actual.inventory_after,items=(replace(actual.inventory_after.active,charges=2),))
        with self.assertRaises((TypeError,ValueError)):replace(actual,inventory_after=changed)
        changed=replace(actual.inventory_after,items=(replace(actual.inventory_after.active,
            source=replace(actual.inventory_after.active.source,initial_charges=2)),))
        with self.assertRaises((TypeError,ValueError)):replace(actual,inventory_after=changed)
        forged=deepcopy(actual);object.__setattr__(forged.inventory_after.active,'grip','left')
        with self.assertRaises((TypeError,ValueError)):replace(forged)
        forged=deepcopy(actual);object.__setattr__(forged,'used_hands',(G.RIGHT,))
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(ledger,forged)

    def test_unselected_object_actor_or_partial_inventory_cannot_authorize_a_pickup(self):
        ledger=wounded(12);actual=physical_receipt(ledger,dropped_weapon())
        paid=standard_recover(ledger.state,remove_staggered=False,remove_prone=False)
        with self.assertRaises((TypeError,ValueError)):replace(actual,recover=paid)
        with self.assertRaises((TypeError,ValueError)):replace(actual,inventory_before=None)
        with self.assertRaises((TypeError,ValueError)):
            replace(actual,inventory_before=None,inventory_after=None,strength=None)
        for strength in (None,True,0):
            with self.assertRaises((TypeError,ValueError)):replace(actual,strength=strength)
        forged=deepcopy(actual.recover)
        object.__setattr__(forged.source_request.choice.object_interaction,'actor_id','helper')
        with self.assertRaises((TypeError,ValueError)):replace(actual,recover=forged)
