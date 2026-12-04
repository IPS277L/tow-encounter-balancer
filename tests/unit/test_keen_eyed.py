"""Actual sight permission; no invented information, bonus or language."""
from copy import deepcopy
from unittest import TestCase

from tests.support.talent_sources import free_talent, paid_talent
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.keen_eyed_models import (
    keen_eyed_available, keen_eyed_can_read_lips, prepare_keen_eyed_awareness,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier, QualityModifier, TestQuality, TestRequest, TestProfile


class KeenEyedTests(TestCase):
    def test_paid_and_creation_sources_require_actual_sight(self):
        self.assertFalse(keen_eyed_available((), ConditionState()))
        for acquire in (paid_talent, free_talent):
            talents = (acquire(TalentId.KEEN_EYED),)
            self.assertTrue(keen_eyed_available(talents, ConditionState()))
            self.assertFalse(keen_eyed_available(talents,
                ConditionState(frozenset((Condition.BLINDED,)))))
            for other in (Condition.DEAFENED, Condition.DRAINED, Condition.STAGGERED):
                self.assertTrue(keen_eyed_available(talents, ConditionState(frozenset((other,)))))

    def test_prepared_visual_test_keeps_real_profile_penalties_and_quality(self):
        talents = (free_talent(TalentId.KEEN_EYED),)
        request = TestRequest('actual:detail', TestProfile(3, 5),
            (DiceModifier('actual:obstacle', -1),),
            (QualityModifier('actual:other-grim', TestQuality.GRIM),))
        self.assertEqual(prepare_keen_eyed_awareness(talents, ConditionState(), request), request)
        with self.assertRaises(ValueError):
            prepare_keen_eyed_awareness(talents,
                ConditionState(frozenset((Condition.BLINDED,))), request)
        with self.assertRaises(ValueError):
            prepare_keen_eyed_awareness((), ConditionState(), request)

    def test_lip_reading_keeps_actual_language_and_visible_lips(self):
        talents = (free_talent(TalentId.KEEN_EYED),)
        args = dict(spoken_language='reikspiel', known_languages=('reikspiel', 'eltharin'), lips_visible=True)
        self.assertTrue(keen_eyed_can_read_lips(talents, ConditionState(), **args))
        self.assertTrue(keen_eyed_can_read_lips(talents,
            ConditionState(frozenset((Condition.DEAFENED,))), **args))
        for changes in (dict(known_languages=()), dict(spoken_language='unknown'),
                dict(lips_visible=False)):
            self.assertFalse(keen_eyed_can_read_lips(talents, ConditionState(), **(args | changes)))
        self.assertFalse(keen_eyed_can_read_lips(talents,
            ConditionState(frozenset((Condition.BLINDED,))), **args))
        self.assertFalse(keen_eyed_can_read_lips((), ConditionState(), **args))

    def test_exact_source_types_and_cold_acquisition_are_readmitted(self):
        talents = (free_talent(TalentId.KEEN_EYED),)
        for bad in ([talents[0]], (TalentId.KEEN_EYED,), ('keen_eyed',)):
            with self.assertRaises(TypeError):
                keen_eyed_available(bad, ConditionState())
        args = dict(spoken_language='reikspiel', known_languages=('reikspiel',), lips_visible=True)
        for changes in (dict(lips_visible=1), dict(known_languages=['reikspiel']),
                dict(known_languages=('reikspiel', 'reikspiel')), dict(spoken_language='')):
            with self.assertRaises((ValueError, TypeError)):
                keen_eyed_can_read_lips(talents, ConditionState(), **(args | changes))
        altered = deepcopy(talents[0])
        object.__setattr__(altered, 'acquisitions', ())
        with self.assertRaises((ValueError, TypeError)):
            keen_eyed_available((altered,), ConditionState())
