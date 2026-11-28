"""Dispeller physical dependency; no spell catalogue or synthetic trappings."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_bound_spell_object_resolution import NoDice,request
from tests.unit.test_ongoing_bound_spell_completion import completed_dispel
from tests.unit.test_ongoing_spell_resolution import instance
from towr.domain.bound_spell_object_models import (
    BoundSpellWeaponObjectSource,BoundSpellObjectDestructionMethod as Method,
)
from towr.domain.exacting_test_models import ExactingTestContributionRequest
from towr.domain.ongoing_spell_models import (
    BoundSpellObjectReference,OngoingBoundSpellCompletionRequest,
)
from towr.domain.test_models import TestProfile,TestRequest
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import (
    WeaponGrip,WeaponInventoryState,WeaponItemLocation as Location,WeaponItemSource,
    initial_weapon_inventory,
)
from towr.rules.bound_spell_object_resolution import execute_bound_spell_object_destruction
from towr.rules.exacting_test_resolution import complete_exacting_test_contribution
from towr.rules.ongoing_spell_resolution import complete_bound_ongoing_dispel
from towr.rules.test_resolution import resolve_test


def weapon_request(*,kind=WeaponKind.SWORD,location=Location.HELD,quantity=1,
        selected=True,owner='actor',origin='actor',unit_index=0,inventory=None,**kwargs):
    previous=kwargs.pop('previous',())
    base=request(**kwargs)
    if inventory is None:
        source=WeaponItemSource('bound:weapon',kind,location,
            WeaponGrip.LEFT if location is Location.HELD else None,quantity,
            initially_loaded=False if kind is WeaponKind.PISTOL else None,
            initial_charges=3 if kind is WeaponKind.SCARAB_KNIFE else 0)
        backup=WeaponItemSource('backup',WeaponKind.DAGGER,Location.CARRIED,None)
        inventory=initial_weapon_inventory(origin,(source,backup),shield_hand=WeaponGrip.RIGHT)
    unit=inventory.items[unit_index]
    inventory=replace(inventory,active_item_id=unit.id if selected else inventory.items[-1].id)
    reference=BoundSpellObjectReference(unit.id,'physical:bound-weapon')
    physical=BoundSpellWeaponObjectSource(reference.physical_source_id,reference,owner,unit)
    return replace(base,permission=replace(base.permission,object_source=physical),
        inventory=inventory,previous_attempts=previous)


class BoundSpellWeaponDestructionTests(TestCase):
    def test_held_weapon_spends_action_and_preserves_full_destroyed_unit(self):
        source=weapon_request()
        result=execute_bound_spell_object_destruction(source,NoDice())
        before=source.permission.object_source.weapon
        self.assertEqual(result.destroyed_object,before)
        self.assertEqual(result.previous_inventory,source.inventory)
        self.assertEqual(result.inventory.item(before.id),replace(before,location=Location.SPENT,grip=None))
        self.assertIsNone(result.inventory.active_item_id)
        self.assertEqual(result.inventory.shield_hand,WeaponGrip.RIGHT)
        self.assertEqual(result.inventory.items[1:],source.inventory.items[1:])
        self.assertEqual(result.round_state.active_turn.action_slots[0].execution,result.action)
        self.assertEqual(replace(result),result)

    def test_carried_backup_destruction_does_not_change_another_selected_weapon(self):
        source=weapon_request(location=Location.CARRIED,selected=False)
        result=execute_bound_spell_object_destruction(source,NoDice())
        self.assertTrue(result.destroyed)
        self.assertEqual(result.inventory.active_item_id,source.inventory.active_item_id)
        self.assertEqual(result.inventory.active,source.inventory.active)
        self.assertEqual(result.inventory.shield_hand,source.inventory.shield_hand)

    def test_throwing_stack_destroys_one_physical_unit_not_stock(self):
        source=weapon_request(kind=WeaponKind.THROWING_AXE,location=Location.CARRIED,
            quantity=3,unit_index=1,selected=False)
        result=execute_bound_spell_object_destruction(source,NoDice())
        self.assertEqual(result.reference.item_id,source.inventory.items[1].id)
        self.assertEqual(tuple(unit.location for unit in result.inventory.items),
            (Location.CARRIED,Location.SPENT,Location.CARRIED,Location.CARRIED))
        self.assertEqual(result.inventory.items[0],source.inventory.items[0])
        self.assertEqual(result.inventory.items[2:],source.inventory.items[2:])
        with self.assertRaises(ValueError):
            replace(source.permission.object_source,reference=replace(result.reference,
                item_id=source.inventory.items[1].source_item_id))

    def test_partial_reload_history_and_magical_resources_survive_as_evidence(self):
        source=weapon_request(kind=WeaponKind.PISTOL)
        unit=source.inventory.items[0]
        test=TestRequest('earlier:reload',TestProfile(1,5))
        contribution=complete_exacting_test_contribution(ExactingTestContributionRequest(
            'earlier:contribution',unit.reload.exacting,'actor',test),resolve_test(test,SequenceRandom((1,))))
        partial=replace(unit,reload=replace(unit.reload,exacting=contribution.progress))
        inventory=source.inventory.with_item(partial)
        source=weapon_request(inventory=inventory)
        result=execute_bound_spell_object_destruction(source,NoDice())
        self.assertEqual(result.inventory.items[0].reload,partial.reload)
        self.assertEqual(result.destroyed_object,partial)
        for kind in (WeaponKind.SCARAB_KNIFE,WeaponKind.DRAGON_BOW):
            with self.subTest(kind=kind):
                source=weapon_request(kind=kind,location=Location.CARRIED)
                unit=source.inventory.items[0]
                changed=replace(unit,charges=2) if kind is WeaponKind.SCARAB_KNIFE else replace(unit,dragon_arrow_used=True)
                source=weapon_request(inventory=source.inventory.with_item(changed))
                result=execute_bound_spell_object_destruction(source,NoDice())
                self.assertEqual(result.inventory.items[0].charges,changed.charges)
                self.assertEqual(result.inventory.items[0].dragon_arrow_used,changed.dragon_arrow_used)

    def test_current_custodian_is_distinct_from_initial_origin(self):
        source=weapon_request(origin='previous-owner')
        result=execute_bound_spell_object_destruction(source,NoDice())
        self.assertEqual(result.actor_id,'actor')
        self.assertEqual(result.destroyed_object.initial_actor_id,'previous-owner')
        with self.assertRaisesRegex(ValueError,'current inventory owner'):
            weapon_request(owner='enemy')

    def test_ground_deployed_stuck_and_spent_require_real_custody_first(self):
        source=weapon_request()
        physical=source.permission.object_source
        for location in (Location.DROPPED,Location.DEPLOYED,Location.STUCK,Location.SPENT):
            with self.subTest(location=location),self.assertRaisesRegex(ValueError,'held/carried custody'):
                replace(physical,weapon=replace(physical.weapon,location=location,grip=None))
        result=execute_bound_spell_object_destruction(source,NoDice())
        with self.assertRaises(ValueError):
            result.inventory.with_item(source.inventory.items[0])

    def test_missing_or_changed_complete_unit_cannot_be_destroyed_by_reference_only(self):
        source=weapon_request(kind=WeaponKind.SCARAB_KNIFE)
        with self.assertRaises(ValueError):
            replace(source,inventory=WeaponInventoryState(source.inventory.items[1:]))
        with self.assertRaises(ValueError):
            replace(source,inventory=source.inventory.with_item(replace(source.inventory.items[0],charges=2)))
        with self.assertRaises(TypeError):
            replace(source,inventory=request().inventory)
        result=execute_bound_spell_object_destruction(source,NoDice())
        forged=deepcopy(result)
        object.__setattr__(forged,'inventory',source.inventory)
        self.assertNotEqual(forged,replace(forged))

    def test_failed_and_exacting_attempts_use_real_actions_without_restoring_inventory(self):
        first=execute_bound_spell_object_destruction(weapon_request(method=Method.EXACTING_BRAWN,target=3),
            SequenceRandom((1,10)))
        self.assertFalse(first.destroyed)
        self.assertEqual(first.inventory,first.previous_inventory)
        self.assertEqual(first.progress.accumulated_successes,1)
        second=weapon_request(method=Method.EXACTING_BRAWN,target=3,number=2,
            prefix='second',previous=(first,))
        result=execute_bound_spell_object_destruction(second,SequenceRandom((1,2)))
        self.assertTrue(result.destroyed)
        self.assertEqual(result.progress.accumulated_successes,3)
        self.assertEqual(result.inventory.items[0].location,Location.SPENT)
        failed=execute_bound_spell_object_destruction(weapon_request(method=Method.BRAWN,target=2),
            SequenceRandom((1,10)))
        self.assertFalse(failed.destroyed)
        self.assertEqual(failed.inventory,failed.previous_inventory)
        self.assertTrue(failed.round_state.active_turn.action_slots[0].executed)

    def test_weapon_destruction_and_dispel_complete_in_both_orders_as_distinct_actions(self):
        for destruction_round,dispel_round in ((1,2),(2,1)):
            with self.subTest(destruction_round=destruction_round):
                source=weapon_request(number=destruction_round)
                physical=execute_bound_spell_object_destruction(source,NoDice())
                spell=replace(instance(cv=1,bound=True),bound_object=physical.reference)
                dispel=completed_dispel(spell,dispel_round)
                result=complete_bound_ongoing_dispel(OngoingBoundSpellCompletionRequest(
                    'weapon:complete',dispel,physical,dispel.source.lifetime))
                self.assertEqual(result.end_request.effect_ids,spell.effect_ids)
                self.assertEqual(result.end_request.bound_completion.destruction,physical)
                forged=deepcopy(physical)
                object.__setattr__(forged,'inventory',source.inventory)
                with self.assertRaisesRegex(ValueError,'canonical physical destruction'):
                    replace(result.source,destruction=forged)

    def test_exacting_progress_tracks_same_physical_binding_across_a_grip_change(self):
        first=execute_bound_spell_object_destruction(weapon_request(method=Method.EXACTING_BRAWN,target=3),
            SequenceRandom((1,10)))
        unit=first.inventory.items[0]
        carried=first.inventory.with_item(replace(unit,location=Location.CARRIED,grip=None))
        source=weapon_request(inventory=carried,method=Method.EXACTING_BRAWN,target=3,
            number=2,prefix='after-stow',previous=(first,))
        completed=execute_bound_spell_object_destruction(source,SequenceRandom((1,2)))
        self.assertTrue(completed.destroyed)
        self.assertEqual(completed.progress.accumulated_successes,3)
        self.assertEqual(completed.destroyed_object.location,Location.CARRIED)
        for permission in (replace(source.permission,id='different:method'),
                replace(source.permission,gm_confirmation_id='different:gm'),
                replace(source.permission,required_successes=4),
                replace(source.permission,object_source=replace(source.permission.object_source,
                    reference=replace(source.permission.object_source.reference,physical_source_id='different:binding'),
                    id='different:binding'))):
            with self.subTest(permission=permission.id),self.assertRaises(ValueError):
                replace(source,permission=permission)
