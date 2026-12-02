"""Actual battle expiry of Morr's returned life, including a real ward."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_miracle_revival import (
    settle,commit,finish_turn,strike,Constant,
)
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcMeleeOutcome,validate_pc_melee_terminal,pc_melee_action_id,pc_melee_action_declaration,
)
from towr.domain.pc_miracle_end_models import (
    PcMiracleBattleEndProof,MorrMiracleLifeEnd,
    expected_pc_miracle_battle_end,pc_miracle_battle_outcome,
)
from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_phase_results import PcEncounterStop
from towr.engine.pc_round_execution import resolve_pc_round_step
from towr.rules.turn_resolution import reserve_combat_action_slot


def reserve_current_action(state):
    actor=state.round_state.active_turn.actor_id
    return commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
        pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))


def assert_last_enemy_defeat_expires(case:TestCase,returned,ward_frame,state):
    ward=next(row for row in ward_frame.morr_protections if row.target_id=='patient')
    case.assertTrue(ward.current_contact.active)
    case.assertFalse(ward.pending_causes)
    # A genuine last-budget round still has both sides alive. It does not
    # become an actual battle end merely because the clock reached max.
    budget=state
    case.assertEqual(budget.round_state.round_number,budget.source.max_rounds)
    case.assertTrue(budget.live_party)
    case.assertTrue(budget.live_enemies)
    case.assertIsNone(expected_pc_miracle_battle_end(budget))
    with case.assertRaisesRegex(ValueError,'round budget'):
        PcMiracleBattleEndProof(budget)
    # This is the returned patient's first actual turn. Its own original
    # weapon inventory determines the legal Attack; no item is supplied.
    case.assertEqual(state.round_state.active_turn.actor_id,'patient')
    state=settle(strike(reserve_current_action(state)))
    case.assertFalse(state.live_enemies)
    patient=state.participant('patient')
    case.assertFalse(patient.injury.dead)
    ending=expected_pc_miracle_battle_end(state)
    case.assertIs(type(ending),PcMiracleBattleEndProof)
    case.assertIs(ending.source,state)
    case.assertEqual(ending.lifetimes,((returned,0),))
    case.assertEqual(ending.targets,('patient',))
    case.assertEqual(ending.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
    with case.assertRaises(ValueError):
        validate_pc_melee_terminal(state,PcMeleeOutcome.OBJECTIVE_ACHIEVED,None)
    receipt=MorrMiracleLifeEnd(ending,'patient')
    case.assertEqual(receipt.previous_state,patient.injury)
    case.assertEqual(receipt.state.wounds,patient.injury.wounds)
    case.assertTrue(receipt.fatal)
    case.assertTrue(receipt.state.dead)
    with case.assertRaises(ValueError):MorrMiracleLifeEnd(ending,'pc')
    forged=copy(ending)
    object.__setattr__(forged,'outcome',PcMeleeOutcome.PARTY_DEFEATED)
    with case.assertRaises((TypeError,ValueError)):PcMeleeStep(state,forged)
    terminal=PcMeleeStep(state,ending).state
    final=terminal.participant('patient')
    ledger=next(row for row in terminal.morr_protections if row.target_id=='patient')
    case.assertEqual(tuple(row for row in ledger.entries if type(row) is MorrMiracleLifeEnd),(receipt,))
    case.assertFalse(ledger.current_contact.active)
    case.assertTrue(ledger.dead)
    case.assertTrue(final.injury.dead)
    case.assertEqual(final.injury,replace(patient.injury,dead=True))
    case.assertEqual(final.injury.wounds,patient.injury.wounds)
    case.assertEqual(final.fate,patient.fate)
    case.assertEqual(final.daily_wounds,patient.daily_wounds)
    case.assertEqual(final.weapon_inventory,patient.weapon_inventory)
    case.assertEqual(terminal.briarroot_dropped_weapons,state.briarroot_dropped_weapons)
    case.assertEqual(pc_miracle_battle_outcome(terminal),PcMeleeOutcome.OBJECTIVE_ACHIEVED)
    case.assertIsNone(expected_pc_miracle_battle_end(terminal))
    case.assertEqual(resolve_pc_round_step(terminal,Constant(1),_Decisions()),
        PcEncounterStop(PcMeleeOutcome.OBJECTIVE_ACHIEVED))
    validate_pc_melee_terminal(terminal,PcMeleeOutcome.OBJECTIVE_ACHIEVED,None)
    with case.assertRaises((TypeError,ValueError)):PcMeleeStep(terminal,ending)
    with case.assertRaises((TypeError,ValueError)):finish_turn(terminal)
    return terminal

