"""Single-source NPC metadata; pure arrivals are not fabricated native frames."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as original_scenario
from tests.unit.test_faith_miracle_reinforcements import authored, components, spec, arrive
from towr.domain.armour_models import ArmourLoadout, ShieldKind
from towr.domain.attack_models import ResilienceProfile
from towr.domain.faith_creature_source_models import initial_creature_snapshot
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_npc_catalog import PcBookNpcProfile, create_pc_book_npc
from towr.domain.pc_npc_champion_models import (
    NpcChampionBody, initial_npc_champion_for_source, initial_npc_champions,
)
from towr.domain.pc_npc_shield_models import (
    NpcShieldLocation, initial_npc_shield_for_source, initial_npc_shields, _with_shield,
)
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation, WeaponItemSource


def full_source(*,champion=False,shield=True):
    source=authored()
    if champion:
        source=replace(source,definition=replace(source.definition,
            injury_policy=TargetInjuryPolicy.CHAMPION,wound_limit=None))
    if not shield:return source
    weapon=WeaponItemSource('own:axe',WeaponKind.AXE,WeaponItemLocation.HELD,WeaponGrip.LEFT)
    return replace(source,definition=replace(source.definition,resilience=ResilienceProfile(5,1)),
        weapons=(weapon,),armour=ArmourLoadout(shield=ShieldKind.SHIELD),shield_hand=WeaponGrip.RIGHT,
        usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))


class ReinforcementNpcMetadataTests(TestCase):
    def test_existing_aggregate_builders_use_the_same_single_descriptive_npc(self):
        original=replace(original_scenario(),enemies=(components(champion=True).participant('minion1'),))
        snapshot=original.enemy('minion1')
        self.assertEqual(initial_npc_shields(original),(initial_npc_shield_for_source(snapshot),))
        self.assertEqual(initial_npc_champions(original),
            (initial_npc_champion_for_source(snapshot,original.day_id),))

    def test_generated_arrival_initializes_its_own_shield_and_actual_day_without_fate(self):
        arrival=arrive(spec(npc=components(champion=True)))
        snapshot=arrival.initial_snapshot
        shield=initial_npc_shield_for_source(snapshot,creature_source=arrival.spec.npc)
        champion=initial_npc_champion_for_source(snapshot,'actual:day')
        self.assertEqual(shield.actor_id,arrival.actor_id)
        self.assertEqual(shield.item_id,arrival.actor_id+':shield')
        self.assertIs(shield.location,NpcShieldLocation.HELD)
        self.assertEqual(champion.daily_wounds,DailyWoundState('actual:day',arrival.actor_id))
        self.assertEqual(champion.timed_wounds,())
        self.assertEqual(champion.body_facts,())
        self.assertEqual(champion.terminal_body,())
        self.assertFalse(hasattr(champion,'fate'))
        self.assertFalse(hasattr(snapshot.state,'fate'))
        self.assertEqual(snapshot.state.weapon_inventory.shield_hand,WeaponGrip.RIGHT)

    def test_full_source_has_no_generated_components_but_retains_real_shield_source(self):
        source=full_source()
        arrival=arrive(spec(npc=source))
        snapshot=arrival.initial_snapshot
        self.assertIsNone(snapshot.definition.generated_components)
        shield=initial_npc_shield_for_source(snapshot,creature_source=source)
        self.assertEqual(shield.kind,source.armour.shield)
        self.assertEqual(shield.actor_id,arrival.actor_id)
        self.assertIsNone(initial_npc_champion_for_source(snapshot,'actual:day'))
        self.assertIsNone(initial_npc_shield_for_source(snapshot))

    def test_full_natural_champion_has_an_actual_empty_inventory_and_anatomy_view(self):
        source=full_source(champion=True,shield=False)
        arrival=arrive(spec(npc=source))
        snapshot=arrival.initial_snapshot
        self.assertIs(type(snapshot.state.injury),CharacterInjuryState)
        metadata=initial_npc_champion_for_source(snapshot,'actual:day')
        self.assertEqual(snapshot.state.weapon_inventory.items,())
        body=NpcChampionBody(arrival.actor_id,snapshot.state.injury,snapshot.state.weapon_inventory,
            metadata.daily_wounds,tool_inventory=snapshot.state.tool_inventory)
        self.assertEqual(body.terminal_body,())
        self.assertEqual(body.daily_wounds.target_id,arrival.actor_id)
        self.assertIsNone(initial_npc_shield_for_source(snapshot,creature_source=source))

    def test_independent_arrivals_do_not_alias_metadata_items_or_day_owners(self):
        first=arrive(spec(npc=components(champion=True),identifier='first'))
        second=arrive(spec(npc=components(champion=True),identifier='second'),battlefield=first.battlefield_after)
        first_shield=initial_npc_shield_for_source(first.initial_snapshot)
        second_shield=initial_npc_shield_for_source(second.initial_snapshot)
        self.assertNotEqual(first_shield.item_id,second_shield.item_id)
        a=initial_npc_champion_for_source(first.initial_snapshot,'day')
        b=initial_npc_champion_for_source(second.initial_snapshot,'day')
        self.assertNotEqual(a.actor_id,b.actor_id)
        self.assertEqual(a.daily_wounds.day_id,b.daily_wounds.day_id)
        self.assertNotEqual(a.daily_wounds.target_id,b.daily_wounds.target_id)

    def test_legacy_book_shield_does_not_invent_complete_equipment_metadata(self):
        snapshot=create_pc_book_npc(PcBookNpcProfile.ORC_BOY_SPEAR_SHIELD,'book:orc')
        self.assertTrue(snapshot.state.holds_shield)
        self.assertIsNone(initial_npc_shield_for_source(snapshot))
        self.assertIsNone(initial_npc_champion_for_source(snapshot,'day'))

    def test_source_definition_hand_and_full_inventory_cannot_be_substituted(self):
        source=full_source()
        snapshot=initial_creature_snapshot(source,'actual:actor',CombatSide.OPPOSITION)
        other=replace(source,definition=replace(source.definition,id='authored:other'))
        with self.assertRaises(ValueError):initial_npc_shield_for_source(snapshot,creature_source=other)
        no_shield=replace(snapshot,state=replace(snapshot.state,holds_shield=False))
        with self.assertRaises(ValueError):initial_npc_shield_for_source(no_shield,creature_source=source)
        no_hand=replace(snapshot,state=replace(snapshot.state,
            weapon_inventory=replace(snapshot.state.weapon_inventory,shield_hand=None)))
        with self.assertRaises(ValueError):initial_npc_shield_for_source(no_hand,creature_source=source)
        with self.assertRaises(TypeError):initial_npc_shield_for_source(snapshot,creature_source={})
        with self.assertRaises(TypeError):initial_npc_champion_for_source(object(),'day')
        with self.assertRaises(TypeError):initial_npc_shield_for_source(object())

    def test_generated_original_and_initialized_arrival_inventory_are_the_same_source(self):
        source=components()
        original=source.participant('actual:actor')
        arrived=initial_creature_snapshot(source,'actual:actor',CombatSide.OPPOSITION)
        self.assertIsNone(original.state.weapon_inventory)
        self.assertIsNotNone(arrived.state.weapon_inventory)
        self.assertEqual(initial_npc_shield_for_source(original),
            initial_npc_shield_for_source(arrived,creature_source=source))
        forged=deepcopy(arrived)
        object.__setattr__(forged.state.weapon_inventory.items[-1],'charges',0)
        with self.assertRaises(ValueError):initial_npc_shield_for_source(forged,creature_source=source)

    def test_full_shield_drop_and_pickup_preserve_actual_natural_and_armour_sources(self):
        source=full_source()
        snapshot=initial_creature_snapshot(source,'actual:actor',CombatSide.OPPOSITION)
        dropped=_with_shield(snapshot,False,mount_source=None,armour_bane_sources=(),creature_source=source)
        self.assertEqual(dropped.state.current_resilience,ResilienceProfile(5))
        self.assertIsNone(dropped.state.weapon_inventory.shield_hand)
        self.assertEqual(dropped.state.weapon_inventory.items,snapshot.state.weapon_inventory.items)
        picked=_with_shield(dropped,True,mount_source=None,armour_bane_sources=(),creature_source=source)
        self.assertEqual(picked,snapshot)
        with self.assertRaises(ValueError):_with_shield(snapshot,False,mount_source=None,
            armour_bane_sources=(),creature_source=replace(source,definition=replace(source.definition,id='authored:other')))

    def test_full_shield_pickup_uses_only_the_declared_actual_hand(self):
        source=replace(full_source(),weapons=(),shield_hand=WeaponGrip.LEFT,usable_hands=(WeaponGrip.LEFT,))
        snapshot=initial_creature_snapshot(source,'actual:actor',CombatSide.OPPOSITION)
        dropped=_with_shield(snapshot,False,mount_source=None,armour_bane_sources=(),creature_source=source)
        picked=_with_shield(dropped,True,mount_source=None,armour_bane_sources=(),creature_source=source)
        self.assertEqual(picked.state.weapon_inventory.shield_hand,WeaponGrip.LEFT)
        self.assertEqual(picked,snapshot)

    def test_champion_initialization_rejects_malformed_day_and_body_sources(self):
        source=components(champion=True)
        snapshot=initial_creature_snapshot(source,'actual:actor',CombatSide.OPPOSITION)
        for day in ('',True,None):
            with self.subTest(day=day),self.assertRaises((TypeError,ValueError)):
                initial_npc_champion_for_source(snapshot,day)
        forged=deepcopy(snapshot)
        object.__setattr__(forged.state.injury,'dead',1)
        with self.assertRaises((TypeError,ValueError)):initial_npc_champion_for_source(forged,'day')
