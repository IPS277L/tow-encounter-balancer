"""Current C66 sources: independent generation, saved actors and real replay."""
from copy import deepcopy
from dataclasses import asdict, replace
import json
from random import Random
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_generated_talents_json import talent_request
from tests.support.perception_sources import perception_source
from tests.support.talent_sources import paid_talent, free_talent
from tests.unit.test_generated_npc_talent_generation import space
from towr.adapters._enchanted_item_json import enchanted_items_document
from towr.adapters._ingestion_json import toxin_exposures_document
from towr.adapters._pc_melee_scenario_json import _plain, scenario_document
from towr.adapters._perception_json import perception_document, generated_perception_sources_document
from towr.adapters._talent_json import acquired_talents_document, talent_owner_facts_document
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, parse_dynamic_encounter_request, execute_dynamic_encounter,
    encode_dynamic_encounter_result,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.application.generated_perception_sources import GeneratedPerceptionSource
from towr.domain.ingestion_models import ToxinExposure, ToxinExposurePhase
from towr.domain.condition_models import Condition
from towr.domain.iron_gut_models import IngestionKind
from towr.domain.perception_models import PerceptionKind, PerceptionCost
from towr.domain.pc_ingestion_models import PcIngestionProof
from towr.domain.pc_perception_models import PcPerceptionProof
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10


def document():
    raw = talent_request()
    member = raw['party'][0]
    member['characteristics'].update(initiative=4, agility=5)
    member['skills'].update(awareness=5, stealth=4)
    member['talents'] = acquired_talents_document(tuple(paid_talent(t) for t in
        (TalentId.INTERCEPTOR, TalentId.IRON_GUT, TalentId.KEEN_EYED)))
    member['talent_facts'] = talent_owner_facts_document(TalentOwnerFacts(origin=TalentOrigin.HUMAN))
    member['perception'] = perception_document(perception_source('generated-npc:1',
        kind=PerceptionKind.LIP_READING, cost=PerceptionCost.INCIDENTAL,
        opposed=False, test_required=False))
    bundle = GeneratedPerceptionSource((paid_talent(TalentId.KEEN_EYED),),
        perception_source(member['actor_id'], kind=PerceptionKind.LIP_READING,
            cost=PerceptionCost.INCIDENTAL, opposed=False, test_required=False))
    permitted = space(allowed_talents=(TalentId.INTERCEPTOR, TalentId.IRON_GUT, TalentId.KEEN_EYED),
        allowed_perception_sources=(bundle,), allowed_origins=(TalentOrigin.HUMAN,),
        agility=(5,), initiative=(4,))
    raw['search_space'] = _plain(asdict(permitted))
    raw['search_space']['enchanted_items']=[enchanted_items_document(row) for row in permitted.enchanted_items]
    raw['search_space']['allowed_perception_sources'] = generated_perception_sources_document((bundle,))
    exposure = ToxinExposure('actual:dose', 'gm:actual-dose', 1, ToxinExposurePhase.BEFORE_TURN,
        member['actor_id'], member['actor_id'], IngestionKind.INGESTED_POISON,
        Skill.ENDURANCE, 1, False, (Condition.BURDENED,))
    raw['scene']['toxin_exposures'] = toxin_exposures_document((exposure,))
    for seed in range(64):
        rng = Random(_seed(seed, 'proposals', 0)); rng.randint(1, 1)
        if permitted.sample(rng).perception is not None:
            raw['search']['master_seed'] = str(seed)
            return raw
    raise AssertionError('no deterministic permitted sight proposal')


class C66SourceJsonTests(TestCase):
    def test_paid_scrutiny_and_free_keen_keep_the_stricter_shared_initiative(self):
        from tests.integration.test_scrutiny_native import scrutiny_source
        from towr.application.generated_scrutiny_sources import GeneratedScrutinySource
        study = GeneratedScrutinySource((paid_talent(TalentId.INTENSE_SCRUTINY),), scrutiny_source('pc'))
        sight = GeneratedPerceptionSource((free_talent(TalentId.KEEN_EYED),), perception_source('pc'))
        permitted = space(allowed_talents=(), allowed_scrutiny_sources=(study,),
            allowed_perception_sources=(sight,), initiative=(3, 4))
        for seed in range(12):
            actor = permitted.sample(Random(seed), required_scrutiny=study, required_perception=sight)
            self.assertEqual(actor.initiative, 4)
            self.assertTrue(permitted.contains(actor))

    def test_paid_and_creation_keen_sources_keep_real_numeric_requirements(self):
        for acquire in (paid_talent, free_talent):
            source = GeneratedPerceptionSource((acquire(TalentId.KEEN_EYED),), perception_source('pc'))
            permitted = space(allowed_talents=(TalentId.INTERCEPTOR, TalentId.IRON_GUT, TalentId.KEEN_EYED),
                allowed_perception_sources=(source,), allowed_origins=(TalentOrigin.HUMAN,),
                initiative=(3, 4), agility=(4, 5))
            observed = set()
            for seed in range(24):
                actor = permitted.sample(Random(seed), required_perception=source)
                self.assertTrue(permitted.contains(actor))
                self.assertTrue(permitted.contains(permitted.mutate(actor, Random(seed))))
                observed.add(actor.initiative)
                self.assertEqual(actor.talent_facts.origin, TalentOrigin.HUMAN)
                self.assertIsNotNone(actor.awareness)
                if acquire is paid_talent:
                    self.assertGreaterEqual(actor.initiative, 4)
                if any(t.id is TalentId.INTERCEPTOR for t in actor.talents):
                    self.assertGreaterEqual(actor.agility, 5)
            if acquire is free_talent:
                self.assertIn(3, observed)

    def test_independent_origins_do_not_grant_paid_iron_gut_to_elves(self):
        for origin in (TalentOrigin.HUMAN, TalentOrigin.HIGH_ELF, TalentOrigin.WOOD_ELF):
            permitted = space(allowed_talents=(TalentId.IRON_GUT,), allowed_origins=(origin,))
            seen = set()
            for seed in range(24):
                actor = permitted.sample(Random(seed))
                seen.update(t.id for t in actor.talents)
                self.assertTrue(permitted.contains(actor))
            self.assertEqual(TalentId.IRON_GUT in seen, origin is TalentOrigin.HUMAN)

    def test_required_source_filters_origins_before_random_selection(self):
        sight = GeneratedPerceptionSource((paid_talent(TalentId.KEEN_EYED),), perception_source('pc'),
            TalentOwnerFacts(origin=TalentOrigin.HUMAN))
        permitted = space(allowed_talents=(), allowed_perception_sources=(sight,),
            allowed_origins=(TalentOrigin.HUMAN, TalentOrigin.HIGH_ELF))
        for seed in range(12):
            actor = permitted.sample(Random(seed), required_perception=sight)
            self.assertEqual(actor.talent_facts.origin, TalentOrigin.HUMAN)
            self.assertTrue(permitted.contains(actor))

    def test_null_origin_alternative_does_not_authorise_an_unselected_source(self):
        permitted = space(allowed_talents=())
        actor = permitted.sample(Random(0))
        forged = replace(actor,talent_facts=replace(actor.talent_facts or TalentOwnerFacts(),origin=TalentOrigin.HUMAN))
        self.assertFalse(permitted.contains(forged))
        sight = GeneratedPerceptionSource((paid_talent(TalentId.KEEN_EYED),),perception_source('pc'),
            TalentOwnerFacts(origin=TalentOrigin.HUMAN))
        contextual = replace(permitted,allowed_perception_sources=(sight,))
        self.assertFalse(contextual.contains(forged))
        real = contextual.sample(Random(0),required_perception=sight)
        self.assertTrue(contextual.contains(real))

    def test_origin_selection_respects_the_real_permitted_mount_riders(self):
        from towr.domain.pc_mount_models import CombatMount, RiderKind
        permitted = space(allowed_talents=(), mount=(CombatMount.DEMIGRYPH,),
            allowed_origins=(TalentOrigin.HUMAN,TalentOrigin.HIGH_ELF))
        for seed in range(12):
            actor=permitted.sample(Random(seed))
            self.assertEqual(actor.talent_facts.origin,TalentOrigin.HUMAN)
            self.assertIs(actor.rider_kind,RiderKind.HUMAN)
            self.assertTrue(permitted.contains(actor))
        with self.assertRaises(ValueError):
            replace(permitted,allowed_origins=(TalentOrigin.HIGH_ELF,))

    def test_saved_actor_and_native_current_contract_roundtrip(self):
        raw = document()
        self.assertEqual(parse_character_file(json.dumps(raw['party'][0]), 'player'), raw['party'][0])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        scenario = command.request.scenario((command.request.sample_npc(Random(0)),), 'c66:source')
        wire = dict(schema_version='1', kind='pc_melee_simulation', request_id='c66:source',
            ruleset=raw['ruleset'], scenario=scenario_document(scenario),
            simulation=dict(master_seed='42', trials=1), execution=dict(mode='sequential'))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(wire)).request.scenario, scenario)

    def test_invalid_source_shapes_and_unknown_targets_reject_before_trials(self):
        for change in ('bool-stealth', 'duplicate-dose', 'unknown-target', 'unknown-anchor',
                'zero-rating', 'empty-dose', 'bad-language-source'):
            raw = document()
            if change == 'bool-stealth': raw['party'][0]['skills']['stealth'] = True
            elif change == 'duplicate-dose': raw['scene']['toxin_exposures'] *= 2
            elif change == 'unknown-target': raw['scene']['toxin_exposures'][0]['target_id'] = 'future:invented'
            elif change == 'unknown-anchor': raw['scene']['toxin_exposures'][0]['anchor_actor_id'] = 'future:invented'
            elif change == 'zero-rating': raw['scene']['toxin_exposures'][0]['rating'] = 0
            elif change == 'empty-dose': raw['scene']['toxin_exposures'][0]['failure_conditions'] = []
            else: raw['party'][0]['perception']['known_languages'][0]['gm_confirmation_id'] = ''
            with self.subTest(change=change), patch('towr.simulation.pc_melee_simulation.run_pc_melee_simulation') as trial:
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(raw))
                trial.assert_not_called()

    def test_actual_search_exports_sources_and_replay_retains_true_observations(self):
        raw = document()
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command, result))
        from jsonschema import ValidationError
        from towr.adapters.dynamic_encounter_json import validate_dynamic_encounter_document
        malformed = deepcopy(report)
        del malformed['explored'][0]['total_immediate_attack_count']
        with self.assertRaises(ValidationError):
            validate_dynamic_encounter_document(malformed, 'result')
        self.assertEqual(report['source_request'], raw)
        self.assertEqual(report['total_trials'], 2)
        candidate = report['explored'][0]
        self.assertEqual(parse_character_file(json.dumps(candidate['npcs'][0]), 'npc'), candidate['npcs'][0])
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        native = run_pc_melee_scenario(replay.request.scenario, ScriptedD10((10,) * 100))
        self.assertIsNone(native.unsupported)
        self.assertEqual(native.state.faith_combat_steps, ())
        senses = tuple(row.proof for row in native.steps if type(row.proof) is PcPerceptionProof)
        self.assertEqual(len(senses), 2)
        self.assertTrue(all(row.result.information for row in senses))
        doses = tuple(row.proof for row in native.steps if type(row.proof) is PcIngestionProof)
        self.assertEqual(len(doses), 1)
        self.assertIsNotNone(doses[0].test)
        self.assertEqual(report['resolved_search_space']['allowed_perception_sources'],
            raw['search_space']['allowed_perception_sources'])

    def test_process_search_keeps_same_indexed_c66_results(self):
        raw = document(); raw['execution'] = dict(mode='sequential')
        sequential = execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw)))
        raw['execution'] = dict(mode='process', workers=2)
        parallel = execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw)))
        self.assertEqual(sequential, parallel)

    def test_dynamic_faint_sound_bundle_has_actual_hearing_profile_and_executes(self):
        from tests.integration.test_distract_native import first_step
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_melee_result_models import pc_melee_proof_event

        raw = document()
        raw['search_space']['allowed_talents'] = []
        raw['search_space']['initiative'] = [3,4]
        raw['search_space']['awareness'] = [5]
        offer = perception_source('pc',kind=PerceptionKind.FAINT_SOUND,opposed=False,
            cost=PerceptionCost.INCIDENTAL)
        offer = replace(offer,known_languages=())
        bundle = GeneratedPerceptionSource((paid_talent(TalentId.EXCEPTIONAL_HEARING),),offer)
        raw['search_space']['allowed_perception_sources'] = generated_perception_sources_document((bundle,))
        member = raw['party'][0]
        member['talents'] = acquired_talents_document((paid_talent(TalentId.EXCEPTIONAL_HEARING),))
        member['perception'] = perception_document(replace(offer,opportunities=(
            replace(offer.opportunities[0],target_id='generated-npc:1'),)))
        self.assertEqual(parse_character_file(json.dumps(member),'player'),member)
        invalid_member = deepcopy(member)
        invalid_member['talents'] = acquired_talents_document((paid_talent(TalentId.KEEN_EYED),))
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(invalid_member),'player')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        request = command.request
        selected = request.space.sample(Random(0),required_perception=bundle)
        self.assertTrue(request.space.contains(selected))
        self.assertEqual((selected.initiative,selected.awareness),(4,5))
        self.assertEqual(selected.perception,offer)
        source = request.scenario((selected,),'sound:generated')
        step = first_step(source,PcPerceptionProof,rng=Constant(1),
            matches=lambda proof: proof.actor_id == 'generated-npc:1')
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'generated-npc:1')
        self.assertIsNone(proof.receipt)
        self.assertIsNone(proof.decline)
        self.assertEqual(proof.result.information,offer.opportunities[0].information)

        visual = perception_source('pc',opposed=False)
        mixed = replace(offer,opportunities=(offer.opportunities[0],replace(visual.opportunities[0],id='look')))
        combined = GeneratedPerceptionSource((free_talent(TalentId.KEEN_EYED),
            paid_talent(TalentId.EXCEPTIONAL_HEARING)),mixed)
        pool = replace(request.space,allowed_perception_sources=(combined,))
        for seed in range(4):
            candidate = pool.sample(Random(seed),required_perception=combined)
            self.assertTrue(pool.contains(candidate))
            self.assertEqual(candidate.initiative,4)
            self.assertEqual(candidate.talents,combined.talents)
            self.assertTrue(pool.contains(pool.mutate(candidate,Random(seed))))
