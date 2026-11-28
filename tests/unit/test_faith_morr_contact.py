"""C36: actual contact/equipment facts, no reconstructed hands or consciousness."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import pickle
from unittest import TestCase

from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_morr_contact_models import (
    MorrContactSnapshot,MorrContactLedger,MorrContactBreakReason,observe_morr_contact,
)
from towr.domain.faith_observance_models import (
    FaithObservanceLedger,FaithObservanceEvent,FaithObservanceKind,observe_faith_event,
)
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.tool_inventory_models import ToolInventoryState,ToolItemSource,ToolKind,initial_tool_inventory
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import (
    WeaponGrip,WeaponInventoryState,WeaponItemSource,WeaponItemLocation,initial_weapon_inventory,
)


def observance(*,actor='priest',battle='battle',observed=True):
    return FaithObservanceLedger(FaithFavourSource(actor,battle,faith_talents(2,deity=DeityId.MORR),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:observance',observed,0)))


def battlefield():
    graph=ZoneGraph(('near','next'),(ZoneConnection('near','next'),))
    places=(SpatialEntityPlacement('priest','allies','near'),SpatialEntityPlacement('victim','enemies','near'))
    return PcBattlefieldState(SpatialBattleState(graph,places),(('priest','victim'),))


def snapshot(**changes):
    values=dict(observation_id='initial',actor_id='priest',target_id='victim',battlefield=battlefield(),
        inventory=WeaponInventoryState(),tools=ToolInventoryState(),
        usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),caster_conscious=True,
        consciousness_source_id='gm:conscious-now',touching_confirmed=True,
        contact_source_id='actual:contact',observance=observance())
    values.update(changes)
    return MorrContactSnapshot(**values)


def activation(first):
    return PrayerInstance('prayer:morr','priest','battle',PrayerId.STAY_MORRS_HAND,('victim',),
        1,'turn:prayer',source=first.observance.miracles.access,activation_action_id='action:prayer')


def ledger():
    first=snapshot()
    return MorrContactLedger(activation(first),first)


class MorrContactTests(TestCase):
    def test_two_real_free_usable_hands_keep_contact_even_with_an_opponent(self):
        current=ledger()
        self.assertTrue(current.initial.valid_contact)
        self.assertTrue(current.initial.protection_active)
        self.assertTrue(current.active)
        self.assertFalse(current.physically_broken)
        self.assertIsNone(current.break_observation_id)
        self.assertEqual(current.initial.inventory,WeaponInventoryState())
        self.assertEqual(pickle.loads(pickle.dumps(current)),current)
        with self.assertRaises(FrozenInstanceError):current.active=False

    def test_held_weapon_shield_and_held_tool_each_prevent_two_free_hands(self):
        weapon=initial_weapon_inventory('priest',(
            WeaponItemSource('weapon',WeaponKind.SWORD,WeaponItemLocation.HELD,WeaponGrip.LEFT),))
        shield=WeaponInventoryState(shield_hand=WeaponGrip.RIGHT)
        tool=initial_tool_inventory('priest',(
            ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.HELD,WeaponGrip.LEFT),))
        for changes in ({'inventory':weapon},{'inventory':shield},{'tools':tool}):
            with self.subTest(changes=changes):
                current=snapshot(**changes)
                self.assertFalse(current.valid_contact)
                self.assertIn(MorrContactBreakReason.HANDS_OCCUPIED,current.break_reasons)
                self.assertFalse(current.protection_active)
                with self.assertRaises(ValueError):MorrContactLedger(activation(current),current)
        self.assertIs(weapon.items[0].location,WeaponItemLocation.HELD)
        self.assertIs(tool.items[0].location,WeaponItemLocation.HELD)
        with self.assertRaises(ValueError):snapshot(inventory=weapon,tools=tool)

    def test_carried_items_do_not_occupy_hands_and_origins_are_not_current_owners(self):
        # Origin persists after transfer; no false ownership inference from its name.
        weapon=initial_weapon_inventory('previous-owner',(
            WeaponItemSource('weapon',WeaponKind.SWORD,WeaponItemLocation.CARRIED,None),))
        tool=initial_tool_inventory('priest',(
            ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None),))
        self.assertTrue(snapshot(inventory=weapon,tools=tool).valid_contact)

    def test_unusable_hand_and_explicit_unconsciousness_or_contact_loss_are_physical_breaks(self):
        for changes,reason in (({'usable_hands':(WeaponGrip.LEFT,)},MorrContactBreakReason.NOT_TWO_USABLE_HANDS),
                ({'caster_conscious':False},MorrContactBreakReason.NOT_CONSCIOUS),
                ({'touching_confirmed':False},MorrContactBreakReason.NO_CONFIRMED_CONTACT)):
            with self.subTest(changes=changes):
                current=snapshot(**changes)
                self.assertFalse(current.valid_contact)
                self.assertIn(reason,current.break_reasons)
        for changes in ({'caster_conscious':1},{'touching_confirmed':1},
                {'consciousness_source_id':''},{'contact_source_id':''},{'usable_hands':['left','right']}):
            with self.subTest(changes=changes),self.assertRaises(TypeError):snapshot(**changes)
        for hands in ((WeaponGrip.LEFT,WeaponGrip.LEFT),(WeaponGrip.BOTH,)):
            with self.assertRaises(ValueError):snapshot(usable_hands=hands)

    def test_real_close_including_zone_border_is_required_not_same_zone_alone(self):
        state=battlefield()
        separated=with_actor_placement(state,'victim','near')
        self.assertFalse(snapshot(battlefield=separated).valid_contact)
        far=with_actor_placement(state,'victim','next')
        self.assertIn(MorrContactBreakReason.OUT_OF_CLOSE,snapshot(battlefield=far).break_reasons)
        boundary=with_actor_placement(state,'victim','next',close_to_ids=('priest',))
        self.assertTrue(snapshot(battlefield=boundary).valid_contact)

    def test_physical_break_does_not_restart_when_target_returns(self):
        initial=ledger()
        far=with_actor_placement(initial.initial.battlefield,'victim','next')
        broken=observe_morr_contact(initial,snapshot(observation_id='left',battlefield=far))
        returned=observe_morr_contact(broken,snapshot(observation_id='returned'))
        self.assertTrue(returned.latest.valid_contact)
        self.assertTrue(returned.physically_broken)
        self.assertFalse(returned.active)
        self.assertEqual(returned.break_observation_id,'left')
        self.assertTrue(initial.active)
        self.assertEqual(initial.observations,())
        # A fresh activation is independent; an old broken instance is unchanged.
        new=replace(initial.activation,instance_id='prayer:new',activation_action_id='action:new')
        self.assertTrue(MorrContactLedger(new,snapshot(observation_id='new')).active)

    def test_faith_breach_only_suspends_protection_without_inventing_physical_break(self):
        initial=ledger()
        breached=observe_faith_event(initial.initial.observance,FaithObservanceEvent(
            'breach','priest','battle',FaithObservanceKind.BREACH,'actual:breach'))
        suspended=observe_morr_contact(initial,snapshot(observation_id='suspended',observance=breached))
        self.assertTrue(suspended.latest.valid_contact)
        self.assertFalse(suspended.latest.protection_active)
        self.assertFalse(suspended.physically_broken)
        self.assertFalse(suspended.active)
        amended=observe_faith_event(breached,FaithObservanceEvent('amends','priest','battle',
            FaithObservanceKind.AMENDS,'trial:actual','gm:trial'))
        restored=observe_morr_contact(suspended,snapshot(observation_id='restored',observance=amended))
        self.assertTrue(restored.active)
        self.assertFalse(restored.physically_broken)
        with self.assertRaises(ValueError):
            observe_morr_contact(suspended,snapshot(observation_id='rewind'))

    def test_foreign_actor_target_battle_round_and_replayed_observation_are_rejected(self):
        initial=ledger()
        with self.assertRaises(ValueError):snapshot(observance=observance(actor='other'))
        with self.assertRaises(ValueError):MorrContactLedger(replace(initial.activation,battle_id='other'),initial.initial)
        with self.assertRaises(ValueError):MorrContactLedger(replace(initial.activation,target_ids=('priest',)),initial.initial)
        with self.assertRaises(ValueError):MorrContactLedger(replace(initial.activation,activation_round=2),initial.initial)
        with self.assertRaises(ValueError):observe_morr_contact(initial,initial.initial)
        with self.assertRaises(ValueError):observe_morr_contact(initial,snapshot(observation_id='foreign',
            observance=observance(battle='foreign')))
        later_state=replace(initial.initial.battlefield,spatial=replace(initial.initial.battlefield.spatial,round_number=2))
        later=observe_morr_contact(initial,snapshot(observation_id='later',battlefield=later_state))
        with self.assertRaises(ValueError):observe_morr_contact(later,snapshot(observation_id='past'))

    def test_forged_caches_and_mutable_source_collections_are_not_repaired(self):
        initial=ledger()
        changed=deepcopy(initial.initial)
        object.__setattr__(changed,'caster_conscious',False)
        with self.assertRaises(ValueError):observe_morr_contact(initial,changed)
        forged=deepcopy(initial)
        object.__setattr__(forged,'active',False)
        with self.assertRaises(ValueError):observe_morr_contact(forged,snapshot(observation_id='next'))
        forged=deepcopy(initial.initial)
        object.__setattr__(forged.battlefield.spatial,'placements',list(forged.battlefield.spatial.placements))
        with self.assertRaises(TypeError):replace(forged)
        with self.assertRaises(TypeError):replace(initial,observations=[snapshot(observation_id='next')])
