"""C59A explicit scene/arrival mercy facts survive current JSON1 unchanged."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from jsonschema import ValidationError

from tests.unit.test_faith_miracle_json import validator as scene_validator
from tests.unit.test_faith_reinforcement_json import validator as arrival_validator,parse as parse_arrivals
from tests.unit.test_faith_miracle_reinforcements import spec,components
from towr.adapters._faith_json import parse_faith_scene_context,faith_scene_context_document
from towr.adapters._faith_reinforcement_json import reinforcements_document
from towr.domain.faith_scene_models import FaithSceneContext


class ShallyaTargetJsonTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene_schema=scene_validator()
        cls.arrival_schema=arrival_validator()

    def test_unknown_empty_and_named_scene_facts_remain_distinct(self):
        for value in (None,(),('npc:one','pc:two')):
            with self.subTest(value=value):
                source=FaithSceneContext('gm',(),(),shallya_merciful_actor_ids=value)
                wire=faith_scene_context_document(source)
                self.scene_schema.validate(wire)
                self.assertEqual(parse_faith_scene_context(wire),source)
                self.assertEqual('shallya_merciful_actor_ids' in wire,value is not None)
                source.validate_actors(('npc:one','pc:two'))
        with self.assertRaisesRegex(ValueError,'outside the actual participants'):
            FaithSceneContext('gm',(),(),shallya_merciful_actor_ids=('future:unborn',)).validate_actors(('pc',))

    def test_scene_classification_rejects_repeated_nonarray_and_nonidentifier_values(self):
        base=faith_scene_context_document(FaithSceneContext('gm',(),()))
        for value in (True,'pc',['pc','pc'],[1],['']):
            with self.subTest(value=value):
                wire={**base,'shallya_merciful_actor_ids':value}
                with self.assertRaises((ValueError,TypeError)):parse_faith_scene_context(wire)
                with self.assertRaises(ValidationError):self.scene_schema.validate(wire)

    def test_arrival_flag_is_explicit_and_never_derived_from_generated_human_origin(self):
        for value in (None,False,True):
            with self.subTest(value=value):
                source=replace(spec(npc=components()),shallya_merciful=value)
                wire=reinforcements_document((source,))
                self.arrival_schema.validate(wire)
                loaded=parse_arrivals(wire)
                self.assertIs(loaded[0].shallya_merciful,value)
                self.assertEqual(loaded,(source,))
                self.assertEqual(reinforcements_document(loaded),wire)
        source=spec(npc=components())
        for value in (0,1,'true',[]):
            with self.subTest(value=value),self.assertRaises(TypeError):replace(source,shallya_merciful=value)

    def test_canonical_wolf_cannot_be_classified_as_a_merciful_human(self):
        wolf=spec()
        self.assertIsNone(wolf.shallya_merciful)
        with self.assertRaisesRegex(ValueError,'canonical White Wolf'):
            replace(wolf,shallya_merciful=True)
        wire=reinforcements_document((wolf,))
        wire[0]['shallya_merciful']=True
        with self.assertRaises(ValueError):parse_arrivals(wire)

    def test_cold_mutation_does_not_turn_booleans_or_ordered_sources_into_aliases(self):
        source=replace(spec(npc=components()),shallya_merciful=True)
        damaged=deepcopy(source)
        object.__setattr__(damaged,'shallya_merciful',1)
        with self.assertRaises((ValueError,TypeError)):reinforcements_document((damaged,))
        scene=FaithSceneContext('gm',(),(),shallya_merciful_actor_ids=('pc',))
        object.__setattr__(scene,'shallya_merciful_actor_ids',['pc'])
        with self.assertRaises((ValueError,TypeError)):faith_scene_context_document(scene)
