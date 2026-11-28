"""Current Faith facts bind to actual owners without opening unfinished Faith."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.unit.test_talent_actor_source import player,npc
from tests.unit.test_faith_sources import faith_talents
from towr.adapters._faith_json import faith_battle_source_document
from towr.adapters._pc_melee_scenario_json import (
    scenario_document,generated_components_document,parse_generated_components,
)
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request,DynamicEncounterInputError
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.domain.faith_battle_source_models import FaithBattleSource,validate_faith_battle_source
from towr.domain.talent_actor_models import validate_pc_talent_execution,validate_generated_talent_execution
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts


SOURCE=FaithBattleSource('gm:faith:current',True,0)
FACTS=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN)


def pc_document():
    return dict(schema_version='1',kind='pc_melee_simulation',request_id='faith:binding',
        ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(make_pc_melee_scenario(max_rounds=1)),
        simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))


def dynamic_document():
    return json.loads(Path('docs/examples/dynamic/talents.request.json').read_text(encoding='utf-8'))


class FaithOwnerBindingTests(TestCase):
    def test_absent_or_explicit_null_faith_keeps_existing_owners_admitted(self):
        self.assertIsNone(player().faith)
        self.assertIsNone(npc().faith)
        self.assertIsNone(replace(player(),faith=None).faith)
        self.assertIsNone(replace(npc(),faith=None).faith)
        raw=pc_document();raw['scenario']['party'][0]['faith']=None
        command=parse_pc_melee_simulation_request(json.dumps(raw))
        self.assertIsNone(command.request.scenario.party[0].faith)
        generated=generated_components_document(npc());generated['faith']=None
        self.assertIsNone(parse_generated_components(generated,path_prefix='/npc',error_type=PcMeleeInputError).faith)
        dynamic=dynamic_document();dynamic['party'][0]['faith']=None
        self.assertIsNone(parse_dynamic_encounter_request(json.dumps(dynamic)).request.party[0].faith)

    def test_source_without_acquisition_is_rejected_on_both_actual_owner_models(self):
        for owner in (player(),npc()):
            with self.subTest(owner=type(owner).__name__),self.assertRaisesRegex(ValueError,'actual acquired Faith'):
                replace(owner,faith=SOURCE)

    def test_legitimate_faith_stays_closed_until_all_its_owners_are_connected(self):
        talents=faith_talents(1)
        access=validate_faith_battle_source(talents,SOURCE,owner_facts=FACTS)
        self.assertTrue(access.has_favour)
        for owner in (player(),npc()):
            with self.subTest(owner=type(owner).__name__),self.assertRaisesRegex(ValueError,'execution is not connected: faith'):
                description=replace(owner,talents=talents,talent_facts=FACTS,faith=SOURCE)
                self.assertEqual(description.faith,SOURCE)
                (validate_pc_talent_execution if hasattr(owner,'pc') else validate_generated_talent_execution)(description)
        for owner in (player(),npc()):
            with self.subTest(owner=type(owner).__name__),self.assertRaisesRegex(TypeError,'explicit current FaithBattleSource'):
                replace(owner,talents=talents,talent_facts=FACTS,faith=None)

    def test_current_facts_cannot_replace_the_actual_paid_owner_facts(self):
        talents=faith_talents(1)
        for owner in (player(),npc()):
            with self.subTest(owner=type(owner).__name__),self.assertRaisesRegex(ValueError,'Requirements'):
                replace(owner,talents=talents,faith=SOURCE)

    def test_encoders_omit_unused_faith_and_preserve_existing_source_shapes(self):
        raw=pc_document()
        self.assertNotIn('faith',raw['scenario']['party'][0])
        self.assertNotIn('faith',generated_components_document(npc()))
        source=make_pc_melee_scenario(max_rounds=1)
        self.assertEqual(scenario_document(parse_pc_melee_simulation_request(json.dumps(raw)).request.scenario),
            scenario_document(source))
        self.assertEqual(generated_components_document(parse_generated_components(generated_components_document(npc()),
            path_prefix='/npc',error_type=PcMeleeInputError)),generated_components_document(npc()))

    def test_malformed_objects_retain_their_pc_npc_and_dynamic_paths(self):
        valid=faith_battle_source_document(SOURCE)
        for value in ('faith',dict(valid,strictures_observed=1),dict(valid,miracles_spent=-1),
                dict(valid,deity='ulric'),{'gm_confirmation_id':'gm'}):
            with self.subTest(role='PC',value=value):
                raw=pc_document();raw['scenario']['party'][0]['faith']=deepcopy(value)
                with self.assertRaises(PcMeleeInputError) as caught:parse_pc_melee_simulation_request(json.dumps(raw))
                self.assertIn('/scenario/party/0/faith',caught.exception.path)
            with self.subTest(role='NPC',value=value):
                raw=generated_components_document(npc());raw['faith']=deepcopy(value)
                with self.assertRaises(PcMeleeInputError) as caught:
                    parse_generated_components(raw,path_prefix='/npc',error_type=PcMeleeInputError)
                self.assertEqual(caught.exception.path,'/npc/faith')
            with self.subTest(role='dynamic',value=value):
                raw=dynamic_document();raw['party'][0]['faith']=deepcopy(value)
                with self.assertRaises(DynamicEncounterInputError) as caught:parse_dynamic_encounter_request(json.dumps(raw))
                self.assertIn('/party/0/faith',caught.exception.path)

    def test_valid_but_unowned_faith_reaches_actual_source_validation_in_json(self):
        raw=pc_document();raw['scenario']['party'][0]['faith']=faith_battle_source_document(SOURCE)
        with self.assertRaisesRegex(PcMeleeInputError,'actual acquired Faith'):
            parse_pc_melee_simulation_request(json.dumps(raw))
        raw=dynamic_document();raw['party'][0]['faith']=faith_battle_source_document(SOURCE)
        with self.assertRaisesRegex(DynamicEncounterInputError,'actual acquired Faith'):
            parse_dynamic_encounter_request(json.dumps(raw))
