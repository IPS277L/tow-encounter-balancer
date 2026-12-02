"""C51/C52 scene facts do not preassign future bodies or Portal transitions."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from enum import Enum
import json
import pickle
from unittest import TestCase

from jsonschema import ValidationError

from tests.unit.test_m9_pc_melee_json import document
from towr.adapters._faith_json import faith_scene_context_document, parse_faith_scene_context
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.pc_melee_json import parse_pc_melee_balance_request, parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_schema import (
    _validator, validate_pc_melee_balance_document, validate_pc_melee_simulation_document,
)
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.minion_defeat_models import NpcDefeatDisposition


class OtherDisposition(str, Enum):
    KILLED = 'killed'


def context(disposition=None, *, arrival=False):
    return FaithSceneContext('gm:actual-scene', (), (), summon_defeat_disposition=disposition,
        summon_arrival_same_portal_side_confirmed=arrival)


class FaithSummonDefeatPolicyTests(TestCase):
    def test_arrival_confirmation_defaults_false_and_roundtrips_only_explicit_true(self):
        field = 'summon_arrival_same_portal_side_confirmed'
        wire = faith_scene_context_document(context())
        self.assertNotIn(field, wire)
        self.assertIs(parse_faith_scene_context(wire).summon_arrival_same_portal_side_confirmed, False)
        for value in (False, True):
            source = context(NpcDefeatDisposition.KNOCKED_OUT, arrival=value)
            actual = parse_faith_scene_context({**wire, field: value})
            self.assertIs(actual.summon_arrival_same_portal_side_confirmed, value)
            encoded = faith_scene_context_document(source)
            self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(encoded))), source)
            self.assertIs(encoded.get(field, False), value)
            self.assertEqual(encoded['gm_confirmation_id'], source.gm_confirmation_id)
            self.assertEqual(pickle.loads(pickle.dumps(source)), source)

    def test_arrival_confirmation_rejects_null_numeric_strings_and_forged_source(self):
        field = 'summon_arrival_same_portal_side_confirmed'
        wire = faith_scene_context_document(context())
        validator = _validator('request').evolve(
            schema={'$ref': 'urn:towr:pc-melee:common:1#/$defs/faith_scene_context'})
        for value in (False, True):
            validator.validate({**wire, field: value})
        for value in (None, 0, 1, 'true', 'false', [], {}, OtherDisposition.KILLED):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    context(arrival=value)
                with self.assertRaises(TypeError):
                    parse_faith_scene_context({**wire, field: value})
                with self.assertRaises(ValidationError):
                    validator.validate({**wire, field: value})
                forged = deepcopy(context(arrival=True))
                object.__setattr__(forged, field, value)
                with self.assertRaises(TypeError):
                    faith_scene_context_document(forged)
                with self.assertRaises(TypeError):
                    forged.validate_actors(())

    def test_exact_scene_source_roundtrips_both_allowed_dispositions(self):
        for disposition in (NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                source = context(disposition)
                source.validate_actors(())
                wire = faith_scene_context_document(source)
                self.assertEqual(wire['summon_defeat_disposition'], disposition.value)
                self.assertEqual(wire['gm_confirmation_id'], source.gm_confirmation_id)
                actual = parse_faith_scene_context(json.loads(json.dumps(wire)))
                self.assertEqual(actual, source)
                self.assertIs(actual.summon_defeat_disposition, disposition)
                self.assertEqual(pickle.loads(pickle.dumps(source)), source)
                self.assertNotIn('actor_id', wire)
                self.assertNotIn('defeat_decisions', wire)
                with self.assertRaises(FrozenInstanceError):
                    source.summon_defeat_disposition = None

    def test_missing_and_null_remain_unknown_without_implicit_kill(self):
        wire = {'gm_confirmation_id': 'gm:actual-scene', 'consciousness': [], 'terminal_wounds': []}
        self.assertIsNone(context().summon_defeat_disposition)
        self.assertEqual(parse_faith_scene_context(wire), context())
        self.assertIsNone(parse_faith_scene_context({**wire, 'summon_defeat_disposition': None}).summon_defeat_disposition)
        self.assertNotIn('summon_defeat_disposition', faith_scene_context_document(context()))
        self.assertIsNone(parse_faith_scene_context(None))

    def test_native_source_rejects_surrender_strings_boolean_aliases_and_wrong_enum(self):
        for disposition in ('killed', 'knocked_out', True, False, 0, 1, OtherDisposition.KILLED, {}, []):
            with self.subTest(disposition=disposition), self.assertRaises(TypeError):
                context(disposition)
        with self.assertRaises(ValueError):
            context(NpcDefeatDisposition.DISARMED_AND_SURRENDERED)
        with self.assertRaises(TypeError):
            FaithSceneContext('gm', (), (), (), (), None, (), (), None, NpcDefeatDisposition.KILLED)
        for confirmation in (True, None, '', ' '):
            with self.subTest(confirmation=confirmation), self.assertRaises(TypeError):
                replace(context(NpcDefeatDisposition.KILLED), gm_confirmation_id=confirmation)

    def test_codec_rejects_non_wire_types_unknown_disposition_and_forged_source(self):
        wire = faith_scene_context_document(context())
        for disposition in (True, False, 0, 1, {}, [], OtherDisposition.KILLED, NpcDefeatDisposition.KILLED):
            with self.subTest(disposition=disposition), self.assertRaises(TypeError):
                parse_faith_scene_context({**wire, 'summon_defeat_disposition': disposition})
        for disposition in ('disarmed_and_surrendered', 'surrendered', 'KILLED', 'unknown', ''):
            with self.subTest(disposition=disposition), self.assertRaises(ValueError):
                parse_faith_scene_context({**wire, 'summon_defeat_disposition': disposition})
        with self.assertRaises(TypeError):
            faith_scene_context_document(wire)
        for disposition in ('killed', True, NpcDefeatDisposition.DISARMED_AND_SURRENDERED):
            forged = deepcopy(context(NpcDefeatDisposition.KILLED))
            object.__setattr__(forged, 'summon_defeat_disposition', disposition)
            with self.subTest(disposition=disposition):
                with self.assertRaises((TypeError, ValueError)):
                    faith_scene_context_document(forged)
                with self.assertRaises((TypeError, ValueError)):
                    forged.validate_actors(())

    def test_offline_current_schema_accepts_only_null_killed_and_knocked_out(self):
        validator = _validator('request').evolve(
            schema={'$ref': 'urn:towr:pc-melee:common:1#/$defs/faith_scene_context'})
        wire = faith_scene_context_document(context())
        validator.validate(wire)
        for disposition in (None, 'killed', 'knocked_out'):
            validator.validate({**wire, 'summon_defeat_disposition': disposition})
        for disposition in (True, False, 0, 1, [], {}, '', 'unknown', 'disarmed_and_surrendered'):
            with self.subTest(disposition=disposition), self.assertRaises(ValidationError):
                validator.validate({**wire, 'summon_defeat_disposition': disposition})
        with self.assertRaises(ValidationError):
            validator.validate({**wire, 'summon_defeat_disposition': 'killed', 'gm_confirmation_id': None})

    def test_current_json1_simulation_and_balance_preserve_the_scene_fact(self):
        for balance in (False, True):
            for disposition in (NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
                with self.subTest(balance=balance, disposition=disposition):
                    raw = document(balance=balance)
                    key = 'template' if balance else 'scenario'
                    raw[key]['battlefield'] = dict(initial_range='close', two_handed_max_range='long',
                        faith_context=faith_scene_context_document(context(disposition, arrival=True)))
                    raw[key]['facts']['can_leave_zone'] = True
                    for member in raw[key]['party']:
                        member['policy'] = 'automatic_combat'
                    if balance:
                        raw['generation']['facts'] = deepcopy(raw[key]['facts'])
                    validate = validate_pc_melee_balance_document if balance else validate_pc_melee_simulation_document
                    parse = parse_pc_melee_balance_request if balance else parse_pc_melee_simulation_request
                    validate(raw)
                    command = parse(json.dumps(raw))
                    source = command.request.template if balance else command.request.scenario
                    self.assertIs(source.battlefield.faith_context.summon_defeat_disposition, disposition)
                    self.assertIs(source.battlefield.faith_context.summon_arrival_same_portal_side_confirmed, True)
                    echoed = scenario_document(source)['battlefield']['faith_context']
                    self.assertEqual(echoed, raw[key]['battlefield']['faith_context'])
                    self.assertEqual(raw['schema_version'], '1')
