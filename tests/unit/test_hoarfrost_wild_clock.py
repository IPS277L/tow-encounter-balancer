"""Prepared physical clock queries; native C46 separately proves the trigger.

These views isolate actual compulsory movement and action budgets. They are
never submitted as complete native combat histories or fabricated receipts.
"""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_broken_battlefield import prepared,QueryContext
from towr.domain.pc_generated_talents import PcWildAttackProof
from towr.domain.pc_hoarfrost_wild_models import _clock_change,HoarfrostWildInterruption
from towr.domain.pc_broken_battlefield_models import (
    expected_pc_broken_battlefield_step,PcBrokenMoveProof,PcBrokenRunProof,project_pc_broken_battlefield,
)
from towr.domain.turn_models import (
    CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant,ManoeuvreKind,
    CombatTurnEndRequest,
)
from towr.rules.turn_resolution import reserve_combat_action_slot,end_combat_turn


def reserved(*,safe=False,used=False,kind=CombatActionKind.ATTACK):
    current,actor=prepared(distance='medium' if safe else 'short')
    clock=reserve_combat_action_slot(CombatActionSlotRequest('actual:attack-reserve',current.round_state,actor,
        CombatActionDeclaration(kind),ActionSlotGrant.STANDARD)).state
    spatial=current.battlefield.spatial
    if used:spatial=replace(spatial,free_move_used_entity_ids=(actor,))
    query=QueryContext(current,round_state=clock,battlefield=replace(current.battlefield,spatial=spatial))
    return query,PcWildAttackProof(actor,'actual:wild-action')


class HoarfrostWildClockTests(TestCase):
    def test_available_free_movement_precedes_interruption_then_safe_budget_is_abandoned_without_recover(self):
        query,price=reserved()
        self.assertIsNone(_clock_change(query,price,'actual:self-reaction'))
        move=expected_pc_broken_battlefield_step(query)
        self.assertIs(type(move),PcBrokenMoveProof)
        updates=project_pc_broken_battlefield(query,move)
        after=QueryContext(query,**updates)
        kind,clock,receipt=_clock_change(after,price,'actual:self-reaction')
        self.assertIs(kind,HoarfrostWildInterruption.SLOT)
        self.assertIs(clock.active_turn.action_slots[0].declaration.kind,CombatActionKind.ATTACK)
        self.assertTrue(clock.active_turn.action_slots[0].closed)
        self.assertFalse(clock.active_turn.action_slots[0].executed)
        self.assertIsNone(clock.active_turn.action_slots[0].execution)
        self.assertIsNotNone(receipt)
        self.assertEqual(clock.active_turn.action_slots[0].abandonment,receipt)

    def test_only_required_run_replaces_unused_declaration_and_executes_one_real_manoeuvre(self):
        query,price=reserved(used=True)
        kind,clock,receipt=_clock_change(query,price,'actual:self-reaction')
        self.assertIs(kind,HoarfrostWildInterruption.RUN)
        self.assertIsNone(receipt)
        slot=clock.active_turn.action_slots[0]
        self.assertEqual(slot.declaration,CombatActionDeclaration(CombatActionKind.MANOEUVRE,ManoeuvreKind.RUN))
        self.assertFalse(slot.closed)
        source=QueryContext(query,round_state=clock)
        run=expected_pc_broken_battlefield_step(source)
        self.assertIs(type(run),PcBrokenRunProof)
        self.assertTrue(run.result.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(len(run.result.round_state.active_turn.action_slots),1)

    def test_a_safe_actor_gets_no_free_recover_or_new_action_after_abandonment(self):
        query,price=reserved(safe=True)
        kind,clock,_=_clock_change(query,price,'actual:self-reaction')
        self.assertIs(kind,HoarfrostWildInterruption.SLOT)
        self.assertEqual(clock.active_turn.action_slots[0].declaration,query.round_state.active_turn.action_slots[0].declaration)
        ended=end_combat_turn(CombatTurnEndRequest('actual:end',clock,price.actor_id))
        self.assertIsNone(ended.state.active_turn)
        with self.assertRaises(ValueError):
            reserve_combat_action_slot(CombatActionSlotRequest('actual:free-recover',clock,price.actor_id,
                CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
        with self.assertRaises(ValueError):_clock_change(query,replace(price,actor_id='foreign'),'actual:self-reaction')

    def test_committed_help_obeys_the_same_compulsory_run_and_closed_budget_without_a_help_test(self):
        for used,expected in ((False,HoarfrostWildInterruption.SLOT),(True,HoarfrostWildInterruption.RUN)):
            query,price=reserved(safe=not used,used=used,kind=CombatActionKind.HELP)
            kind,clock,receipt=_clock_change(query,price,'actual:self-reaction')
            self.assertIs(kind,expected)
            slot=clock.active_turn.action_slots[0]
            self.assertIsNone(slot.execution)
            self.assertEqual(len(clock.active_turn.action_slots),1)
            if used:
                self.assertEqual(slot.declaration,CombatActionDeclaration(CombatActionKind.MANOEUVRE,ManoeuvreKind.RUN))
                self.assertIsNone(receipt)
            else:
                self.assertIs(slot.declaration.kind,CombatActionKind.HELP)
                self.assertTrue(slot.closed)
                self.assertEqual(receipt.declaration,query.round_state.active_turn.action_slots[0].declaration)
