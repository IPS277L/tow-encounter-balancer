"""Ignore Armour preserves protection granted independently of worn Armour."""
from copy import deepcopy
from dataclasses import replace
from importlib.resources import files
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from jsonschema import Draft202012Validator, ValidationError
from tests.helpers import SequenceRandom
from tests.unit.test_k1_attack_resolution import attack_request
from tests.unit.test_faith_ongoing_prayers import source, battlefield, breached
from towr.adapters._json_common import resilience_document
from towr.domain.attack_models import ResilienceProfile, DamageImpactSpec, DamageProfile, ImpactOutcome
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_prayer_effect_models import pc_prayer_resilience
from towr.domain.talent_armour_bane_models import lower_armour_bane_resilience
from towr.rules.attack_resolution import resolve_attack


class ResilienceNonArmourTests(TestCase):
    def test_non_armour_is_part_of_bonus_and_does_not_change_total(self):
        actual = ResilienceProfile(3, 3, non_armour_bonus=1)
        self.assertEqual((actual.total, actual.without_armour), (6, 4))
        self.assertTrue(actual.is_armoured)
        blessing = ResilienceProfile(3, 1, non_armour_bonus=1)
        self.assertEqual((blessing.total, blessing.without_armour), (4, 4))
        self.assertFalse(blessing.is_armoured)
        self.assertTrue(replace(blessing, armoured=True).is_armoured)
        self.assertFalse(replace(actual, armoured=False).is_armoured)

    def test_default_profiles_preserve_previous_meaning(self):
        for toughness, bonus in ((0, 0), (3, 0), (4, 2)):
            actual = ResilienceProfile(toughness, bonus)
            self.assertEqual(actual.total, toughness+bonus)
            self.assertEqual(actual.without_armour, toughness)
            self.assertEqual(actual.is_armoured, bonus > 0)
            self.assertNotIn('non_armour_bonus', resilience_document(actual))

    def test_non_armour_requires_an_exact_bounded_integer(self):
        for value in (True, 1.0, '1', None):
            with self.subTest(value=value), self.assertRaises(TypeError):
                ResilienceProfile(3, 2, non_armour_bonus=value)
        for value in (-1, 3):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ResilienceProfile(3, 2, non_armour_bonus=value)

    def attack(self, **facts):
        resilience = ResilienceProfile(3, 3, non_armour_bonus=1,
            mundane_armour_ward=facts.pop('ward', False))
        impact = DamageImpactSpec(DamageProfile(3), resilience, ignores_armour=True, **facts)
        request = attack_request(defender=False, impact_spec=impact)
        result = resolve_attack(request, SequenceRandom((1, 10, 10)))
        return request, result

    def test_actual_ignoring_attack_retains_non_armour_and_prevents_a_false_wound(self):
        _, result = self.attack()
        self.assertEqual(result.damage, 4)
        self.assertEqual(result.effective_resilience, 4)
        self.assertIs(result.impact, ImpactOutcome.STAGGERED)

    def test_ward_still_cancels_only_mundane_ignore(self):
        _, mundane = self.attack(ward=True)
        _, magical = self.attack(ward=True, magical_source=True)
        _, separate = self.attack(ward=True, armour_ignoring_magical_source=True)
        self.assertEqual(mundane.effective_resilience, 6)
        self.assertEqual(magical.effective_resilience, 4)
        self.assertEqual(separate.effective_resilience, 4)
        self.assertFalse(separate.impact_spec.magical_source)

    def test_canonical_attack_evidence_recomputes_same_protection(self):
        from towr.domain._pc_attack_evidence import _canonical_attack
        request, actual = self.attack(armour_ignoring_magical_source=True)
        _canonical_attack(request, deepcopy(actual))
        with self.assertRaises(ValueError):
            _canonical_attack(request, replace(actual, effective_resilience=3, impact=ImpactOutcome.WOUND))

    def test_corrupted_nested_profile_cannot_drop_non_armour_at_damage_boundary(self):
        profile = ResilienceProfile(3, 3, non_armour_bonus=1)
        object.__setattr__(profile, 'non_armour_bonus', True)
        with self.assertRaises(TypeError):
            request = attack_request(defender=False, impact_spec=DamageImpactSpec(
                DamageProfile(3), profile, ignores_armour=True))
            resolve_attack(request, SequenceRandom((1, 10, 10)))

    def test_shield_prayer_adds_only_non_armour_protection_with_actual_paid_source(self):
        paid = source(PrayerId.SHIELD_OF_MYRMIDIA)
        frame = SimpleNamespace(source=SimpleNamespace(id='battle'), battlefield=battlefield())
        for base in (ResilienceProfile(3), ResilienceProfile(3, 2)):
            with patch('towr.domain.pc_prayer_effect_models.pc_active_prayer_sources', return_value=(paid,)):
                actual = pc_prayer_resilience(frame, 'ally', base)
            self.assertEqual(actual.bonus, base.bonus+1)
            self.assertEqual(actual.non_armour_bonus, 1)
            self.assertEqual(actual.without_armour, base.toughness+1)
            self.assertEqual(actual.is_armoured, base.is_armoured)
        with patch('towr.domain.pc_prayer_effect_models.pc_active_prayer_sources', return_value=(breached(paid),)):
            self.assertEqual(pc_prayer_resilience(frame, 'ally', base), base)

    def test_source_document_retains_part_of_bonus_and_rejects_corruption(self):
        profile = ResilienceProfile(3, 3, non_armour_bonus=1, armoured=True, mundane_armour_ward=True)
        raw = resilience_document(profile)
        self.assertEqual(ResilienceProfile(**raw), profile)
        self.assertEqual(raw['bonus'], 3)
        self.assertEqual(raw['non_armour_bonus'], 1)
        forged = deepcopy(profile)
        object.__setattr__(forged, 'non_armour_bonus', 4)
        with self.assertRaises(ValueError): resilience_document(forged)

    def test_current_family_schema_fragments_admit_optional_field_and_reject_wrong_types(self):
        names = ('pc-melee-common.schema.json', 'magic-common.schema.json',
            'melee-simulation-request-v1.schema.json', 'mixed-simulation-request-v1.schema.json',
            'ranged-simulation-request-v1.schema.json')
        def fragments(raw):
            if isinstance(raw, dict):
                if {'toughness', 'bonus'} <= raw.get('properties', {}).keys():yield raw
                for value in raw.values():yield from fragments(value)
            elif isinstance(raw, list):
                for value in raw:yield from fragments(value)
        for name in names:
            with self.subTest(schema=name):
                raw=json.loads(files('towr.adapters.schemas').joinpath(name).read_text(encoding='utf-8'))
                matches=tuple(fragments(raw));self.assertEqual(len(matches), 1)
                validator=Draft202012Validator(matches[0])
                validator.validate(resilience_document(ResilienceProfile(3, 3, non_armour_bonus=1)))
                validator.validate({'toughness':3, 'bonus':2})
                for invalid in (True, -1, '1'):
                    with self.assertRaises(ValidationError):
                        validator.validate({'toughness':3, 'bonus':2, 'non_armour_bonus':invalid})

    def test_armour_bane_applies_to_independent_protection_after_ignoring_armour(self):
        lowered=lower_armour_bane_resilience(ResilienceProfile(3, 3, non_armour_bonus=1))
        self.assertEqual((lowered.total,lowered.without_armour),(5,3))
        self.assertEqual(lowered.non_armour_bonus,0)
        self.assertEqual(lower_armour_bane_resilience(ResilienceProfile(3, 2)), ResilienceProfile(3, 1))
