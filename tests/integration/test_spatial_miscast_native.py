"""Spatial Miscasts exercise real native clocks, bodies and replay."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_improvised_spell_models import PettyHazardTrigger
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_mount_models import CombatMount, pc_is_mounted
from towr.domain.pc_spatial_miscast_models import PcMiscastHazard, active_miscast_hazard_zones
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


class BattleDice:
    def __init__(self, total, *, casting=(9,9,9), destination=0, follow_up=10):
        self.values = iter((*casting, *total))
        self.destination = destination
        self.follow_up = follow_up

    def randint(self, lower, upper):
        if lower == 0:
            return self.destination
        return next(self.values, self.follow_up)


def scene(*, mount=None, hazard=None):
    source = magic_scenario(reason=3, willpower=10, enemies=1)
    wizard = replace(source.party[0], mount=mount)
    facts = replace(source.facts, can_leave_zone=True, unmounted=mount is None)
    return replace(source, party=(wizard,), facts=facts,
        battlefield=PcBattlefieldSpec(Range.CLOSE, Range.LONG, miscast_hazard=hazard))


def effects(battle, kind):
    return tuple(step for step in battle.steps if type(step.proof) is PcMagicEffectProof
        and step.proof.task.kind is kind)


class SpatialMiscastTests(PcPreparedAssertions, TestCase):
    def test_transport_uses_real_adjacent_zone_without_spending_movement(self):
        source = scene()
        battle = run_pc_melee_scenario(source, BattleDice((4,4,4,5), destination=1))
        step, = effects(battle, PcMagicTaskKind.MISCAST_TRANSPORT)
        origin = step.source.battlefield.spatial.placement_for('pc1').zone_id
        adjacent = step.source.battlefield.spatial.graph.adjacent_zone_ids(origin)
        self.assertEqual(step.state.battlefield.spatial.placement_for('pc1').zone_id, adjacent[1])
        self.assertEqual(step.state.battlefield.spatial.free_move_used_entity_ids,
            step.source.battlefield.spatial.free_move_used_entity_ids)
        self.assertIsNone(battle.unsupported)
        self.assert_same(source, factory=lambda seed: BattleDice((4,4,4,5), destination=1))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source, replace(step.proof, result=replace(step.proof.result,
                result=replace(step.proof.result.result, selected_index=999))))

    def test_transport_leaves_the_original_horse_in_its_zone(self):
        battle = run_pc_melee_scenario(scene(mount=CombatMount.HORSE), BattleDice((4,4,4,5)))
        step, = effects(battle, PcMagicTaskKind.MISCAST_TRANSPORT)
        self.assertTrue(pc_is_mounted(step.source, 'pc1'))
        self.assertFalse(pc_is_mounted(step.state, 'pc1'))
        origin = step.source.battlefield.spatial.placement_for('pc1').zone_id
        companion = step.state.companions[0]
        self.assertEqual(companion.snapshot, step.source.companions[0].snapshot)
        self.assertEqual(step.state.battlefield.spatial.placement_for(companion.snapshot.state.actor_id).zone_id,
            origin)

    def test_transport_to_midair_uses_the_actual_falling_owner(self):
        from towr.domain.pc_battlefield_models import PcAirspaceSpec, battlefield_is_midair
        from towr.domain.pc_falling_models import PcFallingProof

        source = scene(mount=CombatMount.HORSE)
        member = source.party[0]
        source = replace(source, party=(replace(member, pc=replace(member.pc, agility=4, athletics=4)),),
            battlefield=replace(source.battlefield, airspace=PcAirspaceSpec()))
        battle = run_pc_melee_scenario(source, BattleDice((4,4,4,5), destination=2, follow_up=1))
        moved, = effects(battle, PcMagicTaskKind.MISCAST_TRANSPORT)
        fell, = (step for step in battle.steps if type(step.proof) is PcFallingProof)
        self.assertTrue(battlefield_is_midair(moved.state.battlefield, 'pc1'))
        self.assertEqual(fell.proof.request.source_dismount, moved.proof.result)
        self.assertFalse(battlefield_is_midair(fell.state.battlefield, 'pc1'))

    def test_transport_rebinds_confirmed_portal_side_without_a_crossing(self):
        from towr.domain.faith_portal_scene_models import (
            FaithPortalScene, PortalActorSideFact, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation,
        )
        from towr.domain.faith_undead_prayer_models import PortalShapeKind, PortalSide, PortalThresholdShape
        from towr.domain.pc_spatial_miscast_models import portal_sides_after_transport

        battle = run_pc_melee_scenario(scene(mount=CombatMount.HORSE), BattleDice((4,4,4,5)))
        step, = effects(battle, PcMagicTaskKind.MISCAST_TRANSPORT)
        transport = step.proof.result
        origin = transport.result.relocation.origin_zone_id
        destination = transport.result.selected_destination_zone_id
        route = PortalRouteFact('route','gm:line',origin,destination,PortalRouteRelation.CROSSING,
            origin,PortalSide.FIRST,PortalSide.SECOND,1)
        prior = PortalActorSideFact('before','gm:line','boundary','pc1',origin,PortalSide.FIRST)
        shape = PortalThresholdShape('boundary','gm:line',PortalShapeKind.LINE,(origin,))
        portal = FaithPortalScene('gm:line', boundaries=(PortalBoundaryOffer(shape,(),(route,)),), initial_sides=(prior,))
        actual = {row.actor_id: (row.zone_id,row.side)
            for row in portal_sides_after_transport((prior,), transport, portal)}
        self.assertEqual(actual, {'pc1':(destination,PortalSide.SECOND), 'pc1:mount':(origin,PortalSide.FIRST)})

    def test_hostile_npc_transports_with_its_own_miscast_pool(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.turn_models import CombatSide

        source = scene()
        caster = source.party[0]
        original = mage(champion=True)
        talent, = original.talents
        npc = replace(original, reason=3, willpower=10,
            wizard=replace(original.wizard, wizard_level=1),
            talents=(replace(talent, acquisitions=talent.acquisitions[:1]),))
        source = replace(source, party=(replace(caster, wizard=None, talents=()),),
            enemies=(npc.participant('minion1'),), facts=replace(source.facts, no_ambush=False),
            battlefield=replace(source.battlefield, ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(source, BattleDice((4,4,4,5)))
        step, = effects(battle, PcMagicTaskKind.MISCAST_TRANSPORT)
        self.assertEqual(step.proof.task.target_id, 'minion1')
        self.assertIsNone(step.proof.glorious)
        self.assertNotEqual(step.state.battlefield.spatial.placement_for('minion1').zone_id,
            step.source.battlefield.spatial.placement_for('minion1').zone_id)

    def test_hazard_uses_rating_including_bonus_die_and_best_skill(self):
        hazard = PcMiscastHazard('gm:arcane-storm', (PettyHazardTrigger.APPEARANCE, PettyHazardTrigger.TURN_END),
            NpcDefeatDisposition.KNOCKED_OUT, (Condition.BLINDED,))
        source = scene(hazard=hazard)
        from towr.domain.test_models import InlineProfile
        enemy, = source.enemies
        dodge = replace(enemy.definition.protection[0], skill=Skill.ATHLETICS, test_profile=InlineProfile(1,2))
        source = replace(source, enemies=(replace(enemy, definition=replace(enemy.definition, protection=(dodge,))),))
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        battle = run_pc_melee_scenario(source, BattleDice((8,8,8,9), follow_up=1))
        spawned, = effects(battle, PcMagicTaskKind.MISCAST_HAZARD_ZONE)
        self.assertEqual(spawned.proof.result.rating, 4)
        exposures = effects(battle, PcMagicTaskKind.SPELL_HAZARD)
        self.assertEqual({row.proof.task.target_id for row in exposures}, {'pc1','minion1'})
        self.assertTrue(all(row.proof.task.spell_hazard.avoidance_skill in (Skill.ATHLETICS, Skill.ENDURANCE)
            for row in exposures))
        self.assertIs(next(row.proof.task.spell_hazard.avoidance_skill for row in exposures
            if row.proof.task.target_id == 'minion1'), Skill.ATHLETICS)
        self.assertTrue(effects(battle, PcMagicTaskKind.SPELL_HAZARD_WOUND))
        self.assertTrue(all(row.proof.task.value > 0 for row in effects(battle, PcMagicTaskKind.SPELL_HAZARD_WOUND)))
        self.assertIsNone(battle.unsupported)
        self.assertEqual(active_miscast_hazard_zones(battle.state), ())

    def test_hazard_turn_end_uses_actual_clock_without_repeating_the_event(self):
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.test_models import InlineProfile

        hazard = PcMiscastHazard('gm:arcane-storm', (PettyHazardTrigger.TURN_END,),
            NpcDefeatDisposition.KNOCKED_OUT)
        source = scene(hazard=hazard)
        enemy, = source.enemies
        dodge = replace(enemy.definition.protection[0], skill=Skill.ATHLETICS, test_profile=InlineProfile(4,10))
        source = replace(source, enemies=(replace(enemy, definition=replace(enemy.definition, protection=(dodge,))),))
        battle = run_pc_melee_scenario(source, BattleDice((8,8,8,9), follow_up=1))
        events = tuple(step.proof for step in battle.steps if type(step.proof) is PcPettyHazardExposure)
        self.assertTrue(events)
        self.assertEqual(len({event.id for event in events}), len(events))
        self.assertTrue(all(':turn-end:1:' in event.id for event in events))

    def test_hazard_entry_waits_for_the_actual_enemy_movement(self):
        from towr.domain.pc_magic_models import PcPettyHazardExposure
        from towr.domain.test_models import InlineProfile

        hazard = PcMiscastHazard('gm:arcane-storm', (PettyHazardTrigger.ENTRY,),
            NpcDefeatDisposition.KNOCKED_OUT)
        source = scene(hazard=hazard)
        enemy, = source.enemies
        dodge = replace(enemy.definition.protection[0], skill=Skill.ATHLETICS, test_profile=InlineProfile(4,10))
        source = replace(source, enemies=(replace(enemy, definition=replace(enemy.definition, protection=(dodge,))),),
            facts=replace(source.facts, all_opponents_close=False),
            battlefield=replace(source.battlefield, initial_range=Range.MEDIUM))
        battle = run_pc_melee_scenario(source, BattleDice((8,8,8,9), follow_up=1))
        zone, = effects(battle, PcMagicTaskKind.MISCAST_HAZARD_ZONE)
        entries = tuple(step for step in battle.steps if type(step.proof) is PcPettyHazardExposure)
        entered, = entries
        target = entered.proof.task.target_id
        self.assertEqual(target,'minion1')
        self.assertNotEqual(zone.state.battlefield.spatial.placement_for(target).zone_id,zone.proof.result.zone_id)
        self.assertEqual(entered.source.battlefield.spatial.placement_for(target).zone_id,zone.proof.result.zone_id)
        self.assertIn(':entry:',entered.proof.id)

    def test_dynamic_json_retains_confirmed_exposure_in_pc_json(self):
        command = command_for(PcSpellId.LIGHTNING_BLAST, count=1, initial_range='close', miscast_hazard=dict(
            gm_confirmation_id='gm:arcane-storm', triggers=['entry'], profile_defeat_disposition='knocked_out'))
        source = scenario_for(command)
        replay = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(replay.battlefield.miscast_hazard, command.request.battlefield.miscast_hazard)

    def test_spawned_process_repeats_a_real_spatial_miscast(self):
        from random import Random
        from towr.simulation.pc_melee_models import pc_melee_trial_seed
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        source = scene()
        for seed in range(10_000):
            rng = Random(pc_melee_trial_seed(seed,0))
            casting = [rng.randint(1,10) for _ in range(3)]
            if casting.count(9) == 2 and rng.randint(1,10) + rng.randint(1,10) + rng.randint(1,10) in (17,18):
                break
        else:
            self.fail('could not find a deterministic Transport sample')
        document = native_document(source)
        document['simulation']['master_seed'] = str(seed)
        replay = parse_pc_melee_simulation_request(json.dumps(document)).request
        battle = run_pc_melee_scenario(replay.scenario, Random(replay.seed_for(0)))
        self.assertTrue(effects(battle, PcMagicTaskKind.MISCAST_TRANSPORT))
        sequential = run_pc_melee_simulation(replay)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

    def test_transfiguration_records_full_die_and_uses_only_distinct_eligible_objects(self):
        from towr.domain.pc_miscast_object_models import PcMiscastSmallObject, transfigured_object_ids

        source = scene()
        objects = (PcMiscastSmallObject('coin', 0, 'beetle', 'gm:coin'),
            PcMiscastSmallObject('candle', 0, 'mouse', 'gm:candle'),
            PcMiscastSmallObject('key', 1, 'lizard', 'gm:key'))
        source = replace(source, battlefield=replace(source.battlefield, miscast_small_objects=objects))
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        battle = run_pc_melee_scenario(source, BattleDice((1,1,1,2), follow_up=10))
        phase, = effects(battle, PcMagicTaskKind.MISCAST_TRANSFIGURATION)
        self.assertEqual(phase.proof.result.roll.object_count_roll, 10)
        self.assertEqual(transfigured_object_ids(battle.state), {'coin','candle'})
        self.assertTrue(all(change.direction_zone_id for change in phase.proof.result.objects))
        self.assert_same(source, factory=lambda seed: BattleDice((1,1,1,2)))
