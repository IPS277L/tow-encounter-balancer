"""Current public Dynamic JSON1 generates numeric Faith NPCs and real trials."""
from copy import deepcopy
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from towr.adapters.dynamic_encounter_json import (
    parse_dynamic_encounter_request,execute_dynamic_encounter,encode_dynamic_encounter_result,
    validate_dynamic_encounter_document,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import DynamicEncounterCancelled,validate_dynamic_encounter_result
from towr.application.generated_faith_sources import matches_faith_source
from towr.domain.faith_catalog import PrayerId
from towr.domain.talent_catalog import TalentId


EXAMPLE=Path('docs/examples/dynamic/faith.request.json')


def document(*,rank_two=False):
    source=json.loads(EXAMPLE.read_text(encoding='utf-8'))
    if rank_two:
        source['request_id']='dynamic:faith-rank-two'
        acquisitions=source['party'][0]['talents'][0]['acquisitions']
        acquisitions[0]['choice']={'deity':'myrmidia'}
        acquisitions.append(dict(phase='advancement',funding='xp',choice=None,devotion_confirmed=True))
    return source


class DynamicFaithPublicTests(TestCase):
    def assert_public_report(self,raw,command,result):
        validate_dynamic_encounter_result(result)
        report=json.loads(encode_dynamic_encounter_result(command,result))
        validate_dynamic_encounter_document(report,'result')
        self.assertEqual(report['source_request'],raw)
        self.assertEqual(json.loads(command.source_json),raw)
        self.assertEqual(result.total_trials,2)
        self.assertEqual(len(result.explored),1)
        self.assertEqual(len(result.validations),1)
        explored=result.explored[0];validated=result.validations[0]
        self.assertNotEqual(explored.summary.source_request.master_seed,validated.summary.source_request.master_seed)
        self.assertEqual(explored.composition,validated.composition)
        allowed=command.request.space.allowed_faith_sources[0]
        self.assertTrue(matches_faith_source(explored.composition[0],allowed))
        for stage in ('explored','validations'):
            candidate=report[stage][0]
            self.assertEqual(candidate['outcomes']['unsupported_path'],0)
            replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request
            scenario=replay.scenario
            self.assertEqual(scenario.npc_allies,command.request.npc_allies)
            self.assertEqual(tuple(row.actor_id for row in scenario.party),('pc',))
            self.assertEqual(scenario.player_activation_order,('pc','ally:warden'))
            generated=scenario.enemies[0].definition.generated_components
            self.assertEqual(generated,explored.composition[0])
            self.assertTrue(matches_faith_source(generated,allowed))
            self.assertEqual(generated.faith,allowed.faith)
            self.assertIn(generated.weapon_skill,command.request.space.weapon_skill)
            self.assertIn(generated.strength,command.request.space.strength)
            self.assertIn(generated.toughness,command.request.space.toughness)
            self.assertIn(generated.agility,command.request.space.agility)
            self.assertIn(generated.melee,command.request.space.melee)
            self.assertEqual(scenario.enemies[0].state.injury.wounds,0)
            self.assertEqual(scenario.npc_allies[0].state.injury.wounds,0)
            self.assertFalse(hasattr(scenario.enemies[0].state,'fate'))
            self.assertFalse(hasattr(scenario.npc_allies[0].state,'fate'))
            self.assertEqual(scenario.party[0].fate.remaining_spends,raw['party'][0]['resources']['fate'])
        return report

    def test_public_rank_one_example_generates_complete_sources_and_independent_stage_trials(self):
        raw=document();original=deepcopy(raw)
        command=parse_dynamic_encounter_request(json.dumps(raw))
        unchanged=deepcopy(command.request)
        events=[]
        result=execute_dynamic_encounter(command,on_progress=events.append)
        report=self.assert_public_report(raw,command,result)
        self.assertEqual(command.request,unchanged)
        self.assertEqual(raw,original)
        self.assertTrue(events)
        self.assertEqual(report['resolved_search_space']['allowed_faith_sources'][0]['faith'],
            raw['search_space']['allowed_faith_sources'][0]['faith'])
        self.assertEqual(command.request.party[0].talents[0].id,TalentId.FAITH)

    def test_rank_two_public_search_uses_the_real_automatic_prayer_executor(self):
        raw=document(rank_two=True)
        command=parse_dynamic_encounter_request(json.dumps(raw))
        from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
        # Observe the real executor while public search retains its normal
        # simulations, RNG, action payment, outcomes and report validation.
        with patch('towr.engine.pc_prayer_execution.execute_pc_prayer_choice',wraps=execute_pc_prayer_choice) as observed:
            result=execute_dynamic_encounter(command)
        self.assert_public_report(raw,command,result)
        paid=tuple(call.args[1] for call in observed.call_args_list)
        self.assertTrue(paid)
        self.assertTrue(any(choice.actor_id=='pc' and choice.prayer_id is PrayerId.SHIELD_OF_MYRMIDIA for choice in paid))
        self.assertEqual(len(command.request.party[0].talents[0].acquisitions),2)

    def test_cancellation_of_the_parsed_faith_request_starts_no_trial(self):
        raw=document();command=parse_dynamic_encounter_request(json.dumps(raw))
        unchanged=deepcopy(command.request)
        with patch('towr.simulation.pc_melee_simulation.run_pc_melee_simulation') as simulate:
            with self.assertRaises(DynamicEncounterCancelled):
                execute_dynamic_encounter(command,cancel_requested=lambda:True)
            simulate.assert_not_called()
        self.assertEqual(command.request,unchanged)
        self.assertEqual(json.loads(command.source_json),raw)
