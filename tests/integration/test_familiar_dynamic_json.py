"""Current JSON, genuine dynamic trials and executable Familiar source replay."""
from copy import deepcopy
from dataclasses import asdict,replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase
from unittest.mock import patch

from jsonschema import ValidationError
from tests.unit.test_generated_faith_sources import space
from tests.unit.test_c26_magic_sources import magic_source
from tests.unit.test_generated_familiar_sources import source,book_source
from towr.adapters._enchanted_item_json import enchanted_items_document
from towr.adapters._familiar_json import familiar_source_document
from towr.adapters._generated_familiar_json import (
    generated_familiar_sources_document,parse_generated_familiar_sources,
)
from towr.adapters._pc_melee_scenario_json import (
    _plain,generated_magic_sources_document,npc_allies_document,
)
from towr.adapters._talent_json import acquired_talents_document,talent_owner_facts_document
from towr.adapters._tool_json import tool_item_sources_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError,parse_dynamic_encounter_request,execute_dynamic_encounter,
    encode_dynamic_encounter_result,validate_dynamic_encounter_document,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_shield_models import pc_shield_resilience
from towr.domain.pc_grimoire_models import grimoire_readable
from towr.domain.talent_catalog import FamiliarEffect as E
from towr.domain.turn_models import CombatSide
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


def document():
    raw=json.loads(Path('docs/examples/dynamic/search.request.json').read_text(encoding='utf-8'))
    raw['request_id']='test:familiar-dynamic'
    raw['party']=raw['party'][:1]
    pc=raw['party'][0]
    book=book_source()
    wizard=magic_source(level=4)
    book=replace(book,wizard=replace(wizard,wizard=replace(wizard.wizard,
        grimoire=book.wizard.wizard.grimoire)))
    pc['characteristics']['reason']=3
    pc['skills']['willpower']=4
    pc['talents']=acquired_talents_document((book.wizard.talent,book.talent))
    pc['talent_facts']=talent_owner_facts_document(book.talent_facts)
    pc['familiar']=familiar_source_document(book.familiar)
    pc['magic']=generated_magic_sources_document((book.wizard,))[0]['magic']
    pc['equipment']['tools']=tool_item_sources_document(book.tools)
    familiar=source(E.COMBATANT)
    permitted=space(allowed_familiar_sources=(familiar,),toughness=(10,))
    ally=permitted.sample(Random(1),required_familiar=familiar).participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
    raw['npc_allies']=npc_allies_document((ally,))
    raw['search_space']=_plain(asdict(permitted))
    raw['search_space']['enchanted_items']=[enchanted_items_document(row) for row in permitted.enchanted_items]
    raw['search_space']['allowed_familiar_sources']=generated_familiar_sources_document((familiar,))
    raw['npc_count']=dict(minimum=2,maximum=2)
    raw['targets']['started_rounds']=dict(numerator=1,denominator=1)
    raw['max_rounds']=1
    # Find a deterministic proposal seed using only legal source sampling.
    # Both real NPCs need their own instance of the same permitted template.
    for seed in range(32):
        rng=Random(_seed(seed,'proposals',0));rng.randint(2,2)
        composition=tuple(permitted.sample(rng) for _ in range(2))
        if all(npc.familiar is not None for npc in composition):break
    else:raise AssertionError('no deterministic two-Familiar source proposal found')
    raw['search']=dict(master_seed=str(seed),max_candidates=1,exploration_trials=1,
        finalist_trials=1,top_k=1,max_total_trials=2)
    raw['execution']=dict(mode='sequential')
    return raw


class FamiliarDynamicJsonTests(TestCase):
    def test_all_nine_current_offline_sources_round_trip_without_invented_ratings(self):
        sources=(source(*E,wizard=True),book_source(),source(E.COMBATANT))
        wire=generated_familiar_sources_document(sources)
        self.assertEqual(parse_generated_familiar_sources(wire,path='/sources',
            error_type=DynamicEncounterInputError),sources)
        raw=document();raw['search_space']['allowed_familiar_sources']=wire
        validate_dynamic_encounter_document(raw,'request')
        malformed=deepcopy(raw)
        malformed['search_space']['allowed_familiar_sources'][0]['familiar']['facts']['alive']=1
        with self.assertRaises(ValidationError):validate_dynamic_encounter_document(malformed,'request')
        malformed=deepcopy(raw)
        malformed['search_space']['allowed_familiar_sources'][0]['hit_points']=5
        with self.assertRaises(ValidationError):validate_dynamic_encounter_document(malformed,'request')

    def test_forced_source_preflight_rejects_an_impossible_familiar_zone_before_trials(self):
        raw=document()
        familiar=raw['search_space']['allowed_familiar_sources'][0]['familiar']
        familiar['location']=dict(kind='zone',zone_id='not-in-the-actual-scene')
        validate_dynamic_encounter_document(raw,'request')
        with patch('towr.simulation.pc_melee_simulation.run_pc_melee_simulation') as simulate,patch(
                'towr.simulation.pc_melee_process.PcMeleeProcessSession') as processes:
            with self.assertRaisesRegex(DynamicEncounterInputError,'actual scene Zone'):
                parse_dynamic_encounter_request(json.dumps(raw))
            simulate.assert_not_called();processes.assert_not_called()

    def test_real_dynamic_trials_echo_full_sources_and_replay_bound_familiar_identities(self):
        raw=document()
        command=parse_dynamic_encounter_request(json.dumps(raw))
        result=execute_dynamic_encounter(command)
        report=json.loads(encode_dynamic_encounter_result(command,result))
        self.assertEqual(report['source_request'],raw)
        self.assertEqual(report['total_trials'],2)
        self.assertEqual(len(result.explored),1)
        self.assertTrue(all(npc.familiar is not None for npc in result.explored[0].composition))
        candidate=report['explored'][0]
        replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        scenario=replay.request.scenario
        state=prepare_pc_melee_state(scenario)
        self.assertEqual(len(state.familiars),4)  # PC, allied NPC and two actual generated enemies.
        self.assertEqual(len({row.facts.id for row in state.familiars}),4)
        self.assertTrue(grimoire_readable(state,'pc'))
        for npc in scenario.npc_sources:
            actual=npc.definition.generated_components
            self.assertEqual(actual.participant(npc.state.actor_id,side=npc.state.side),npc)
        self.assertEqual(pc_shield_resilience(state,'pc').total,scenario.party[0].pc.resilience.total)
        summary=summarize_pc_melee_simulation(run_pc_melee_simulation(replay.request))
        self.assertEqual(asdict(summary.outcome_counts),candidate['outcomes'])
        self.assertEqual(summary.trials,candidate['trials'])
        self.assertEqual(summary.total_started_round_count/summary.trials,candidate['mean_started_rounds'])


class FamiliarProcessParityTests(TestCase):
    def test_actual_bound_components_and_grimoire_have_the_same_process_summary(self):
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        command=parse_dynamic_encounter_request(json.dumps(document()))
        request=command.request
        familiar=request.space.allowed_familiar_sources[0]
        rng=Random(1)
        composition=tuple(request.space.sample(rng,required_familiar=familiar) for _ in range(2))
        scenario=request.scenario(composition,'test:familiar-process')
        trial=PcMeleeSimulationRequest(scenario,42,1)
        sequential=run_pc_melee_simulation(trial)
        parallel=run_pc_melee_simulation_parallel(trial,workers=2,batch_size=1)
        self.assertEqual(sequential,parallel)
        self.assertEqual(summarize_pc_melee_simulation(sequential),summarize_pc_melee_simulation(parallel))
