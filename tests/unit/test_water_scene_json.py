"""C60 closed JSON1 water facts and the shared PC/dynamic scene boundary."""
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
from importlib.resources import files
import json
from pathlib import Path
from unittest import TestCase

from jsonschema import Draft202012Validator,ValidationError
from referencing import Registry,Resource

from tests.unit.test_water_scene_sources import zone,passage,hazard,rescue
from towr.adapters._water_scene_json import parse_water_scene,water_scene_document
from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
from towr.domain.test_models import Skill
from towr.domain.water_scene_models import WaterScene


def source():return WaterScene((zone(),),(passage(),),(hazard(),),(rescue(),))


@lru_cache(maxsize=1)
def validator():
    def denied(uri):raise AssertionError('unexpected remote schema retrieval: '+uri)
    documents=[json.loads(files('towr.adapters.schemas').joinpath(name).read_text(encoding='utf-8'))
        for name in ('water-scene-common.schema.json','pc-melee-common.schema.json')]
    registry=Registry(retrieve=denied).with_resources(
        (row['$id'],Resource.from_contents(row)) for row in documents)
    for row in documents:Draft202012Validator.check_schema(row)
    return Draft202012Validator({'$ref':'urn:towr:water-scene:common:1'},registry=registry)


class WaterSceneJsonTests(TestCase):
    def test_dry_passage_and_initial_dry_positions_roundtrip_strictly(self):
        actual=WaterScene((replace(zone(),initial_dry_actor_ids=('pc',)),),
            (replace(passage(),swimmable=False,swimming_test=None,dry=True),))
        wire=water_scene_document(actual)
        validator().validate(wire)
        self.assertEqual(parse_water_scene(wire),actual)
        for mutation in ({'swimmable':True},{'dry':1}):
            invalid=deepcopy(wire);invalid['passages'][0].update(mutation)
            with self.assertRaises((ValueError,TypeError)):parse_water_scene(invalid)
            with self.assertRaises(ValidationError):validator().validate(invalid)
        invalid=deepcopy(wire);invalid['zones'][0]['initial_dry_actor_ids']=['pc','pc']
        with self.assertRaises(ValueError):parse_water_scene(invalid)
        with self.assertRaises(ValidationError):validator().validate(invalid)

    def test_complete_source_and_dry_roundtrip_with_all_skill_and_condition_values(self):
        self.assertIsNone(parse_water_scene(None))
        self.assertIsNone(water_scene_document(None))
        self.assertEqual(parse_water_scene({}),WaterScene())
        for skill in Skill:
            actual=replace(source(),hazards=(replace(hazard(),avoidance_skill=skill,
                failure_conditions=tuple(Condition)),))
            wire=water_scene_document(actual);validator().validate(wire)
            self.assertEqual(parse_water_scene(json.loads(json.dumps(wire))),actual)

    def test_future_body_sources_preserve_identity_without_conjuring_runtime_ids(self):
        for kind in MiraclePatientKind:
            body=MiraclePatientSource(kind,False,'pc',
                'gm:arrival' if kind is MiraclePatientKind.MIRACLE_REINFORCEMENT else None,
                'reinforcement' if kind is MiraclePatientKind.MIRACLE_REINFORCEMENT else None)
            actual=replace(source(),rescues=(replace(rescue(),actor_id=None,body_source=body),))
            wire=water_scene_document(actual);validator().validate(wire)
            self.assertNotIn('actor_id',wire['rescues'][0])
            self.assertEqual(parse_water_scene(wire),actual)
        wire=water_scene_document(actual);wire['rescues'][0]['actor_id']='guessed:future'
        with self.assertRaises((TypeError,ValueError)):parse_water_scene(wire)
        with self.assertRaises(ValidationError):validator().validate(wire)

    def test_selected_physical_paths_survive_same_zone_and_multi_edge_routes(self):
        for destinations,paths in ((('water',),('threshold-crossing',)),
                (('bank','boat'),('edge1','edge2'))):
            actual=replace(source(),rescues=(replace(rescue(),destination_zone_ids=destinations,
                destination_path_ids=paths),))
            wire=water_scene_document(actual);validator().validate(wire)
            self.assertEqual(parse_water_scene(wire),actual)
        wire=water_scene_document(source())
        self.assertNotIn('destination_path_ids',wire['rescues'][0])
        wire['rescues'][0]['destination_path_ids']=['one','extra']
        with self.assertRaises(ValueError):parse_water_scene(wire)

    def test_closed_fields_exact_tokens_and_invalid_values_are_rejected(self):
        mutations=(('extra',),('bool-rating',),('float-rating',),('native-enum',),
            ('unknown-skill',),('repeat-condition',),('tuple-path',),('both-selectors',))
        for (case,) in mutations:
            wire=water_scene_document(source())
            if case=='extra':wire['hazards'][0]['guess']=True
            elif case=='bool-rating':wire['hazards'][0]['rating']=True
            elif case=='float-rating':wire['hazards'][0]['rating']=3.0
            elif case=='native-enum':wire['hazards'][0]['avoidance_skill']=Skill.ENDURANCE
            elif case=='unknown-skill':wire['hazards'][0]['avoidance_skill']='swimming'
            elif case=='repeat-condition':wire['hazards'][0]['failure_conditions']=['drained','drained']
            elif case=='tuple-path':wire['rescues'][0]['destination_zone_ids']=('boat',)
            else:wire['rescues'][0]['body_source']={'kind':'mount_companion','same_side_only':True}
            with self.subTest(case=case),self.assertRaises((TypeError,ValueError)):parse_water_scene(wire)
        actual=deepcopy(source());object.__setattr__(actual.hazards[0],'rating',True)
        with self.assertRaises((TypeError,ValueError)):water_scene_document(actual)
        wire=water_scene_document(source())
        wire['hazards'][0].update(failure_causes_wound=False,failure_conditions=[])
        with self.assertRaises(ValueError):parse_water_scene(wire)
        with self.assertRaises(ValidationError):validator().validate(wire)

    def test_current_full_pc_source_roundtrip_and_dry_wire_omission(self):
        from tests.support.pc_melee_fixtures import make_pc_melee_scenario
        from tests.unit.test_m9_pc_melee_json import document
        from towr.adapters._pc_melee_scenario_json import scenario_document,parse_scenario
        from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError
        from towr.adapters.pc_melee_json_schema import validate_pc_melee_simulation_document
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        original=make_pc_melee_scenario()
        original=replace(original,party=tuple(replace(row,policy=PcMeleePolicy.AUTOMATIC_COMBAT)
            for row in original.party),facts=replace(original.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG))
        self.assertNotIn('water',scenario_document(original)['battlefield'])
        actual_water=WaterScene((replace(zone(),zone_id='arena:zone:0'),),
            (replace(passage(),origin_zone_id='arena:zone:-1',destination_zone_id='arena:zone:0',
                water_zone_id='arena:zone:0',swimming_test=None),),
            (replace(hazard(),water_zone_id='arena:zone:0'),),
            (replace(rescue(),origin_zone_id='arena:zone:0',destination_zone_ids=('arena:zone:1',)),))
        actual=replace(original,battlefield=replace(original.battlefield,water=actual_water))
        wire=document();wire['scenario']=scenario_document(actual)
        validate_pc_melee_simulation_document(wire)
        self.assertEqual(parse_scenario(wire['scenario'],path_prefix='/scenario',
            error_type=PcMeleeSimulationInputError),actual)

    def test_dynamic_scene_uses_same_codec_and_both_offline_registries(self):
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request,_validator as dynamic_validator
        from towr.adapters.pc_melee_json_schema import _validator as pc_validator
        wire=json.loads(Path('docs/examples/dynamic/search.request.json').read_text(encoding='utf-8'))
        wire['scene']['water']=water_scene_document(WaterScene())
        dynamic_validator('request').validate(wire)
        parsed=parse_dynamic_encounter_request(json.dumps(wire))
        self.assertEqual(parsed.request.battlefield.water,WaterScene())
        for check in (dynamic_validator('request'),pc_validator('request')):
            check.evolve(schema={'$ref':'urn:towr:water-scene:common:1'}).validate(water_scene_document(source()))

    def test_initial_dry_actor_must_occupy_the_declared_zone_before_generation(self):
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, DynamicEncounterInputError
        wire=json.loads(Path('docs/examples/dynamic/search.request.json').read_text(encoding='utf-8'))
        actor=wire['party'][0]['actor_id']
        water=WaterScene((replace(zone(),zone_id='arena:zone:0',initial_dry_actor_ids=(actor,)),))
        wire['scene']['water']=water_scene_document(water)
        self.assertEqual(parse_dynamic_encounter_request(json.dumps(wire)).request.battlefield.water,water)
        wire['scene']['water']['zones'][0]['zone_id']='arena:zone:-1'
        with self.assertRaises(DynamicEncounterInputError):parse_dynamic_encounter_request(json.dumps(wire))

    def test_manann_future_body_fact_uses_same_typed_selector_in_standalone_world_codec(self):
        from towr.adapters._faith_world_json import (
            parse_faith_world_context,faith_world_context_document,validate_faith_world_document,
        )
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_favour_models import ManannWaterFacts
        initial=ManannWaterFacts('gm','pc','adrift',True,True,True,'boat',False)
        world=FaithWorldContext('gm',('pc',),manann_water=(initial,))
        original=faith_world_context_document(world)
        self.assertNotIn('body_source',original['manann_water'][0])
        for kind in MiraclePatientKind:
            body=MiraclePatientSource(kind,True,'pc',
                'gm:arrival' if kind is MiraclePatientKind.MIRACLE_REINFORCEMENT else None,
                'sailor' if kind is MiraclePatientKind.MIRACLE_REINFORCEMENT else None)
            actual=replace(world,manann_water=(replace(initial,actor_id=None,body_source=body),))
            wire=faith_world_context_document(actual)
            validate_faith_world_document(wire)
            self.assertEqual(parse_faith_world_context(json.loads(json.dumps(wire))),actual)
            self.assertIsNone(wire['manann_water'][0]['actor_id'])

    def test_manann_water_actor_and_future_body_are_exclusive_and_closed(self):
        from towr.adapters._faith_world_json import parse_faith_world_context,validate_faith_world_document
        from towr.adapters.ranged_json_errors import RangedInputError
        wire={'gm_confirmation_id':'gm','actor_ids':['pc'],'manann_water':[dict(
            gm_confirmation_id='gm',actor_id=None,context_id='adrift',at_sea=True,
            fallen_into_open_water=True,cast_adrift=True,nearest_rescue_destination_id='boat',
            fishing_without_net_or_rod=False,
            body_source={'kind':'mount_companion','same_side_only':True,'owner_id':'pc'})]}
        for change in ('both','neither','guessed','bad-permission'):
            bad=deepcopy(wire);row=bad['manann_water'][0]
            if change=='both':row['actor_id']='pc'
            elif change=='neither':row.pop('body_source')
            elif change=='guessed':row['body_source']['actor_id']='future:1'
            else:row['body_source']['same_side_only']=1
            with self.subTest(change=change),self.assertRaises(RangedInputError):parse_faith_world_context(bad)
            with self.subTest(change=change),self.assertRaises(ValidationError):validate_faith_world_document(bad)
