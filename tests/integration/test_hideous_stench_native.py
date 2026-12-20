"""Hideous Stench uses actual Give Ground and source-bound Test modifiers."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_pc_bilocation_combat import scenario, steps
from tests.integration.test_spatial_miscast_native import scene
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof, PcMiscastRollProof, magic_test_modifiers
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
from towr.domain.pc_scene_feature_models import PcZoneFeatures
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.test_models import Skill, TestQuality
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def retreats(result):
    return tuple(step for step in steps(result,PcPortalGiveGroundProof)
        if type(producer := step.proof.request.pending.producer) is PcMagicEffectProof
        and producer.task.kind is PcMagicTaskKind.STENCH_RESPONSE)


def penalties(state):
    return tuple(row for row in state.magic_modifiers if row.kind is PcMagicTaskKind.NEXT_TEST_PENALTY)


class HideousStenchNativeTests(PcPreparedAssertions, TestCase):
    def test_roll_time_origin_survives_the_casters_actual_retreat(self):
        source = scene()
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        values = (9,9,9,3,3,3,4)
        result = run_pc_melee_scenario(restored,PrefixDice(values))
        roll, = steps(result,PcMiscastRollProof)
        self.assertEqual(roll.proof.result.total,13)
        caster, npc = retreats(result)
        self.assertEqual((caster.proof.actor_id,npc.proof.actor_id),('pc1','minion1'))
        origin = roll.source.battlefield.spatial.placement_for('pc1').zone_id
        self.assertEqual(npc.proof.request.ground.away_from_zone_id,origin)
        self.assertNotEqual(npc.source.battlefield.spatial.placement_for('pc1').zone_id,origin)
        self.assertNotEqual(npc.proof.give_ground_result.destination_zone_id,origin)
        for step in (caster,npc):
            self.assertEqual(step.source.round_state,step.state.round_state)
            self.assertEqual(step.source.battlefield.spatial.free_move_used_entity_ids,
                step.state.battlefield.spatial.free_move_used_entity_ids)
            self.assertFalse(penalties(step.state))
        for skill in (Skill.CHARM,Skill.LEADERSHIP):
            _, qualities = magic_test_modifiers(result.state,'pc1',skill)
            self.assertEqual(tuple(row.quality for row in qualities),(TestQuality.GRIM,))
        self.assertFalse(magic_test_modifiers(result.state,'pc1',Skill.WILLPOWER)[1])
        self.assert_same(restored,factory=lambda _: PrefixDice(values))

    def test_impossible_terrain_uses_only_the_next_test_penalty(self):
        source = scene()
        source = replace(source,battlefield=replace(source.battlefield,
            zone_features=tuple(PcZoneFeatures(index,difficult_terrain=True) for index in (-1,1))))
        result = run_pc_melee_scenario(source,PrefixDice((9,9,9,3,3,4,4)))
        self.assertFalse(retreats(result))
        responses = tuple(step for step in steps(result,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.STENCH_RESPONSE)
        self.assertEqual(tuple(row.target_id for row in penalties(responses[-1].state)),('pc1','minion1'))
        self.assertFalse(penalties(result.state))

    def test_failed_swimming_submits_penalty_after_the_attempt(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.water_scene_models import WaterPassageFact, WaterScene, WaterSwimmingTest, WaterZoneFact

        source = scene()
        member, = source.party
        member = replace(member,pc=replace(member.pc,agility=3,athletics=4))
        origin, destination = 'arena:zone:0', 'arena:zone:-1'
        enemy = replace(mage(),wizard=None,talents=()).participant('minion1')
        for failure_zone in (origin,destination):
            with self.subTest(failure_zone=failure_zone):
                river = WaterScene((WaterZoneFact('river','gm:river',destination,True),),(
                    WaterPassageFact('enter','gm:enter',origin,destination,destination,True,
                        WaterSwimmingTest(2,failure_zone)),))
                current = replace(source,party=(member,),enemies=(enemy,),
                    battlefield=replace(source.battlefield,water=river,
                        zone_features=(PcZoneFeatures(1,difficult_terrain=True),)))
                result = run_pc_melee_scenario(current,PrefixDice((9,9,9,3,3,3,4)))
                failed = next(step for step in retreats(result) if step.proof.actor_id == 'pc1')
                self.assertTrue(failed.proof.segment.blocked)
                swim, = failed.proof.segment.water_tests
                self.assertFalse(swim.passed)
                self.assertFalse(penalties(failed.source))
                self.assertIsNone(failed.proof.give_ground_result)
                self.assertEqual(failed.state.battlefield.spatial.placement_for('pc1').zone_id,failure_zone)
                self.assertNotIn('pc1',failed.state.battlefield.spatial.gave_ground_entity_ids)
                self.assertEqual(tuple(row.target_id for row in penalties(failed.state)),('pc1',))

    def test_overlapping_bilocation_sources_keep_both_origins_and_once_per_body(self):
        source = scenario(Range.CLOSE,reason=7)
        fact, = source.battlefield.bilocations
        source = replace(source,battlefield=replace(source.battlefield,
            bilocations=(replace(fact,second_zone_id='arena:zone:0'),)))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*5+(9,9,4,4,6)))
        roll, = steps(result,PcMiscastRollProof)
        self.assertEqual(roll.proof.result.total,14)
        responses = tuple(step.proof.task for step in steps(result,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.STENCH_RESPONSE)
        self.assertEqual(len(responses),6)
        self.assertEqual({row.stench_origin_zone_id for row in responses},{'arena:zone:0'})
        moves = retreats(result)
        self.assertEqual(len(moves),3)
        self.assertEqual(sum(step.proof.actor_id == 'minion1' for step in moves),1)
        end = next(step for step in steps(result,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.FELLOWSHIP_GRIM)
        self.assertEqual(tuple(row.target_id for row in penalties(end.state)).count('minion1'),1)
        self.assertEqual(len(magic_test_modifiers(end.state,'pc1',Skill.CHARM)[1]),1)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(end.state,end.proof)

    def test_hostile_caster_and_pc_use_the_same_route_owner(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.turn_models import CombatSide

        source = scene()
        member, = source.party
        original = mage(champion=True)
        talent, = original.talents
        npc = replace(original,reason=3,willpower=10,
            wizard=replace(original.wizard,wizard_level=1,memorised_spells=(PcSpellId.FIRE_BREATH,)),
            talents=(replace(talent,acquisitions=talent.acquisitions[:1]),))
        source = replace(source,party=(replace(member,wizard=None,talents=()),),
            enemies=(npc.participant('minion1'),),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        result = run_pc_melee_scenario(source,PrefixDice((9,9,9,3,3,3,4)))
        roll, = steps(result,PcMiscastRollProof)
        self.assertEqual((roll.proof.result.total,roll.proof.actor_id),(13,'minion1'))
        self.assertEqual({step.proof.actor_id for step in retreats(result)},{'pc1','minion1'})
        self.assertFalse(penalties(result.state))
        _, qualities = magic_test_modifiers(result.state,'minion1',Skill.CHARM)
        self.assertEqual(tuple(row.quality for row in qualities),(TestQuality.GRIM,))

    def test_seeded_sequential_and_process_replay_include_actual_retreats(self):
        from random import Random
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        document = native_document(scene())
        document['simulation'].update(master_seed='16084',trials=2)
        request = parse_pc_melee_simulation_request(json.dumps(document)).request
        replay = run_pc_melee_scenario(request.scenario,Random(request.seed_for(0)))
        self.assertEqual(len(retreats(replay)),2)
        sequential = run_pc_melee_simulation(request)
        parallel = run_pc_melee_simulation_parallel(request,workers=2,batch_size=1)
        self.assertEqual(parallel,sequential)
