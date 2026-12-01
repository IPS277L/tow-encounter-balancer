"""Current JSON1 binds every initial temporary credit to its real session game."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import patch

from jsonschema import ValidationError
from tests.unit.test_pc_temporary_fate_policy import real_game_source
from tests.unit.test_faith_fate_grant import spend
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from towr.adapters._pc_melee_scenario_json import scenario_document, parse_scenario
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.adapters.pc_melee_json_schema import validate_pc_melee_simulation_document
from towr.domain.pc_ranald_luck_models import scenario_pc_fate_source, scenario_ranald_luck_results


def credited_scene(*,spent=False,suspended=False):
    scene=real_game_source()
    fate=scenario_pc_fate_source(scene,'pc')
    if spent:fate=spend(fate,'actual:earlier:spend').state
    member=replace(scene.party[0],fate=fate)
    if suspended:member=replace(member,faith=replace(member.faith,strictures_observed=False))
    return replace(scene,party=(member,))


def document(scene):
    return dict(schema_version='1',kind='pc_melee_simulation',request_id='actual:credit-source',
        ruleset='towr-pg1.4-gmg1.1',simulation=dict(master_seed='42',trials=1),
        execution=dict(mode='sequential'),scenario=scenario_document(scene))


class PcTemporaryFateSourceJsonTests(TestCase):
    def test_current_json1_roundtrip_with_actual_unspent_or_spent_credit(self):
        for spent in (False,True):
            with self.subTest(spent=spent):
                scene=credited_scene(spent=spent)
                raw=document(scene)
                with patch('socket.getaddrinfo',side_effect=AssertionError('schema must remain offline')):
                    validate_pc_melee_simulation_document(raw)
                credit=raw['scenario']['party'][0]['fate']['temporary_credits'][0]
                self.assertEqual(set(credit),{'id','session_id','actor_id','kind'})
                decoded=parse_scenario(json.loads(json.dumps(raw['scenario'])),path_prefix='/scenario',error_type=PcMeleeInputError)
                self.assertEqual(decoded,scene)
                self.assertEqual(scenario_document(decoded),raw['scenario'])
                self.assertIs(scenario_pc_fate_source(decoded,'pc'),decoded.party[0].fate)
                self.assertEqual(scenario_ranald_luck_results(decoded),())
                self.assertEqual(decoded.party[0].fate.remaining_temporary_spends,int(not spent))
                if spent:
                    record=raw['scenario']['party'][0]['fate']['spends'][0]
                    self.assertEqual(record['funding'],'temporary_credit')
                    self.assertEqual(record['temporary_credit_id'],credit['id'])

    def test_current_suspension_does_not_revoke_or_duplicate_historical_gift(self):
        for spent in (False,True):
            scene=credited_scene(spent=spent,suspended=True)
            self.assertFalse(scene.party[0].faith.strictures_observed)
            self.assertIs(scenario_pc_fate_source(scene,'pc'),scene.party[0].fate)
            self.assertEqual(scenario_ranald_luck_results(scene),())
            raw=document(scene)
            validate_pc_melee_simulation_document(raw)
            self.assertEqual(parse_scenario(raw['scenario'],path_prefix='/scenario',error_type=PcMeleeInputError),scene)

    def test_default_source_omits_empty_credits_and_null_funding_links(self):
        raw=document(make_pc_melee_scenario())
        fate=raw['scenario']['party'][0]['fate']
        self.assertNotIn('temporary_credits',fate)
        self.assertTrue(all('temporary_credit_id' not in row for row in fate['spends']))
        validate_pc_melee_simulation_document(raw)

    def test_forged_source_credits_fail_before_request_or_rng_allocation(self):
        original=document(credited_scene())
        for fault in ('no_world','no_session','no_game','wrong_game','lost','draw','foreign_actor','other_session','no_prayer'):
            with self.subTest(fault=fault):
                raw=deepcopy(original);scene=raw['scenario'];member=scene['party'][0]
                world=scene['battlefield']['faith_context']['world']
                if fault=='no_world':del scene['battlefield']['faith_context']['world']
                elif fault=='no_session':world['session_start']=None;world['ranald_games']=[]
                elif fault=='no_game':world['ranald_games']=[]
                elif fault=='wrong_game':member['fate']['temporary_credits'][0]['id']='unplayed:game'
                elif fault in ('lost','draw'):world['ranald_games'][0]['outcome']=fault
                elif fault=='foreign_actor':
                    world['actor_ids'].append('noncombatant')
                    world['session_start']['pc_actor_ids'].append('noncombatant')
                    world['ranald_games'][0]['actor_id']='noncombatant'
                elif fault=='other_session':
                    world['session_start']['session_id']='other'
                    world['ranald_games'][0]['session_id']='other'
                else:
                    del member['faith'];del member['talents'];del member['talent_facts']
                with patch('towr.adapters.pc_melee_json.PcMeleeSimulationRequest',
                        side_effect=AssertionError('invalid credit must fail in source before simulation allocation')):
                    with self.assertRaises(PcMeleeInputError):parse_pc_melee_simulation_request(json.dumps(raw))

    def test_funding_schema_rejects_missing_or_ordinary_credit_links_and_extra_amount(self):
        original=document(credited_scene(spent=True))
        for fault in ('no_link','ordinary_link','extra_amount','extra_rule','double_credit'):
            raw=deepcopy(original);fate=raw['scenario']['party'][0]['fate']
            if fault=='no_link':del fate['spends'][0]['temporary_credit_id']
            elif fault=='ordinary_link':fate['spends'][0]['funding']='session_pool'
            elif fault=='extra_amount':fate['temporary_credits'][0]['amount']=2
            elif fault=='extra_rule':fate['temporary_credits'][0]['rule_id']='arbitrary:source'
            else:fate['temporary_credits'].append(deepcopy(fate['temporary_credits'][0]))
            with self.subTest(fault=fault),self.assertRaises(ValidationError):
                validate_pc_melee_simulation_document(raw)
