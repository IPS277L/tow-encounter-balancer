"""Actual Prayer Oath resource consumption and stale preparation guards."""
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
        raise AssertionError('stale Oath preparation must fail before RNG')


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
    def test_paid_lady_action_keeps_the_prepared_non_recover_injury_price(self):
        # A pure physical projection boundary: actual K1 start/slot and an
        # explicit current wound restriction, not a forged native history.
        from towr.domain.injury_models import WoundRestriction,WoundRestrictionEffect,WoundEffectDuration,WoundRecord,WoundEntryId
        from towr.domain.condition_models import Condition
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_oath_models import PcLadyPrayerProof,build_pc_lady_prayer,project_pc_oath_step_updates
        from towr.domain.talent_lady_prayer_models import execute_lady_prayer,lady_prayer_declaration
        from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
        state,_=prepared(lady_only=True)
        actor=state.source.pc_activation_order[0]
        start=start_combat_turn(CombatTurnStartRequest('actual:lady-first-turn',state.round_state,actor))
        slot=reserve_combat_action_slot(CombatActionSlotRequest('actual:lady-slot',start.state,actor,
            lady_prayer_declaration(),ActionSlotGrant.STANDARD))
        member=state.participant(actor)
        restriction=WoundRestrictionEffect(1,WoundRestriction.NON_RECOVER_ACTION_CAUSES_CRITICAL,
            WoundEffectDuration.UNTIL_TREATED)
        injury=replace(member.injury,wounds=(WoundRecord(1,WoundEntryId.INTERNAL_INJURY,14,(7,7),effect_resolved=True),),
            active_wound_effects=(restriction,))
        view=MorrPhysicalView(state,{'party':(replace(member,injury=injury),),
            'history':(*state.history,start),'round_state':slot.state})
        proof=PcLadyPrayerProof(execute_lady_prayer(build_pc_lady_prayer(view)))
        updates=project_pc_oath_step_updates(view,proof)
        self.assertTrue(updates['party'][0].injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(updates['party'][0].injury.wounds,injury.wounds)
        self.assertIn(restriction,updates['party'][0].injury.active_wound_effects)
        self.assertTrue(updates['oaths'][0].lady.available)
        self.assertTrue(updates['round_state'].active_turn.action_slots[0].closed)

    def test_actual_free_glorious_marker_consumes_only_its_own_session_oath(self):
        from towr.domain.pc_oath_models import actor_oath
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
        state,base=prepared()
        self.assertTrue(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        receipt=resolve_pc_prayer_test(state,base,SequenceRandom((1,)*12),KeepAllFailures())
        updates=pc_prayer_test_resource_updates(state,receipt)
        after=MorrPhysicalView(state,updates)
        self.assertEqual(validate_pc_prayer_test_fate(state,receipt),state.participant(base.actor_id).fate)
        self.assertFalse(actor_oath(after,base.actor_id).honour.available)
        self.assertEqual(len(actor_oath(after,base.actor_id).honour_uses),1)
        self.assertIsNone(receipt.glorious)
        self.assertIsNone(receipt.result.test.honour_bound)
        with self.assertRaises(ValueError):pc_prayer_test_resource_updates(after,receipt)

    def test_selected_paid_mode_preserves_raw_dice_and_consumes_one_fate_and_oath(self):
        from towr.domain.pc_oath_models import actor_oath
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
        state,base=prepared(reason=2,skill=2)
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        receipt=resolve_pc_prayer_test(state,base,SequenceRandom((10,10)),KeepAllFailures())
        self.assertEqual(receipt.result.test.successes,0)
        self.assertEqual(receipt.result.test.trace.initial_values,(10,10))
        self.assertEqual(receipt.result.test.effective_successes,2)
        self.assertIsNotNone(receipt.result.test.honour_bound)
        updates=pc_prayer_test_resource_updates(state,receipt)
        after=MorrPhysicalView(state,updates)
        self.assertEqual(after.participant(base.actor_id).fate.remaining_spends,
            state.participant(base.actor_id).fate.remaining_spends-1)
        self.assertEqual(after.participant(base.actor_id).fate.rating,state.participant(base.actor_id).fate.rating)
        self.assertFalse(actor_oath(after,base.actor_id).honour.available)
        self.assertEqual(len(actor_oath(after,base.actor_id).honour_uses),1)
        with self.assertRaises(ValueError):pc_prayer_test_resource_updates(after,receipt)

    def test_foreign_unmitigated_bank_cannot_enter_actual_native_resource_owner(self):
        from towr.domain.pc_melee_result_models import PcFateDecline
        state,base=prepared(reason=2,skill=2)
        outcome,_,_=granted(base.test,actor=base.actor_id)
        receipt=PcPrayerTestFate(base,PrayerTestResult(base,outcome),PcFateDecline(base.actor_id,
            base.test.id,'test',state.source.participant(base.actor_id).fate_policy))
        with self.assertRaises(ValueError):validate_pc_prayer_test_fate(state,receipt)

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
                self.assertIsNone(receipt.result.test.honour_bound)
                self.assertEqual(validate_pc_prayer_test_fate(state,receipt),state.participant(base.actor_id).fate)

    def test_available_oath_does_not_spend_on_a_test_with_no_legal_numeric_success(self):
        from towr.domain.pc_oath_models import actor_oath
        state,base=prepared(reason=2,skill=2)
        actual=replace(base,test=replace(base.test,success_modifiers=(SuccessModifier('actual:no-legal-success',-2),)))
        receipt=resolve_pc_prayer_test(state,actual,SequenceRandom((10,10)),KeepAllFailures())
        self.assertIsNone(receipt.result.test.honour_bound)
        self.assertEqual(validate_pc_prayer_test_fate(state,receipt),state.participant(base.actor_id).fate)
        self.assertTrue(actor_oath(state,base.actor_id).honour.available)

    def test_old_paid_mode_cannot_hide_the_free_mode_after_current_fate_is_empty(self):
        from towr.domain.fate_models import FateSessionState
        state,base=prepared(reason=2,skill=2)
        member=state.source.party[0]
        current=initial_pc_melee_state(replace(state.source,party=(replace(member,
            fate=FateSessionState(member.fate.session_id,member.actor_id,0,0)),)))
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        rng=NoRandomDice()
        with self.assertRaisesRegex(ValueError,'current prepared mode.*before RNG'):
            resolve_pc_prayer_test(current,base,rng,KeepAllFailures())
        self.assertEqual(rng.calls,0)

    def test_later_test_prepares_from_the_consumed_bank_without_native_frame(self):
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
        from towr.domain.pc_oath_models import actor_oath
        state,base=prepared(reason=2,skill=2)
        first=resolve_pc_prayer_test(state,base,SequenceRandom((10,10)),KeepAllFailures())
        updates=pc_prayer_test_resource_updates(state,first)
        after=MorrPhysicalView(state,updates)
        second=PrayerTestRequest(base.actor_id,Skill.WILLPOWER,_pc_test(after,base.actor_id,
            'actual:prayer-second',Skill.WILLPOWER))
        receipt=resolve_pc_prayer_test(after,second,SequenceRandom((10,10)),KeepAllFailures())
        final=MorrPhysicalView(after,pc_prayer_test_resource_updates(after,receipt))
        self.assertIsNone(receipt.result.test.honour_bound)
        self.assertEqual(final.participant(base.actor_id).fate,after.participant(base.actor_id).fate)
        self.assertEqual(actor_oath(final,base.actor_id),actor_oath(after,base.actor_id))
        self.assertEqual(state.history,final.history)

    def test_npc_glorious_uses_actual_oath_without_any_pc_fate(self):
        from tests.unit.test_talent_actor_source import npc
        from tests.support.oath_sources import honour
        from towr.domain.pc_prayer_action_models import pc_prayer_test_request
        from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
        from towr.domain.pc_oath_models import actor_oath
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        scene=automatic_source(pc_count=1,enemy_count=1)
        creature=replace(npc(),talents=(honour(),),oath_context=context(),reason=3,willpower=4)
        state=initial_pc_melee_state(replace(scene,enemies=(creature.participant('minion1'),)))
        base=pc_prayer_test_request(state,'minion1','actual:npc:prayer',Skill.WILLPOWER)
        self.assertTrue(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        receipt=resolve_pc_prayer_test(state,base,SequenceRandom((1,)*12),KeepAllFailures())
        updates=pc_prayer_test_resource_updates(state,receipt)
        after=MorrPhysicalView(state,updates)
        self.assertIsNone(validate_pc_prayer_test_fate(state,receipt))
        self.assertEqual(after.party,state.party)
        self.assertFalse(actor_oath(after,'minion1').honour.available)
        self.assertIsNone(receipt.result.test.honour_bound)
        self.assertIsNone(receipt.glorious)
        self.assertIsNone(receipt.decline)
        self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))

    def test_paid_oath_then_ordinary_glorious_use_the_same_current_fate_prefix(self):
        from towr.domain.fate_models import FateSessionState
        from towr.domain.pc_melee_models import PcGloriousPolicy
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_prayer_test_fate_models import pc_prayer_test_resource_updates
        from towr.domain.pc_oath_models import actor_oath
        state,_=prepared(reason=2,skill=2)
        member=state.source.party[0];actor=member.actor_id
        member=replace(member,fate=FateSessionState(member.fate.session_id,actor,2,2),
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),0,0))
        state=initial_pc_melee_state(replace(state.source,party=(member,)))
        base=PrayerTestRequest(actor,Skill.WILLPOWER,_pc_test(state,actor,'actual:first-paid-oath',Skill.WILLPOWER))
        first=resolve_pc_prayer_test(state,base,SequenceRandom((10,10)),KeepAllFailures())
        after=MorrPhysicalView(state,pc_prayer_test_resource_updates(state,first))
        self.assertIsNotNone(first.result.test.honour_bound)
        self.assertEqual(after.participant(actor).fate.remaining_spends,1)
        next_base=PrayerTestRequest(actor,Skill.WILLPOWER,_pc_test(after,actor,'actual:second-glorious',Skill.WILLPOWER))
        second=resolve_pc_prayer_test(after,next_base,SequenceRandom((10,10,1,1)),KeepAllFailures())
        final=MorrPhysicalView(after,pc_prayer_test_resource_updates(after,second))
        self.assertIsNotNone(second.glorious)
        self.assertIsNone(second.result.test.honour_bound)
        self.assertEqual(final.participant(actor).fate.remaining_spends,0)
        self.assertEqual(len(final.participant(actor).fate.spends),2)
        self.assertEqual(actor_oath(final,actor),actor_oath(after,actor))
        with self.assertRaises(ValueError):pc_prayer_test_resource_updates(state,second)

    def test_drained_suppresses_oath_glorious_when_paid_outcome_is_not_permitted(self):
        from towr.domain.condition_models import Condition
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_oath_models import actor_oath
        from towr.domain.pc_melee_models import PcFatePolicy
        state,_=prepared()
        definition=replace(state.source.party[0],fate_policy=PcFatePolicy.DECLINE_OPTIONAL_FATE)
        state=initial_pc_melee_state(replace(state.source,party=(definition,)))
        actor=state.source.pc_activation_order[0]
        member=state.participant(actor)
        after=MorrPhysicalView(state,{'party':(replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.DRAINED))),)})
        base=PrayerTestRequest(actor,Skill.WILLPOWER,_pc_test(after,actor,'actual:drained-prayer',Skill.WILLPOWER))
        receipt=resolve_pc_prayer_test(after,base,SequenceRandom((1,)*12),KeepAllFailures())
        self.assertIsNone(receipt.result.test.honour_bound)
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID for row in base.test.quality_modifiers))
        self.assertTrue(actor_oath(after,actor).honour.available)
        self.assertEqual(validate_pc_prayer_test_fate(after,receipt),member.fate)
