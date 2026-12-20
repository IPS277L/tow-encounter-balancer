"""The one active Talisman source survives creation, mutation and public JSON1."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from towr.adapters._faith_reinforcement_json import parse_reinforcements, reinforcements_document
from towr.adapters._pc_melee_scenario_json import generated_components_document, scenario_document
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError
from towr.domain.talisman_models import LuckstoneDeclaration, TalismanKind, TalismanSource
from towr.domain.test_models import LuckstoneTiming
from tests.unit.test_faith_miracle_reinforcements import authored, spec
from tests.unit.test_faith_reinforcement_json import validator
from tests.unit.test_generated_inventory_sampling import ChooseCandidate, space


class TalismanSourceJsonTests(TestCase):
    def test_all_talismans_survive_generation_mutation_and_saved_npc(self):
        sources = tuple(TalismanSource(kind, 2 if kind is TalismanKind.LUCKSTONE else 0)
                        for kind in TalismanKind)
        allowed = space(talisman=(None, *sources), weapon_count=(1,))
        for source in sources:
            with self.subTest(source=source):
                npc = replace(allowed, talisman=(source,)).sample(Random(0))
                self.assertEqual(npc.talisman, source)
                self.assertTrue(allowed.contains(npc))
                self.assertFalse(space().contains(npc))
                raw = generated_components_document(npc)
                self.assertEqual(parse_character_file(json.dumps(raw), 'npc'), raw)
                changed = allowed.mutate(npc, ChooseCandidate(lambda value: value.talisman is None))
                self.assertIsNone(changed.talisman)
                sampled = allowed.resample_numeric((npc,), Random(1))
                self.assertEqual(sampled.composition[0].talisman, source)

    def test_dynamic_party_and_native_replay_preserve_initial_sources(self):
        raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        enemy_source = TalismanSource(TalismanKind.LUCKSTONE, 2,
            uses=(LuckstoneDeclaration('r1:generated-npc:1:attack',1,LuckstoneTiming.BEFORE),))
        ally_source = TalismanSource(TalismanKind.LUCKSTONE, 2,
            uses=(LuckstoneDeclaration('r1:ally:attack',1,LuckstoneTiming.AFTER),))
        ally = space(talisman=(ally_source,),weapon_count=(1,)).sample(Random(0))
        raw['npc_allies'] = [dict(actor_id='ally',npc=generated_components_document(ally))]
        raw['party'][0]['equipment']['talisman'] = dict(kind='luckstone', initial_lucky_dice=2,
            uses=[dict(test_id='r1:pc:attack',count=1,timing='after'),
                  dict(test_id='r2:pc:attack',count=3,timing='before',dawn_id='day:two')])
        raw['scene']['environment_boundaries'] = [dict(id='day:two',gm_confirmation_id='gm:dawn',round_number=2,moment='dawn')]
        raw['search_space']['talisman'] = [dict(kind='luckstone',initial_lucky_dice=2,
            uses=[dict(test_id='r1:generated-npc:1:attack',count=1,timing='before')])]
        player = raw['party'][0]
        self.assertEqual(parse_character_file(json.dumps(player), 'player'), player)
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        npc = request.sample_npc(Random(1))
        scenario = request.scenario((npc,), 'talisman-source-roundtrip')
        self.assertEqual(request.party[0].talisman.uses[0].test_id,'r1:pc:attack')
        self.assertEqual(npc.talisman, enemy_source)
        self.assertEqual(request.npc_allies[0].definition.generated_components.talisman, ally_source)
        self.assertEqual(scenario.party[0].talisman.uses[0].test_id,scenario.id+':r1:pc:attack')
        self.assertEqual(scenario.party[0].talisman.uses[1].test_id,scenario.id+':r2:pc:attack')
        self.assertEqual(scenario.party[0].talisman.uses[1].dawn_id,'day:two')
        self.assertEqual(scenario.enemies[0].definition.generated_components.talisman.uses[0].test_id,
            scenario.id+':r1:generated-npc:1:attack')
        self.assertEqual(scenario.npc_allies[0].definition.generated_components.talisman.uses[0].test_id,
            scenario.id+':r1:ally:attack')
        wire = dict(schema_version='1',kind='pc_melee_simulation',request_id=scenario.id,
            ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(scenario),
            simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(wire)).request.scenario, scenario)
        another = request.scenario((npc,), 'dynamic:validate:0')
        self.assertEqual(another.party[0].talisman.uses[0].test_id,'dynamic:validate:0:r1:pc:attack')

    def test_glamourweave_prepares_real_awareness_profiles_from_search_ranges(self):
        raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        raw['search_space'].update(weapon=['sword'],weapon_count=[1],initiative=[2],awareness=[6],
            allowed_talents=[])
        for owner in ('party','space'):
            with self.subTest(owner=owner):
                source = deepcopy(raw)
                talisman = dict(kind='glamourweave')
                if owner=='party':
                    source['party'][0]['equipment']['talisman'] = talisman
                else:
                    source['search_space']['talisman'] = [None,talisman]
                request = parse_dynamic_encounter_request(json.dumps(source)).request
                npc = request.sample_npc(Random(1))
                self.assertEqual((npc.initiative,npc.awareness),(2,6))
                self.assertTrue(request.space.contains(npc))

    def test_dynamic_search_keeps_relative_composition_and_full_replay(self):
        raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        raw['max_rounds'] = 1
        raw['npc_count'] = dict(minimum=1,maximum=1)
        raw['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['search_space'].update(weapon=['sword'],weapon_count=[1],allowed_talents=[],
            talisman=[dict(kind='luckstone',initial_lucky_dice=1,
                uses=[dict(test_id='r1:generated-npc:1:attack',count=1,timing='before')])])
        raw['party'][0]['equipment']['talisman'] = dict(kind='luckstone',initial_lucky_dice=1,
            uses=[dict(test_id='r1:pc:attack',count=1,timing='after')])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        process = parse_dynamic_encounter_request(json.dumps(dict(raw,execution=dict(mode='process',workers=1))))
        parallel = json.loads(encode_dynamic_encounter_result(process,execute_dynamic_encounter(process)))
        for field in ('explored','validations'):
            self.assertEqual(parallel[field],report[field])
        self.assertEqual(report['total_trials'],2)
        for field in ('explored','validations'):
            candidate, = report[field]
            replay = candidate['replay']
            enemy = candidate['npcs'][0]
            self.assertEqual(enemy['talisman']['uses'][0]['test_id'],'r1:generated-npc:1:attack')
            self.assertEqual(replay['scenario']['party'][0]['talisman']['uses'][0]['test_id'],
                replay['scenario']['id']+':r1:pc:attack')
            self.assertEqual(parse_pc_melee_simulation_request(json.dumps(replay)).request.scenario.id,
                replay['scenario']['id'])

    def test_malformed_sources_rejected_before_monte_carlo(self):
        raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        for invalid in (
            [{'kind': 'luckstone'}], {'kind': 'unknown'},
            {'kind': 'luckstone', 'initial_lucky_dice': True},
            {'kind': 'luckstone', 'initial_lucky_dice': 4},
            {'kind': 'glamourweave', 'initial_lucky_dice': 1},
            {'kind': 'runic_passkey', 'unexpected': True},
            {'kind': 'luckstone', 'initial_lucky_dice': 1,
                'uses': [{'test_id': 'a', 'count': 2, 'timing': 'after'}]},
            {'kind': 'luckstone', 'initial_lucky_dice': 3,
                'uses': [{'test_id': 'a', 'count': 1, 'timing': 'after'},
                         {'test_id': 'a', 'count': 1, 'timing': 'before'}]},
            {'kind': 'glamourweave', 'uses': [{'test_id': 'a', 'count': 1, 'timing': 'after'}]},
        ):
            with self.subTest(invalid=invalid):
                changed = deepcopy(raw)
                changed['party'][0]['equipment']['talisman'] = invalid
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(changed))
                with self.assertRaises(DynamicEncounterInputError):
                    parse_character_file(json.dumps(changed['party'][0]), 'player')
        changed = deepcopy(raw)
        changed['party'][0]['equipment']['talisman'] = dict(kind='luckstone',initial_lucky_dice=1,
            uses=[dict(test_id='dynamic:explore:0:r1:pc:attack',count=1,timing='after')])
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(changed))
        for invalid in ([], [None, None], [{'kind':'luckstone'}, {'kind':'luckstone','initial_lucky_dice':0}]):
            changed = deepcopy(raw)
            changed['search_space']['talisman'] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(changed))

    def test_dynamic_checks_dawn_of_every_allowed_source_even_if_not_sampled(self):
        raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        raw['search_space']['talisman'] = [None,dict(kind='luckstone',uses=[
            dict(test_id='r2:generated-npc:1:attack',count=1,timing='before',dawn_id='day:two')])]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['environment_boundaries'] = [dict(id='day:two',gm_confirmation_id='gm:dawn',round_number=2,moment='dawn')]
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        self.assertEqual(request.space.talisman[1].uses[0].dawn_id,'day:two')

    def test_full_arrival_source_and_schema_roundtrip(self):
        talisman = TalismanSource(TalismanKind.OBSIDIAN_LODESTONE)
        source = (spec(npc=replace(authored(), talisman=talisman)),)
        wire = reinforcements_document(source)
        validator().validate(wire)
        loaded = parse_reinforcements(wire,path='/faith/reinforcements',error_type=PcMeleeSimulationInputError)
        self.assertEqual(loaded,source)
        self.assertEqual(loaded[0].npc.talisman,talisman)

    def test_dynamic_daemon_declaration_binds_nested_creature(self):
        from towr.adapters._faith_reinforcement_json import _npc_document
        raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        talisman = TalismanSource(TalismanKind.LUCKSTONE, 2,
            uses=(LuckstoneDeclaration('r1:daemon:attack',1,LuckstoneTiming.AFTER),))
        daemon = replace(authored(),talisman=talisman)
        raw['scene']['daemon_rifts'] = [dict(caster_id='pc',gm_confirmation_id='gm:daemon',
            npc=_npc_document(daemon),zone=0,course='act_immediately',
            profile_defeat_disposition='killed',manifestation_defeat_disposition='killed')]
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        scenario = request.scenario((request.sample_npc(Random(1)),),'dynamic:explore:0')
        self.assertEqual(request.battlefield.daemon_rifts[0].npc.talisman,talisman)
        self.assertEqual(scenario.battlefield.daemon_rifts[0].npc.talisman.uses[0].test_id,
            'dynamic:explore:0:r1:daemon:attack')

    def test_dynamic_miracle_declaration_binds_nested_creature(self):
        raw = json.loads(Path('docs/examples/dynamic/faith.request.json').read_text())
        talisman = TalismanSource(TalismanKind.LUCKSTONE, 2,
            uses=(LuckstoneDeclaration('r1:arrived:attack',1,LuckstoneTiming.AFTER),))
        creature = replace(authored(),talisman=talisman)
        raw['scene']['faith_context']['miracle_offers'] = [dict(id='arrival',gm_confirmation_id='gm:faith-scene',
            deity='taal',timing='own_turn',cost='free',recoveries=[],actor_ids=['pc'],
            reinforcements=reinforcements_document((spec(npc=creature,zone='arena:zone:0'),)))]
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        scenario = request.scenario((request.sample_npc(Random(1)),),'dynamic:explore:0')
        original = request.battlefield.faith_context.miracle_offers[0].reinforcements[0].npc
        compiled = scenario.battlefield.faith_context.miracle_offers[0].reinforcements[0].npc
        self.assertEqual(original.talisman,talisman)
        self.assertEqual(compiled.talisman.uses[0].test_id,'dynamic:explore:0:r1:arrived:attack')
