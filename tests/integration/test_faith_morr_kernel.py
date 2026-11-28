"""Paid Morr Prayer and real contact continuation; not whole Faith admission."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_morr_contact import snapshot,activation
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_contact_models import MorrContactLedger,observe_morr_contact
from towr.domain.faith_prayer_models import prayers_after_battle_end
from towr.domain.faith_prayer_action_models import (
    FaithPrayerActionRequest,execute_faith_prayer,faith_prayer_declaration,
)
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.turn_models import (
    CombatRoundState,CombatSide,CombatTurnParticipant,CombatTurnStartRequest,
    CombatActionSlotRequest,ActionSlotGrant,
)
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import (
    WeaponInventoryState,WeaponItemSource,WeaponItemLocation,WeaponGrip,initial_weapon_inventory,
)
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def paid_morr(*,contact=None,conditions=None):
    contact=snapshot(contact_source_id='action:prayer') if contact is None else contact
    source=CombatRoundState(1,(CombatTurnParticipant('priest',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('victim',CombatSide.OPPOSITION)))
    start=start_combat_turn(CombatTurnStartRequest('turn:prayer',source,'priest'))
    prayer=activation(contact)
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserve:prayer',start.state,'priest',
        faith_prayer_declaration(PrayerId.STAY_MORRS_HAND),ActionSlotGrant.STANDARD))
    request=FaithPrayerActionRequest('action:prayer',contact.observance,reserved.state,start,
        ConditionState() if conditions is None else conditions,1,prayer,(),morr_contact=contact)
    result=execute_faith_prayer(request)
    return result,MorrContactLedger(prayer,contact)


class MorrPrayerKernelTests(TestCase):
    def test_actual_prayer_pays_action_and_records_contact_with_both_free_hands(self):
        prayer,contact=paid_morr()
        self.assertTrue(prayer.slot.executed)
        self.assertEqual(prayer.prayers,(contact.activation,))
        self.assertEqual(prayer.source_request.morr_contact,contact.initial)
        self.assertTrue(contact.active)
        self.assertEqual(len(prayer.round_state.active_turn.action_slots),1)
        self.assertEqual(prayer.observance.miracles.access.miracles_spent,0)
        with self.assertRaises(ValueError):
            execute_faith_prayer(replace(prayer.source_request,round_state=prayer.round_state))

    def test_no_prayer_with_missing_borrowed_or_physically_impossible_contact_source(self):
        result,contact=paid_morr()
        with self.assertRaises(TypeError):replace(result.source_request,morr_contact=None)
        with self.assertRaises(ValueError):paid_morr(contact=replace(contact.initial,contact_source_id='another:action'))
        with self.assertRaises(ValueError):paid_morr(contact=replace(contact.initial,usable_hands=(WeaponGrip.LEFT,)))
        with self.assertRaises(ValueError):paid_morr(contact=replace(contact.initial,caster_conscious=False))
        with self.assertRaises(ValueError):paid_morr(contact=replace(contact.initial,
            inventory=WeaponInventoryState(shield_hand=WeaponGrip.RIGHT)))
        inventory=initial_weapon_inventory('priest',(
            WeaponItemSource('sword',WeaponKind.SWORD,WeaponItemLocation.HELD,WeaponGrip.LEFT),))
        with self.assertRaises(ValueError):paid_morr(contact=replace(contact.initial,inventory=inventory))

    def test_deafness_and_blindness_do_not_replace_the_real_consciousness_fact(self):
        result,contact=paid_morr(conditions=ConditionState(frozenset((Condition.DEAFENED,Condition.BLINDED))))
        self.assertTrue(result.slot.executed)
        self.assertTrue(contact.active)

    def test_actual_target_leaving_and_returning_does_not_restart_old_touch(self):
        result,contact=paid_morr()
        initial=contact.initial
        moved=with_actor_placement(initial.battlefield,'victim','next')
        broken=observe_morr_contact(contact,replace(initial,observation_id='move:away',battlefield=moved))
        self.assertFalse(broken.active)
        self.assertTrue(broken.physically_broken)
        returned=observe_morr_contact(broken,replace(initial,observation_id='move:return'))
        self.assertFalse(returned.active)
        self.assertEqual(result.prayers,(contact.activation,))

    def test_battle_end_alone_does_not_break_the_explicit_conditional_duration(self):
        prayer,contact=paid_morr()
        self.assertEqual(prayers_after_battle_end(prayer.prayers,'battle'),prayer.prayers)
        self.assertTrue(contact.active)
