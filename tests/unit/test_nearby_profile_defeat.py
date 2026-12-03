"""C61 retains a GM outcome independently of actual Attack-pair decisions."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from towr.adapters._faith_json import faith_scene_context_document,parse_faith_scene_context
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.nearby_profile_defeat_models import NearbyProfileDefeatSource,nearby_profile_defeat_source
from towr.domain.pc_melee_result_models import prepare_pc_melee_state


class NearbyProfileDefeatSourceTests(TestCase):
    def scene(self,disposition):
        value=source();context=replace(value.battlefield.faith_context,
            nearby_profile_defeat_disposition=disposition)
        return replace(value,battlefield=replace(value.battlefield,faith_context=context))

    def test_exact_outcome_has_priority_and_no_defeat_never_creates_one(self):
        state=prepare_pc_melee_state(self.scene(NpcDefeatDisposition.KILLED))
        exact=MinionDefeatDecision('pc','minion1',NpcDefeatDisposition.KNOCKED_OUT,True)
        self.assertIsNone(nearby_profile_defeat_source(state,'wave','pc','minion1',defeated=True,exact_decision=exact))
        self.assertIsNone(nearby_profile_defeat_source(state,'wave','pc','minion1',defeated=False,exact_decision=None))
        actual=nearby_profile_defeat_source(state,'wave','pc','minion1',defeated=True,exact_decision=None)
        self.assertIs(actual.disposition,NpcDefeatDisposition.KILLED)
        self.assertEqual((actual.source_actor_id,actual.target_id),('pc','minion1'))
        self.assertFalse(hasattr(actual,'attacker_id'))
        self.assertEqual(replace(actual),actual)
        self.assertEqual(state.history,())

    def test_absence_does_not_infer_life_death_or_an_attack_pair(self):
        state=prepare_pc_melee_state(self.scene(None))
        self.assertIsNone(nearby_profile_defeat_source(state,'wave','pc','minion1',defeated=True,exact_decision=None))
        with self.assertRaisesRegex(ValueError,'explicit GM outcome'):
            NearbyProfileDefeatSource(state.source.battlefield.faith_context,'wave','pc','minion1')

    def test_current_json_roundtrips_both_outcomes_and_rejects_bad_source(self):
        for disposition in (None,NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                context=self.scene(disposition).battlefield.faith_context
                raw=faith_scene_context_document(context)
                self.assertEqual(parse_faith_scene_context(raw),context)
                if disposition is None:self.assertNotIn('nearby_profile_defeat_disposition',raw)
        for value in (True,'killed',NpcDefeatDisposition.DISARMED_AND_SURRENDERED):
            with self.subTest(value=value),self.assertRaises((ValueError,TypeError)):
                replace(self.scene(None).battlefield.faith_context,nearby_profile_defeat_disposition=value)
        raw=faith_scene_context_document(self.scene(None).battlefield.faith_context)
        malformed=deepcopy(raw);malformed['nearby_profile_defeat_disposition']='fled'
        with self.assertRaises((ValueError,TypeError)):parse_faith_scene_context(malformed)
