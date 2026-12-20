"""Daemon Rift manifesting, taking legal turns and leaving the actual battle."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage, scene as npc_scene
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters._faith_reinforcement_json import _npc_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.miscast_effect_models import MiscastDaemonInitialCourse as Course, MiscastDaemonReturnTrigger as Return
from towr.domain.pc_daemon_rift_models import PcDaemonDeparture, PcDaemonRift
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeOutcome
from towr.domain.turn_models import CombatSide, CombatTurnStartResult
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


DAEMON = PcMagicTaskKind.MISCAST_DAEMON
DAEMON_ROLL = (9, 9, 9, 10)


def creature(**changes):
    return replace(mage(), wizard=None, talents=(), **changes)


def daemon_scene(course=Course.ACT_IMMEDIATELY, *, rounds=1, npc=None):
    source = scene()
    declaration = PcDaemonRift('pc1', 'gm:daemon', npc or creature(), 0, course,
        NpcDefeatDisposition.KNOCKED_OUT, NpcDefeatDisposition.KILLED, ('pc1',))
    return replace(source, max_rounds=rounds, battlefield=replace(source.battlefield, daemon_rifts=(declaration,)))


class DaemonRiftTests(PcPreparedAssertions, TestCase):
    def test_arrives_hostile_and_takes_the_first_legal_opposition_turn(self):
        source = daemon_scene()
        battle = run_pc_melee_scenario(source, BattleDice(DAEMON_ROLL))
        step, = effects(battle, DAEMON)
        daemon = step.proof.result.actor_id
        self.assertEqual(step.state.round_state.active_turn, step.source.round_state.active_turn)
        self.assertEqual(step.state.enemy(daemon).state.side, CombatSide.OPPOSITION)
        turns = [row.turn.actor_id for row in battle.state.history if type(row) is CombatTurnStartResult]
        self.assertEqual(turns, ['pc1', daemon, 'minion1'])
        attack, = (row for row in battle.state.history if type(row) is PcAttackProof and row.request.actor_id == daemon)
        self.assertEqual(attack.request.target_id, 'pc1')
        self.assertIsNone(attack.glorious)
        self.assertEqual(attack.fate_decline.actor_id, 'pc1')
        self.assertIsNone(battle.unsupported)
        self.assert_same(source, factory=lambda seed: BattleDice(DAEMON_ROLL))

    def test_fleeing_removes_physical_body_and_never_grants_a_turn(self):
        battle = run_pc_melee_scenario(daemon_scene(Course.FLEE_AND_PLOT), BattleDice(DAEMON_ROLL))
        step, = effects(battle, DAEMON)
        arrival = step.proof.result
        departure, = (row for row in battle.steps if type(row.proof) is PcDaemonDeparture)
        self.assertIs(departure.proof.cause, Course.FLEE_AND_PLOT)
        self.assertEqual(departure.proof.actor_id, arrival.actor_id)
        self.assertTrue(battle.state.reinforcements[0].departed)
        self.assertNotIn(arrival.initial_placement, battle.state.battlefield.spatial.placements)
        self.assertFalse(any(row.entity_id == arrival.actor_id for row in battle.state.round_state.participants))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(departure.source, replace(departure.proof, cause=Return.CASTER_DESTROYED))

    def test_destroyed_daemon_leaves_no_body_and_no_longer_blocks_victory(self):
        battle = run_pc_melee_scenario(daemon_scene(rounds=2, npc=creature(toughness=1)), BattleDice(DAEMON_ROLL))
        departure, = (row for row in battle.steps if type(row.proof) is PcDaemonDeparture)
        self.assertIs(departure.proof.cause, Return.DAEMON_DESTROYED)
        self.assertTrue(departure.source.enemy(departure.proof.actor_id).state.injury.defeated)
        self.assertTrue(departure.state.reinforcements[0].departed)
        self.assertNotIn(departure.proof.actor_id, {row.entity_id for row in battle.state.battlefield.spatial.placements})
        self.assertIs(battle.outcome, PcMeleeOutcome.OBJECTIVE_ACHIEVED)

    def test_knocked_out_daemon_does_not_count_as_destroyed(self):
        source = daemon_scene(rounds=2, npc=creature(toughness=1))
        declaration, = source.battlefield.daemon_rifts
        battlefield = replace(source.battlefield, daemon_rifts=(replace(declaration,
            manifestation_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT),))
        battle = run_pc_melee_scenario(replace(source, battlefield=battlefield), BattleDice(DAEMON_ROLL))
        self.assertFalse(any(type(row) is PcDaemonDeparture for row in battle.state.history))
        body, = battle.state.reinforcements
        self.assertTrue(body.snapshot.state.injury.defeated)
        self.assertFalse(body.departed)

    def test_enemy_caster_summons_a_player_ally_which_returns_on_casters_death(self):
        source = npc_scene()
        original = source.enemies[0].definition.generated_components
        talent, = original.talents
        wizard = replace(original, willpower=10, toughness=1,
            wizard=replace(original.wizard, wizard_level=1, memorised_spells=(PcSpellId.LIGHTNING_BLAST,)),
            talents=(replace(talent, acquisitions=talent.acquisitions[:1]),))
        declaration = PcDaemonRift('minion1', 'gm:daemon', creature(strength=10, melee=6, weapon_skill=8), 0,
            Course.ACT_IMMEDIATELY, NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KILLED, ('minion1',))
        source = replace(source, enemies=(wizard.participant('minion1'),), facts=replace(scene().facts, no_ambush=False),
            battlefield=replace(scene().battlefield, ambushing_side=CombatSide.OPPOSITION, daemon_rifts=(declaration,)))
        battle = run_pc_melee_scenario(source, BattleDice(DAEMON_ROLL, follow_up=3))
        arrival, = effects(battle, DAEMON)
        actor = arrival.proof.result.actor_id
        self.assertIs(arrival.state.enemy(actor).state.side, CombatSide.PLAYERS_AND_ALLIES)
        departure, = (row for row in battle.state.history if type(row) is PcDaemonDeparture)
        self.assertIs(departure.cause, Return.CASTER_DESTROYED)
        self.assertIs(battle.outcome, PcMeleeOutcome.OBJECTIVE_ACHIEVED)

    def test_side_that_already_acted_waits_for_the_next_round(self):
        from towr.domain.pc_daemon_rift_models import _arrival_clock
        from towr.domain.turn_models import CombatRoundState, CombatTurnParticipant, CombatTurnState

        players, opposition = CombatSide.PLAYERS_AND_ALLIES, CombatSide.OPPOSITION
        closing = CombatRoundState(1, (CombatTurnParticipant('pc1', players),
            CombatTurnParticipant('wizard', opposition)), completed_turn_entity_ids=('pc1',),
            active_turn=CombatTurnState('wizard', opposition))
        self.assertEqual(_arrival_clock(closing, 'daemon', players, Course.ACT_IMMEDIATELY), closing)
        early = CombatRoundState(1, closing.participants, active_turn=CombatTurnState('pc1', players))
        admitted = _arrival_clock(early, 'daemon', opposition, Course.ACT_IMMEDIATELY)
        self.assertEqual(admitted.active_turn, early.active_turn)
        self.assertEqual(admitted.participant_for('daemon').side, opposition)

    def test_departure_is_admitted_by_the_phased_battle_journal(self):
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.water_scene_models import WaterScene, WaterZoneFact

        source = daemon_scene(Course.FLEE_AND_PLOT)
        water = WaterScene((WaterZoneFact('water', 'gm:water', 'arena:zone:-3', False),))
        source = replace(source, battlefield=replace(source.battlefield, water=water))
        battle = run_pc_melee_scenario(source, BattleDice(DAEMON_ROLL))
        departure, = (row for row in battle.steps if type(row.proof) is PcFaithCombatProof
            and type(row.proof.proof) is PcDaemonDeparture)
        self.assertTrue(departure.state.reinforcements[0].departed)
        self.assertIsNone(battle.unsupported)

    def test_missing_gm_declaration_preserves_the_typed_stop(self):
        battle = run_pc_melee_scenario(scene(), BattleDice(DAEMON_ROLL))
        self.assertEqual(battle.unsupported.entry_id, 'daemon_rift')
        self.assertFalse(battle.state.reinforcements)

    def test_dynamic_native_json_and_spawned_process_replay(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(PcSpellId.LIGHTNING_BLAST, count=1, initial_range='close', daemon_rifts=[
            dict(caster_id='pc', gm_confirmation_id='gm:dynamic-daemon', npc=_npc_document(creature()),
                zone=0, course=Course.FLEE_AND_PLOT.value, profile_defeat_disposition='knocked_out',
                manifestation_defeat_disposition='killed')])
        native = scenario_for(command)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(native))).request.scenario
        self.assertEqual(restored.battlefield.daemon_rifts, command.request.battlefield.daemon_rifts)

        source = daemon_scene()
        document = native_document(source)
        document['simulation']['master_seed'] = '934490'
        replay = parse_pc_melee_simulation_request(json.dumps(document)).request
        battle = run_pc_melee_scenario(replay.scenario, Random(replay.seed_for(0)))
        self.assertEqual(len(effects(battle, DAEMON)), 1)
        self.assertEqual(run_pc_melee_simulation(replay),
            run_pc_melee_simulation_parallel(replay, workers=2, batch_size=1))
