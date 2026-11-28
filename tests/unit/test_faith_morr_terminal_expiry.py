"""Real terminal sources and a clock-checked genuinely actionless expiry.

These are core sources, not fabricated native battle prefixes or paid actions.
"""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
from unittest import TestCase
import pickle

from tests.unit.test_faith_morr_death import protection,fixed_wound,released
from tests.helpers import SequenceRandom
from towr.domain.condition_models import Condition
from towr.domain.critical_injury_models import (
    CriticalInjuryTestRequest,CriticalInjuryTestResult,critical_injury_state_after_test,
)
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,MorrCriticalTest,append_morr_mortality
from towr.domain.faith_morr_expiry_models import MorrActionlessWoundExpiry
from towr.domain.turn_models import (
    CombatRoundState,CombatTurnParticipant,CombatSide,CombatTurnStartRequest,
    CombatTurnEndRequest,CombatTurnEndResult,CombatActionSlotRequest,
    CombatActionDeclaration,CombatActionKind,ActionSlotGrant,
)
from towr.domain.wound_expiry_models import TimedWoundCondition
from towr.domain.test_models import TestRequest,TestProfile
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def source(*,terminal=25,another_timed=False,defenceless=False,critical=False):
    ledger=protection();previous=None;timed=[]
    totals=(6,*((6,) if another_timed else ()),*((22,) if defenceless else ()),
        *((17,) if critical else ()),*((terminal,) if terminal is not None else ()))
    for index,total in enumerate(totals):
        wound=fixed_wound(total,ledger.state,'wound:'+str(index),daily_wounds=ledger.daily_wounds,
            consumed=() if previous is None else previous.consumed_pending_ids)
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(wound))
        if total==6:
            effect=next(effect for effect in wound.state.active_wound_effects if effect.wound_sequence==index+1)
            timed.append(TimedWoundCondition(effect,wound.request_id,2+len(timed)))
        previous=wound
    clock=CombatRoundState(2,(
        CombatTurnParticipant('hero',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('away',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('foe',CombatSide.OPPOSITION)),excluded_turn_entity_ids=('away',))
    start=start_combat_turn(CombatTurnStartRequest('hero:turn',clock,'hero'))
    closing=CombatTurnEndRequest('hero:turn:end',start.state,'hero')
    after=replace(start.state,active_turn=None,completed_turn_entity_ids=('hero',))
    reason=('RULE-HEALTH-008:defenceless-turn' if ledger.state.conditions.has(Condition.DEFENCELESS)
        else 'RULE-FAITH-003:terminal-incapacity-turn')
    ended=CombatTurnEndResult(closing.id,after,start.turn,after.next_side,after.round_complete,
        ('RULE-COMBAT-001:rounds-sides-turns',reason))
    return ledger,tuple(timed),closing,ended


def expiry(*,independent=frozenset(),**kwargs):
    ledger,timed,closing,ended=source(**kwargs)
    receipt=MorrActionlessWoundExpiry('hero',ledger.state,ledger.terminal_wounds,timed,closing,ended,independent)
    return ledger,receipt


def failed_critical(ledger,*,actor='hero'):
    request=CriticalInjuryTestRequest('hero:critical',actor,ledger.state,'hero:critical:test')
    test=resolve_test(TestRequest(request.test_id,TestProfile(1,1)),SequenceRandom((10,)))
    return CriticalInjuryTestResult(request,test,critical_injury_state_after_test(request,test))


class MorrTerminalExpiryTests(TestCase):
    def test_actual_defenceless_wound_needs_no_fabricated_terminal_anatomy_for_expiry(self):
        ledger,receipt=expiry(terminal=None,defenceless=True)
        self.assertEqual(ledger.terminal_wounds,())
        self.assertEqual(receipt.terminal_wounds,())
        self.assertTrue(receipt.previous_state.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(receipt.turn_end.applied_rule_ids[-1],'RULE-HEALTH-008:defenceless-turn')
        self.assertFalse(receipt.state.conditions.has(Condition.DRAINED))
        self.assertEqual(append_morr_mortality(ledger,receipt).terminal_wounds,())

    def test_actual_fatal_critical_after_nonterminal_defenceless_keeps_protection_through_expiry(self):
        ledger,timed,closing,ended=source(terminal=None,defenceless=True)
        critical=failed_critical(ledger)
        self.assertTrue(critical.state.dead)
        after=append_morr_mortality(ledger,MorrCriticalTest(critical))
        self.assertFalse(after.state.dead)
        receipt=MorrActionlessWoundExpiry('hero',after.state,(),timed,closing,ended,critical_result=critical)
        final=append_morr_mortality(after,receipt)
        self.assertFalse(final.dead)
        self.assertEqual(final.pending_causes,after.pending_causes)
        self.assertEqual(final.terminal_wounds,())
        self.assertTrue(append_morr_mortality(final,released(final.current_contact)).dead)

    def test_actual_first_critical_failure_adds_defenceless_before_terminal_expiry(self):
        ledger,timed,closing,ended=source(critical=True)
        self.assertFalse(ledger.state.conditions.has(Condition.DEFENCELESS))
        critical=failed_critical(ledger)
        self.assertFalse(critical.state.dead)
        self.assertTrue(critical.state.conditions.has(Condition.DEFENCELESS))
        after=append_morr_mortality(ledger,MorrCriticalTest(critical))
        receipt=MorrActionlessWoundExpiry('hero',after.state,after.terminal_wounds,timed,closing,ended,
            critical_result=critical)
        self.assertEqual(receipt.turn_end.applied_rule_ids[-1],'RULE-FAITH-003:terminal-incapacity-turn')
        self.assertTrue(receipt.state.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(receipt.state.conditions.has(Condition.DRAINED))
        self.assertFalse(receipt.state.dead)
        self.assertEqual(append_morr_mortality(after,receipt).pending_causes,after.pending_causes)
        wrong=replace(ended,applied_rule_ids=(
            'RULE-COMBAT-001:rounds-sides-turns','RULE-HEALTH-008:defenceless-turn'))
        with self.assertRaises((TypeError,ValueError)):replace(receipt,turn_end=wrong)

    def test_terminal_expiry_rejects_foreign_stale_or_aliased_intervening_critical(self):
        ledger,timed,closing,ended=source(critical=True)
        critical=failed_critical(ledger)
        after=append_morr_mortality(ledger,MorrCriticalTest(critical))
        receipt=MorrActionlessWoundExpiry('hero',after.state,after.terminal_wounds,timed,closing,ended,
            critical_result=critical)
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,critical_result=failed_critical(ledger,actor='foreign'))
        for body in (ledger.state,replace(after.state,dead=True),replace(after.state,
                conditions=after.state.conditions.with_condition(Condition.STAGGERED))):
            with self.assertRaises((TypeError,ValueError)):replace(receipt,previous_state=body)
        alias=replace(critical,source_request=replace(critical.source_request,id='alias:critical'))
        aliased=replace(receipt,critical_result=alias)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(after,aliased)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(ledger,receipt)

    def test_fatal_critical_result_retains_only_the_actual_protected_mortality_difference(self):
        ledger,timed,closing,ended=source(defenceless=True)
        critical=failed_critical(ledger)
        self.assertTrue(critical.state.dead)
        after=append_morr_mortality(ledger,MorrCriticalTest(critical))
        self.assertFalse(after.state.dead)
        receipt=MorrActionlessWoundExpiry('hero',after.state,after.terminal_wounds,timed,closing,ended,
            critical_result=critical)
        self.assertEqual(receipt.turn_end.applied_rule_ids[-1],'RULE-HEALTH-008:defenceless-turn')
        self.assertEqual(append_morr_mortality(after,receipt).pending_causes,after.pending_causes)

    def test_actual_ledger_expiry_keeps_mortal_causes_daily_history_and_terminal_anatomy(self):
        ledger,receipt=expiry()
        after=append_morr_mortality(ledger,receipt)
        self.assertEqual(after.state,receipt.state)
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertEqual(after.daily_wounds,ledger.daily_wounds)
        self.assertEqual(after.terminal_wounds,ledger.terminal_wounds)
        self.assertFalse(after.dead)
        self.assertTrue(append_morr_mortality(after,released(after.current_contact)).dead)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(after,receipt)

    def test_ledger_rejects_stale_body_and_tampered_cached_derived_state(self):
        ledger,receipt=expiry()
        stale=replace(receipt,previous_state=replace(receipt.previous_state,
            conditions=receipt.previous_state.conditions.with_condition(Condition.STAGGERED)))
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(ledger,stale)
        forged=deepcopy(receipt);object.__setattr__(forged.state,'dead',True)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(ledger,forged)

    def test_actual_empty_terminal_turn_expires_due_effect_without_an_ordinary_action(self):
        ledger,receipt=expiry()
        self.assertEqual(receipt.closing_turn.state.active_turn.action_slots,())
        self.assertEqual(receipt.turn_end.completed_turn.action_slots,())
        self.assertEqual(receipt.turn_end.state.completed_turn_entity_ids,('hero',))
        self.assertEqual(receipt.turn_end.state.excluded_turn_entity_ids,('away',))
        self.assertIs(receipt.turn_end.next_side,CombatSide.OPPOSITION)
        self.assertFalse(receipt.turn_end.round_complete)
        self.assertFalse(receipt.previous_state.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(receipt.state.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(receipt.state.conditions.has(Condition.DRAINED))
        self.assertEqual(receipt.expired_sources,receipt.timed_sources)
        self.assertEqual(receipt.remaining_sources,())
        self.assertEqual(receipt.state.wounds,ledger.state.wounds)
        self.assertEqual(receipt.state.dead,ledger.state.dead)
        self.assertEqual(receipt.state.active_wound_effects,())
        self.assertEqual(receipt.source_id,receipt.closing_turn.id+':wound-expiry')
        self.assertEqual(pickle.loads(pickle.dumps(receipt)),receipt)
        with self.assertRaises(FrozenInstanceError):receipt.target_id='foe'

    def test_future_wound_source_and_explicit_independent_condition_both_survive(self):
        _,receipt=expiry(another_timed=True)
        self.assertEqual(receipt.expired_sources,(receipt.timed_sources[0],))
        self.assertEqual(receipt.remaining_sources,(receipt.timed_sources[1],))
        self.assertEqual(receipt.state.active_wound_effects,(receipt.timed_sources[1].effect,))
        self.assertTrue(receipt.state.conditions.has(Condition.DRAINED))
        _,independent=expiry(independent=frozenset((Condition.DRAINED,)))
        self.assertTrue(independent.state.conditions.has(Condition.DRAINED))
        self.assertEqual(independent.state.active_wound_effects,())

    def test_existing_defenceless_has_priority_without_creating_it_from_terminal_anatomy(self):
        _,receipt=expiry(defenceless=True)
        self.assertTrue(receipt.previous_state.conditions.has(Condition.DEFENCELESS))
        self.assertTrue(receipt.state.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(receipt.turn_end.applied_rule_ids[-1],'RULE-HEALTH-008:defenceless-turn')
        wrong=replace(receipt.turn_end,applied_rule_ids=(
            'RULE-COMBAT-001:rounds-sides-turns','RULE-FAITH-003:terminal-incapacity-turn'))
        with self.assertRaises((TypeError,ValueError)):replace(receipt,turn_end=wrong)

    def test_terminal_anatomy_that_permits_voluntary_actions_cannot_authorize_an_empty_turn(self):
        ledger,timed,closing,ended=source(terminal=24)
        with self.assertRaises((TypeError,ValueError)):
            MorrActionlessWoundExpiry('hero',ledger.state,ledger.terminal_wounds,timed,closing,ended)

    def test_empty_future_past_and_duplicate_timed_sources_are_rejected(self):
        _,receipt=expiry();row=receipt.timed_sources[0]
        for timed in ((),(replace(row,deadline_round=3),),(replace(row,deadline_round=1),),(row,row)):
            with self.subTest(timed=timed),self.assertRaises((TypeError,ValueError)):
                replace(receipt,timed_sources=timed)

    def test_foreign_missing_and_repeated_terminal_sources_cannot_authorize_the_turn(self):
        _,receipt=expiry()
        for changes in ({'target_id':'foe'},{'terminal_wounds':()},
                {'terminal_wounds':receipt.terminal_wounds*2},
                {'terminal_wounds':list(receipt.terminal_wounds)}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):
                replace(receipt,**changes)
        foreign=append_morr_mortality(protection(target_id='foreign'),
            MorrFixedCharacterWound(fixed_wound(25,target_id='foreign')))
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,terminal_wounds=foreign.terminal_wounds)

    def test_renamed_closing_result_and_changed_completed_excluded_or_side_state_are_rejected(self):
        _,receipt=expiry();ended=receipt.turn_end
        invalid=(replace(ended,request_id='renamed:end'),replace(ended,next_side=None),
            replace(ended,round_complete=True),
            replace(ended,state=replace(ended.state,completed_turn_entity_ids=())),
            replace(ended,state=replace(ended.state,excluded_turn_entity_ids=())))
        for result in invalid:
            with self.subTest(result=result),self.assertRaises((TypeError,ValueError)):
                replace(receipt,turn_end=result)
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,closing_turn=replace(receipt.closing_turn,id='renamed:end'))

    def test_reserved_slot_and_ordinary_rule_cannot_masquerade_as_terminal_incapacity(self):
        _,receipt=expiry();closing=receipt.closing_turn
        reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserved',closing.state,'hero',
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,closing_turn=replace(closing,state=reserved.state))
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,turn_end=replace(receipt.turn_end,applied_rule_ids=('RULE-COMBAT-001:rounds-sides-turns',)))

    def test_cached_source_types_and_derived_body_are_readmitted(self):
        _,receipt=expiry()
        invalid=deepcopy(receipt);object.__setattr__(invalid.turn_end,'round_complete',0)
        with self.assertRaises((TypeError,ValueError)):replace(invalid)
        invalid=deepcopy(receipt);object.__setattr__(invalid.timed_sources[0],'deadline_round',True)
        with self.assertRaises((TypeError,ValueError)):replace(invalid)
        invalid=deepcopy(receipt);object.__setattr__(invalid.terminal_wounds[0].facts,'conscious',1)
        with self.assertRaises((TypeError,ValueError)):replace(invalid)
        for conditions in ({Condition.DRAINED},frozenset(('drained',))):
            with self.assertRaises((TypeError,ValueError)):replace(receipt,independent_conditions=conditions)
        with self.assertRaises((TypeError,ValueError)):
            replace(receipt,previous_state=replace(receipt.previous_state,wounds=receipt.previous_state.wounds[:-1]))
