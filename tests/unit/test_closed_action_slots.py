"""K1 budget readiness; actual C46 interruption admission has native tests.

The prepared abandoned clocks below deliberately test the shared action owners,
not whether an arbitrary caller may insert abandonment into a native journal.
"""
from __future__ import annotations

import unittest
from dataclasses import replace

from tests.helpers import SequenceRandom
from tests.unit import test_k1_aim_resolution as aim
from tests.unit import test_k1_attack_action_execution as attack
from tests.unit import test_k1_casting_action_execution as casting
from tests.unit import test_k1_charge_action_execution as charge
from tests.unit import test_k1_combat_surgeon_battle_surgery as surgery
from tests.unit import test_k1_fate_resolution as fate
from tests.unit import test_k1_help_resolution as help_action
from tests.unit import test_k1_long_charge_action_execution as long_charge
from tests.unit import test_k1_move_carefully_resolution as careful
from tests.unit import test_k1_move_quietly_resolution as quiet
from tests.unit import test_k1_recover_resolution as recover
from tests.unit import test_k1_reload_resolution as reload_action
from tests.unit import test_k1_run_action_execution as run
from tests.unit import test_k1_skill_improvise_resolution as improvise
from tests.unit import test_k1_soporific_breath_action_execution as soporific
from tests.unit import test_k1_swamp_breath_action_execution as swamp
from tests.unit import test_k1_troll_vomit_action_execution as vomit
from tests.support.faith_prayers import prepared_prayer
from towr.domain.condition_models import ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.fate_models import FateSecondActionSpendRequest, FateSessionState
from towr.domain.magic_models import WizardMagicState
from towr.domain.recover_models import RecoverMode, RecoverStandardChoice
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionAbandonment, CombatActionDeclaration,
    CombatActionKind, CombatActionSlotRequest, CombatTurnEndRequest,
)
from towr.rules.fate_resolution import spend_fate_for_second_action
from towr.rules.turn_resolution import end_combat_turn


def abandoned_clock(clock):
    turn = clock.active_turn
    slot = turn.action_slots[-1]
    receipt = CombatActionAbandonment(
        'abandoned:' + str(slot.index), 'actual-broken:prepared-component',
        turn.actor_id, clock.round_number, slot.index, slot.declaration,
    )
    return replace(clock, active_turn=replace(turn, action_slots=(
        *turn.action_slots[:-1], replace(slot, abandonment=receipt),
    )))


class NoRandom:
    def randint(self, a, b):
        raise AssertionError('a closed action must be rejected before RNG')


class ClosedActionSlotTests(unittest.TestCase):
    def test_action_families_reject_abandoned_budget_before_rng(self):
        """Use each owner's genuine source builder, including nested movement."""
        cases = (
            ('Attack', lambda: attack.execution_request(attack.reserve_action(
                attack.started_turn(), CombatActionDeclaration(CombatActionKind.ATTACK))),
             'state', lambda c: attack.execution_request(c), attack.execute_attack_action),
            ('Casting', lambda: casting.execution_request(casting.reserve_action(
                casting.started_turn(), casting.spell_improvise())),
             'state', lambda c: casting.execution_request(c), casting.execute_casting_attempt),
            ('Aim', lambda: aim.aim_request(aim.reserve_action(aim.active_round(),
                CombatActionKind.AIM)),
             'round_state', lambda c: aim.aim_request(c), aim.execute_aim_action),
            ('Help', lambda: help_action.help_request(help_action.reserve_action(help_action.active_round(),
                CombatActionKind.HELP)),
             'round_state', lambda c: help_action.help_request(c), help_action.execute_help_action),
            ('Recover', lambda: recover.recover_request(recover.reserve_action(recover.active_round(),
                CombatActionKind.RECOVER), actor_conditions=ConditionState(),
                mode=RecoverMode.STANDARD, choice=RecoverStandardChoice(WizardMagicState())),
             'round_state', lambda c: recover.recover_request(c, actor_conditions=ConditionState(),
                mode=RecoverMode.STANDARD, choice=RecoverStandardChoice(WizardMagicState())), recover.execute_recover_action),
            ('Reload', lambda: reload_action.reload_request(reload_action.weapon_state()),
             'round_state', lambda c: reload_action.reload_request(reload_action.weapon_state(), round_state=c),
             reload_action.execute_reload_action),
            ('Charge', charge.request, 'round_state', lambda c: charge.request(round_state=c), charge.execute_charge_action),
            ('Long Charge', long_charge.request, 'round_state', lambda c: long_charge.request(round_state=c), long_charge.execute_long_charge_action),
            ('Move Carefully', careful.request, 'round_state', lambda c: careful.request(round_state=c), careful.execute_move_carefully_action),
            ('Move Quietly', quiet.request, 'round_state', lambda c: quiet.request(round_state=c), quiet.execute_move_quietly_action),
            ('Skill Improvise', improvise.request, 'round_state', lambda c: improvise.request(round_state=c), improvise.execute_skill_improvise_action),
            ('Soporific Breath', soporific.request, 'round_state', lambda c: soporific.request(round_state=c), soporific.execute_soporific_breath_action),
            ('Swamp Breath', swamp.request, 'round_state', lambda c: swamp.request(round_state=c), swamp.execute_swamp_breath_action),
            ('Troll Vomit', vomit.request, 'round_state', lambda c: vomit.request(round_state=c), vomit.execute_troll_vomit_action),
            ('Battle Surgery', lambda: surgery.surgery_request(1, surgery.surgical_state()),
             'round_state', lambda c: surgery.surgery_request(1, surgery.surgical_state(), round_state=c),
             surgery.execute_combat_surgeon_battle_surgery_action),
        )
        for name, prepare, clock_field, prepare_closed, execute in cases:
            with self.subTest(action=name):
                source = prepare()  # A malformed fixture must fail outside assertRaises.
                clock = abandoned_clock(getattr(source, clock_field))
                self.assertTrue(clock.active_turn.action_slots[-1].closed)
                self.assertFalse(clock.active_turn.action_slots[-1].executed)
                with self.assertRaisesRegex(ValueError, 'executed|closed|unexecuted|unused|open|available'):
                    execute(prepare_closed(clock), NoRandom())

    def test_no_test_run_and_paid_prayer_cannot_execute_abandoned_slot(self):
        run_source = run.request()
        with self.assertRaisesRegex(ValueError, 'executed|closed'):
            run.execute_run_action(run.request(round_state=abandoned_clock(run_source.round_state)))
        prayer = prepared_prayer(PrayerId.SHIELD_OF_MYRMIDIA)
        with self.assertRaisesRegex(ValueError, 'slot|action'):
            replace(prayer, round_state=abandoned_clock(prayer.round_state))

    def test_result_cannot_replace_abandoned_budget_with_actual_execution(self):
        source = attack.reserve_action(attack.started_turn(), CombatActionDeclaration(CombatActionKind.ATTACK))
        result = attack.execute_attack_action(attack.execution_request(source), SequenceRandom([1] * 20))
        # A submitted true execution cannot rewrite its original abandoned source.
        with self.assertRaisesRegex(ValueError, 'already|executed|closed'):
            replace(result, previous_state=abandoned_clock(source))

    def test_second_recover_and_turn_end_require_closed_not_fake_execution(self):
        first = abandoned_clock(attack.reserve_action(attack.started_turn(),
            CombatActionDeclaration(CombatActionKind.ATTACK)))
        spending = spend_fate_for_second_action(FateSecondActionSpendRequest(
            'fate:second', FateSessionState('session', 'hero', 1, 1),
            CombatActionSlotRequest('slot:2', first, 'hero',
                CombatActionDeclaration(CombatActionKind.RECOVER), ActionSlotGrant.FATE),
        ))
        req = replace(recover.recover_request(spending.slot_result.state,
            actor_conditions=ConditionState(), mode=RecoverMode.STANDARD,
            choice=RecoverStandardChoice(WizardMagicState())), slot_index=2)
        result = recover.execute_recover_action(req, NoRandom())
        slots = result.round_state.active_turn.action_slots
        self.assertTrue(slots[0].closed)
        self.assertFalse(slots[0].executed)
        self.assertIsNone(slots[0].execution)
        self.assertTrue(slots[1].executed)
        ended = end_combat_turn(CombatTurnEndRequest('end:hero', result.round_state, 'hero'))
        self.assertIsNone(ended.state.active_turn)
        self.assertEqual(spending.state.remaining_spends, 0)

    def test_second_action_payment_cannot_also_insert_an_abandonment(self):
        paid = spend_fate_for_second_action(FateSecondActionSpendRequest(
            'fate:second', fate.fate_state(), fate.second_action_request(),
        ))
        self.assertFalse(paid.slot_result.slot.closed)
        forged_clock = abandoned_clock(paid.slot_result.state)
        forged = replace(paid.slot_result, state=forged_clock,
            slot=forged_clock.active_turn.action_slots[-1])
        # Both submitted caches agree; the independent payment source still
        # proves only a freshly reserved open action, never an interruption.
        with self.assertRaisesRegex(ValueError, 'stale provenance'):
            replace(paid, slot_result=forged)

