"""C53 is an explicit scene source, never a default killing decision."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
import json

from towr.adapters._faith_json import parse_faith_scene_context,faith_scene_context_document
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.minion_defeat_models import NpcDefeatDisposition


class FaithMartyrPolicyTests(TestCase):
    def test_roundtrip_unknown_and_both_scene_outcomes(self):
        empty=FaithSceneContext('gm:martyr',(),())
        self.assertNotIn('martyr_defeat_disposition',faith_scene_context_document(empty))
        for value in (None,NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            source=replace(empty,martyr_defeat_disposition=value)
            wire=faith_scene_context_document(source)
            self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(wire))),source)
        self.assertIsNone(parse_faith_scene_context({**faith_scene_context_document(empty),
            'martyr_defeat_disposition':None}).martyr_defeat_disposition)

    def test_native_wire_and_forged_source_reject_invalid_mortality(self):
        base=FaithSceneContext('gm:martyr',(),())
        for value in ('killed',True,False,1,{},[]):
            with self.subTest(value=value),self.assertRaises(TypeError):
                replace(base,martyr_defeat_disposition=value)
        with self.assertRaises(ValueError):
            replace(base,martyr_defeat_disposition=NpcDefeatDisposition.DISARMED_AND_SURRENDERED)
        for value in (True,False,1,'surrendered','unknown'):
            with self.subTest(value=value),self.assertRaises((TypeError,ValueError)):
                parse_faith_scene_context({**faith_scene_context_document(base),'martyr_defeat_disposition':value})
        bad=deepcopy(base);object.__setattr__(bad,'martyr_defeat_disposition','killed')
        with self.assertRaises(TypeError):faith_scene_context_document(bad)

    def test_current_schema_and_parser_retain_actual_optional_scene_field(self):
        from tests.unit.test_m9_pc_melee_json import document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.adapters.pc_melee_json_schema import validate_pc_melee_simulation_document
        for value in (None,NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            raw=document()
            raw['scenario']['battlefield']=dict(initial_range='close',two_handed_max_range='long',
                faith_context=faith_scene_context_document(FaithSceneContext('gm:martyr',(),(),
                    martyr_defeat_disposition=value)))
            raw['scenario']['facts']['can_leave_zone']=True
            for member in raw['scenario']['party']:
                member['policy']='automatic_combat'
            validate_pc_melee_simulation_document(raw)
            parsed=parse_pc_melee_simulation_request(json.dumps(raw))
            self.assertIs(parsed.request.scenario.battlefield.faith_context.martyr_defeat_disposition,value)
