"""Hardy survives actual dynamic generation and the current executable replay."""
import json
from random import Random
from unittest import TestCase

from tests.integration.test_generated_talents_json import talent_request
from towr.adapters.dynamic_encounter_json import (
    parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.domain.talent_catalog import TalentId


class GeneratedChampionHardyJsonTests(TestCase):
    def test_dynamic_champion_source_is_retained_in_report_and_replay(self):
        raw = talent_request()
        raw['search_space'].update(allowed_talents=['hardy'], injury_policy=['champion'],
            toughness=[4], endurance=[4], shield=[None])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        # Select a deterministic proposal seed from source construction only;
        # no statistical result or battle outcome is searched for.
        for seed in range(64):
            rng = Random(_seed(seed, 'proposals', 0))
            rng.randint(1, 1)
            npc = command.request.space.sample(rng)
            if any(row.id is TalentId.HARDY for row in npc.talents):
                break
        else:
            self.fail('finite fixture seed bank did not propose the admitted Talent')
        raw['search']['master_seed'] = str(seed)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        self.assertEqual(report['total_trials'], 2)
        for candidate in report['explored'] + report['validations']:
            replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            npc = replay.request.scenario.enemies[0].definition.generated_components
            self.assertEqual(npc.injury_policy.value, 'champion')
            self.assertEqual(tuple(row.id for row in npc.talents), (TalentId.HARDY,))
            self.assertFalse(hasattr(npc, 'fate'))
