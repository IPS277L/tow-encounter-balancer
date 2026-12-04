"""Current contracts, generated components and real mounted action execution."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_generated_talents_json import talent_request
from tests.integration.test_pc_fight_as_one_native import source
from tests.unit.test_generated_npc_talent_generation import space,FixedChoices
from tests.support.talent_sources import paid_talent
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters._talent_json import acquired_talents_document
from towr.adapters.dynamic_encounter_json import (
    parse_dynamic_encounter_request,execute_dynamic_encounter,encode_dynamic_encounter_result,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request,encode_pc_melee_simulation_result
from towr.domain.pc_mount_models import CombatMount
from towr.domain.talent_catalog import TalentId
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


TALENTS=(TalentId.FEIGNED_FLIGHT,TalentId.FIGHT_AS_ONE,TalentId.FRIGHTENING)


def command(description,*,trials=1):
    return parse_pc_melee_simulation_request(json.dumps(dict(schema_version='1',kind='pc_melee_simulation',
        request_id='mounted-retreat:wire',ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(description),
        simulation=dict(master_seed='42',trials=trials),execution=dict(mode='sequential'))))


class MountedRetreatTalentJsonTests(TestCase):
    def test_all_three_components_generate_mutate_and_round_trip_for_both_sides(self):
        search=space(allowed_talents=TALENTS,mount=(CombatMount.HORSE,))
        creature=search.sample(FixedChoices(1))
        self.assertEqual(creature.talents,tuple(paid_talent(t) for t in TALENTS))
        self.assertTrue(search.contains(creature))
        self.assertTrue(search.contains(search.mutate(creature,FixedChoices())))
        description=source(mount=CombatMount.GREAT_STAG)
        description=replace(description,party=tuple(replace(row,talents=creature.talents) for row in description.party),
            enemies=tuple(replace(creature,mount=CombatMount.GREAT_STAG,
                rider_kind=description.party[0].rider_kind).participant(row.state.actor_id) for row in description.enemies))
        parsed=command(description)
        self.assertEqual(parsed.request.scenario,description)
        self.assertEqual(command(deepcopy(parsed.request.scenario)).request.scenario,description)

    def test_real_dynamic_report_retains_the_current_pool_and_executable_replay(self):
        raw=talent_request()
        raw['search_space']['allowed_talents']=[t.value for t in TALENTS]
        raw['search_space']['mount']=['horse']
        raw['party'][0]['talents']=acquired_talents_document(tuple(paid_talent(t) for t in TALENTS))
        raw['scene']=dict(range='close',ambush='none',terrain='open',session_start='fresh',two_handed_max_range='long')
        parsed=parse_dynamic_encounter_request(json.dumps(raw))
        report=json.loads(encode_dynamic_encounter_result(parsed,execute_dynamic_encounter(parsed)))
        self.assertEqual(report['source_request']['search_space']['allowed_talents'],[t.value for t in TALENTS])
        self.assertTrue(report['explored'])
        for candidate in report['explored']+report['validations']:
            replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request.scenario
            self.assertEqual(tuple(t.id for t in replay.party[0].talents),TALENTS)
            self.assertTrue(all(row.definition.generated_components.mount is CombatMount.HORSE for row in replay.enemies))

    def test_public_sequential_and_spawn_preserve_real_action_counts_and_seeded_results(self):
        parsed=command(source(),trials=2)
        sequential=run_pc_melee_simulation(parsed.request)
        parallel=run_pc_melee_simulation_parallel(parsed.request,workers=2,batch_size=1)
        self.assertEqual(parallel,sequential)
        summary=summarize_pc_melee_simulation(sequential)
        report=json.loads(encode_pc_melee_simulation_result(parsed,summary))
        self.assertEqual(report['request']['scenario'],scenario_document(parsed.request.scenario))
        self.assertGreater(summary.total_action_count,0)
