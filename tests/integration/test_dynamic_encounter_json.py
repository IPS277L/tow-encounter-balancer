from copy import deepcopy
from tests.support.talent_sources import paid_talent_document
from towr.domain.talent_catalog import TalentId
from dataclasses import replace, asdict
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from jsonschema import ValidationError

from towr.adapters._enchanted_item_json import enchanted_items_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, DynamicEncounterExecutionError,
    parse_dynamic_encounter_request, execute_dynamic_encounter,
    encode_dynamic_encounter_result, encode_dynamic_encounter_error,
    validate_dynamic_encounter_document,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.application.dynamic_encounter import validate_dynamic_encounter_result
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


EXAMPLE = Path('docs/examples/dynamic/search.request.json')


class DynamicEncounterJsonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(EXAMPLE.read_bytes())
        # Codec/source coverage keeps the full search accounting while each
        # trial exercises one small real battle rather than search quality.
        cls.document['max_rounds'] = 1
        cls.document['npc_count'] = dict(minimum=1,maximum=1)
        cls.document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        cls.payload = json.dumps(cls.document).encode('utf-8')
        cls.command = parse_dynamic_encounter_request(cls.payload)
        cls.result = execute_dynamic_encounter(cls.command)

    def test_party_without_enemy_reserve_and_exact_source_echo(self):
        self.assertNotIn('enemies', self.document)
        self.assertNotIn('target_priority', self.document['party'][0])
        result = json.loads(encode_dynamic_encounter_result(self.command, self.result))
        self.assertEqual(result['source_request'], self.document)
        self.assertEqual(result['total_trials'], 12)
        self.assertEqual(len(result['explored']), 3)
        self.assertEqual(len(result['validations']), 2)

    def test_current_joint_goal_metadata_describes_native_point_estimates(self):
        report=json.loads(encode_dynamic_encounter_result(self.command,self.result))
        self.assertEqual(report['target_criteria'],dict(basis='point_estimates',
            win_rate_tolerance=.1,started_rounds_tolerance=1))
        self.assertEqual(report['target_match_found'],self.result.target_match_found)
        for stage in ('explored','validations'):
            for candidate in report[stage]:
                assessment=candidate['target_assessment']
                self.assertAlmostEqual(assessment['win_rate_deviation'],
                    abs(candidate['win_rate']-self.command.request.target_win_rate))
                self.assertAlmostEqual(assessment['started_rounds_deviation'],
                    abs(candidate['mean_started_rounds']-self.command.request.target_rounds))
                self.assertEqual(assessment['status']=='unsupported',
                    candidate['outcomes']['unsupported_path']>0)
        validate_dynamic_encounter_document(report,'result')

    def test_forged_joint_metadata_is_rejected_without_another_simulation(self):
        report=json.loads(encode_dynamic_encounter_result(self.command,self.result))
        changes=[lambda d:d.pop('target_criteria'),lambda d:d.pop('target_match_found'),
            lambda d:d['target_criteria'].update(win_rate_tolerance=.2),
            lambda d:d.update(target_match_found=not d['target_match_found']),
            lambda d:d['validations'][0].pop('target_assessment'),
            lambda d:d['validations'][0]['target_assessment'].update(status='unsupported'),
            lambda d:d['validations'][0]['target_assessment'].update(
                win_rate_in_range=not d['validations'][0]['target_assessment']['win_rate_in_range']),
            lambda d:d['validations'][0]['target_assessment'].update(win_rate_deviation=.123456),
            lambda d:d['validations'][0]['target_assessment'].update(normalized_max_deviation=float('nan')),
            lambda d:d.update(selected=[]),
            lambda d:d['validations'][0].update(win_rate=.123456),
            lambda d:d['validations'][0]['outcomes'].update(
                party_defeated=d['validations'][0]['outcomes']['party_defeated']+1),
            lambda d:d['validations'][0].update(mean_started_rounds=d['source_request']['max_rounds']+1)]
        with patch('towr.adapters.dynamic_encounter_json.search_dynamic_encounter') as simulate:
            for change in changes:
                raw=deepcopy(report)
                change(raw)
                with self.subTest(change=change),self.assertRaises(ValidationError):
                    validate_dynamic_encounter_document(raw,'result')
            simulate.assert_not_called()

    def test_variable_count_proposals_keep_json_source_replay_and_budget(self):
        raw=deepcopy(self.document)
        raw['npc_count']=dict(minimum=1,maximum=5)
        raw['max_rounds']=1
        raw['targets']['started_rounds']=dict(numerator=1,denominator=1)
        raw['search'].update(max_candidates=4,exploration_trials=1,
            finalist_trials=1,top_k=2,max_total_trials=6)
        command=parse_dynamic_encounter_request(json.dumps(raw))
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        self.assertEqual(report['source_request'],raw)
        self.assertEqual(report['total_trials'],6)
        validate_dynamic_encounter_document(report,'result')
        for candidate in report['explored']+report['validations']:
            self.assertTrue(1<=len(candidate['npcs'])<=5)
            replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request
            self.assertEqual(len(replay.scenario.enemies),len(candidate['npcs']))

    def test_character_facts_compile_without_internal_policies(self):
        member = self.document['party'][0]
        self.assertNotIn('policy', member)
        self.assertNotIn('spends', member['resources'])
        self.assertEqual(set(member), {'actor_id','characteristics','skills','equipment','talents','resources','consumables'})
        raw = deepcopy(self.document)
        raw['party'][0]['equipment']['armour'] = [dict(id='body',kind='light_armour',location='worn'),dict(id='shield',kind='shield',location='right_hand'),dict(id='helmet',kind='helmet',location='worn')]
        raw['party'][0]['talents'] = [paid_talent_document(TalentId.LUCKY)]
        command = parse_dynamic_encounter_request(json.dumps(raw))
        compiled = command.request.party[0]
        self.assertIs(compiled.policy, PcMeleePolicy.AUTOMATIC_COMBAT)
        self.assertIsNone(compiled.help_policy)
        self.assertIsNone(compiled.ally_recover_policy)
        self.assertEqual(compiled.pc.armour_bonus, 1)
        self.assertIsNotNone(compiled.shield)
        self.assertTrue(compiled.fate.has_lucky)
        self.assertEqual(compiled.fate.remaining_spends, member['resources']['fate'])
        self.assertIsNotNone(compiled.glorious_policy)

    def test_automatic_space_is_optional_deterministic_and_in_report(self):
        raw = deepcopy(self.document)
        raw.pop('search_space')
        auto = parse_dynamic_encounter_request(json.dumps(raw))
        raw['search_space'] = None
        self.assertEqual(parse_dynamic_encounter_request(json.dumps(raw)).request, auto.request)
        raw['party'][0]['characteristics']['strength'] = 7
        stronger = parse_dynamic_encounter_request(json.dumps(raw))
        self.assertGreater(max(stronger.request.space.strength), max(auto.request.space.strength))
        report = json.loads(encode_dynamic_encounter_result(self.command, self.result))
        self.assertEqual(report['resolved_search_space'],json.loads(json.dumps(dict(asdict(self.command.request.space),
            enchanted_items=[enchanted_items_document(row) for row in self.command.request.space.enchanted_items]))))

    def test_automatic_space_executes_with_compiled_equipment_and_replay(self):
        raw = deepcopy(self.document)
        raw.pop('search_space')
        raw['party'] = raw['party'][:1]
        raw['party'][0]['equipment']['armour'] = [dict(id='body',kind='light_armour',location='worn'),dict(id='shield',kind='shield',location='right_hand'),dict(id='helmet',kind='helmet',location='worn')]
        raw['party'][0]['talents'] = [paid_talent_document(TalentId.LUCKY)]
        raw['npc_count'] = dict(minimum=1, maximum=1)
        raw['targets']['started_rounds'] = dict(numerator=1, denominator=1)
        raw['max_rounds'] = 1
        raw['search'].update(max_candidates=1, exploration_trials=1, finalist_trials=1, top_k=1, max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command, result))
        self.assertEqual(report['total_trials'], 2)
        self.assertNotIn('search_space', report['source_request'])
        self.assertEqual(report['resolved_search_space']['melee'], [4,5,6])
        replay = parse_pc_melee_simulation_request(json.dumps(report['validations'][0]['replay']))
        member = replay.request.scenario.party[0]
        self.assertTrue(member.fate.has_lucky)
        self.assertIsNotNone(member.shield)
        self.assertEqual(member.pc.armour_bonus, 1)
        summary = summarize_pc_melee_simulation(run_pc_melee_simulation(replay.request))
        self.assertEqual(summary.outcome_counts, result.validations[0].summary.outcome_counts)

    def test_unimplemented_character_and_scene_features_are_not_silently_ignored(self):
        for path, value in ((('party',0,'equipment','armour'),[dict(id='unknown',kind='unknown_armour',location='worn')]),
                (('party',0,'talents'),['wizard']), (('party',0,'spells'),['fireball']),
                (('party',0,'consumables'),['potion']), (('party',0,'policy'),'attack_or_recover_self'),
                (('scene','ambush'),'players'), (('scene','range'),'beyond_extreme'),
                (('scene','session_start'),'mid_session')):
            raw = deepcopy(self.document)
            owner = raw
            for part in path[:-1]:
                owner = owner[part]
            owner[path[-1]] = value
            with self.subTest(path=path), patch('towr.adapters.dynamic_encounter_json.search_dynamic_encounter') as search:
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(raw))
                search.assert_not_called()

    def test_equipment_conflict_and_bool_resource_fail_at_character_path(self):
        raw = deepcopy(self.document)
        raw['party'][0]['equipment'] = dict(weapons=[dict(id='axe',weapon='greataxe',location='both_hands')],armour=[dict(id='shield',kind='shield',location='right_hand')])
        with self.assertRaises(DynamicEncounterInputError) as caught:
            parse_dynamic_encounter_request(json.dumps(raw))
        self.assertEqual(caught.exception.path, '/party/0/equipment')
        raw = deepcopy(self.document)
        raw['party'][0]['resources']['fate'] = True
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_multiple_held_and_carried_items_keep_inventory_and_validate_character_sources(self):
        raw = deepcopy(self.document)
        raw['party'][0]['equipment']['weapons'] = [
            dict(id='sword-left',weapon='sword',location='left_hand'),
            dict(id='sword-right',weapon='sword',location='right_hand'),
            dict(id='glaive-back',weapon='glaive',location='carried')]
        validate_dynamic_encounter_document(raw)
        with patch('towr.adapters.dynamic_encounter_json.search_dynamic_encounter') as search:
            command = parse_dynamic_encounter_request(json.dumps(raw))
            search.assert_not_called()
        member = command.request.party[0]
        self.assertEqual([(item.id,item.weapon.value,item.location.value,
            None if item.hand is None else item.hand.value) for item in member.combat_equipment],
            [('sword-left','sword','held','left'),('sword-right','sword','held','right'),
                ('glaive-back','glaive','carried',None)])
        self.assertEqual(member.pc.weapon.value,'sword')
        self.assertEqual(member.initial_weapon_hand.value,'left')
        self.assertIsNone(member.backup_weapon_policy)
        self.assertEqual(json.loads(command.source_json),raw)
        member_source=raw['party'][0]
        member_source['talents']=[paid_talent_document(TalentId.LUCKY),paid_talent_document(TalentId.ACROBATIC)]
        member_source['characteristics']['agility']=3
        validate_dynamic_encounter_document(raw)
        with self.assertRaises(DynamicEncounterInputError) as caught:
            parse_dynamic_encounter_request(json.dumps(raw))
        self.assertEqual(caught.exception.path,'/party/0')
        self.assertIn('printed Requirements',str(caught.exception))

        member_source['characteristics']['agility']=4
        party=parse_dynamic_encounter_request(json.dumps(raw)).request.party
        self.assertEqual(tuple(talent.id for talent in party[0].talents),(TalentId.LUCKY,TalentId.ACROBATIC))

        member_source['consumables']=[dict(id='potion',kind='enhancement_potion',quantity=2,characteristic='ballistic_skill')]
        validate_dynamic_encounter_document(raw)
        with self.assertRaises(DynamicEncounterInputError) as caught:
            parse_dynamic_encounter_request(json.dumps(raw))
        self.assertEqual(caught.exception.path,'/party/0')
        self.assertIn('actual authored Characteristic',str(caught.exception))
        member_source['characteristics']['ballistic_skill']=3
        member=parse_dynamic_encounter_request(json.dumps(raw)).request.party[0]
        self.assertEqual(member.pc.ballistic_skill,3)
        self.assertEqual(member.consumables[0].characteristic,'ballistic_skill')

    def test_spare_weapon_keeps_generic_inventory_without_fixed_backup_policy(self):
        raw = deepcopy(self.document)
        raw['party'][0]['equipment']['weapons'] = [
            dict(id='glaive',weapon='glaive',location='both_hands'),
            dict(id='sword',weapon='sword',location='carried')]
        command = parse_dynamic_encounter_request(json.dumps(raw))
        member = command.request.party[0]
        self.assertEqual(member.initial_weapon_hand.value, 'both')
        self.assertIsNone(member.backup_weapon_policy)
        self.assertEqual([(item.id,item.weapon.value,item.location.value,
            None if item.hand is None else item.hand.value) for item in member.combat_equipment],
            [('glaive','glaive','held','both'),('sword','sword','carried',None)])
        self.assertEqual(json.loads(command.source_json),raw)

    def test_inventory_ids_and_potion_parameters_are_not_repaired(self):
        for change in ('duplicate','quantity','characteristic'):
            raw = deepcopy(self.document)
            raw['party'][0]['consumables'] = [dict(id='potion',kind='healing_potion',quantity=1,characteristic=None)]
            if change == 'duplicate':
                raw['party'][0]['consumables'][0]['id'] = raw['party'][0]['equipment']['weapons'][0]['id']
            elif change == 'quantity':
                raw['party'][0]['consumables'][0]['quantity'] = True
            else:
                raw['party'][0]['consumables'][0]['kind'] = 'enhancement_potion'
            with self.subTest(change=change), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))

    def test_all_replays_parse_and_one_finalist_reproduces_outcomes(self):
        result = json.loads(encode_dynamic_encounter_result(self.command, self.result))
        for candidate in result['explored'] + result['validations']:
            command = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            self.assertEqual(command.request.trials, candidate['trials'])
        candidate = result['validations'][0]
        command = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        summary = summarize_pc_melee_simulation(run_pc_melee_simulation(command.request))
        self.assertEqual(summary.outcome_counts.objective_achieved / summary.trials, candidate['win_rate'])

    def test_semantic_invalid_inputs_rejected_before_search(self):
        cases = [('/search/max_total_trials', 1), ('/search/master_seed', str(2**64)),
            ('/npc_count/minimum', 3), ('/targets/win_rate', dict(numerator=2, denominator=1)),
            ('/targets/win_rate', dict(numerator=6, denominator=10)),
            ('/targets/win_rate', dict(numerator=10**30+1, denominator=10**30)),
            ('/targets/started_rounds', dict(numerator=4, denominator=1))]
        for path, value in cases:
            document = deepcopy(self.document)
            section, field = path.strip('/').split('/')
            document[section][field] = value
            with self.subTest(path=path), patch('towr.adapters.dynamic_encounter_json.search_dynamic_encounter') as search:
                with self.assertRaises(DynamicEncounterInputError) as caught:
                    parse_dynamic_encounter_request(json.dumps(document))
                search.assert_not_called()
                self.assertEqual(caught.exception.code.value, 'invalid_input')
                self.assertEqual(caught.exception.request_id, self.command.request_id)

    def test_closed_shapes_and_supported_components(self):
        cases = [dict(enemies=[]), dict(party=[dict(self.document['party'][0], target_priority=['npc'])]),
            dict(search_space=dict(self.document['search_space'], weapon=['great_sword'])),
            dict(search_space=dict(self.document['search_space'], abilities=[['blood_rage']])),
            dict(search_space=dict(self.document['search_space'], melee=[True])),
            dict(execution=dict(mode='process'))]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(dict(self.document, **change)))

    def test_strict_json_and_current_version(self):
        for raw, code in [('{}', 'invalid_input'), ('{"a":1,"a":2}', 'invalid_json'),
                ('{"x":NaN}', 'invalid_json'), ('{"x":0.5}', 'invalid_input'),
                (b'\xff', 'invalid_json'),
                (json.dumps(dict(self.document, schema_version='2')), 'unsupported_version')]:
            with self.subTest(raw=raw), self.assertRaises(DynamicEncounterInputError) as caught:
                parse_dynamic_encounter_request(raw)
            self.assertEqual(caught.exception.code.value, code)
            validate_dynamic_encounter_document(json.loads(encode_dynamic_encounter_error(caught.exception)), 'error')

    def test_forged_accounting_source_and_ranking_rejected(self):
        for result in (replace(self.result, total_trials=0),
                replace(self.result, explored=self.result.explored[::-1]),
                replace(self.result, validations=()),
                replace(self.result, proposal_limit_reached=True)):
            with self.subTest(result=result.total_trials), self.assertRaises(ValueError):
                encode_dynamic_encounter_result(self.command, result)
        validate_dynamic_encounter_result(self.result)

    def test_execution_failure_has_no_partial_report(self):
        with patch('towr.adapters.dynamic_encounter_json.search_dynamic_encounter', side_effect=RuntimeError('worker failed')):
            with self.assertRaises(DynamicEncounterExecutionError) as caught:
                execute_dynamic_encounter(self.command)
        document = json.loads(encode_dynamic_encounter_error(caught.exception))
        self.assertEqual(document['error']['code'], 'execution_failed')
        self.assertEqual(document['request_id'], self.command.request_id)
        self.assertNotIn('explored', document)

    def test_module_cli_file_and_stdin_produce_same_complete_result(self):
        env = dict(os.environ, PYTHONPATH='src')
        expected = encode_dynamic_encounter_result(self.command, self.result).encode('utf-8')
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            fixture = Path(directory)/'dynamic.request.json'
            fixture.write_bytes(self.payload)
            for name in (str(fixture), '-'):
                process = subprocess.run([sys.executable, '-m', 'towr', 'generate-encounter', name],
                    input=self.payload if name == '-' else None, capture_output=True, env=env, timeout=40)
                self.assertEqual(process.returncode, 0, process.stderr)
                self.assertEqual(process.stdout, expected)
                self.assertEqual(process.stderr, b'')

    def test_cli_invalid_input_is_structured_and_nonzero(self):
        process = subprocess.run([sys.executable, '-m', 'towr', 'generate-encounter', '-'],
            input=b'{}', capture_output=True, env=dict(os.environ, PYTHONPATH='src'), timeout=20)
        self.assertEqual(process.returncode, 2)
        document = json.loads(process.stdout)
        validate_dynamic_encounter_document(document, 'error')
        self.assertEqual(document['error']['code'], 'invalid_input')
        self.assertIn(b'invalid_input', process.stderr)


if __name__ == '__main__':
    unittest.main()
