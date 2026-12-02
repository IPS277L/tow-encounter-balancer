"""Concrete Miracle JSON1 sources retain explicit GM timing, cost and body."""
from copy import deepcopy
from dataclasses import replace
from enum import Enum
import json
import pickle
from unittest import TestCase

from jsonschema import ValidationError

from tests.unit.test_m9_pc_melee_json import document
from towr.adapters._faith_json import parse_faith_scene_context, faith_scene_context_document
from towr.adapters._faith_miracle_json import parse_faith_miracle_offers, faith_miracle_offers_document
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request, parse_pc_melee_balance_request
from towr.adapters.pc_melee_json_schema import (
    _validator, validate_pc_melee_simulation_document, validate_pc_melee_balance_document,
)
from towr.domain.faith_miracle_models import FaithMiracleOffer, MiracleCost, MiracleTiming
from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery, MiracleBodyFunction
from towr.domain.faith_miracle_revival_models import MorrMiracleReturn
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.talent_models import DeityId
from towr.domain.weapon_inventory_models import WeaponGrip


class OtherDeity(str, Enum):
    SHALLYA = 'shallya'


def offer(*, cost=MiracleCost.ACTION, body=True):
    function = MiracleBodyFunction(True, (WeaponGrip.LEFT, WeaponGrip.RIGHT), True, True) if body else None
    recovery = ShallyaMiracleRecovery('actual:recovery', 'pc', (1,), 0,
        (MorrLimb.LEFT_ARM,) if body else (), True, True, function)
    return FaithMiracleOffer('actual:miracle', 'gm:actual-scene', DeityId.SHALLYA,
        MiracleTiming.OWN_TURN, cost, (recovery,), ('pc',))


def context(*, source=None):
    return FaithSceneContext('gm:actual-scene', (), (), miracle_offers=(offer() if source is None else source,))


def morr_offer(*, sequences=(), profile_wounds=0, limbs=(), conscious=True, target='pc'):
    function = MiracleBodyFunction(conscious, (WeaponGrip.LEFT, WeaponGrip.RIGHT), conscious, conscious)
    returned = MorrMiracleReturn('actual:return', target, sequences, profile_wounds, limbs, function, True)
    return FaithMiracleOffer('actual:morr-miracle', 'gm:actual-scene', DeityId.MORR,
        MiracleTiming.OWN_TURN, MiracleCost.ACTION, (), ('pc',), returns=(returned,))


def validator():
    return _validator('request').evolve(
        schema={'$ref': 'urn:towr:pc-melee:common:1#/$defs/faith_scene_context'})


class FaithMiracleJsonTests(TestCase):
    def test_complete_reinforcements_roundtrip_through_current_scene_and_pc_request(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        scenario=reinforcement_source()
        source=scenario.battlefield.faith_context
        wire=faith_scene_context_document(source)
        validator().validate(wire)
        self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(wire))),source)
        self.assertEqual(len(wire['miracle_offers'][0]['reinforcements']),2)
        request=document()
        request['scenario']=scenario_document(scenario)
        validate_pc_melee_simulation_document(request)
        from towr.adapters._pc_melee_scenario_json import parse_scenario
        from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError
        self.assertEqual(parse_scenario(request['scenario'],path_prefix='/scenario',
            error_type=PcMeleeSimulationInputError),scenario)
        with self.assertRaisesRegex(PcMeleeSimulationInputError,'faith'):
            parse_pc_melee_simulation_request(json.dumps(request))
        changed=deepcopy(wire)
        changed['miracle_offers'][0]['reinforcements'][0]['npc']['skills'].pop('endurance')
        with self.assertRaises((TypeError,ValueError)):parse_faith_scene_context(changed)
        with self.assertRaises(ValidationError):validator().validate(changed)

    def test_intervention_outcomes_cannot_alias_initial_facts_or_other_offers(self):
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        value=offer()
        with self.assertRaises(ValueError):
            replace(value,id=value.recoveries[0].id)
        with self.assertRaises(ValueError):
            replace(context(),consciousness=(FaithConsciousnessFact(value.id,'pc',True),))
        with self.assertRaises(ValueError):
            replace(context(),miracle_offers=(value,replace(value,id='other:permission')))

    def test_explicit_costs_timing_and_limb_body_roundtrip_exact_source(self):
        for cost in MiracleCost:
            for body in (False, True):
                with self.subTest(cost=cost, body=body):
                    source = context(source=offer(cost=cost, body=body))
                    source.validate_actors(('pc', 'minion1'))
                    wire = faith_scene_context_document(source)
                    validator().validate(wire)
                    row, = wire['miracle_offers']
                    self.assertEqual((row['deity'], row['timing'], row['cost']), ('shallya', 'own_turn', cost.value))
                    self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(wire))), source)
                    self.assertEqual(pickle.loads(pickle.dumps(source)), source)
                    self.assertEqual(parse_faith_miracle_offers([row]), source.miracle_offers)

    def test_profile_recovery_and_default_actor_bank_are_distinct_from_character_wounds(self):
        recovery = ShallyaMiracleRecovery('actual:profile-healing', 'minion1', (), 1, (), True, True)
        source = context(source=replace(offer(), recoveries=(recovery,), actor_ids=()))
        wire = faith_scene_context_document(source)
        self.assertNotIn('actor_ids', wire['miracle_offers'][0])
        self.assertNotIn('body_function', wire['miracle_offers'][0]['recoveries'][0])
        validator().validate(wire)
        self.assertEqual(parse_faith_scene_context(wire), source)

    def test_morr_returns_roundtrip_with_explicit_body_and_optional_repair(self):
        variants = (morr_offer(), morr_offer(sequences=(1,)), morr_offer(profile_wounds=1, target='minion1'),
            morr_offer(sequences=(1,), limbs=(MorrLimb.LEFT_ARM,)), morr_offer(conscious=False))
        for value in variants:
            with self.subTest(value=value):
                source = context(source=value)
                source.validate_actors(('pc', 'minion1'))
                wire = faith_scene_context_document(source)
                validator().validate(wire)
                row = wire['miracle_offers'][0]
                self.assertEqual(row['deity'], 'morr')
                self.assertEqual(row['recoveries'], [])
                returned, = row['returns']
                self.assertNotIn('still_breathing_confirmed', returned)
                self.assertNotIn('body_recoverable_confirmed', returned)
                self.assertTrue(returned['body_restoration_confirmed'])
                self.assertEqual(parse_faith_scene_context(json.loads(json.dumps(wire))), source)
                self.assertEqual(pickle.loads(pickle.dumps(source)), source)
        self.assertNotIn('returns', faith_scene_context_document(context())['miracle_offers'][0])
        empty = faith_scene_context_document(context())
        empty['miracle_offers'][0]['returns'] = []
        self.assertEqual(parse_faith_scene_context(empty), context())

    def test_morr_return_requires_true_confirmation_and_exact_body_not_living_patient_fields(self):
        wire = faith_scene_context_document(context(source=morr_offer()))
        for field, value in (('body_restoration_confirmed', False), ('body_restoration_confirmed', 1),
                ('body_restoration_confirmed', None), ('body_function', None), ('body_function', True),
                ('still_breathing_confirmed', True), ('body_recoverable_confirmed', True),
                ('wound_sequences', [True]), ('wound_sequences', [1.5]), ('profile_wounds', True),
                ('profile_wounds', -1), ('regrown_limbs', ['both_arms']), ('effect', 'resurrect')):
            changed = deepcopy(wire)
            changed['miracle_offers'][0]['returns'][0][field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises((TypeError, ValueError)): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)
        for field in ('body_function', 'body_restoration_confirmed'):
            changed = deepcopy(wire)
            del changed['miracle_offers'][0]['returns'][0][field]
            with self.subTest(missing=field):
                with self.assertRaises(ValueError): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)

    def test_morr_and_shallya_outcomes_never_mix_or_form_an_empty_effect(self):
        wire = faith_scene_context_document(context(source=morr_offer()))
        for mutation in ('shallya-deity', 'other-deity', 'mixed', 'empty', 'absent', 'null', 'missing-recoveries'):
            changed = deepcopy(wire)
            row = changed['miracle_offers'][0]
            if mutation == 'shallya-deity': row['deity'] = 'shallya'
            elif mutation == 'other-deity': row['deity'] = 'rhya'
            elif mutation == 'mixed':
                row['recoveries'] = faith_scene_context_document(context())['miracle_offers'][0]['recoveries']
            elif mutation == 'empty': row['returns'] = []
            elif mutation == 'absent': del row['returns']
            elif mutation == 'null': row['returns'] = None
            else: del row['recoveries']
            with self.subTest(mutation=mutation):
                with self.assertRaises((TypeError, ValueError)): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)
        changed = deepcopy(wire)
        changed['miracle_offers'][0]['returns'][0].update(wound_sequences=[1], profile_wounds=1)
        with self.assertRaises(ValueError): parse_faith_scene_context(changed)
        with self.assertRaises(ValidationError): validator().validate(changed)

    def test_morr_return_aliases_and_actor_references_keep_actual_source_scope(self):
        wire = faith_scene_context_document(context(source=morr_offer()))
        for same_target in (False, True):
            changed = deepcopy(wire)
            row = changed['miracle_offers'][0]['returns'][0]
            another = deepcopy(row)
            if same_target: another['id'] = 'another:return'
            else: another['target_id'] = 'minion1'
            changed['miracle_offers'][0]['returns'].append(another)
            with self.subTest(same_target=same_target), self.assertRaises(ValueError):
                parse_faith_scene_context(changed)
        changed = deepcopy(wire)
        changed['miracle_offers'][0]['returns'][0]['target_id'] = 'absent'
        with self.assertRaises(ValueError): parse_faith_scene_context(changed).validate_actors(('pc', 'minion1'))
        for field, value in (('returns', []), ('body_restoration_confirmed', 1),
                ('body_function', None), ('wound_sequences', [1]), ('usable_hands', ['left'])):
            forged = deepcopy(context(source=morr_offer()))
            row = forged.miracle_offers[0]
            target = row if field == 'returns' else (row.returns[0].body_function
                if field == 'usable_hands' else row.returns[0])
            object.__setattr__(target, field, value)
            with self.subTest(field=field), self.assertRaises((TypeError, ValueError)):
                faith_scene_context_document(forged)

    def test_missing_null_and_empty_offer_fields_mean_no_offers_and_emit_no_field(self):
        wire = dict(gm_confirmation_id='gm:actual-scene', consciousness=[], terminal_wounds=[])
        for raw in (wire, {**wire, 'miracle_offers': None}, {**wire, 'miracle_offers': []}):
            with self.subTest(raw=raw):
                validator().validate(raw)
                source = parse_faith_scene_context(raw)
                self.assertEqual(source.miracle_offers, ())
                self.assertNotIn('miracle_offers', faith_scene_context_document(source))
        self.assertEqual(parse_faith_miracle_offers(None), ())

    def test_timing_cost_deity_and_commands_have_no_alias_or_implicit_default(self):
        wire = faith_scene_context_document(context())
        for field in ('timing', 'cost'):
            changed = deepcopy(wire)
            del changed['miracle_offers'][0][field]
            with self.subTest(missing=field):
                with self.assertRaises(ValueError): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)
        for field, value in (('timing', 'reaction'), ('timing', 'OWN_TURN'), ('cost', 'prayer'),
                ('deity', 'morr'), ('deity', 'rhya'), ('deity', 'Shallya'), ('command', 'heal-all')):
            changed = deepcopy(wire)
            changed['miracle_offers'][0][field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)

    def test_wire_enum_fields_reject_native_enums_bool_numbers_and_non_arrays(self):
        wire = faith_scene_context_document(context())
        for field in ('deity', 'timing', 'cost'):
            for value in (None, True, 1, {}, [], OtherDeity.SHALLYA, DeityId.SHALLYA):
                changed = deepcopy(wire)
                changed['miracle_offers'][0][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(TypeError):
                    parse_faith_scene_context(changed)
        for value in (True, 1, {}, (), 'offers'):
            with self.subTest(value=value):
                with self.assertRaises(TypeError): parse_faith_scene_context({**wire, 'miracle_offers': value})
                with self.assertRaises(ValidationError): validator().validate({**wire, 'miracle_offers': value})

    def test_recovery_has_exact_integer_bool_limb_and_body_types(self):
        wire = faith_scene_context_document(context())
        bad = (('profile_wounds', True), ('profile_wounds', -1), ('profile_wounds', '1'),
            ('wound_sequences', [True]), ('wound_sequences', [0]), ('wound_sequences', [1.5]),
            ('still_breathing_confirmed', 1), ('still_breathing_confirmed', None),
            ('body_recoverable_confirmed', False), ('regrown_limbs', ['both_arms']),
            ('body_function', True))
        for field, value in bad:
            changed = deepcopy(wire)
            changed['miracle_offers'][0]['recoveries'][0][field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises((TypeError, ValueError)): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)
        for field, value in (('conscious', 1), ('usable_hands', ['both']),
                ('usable_hands', ['left', 'left']), ('voluntary_actions_allowed', 0)):
            changed = deepcopy(wire)
            changed['miracle_offers'][0]['recoveries'][0]['body_function'][field] = value
            with self.subTest(body=field):
                with self.assertRaises((TypeError, ValueError)): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)

    def test_regrowth_requires_body_function_and_unconscious_function_cannot_allow_actions(self):
        wire = faith_scene_context_document(context())
        for body in (None, {'conscious': False, 'usable_hands': [],
                'voluntary_actions_allowed': True, 'voluntary_movement_allowed': False}):
            changed = deepcopy(wire)
            changed['miracle_offers'][0]['recoveries'][0]['body_function'] = body
            with self.subTest(body=body):
                with self.assertRaises(ValueError): parse_faith_scene_context(changed)
                with self.assertRaises(ValidationError): validator().validate(changed)

    def test_aliases_foreign_gm_and_absent_actor_references_are_rejected(self):
        wire = faith_scene_context_document(context())
        for mutation in ('offer', 'recovery', 'target', 'gm'):
            changed = deepcopy(wire)
            row = changed['miracle_offers'][0]
            if mutation == 'offer': changed['miracle_offers'].append(deepcopy(row))
            elif mutation == 'recovery': row['recoveries'].append(deepcopy(row['recoveries'][0]))
            elif mutation == 'target':
                other = deepcopy(row['recoveries'][0]); other['id'] = 'another-recovery'; row['recoveries'].append(other)
            else: row['gm_confirmation_id'] = 'gm:foreign'
            with self.subTest(mutation=mutation), self.assertRaises((TypeError, ValueError)):
                parse_faith_scene_context(changed)
        for field in ('actor_ids', 'target_id'):
            changed = deepcopy(wire)
            row = changed['miracle_offers'][0]
            if field == 'actor_ids': row[field] = ['absent']
            else: row['recoveries'][0][field] = 'absent'
            source = parse_faith_scene_context(changed)
            with self.subTest(field=field), self.assertRaises(ValueError): source.validate_actors(('pc', 'minion1'))

    def test_encoder_rechecks_typed_original_source_and_nested_mutations(self):
        for path, value in (('cost', 'action'), ('recoveries', []), ('actor_ids', ['pc']),
                ('profile_wounds', True), ('still_breathing_confirmed', 1), ('usable_hands', ['left'])):
            forged = deepcopy(context())
            row = forged.miracle_offers[0]
            target = row if path in ('cost', 'recoveries', 'actor_ids') else (
                row.recoveries[0].body_function if path == 'usable_hands' else row.recoveries[0])
            object.__setattr__(target, path, value)
            with self.subTest(path=path), self.assertRaises((TypeError, ValueError)):
                faith_scene_context_document(forged)
        with self.assertRaises(TypeError): faith_miracle_offers_document([offer()])
        with self.assertRaises(TypeError): faith_miracle_offers_document((True,))

    def test_current_json1_simulation_and_balance_preserve_offers_and_validate_actor_membership(self):
        for value in (offer(), morr_offer()):
            self.check_public_sources(value)

    def check_public_sources(self, value):
        for balance in (False, True):
            raw = document(balance=balance)
            key = 'template' if balance else 'scenario'
            raw[key]['battlefield'] = dict(initial_range='close', two_handed_max_range='long',
                faith_context=faith_scene_context_document(context(source=value)))
            raw[key]['facts']['can_leave_zone'] = True
            if balance: raw['generation']['facts'] = deepcopy(raw[key]['facts'])
            for member in raw[key]['party']: member['policy'] = 'automatic_combat'
            validate = validate_pc_melee_balance_document if balance else validate_pc_melee_simulation_document
            parse = parse_pc_melee_balance_request if balance else parse_pc_melee_simulation_request
            validate(raw)
            command = parse(json.dumps(raw))
            source = command.request.template if balance else command.request.scenario
            self.assertEqual(source.battlefield.faith_context.miracle_offers, (value,))
            self.assertEqual(scenario_document(source)['battlefield']['faith_context'], raw[key]['battlefield']['faith_context'])
            self.assertEqual(raw['schema_version'], '1')
            raw[key]['battlefield']['faith_context']['miracle_offers'][0]['actor_ids'] = ['absent']
            with self.assertRaises(ValueError): parse(json.dumps(raw))
            if value.returns:
                raw[key]['battlefield']['faith_context']['miracle_offers'][0]['actor_ids'] = ['pc']
                raw[key]['battlefield']['faith_context']['miracle_offers'][0]['returns'][0]['target_id'] = 'absent'
                with self.assertRaises(ValueError): parse(json.dumps(raw))
