"""C33B: independent Prayer sources, physical targets and fixed max bonus."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import pickle
from unittest import TestCase

from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_catalog import PrayerDuration,PrayerId
from towr.domain.faith_models import faith_access
from towr.domain.faith_prayer_models import PrayerInstance,prayer_bonus,prayers_after_battle_end
from towr.domain.talent_models import DeityId
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import (
    WeaponGrip,WeaponItemLocation,WeaponItemSource,initial_weapon_inventory,
)
from towr.domain.weapon_use_models import build_weapon_use
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph


def axe_instance(*,actor='priest',invocation='first',kind=WeaponKind.AXE,battle='battle'):
    grip=WeaponGrip.BOTH if kind in (WeaponKind.GREATAXE,WeaponKind.HEADSMANS_AXE) else WeaponGrip.LEFT
    inventory=initial_weapon_inventory(actor,(WeaponItemSource('axe',kind,WeaponItemLocation.HELD,grip),))
    use=build_weapon_use(actor,inventory,inventory.items[0].id)
    return PrayerInstance('prayer:'+invocation,actor,battle,PrayerId.WINTERS_BITE,
        (use.primary_item_id,),1,'turn:'+invocation,
        source=faith_access(faith_talents(2,deity=DeityId.ULRIC)),
        activation_action_id='action:'+invocation,weapon_use=use)


def shield_instance(*,actor='priest',invocation='shield',battle='battle'):
    return PrayerInstance('prayer:'+invocation,actor,battle,PrayerId.SHIELD_OF_MYRMIDIA,
        (actor,),1,'turn:'+invocation,
        source=faith_access(faith_talents(2,deity=DeityId.MYRMIDIA)),
        activation_action_id='action:'+invocation)


class FaithPrayerInstanceTests(TestCase):
    def test_repeated_numeric_bonus_is_maximum_without_discarding_sources(self):
        first=axe_instance()
        second=replace(first,instance_id='prayer:second',activation_action_id='action:second')
        bank=(first,second)
        self.assertEqual(prayer_bonus(bank,first.weapon_use.primary_item_id,PrayerId.WINTERS_BITE),1)
        self.assertEqual(bank,(first,second))
        self.assertIsNot(first,second)
        # Ending one source must not erase the same effect of the remaining one.
        self.assertEqual(prayer_bonus((second,),first.target_ids[0],PrayerId.WINTERS_BITE),1)
        self.assertEqual(prayer_bonus((),first.target_ids[0],PrayerId.WINTERS_BITE),0)
        self.assertEqual(first.source.miracles_spent,0)

    def test_physical_weapon_targets_do_not_alias_the_same_local_item_name(self):
        first=axe_instance()
        other=axe_instance(actor='other',invocation='other')
        self.assertNotEqual(first.target_ids,other.target_ids)
        self.assertEqual(first.weapon_use.primary.source_item_id,other.weapon_use.primary.source_item_id)
        self.assertEqual(prayer_bonus((first,),other.target_ids[0],PrayerId.WINTERS_BITE),0)
        self.assertEqual(prayer_bonus((first,other),other.target_ids[0],PrayerId.WINTERS_BITE),1)
        self.assertEqual(prayer_bonus((first,),'priest',PrayerId.WINTERS_BITE),0)

    def test_shield_uses_the_current_battlefield_instead_of_frozen_targets(self):
        first=shield_instance()
        second=shield_instance(actor='other',invocation='other-shield')
        bank=(first,second)
        battlefield=PcBattlefieldState(SpatialBattleState(ZoneGraph(('near','far')),(
            SpatialEntityPlacement('priest','allies','near'),SpatialEntityPlacement('other','allies','near'),
            SpatialEntityPlacement('axe-priest','allies','near'),
            SpatialEntityPlacement('ally','allies','near'),SpatialEntityPlacement('outside','enemies','near'))),())
        def bonus(rows,target):return prayer_bonus(rows,target,PrayerId.SHIELD_OF_MYRMIDIA,
            battlefield=battlefield,battle_id='battle')
        self.assertEqual(bonus(bank,'ally'),1)
        self.assertEqual(bonus(bank,'outside'),0)
        self.assertEqual(bonus((),'ally'),0)
        axe=axe_instance(actor='axe-priest')
        self.assertEqual(bonus((axe,first),'ally'),1)
        self.assertEqual(prayer_bonus((axe,first),axe.target_ids[0],PrayerId.WINTERS_BITE),1)

    def test_battle_expiry_preserves_the_exact_independent_sources_until_end(self):
        first=axe_instance()
        shield=shield_instance(actor='shield-priest')
        self.assertIs(first.duration,PrayerDuration.END_OF_BATTLE)
        self.assertIs(shield.duration,PrayerDuration.END_OF_BATTLE)
        bank=(first,shield)
        self.assertEqual(prayers_after_battle_end(bank,'another-battle'),bank)
        self.assertEqual(prayers_after_battle_end(bank,'battle'),())
        self.assertEqual(bank,(first,shield))

    def test_duplicate_activation_ids_action_aliases_and_other_battles_are_rejected(self):
        first=axe_instance()
        for bank in ((first,first),(first,replace(first,instance_id='alias')),
                (first,axe_instance(invocation='other',battle='other-battle'))):
            with self.subTest(bank=bank),self.assertRaises(ValueError):
                prayer_bonus(bank,first.target_ids[0],PrayerId.WINTERS_BITE)

    def test_full_entitlements_and_actual_held_weapon_source_are_required(self):
        first=axe_instance()
        for source in (faith_access(()),faith_access(faith_talents(1)),
                faith_access(faith_talents(2,deity=DeityId.SIGMAR))):
            with self.subTest(source=source),self.assertRaises(ValueError):
                replace(first,source=source)
        with self.assertRaises(TypeError):replace(first,weapon_use=None)
        with self.assertRaises(ValueError):replace(first,actor_id='another')
        with self.assertRaises(ValueError):replace(first,target_ids=('axe',))
        with self.assertRaises(ValueError):axe_instance(kind=WeaponKind.SWORD)
        for kind in (WeaponKind.AXE,WeaponKind.GREATAXE,WeaponKind.THROWING_AXE,WeaponKind.HEADSMANS_AXE):
            with self.subTest(kind=kind):self.assertEqual(axe_instance(kind=kind).weapon_use.kind,kind)
        with self.assertRaises(ValueError):replace(shield_instance(),weapon_use=first.weapon_use)
        with self.assertRaises(ValueError):replace(shield_instance(),target_ids=('ally',))

    def test_one_owner_cannot_pray_to_two_gods_or_refill_miracles_between_activations(self):
        first=axe_instance()
        with self.assertRaises(ValueError):
            prayer_bonus((first,shield_instance()),first.target_ids[0],PrayerId.WINTERS_BITE)
        acquired=faith_talents(3,deity=DeityId.ULRIC)
        spent=replace(first,source=faith_access(acquired,1))
        restored=replace(first,instance_id='refill',activation_action_id='refill:action',
            source=faith_access(acquired,0))
        with self.assertRaises(ValueError):
            prayer_bonus((spent,restored),first.target_ids[0],PrayerId.WINTERS_BITE)
        unspent=replace(spent,source=faith_access(acquired,0))
        later=replace(spent,instance_id='spent:later',activation_action_id='spent:later:action')
        self.assertEqual(prayer_bonus((unspent,later),first.target_ids[0],PrayerId.WINTERS_BITE),1)

    def test_forged_caches_untyped_values_and_mutable_banks_are_not_repaired(self):
        first=axe_instance()
        forged=deepcopy(first)
        object.__setattr__(forged.source,'prayers',())
        with self.assertRaises(ValueError):prayer_bonus((forged,),first.target_ids[0],PrayerId.WINTERS_BITE)
        forged=deepcopy(first)
        object.__setattr__(forged,'prayer_id','winters_bite')
        with self.assertRaises(TypeError):prayer_bonus((forged,),first.target_ids[0],PrayerId.WINTERS_BITE)
        with self.assertRaises(TypeError):prayer_bonus([first],first.target_ids[0],PrayerId.WINTERS_BITE)
        with self.assertRaises(TypeError):prayer_bonus((first,),first.target_ids[0],'winters_bite')
        with self.assertRaises(ValueError):prayer_bonus((first,),first.target_ids[0],PrayerId.MARTYR)
        with self.assertRaises(ValueError):replace(first,activation_round=True)
        with self.assertRaises(ValueError):replace(first,target_ids=first.target_ids*2)
        with self.assertRaises(TypeError):replace(first,target_ids=list(first.target_ids))

    def test_instances_are_immutable_and_pickle_replay_keeps_full_sources(self):
        first=axe_instance()
        bank=(first,shield_instance(actor='shield-priest'))
        replay=pickle.loads(pickle.dumps(bank))
        self.assertEqual(replay,bank)
        self.assertEqual(prayer_bonus(replay,first.target_ids[0],PrayerId.WINTERS_BITE),1)
        with self.assertRaises(FrozenInstanceError):first.battle_id='changed'
