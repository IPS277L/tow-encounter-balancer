"""Current composed Support/Brute sources in dynamic, saved and replay paths."""
import json
from random import Random
from unittest import TestCase

from tests.integration.test_generated_brutes import brute_request
from towr.adapters._pc_melee_scenario_json import generated_components_document
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import (parse_dynamic_encounter_request,
    execute_dynamic_encounter, encode_dynamic_encounter_result)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel


class GeneratedNpcSupportTests(TestCase):
    def test_allowed_support_sources_are_preserved_on_mutation_and_saved_replay(self):
        raw=brute_request()
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:horde',automatic_help='horde',paragons=True),
            dict(gm_confirmation_id='gm:cool',cooler_heads=True)]
        raw['search_space']['allowed_brute_wound_sources']=[dict(gm_confirmation_id='gm:stone',stone_troll=True,
            stupidity=True,regeneration='troll')]
        # Avoid requiring a separate scene declaration for these passive sources.
        command=parse_dynamic_encounter_request(json.dumps(raw))
        space=command.request.space
        seen=set()
        for seed in range(24):
            npc=space.sample(Random(seed))
            self.assertTrue(space.contains(npc))
            self.assertTrue(space.contains(space.mutate(npc,Random(seed))))
            if npc.support is not None:
                seen.add(npc.support.gm_confirmation_id)
                self.assertEqual(parse_character_file(json.dumps(generated_components_document(npc)),'npc'),
                    generated_components_document(npc))
        self.assertEqual(seen,{'gm:horde','gm:cool'})
        npc=next(row for seed in range(24) if (row:=space.sample(Random(seed))).support is not None)
        raw['npc_allies']=[dict(actor_id='ally',npc=generated_components_document(npc))]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay=parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.support,npc.support)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

    def test_declared_support_keeps_required_generated_position(self):
        raw=brute_request()
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:both',noble_service=True,cooler_heads=True)]
        raw['npc_count']={'minimum':2,'maximum':2}
        raw['scene']['noble_service_links']=[dict(helper_id='generated-npc:1',knight_id='generated-npc:2',gm_confirmation_id='gm:service')]
        raw['scene']['cooler_heads_uses']=[dict(id='cool',actor_id='generated-npc:1',round_number=1,
            target_ids=['generated-npc:2'],gm_confirmation_id='gm:cool')]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        request=command.request
        for seed in range(5):
            npc=request.sample_npc(Random(seed),index=0)
            self.assertTrue(npc.support.noble_service)
            self.assertTrue(npc.support.cooler_heads)
            self.assertIsNotNone(npc.leadership)
        invalid=json.loads(json.dumps(raw))
        invalid['search_space']['allowed_support_sources']=[]
        with self.assertRaises(ValueError):
            parse_dynamic_encounter_request(json.dumps(invalid))

    def test_whistleblower_generation_and_replay_keep_finite_watch(self):
        from tests.integration.test_whistleblower_native import watch_battle
        from towr.adapters._pc_melee_scenario_json import _whistleblower_document
        raw=brute_request()
        raw['search_space'].update(injury_policy=['minion'],wound_limit=[],
            allowed_support_sources=[dict(gm_confirmation_id='gm:watch',whistleblower=True)])
        raw['npc_count']={'minimum':2,'maximum':2}
        from dataclasses import replace
        call=watch_battle().battlefield.whistleblower_calls[0]
        call=replace(call,actor_id='generated-npc:1',reinforcements=tuple(
            replace(row,zone_id='arena:zone:0',close_actor_ids=(raw['party'][0]['actor_id'],)) for row in call.reinforcements))
        raw['scene']['whistleblower_calls']=[_whistleblower_document(call)]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        self.assertTrue(command.request.sample_npc(Random(0),index=0).support.whistleblower)
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay=parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.battlefield.whistleblower_calls,(call,))
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
