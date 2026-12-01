"""Reject only unconnected Oath enhancements, before any Prayer Test RNG."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.oath_sources import with_native_outcome_owner,context,lady,source as oath_source
from tests.unit.test_honour_bound_outcome import granted
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult
from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
from towr.domain.pc_melee_result_models import initial_pc_melee_state,_pc_test
from towr.domain.pc_prayer_test_fate_models import (
    PcPrayerTestFate,validate_pc_prayer_test_fate,validate_pc_prayer_test_oath_scope,
)
from towr.domain.test_models import Skill,TestProfile,TestRequest,SuccessModifier
from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
from towr.rules.test_resolution import KeepAllFailures,resolve_test


class NoRandomDice:
    calls=0
    def randint(self,start,end):
        self.calls+=1
        raise AssertionError('unconnected Oath enhancement must fail before RNG')


def prepared(*,reason=4,skill=6,gm=None,lady_only=False):
    scene=automatic_source(pc_count=1,enemy_count=1)
    member=scene.party[0]
    member=replace(member,pc=replace(member.pc,reason=reason,willpower=skill))
    scene=replace(scene,party=(member,))
    if lady_only:
        from towr.domain.oath_context_models import OathBattleContext
        member=replace(member,talents=(lady(free=True),),oath_context=OathBattleContext('gm:lady',True),
            talent_facts=oath_source().talent_facts)
        scene=replace(scene,party=(member,))
    else:scene=with_native_outcome_owner(scene,gm_context=gm)
    state=initial_pc_melee_state(scene);actor=scene.pc_activation_order[0]
    return state,PrayerTestRequest(actor,Skill.WILLPOWER,_pc_test(state,actor,'actual:prayer-willpower',Skill.WILLPOWER))


class PrayerOathAdmissionTests(TestCase):
    def test_actual_free_glorious_marker_stops_before_rng_and_cannot_be_recorded_as_ordinary_fate(self):
        state,base=prepared()
        self.assertTrue(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        rng=NoRandomDice()
        with self.assertRaisesRegex(ValueError,'Oath use-bank consumer before RNG'):
            resolve_pc_prayer_test(state,base,rng,KeepAllFailures())
        self.assertEqual(rng.calls,0)
        actual=PrayerTestResult(base,resolve_test(base.test,SequenceRandom((1,)*12),decisions=KeepAllFailures()))
        with self.assertRaisesRegex(ValueError,'Oath use-bank consumer'):
            PcPrayerTestFate(base,actual)
        with self.assertRaisesRegex(ValueError,'Oath use-bank consumer'):
            validate_pc_prayer_test_oath_scope(None,base)

    def test_selected_paid_mode_without_a_marker_also_stops_before_rng(self):
        state,base=prepared(reason=2,skill=2)
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        rng=NoRandomDice()
        with self.assertRaisesRegex(ValueError,'Oath use-bank consumer before RNG'):
            resolve_pc_prayer_test(state,base,rng,KeepAllFailures())
        self.assertEqual(rng.calls,0)
        from towr.domain.pc_melee_result_models import PcFateDecline
        result=PrayerTestResult(base,resolve_test(base.test,SequenceRandom((10,10)),decisions=KeepAllFailures()))
        receipt=PcPrayerTestFate(base,result,PcFateDecline(base.actor_id,base.test.id,'test',
            state.source.participant(base.actor_id).fate_policy))
        with self.assertRaisesRegex(ValueError,'Oath use-bank consumer before RNG'):
            validate_pc_prayer_test_fate(state,receipt)

    def test_actual_unmitigated_outcome_cannot_enter_the_receipt_without_its_oath_owner(self):
        base=PrayerTestRequest('pc',Skill.WILLPOWER,TestRequest('actual:exceptional-prayer',TestProfile(3,4)))
        outcome,_,_=granted(base.test)
        result=PrayerTestResult(base,outcome)
        with self.assertRaisesRegex(ValueError,'connected Oath use-bank consumer'):
            PcPrayerTestFate(base,result)

    def test_lady_only_used_honour_and_nonqualifying_context_keep_their_ordinary_test(self):
        choices=(dict(lady_only=True),
            dict(gm=context(honour_bound_used_this_session=True,unmitigated_success_scope_confirmed=True)),
            dict(gm=replace(context(unmitigated_success_scope_confirmed=True),combat_tests_fulfil_oath_confirmed=False)))
        for choice in choices:
            with self.subTest(choice=choice):
                state,base=prepared(**choice)
                self.assertTrue(state.oaths)
                receipt=resolve_pc_prayer_test(state,base,SequenceRandom((1,)*12),KeepAllFailures())
                self.assertIsNone(receipt.glorious)
                self.assertEqual(validate_pc_prayer_test_fate(state,receipt),state.participant(base.actor_id).fate)

    def test_available_oath_does_not_block_tests_its_automatic_outcome_cannot_improve(self):
        state,base=prepared(reason=2,skill=2)
        actual=replace(base,test=replace(base.test,success_modifiers=(SuccessModifier('actual:no-legal-success',-2),)))
        receipt=resolve_pc_prayer_test(state,actual,SequenceRandom((10,10)),KeepAllFailures())
        self.assertIsNone(receipt.result.test.honour_bound)
        self.assertEqual(validate_pc_prayer_test_fate(state,receipt),state.participant(base.actor_id).fate)

    def test_old_paid_mode_cannot_hide_the_free_mode_after_the_current_bank_is_empty(self):
        from towr.domain.fate_models import FateSessionState
        state,base=prepared(reason=2,skill=2)
        member=state.source.party[0]
        current=initial_pc_melee_state(replace(state.source,party=(replace(member,
            fate=FateSessionState(member.fate.session_id,member.actor_id,0,0)),)))
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        rng=NoRandomDice()
        with self.assertRaisesRegex(ValueError,'Oath use-bank consumer before RNG'):
            resolve_pc_prayer_test(current,base,rng,KeepAllFailures())
        self.assertEqual(rng.calls,0)
