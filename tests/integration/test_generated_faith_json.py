"""Offline current JSON1 Faith-source round trips; no combat or search run."""
from copy import deepcopy
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from jsonschema import ValidationError
from tests.unit.test_generated_faith_sources import faith_source
from towr.adapters._generated_faith_json import parse_generated_faith_sources, generated_faith_sources_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, parse_dynamic_encounter_request, validate_dynamic_encounter_document,
)
from towr.domain.talent_models import DeityId


def document(sources=()):
    raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text(encoding='utf-8'))
    raw['search_space']['allowed_faith_sources'] = generated_faith_sources_document(sources)
    raw['npc_count'] = {'minimum':1, 'maximum':1}
    return raw


class GeneratedFaithJsonTests(TestCase):
    def test_all_deities_round_trip_actual_phase_trials_and_current_gm_facts(self):
        sources = tuple(faith_source(deity) for deity in DeityId)
        wire = generated_faith_sources_document(sources)
        restored = parse_generated_faith_sources(wire, path='/search_space/allowed_faith_sources',
            error_type=DynamicEncounterInputError)
        self.assertEqual(restored, sources)
        for source, raw in zip(sources, wire):
            self.assertEqual(raw['talents'][0]['acquisitions'][0]['choice']['deity'], source.talents[0].acquisitions[0].choice.deity.value)
            self.assertTrue(all(item['devotion_confirmed'] for item in raw['talents'][0]['acquisitions']))
        validate_dynamic_encounter_document(document(sources), 'request')

    def test_optional_empty_sources_do_not_grant_faith_or_change_existing_command(self):
        raw = document()
        explicit = parse_dynamic_encounter_request(json.dumps(raw))
        del raw['search_space']['allowed_faith_sources']
        implicit = parse_dynamic_encounter_request(json.dumps(raw))
        self.assertEqual(explicit.request.space, implicit.request.space)
        self.assertEqual(explicit.request.space.allowed_faith_sources, ())

    def test_missing_prayer_profiles_are_rejected_before_trials_or_processes(self):
        raw = document((faith_source(),))
        validate_dynamic_encounter_document(raw, 'request')
        with patch('towr.simulation.pc_melee_simulation.run_pc_melee_simulation') as simulate, patch(
                'towr.simulation.pc_melee_process.PcMeleeProcessSession') as processes:
            with self.assertRaisesRegex(DynamicEncounterInputError, 'Hoarfrost.*willpower'):
                parse_dynamic_encounter_request(json.dumps(raw))
            simulate.assert_not_called()
            processes.assert_not_called()

    def test_current_offline_refs_reject_wrong_god_nonfaith_acquisition_and_unknown_fields(self):
        original = document((faith_source(),))
        for mutation in (
            lambda row: row['talents'][0]['acquisitions'][0]['choice'].update(deity='invented-god'),
            lambda row: row['talents'][0].update(id='wizard'),
            lambda row: row.update(extra=True),
            lambda row: row.update(faith=None),
        ):
            raw = deepcopy(original)
            mutation(raw['search_space']['allowed_faith_sources'][0])
            with self.assertRaises(ValidationError):
                validate_dynamic_encounter_document(raw, 'request')

    def test_semantic_missing_origin_trials_and_resource_history_are_not_repaired(self):
        original = generated_faith_sources_document((faith_source(),))
        for mutation in (
            lambda row: row['talent_facts'].update(origin=None),
            lambda row: row['talents'][0]['acquisitions'][1].update(devotion_confirmed=False),
            lambda row: row['faith'].update(miracles_spent=2),
            lambda row: row['talent_facts'].update(can_cast_spells=True),
            lambda row: row['faith'].update(strictures_observed=1),
        ):
            wire = deepcopy(original)
            mutation(wire[0])
            with self.assertRaises(DynamicEncounterInputError):
                parse_generated_faith_sources(wire, path='/allowed_faith_sources', error_type=DynamicEncounterInputError)
        self.assertEqual(original, generated_faith_sources_document((faith_source(),)))
