"""C48 physical fall outcomes are scene sources, never future RNG receipts."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_portal_scene import physical_scene
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.faith_portal_forced_models import (
    PortalForcedPhase,PortalForcedHazardKind,PortalForcedHazardFact,PortalForcedRouteOutcome,
)
from towr.adapters._faith_portal_json import parse_faith_portal_scene,faith_portal_scene_document


def forced_scene():
    source=physical_scene()
    hazard=PortalForcedHazardFact('actual:collision','gm:collision',PortalForcedHazardKind.ENVIRONMENTAL,
        2,True,(Condition.PRONE,))
    outcome=PortalForcedRouteOutcome('actual:fallback','gm:fall','actual:circle','actual:enter',
        PortalForcedPhase.FALL,'door',('outside',),('actual:clear',),hazard)
    return replace(source,forced_outcomes=(outcome,))


class ForcedPortalSourceTests(TestCase):
    def test_profile_outcome_is_optional_typed_gm_fact_without_attacker_or_default_death(self):
        from enum import Enum
        class Alias(str,Enum):
            KILLED='killed'
        original=forced_scene().forced_outcomes[0].hazard
        self.assertIsNone(original.profile_defeat_disposition)
        for disposition in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                actual=replace(original,profile_defeat_disposition=disposition)
                self.assertIs(actual.profile_defeat_disposition,disposition)
                self.assertEqual(actual.gm_confirmation_id,original.gm_confirmation_id)
                self.assertFalse(hasattr(actual,'attacker_id'))
                self.assertFalse(hasattr(actual,'fate'))
                with self.assertRaises((ValueError,TypeError)):replace(actual,gm_confirmation_id=' ')
        for wrong in ('killed',True,False,1,Alias.KILLED):
            with self.subTest(wrong=wrong),self.assertRaises(TypeError):
                replace(original,profile_defeat_disposition=wrong)
        with self.assertRaisesRegex(ValueError,'surrender'):
            replace(original,profile_defeat_disposition=NpcDefeatDisposition.DISARMED_AND_SURRENDERED)
        with self.assertRaises(TypeError):
            PortalForcedHazardFact(original.id,original.gm_confirmation_id,original.kind,
                original.rating,original.failure_causes_wound,original.failure_conditions,NpcDefeatDisposition.KILLED)

    def test_json_profile_outcome_roundtrip_keeps_unknown_and_rejects_surrender_or_fake_source(self):
        source=forced_scene();outcome=source.forced_outcomes[0]
        for disposition in (None,NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                actual=replace(source,forced_outcomes=(replace(outcome,
                    hazard=replace(outcome.hazard,profile_defeat_disposition=disposition)),))
                wire=faith_portal_scene_document(actual)
                self.assertEqual(wire['forced_outcomes'][0]['hazard']['profile_defeat_disposition'],
                    None if disposition is None else disposition.value)
                self.assertEqual(parse_faith_portal_scene(deepcopy(wire)),actual)
        unknown=faith_portal_scene_document(source)
        del unknown['forced_outcomes'][0]['hazard']['profile_defeat_disposition']
        self.assertIsNone(parse_faith_portal_scene(unknown).forced_outcomes[0].hazard.profile_defeat_disposition)
        for wrong in ('disarmed_and_surrendered','invented',False,{},[]):
            wire=faith_portal_scene_document(source)
            wire['forced_outcomes'][0]['hazard']['profile_defeat_disposition']=wrong
            with self.subTest(wrong=wrong),self.assertRaises((TypeError,ValueError)):
                parse_faith_portal_scene(wire)
        for field,value in (('attacker_id','actor'),('gm_approved',True),('fate',1),('wound_receipt',{})):
            wire=faith_portal_scene_document(source)
            wire['forced_outcomes'][0]['hazard'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                parse_faith_portal_scene(wire)
        wire=faith_portal_scene_document(source)
        wire['forced_outcomes'][0]['hazard']=[]
        with self.assertRaises(TypeError):parse_faith_portal_scene(wire)

    def test_schema_profile_outcome_is_optional_unknown_or_one_of_two_actual_dispositions(self):
        from jsonschema import ValidationError
        from towr.adapters.pc_melee_json_schema import _validator
        validator=_validator('request').evolve(schema={'$ref':'urn:towr:pc-melee:common:1#/$defs/faith_portal_scene'})
        source=forced_scene()
        for value in (None,'killed','knocked_out'):
            wire=faith_portal_scene_document(source)
            wire['forced_outcomes'][0]['hazard']['profile_defeat_disposition']=value
            validator.validate(wire)
        wire=faith_portal_scene_document(source)
        del wire['forced_outcomes'][0]['hazard']['profile_defeat_disposition']
        validator.validate(wire)
        for wrong in ('disarmed_and_surrendered','invented',False,0,{},[]):
            wire=faith_portal_scene_document(source)
            wire['forced_outcomes'][0]['hazard']['profile_defeat_disposition']=wrong
            with self.subTest(wrong=wrong),self.assertRaises(ValidationError):validator.validate(wire)
        wire=faith_portal_scene_document(source)
        wire['forced_outcomes'][0]['hazard']['attacker_id']='made-up'
        with self.assertRaises(ValidationError):validator.validate(wire)

    def test_outcome_has_actual_physical_path_and_no_actor_or_future_result(self):
        source=forced_scene();outcome=source.forced_outcomes[0]
        self.assertEqual(outcome.destination_zone_id,'outside')
        self.assertFalse(hasattr(outcome,'actor_id'))
        self.assertFalse(hasattr(outcome,'passed'))
        self.assertEqual(replace(source),source)

    def test_fallback_cannot_alias_a_crossing_or_invent_paths_or_conflict(self):
        source=forced_scene();outcome=source.forced_outcomes[0]
        for wrong in (replace(outcome,resolution_zone_ids=('room',),resolution_path_ids=('actual:enter',)),
                replace(outcome,resolution_path_ids=('invented',)),
                replace(outcome,boundary_id='invented'),replace(outcome,blocked_zone_id='room')):
            with self.subTest(wrong=wrong),self.assertRaises(ValueError):replace(source,forced_outcomes=(wrong,))
        with self.assertRaises(ValueError):replace(source,forced_outcomes=(outcome,replace(outcome,id='other')))
        with self.assertRaises(ValueError):replace(outcome,resolution_path_ids=())
        with self.assertRaises(ValueError):
            replace(source,forced_outcomes=(replace(outcome,hazard=replace(outcome.hazard,id=outcome.boundary_id)),))

    def test_exact_hazard_source_never_accepts_boolean_rating_or_untyped_kind(self):
        hazard=forced_scene().forced_outcomes[0].hazard
        for fields in ({'rating':True},{'rating':-1},{'kind':'fall'},{'failure_causes_wound':1},
                {'failure_conditions':('prone',)}):
            with self.subTest(fields=fields),self.assertRaises((TypeError,ValueError)):replace(hazard,**fields)
        self.assertEqual(replace(hazard,rating=0).rating,0)
        self.assertEqual(replace(hazard,failure_conditions=(Condition.STAGGERED,)).failure_conditions,
            (Condition.STAGGERED,))

    def test_json1_roundtrip_preserves_physical_sources_and_rejects_future_receipts(self):
        source=forced_scene();wire=faith_portal_scene_document(source)
        self.assertEqual(parse_faith_portal_scene(deepcopy(wire)),source)
        for field,value in (('actor_id','pc'),('passed',True),('test_results',[])):
            wrong=deepcopy(wire);wrong['forced_outcomes'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):parse_faith_portal_scene(wrong)

    def test_offline_current_schema_has_closed_typed_forced_sources(self):
        from jsonschema import ValidationError
        from towr.adapters.pc_melee_json_schema import _validator
        validator=_validator('request').evolve(schema={'$ref':'urn:towr:pc-melee:common:1#/$defs/faith_portal_scene'})
        wire=faith_portal_scene_document(forced_scene());validator.validate(wire)
        for field,value in (('phase','run'),('actor_id','pc'),('future_test',{})):
            wrong=deepcopy(wire);wrong['forced_outcomes'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValidationError):validator.validate(wrong)
        wrong=deepcopy(wire);wrong['forced_outcomes'][0]['hazard']['rating']=True
        with self.assertRaises(ValidationError):validator.validate(wrong)
