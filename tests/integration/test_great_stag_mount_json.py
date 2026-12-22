"""Current JSON1 admits Great Stag for PC, allied/generated NPC and replay."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_armour_json import request_document
from tests.unit.test_generated_armour import fixed_space
from towr.adapters._pc_melee_scenario_json import (
    generated_components_document,npc_allies_document,scenario_document,
)
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError,parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_mount_models import CombatMount,RiderKind,mount_resilience_bonus
from towr.domain.turn_models import CombatSide


def document():
    raw=request_document()
    raw['party'][0].update(mount='great_stag',rider_kind='elf')
    raw['search_space'].update(weapon_count=[1],initial_loaded=[True],mount=['great_stag'],
        rider_kind=['human','elf'],barding=[False])
    npc=fixed_space(mount=(CombatMount.GREAT_STAG,),rider_kind=(RiderKind.HUMAN,)).sample(Random(1))
    raw['npc_allies']=npc_allies_document((npc.participant('actual:ally',side=CombatSide.PLAYERS_AND_ALLIES),))
    return raw


class GreatStagJsonTests(TestCase):
    def test_complete_source_survives_dynamic_admission_native_replay_and_character_files(self):
        raw=document()
        command=parse_dynamic_encounter_request(json.dumps(raw))
        enemy=command.request.space.sample(Random(4))
        self.assertIs(enemy.mount,CombatMount.GREAT_STAG)
        self.assertTrue(command.request.space.contains(enemy))
        source=command.request.scenario((enemy,),'great-stag:source')
        state=initial_pc_melee_state(source)
        self.assertEqual(tuple(row.rider_id for row in state.companions),('pc','generated-npc:1','actual:ally'))
        self.assertEqual(tuple(row.snapshot.state.side for row in state.companions),
            (CombatSide.PLAYERS_AND_ALLIES,CombatSide.OPPOSITION,CombatSide.PLAYERS_AND_ALLIES))
        self.assertTrue(all(tuple(attack.id for attack in row.snapshot.definition.attacks)==('antlers','trample')
            for row in state.companions))
        self.assertEqual(mount_resilience_bonus(state,'pc'),2)
        self.assertEqual(parse_character_file(json.dumps(raw['party'][0]),'player'),raw['party'][0])
        npc=generated_components_document(enemy)
        self.assertEqual(parse_character_file(json.dumps(npc),'npc'),npc)
        replay=dict(schema_version='1',kind='pc_melee_simulation',request_id='great-stag:source',
            ruleset=raw['ruleset'],scenario=scenario_document(source),simulation=dict(master_seed='42',trials=1),
            execution=dict(mode='sequential'))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(replay)).request.scenario,source)

    def test_barding_may_be_carried_but_not_worn_by_stag_in_either_family(self):
        from towr.adapters.pc_melee_json_errors import PcMeleeInputError
        raw = document()
        player = raw['party'][0]
        item = dict(id='horse-armour', kind='barding', location='carried')
        player['equipment']['armour'].append(item)
        self.assertEqual(parse_character_file(json.dumps(player), 'player'), player)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        enemy = command.request.space.sample(Random(4))
        source = command.request.scenario((enemy,), 'great-stag:source')
        scenario = scenario_document(source)
        scenario['party'][0]['armour']['barding'] = True
        replay = dict(schema_version='1', kind='pc_melee_simulation', request_id='great-stag:source',
            ruleset=raw['ruleset'], scenario=scenario, simulation=dict(master_seed='42', trials=1),
            execution=dict(mode='sequential'))
        with self.assertRaises(PcMeleeInputError):
            parse_pc_melee_simulation_request(json.dumps(replay))
        item['location'] = 'worn'
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(player), 'player')
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        raw = document()
        raw['npc_allies'][0]['npc']['armour']['barding'] = True
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(raw['npc_allies'][0]['npc']), 'npc')
        raw = document()
        raw['search_space']['barding'] = [False, True]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_missing_other_or_unknown_rider_sources_fail_before_a_trial(self):
        original=document()
        for rider in (None,'other','unknown'):
            for owner in ('pc','generated','ally'):
                raw=deepcopy(original)
                if owner=='pc':raw['party'][0]['rider_kind']=rider
                elif owner=='generated':raw['search_space']['rider_kind']=[rider]
                else:raw['npc_allies'][0]['npc']['rider_kind']=rider
                with self.subTest(rider=rider,owner=owner),self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(raw))

    def test_unused_stag_is_not_inserted_into_default_proposal_draws(self):
        from towr.application.dynamic_encounter import NpcSearchSpace
        self.assertEqual(NpcSearchSpace().mount,(None,))
        plain=request_document()
        plain['search_space']['weapon_count']=[1]
        plain['search_space']['initial_loaded']=[True]
        command=parse_dynamic_encounter_request(json.dumps(plain))
        self.assertNotIn(CombatMount.GREAT_STAG,command.request.space.mount)
