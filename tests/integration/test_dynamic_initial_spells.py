"""Actual dynamic seeds, candidate binding and executable source replay."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, parse_dynamic_encounter_request,
    execute_dynamic_encounter, encode_dynamic_encounter_result,
    validate_dynamic_encounter_document,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_shield_models import pc_shield_resilience
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


EXAMPLE = Path('docs/examples/dynamic/initial-spells.request.json')


class DynamicInitialSpellSourceTests(TestCase):
    def setUp(self):
        self.document = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        self.command = parse_dynamic_encounter_request(json.dumps(self.document))

    def test_each_composition_rebuilds_its_own_complete_source(self):
        request = self.command.request
        seed = request.ongoing_spells[0]
        self.assertIs(type(seed), PcInitialSpellSeed)
        first = None
        for count in (1, 2):
            rng = Random(42)
            composition = tuple(request.space.sample(rng) for _ in range(count))
            scenario = request.scenario(composition, 'candidate:' + str(count))
            row = scenario.ongoing_spells[0]
            self.assertEqual(row.instance.battle_id, scenario.id)
            self.assertEqual(PcInitialSpellSeed.from_initial(row), seed)
            self.assertEqual(len(scenario.enemies), count)
            state = initial_pc_melee_state(scenario)
            unprotected = initial_pc_melee_state(replace(scenario, ongoing_spells=()))
            self.assertEqual(pc_shield_resilience(state, 'pc').total,
                pc_shield_resilience(unprotected, 'pc').total + 2)
            if first is None:
                first = row
            else:
                with self.assertRaises(ValueError):
                    replace(scenario, ongoing_spells=(first,))

    def test_absent_or_empty_seeds_keep_the_same_execution_source(self):
        self.document.pop('ongoing_spells')
        absent = parse_dynamic_encounter_request(json.dumps(self.document))
        self.document['ongoing_spells'] = []
        empty = parse_dynamic_encounter_request(json.dumps(self.document))
        self.assertEqual(absent.request, empty.request)
        self.assertEqual(empty.request.ongoing_spells, ())

    def test_impossible_fixed_roster_and_future_access_are_rejected_before_search(self):
        changes = [
            {'caster_id': 'generated-npc:1', 'recipient_ids': ['generated-npc:1']},
            {'recipient_ids': ['pc', 'generated-npc:1']},
            {'recipient_ids': ['pc', 'missing']},
            {'accessible_actor_ids': ['generated-npc:2']},
            {'accessible_actor_ids': ['missing']},
            {'gm_confirmation_id': ''},
            {'potency': True},
        ]
        for change in changes:
            document = deepcopy(self.document)
            document['ongoing_spells'][0].update(change)
            with self.subTest(change=change), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(document))
        document = deepcopy(self.document)
        document['ongoing_spells'].append(deepcopy(document['ongoing_spells'][0]))
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))

    def test_missing_real_battle_magic_knowledge_is_not_granted_by_gm_seed(self):
        self.document['party'][0]['magic']['lores'] = ['elementalism']
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(self.document))
        with self.assertRaises(TypeError):
            replace(self.command.request, ongoing_spells=[self.command.request.ongoing_spells[0]])

    def test_fixed_npc_ally_can_cast_for_itself_and_pc_with_guaranteed_enemy_access(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        components = mage()
        components = replace(components, endurance=4, wizard=replace(components.wizard,
            lores=('battle_magic',), memorised_spells=()))
        document = deepcopy(self.document)
        document['npc_allies'] = [dict(actor_id='ally:mage', npc=generated_components_document(components))]
        document['npc_count'] = dict(minimum=2, maximum=3)
        document['ongoing_spells'][0].update(caster_id='ally:mage',
            recipient_ids=['ally:mage', 'pc'], accessible_actor_ids=['generated-npc:2', 'pc'])
        command = parse_dynamic_encounter_request(json.dumps(document))
        rng = Random(42)
        scenario = command.request.scenario(tuple(command.request.space.sample(rng) for _ in range(2)), 'allied')
        state = initial_pc_melee_state(scenario)
        self.assertEqual(state.enemy('ally:mage').state.current_resilience.total, 12)
        self.assertEqual(scenario.ongoing_spells[0].instance.caster_id, 'ally:mage')
        self.assertEqual(scenario.ongoing_spells[0].accessible_actor_ids, ('generated-npc:2', 'pc'))


class DynamicInitialSpellProcessTests(TestCase):
    def test_current_dynamic_search_matches_sequential_and_two_process_execution(self):
        document = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1, denominator=1)
        document['npc_count'] = dict(minimum=1, maximum=1)
        document['search'].update(max_candidates=1, exploration_trials=2, finalist_trials=1,
            top_k=1, max_total_trials=3)
        document['execution'] = dict(mode='sequential')
        sequential = parse_dynamic_encounter_request(json.dumps(document))
        expected = execute_dynamic_encounter(sequential)
        document['execution'] = dict(mode='process', workers=2)
        process = parse_dynamic_encounter_request(json.dumps(document))
        self.assertEqual(process.request, sequential.request)
        actual = execute_dynamic_encounter(process)
        self.assertEqual(actual, expected)
        validate_dynamic_encounter_document(json.loads(encode_dynamic_encounter_result(process, actual)), 'result')


class DynamicInitialSpellExecutionTests(TestCase):
    def test_tiny_real_search_and_replay_preserve_the_initial_spell(self):
        document = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        command = parse_dynamic_encounter_request(json.dumps(document))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command, result))
        validate_dynamic_encounter_document(report, 'result')
        self.assertEqual(report['source_request'], document)
        self.assertEqual(report['total_trials'], 3)
        self.assertEqual(len(report['explored']), 2)
        self.assertEqual(len(report['validations']), 1)
        for candidate in (*report['explored'], *report['validations']):
            replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            scenario = replay.request.scenario
            self.assertEqual(scenario.ongoing_spells[0].instance.battle_id, scenario.id)
            self.assertEqual(PcInitialSpellSeed.from_initial(scenario.ongoing_spells[0]),
                command.request.ongoing_spells[0])
        replay = parse_pc_melee_simulation_request(json.dumps(report['validations'][0]['replay']))
        actual = summarize_pc_melee_simulation(run_pc_melee_simulation(replay.request))
        self.assertEqual(actual, result.validations[0].summary)
