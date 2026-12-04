"""Finite truthful sources and current wire codecs, before any simulation."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_scrutiny_native import scrutiny_source
from tests.support.talent_sources import free_talent
from tests.unit.test_talent_actor_source import npc
from towr.adapters._scrutiny_json import (
    parse_scrutiny, scrutiny_document, parse_generated_scrutiny_sources,
    generated_scrutiny_sources_document,
)
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError as InputError
from towr.application.generated_scrutiny_sources import GeneratedScrutinySource, matches_scrutiny_source
from towr.domain.faith_miracle_patient_models import MiraclePatientSource, MiraclePatientKind
from towr.domain.scrutiny_models import validate_scrutiny_source
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts


class ScrutinySourceTests(TestCase):
    def test_complete_codec_keeps_false_answer_window_and_real_typed_reference(self):
        value = scrutiny_source('subject')
        opportunity = replace(value.opportunities[0], target_id=None,
            target_source=MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,
                True, owner_id='caster', offer_id='birth', reinforcement_id='ally'),
            hearing_required=True, sight_required=False, round_number=3, target_wounds=1)
        value = replace(value, opportunities=(opportunity,))
        wire = scrutiny_document(value)
        self.assertIs(wire['opportunities'][0]['answers'][0]['value'], False)
        self.assertEqual(parse_scrutiny(wire,path='/scrutiny',error_type=InputError),value)
        self.assertIsNone(parse_scrutiny(None,path='/scrutiny',error_type=InputError))
        self.assertIsNone(scrutiny_document(None))

    def test_allowed_source_is_actual_acquisition_and_provenance_not_fixed_statblock(self):
        talent = (free_talent(TalentId.INTENSE_SCRUTINY),)
        source = GeneratedScrutinySource(talent, scrutiny_source('subject'))
        wire = generated_scrutiny_sources_document((source,))
        self.assertIsNone(wire[0]['talent_facts'])
        self.assertEqual(parse_generated_scrutiny_sources(wire,path='/allowed',error_type=InputError), (source,))
        creature = replace(npc(), initiative=3, awareness=4, talents=talent, scrutiny=source.scrutiny)
        self.assertTrue(matches_scrutiny_source(creature,source))
        self.assertFalse(matches_scrutiny_source(replace(creature,scrutiny=None),source))
        with self.assertRaises((ValueError,TypeError)):
            replace(source,talent_facts=TalentOwnerFacts(initiative=3))
        with self.assertRaises((ValueError,TypeError)):
            validate_scrutiny_source((),None,source.scrutiny)

    def test_wire_rejects_missing_truth_and_ambiguous_or_malformed_target_before_trials(self):
        wire = scrutiny_document(scrutiny_source('subject'))
        changes = (
            lambda row: row['answers'][0].update(value=0),
            lambda row: row.update(closely_inspect_confirmed=1),
            lambda row: row.update(target_source=dict(kind='mount_companion',same_side_only=True)),
            lambda row: row.update(question_priority=['unknown_question']),
            lambda row: row.update(answers=[]),
            lambda row: row.update(target_wounds=True),
        )
        for change in changes:
            malformed=deepcopy(wire)
            change(malformed['opportunities'][0])
            with self.subTest(value=malformed), self.assertRaises(InputError):
                parse_scrutiny(malformed,path='/scrutiny',error_type=InputError)
