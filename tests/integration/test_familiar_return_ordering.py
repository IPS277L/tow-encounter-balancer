"""A real movement can require Familiar Long return and terrain aftermath together."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_familiar_magic_native import add_familiar
from tests.integration.test_familiar_combatant_native import native_prefix
from tests.integration.test_casting_window_native import PrefixDice
from tests.support.pc_tactics_fixtures import automatic_source
from towr.domain.familiar_battle_source_models import FamiliarLocation,FamiliarLocationKind
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_familiar_lifecycle_models import expected_familiar_return
from towr.domain.pc_scene_feature_models import PcZoneFeatures
from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
from towr.domain.pc_melee_result_models import PcMeleeStep
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import FamiliarEffect as E
from towr.engine.pc_melee_runner import complete_pc_melee_step
from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
from towr.engine.pc_test_execution import PcCombatDecisions


def terrain_return_source():
    source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
    source=replace(source,facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG,
            zone_features=(PcZoneFeatures(1,True),)))
    source=add_familiar(source,'pc1',(E.ARMOURED,))
    owner=source.party[0]
    source=replace(source,party=(replace(owner,familiar=replace(owner.familiar,
        location=FamiliarLocation(FamiliarLocationKind.ZONE,zone_id=source.facts.zone_id+':zone:-2'))),))
    return source


class FamiliarReturnOrderingTests(TestCase):
    def test_return_preserves_real_pending_terrain_and_clock_before_athletics(self):
        source=terrain_return_source()
        rows=native_prefix(source,PrefixDice((1,)*100),predicate=lambda step:
            expected_familiar_return(step.state) is not None and expected_pc_terrain_traversal(step.state) is not None)
        moved=rows[-1].state
        terrain=expected_pc_terrain_traversal(moved)
        proof=resolve_pc_reaction_step(moved,PrefixDice(()),PcCombatDecisions())
        self.assertEqual(proof,expected_familiar_return(moved))
        step=complete_pc_melee_step(moved,proof)
        self.assertEqual(step.state.round_state,moved.round_state)
        self.assertEqual(step.state.pending,moved.pending)
        self.assertEqual(step.state.pending_wound,moved.pending_wound)
        self.assertEqual(step.state.battlefield,moved.battlefield)
        self.assertEqual(expected_pc_terrain_traversal(step.state),terrain)
        self.assertIsNone(expected_familiar_return(step.state))
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        with self.assertRaises((TypeError,ValueError)):complete_pc_melee_step(step.state,proof)
        athletics=resolve_pc_reaction_step(step.state,PrefixDice((1,)*10),PcCombatDecisions())
        completed=complete_pc_melee_step(step.state,athletics)
        self.assertIsNone(expected_pc_terrain_traversal(completed.state))
        self.assertEqual(completed.state.round_state,moved.round_state)
        spatial=completed.state.battlefield.spatial
        self.assertEqual(spatial.difficult_terrain_tested_entity_ids,('pc1',))
        self.assertEqual(replace(completed.state.battlefield,spatial=replace(spatial,
            difficult_terrain_tested_entity_ids=moved.battlefield.spatial.difficult_terrain_tested_entity_ids)),moved.battlefield)
        self.assertEqual(PcMeleeStep(deepcopy(completed.source),deepcopy(completed.proof)).state,completed.state)
