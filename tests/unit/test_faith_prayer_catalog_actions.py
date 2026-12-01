"""Every PG138–149 action Prayer has a real paid activation, not an effect grant."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_prayer_action import started
from tests.support.faith_prayers import prepared_prayer
from towr.domain.faith_catalog import PRAYER_DEFINITIONS,PrayerEffect,PrayerId,PrayerTiming,prayer_definition
from towr.domain.faith_prayer_action_models import execute_faith_prayer,faith_prayer_declaration
from towr.domain.turn_models import ActionSlotGrant
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponInventoryState,WeaponItemLocation
from towr.domain.weapon_use_models import build_weapon_use


ACTION_PRAYERS=tuple(row.id for row in PRAYER_DEFINITIONS if row.timing is PrayerTiming.ACTION)


class FaithPrayerCatalogActionTests(TestCase):
    def test_all_29_action_prayers_execute_actual_reserved_slots_for_both_sides(self):
        self.assertEqual(len(ACTION_PRAYERS),29)
        self.assertEqual(set(ACTION_PRAYERS),set(PrayerId)-{PrayerId.RANALDS_LUCK})
        for prayer in ACTION_PRAYERS:
            for actor in ('pc','npc'):
                # The shared payment owner consumes an already supplied slot;
                # scenario admission never grants Fate to an NPC.
                for second in ((False,True) if actor=='pc' else (False,)):
                    with self.subTest(prayer=prayer,actor=actor,second=second):
                        request=prepared_prayer(prayer,actor=actor,second=second)
                        result=execute_faith_prayer(request)
                        self.assertTrue(result.slot.executed)
                        self.assertEqual(result.slot.grant,ActionSlotGrant.FATE if second else ActionSlotGrant.STANDARD)
                        self.assertEqual(result.prayers,(request.activation,))
                        self.assertEqual(result.observance,request.observance)
                        self.assertEqual(result.round_state.active_turn.action_slots[:-1],
                            request.round_state.active_turn.action_slots[:-1])
                        self.assertEqual(result.observance.miracles.access.miracles_spent,0)
                        with self.assertRaises(ValueError):replace(request,round_state=result.round_state)

    def test_every_new_activation_rejects_owner_source_clock_and_action_forgery(self):
        for prayer in ACTION_PRAYERS:
            with self.subTest(prayer=prayer):
                request=prepared_prayer(prayer)
                for changes in (dict(battle_id='foreign'),dict(activation_round=2),
                        dict(activation_turn_id='foreign'),dict(activation_action_id='foreign')):
                    with self.assertRaises(ValueError):
                        replace(request,activation=replace(request.activation,**changes))
                with self.assertRaises(ValueError):replace(request,turn_start=started('npc'))
                with self.assertRaises(ValueError):replace(request,round_state=request.turn_start.state)
                forged=deepcopy(request)
                object.__setattr__(forged.activation.source,'prayers',())
                with self.assertRaises(ValueError):execute_faith_prayer(forged)

    def test_session_start_prayer_cannot_borrow_the_action_owner_or_activation(self):
        with self.assertRaises(ValueError):faith_prayer_declaration(PrayerId.RANALDS_LUCK)
        first=prepared_prayer(PrayerId.AN_INVITATION)
        with self.assertRaises(ValueError):replace(first.activation,prayer_id=PrayerId.RANALDS_LUCK)

    def test_general_targets_are_typed_unique_and_effect_eligibility_is_separate(self):
        for prayer in ACTION_PRAYERS:
            if prayer in (PrayerId.WINTERS_BITE,PrayerId.SHIELD_OF_MYRMIDIA,PrayerId.STAGS_LEAP,
                    PrayerId.MARTYR,PrayerId.STAY_MORRS_HAND):continue
            if prayer_definition(prayer).effect_category is PrayerEffect.WEAPON_BLESSING:continue
            with self.subTest(prayer=prayer):
                first=prepared_prayer(prayer)
                activation=replace(first.activation,target_ids=('scene:first','scene:second'))
                self.assertEqual(execute_faith_prayer(replace(first,activation=activation)).prayers,(activation,))
                for targets in ((),['target'],('target',None),(' ',)):
                    with self.assertRaises(TypeError):replace(first.activation,target_ids=targets)
                with self.assertRaises(ValueError):replace(first.activation,target_ids=('target','target'))

    def test_weapon_blessings_require_actual_actor_primary_without_invented_family(self):
        for prayer in (PrayerId.HAMMER_OF_SIGMAR,PrayerId.SWORD_OF_JUSTICE):
            with self.subTest(prayer=prayer):
                first=prepared_prayer(prayer)
                # Paying the action does not prove Hammer/Sword effect legality.
                self.assertIs(first.activation.weapon_use.kind,WeaponKind.STAFF)
                with self.assertRaises(TypeError):replace(first.activation,weapon_use=None)
                with self.assertRaises(ValueError):replace(first.activation,target_ids=('held',))
                with self.assertRaises(ValueError):replace(first.activation,actor_id='foreign')
                unarmed=build_weapon_use('pc',WeaponInventoryState(),None)
                with self.assertRaises(ValueError):replace(first.activation,weapon_use=unarmed)
                use=first.activation.weapon_use
                dropped=replace(use.primary,location=WeaponItemLocation.CARRIED,grip=None)
                forged=deepcopy(first.activation)
                object.__setattr__(forged.weapon_use,'inventory',use.inventory.with_item(dropped))
                with self.assertRaises(ValueError):replace(forged)
