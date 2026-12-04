"""Iron Gut's precise category, acquisition and Drained boundaries."""
from copy import deepcopy
from unittest import TestCase

from tests.support.talent_sources import free_talent, paid_talent
from towr.domain.iron_gut_models import (
    IRON_GUT_RULE_ID, IngestionKind, iron_gut_prevents_illness, iron_gut_resistance_modifiers,
)
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts, validate_acquired_talents
from towr.domain.test_models import QualityModifier, TestQuality


class IronGutTests(TestCase):
    def test_only_new_food_water_illness_is_prevented_by_actual_ownership(self):
        for acquisition in (paid_talent(TalentId.IRON_GUT), free_talent(TalentId.IRON_GUT)):
            for kind in IngestionKind:
                with self.subTest(acquisition=acquisition, kind=kind):
                    self.assertEqual(iron_gut_prevents_illness((acquisition,), kind),
                        kind is IngestionKind.FOOD_WATER_ILLNESS)
        for source in ((), (free_talent(TalentId.HARDY),)):
            for kind in IngestionKind:
                self.assertFalse(iron_gut_prevents_illness(source, kind))
                self.assertEqual(iron_gut_resistance_modifiers(source, kind), ())

    def test_only_ingested_poison_and_alcohol_resistance_receive_glorious(self):
        source = (paid_talent(TalentId.IRON_GUT),)
        expected = (QualityModifier(IRON_GUT_RULE_ID, TestQuality.GLORIOUS),)
        for kind in IngestionKind:
            with self.subTest(kind=kind):
                self.assertEqual(iron_gut_resistance_modifiers(source, kind),
                    expected if kind in (IngestionKind.INGESTED_POISON, IngestionKind.ALCOHOL) else ())

    def test_drained_suppresses_the_talent_quality_but_not_food_illness_immunity(self):
        source = (paid_talent(TalentId.IRON_GUT),)
        for kind in IngestionKind:
            self.assertEqual(iron_gut_resistance_modifiers(source, kind, drained=True), ())
        self.assertTrue(iron_gut_prevents_illness(source, IngestionKind.FOOD_WATER_ILLNESS))

    def test_paid_origin_requirement_and_explicit_creation_waiver_are_preserved(self):
        paid = (paid_talent(TalentId.IRON_GUT),)
        validate_acquired_talents(paid, TalentOwnerFacts(origin=TalentOrigin.HUMAN))
        for origin in (None, TalentOrigin.HIGH_ELF, TalentOrigin.WOOD_ELF):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                validate_acquired_talents(paid, TalentOwnerFacts(origin=origin))
        for origin in (TalentOrigin.HIGH_ELF, TalentOrigin.WOOD_ELF):
            free = (free_talent(TalentId.IRON_GUT),)
            validate_acquired_talents(free, TalentOwnerFacts(origin=origin))
            self.assertTrue(iron_gut_prevents_illness(free, IngestionKind.FOOD_WATER_ILLNESS))

    def test_exact_kind_boolean_and_complete_nested_sources_are_required(self):
        talent = paid_talent(TalentId.IRON_GUT)
        for kind in ('ingested_poison', True, None):
            with self.subTest(kind=kind), self.assertRaises(TypeError):
                iron_gut_prevents_illness((talent,), kind)
            with self.subTest(kind=kind), self.assertRaises(TypeError):
                iron_gut_resistance_modifiers((talent,), kind)
        for drained in (1, 0, 'false', None):
            with self.subTest(drained=drained), self.assertRaises(TypeError):
                iron_gut_resistance_modifiers((talent,), IngestionKind.ALCOHOL, drained=drained)
        for source in ([talent], (talent, talent), (TalentId.IRON_GUT,)):
            for operation in (iron_gut_prevents_illness, iron_gut_resistance_modifiers):
                with self.subTest(source=source, operation=operation), self.assertRaises((ValueError, TypeError)):
                    operation(source, IngestionKind.FOOD_WATER_ILLNESS)
        forged = deepcopy(talent)
        object.__setattr__(forged.acquisitions[0], 'funding', 'xp')
        for operation in (iron_gut_prevents_illness, iron_gut_resistance_modifiers):
            with self.subTest(operation=operation), self.assertRaises(TypeError):
                operation((forged,), IngestionKind.ALCOHOL)
