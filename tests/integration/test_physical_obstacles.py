"""Confirmed physical obstacle sources in native and generated battles (GM1.1 VII92)."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_generated_brutes import brute_request
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.domain.pc_scene_feature_models import PcPhysicalObstacle


class PhysicalObstacleTests(PcPreparedAssertions, TestCase):
    def test_confirmed_scene_round_trips_and_rejects_incomplete_sources(self):
        raw = brute_request()
        raw['scene']['range'] = 'medium'
        obstacle = dict(id='wall', first_zone=0, second_zone=1, size=2, gm_confirmation_id='gm:wall')
        raw['scene']['physical_obstacles'] = [obstacle]
        command = parse_dynamic_encounter_request(json.dumps(raw))
        expected = (PcPhysicalObstacle(**obstacle),)
        self.assertEqual(command.request.battlefield.physical_obstacles, expected)
        scenario = command.request.scenario((command.request.space.sample(Random(1)),), 'obstacle:source')
        self.assertEqual(scenario.battlefield.physical_obstacles, expected)
        native = native_document(scenario)
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(native)).request.scenario, scenario)
        for malformed in ([dict(obstacle, size=True)], [dict(obstacle, size=0)], [dict(obstacle, fly_over=1)],
                [dict(obstacle, second_zone=2)], [dict(obstacle, first_zone=1, second_zone=0)],
                [dict(obstacle, first_zone=4, second_zone=5)], [dict(obstacle, gm_confirmation_id='')],
                [dict(obstacle, unexpected=True)], [obstacle, dict(obstacle, size=3)],
                [{key: value for key, value in obstacle.items() if key != 'gm_confirmation_id'}]):
            dynamic = deepcopy(raw)
            dynamic['scene']['physical_obstacles'] = malformed
            bad_native = deepcopy(native)
            bad_native['scenario']['battlefield']['physical_obstacles'] = malformed
            with self.subTest(malformed=malformed):
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(dynamic))
                with self.assertRaises(PcMeleeInputError):
                    parse_pc_melee_simulation_request(json.dumps(bad_native))
        with self.assertRaises(TypeError):
            replace(scenario.battlefield, physical_obstacles=list(expected))

    def test_obstacle_blockers_is_ordered_bidirectional_and_uses_actual_origin(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_movement_block_models import pc_physical_path_blockers
        source = magic_battle('sword', distance='long')
        first = PcPhysicalObstacle('first', 0, 1, 1, 'gm:first')
        second = PcPhysicalObstacle('second', 1, 2, 2, 'gm:second')
        source = replace(source, battlefield=replace(source.battlefield, physical_obstacles=(second, first)))
        state = initial_pc_melee_state(source)
        actor = source.enemy_activation_order[0]
        prefix = source.facts.zone_id + ':zone:'
        self.assertEqual(pc_physical_path_blockers(state, 'pc', (prefix+'1', prefix+'2')), (first, second))
        self.assertEqual(pc_physical_path_blockers(state, actor, (prefix+'1', prefix+'0')), (second, first))
        field = with_actor_placement(state.battlefield, 'pc', prefix+'1')
        self.assertEqual(pc_physical_path_blockers(state, 'pc', (prefix+'2',), battlefield=field), (second,))
        self.assertEqual(pc_physical_path_blockers(state, 'pc', ()), ())
        with self.assertRaises(ValueError):
            pc_physical_path_blockers(state, 'pc', (prefix+'2',))

    def test_native_charge_on_both_sides_and_cold_rejection(self):
        from tests.support.magic_weapon_battles import magic_battle, run_native
        from tests.integration.test_monster_regeneration_native import regenerative
        from tests.integration.test_native_monstrosity import Constant
        from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.turn_models import CombatSide
        from towr.engine.pc_melee_runner import complete_pc_melee_step

        for ally in (False, True):
            with self.subTest(ally=ally):
                source = regenerative(magic_battle('sword', distance='medium'))
                original = source.enemies[0]
                actor = original.state.actor_id
                if ally:
                    opponent = magic_battle('sword', distance='medium').enemies[0]
                    monster = original.definition.generated_components.participant('monster:ally', side=CombatSide.PLAYERS_AND_ALLIES)
                    actor = monster.state.actor_id
                    from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
                    enemy_id = opponent.state.actor_id
                    source = replace(source, enemies=(opponent,), npc_allies=(monster,),
                        enemy_target_priority=('pc', actor), npc_defeat_decisions=(
                            MinionDefeatDecision(actor, enemy_id, NpcDefeatDisposition.KNOCKED_OUT, True),
                            MinionDefeatDecision(enemy_id, actor, NpcDefeatDisposition.KNOCKED_OUT, True)))
                wall = PcPhysicalObstacle('wall', 0, 1, 2, 'gm:wall')
                source = replace(source, battlefield=replace(source.battlefield, physical_obstacles=(wall,)))
                result = run_native(self, source, Constant(1))
                charge, = (step for step in result.steps if type(step.proof) is PcBattlefieldChargeProof)
                self.assertEqual(charge.proof.actor_id, actor)
                self.assertTrue(any(type(row) is PcAttackProof and row.request.actor_id == actor for row in result.state.history))
                self.assertEqual(result.state.source.battlefield.physical_obstacles, (wall,))
                blocked = replace(source, battlefield=replace(source.battlefield,
                    physical_obstacles=(replace(wall, size=3),)))
                stopped = run_native(self, blocked, Constant(1))
                self.assertFalse(any(type(row) in (PcAttackProof, PcBattlefieldChargeProof) for row in stopped.state.history))
                # A recorded move cannot be admitted with a different physical source.
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(replace(charge.source, source=blocked), charge.proof)
                self.assert_same(source, factory=lambda _: Constant(1))

    def test_multiple_obstacles_and_flight_permission_preserve_other_constraints(self):
        from tests.support.magic_weapon_battles import magic_battle
        from tests.integration.test_monster_regeneration_native import regenerative
        from towr.domain.monstrosity_models import MonstrosityReactionKind
        from towr.domain.pc_battlefield_models import PcAirspaceSpec, with_actor_placement
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_movement_block_models import pc_physical_path_blockers
        source = regenerative(magic_battle('sword', distance='medium'))
        old = source.enemies[0]
        npc = old.definition.generated_components
        actor = old.state.actor_id
        npc = replace(npc, monstrosity=replace(npc.monstrosity, reaction=MonstrosityReactionKind.FLIGHT))
        small = PcPhysicalObstacle('small', 0, 1, 1, 'gm:small', fly_over=True)
        high = PcPhysicalObstacle('high', 0, 1, 3, 'gm:high')
        for fly_over in (False, True):
            tall = replace(high, fly_over=fly_over)
            scene = replace(source.battlefield, airspace=PcAirspaceSpec(), physical_obstacles=(small, tall))
            state = initial_pc_melee_state(replace(source, enemies=(npc.participant(actor),), battlefield=scene))
            prefix = source.facts.zone_id
            ground0, air0, air1 = (prefix+suffix for suffix in (':zone:0', ':air:0', ':air:1'))
            self.assertEqual(pc_physical_path_blockers(state, actor, (ground0,)), (tall,))
            self.assertFalse(battlefield_path_available(state, actor, (ground0,)))
            self.assertTrue(battlefield_path_available(state, actor, (air1,)))
            self.assertEqual(battlefield_path_available(state, actor, (air1, air0, ground0)), fly_over)
            self.assertFalse(battlefield_path_available(state, 'pc', (air0,)))
            airborne = with_actor_placement(state.battlefield, actor, air1)
            self.assertEqual(battlefield_path_available(state, actor, (air0,), battlefield=airborne), fly_over)

    def test_give_ground_uses_size_and_preserves_terrain_restrictions(self):
        from tests.support.magic_weapon_battles import magic_battle
        from tests.integration.test_monster_regeneration_native import regenerative
        from towr.domain.pc_give_ground_models import pc_give_ground_context, give_ground_request
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.resolution_models import GiveGroundRequest
        from towr.rules.spatial_resolution import resolve_give_ground
        source = regenerative(magic_battle('sword'))
        actor = source.enemy_activation_order[0]
        walls = (PcPhysicalObstacle('left', -1, 0, 3, 'gm:left'), PcPhysicalObstacle('right', 0, 1, 2, 'gm:right'))
        source = replace(source, battlefield=replace(source.battlefield, physical_obstacles=walls))
        state = initial_pc_melee_state(source)
        context = pc_give_ground_context(state, actor, 'pc')
        self.assertTrue(context.can_leave)
        self.assertEqual(context.destination_zone_id, source.facts.zone_id+':zone:1')
        self.assertFalse(pc_give_ground_context(state, 'pc', actor).can_leave)
        request = give_ground_request(state, GiveGroundRequest('test:retreat'), actor, 'pc', context.destination_zone_id)
        self.assertFalse(request.crosses_obstacle)
        result = resolve_give_ground(request)
        self.assertEqual(result.state.placement_for(actor).zone_id, context.destination_zone_id)
        blocked = give_ground_request(state, GiveGroundRequest('test:blocked'), 'pc', actor, context.destination_zone_id)
        self.assertTrue(blocked.crosses_obstacle)
        with self.assertRaises(ValueError):
            resolve_give_ground(blocked)
        terrain = replace(source.battlefield, zone_features=(PcZoneFeatures(1,difficult_terrain=True),))
        self.assertFalse(pc_give_ground_context(initial_pc_melee_state(replace(source,battlefield=terrain)), actor, 'pc').can_leave)

    def test_arriving_daemon_can_cross_confirmed_obstacle_on_its_real_turn(self):
        from tests.integration.test_daemon_rift_native import daemon_scene, creature, DAEMON_ROLL, BattleDice, effects, DAEMON
        from tests.support.magic_weapon_battles import run_native
        from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind
        from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
        from towr.domain.resolution_models import TargetInjuryPolicy
        npc = creature(injury_policy=TargetInjuryPolicy.MONSTROSITY, wound_limit=2,
            monstrosity=MonstrositySource(2, MonstrosityReactionKind.REGENERATION, 'gm:daemon'))
        source = daemon_scene(npc=npc)
        declaration, = source.battlefield.daemon_rifts
        declaration = replace(declaration, zone=1, close_actor_ids=())
        wall = PcPhysicalObstacle('wall', 0, 1, 2, 'gm:wall')
        source = replace(source, battlefield=replace(source.battlefield,
            daemon_rifts=(declaration,), physical_obstacles=(wall,)))
        result = run_native(self, source, BattleDice(DAEMON_ROLL))
        arrival, = effects(result, DAEMON)
        actor = arrival.proof.result.actor_id
        charge, = (step.proof for step in result.steps if type(step.proof) is PcBattlefieldChargeProof
            and step.proof.actor_id == actor)
        self.assertEqual(charge.previous.spatial.placement_for(actor).zone_id, source.facts.zone_id+':zone:1')
        self.assertEqual(charge.state.spatial.placement_for(actor).zone_id, source.facts.zone_id+':zone:0')
        self.assert_same(source, factory=lambda _: BattleDice(DAEMON_ROLL))

    def test_dynamic_search_keeps_obstacle_and_both_profile_sources_in_replay(self):
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        raw = brute_request()
        raw['scene'].update(range='medium', physical_obstacles=[
            dict(id='wall', first_zone=0, second_zone=1, size=2, gm_confirmation_id='gm:wall', fly_over=True)])
        raw['search_space'].update(injury_policy=['monstrosity'], allowed_monstrosity_sources=[dict(
            size=2, reaction='undead_monstrosity', gm_confirmation_id='gm:monster')])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        npc = command.request.sample_npc(Random(1))
        raw['npc_allies'] = [dict(actor_id='ally', npc=generated_components_document(npc))]
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.battlefield.physical_obstacles, command.request.battlefield.physical_obstacles)
        self.assertEqual(replay.scenario.npc_allies[0].definition.monstrosity, npc.monstrosity)
        self.assertEqual(run_pc_melee_simulation(replay), run_pc_melee_simulation_parallel(replay, workers=2, batch_size=1))

    def test_move_and_run_extension_cannot_bypass_second_edge(self):
        from tests.unit.test_acrobatic_native_paths import view, reserve, zone
        from towr.domain.pc_battlefield_manoeuvre_models import build_pc_battlefield_run, build_pc_battlefield_run_extension
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        from towr.domain.turn_models import ManoeuvreKind
        from towr.rules.run_action_execution import execute_run_action
        wall = PcPhysicalObstacle('wall', 1, 2, 1, 'gm:wall')
        state = view(actor='pc1', airspace=False, blocking=False)
        state.source = replace(state.source, battlefield=replace(state.source.battlefield, physical_obstacles=(wall,)))
        reserve(state, 'pc1', ManoeuvreKind.RUN)
        self.assertTrue(battlefield_path_available(state, 'pc1', (zone(state, 1),)))
        self.assertFalse(battlefield_path_available(state, 'pc1', (zone(state, 1), zone(state, 2))))
        request = build_pc_battlefield_run(state, 'minion1')
        base = execute_run_action(request)
        self.assertEqual(base.destination_zone_id, zone(state, 1))
        self.assertIsNone(build_pc_battlefield_run_extension(state, base, 'minion1'))

    def test_miracle_arrival_has_own_confirmed_size(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.monstrosity_models import MonstrosityReactionKind, MonstrositySource
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state, PcMeleeStep
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        from towr.domain.resolution_models import TargetInjuryPolicy
        source = reinforcement_source()
        context = source.battlefield.faith_context
        offer, = context.miracle_offers
        spec = offer.reinforcements[1]
        npc = replace(spec.npc, injury_policy=TargetInjuryPolicy.MONSTROSITY, wound_limit=2,
            monstrosity=MonstrositySource(2, MonstrosityReactionKind.REGENERATION, 'gm:miracle'))
        offer = replace(offer, reinforcements=(offer.reinforcements[0], replace(spec, npc=npc)))
        wall = PcPhysicalObstacle('wall', 0, 1, 2, 'gm:wall')
        scene = replace(source.battlefield, faith_context=replace(context, miracle_offers=(offer,)),
            physical_obstacles=(wall,))
        before = prepare_pc_melee_state(replace(source, battlefield=scene))
        after = PcMeleeStep(before, build_pc_miracle(before, 'pc', offer.id)).state
        actor = after.reinforcements[1].source.actor_id
        wolf = after.reinforcements[0].source.actor_id
        self.assertTrue(battlefield_path_available(after, actor, (source.facts.zone_id+':zone:1',)))
        self.assertFalse(battlefield_path_available(after, wolf, (source.facts.zone_id+':zone:1',)))

    def test_native_flight_reaction_crosses_equal_obstacle_or_takes_wound(self):
        from tests.integration.test_native_monstrosity import monster_battle, Constant
        from tests.support.magic_weapon_battles import run_native
        from towr.domain.monstrosity_models import MonstrosityReactionKind
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        source = monster_battle(rounds=1, choose_reaction=True, kind=MonstrosityReactionKind.FLIGHT)
        source = replace(source, party=(replace(source.party[0], policy=PcMeleePolicy.AUTOMATIC_COMBAT),),
            battlefield=PcBattlefieldSpec(R.CLOSE, R.LONG), facts=replace(source.facts, can_leave_zone=True))
        left = PcPhysicalObstacle('left', -1, 0, 3, 'gm:left')
        right = PcPhysicalObstacle('right', 0, 1, 2, 'gm:right')
        source = replace(source, battlefield=replace(source.battlefield, physical_obstacles=(left, right)))
        result = run_native(self, source, Constant(1))
        retreat, = (step.proof for step in result.steps if type(step.proof) is PcPortalGiveGroundProof
            and step.proof.request.pending.reaction is not None)
        self.assertEqual(retreat.give_ground_result.destination_zone_id, source.facts.zone_id+':zone:1')
        blocked = replace(source, battlefield=replace(source.battlefield, physical_obstacles=(left, replace(right, size=3))))
        result = run_native(self, blocked, Constant(1))
        self.assertFalse(any(type(step.proof) is PcPortalGiveGroundProof for step in result.steps))
        self.assertEqual(result.state.enemy('minion1').state.injury.wounds, 1)

    def test_water_route_cannot_launder_blocked_physical_move(self):
        from tests.integration.test_pc_water_movement import swimming_source, started, swim
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        source = swimming_source()
        wall = PcPhysicalObstacle('wall', 0, 1, 1, 'gm:wall')
        state = started(replace(source, battlefield=replace(source.battlefield, physical_obstacles=(wall,))))
        self.assertFalse(battlefield_path_available(state, 'pc1', (source.facts.zone_id+':zone:1',)))
        with self.assertRaisesRegex(ValueError, 'non-Portal path/body restriction'):
            swim(state, 1)

    def test_native_free_move_crosses_small_obstacle_and_stops_before_larger_one(self):
        from tests.support.magic_weapon_battles import magic_battle, run_native
        from tests.integration.test_monster_regeneration_native import regenerative
        from tests.integration.test_native_monstrosity import Constant
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from towr.domain.pc_melee_result_models import PcAttackProof
        source = regenerative(magic_battle('sword', distance='long'))
        actor = source.enemy_activation_order[0]
        walls = (PcPhysicalObstacle('large', 0, 1, 3, 'gm:large'),
            PcPhysicalObstacle('small', 1, 2, 1, 'gm:small'))
        source = replace(source, battlefield=replace(source.battlefield, physical_obstacles=walls))
        result = run_native(self, source, Constant(1))
        move, = (step.proof for step in result.steps if type(step.proof) is PcBattlefieldMoveProof)
        self.assertEqual(move.actor_id, actor)
        self.assertEqual(move.movement_request.traversed_zone_ids, (source.facts.zone_id+':zone:1',))
        self.assertFalse(any(type(row) is PcAttackProof for row in result.state.history))
