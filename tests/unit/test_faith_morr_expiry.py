"""Canonical paid turn expiry preserves protected injury and mortal causes."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
import pickle

from tests.unit.test_faith_morr_death import protection,fixed_wound,released
from tests.unit.test_faith_morr_recover import standard_recover
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_morr_expiry_models import MorrWoundEffectExpiry
from towr.domain.turn_models import CombatTurnEndRequest
from towr.domain.wound_expiry_models import (
    TimedWoundCondition,WoundEffectExpiryRequest,resolve_wound_effect_expiry,
)
from towr.rules.turn_resolution import end_combat_turn


def expiry(body,timed,*,label='expire',independent=frozenset()):
    # A real paid action and real closing clock; the standard Recover here
    # deliberately selects no Condition, so its subject body is unchanged.
    paid=standard_recover(body,label=label+':recover',remove_staggered=False,remove_prone=False)
    closing=CombatTurnEndRequest(label+':end',paid.round_state,'hero')
    return resolve_wound_effect_expiry(WoundEffectExpiryRequest(closing.id+':wound-expiry',
        'hero',body,timed,closing,end_combat_turn(closing),independent_conditions=independent))


class MorrWoundExpiryTests(TestCase):
    def test_actual_due_effect_expires_without_healing_its_wound(self):
        wound=fixed_wound(6)
        source=TimedWoundCondition(wound.state.active_wound_effects[0],wound.request_id,2)
        result=expiry(wound.state,(source,))
        receipt=MorrWoundEffectExpiry(result)
        self.assertEqual(receipt.target_id,'hero')
        self.assertEqual(result.expired_sources,(source,))
        self.assertEqual(result.remaining_sources,())
        self.assertEqual(result.state.active_wound_effects,())
        self.assertFalse(result.state.conditions.has(Condition.DRAINED))
        self.assertEqual(result.state.wounds,wound.state.wounds)
        self.assertFalse(result.state.wounds[0].healed)
        self.assertEqual(result.state.dead,wound.state.dead)
        self.assertEqual(pickle.loads(pickle.dumps(result)),result)

    def test_independent_condition_source_survives_its_wound_effect(self):
        wound=fixed_wound(6)
        timed=(TimedWoundCondition(wound.state.active_wound_effects[0],wound.request_id,2),)
        result=expiry(wound.state,timed,independent=frozenset((Condition.DRAINED,)))
        self.assertTrue(result.state.conditions.has(Condition.DRAINED))
        self.assertEqual(result.state.active_wound_effects,())

    def test_other_wound_condition_source_and_future_deadline_are_retained(self):
        first=fixed_wound(6)
        second=fixed_wound(6,first.state,'second',daily_wounds=first.daily_wounds,
            consumed=first.consumed_pending_ids)
        old,new=second.state.active_wound_effects
        a=TimedWoundCondition(old,first.request_id,2)
        b=TimedWoundCondition(new,second.request_id,3)
        result=expiry(second.state,(a,b))
        self.assertEqual(result.state.active_wound_effects,(new,))
        self.assertTrue(result.state.conditions.has(Condition.DRAINED))
        self.assertEqual(result.remaining_sources,(b,))
        self.assertEqual(result.state.wounds,second.state.wounds)

    def test_expiry_then_next_wound_preserves_actual_daily_and_consumed_sources(self):
        first=fixed_wound(6)
        ledger=append_morr_mortality(protection(),MorrFixedCharacterWound(first))
        timed=(TimedWoundCondition(first.state.active_wound_effects[0],first.request_id,2),)
        expired=append_morr_mortality(ledger,MorrWoundEffectExpiry(expiry(ledger.state,timed)))
        second=fixed_wound(3,expired.state,'next',daily_wounds=expired.daily_wounds,
            consumed=first.consumed_pending_ids)
        after=append_morr_mortality(expired,MorrFixedCharacterWound(second))
        self.assertEqual(after.daily_wounds,second.daily_wounds)
        self.assertEqual(len(after.state.wounds),2)
        self.assertFalse(after.dead)

    def test_expiring_drained_never_clears_an_existing_terminal_cause(self):
        first=fixed_wound(6)
        injured=append_morr_mortality(protection(),MorrFixedCharacterWound(first))
        fatal=fixed_wound(24,injured.state,'terminal',daily_wounds=injured.daily_wounds,
            consumed=first.consumed_pending_ids)
        protected=append_morr_mortality(injured,MorrFixedCharacterWound(fatal))
        timed=(TimedWoundCondition(first.state.active_wound_effects[0],first.request_id,2),)
        expired=append_morr_mortality(protected,MorrWoundEffectExpiry(expiry(protected.state,timed)))
        self.assertEqual(expired.pending_causes,protected.pending_causes)
        self.assertEqual(expired.state.wounds,protected.state.wounds)
        self.assertEqual(expired.daily_wounds,protected.daily_wounds)
        self.assertFalse(expired.dead)
        self.assertTrue(append_morr_mortality(expired,released(expired.current_contact)).dead)

    def test_foreign_stale_aliased_and_repeated_expiry_are_rejected(self):
        first=fixed_wound(6);timed=(TimedWoundCondition(first.state.active_wound_effects[0],first.request_id,2),)
        result=expiry(first.state,timed)
        for changes in ({'target_id':'foe'}, {'id':'alias'}, {'timed_sources':(timed[0],timed[0])},
                {'timed_sources':(replace(timed[0],deadline_round=1),)}):
            with self.subTest(changes=changes),self.assertRaises((ValueError,TypeError)):
                replace(result.source,**changes)
        future=expiry(first.state,(replace(timed[0],deadline_round=3),))
        self.assertEqual(future.state,first.state)
        with self.assertRaisesRegex(ValueError,'actual due'):MorrWoundEffectExpiry(future)
        ledger=append_morr_mortality(protection(),MorrFixedCharacterWound(first))
        receipt=MorrWoundEffectExpiry(result)
        after=append_morr_mortality(ledger,receipt)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(after,receipt)

    def test_cached_result_types_and_unexecuted_turn_cannot_witness_expiry(self):
        first=fixed_wound(6);timed=(TimedWoundCondition(first.state.active_wound_effects[0],first.request_id,2),)
        result=expiry(first.state,timed)
        forged=deepcopy(result)
        object.__setattr__(forged.state,'dead',0)
        with self.assertRaises((ValueError,TypeError)):MorrWoundEffectExpiry(forged)
        forged=deepcopy(result)
        object.__setattr__(forged.source.injury.wounds[0],'treated',0)
        with self.assertRaises((ValueError,TypeError)):MorrWoundEffectExpiry(forged)
        forged=deepcopy(result)
        object.__setattr__(forged.source.turn_end,'round_complete',0)
        with self.assertRaises((ValueError,TypeError)):MorrWoundEffectExpiry(forged)
        clock=result.source.closing_turn.state
        slot=replace(clock.active_turn.action_slots[0],execution=None)
        pending=replace(clock,active_turn=replace(clock.active_turn,action_slots=(slot,)))
        with self.assertRaises((ValueError,TypeError)):
            replace(result.source,closing_turn=replace(result.source.closing_turn,state=pending))
