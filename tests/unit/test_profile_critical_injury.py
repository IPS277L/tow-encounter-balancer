"""PG123 on numeric NPC bodies: real Test, no table/Fate/proxy Wounds."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_death import protection,released
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.injury_models import ProfileInjuryState,ProfileCriticalDeathCause,CharacterInjuryState
from towr.domain.profile_critical_injury_models import ProfileCriticalInjuryTestRequest
from towr.domain.faith_morr_profile_critical_models import MorrProfileCriticalTest
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
from towr.domain.test_models import TestRequest,TestProfile
from towr.rules.test_resolution import resolve_test
from towr.rules.profile_critical_injury_resolution import resolve_profile_critical_injury_test


def body(*,defenceless=False):
    return ProfileInjuryState(0,2,ConditionState(frozenset((Condition.CRITICALLY_INJURED,
        Condition.DEFENCELESS) if defenceless else (Condition.CRITICALLY_INJURED,))))


def completed(injury,*,label='critical:1',die=10,living=None):
    source=ProfileCriticalInjuryTestRequest(label,'hero',injury,
        TestRequest(label+':endurance',TestProfile(3,4)),living_profile_harm=living)
    return resolve_profile_critical_injury_test(source,resolve_test(source.endurance_test,SequenceRandom((die,)*3)))


class ProfileCriticalInjuryTests(TestCase):
    def test_success_and_first_failure_preserve_actual_numeric_wounds(self):
        before=body()
        self.assertEqual(completed(before,die=1).state,before)
        failed=completed(before)
        self.assertFalse(failed.fatal)
        self.assertEqual(failed.state,replace(before,conditions=before.conditions.with_condition(Condition.DEFENCELESS)))
        self.assertEqual(failed.state.wounds,0)
        self.assertIsNone(failed.state.defeat_cause)

    def test_failure_while_defenceless_is_direct_death_with_no_extra_wound(self):
        for wounds,limit in ((0,1),(1,3),(4,7)):
            before=ProfileInjuryState(wounds,limit,body(defenceless=True).conditions)
            result=completed(before)
            with self.subTest(wounds=wounds,limit=limit):
                self.assertTrue(result.fatal)
                self.assertTrue(result.state.defeated)
                self.assertEqual(result.state.wounds,before.wounds)
                self.assertEqual(result.state.wound_limit,limit)
                self.assertIs(type(result.state.defeat_cause),ProfileCriticalDeathCause)
                self.assertEqual(pickle.loads(pickle.dumps(result)),result)

    def test_actual_morr_ward_defers_only_death_then_contact_loss_executes_it(self):
        initial=protection(body())
        impaired=append_morr_mortality(initial,MorrProfileCriticalTest(completed(initial.state)))
        self.assertFalse(impaired.dead)
        self.assertEqual(impaired.pending_causes,())
        fatal=completed(impaired.state,label='critical:2')
        kept=append_morr_mortality(impaired,MorrProfileCriticalTest(fatal))
        self.assertFalse(kept.dead)
        self.assertTrue(kept.state.defeated)
        self.assertEqual(kept.state.wounds,0)
        self.assertEqual(len(kept.pending_causes),1)
        self.assertFalse(kept.body_destroyed)
        ended=append_morr_mortality(kept,released(kept.contact))
        self.assertTrue(ended.dead)
        self.assertEqual(ended.state,kept.state)

    def test_next_test_on_defeated_living_body_keeps_complete_prefix_and_once(self):
        initial=protection(body(defenceless=True))
        kept=append_morr_mortality(initial,MorrProfileCriticalTest(completed(initial.state)))
        source_id='critical:2'
        permission=MorrProfileHarmPermission(kept,source_id)
        next_result=completed(kept.state,label=source_id,die=1,living=permission)
        updated=append_morr_mortality(kept,MorrProfileCriticalTest(next_result))
        self.assertFalse(updated.dead)
        self.assertEqual(len(updated.pending_causes),1)
        with self.assertRaises(ValueError):append_morr_mortality(updated,MorrProfileCriticalTest(next_result))
        stale_id='critical:3'
        stale=completed(kept.state,label=stale_id,die=1,
            living=MorrProfileHarmPermission(kept,stale_id))
        self.assertEqual(updated.state,kept.state)
        with self.assertRaisesRegex(ValueError,'mortality prefix'):
            append_morr_mortality(updated,MorrProfileCriticalTest(stale))
        foreign=append_morr_mortality(kept,released(kept.contact))
        with self.assertRaises(ValueError):append_morr_mortality(foreign,MorrProfileCriticalTest(next_result))

    def test_absent_condition_dead_body_proxy_and_tampered_test_reject(self):
        for injury in (ProfileInjuryState(0,2),CharacterInjuryState(),completed(body(defenceless=True)).state):
            with self.subTest(injury=injury),self.assertRaises((TypeError,ValueError)):completed(injury)
        result=completed(body())
        with self.assertRaises(ValueError):
            resolve_profile_critical_injury_test(result.source_request,
                replace(result.test,trace=replace(result.test.trace,request_id='another-test')))
        forged=deepcopy(result);object.__setattr__(forged,'state',body())
        with self.assertRaises(ValueError):MorrProfileCriticalTest(forged)
        with self.assertRaises(TypeError):replace(result.source_request,living_profile_harm=True)

    def test_initial_morr_ward_cannot_relabel_explicit_critical_death_as_nonlethal_defeat(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        initial=protection(body(defenceless=True))
        actual_death=completed(initial.state).state
        with self.assertRaises(ValueError):
            replace(initial,initial_state=actual_death,initial_profile_decision=MinionDefeatDecision(
                'foe','hero',NpcDefeatDisposition.KNOCKED_OUT,True))

    def test_initial_symptoms_require_the_actual_generated_skill_not_a_defence_proxy(self):
        from tests.integration.test_pc_initial_morr_prayer import source
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind,FaithAilmentState
        from towr.domain.pc_ailment_prayer_models import validate_pc_initial_ailments
        original=source()
        symptom=FaithAilment('critical','gm:critical',FaithAilmentKind.DISEASE,
            frozenset((Condition.CRITICALLY_INJURED,)))
        context=replace(original.battlefield.faith_context,
            ailments=(FaithAilmentState('minion1',(symptom,)),))
        original=replace(original,battlefield=replace(original.battlefield,faith_context=context))
        with self.assertRaises(ValueError):validate_pc_initial_ailments(original)
        actual=replace(original.enemies[0].definition.generated_components,endurance=5).participant('minion1')
        validate_pc_initial_ailments(replace(original,enemies=(actual,)))
        # An ongoing fire uses Endurance too.
        context=replace(context,ailments=(FaithAilmentState('minion1',(
            replace(symptom,conditions=frozenset((Condition.ABLAZE,))),)),))
        with self.assertRaises(ValueError):
            validate_pc_initial_ailments(replace(original,battlefield=replace(original.battlefield,faith_context=context)))
        validate_pc_initial_ailments(replace(original,enemies=(actual,),battlefield=replace(original.battlefield,faith_context=context)))
