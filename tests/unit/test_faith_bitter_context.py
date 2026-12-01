from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_ailment_prayers import cure
from towr.domain.faith_ailment_prayer_models import FaithBitterTreatmentFacts
from towr.domain.minion_defeat_models import NpcDefeatDisposition


class BitterTreatmentContextTests(TestCase):
    def test_actual_success_count_selects_the_declared_gm_complication_without_an_extra_roll(self):
        facts=FaithBitterTreatmentFacts('treatment','gm:treatment','pc','npc',('poison','disease'),(0,2))
        for successes in range(4):
            value=cure(successes)
            actual=facts.complication_for(value.test)
            self.assertEqual(actual.occurs,successes in (0,2))
            self.assertEqual(actual.test_id,value.test.source.test.id)
            self.assertEqual(actual.gm_confirmation_id,'gm:treatment')
        with self.assertRaises(ValueError):replace(facts,actor_id='npc',target_id='pc').complication_for(cure(1).test)
        from tests.helpers import SequenceRandom
        from towr.domain.faith_prayer_test_models import PrayerTestResult
        from towr.rules.test_resolution import resolve_test,KeepAllFailures
        prepared=cure(0).test.source
        nines=PrayerTestResult(prepared,resolve_test(prepared.test,SequenceRandom((9,9,9)),decisions=KeepAllFailures()))
        self.assertFalse(replace(facts,complication_on_success_counts=()).complication_for(nines).occurs)

    def test_source_types_and_available_choices_are_exact_and_do_not_accept_boolean_success_aliases(self):
        facts=FaithBitterTreatmentFacts('treatment','gm:treatment','pc','npc',('poison','disease'),())
        for values in ((True,),(-1,),(0,0),[0]):
            with self.subTest(values=values),self.assertRaises(TypeError):replace(facts,complication_on_success_counts=values)
        for values in ((),('poison','poison')):
            with self.subTest(values=values),self.assertRaises((ValueError,TypeError)):replace(facts,available_ailment_ids=values)
        self.assertIs(replace(facts,priest_defeat_disposition=NpcDefeatDisposition.KILLED).priest_defeat_disposition,
            NpcDefeatDisposition.KILLED)
        with self.assertRaises(TypeError):replace(facts,priest_defeat_disposition='killed')
