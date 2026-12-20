"""Actual native actor-bank binding before the C32 action/hand decision."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_magic_scenarios import magic_scenario
from tests.integration.test_c26_npc_magic_native import scene as npc_scene
from towr.domain.bound_spell_object_models import (
    BoundSpellWeaponObjectSource,BoundSpellObjectDestructionPermission,
    BoundSpellObjectDestructionMethod as Method,
)
from towr.domain.ongoing_spell_models import BoundSpellObjectReference
from towr.domain.pc_bound_object_models import (
    bind_pc_bound_weapon_permission,pc_bound_weapon_context,
)
from towr.domain.pc_melee_result_models import initial_pc_melee_state,PcMeleeStep,pc_melee_action_id
from towr.domain.turn_models import CombatTurnStartRequest,CombatSide
from towr.domain.weapon_inventory_models import WeaponItemLocation as Location
from towr.domain.weapon_catalog import WeaponKind
from towr.rules.turn_resolution import start_combat_turn


def permission_for(state,actor):
    inventory=(state.participant(actor).weapon_inventory if actor in state.source.pc_activation_order
        else state.enemy(actor).state.weapon_inventory)
    unit=inventory.items[0]
    reference=BoundSpellObjectReference(unit.id,'bound:physical')
    source=BoundSpellWeaponObjectSource(reference.physical_source_id,reference,actor,unit)
    return BoundSpellObjectDestructionPermission('bound:permission',source,'gm:physical-method',Method.OBVIOUS)


def current_state(*,npc_side=None):
    source=magic_scenario(enemies=1,spells=())
    if npc_side is not None:
        source=npc_scene(ally=npc_side is CombatSide.PLAYERS_AND_ALLIES)
    return initial_pc_melee_state(source)


class NativeBoundWeaponSourceTests(TestCase):
    def test_binds_actual_pc_inventory_conditions_clock_and_source_zone(self):
        state=current_state()
        permission=permission_for(state,'pc1')
        turn=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'pc1')+':start',state.round_state,'pc1'))
        state=PcMeleeStep(state,turn).state
        context=pc_bound_weapon_context(state,'bound:instance',permission)
        self.assertEqual(context.inventory,state.participant('pc1').weapon_inventory)
        self.assertEqual(context.permission,permission)
        self.assertEqual(context.round_state,state.round_state)
        self.assertEqual(context.actor_conditions,state.participant('pc1').injury.conditions)
        self.assertEqual(context.spatial.placement_for('pc1').zone_id,state.source.facts.zone_id)
        self.assertEqual(context.spatial.round_number,state.round_state.round_number)
        self.assertEqual(context.history_index,len(state.history))
        self.assertEqual(context.battle_id,state.source.id)
        self.assertEqual(context.previous_attempts,())
        self.assertEqual(state.round_state.active_turn.action_slots,())

    def test_current_snapshot_is_not_restored_from_initial_permission(self):
        state=current_state()
        permission=permission_for(state,'pc1')
        member=state.participant('pc1')
        unit=member.weapon_inventory.items[0]
        inventory=member.weapon_inventory.with_item(replace(unit,location=Location.CARRIED,grip=None))
        from towr.domain.pc_weapon_inventory import replace_pc_member
        changed=replace(state,party=(replace_pc_member(member,weapon_inventory=inventory),))
        bound=bind_pc_bound_weapon_permission(changed,permission)
        self.assertEqual(bound.object_source.weapon,inventory.items[0])
        self.assertEqual(bound.object_source.weapon.location,Location.CARRIED)
        self.assertEqual(permission.object_source.weapon.location,Location.HELD)

    def test_binds_real_generated_enemy_and_ally_inventory_without_pc_fate(self):
        for side,actor in ((CombatSide.OPPOSITION,'minion1'),(CombatSide.PLAYERS_AND_ALLIES,'ally:mage')):
            with self.subTest(side=side):
                state=current_state(npc_side=side)
                permission=permission_for(state,actor)
                bound=bind_pc_bound_weapon_permission(state,permission)
                self.assertEqual(bound.object_source.weapon,state.enemy(actor).state.weapon_inventory.items[0])
                self.assertEqual(bound.object_source.inventory_owner_actor_id,actor)
                self.assertFalse(hasattr(bound,'fate'))

    def test_foreign_owner_or_changed_physical_origin_cannot_use_actual_bank(self):
        state=current_state()
        permission=permission_for(state,'pc1')
        physical=permission.object_source
        with self.assertRaises(ValueError):
            bind_pc_bound_weapon_permission(state,replace(permission,
                object_source=replace(physical,inventory_owner_actor_id='minion1')))
        changed=replace(physical.weapon,source=replace(physical.weapon.source,kind=WeaponKind.AXE))
        with self.assertRaisesRegex(ValueError,'physical origin'):
            bind_pc_bound_weapon_permission(state,replace(permission,object_source=replace(physical,weapon=changed)))
        with self.assertRaisesRegex(ValueError,'source actor bank'):
            bind_pc_bound_weapon_permission(state,replace(permission,
                object_source=replace(physical,inventory_owner_actor_id='absent')))

    def test_ground_or_spent_current_items_cannot_become_accessible_by_stale_permission(self):
        state=current_state()
        permission=permission_for(state,'pc1')
        member=state.participant('pc1')
        from towr.domain.pc_weapon_inventory import replace_pc_member
        for location in (Location.DROPPED,Location.SPENT):
            with self.subTest(location=location):
                inventory=member.weapon_inventory.with_item(replace(member.weapon_inventory.items[0],
                    location=location,grip=None))
                changed=replace(state,party=(replace_pc_member(member,weapon_inventory=inventory),))
                with self.assertRaisesRegex(ValueError,'held/carried custody'):
                    bind_pc_bound_weapon_permission(changed,permission)

    def test_source_context_does_not_grant_another_actor_turn(self):
        state=current_state(npc_side=CombatSide.OPPOSITION)
        permission=permission_for(state,'minion1')
        with self.assertRaisesRegex(ValueError,'own active turn'):
            pc_bound_weapon_context(state,'bound:instance',permission)
        turn=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'pc1')+':start',state.round_state,'pc1'))
        state=PcMeleeStep(state,turn).state
        with self.assertRaisesRegex(ValueError,'own active turn'):
            pc_bound_weapon_context(state,'bound:instance',permission)

    def test_missing_or_forged_native_bank_is_rejected(self):
        state=current_state()
        permission=permission_for(state,'pc1')
        with self.assertRaisesRegex(TypeError,'exact public or owner-issued execution frame'):
            bind_pc_bound_weapon_permission(object(),permission)
        bad=deepcopy(state)
        object.__setattr__(bad.party[0],'weapon_inventory',None)
        with self.assertRaises((TypeError,ValueError)):
            bind_pc_bound_weapon_permission(bad,permission)
