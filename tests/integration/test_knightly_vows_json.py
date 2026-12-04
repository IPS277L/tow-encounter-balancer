"""Current source and actual dynamic replay for acquired Knightly Vows."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from random import Random
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, parse_dynamic_encounter_request,
    execute_dynamic_encounter, encode_dynamic_encounter_result,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.talent_catalog import TalentId
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel


def request_document():
    return json.loads(Path('docs/examples/dynamic/voices-and-vows.request.json').read_text(encoding='utf-8'))


def parse(raw):
    return parse_dynamic_encounter_request(json.dumps(raw))


def replay(scenario):
    return parse_pc_melee_simulation_request(json.dumps(dict(schema_version='1',kind='pc_melee_simulation',
        request_id='vows:replay',ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(scenario),
        simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))))


class KnightlyVowJsonTests(TestCase):
    def test_paid_chain_and_derived_maxima_round_trip_without_invented_acquisitions(self):
        command = parse(request_document())
        for seed in range(32):
            creature = command.request.space.sample(Random(seed))
            if any(t.id is TalentId.GRAIL_VOW for t in creature.talents):
                break
        else:
            self.fail('fixture source proposals did not select the permitted Vow')
        self.assertTrue(command.request.space.contains(creature))
        self.assertIn(TalentId.GRAIL_VOW, tuple(row.id for row in creature.talents))
        self.assertEqual(creature.characteristic_maxima.values, (8,) * 8)
        source = command.request.scenario((creature,), 'vows:source')
        self.assertEqual(replay(source).request.scenario, source)
        self.assertEqual(replay(deepcopy(source)).request.scenario, source)
        initial = source.enemies[0].state.injury.conditions
        self.assertIsNotNone(initial.immunity(Condition.BROKEN))
        self.assertIsNotNone(initial.immunity(Condition.DISTRACTED))
        self.assertFalse(hasattr(creature, 'fate'))

    def test_missing_completed_quest_context_and_bare_pool_fail_before_simulation(self):
        base = request_document()
        wrong_quest = deepcopy(base)
        wrong_quest['party'][0]['talent_facts']['grail_quest_completed'] = False
        wrong_context = deepcopy(base)
        del wrong_context['party'][0]['oath_context']
        bare_pool = deepcopy(base)
        bare_pool['search_space']['allowed_talents'] = ['grail_vow']
        for raw in (wrong_quest, wrong_context, bare_pool):
            with self.subTest(raw=raw['request_id']), patch(
                    'towr.application.dynamic_encounter.Random.randint') as roll:
                with self.assertRaises(DynamicEncounterInputError):
                    parse(raw)
                roll.assert_not_called()

    def test_real_dynamic_report_exports_executable_complete_vows(self):
        command = parse(request_document())
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        self.assertEqual(report['total_trials'], 2)
        for candidate in report['explored'] + report['validations']:
            parsed = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            party = parsed.request.scenario.party[0]
            self.assertEqual(party.characteristic_maxima.values, (8,) * 8)
            self.assertEqual(party.talents, command.request.party[0].talents)
            self.assertTrue(party.talent_facts.grail_quest_completed)

    def test_complete_voice_and_vow_source_has_identical_sequential_and_spawn_trials(self):
        command = parse(request_document())
        space = command.request.space
        for seed in range(32):
            creature = space.sample(Random(seed), required_voice=space.allowed_voice_sources[0])
            if any(row.id is TalentId.GRAIL_VOW for row in creature.talents):
                break
        else:
            self.fail('fixture source proposals did not select the permitted Vow')
        source = command.request.scenario((creature,), 'vows:process')
        request = replace(replay(source).request, trials=2)
        sequential = run_pc_melee_simulation(request)
        parallel = run_pc_melee_simulation_parallel(request, workers=2, batch_size=1)
        self.assertEqual(parallel, sequential)
