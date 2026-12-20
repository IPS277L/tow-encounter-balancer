"""Fascinating Rift through real Miscast, movement, replay and trial owners."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import scene as npc_scene
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.miscast_effect_models import MiscastFascinatingRiftCloseTrigger as Trigger
from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldRunProof
from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
from towr.domain.pc_fascinating_rift_models import PcFascinatingRift, PcFascinatingRiftClose, PcRiftEmergence, PcRiftRestraint
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcMeleeOutcome, pc_melee_proof_event
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


RIFT_DICE = (9, 9, 10, 10)


def rift_scene(zone, *, willpower=1, holder=None, emergence=None, water=None):
    source = npc_scene(rounds=1)
    npc = source.enemies[0].definition.generated_components
    wizard, = npc.talents
    npc = replace(npc, willpower=10, wizard=replace(npc.wizard, wizard_level=1),
        talents=(replace(wizard, acquisitions=wizard.acquisitions[:1]),))
    member, = source.party
    restraints = () if holder is None else (PcRiftRestraint('pc1', holder),)
    rift = PcFascinatingRift('minion1', 'gm:rift', zone, ('pc1',), restraints, emergence)
    template = scene()
    return replace(source, enemies=(npc.participant('minion1'),),
        party=(replace(member, pc=replace(member.pc, reason=3, willpower=willpower)),),
        facts=replace(template.facts, no_ambush=False), battlefield=replace(template.battlefield,
            ambushing_side=CombatSide.OPPOSITION, water=water, fascinating_rifts=(rift,)))


class FascinatingRiftTests(PcPreparedAssertions, TestCase):
    def test_free_move_then_paid_run_and_nonfatal_party_defeat(self):
        source = rift_scene(-2)
        battle = run_pc_melee_scenario(source, BattleDice(RIFT_DICE))
        witness, = effects(battle, PcMagicTaskKind.MISCAST_RIFT_WITNESS)
        self.assertEqual(witness.proof.result.trace.regular_dice_delta, -1)
        self.assertFalse(witness.proof.result.succeeded)
        move, = (row for row in battle.state.history if type(row) is PcBattlefieldMoveProof)
        run, = (row for row in battle.state.history if type(row) is PcBattlefieldRunProof)
        self.assertEqual(move.target_id, run.target_id)
        self.assertEqual(move.movement_request.destination_zone_id, 'arena:zone:-1')
        self.assertEqual(run.result.destination_zone_id, 'arena:zone:-2')
        closure, = (row for row in battle.steps if type(row.proof) is PcFascinatingRiftClose)
        self.assertEqual(closure.proof.entrant_id, 'pc1')
        self.assertIs(battle.outcome, PcMeleeOutcome.PARTY_DEFEATED)
        self.assertFalse(battle.state.party[0].injury.dead)
        self.assertEqual(battle.defeated_pc_ids, ())
        with self.assertRaises(ValueError):
            complete_pc_melee_step(closure.source, replace(closure.proof, subject_id='minion1'))

    def test_prepared_trial_and_summary_separate_departure_from_death(self):
        source = rift_scene(0)
        self.assert_same(source, factory=lambda seed: BattleDice(RIFT_DICE))
        request = PcMeleeSimulationRequest(source, 42, 1)
        result = run_pc_melee_simulation(request, rng_factory=lambda seed: BattleDice(RIFT_DICE))
        record, = result.records
        self.assertEqual(record.rift_departed_pc_ids, ('pc1',))
        self.assertEqual(record.defeated_pc_ids, ())
        summary = summarize_pc_melee_simulation(result)
        self.assertEqual(summary.outcome_counts.party_defeated, 1)
        self.assertEqual(summary.any_pc_defeated_count, 0)
        self.assertEqual(summary.party_defeated_with_rift_departure_count, 1)

    def test_resistance_and_live_close_holder_prevent_entry(self):
        for source in (rift_scene(0, willpower=10), rift_scene(0, holder='minion1')):
            with self.subTest(source=source.battlefield.fascinating_rifts):
                battle = run_pc_melee_scenario(source, BattleDice(RIFT_DICE))
                self.assertIs(battle.outcome, PcMeleeOutcome.ROUND_LIMIT)
                self.assertFalse(any(type(row) is PcFascinatingRiftClose for row in battle.state.history))

    def test_emergence_closes_before_witness_can_take_turn(self):
        battle = run_pc_melee_scenario(rift_scene(0, emergence=PcRiftEmergence('gm:emerged', 1)), BattleDice(RIFT_DICE))
        closure, = (row for row in battle.state.history if type(row) is PcFascinatingRiftClose)
        self.assertIs(closure.trigger, Trigger.SOMETHING_EMERGED)
        self.assertEqual(closure.subject_id, 'gm:emerged')
        self.assertIsNone(closure.entrant_id)
        self.assertIs(battle.outcome, PcMeleeOutcome.ROUND_LIMIT)

    def test_out_of_range_opening_records_no_portal_or_witness_roll(self):
        battle = run_pc_melee_scenario(rift_scene(-3), BattleDice(RIFT_DICE))
        opening, = effects(battle, PcMagicTaskKind.MISCAST_FASCINATING_RIFT)
        self.assertIsNone(opening.proof.result.portal)
        self.assertFalse(effects(battle, PcMagicTaskKind.MISCAST_RIFT_WITNESS))

    def test_illegal_route_does_not_consume_run_or_enter(self):
        from towr.domain.water_scene_models import WaterScene, WaterZoneFact

        water = WaterScene((WaterZoneFact('water', 'gm:water', 'arena:zone:-2', False),))
        battle = run_pc_melee_scenario(rift_scene(-2, water=water), BattleDice(RIFT_DICE))
        self.assertIs(battle.outcome, PcMeleeOutcome.ROUND_LIMIT)
        self.assertEqual(battle.state.battlefield.spatial.placement_for('pc1').zone_id, 'arena:zone:-1')
        self.assertFalse(any(type(row) is PcFascinatingRiftClose for row in battle.state.history))
        self.assertFalse(any(type(row) is PcBattlefieldRunProof for row in battle.state.history))

    def test_terrain_fall_delays_entry_until_witness_can_stand(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof

        source = rift_scene(-1)
        source = replace(source, battlefield=replace(source.battlefield, zone_features=(PcZoneFeatures(-1, True),)))
        battle = run_pc_melee_scenario(source, BattleDice(RIFT_DICE))
        terrain, = (row for row in battle.steps if type(row.proof) is PcTerrainTraversalProof)
        self.assertTrue(terrain.state.party[0].injury.conditions.has(Condition.PRONE))
        closure, = (row for row in battle.steps if type(row.proof) is PcFascinatingRiftClose)
        self.assertFalse(closure.source.party[0].injury.conditions.has(Condition.PRONE))
        self.assertGreater(len(closure.source.history), len(terrain.state.history))

    def test_npc_witness_uses_own_profile_and_leaves_without_fate(self):
        from tests.integration.test_c26_npc_magic_native import mage

        source = scene()
        profile = replace(mage(), wizard=None, talents=(), willpower=1)
        rift = PcFascinatingRift('pc1', 'gm:rift', 0, ('minion1',))
        source = replace(source, enemies=(profile.participant('minion1'),),
            battlefield=replace(source.battlefield, fascinating_rifts=(rift,)))
        battle = run_pc_melee_scenario(source, BattleDice(RIFT_DICE))
        witness, = effects(battle, PcMagicTaskKind.MISCAST_RIFT_WITNESS)
        self.assertIsNone(witness.proof.glorious)
        self.assertIsNone(witness.proof.fate_decline)
        self.assertEqual(battle.exited_npc_ids, ('minion1',))
        self.assertFalse(battle.state.enemy('minion1').state.injury.defeated)
        self.assertIs(battle.outcome, PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        request = PcMeleeSimulationRequest(source, 42, 1)
        result = run_pc_melee_simulation(request, rng_factory=lambda seed: BattleDice(RIFT_DICE))
        self.assertEqual(summarize_pc_melee_simulation(result).total_npc_exit_count, 1)

    def test_both_current_json_families_admit_shared_scene(self):
        command = command_for(PcSpellId.LIGHTNING_BLAST, count=1, initial_range='close', fascinating_rifts=[
            dict(caster_id='pc', gm_confirmation_id='gm:dynamic-rift', zone=-1, witness_ids=['pc'],
                emergence=dict(id='gm:emerged', round_number=1))])
        native = scenario_for(command)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(native))).request.scenario
        self.assertEqual(restored.battlefield.fascinating_rifts, command.request.battlefield.fascinating_rifts)

    def test_dynamic_generation_supplies_declared_npc_resistance(self):
        command = command_for(PcSpellId.LIGHTNING_BLAST, count=1, initial_range='close', fascinating_rifts=[
            dict(caster_id='pc', gm_confirmation_id='gm:dynamic-rift', zone=0,
                witness_ids=['generated-npc:1'])])
        scenario = scenario_for(command)
        witness = scenario.enemies[0].definition.generated_components
        self.assertIn(witness.reason, command.request.space.reason)
        self.assertIn(witness.willpower, command.request.space.willpower)

    def test_spawned_process_repeats_a_real_departure(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel

        source = rift_scene(-2)
        document = native_document(source)
        document['simulation']['master_seed'] = '335070'
        request = parse_pc_melee_simulation_request(json.dumps(document)).request
        sequential = run_pc_melee_simulation(request)
        self.assertEqual(sequential.records[0].rift_departed_pc_ids, ('pc1',))
        self.assertEqual(sequential, run_pc_melee_simulation_parallel(request, workers=2, batch_size=1))

    def test_bilocation_checks_range_from_both_actual_positions(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_pc_bilocation_combat import scenario
        from towr.domain.pc_bilocation_combat import bilocation_body_targets
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange

        source = scenario(RangedWeaponRange.CLOSE, reason=8, damage=1)
        member, = source.party
        source = replace(source, party=(replace(member, pc=replace(member.pc, willpower=9)),))
        for zone, portals in ((-2, 1), (0, 2)):
            with self.subTest(zone=zone):
                rift = PcFascinatingRift('pc1', 'gm:rift', zone, ('pc1',))
                declared = replace(source, battlefield=replace(source.battlefield, fascinating_rifts=(rift,)))
                battle = run_pc_melee_scenario(declared, PrefixDice([1] * 5 + [9] * 3 + list(RIFT_DICE) + [10] * 60))
                openings = effects(battle, PcMagicTaskKind.MISCAST_FASCINATING_RIFT)
                self.assertEqual(len(openings), 2)
                self.assertEqual(sum(row.proof.result.portal is not None for row in openings), portals)
                if zone == 0:
                    self.assertIs(battle.outcome, PcMeleeOutcome.PARTY_DEFEATED)
                    self.assertFalse(bilocation_body_targets(battle.state, 'pc1'))
                    self.assertEqual(len(battle.state.battlefield.spatial.placements), 1)

    def test_missing_declaration_preserves_typed_stop(self):
        battle = run_pc_melee_scenario(scene(), BattleDice(RIFT_DICE))
        self.assertEqual(battle.unsupported.entry_id, 'fascinating_rift')

    def test_closure_works_in_phased_water_journal(self):
        from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
        from towr.domain.water_scene_models import WaterPassageFact, WaterScene, WaterZoneFact

        water = WaterScene((WaterZoneFact('water', 'gm:water', 'arena:zone:-2', False),),
            (WaterPassageFact('enter', 'gm:enter', 'arena:zone:-1', 'arena:zone:-2', 'arena:zone:-2', True),))
        battle = run_pc_melee_scenario(rift_scene(-2, water=water), BattleDice(RIFT_DICE))
        closure, = (pc_melee_proof_event(row.proof) for row in battle.steps
            if type(pc_melee_proof_event(row.proof)) is PcFascinatingRiftClose)
        self.assertEqual(closure.entrant_id, 'pc1')
        self.assertTrue(any(type(row) is PcPortalManoeuvreProof for row in battle.state.history))
        self.assertEqual(battle.executed_actions, 2)
        self.assertIs(battle.outcome, PcMeleeOutcome.PARTY_DEFEATED)
