"""Finite source capacity never changes actual action observations."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_fight_as_one_native import source
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.talent_catalog import TalentId
from towr.simulation.pc_mounted_action_statistics import (
    mounted_extra_action_capacity,mounted_action_budget,reinforcement_action_capacity,companion_attack_capacity,
)
from towr.simulation.pc_companion_statistics import PcCompanionCount
from towr.simulation.pc_npc_ally_statistics import PcNpcAllyCount,validate_npc_ally_counts


class MountedActionCapacityTests(TestCase):
    def test_only_actual_mount_and_talent_sources_extend_the_bound(self):
        rider=source().party[0]
        self.assertEqual(mounted_extra_action_capacity(replace(rider,mount=None)),0)
        self.assertEqual(mounted_extra_action_capacity(rider),1)
        stag=replace(rider,mount=CombatMount.GREAT_STAG,rider_kind=RiderKind.HUMAN)
        self.assertEqual(mounted_extra_action_capacity(stag),2)
        self.assertEqual(mounted_extra_action_capacity(replace(stag,talents=())),1)
        self.assertEqual(mounted_extra_action_capacity(replace(rider,talents=())),0)

    def test_source_pc_and_hostile_capacity_do_not_double_count_measured_allied_actions(self):
        for role,expected in (('pc',2),('enemy',2),('ally',0)):
            with self.subTest(role=role):
                self.assertEqual(mounted_action_budget(source(role=role,mount=CombatMount.GREAT_STAG),1,None),expected)

    def test_allied_third_action_requires_its_actual_great_stag_and_fight_source(self):
        row=PcNpcAllyCount('ally',3,3,0,0,0)
        validate_npc_ally_counts((row,),source(role='ally',mount=CombatMount.GREAT_STAG),
            trials=1,started_rounds=1,actions=3)
        with self.assertRaises(ValueError):
            validate_npc_ally_counts((row,),source(role='ally'),trials=1,started_rounds=1,actions=3)

    def test_no_offers_or_spent_miracles_cannot_create_reinforcement_capacity(self):
        self.assertEqual(reinforcement_action_capacity(source()),0)
        description=reinforcement_source()
        self.assertEqual(reinforcement_action_capacity(description),2)
        priest=description.party[0]
        spent=replace(description,party=(replace(priest,faith=replace(priest.faith,miracles_spent=1)),))
        self.assertEqual(reinforcement_action_capacity(spent),0)

    def test_alternative_offers_do_not_multiply_one_paid_use_or_start_arrivals_in_round_one(self):
        description=reinforcement_source();context=description.battlefield.faith_context
        offer=context.miracle_offers[0]
        stag=replace(npc(),talents=(paid_talent(TalentId.FIGHT_AS_ONE),),
            mount=CombatMount.GREAT_STAG,rider_kind=RiderKind.HUMAN)
        spec=replace(offer.reinforcements[1],npc=stag)
        offer=replace(offer,reinforcements=(offer.reinforcements[0],spec))
        alternative=replace(offer,id='gm:alternative',reinforcements=tuple(
            replace(row,id='alternative:'+row.id) for row in offer.reinforcements))
        context=replace(context,miracle_offers=(offer,alternative))
        description=replace(description,battlefield=replace(description.battlefield,faith_context=context))
        self.assertEqual(reinforcement_action_capacity(description),4)
        self.assertEqual(mounted_action_budget(description,1,None),0)
        self.assertEqual(mounted_action_budget(description,3,None),8)
        self.assertEqual(mounted_action_budget(description,2,None,trials=2),0)

    def test_companion_attack_capacity_requires_the_declared_command_and_counts_passive_actions_once(self):
        from tests.integration.test_retained_great_stag_attack import description
        scene,offer=description()
        self.assertEqual(companion_attack_capacity(scene,'pc:mount'),2)
        self.assertEqual(companion_attack_capacity(scene,'minion1:mount'),0)
        rows=(PcCompanionCount('pc:mount','pc',eligible_turns=1,started_turns=1),
            PcCompanionCount('minion1:mount','minion1'))
        self.assertEqual(mounted_action_budget(scene,2,rows),4)
        recovered=(replace(rows[0],recover_actions=1),rows[1])
        self.assertEqual(mounted_action_budget(scene,2,recovered),3)
        context=scene.battlefield.faith_context
        from towr.domain.pc_platter_models import PlatterArrivalKind, PlatterArrivalSource
        selector = replace(offer, beast_id=None,
            beast_arrival_source=PlatterArrivalSource(PlatterArrivalKind.MOUNT_COMPANION,'pc'))
        selected = replace(scene,battlefield=replace(scene.battlefield,faith_context=replace(context,
            world=replace(context.world,beast_orders=(selector,)))))
        self.assertEqual(companion_attack_capacity(selected,'pc:mount'),2)
        with self.assertRaisesRegex(ValueError,'alias'):
            replace(context.world,beast_orders=(offer,selector))
        narrative=replace(context.world,beast_orders=(replace(offer,combat_goal=None),))
        scene=replace(scene,battlefield=replace(scene.battlefield,faith_context=replace(context,world=narrative)))
        self.assertEqual(companion_attack_capacity(scene,'pc:mount'),0)

