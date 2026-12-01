"""Paid Tanglefoot causes the actual shared movement/terrain continuation."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_world_prayers import initial
from tests.integration.test_pc_morr_combat import commit,finish_turn,Constant
from tests.integration.test_pc_initial_morr_prayer import source
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_battlefield_movement_models import expected_pc_action_positioning
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,pc_melee_action_id,PcFateDecline
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
from towr.domain.pc_prayer_terrain_models import pc_prayer_terrain_difficult
from towr.domain.pc_terrain_models import expected_pc_terrain_traversal,PcTerrainTraversalProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn
from towr.rules.difficult_terrain_resolution import resolve_difficult_terrain_traversal


def begin(state,actor):
    return commit(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,actor)+':start',state.round_state,actor)))


class PcPrayerTerrainTests(TestCase):
    def test_paid_zone_really_requires_npc_athletics_after_approaching(self):
        template,actor=initial(PrayerId.TANGLEFOOT)
        # Actual heavy armour with Strength 2 makes Charge unavailable through
        # Burdened. The NPC still gets its ordinary incidental movement.
        from towr.domain.armour_models import ArmourLoadout,BodyArmour
        creature=replace(template.source.enemies[0].definition.generated_components,strength=2,
            armour=ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY))
        scene=replace(template.source,facts=replace(template.source.facts,all_opponents_close=False),
            enemies=(creature.participant('minion1'),),
            battlefield=replace(template.source.battlefield,initial_range=RangedWeaponRange.SHORT))
        before=prepare_pc_melee_state(scene)
        zone=before.battlefield.spatial.placement_for('minion1').zone_id
        vegetation=VegetatedPrayerZone('gm:vegetation',zone,True)
        context=scene.battlefield.faith_context
        scene=replace(scene,battlefield=replace(scene.battlefield,
            faith_context=replace(context,world=replace(context.world,vegetation=(vegetation,)))))
        before=prepare_pc_melee_state(scene)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.TANGLEFOOT,(zone,)))
        paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        proof=PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid,vegetation))
        active=PcMeleeStep(before,proof).state
        self.assertTrue(pc_prayer_terrain_difficult(active,'minion1',zone))
        self.assertFalse(pc_prayer_terrain_difficult(active,actor,zone))
        enemy=begin(finish_turn(active),'minion1')
        movement=expected_pc_action_positioning(enemy)
        self.assertIsNotNone(movement)
        moved=commit(enemy,movement)
        required=expected_pc_terrain_traversal(moved)
        self.assertIsNotNone(required)
        from tests.integration.test_pc_faith_journal import judgement
        from towr.domain.faith_observance_models import FaithObservanceKind
        with self.assertRaisesRegex(ValueError,'Difficult Terrain crossing'):
            PcMeleeStep(moved,judgement(moved,FaithObservanceKind.BREACH))
        result=resolve_difficult_terrain_traversal(required.traversal,Constant(10))
        completed=commit(moved,PcTerrainTraversalProof(required,result))
        self.assertTrue(completed.enemy('minion1').state.injury.conditions.has(Condition.PRONE))
        self.assertEqual(completed.round_state,moved.round_state)
        self.assertEqual(completed.participant(actor).fate,moved.participant(actor).fate)
        self.assertEqual(completed.battlefield.spatial.free_move_used_entity_ids,moved.battlefield.spatial.free_move_used_entity_ids)
        self.assertIsNone(expected_pc_terrain_traversal(completed))

    def test_self_morr_contact_retains_real_terrain_consequences_without_a_second_action(self):
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move,execute_pc_faith_free_move
        scene=source()
        scene=replace(scene,battlefield=replace(scene.battlefield,zone_features=(PcZoneFeatures(-1,True),)))
        before=prepare_pc_melee_state(scene)
        protection=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(before,'pc','pc'))
        active=PcMeleeStep(before,protection).state
        origin=active.battlefield.spatial.placement_for('pc').zone_id
        destination=active.battlefield.spatial.graph.adjacent_zone_ids(origin)[0]
        movement=execute_pc_faith_free_move(build_pc_faith_free_move(active,'pc',(destination,)))
        moved=PcMeleeStep(active,movement).state
        required=expected_pc_terrain_traversal(moved)
        self.assertIsNotNone(required)
        result=resolve_difficult_terrain_traversal(required.traversal,Constant(10))
        decline=PcFateDecline('pc',required.athletics_test.id,'test',moved.source.participant('pc').fate_policy)
        completed=commit(moved,PcTerrainTraversalProof(required,result,decline))
        self.assertTrue(completed.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertEqual(completed.morr_protections[0].state,completed.participant('pc').injury)
        self.assertTrue(completed.morr_protections[0].current_contact.active)
        self.assertEqual(completed.round_state,moved.round_state)
        self.assertEqual(completed.participant('pc').fate,moved.participant('pc').fate)
