"""Actual paid Net sources and literal K1 receipts on explicit body views.

Later views are component inputs, never fabricated native after-frames.
"""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.unit.test_companion_attack_wrappers import PreparedAttackView
from tests.unit.test_companion_weighted_net import throw,release,reserve
from tests.unit.test_faith_miracle_reinforcements import authored
from tests.unit.test_talent_actor_source import npc
from tests.helpers import SequenceRandom
from towr.domain.condition_models import Condition
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_actor_models import pc_actor_npc_update
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_weighted_net_models import (
    PcNetLocation,initial_npc_weighted_nets_for_source,initial_weighted_nets,
    validate_weighted_net_bank,weighted_net_for_actor,weighted_net_has_usable_attack,
    weighted_net_profile,weighted_net_recovery_options,weighted_nets_after_equipment,
    build_weighted_net_release,build_weighted_net_pickup,weighted_net_pickup_item,
    PcNetPickupProof,project_weighted_net_step,_pickup_hands,
)
from towr.rules.recover_resolution import execute_recover_action
from towr.domain.turn_models import CombatActionKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource
from towr.domain.weapon_catalog import WeaponKind


def net_description():
    source=reinforcement_source();context=source.battlefield.faith_context
    offer=context.miracle_offers[0];template=offer.reinforcements[0]
    generated=replace(npc(),weapons=initial_generated_weapons(GeneratedWeapon.WEIGHTED_NET),
        ballistic_skill=2,throwing=4,brawn=3)
    full=authored()
    attack=replace(weighted_net_profile(2,4,full.characteristics.strength),id='authored:net')
    item=WeaponItemSource('own:net',WeaponKind.WEIGHTED_NET,WeaponItemLocation.HELD,WeaponGrip.BOTH)
    full=replace(full,gm_confirmation_id=context.gm_confirmation_id,
        characteristics=replace(full.characteristics,ballistic_skill=2),skills=replace(full.skills,throwing=4),
        definition=replace(full.definition,attacks=(attack,*full.definition.attacks)),
        weapons=(item,),usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))
    specs=(replace(template,id='generated-net',npc=generated),replace(template,id='full-net',npc=full),
        replace(template,id='natural-wolf'))
    return replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
        miracle_offers=(replace(offer,reinforcements=specs),))))


def body_view(state):
    values={name:getattr(state,name) for name in state.__dataclass_fields__}
    values['battlefield']=replace(state.battlefield,spatial=replace(state.battlefield.spatial,round_number=2))
    return PreparedAttackView(_base=state,**values)


class ReinforcementNetTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=prepare_pc_melee_state(net_description())
        cls.proof=build_pc_miracle(cls.before,'pc','gm:reinforcements')
        cls.state=PcMeleeStep(cls.before,cls.proof).state
        cls.generated,cls.full,cls.natural=(row.source.actor_id for row in cls.state.reinforcements)

    def test_paid_birth_adds_exact_generated_and_full_inventory_units_once(self):
        self.assertEqual(initial_weighted_nets(self.before.source),())
        expected=tuple(item for arrival in self.proof.reinforcements
            for item in initial_npc_weighted_nets_for_source(arrival.initial_snapshot))
        self.assertEqual(len(expected),2)
        self.assertEqual(self.state.weighted_nets,expected)
        self.assertEqual(tuple(item.owner_id for item in expected),(self.generated,self.full))
        self.assertTrue(all(item.location is PcNetLocation.HELD for item in expected))
        self.assertEqual(self.state.source,self.before.source)
        validate_weighted_net_bank(self.state)
        self.assertEqual(replace(self.state).weighted_nets,expected)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(self.state,self.proof)

    def test_full_and_generated_throw_keep_actual_units_and_independent_burden_sources(self):
        state=body_view(self.state)
        bound,first=throw(state,self.generated,self.natural)
        bound,second=throw(bound,self.full,self.natural)
        self.assertEqual(tuple(item.bound_target_id for item in bound.weighted_nets),(self.natural,self.natural))
        for actor in (self.generated,self.full):
            item=weighted_net_for_actor(bound,actor)
            self.assertIs(item.location,PcNetLocation.BOUND)
            self.assertIs(bound.enemy(actor).state.weapon_inventory.item(item.item_id).location,WeaponItemLocation.DEPLOYED)
            self.assertTrue(weighted_net_has_usable_attack(bound,actor))
        validate_weighted_net_bank(bound)
        proof,updates=release(bound,self.natural,bound.weighted_nets[0])
        self.assertEqual((proof.request.choice.test.profile.base_dice,proof.request.choice.test.profile.threshold),(5,3))
        after=PreparedAttackView(**{**vars(bound),**updates})
        self.assertTrue(after.enemy(self.natural).state.injury.conditions.has(Condition.BURDENED))
        self.assertIs(after.weighted_nets[1].location,PcNetLocation.BOUND)

    def test_full_brawn_and_actual_hands_do_not_borrow_generated_or_wolf_rules(self):
        bound,_=throw(body_view(self.state),self.generated,self.full)
        item=weighted_net_for_actor(bound,self.generated)
        reserve(bound,self.full,CombatActionKind.RECOVER)
        request=build_weighted_net_release(bound,self.full,item.item_id)
        source=bound.reinforcements[1].source.npc
        self.assertEqual((request.choice.test.profile.base_dice,request.choice.test.profile.threshold),
            (source.characteristics.strength,source.skills.brawn))
        self.assertIsNone(bound.enemy(self.full).definition.generated_components)
        self.assertTrue(weighted_net_has_usable_attack(bound,self.natural))
        self.assertTrue(_pickup_hands(bound,self.full))
        self.assertFalse(_pickup_hands(bound,self.natural))

    def test_full_npc_real_missed_net_pickup_restores_the_same_unit_in_its_own_bank(self):
        state=body_view(self.state)
        zone=state.battlefield.spatial.placement_for(self.full).zone_id
        state.battlefield=with_actor_placement(state.battlefield,self.full,zone,close_to_ids=(self.natural,))
        free,_=throw(state,self.full,self.natural,hit=False)
        item=weighted_net_for_actor(free,self.full)
        self.assertIs(item.location,PcNetLocation.FREE)
        reserve(free,self.full,CombatActionKind.RECOVER)
        request=build_weighted_net_pickup(free,item.item_id)
        result=execute_recover_action(request,SequenceRandom(()))
        picked,field=weighted_net_pickup_item(free,item.item_id)
        proof=PcNetPickupProof(request,result,item.item_id,item,picked,free.battlefield,field)
        updates=weighted_nets_after_equipment(free,proof,project_weighted_net_step(free,proof))
        after=PreparedAttackView(**{**vars(free),**updates,'history':(*free.history,proof)})
        inventory=after.enemy(self.full).state.weapon_inventory
        self.assertEqual(inventory.active_item_id,item.item_id)
        self.assertEqual((inventory.active.location,inventory.active.grip),(WeaponItemLocation.HELD,WeaponGrip.BOTH))
        self.assertEqual(len(inventory.items),1)
        self.assertEqual(after.enemies,state.enemies)
        self.assertIs(weighted_net_for_actor(after,self.full).location,PcNetLocation.HELD)
        validate_weighted_net_bank(after)

    def test_arrival_or_unknown_identity_does_not_grant_an_early_recover(self):
        state=body_view(self.state)
        reserve(state,self.full,CombatActionKind.RECOVER)
        state.round_state=replace(state.round_state,round_number=1)
        self.assertEqual(weighted_net_recovery_options(state,self.full),())
        self.assertEqual(weighted_net_recovery_options(state,'unknown'),())

    def test_cold_membership_rejects_lost_duplicated_or_prebirth_sources(self):
        state=body_view(self.state)
        for bank in ((),(*state.weighted_nets,state.weighted_nets[0]),tuple(reversed(state.weighted_nets))):
            malformed=copy(state);malformed.weighted_nets=bank
            with self.subTest(bank=bank),self.assertRaises((TypeError,ValueError)):
                validate_weighted_net_bank(malformed)
        malformed=copy(state);malformed.history=(*state.history,self.proof)
        with self.assertRaises((TypeError,ValueError)):validate_weighted_net_bank(malformed)
        malformed=copy(state);malformed.history=state.history[1:]
        with self.assertRaises((TypeError,ValueError)):validate_weighted_net_bank(malformed)

