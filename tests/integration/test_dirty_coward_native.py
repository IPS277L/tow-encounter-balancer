"""Dirty Coward repeated Stagger in composed Goblin Minions (GM1.1 VII156)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_melee_result_models import PcMinionStaggerDefeatProof,pc_melee_proof_event
from towr.domain.weapon_inventory_models import WeaponItemLocation


class DirtyCowardNativeTests(PcPreparedAssertions, TestCase):
    def test_composed_goblin_flees_and_drops_actual_weapon_without_wound(self):
        source=magic_battle('sword',players=2,rounds=1,pc_ws=6,pc_strength=1,npc_ws=1,npc_toughness=20)
        original=source.enemies[0]
        npc=replace(original.definition.generated_components,
            support=NpcSupportSource('gm:goblin-warrior',goblin=True,dirty_coward=True))
        actor=original.state.actor_id
        source=replace(source,enemies=(npc.participant(actor),))
        result=run_native(self,source,Constant(1))
        acknowledge,=tuple(event for step in result.steps
            if type(event:=pc_melee_proof_event(step.proof)) is PcMinionStaggerDefeatProof)
        enemy=result.state.enemy(actor)
        self.assertEqual(enemy.state.injury.defeat_cause,acknowledge.source)
        self.assertEqual(enemy.state.injury.wounds,0)
        self.assertFalse(enemy.state.wields_weapon)
        self.assertTrue(enemy.state.weapon_inventory.items)
        self.assertTrue(all(item.location is WeaponItemLocation.DROPPED for item in enemy.state.weapon_inventory.items))
        self.assert_same(source,factory=lambda _:Constant(1))
