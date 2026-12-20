"""C65 common sources survive generation, current JSON and executable replay."""
from copy import deepcopy
from dataclasses import asdict, replace
import json
from random import Random
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_generated_talents_json import talent_request
from tests.integration.test_scrutiny_native import scrutiny_source
from tests.support.talent_sources import paid_talent, free_talent
from tests.unit.test_generated_npc_talent_generation import space
from tests.unit.test_hatred_source import hatred_source
from towr.adapters._enchanted_item_json import enchanted_items_document
from towr.adapters._hatred_json import groups_document, hatred_sources_document
from towr.adapters._pc_melee_scenario_json import _plain, scenario_document
from towr.adapters._scrutiny_json import scrutiny_document, generated_scrutiny_sources_document
from towr.adapters._talent_json import acquired_talents_document
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, parse_dynamic_encounter_request,
    execute_dynamic_encounter, encode_dynamic_encounter_result,
    validate_dynamic_encounter_document,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.generated_scrutiny_sources import GeneratedScrutinySource
from towr.application.dynamic_encounter import _seed
from towr.domain.hatred_models import GroupMembership, HatredGroupKind, validate_group_catalog
from towr.domain.pc_scrutiny_models import PcScrutinyProof
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10


GROUP = (GroupMembership('town-watch', HatredGroupKind.FACTION, 'gm:watch'),)


def document():
    raw = talent_request()
    pc = raw['party'][0]
    pc['characteristics'].update(initiative=4, reason=3, fellowship=4)
    pc['skills'].update(awareness=5, charm=5, willpower=4, leadership=5)
    pc['talents'] = acquired_talents_document((paid_talent(TalentId.INTENSE_SCRUTINY), hatred_source()))
    pc['groups'] = groups_document(GROUP)
    pc['scrutiny'] = scrutiny_document(scrutiny_source('generated-npc:1'))
    source = GeneratedScrutinySource((paid_talent(TalentId.INTENSE_SCRUTINY),), scrutiny_source(pc['actor_id']))
    permitted = space(allowed_talents=(TalentId.HOLD_THE_LINE,),
        allowed_scrutiny_sources=(source,), allowed_hatred_sources=(hatred_source(),),
        allowed_group_sources=(GROUP,), initiative=(4,), fellowship=(4,))
    raw['search_space'] = _plain(asdict(permitted))
    raw['search_space']['enchanted_items']=[enchanted_items_document(row) for row in permitted.enchanted_items]
    raw['search_space']['allowed_scrutiny_sources'] = generated_scrutiny_sources_document((source,))
    raw['search_space']['allowed_hatred_sources'] = hatred_sources_document(permitted.allowed_hatred_sources)
    for seed in range(64):
        rng = Random(_seed(seed, 'proposals', 0))
        rng.randint(1, 1)
        if permitted.sample(rng).scrutiny is not None:
            raw['search']['master_seed'] = str(seed)
            return raw
    raise AssertionError('no deterministic Scrutiny proposal')


class C65TalentSourceTests(TestCase):
    def test_numeric_sampling_keeps_declared_origin_and_compatible_sources(self):
        from tests.unit.test_c26_magic_sources import magic_source
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.talent_models import TalentOwnerFacts
        from towr.domain.pc_mount_models import CombatMount, RiderKind
        source = GeneratedScrutinySource((paid_talent(TalentId.INTENSE_SCRUTINY),),
            scrutiny_source('pc'), TalentOwnerFacts(origin=TalentOrigin.HIGH_ELF))
        permitted = space(allowed_talents=(), allowed_scrutiny_sources=(source,),
            allowed_magic_sources=(magic_source(origin='dwarf', free=True),),
            initiative=(4,), mount=(CombatMount.PEGASUS,), rider_kind=(RiderKind.HUMAN, RiderKind.ELF))
        for seed in range(12):
            actor = permitted.sample(Random(seed), required_scrutiny=source)
            self.assertIsNone(actor.wizard)
            self.assertIs(actor.rider_kind, RiderKind.ELF)
            self.assertTrue(permitted.contains(actor))

    def test_authored_arrival_preserves_group_acquisition_and_truth_sources(self):
        from tests.unit.test_faith_miracle_reinforcements import authored
        from towr.adapters._faith_reinforcement_json import _npc, _npc_document
        from towr.domain.talent_models import TalentOwnerFacts
        source = authored()
        source = replace(source, definition=replace(source.definition,
            talents=(paid_talent(TalentId.INTENSE_SCRUTINY), free_talent(TalentId.HOLD_THE_LINE), hatred_source()),
            groups=GROUP, scrutiny=scrutiny_source('pc'),talent_facts=TalentOwnerFacts(initiative=4)))
        wire = _npc_document(source)
        self.assertEqual(_npc(wire, path='/arrival', error_type=DynamicEncounterInputError), source)
        from tests.unit.test_faith_reinforcement_json import validator
        from tests.unit.test_faith_miracle_reinforcements import spec
        from towr.adapters._faith_reinforcement_json import reinforcements_document
        validator().validate(reinforcements_document((spec(npc=source),)))

    def test_paid_requirements_and_free_creation_provenance(self):
        for funding in (paid_talent, free_talent):
            source = GeneratedScrutinySource((funding(TalentId.INTENSE_SCRUTINY),), scrutiny_source('pc'))
            permitted = space(allowed_talents=(TalentId.HOLD_THE_LINE,),
                allowed_scrutiny_sources=(source,), initiative=(3, 4), fellowship=(3, 4))
            seen = set()
            for seed in range(24):
                actor = permitted.sample(Random(seed))
                self.assertTrue(permitted.contains(actor))
                self.assertTrue(permitted.contains(permitted.mutate(actor, Random(seed))))
                if actor.scrutiny is not None:
                    seen.add(actor.initiative)
                    if funding is paid_talent:
                        self.assertGreaterEqual(actor.initiative, 4)
                if any(row.id is TalentId.HOLD_THE_LINE for row in actor.talents):
                    self.assertGreaterEqual(actor.fellowship, 4)
                    self.assertIsNotNone(actor.leadership)
            self.assertTrue(seen)
            if funding is free_talent:
                self.assertIn(3, seen)

    def test_hatred_group_and_scrutiny_are_real_generated_components(self):
        raw = document()
        command = parse_dynamic_encounter_request(json.dumps(raw))
        source = command.request.space
        seen = set()
        for seed in range(24):
            actor = command.request.sample_npc(Random(seed))
            self.assertTrue(source.contains(actor))
            self.assertEqual(actor.participant('actual').definition.groups, actor.groups)
            seen.update(t.id for t in actor.talents)
            if actor.scrutiny is not None:
                spoof = deepcopy(actor)
                object.__setattr__(spoof, 'scrutiny', replace(actor.scrutiny, gm_confirmation_id='other'))
                self.assertFalse(source.contains(spoof))
        self.assertTrue({TalentId.HATRED, TalentId.HOLD_THE_LINE, TalentId.INTENSE_SCRUTINY} <= seen)

    def test_character_files_and_current_native_json_keep_complete_sources(self):
        raw = document()
        self.assertEqual(parse_character_file(json.dumps(raw['party'][0]), 'player'), raw['party'][0])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        scenario = command.request.scenario((command.request.sample_npc(Random(0)),), 'c65:source')
        wire = dict(schema_version='1', kind='pc_melee_simulation', request_id='c65:source',
            ruleset=raw['ruleset'], scenario=scenario_document(scenario),
            simulation=dict(master_seed='42', trials=1), execution=dict(mode='sequential'))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(wire)).request.scenario, scenario)

    def test_invalid_facts_are_rejected_before_trials(self):
        for change in ('unknown-target', 'false-group-kind', 'missing-willpower', 'bool-charm', 'bare-scrutiny'):
            raw = document()
            if change == 'unknown-target':
                raw['party'][0]['scrutiny']['opportunities'][0]['target_id'] = 'future:invented'
            elif change == 'false-group-kind':
                raw['party'][0]['groups'][0]['kind'] = 'region'
            elif change == 'missing-willpower':
                del raw['party'][0]['skills']['willpower']
            elif change == 'bool-charm':
                raw['party'][0]['skills']['charm'] = True
            else:
                raw['search_space']['allowed_talents'] = ['intense_scrutiny']
            with self.subTest(change=change), patch('towr.simulation.pc_melee_simulation.run_pc_melee_simulation') as trial:
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(raw))
                trial.assert_not_called()

    def test_optional_target_slot_is_inert_when_missing_without_source_rewrite(self):
        raw = document()
        raw['npc_count']['maximum'] = 2
        raw['party'][0]['scrutiny']['opportunities'][0]['target_id'] = 'generated-npc:2'
        command = parse_dynamic_encounter_request(json.dumps(raw))
        scenario = command.request.scenario((command.request.sample_npc(Random(0)),), 'c65:conditional')
        self.assertEqual(scenario.party[0].scrutiny, command.request.party[0].scrutiny)
        self.assertEqual(scenario.party[0].scrutiny.opportunities[0].target_id, 'generated-npc:2')

    def test_actual_search_exports_sources_and_replay_uses_real_questions(self):
        raw = document()
        validate_dynamic_encounter_document(raw, 'request')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command, result))
        self.assertEqual(report['source_request'], raw)
        self.assertEqual(report['total_trials'], 2)
        candidate = report['explored'][0]
        self.assertEqual(parse_character_file(json.dumps(candidate['npcs'][0]), 'npc'), candidate['npcs'][0])
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        native = run_pc_melee_scenario(replay.request.scenario, ScriptedD10((10,) * 40))
        self.assertIsNone(native.unsupported)
        questions = tuple(step.proof for step in native.steps if type(step.proof) is PcScrutinyProof)
        self.assertEqual(len(questions), 2)
        self.assertEqual(native.executed_actions, 2)
        self.assertEqual(native.state.faith_combat_steps, ())
        self.assertEqual(report['resolved_search_space']['allowed_scrutiny_sources'], raw['search_space']['allowed_scrutiny_sources'])

    def test_process_search_matches_indexed_sequential_with_new_sources(self):
        raw = document()
        raw['execution'] = dict(mode='sequential')
        sequential = execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw)))
        raw['execution'] = dict(mode='process', workers=2)
        parallel = execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw)))
        self.assertEqual(parallel, sequential)

