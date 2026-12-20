"""Current voice JSON, saved sources, real generation and executable replay."""
from copy import deepcopy
from dataclasses import asdict
import json
from random import Random
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_generated_talents_json import talent_request
from tests.integration.test_golden_voice_native import voice_battle
from tests.unit.test_golden_voice_source import voice_source, GOLDEN, MUSIC
from tests.unit.test_generated_npc_talent_generation import space
from towr.adapters._enchanted_item_json import enchanted_items_document
from towr.adapters._golden_voice_json import (
    parse_golden_voice, golden_voice_document, parse_generated_voice_sources, generated_voice_sources_document,
)
from towr.adapters._pc_melee_scenario_json import scenario_document, _plain
from towr.adapters._talent_json import acquired_talents_document, talent_owner_facts_document
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, parse_dynamic_encounter_request, execute_dynamic_encounter,
    encode_dynamic_encounter_result, validate_dynamic_encounter_document,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.generated_voice_sources import GeneratedVoiceSource
from towr.application.dynamic_encounter import _seed
from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10


def document():
    raw = talent_request()
    pc = raw['party'][0]
    pc['characteristics']['fellowship'] = 4
    pc['talents'] = acquired_talents_document(GOLDEN)
    pc['talent_facts'] = talent_owner_facts_document(MUSIC)
    pc['voice'] = golden_voice_document(voice_source(music=True))
    bundle = GeneratedVoiceSource(GOLDEN, voice_source(music=True), MUSIC)
    permitted = space(allowed_talents=(), allowed_voice_sources=(bundle,), fellowship=(4,))
    raw['search_space'] = _plain(asdict(permitted))
    raw['search_space']['enchanted_items']=[enchanted_items_document(row) for row in permitted.enchanted_items]
    raw['search_space']['allowed_voice_sources'] = generated_voice_sources_document((bundle,))
    for seed in range(32):
        rng = Random(_seed(seed, 'proposals', 0))
        rng.randint(1, 1)
        if permitted.sample(rng).voice is not None:
            break
    else:
        raise AssertionError('no deterministic permitted voice proposal found')
    raw['search']['master_seed'] = str(seed)
    return raw


class GoldenVoiceJsonTests(TestCase):
    def test_imitate_only_bundle_without_owner_facts_encodes_nullable_source(self):
        bundle = (GeneratedVoiceSource(GOLDEN, voice_source()),)
        wire = generated_voice_sources_document(bundle)
        self.assertIsNone(wire[0]['talent_facts'])
        self.assertEqual(parse_generated_voice_sources(wire, path='/allowed',
            error_type=DynamicEncounterInputError), bundle)
        raw = document()
        raw['search_space']['allowed_voice_sources'] = wire
        validate_dynamic_encounter_document(raw, 'request')
        parsed = parse_dynamic_encounter_request(json.dumps(raw))
        self.assertEqual(parsed.request.space.allowed_voice_sources, bundle)

    def test_complete_codec_and_pc_ally_enemy_current_schema_roundtrip(self):
        voice = voice_source(music=True)
        self.assertEqual(parse_golden_voice(golden_voice_document(voice), path='/voice',
            error_type=DynamicEncounterInputError), voice)
        self.assertIsNone(parse_golden_voice(None, path='/voice', error_type=DynamicEncounterInputError))
        bundle = (GeneratedVoiceSource(GOLDEN, voice, MUSIC),)
        self.assertEqual(parse_generated_voice_sources(generated_voice_sources_document(bundle),
            path='/allowed', error_type=DynamicEncounterInputError), bundle)
        source = voice_battle(music=True)
        raw = dict(schema_version='1', kind='pc_melee_simulation', request_id='voice:roundtrip',
            ruleset='towr-pg1.4-gmg1.1', scenario=scenario_document(source),
            simulation=dict(master_seed='42', trials=1), execution=dict(mode='sequential'))
        parsed = parse_pc_melee_simulation_request(json.dumps(raw))
        self.assertEqual(parsed.request.scenario, source)

    def test_missing_heard_sample_and_voice_bool_rejected_before_trials(self):
        for change in (dict(heard_sounds=[]), dict(voice_available_confirmed=1)):
            raw = document()
            raw['search_space']['allowed_voice_sources'][0]['voice'].update(change)
            with self.subTest(change=change), patch('towr.simulation.pc_melee_simulation.run_pc_melee_simulation') as simulate:
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(raw))
                simulate.assert_not_called()

    def test_actual_dynamic_trials_echo_full_voice_sources_and_native_replay(self):
        raw = document()
        validate_dynamic_encounter_document(raw, 'request')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command, result))
        self.assertEqual(report['source_request'], raw)
        self.assertEqual(report['total_trials'], 2)
        candidate = report['explored'][0]
        self.assertIsNotNone(candidate['npcs'][0]['voice'])
        self.assertEqual(parse_character_file(json.dumps(candidate['npcs'][0]), 'npc'), candidate['npcs'][0])
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        native = run_pc_melee_scenario(replay.request.scenario, ScriptedD10(()))
        self.assertIsNone(native.unsupported)
        self.assertEqual(native.executed_actions, 2)
        voices = tuple(step.proof for step in native.steps if type(step.proof) is PcGoldenVoiceProof)
        self.assertEqual(len(voices), 4)
        self.assertEqual(native.state.faith_combat_steps, ())
        self.assertEqual(replay.request.scenario.enemies[0].definition.generated_components.voice,
            command.request.space.allowed_voice_sources[0].voice)

