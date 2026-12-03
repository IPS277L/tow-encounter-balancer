"""C56 patient selectors in the current closed Miracle JSON1 contract."""
from copy import deepcopy
from dataclasses import replace
from importlib.resources import files
import json
from unittest import TestCase

from jsonschema import Draft202012Validator,ValidationError
from referencing import Registry,Resource

from tests.unit.test_faith_miracle_json import context,morr_offer,validator
from towr.adapters._faith_json import faith_scene_context_document,parse_faith_scene_context
from towr.adapters._faith_miracle_json import parse_faith_miracle_offers,faith_miracle_offers_document


def selected_document(kind='mount_companion',*,owner=False,same_side=True):
    wire=faith_scene_context_document(context())
    row=wire['miracle_offers'][0]['recoveries'][0]
    source=dict(kind=kind,same_side_only=same_side)
    if owner:source['owner_id']='pc'
    if kind=='miracle_reinforcement':
        source.update(offer_id='gm:reinforcements',reinforcement_id='ally')
    row.update(target_id=None,patient_source=source,wound_sequences=[],profile_wounds=1,regrown_limbs=[])
    row.pop('body_function',None)
    return wire


class FaithMiraclePatientsJsonTests(TestCase):
    def assert_rejected(self,wire):
        with self.assertRaises((TypeError,ValueError)):parse_faith_scene_context(wire)
        with self.assertRaises(ValidationError):validator().validate(wire)

    def test_all_patient_sources_roundtrip_without_generated_runtime_ids_or_null_optionals(self):
        for kind in ('mount_companion','prayer_summon','miracle_reinforcement'):
            for owner in (False,True):
                for same_side in (False,True):
                    with self.subTest(kind=kind,owner=owner,same_side=same_side):
                        wire=selected_document(kind,owner=owner,same_side=same_side)
                        validator().validate(wire)
                        source=parse_faith_scene_context(json.loads(json.dumps(wire)))
                        self.assertEqual(faith_scene_context_document(source),wire)
                        self.assertEqual(parse_faith_miracle_offers(wire['miracle_offers']),source.miracle_offers)
                        self.assertEqual(faith_miracle_offers_document(source.miracle_offers),wire['miracle_offers'])
                        recovery=source.miracle_offers[0].recoveries[0]
                        self.assertIsNone(recovery.target_id)
                        self.assertEqual(recovery.patient_source.kind.value,kind)
                        self.assertIs(recovery.patient_source.same_side_only,same_side)
                        self.assertEqual(recovery.patient_source.owner_id,'pc' if owner else None)

    def test_original_target_and_patient_source_are_exclusive_and_target_field_stays_required(self):
        direct=faith_scene_context_document(context())
        self.assertNotIn('patient_source',direct['miracle_offers'][0]['recoveries'][0])
        validator().validate(direct)
        for mutation in ('direct-and-source','neither','missing-target','null-source','direct-null-source'):
            wire=selected_document();row=wire['miracle_offers'][0]['recoveries'][0]
            if mutation=='direct-and-source':row['target_id']='pc'
            elif mutation=='neither':row.pop('patient_source')
            elif mutation=='missing-target':row.pop('target_id')
            elif mutation=='null-source':row['patient_source']=None
            else:row.update(target_id='pc',patient_source=None)
            with self.subTest(mutation=mutation):self.assert_rejected(wire)

    def test_selector_fields_types_and_kind_specific_references_are_closed(self):
        bad=(('kind','mount'),('kind','MOUNT_COMPANION'),('kind',None),('same_side_only',1),
            ('same_side_only',None),('owner_id',None),('owner_id',''),('owner_id',' '),('owner_id',True),
            ('actor_id','pc'),('offer_id','gm:extra'),('reinforcement_id','extra'))
        for field,value in bad:
            wire=selected_document();wire['miracle_offers'][0]['recoveries'][0]['patient_source'][field]=value
            with self.subTest(field=field,value=value):self.assert_rejected(wire)
        for missing in ('kind','same_side_only'):
            wire=selected_document();del wire['miracle_offers'][0]['recoveries'][0]['patient_source'][missing]
            with self.subTest(missing=missing):self.assert_rejected(wire)
        for field in ('offer_id','reinforcement_id'):
            for value in (None,'',' ',True,1):
                wire=selected_document('miracle_reinforcement')
                wire['miracle_offers'][0]['recoveries'][0]['patient_source'][field]=value
                with self.subTest(field=field,value=value):self.assert_rejected(wire)
            wire=selected_document('miracle_reinforcement')
            del wire['miracle_offers'][0]['recoveries'][0]['patient_source'][field]
            with self.subTest(missing=field):self.assert_rejected(wire)

    def test_selector_does_not_extend_morr_return_fields(self):
        wire=faith_scene_context_document(context(source=morr_offer()))
        wire['miracle_offers'][0]['returns'][0]['patient_source']={'kind':'mount_companion','same_side_only':True}
        self.assert_rejected(wire)

    def test_encoder_rechecks_canonical_nested_patient_source(self):
        source=parse_faith_scene_context(selected_document())
        for field,value in (('kind','mount_companion'),('same_side_only',1),('owner_id',True)):
            forged=deepcopy(source)
            object.__setattr__(forged.miracle_offers[0].recoveries[0].patient_source,field,value)
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):
                faith_scene_context_document(forged)

    def test_new_patient_and_recovery_schema_refs_resolve_fully_offline(self):
        common=json.loads(files('towr.adapters.schemas').joinpath('pc-melee-common.schema.json').read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(common)
        def denied(uri):raise AssertionError('unexpected remote schema retrieval: '+uri)
        registry=Registry(retrieve=denied).with_resource(common['$id'],Resource.from_contents(common))
        check=Draft202012Validator({'$ref':common['$id']+'#/$defs/shallya_miracle_recovery'},registry=registry)
        for kind in ('mount_companion','prayer_summon','miracle_reinforcement'):
            check.validate(selected_document(kind)['miracle_offers'][0]['recoveries'][0])

    def test_current_full_scenario_retains_declared_reinforcement_source_reference(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_m9_pc_melee_json import document
        from towr.adapters._pc_melee_scenario_json import scenario_document,parse_scenario
        from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError
        from towr.adapters.pc_melee_json_schema import validate_pc_melee_simulation_document
        scenario=reinforcement_source();original=scenario.battlefield.faith_context
        recovery=parse_faith_scene_context(selected_document('miracle_reinforcement',owner=True)).miracle_offers[0]
        recovery=replace(recovery,gm_confirmation_id=original.gm_confirmation_id)
        scene=replace(original,miracle_offers=(*original.miracle_offers,recovery))
        scenario=replace(scenario,battlefield=replace(scenario.battlefield,faith_context=scene))
        wire=document();wire['scenario']=scenario_document(scenario)
        validate_pc_melee_simulation_document(wire)
        parsed=parse_scenario(json.loads(json.dumps(wire['scenario'])),path_prefix='/scenario',
            error_type=PcMeleeSimulationInputError)
        self.assertEqual(parsed,scenario)
