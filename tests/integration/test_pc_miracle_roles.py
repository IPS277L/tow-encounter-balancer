"""The same actual Miracle offer is paid by allied and opposing NPC priests."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import allied_source
from tests.integration.test_pc_morr_combat import Constant, commit, finish_turn, start_attack, strike
from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery
from towr.domain.faith_miracle_models import FaithMiracleOffer, MiracleCost, MiracleTiming
from towr.domain.faith_scene_models import FaithConsciousnessFact, FaithCreatureFact
from towr.domain.pc_actor_models import pc_actor_side
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_melee_result_models import (
    PcMeleeStep, initial_pc_melee_state, prepare_pc_melee_state, pc_melee_round_participants,
)
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatSide, CombatRoundAdvanceRequest, ActionSlotGrant
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.rules.turn_resolution import advance_combat_round


OFFER = FaithMiracleOffer('gm:one-healing', 'gm:ally-scene', DeityId.SHALLYA,
    MiracleTiming.OWN_TURN, MiracleCost.ACTION,
    (ShallyaMiracleRecovery('gm:heal-first-wound', 'pc', (1,), 0, (), True, True),), ('ally',))


def priest_source(*, opposing=False):
    base = allied_source()
    priest = replace(base.npc_allies[0].definition.generated_components,
        talents=faith_talents(3, deity=DeityId.SHALLYA))
    context = replace(base.battlefield.faith_context, miracle_offers=(OFFER,))
    pc = replace(base.party[0], combat_equipment=())
    if not opposing:
        return replace(base, party=(pc,), npc_allies=(priest.participant('ally',
            side=CombatSide.PLAYERS_AND_ALLIES),), enemy_target_priority=('pc', 'ally'), max_rounds=2,
            battlefield=replace(base.battlefield, faith_context=context))
    pc = replace(pc, target_priority=('minion1', 'ally'),
        defeat_decisions=tuple(replace(pc.defeat_decisions[0], target_id=actor)
            for actor in ('minion1', 'ally')))
    context = replace(context, consciousness=(FaithConsciousnessFact('gm:opposing-priest-awake', 'ally', True),),
        creatures=(FaithCreatureFact('ally', False), FaithCreatureFact('minion1', False)))
    return replace(base, party=(pc,), npc_allies=(),
        enemies=(priest.participant('ally', side=CombatSide.OPPOSITION), base.enemies[0]),
        player_side_activation_order=None, enemy_activation_order=('ally', 'minion1'),
        enemy_target_priority=('pc',), npc_defeat_decisions=(), max_rounds=2,
        battlefield=replace(base.battlefield, faith_context=context))


def settle(state):
    while state.pending or state.pending_wound is not None:
        proof = resolve_pending_pc_step(state, Constant(1), _Decisions())
        if proof is None:
            raise AssertionError('the real Wound or miss aftermath lost its concrete pending owner')
        state = commit(state, proof)
    return state


def paid_other_patient(state):
    # This first action is a genuine Shallya Prayer on the *other* profile
    # body. It does not intercept the later injury being healed on the PC.
    action = execute_pc_prayer_action(build_pc_prayer_action(state, 'ally', PrayerId.MARTYR, ('minion1',)))
    return PcMeleeStep(state, PcPrayerEffectProof(action, prepare_pc_martyr(state, action))).state


def next_round(state):
    ended = finish_turn(state)
    return commit(ended, advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id + ':r1:advance', ended.round_state, pc_melee_round_participants(ended))))


class PcMiracleRoleNativeTests(TestCase):
    def assert_actual_recovery(self, before, expected_side):
        patient = before.participant('pc')
        self.assertEqual(len(patient.injury.wounds), 1)
        self.assertEqual(patient.injury.wounds[0].roll_values, (1,))
        self.assertTrue(patient.injury.wounds[0].effect_resolved)
        self.assertFalse(patient.injury.wounds[0].healed)
        self.assertEqual(len(patient.daily_wounds.receipts), 1)
        priest = before.enemy('ally')
        self.assertIs(pc_actor_side(before, 'ally'), expected_side)
        owner = actor_faith(before, 'ally')
        self.assertEqual(owner.observance.miracles.access.available_miracles, 1)
        proof = build_pc_miracle(before, 'ally', OFFER.id)
        self.assertIs(proof.offer, OFFER)
        self.assertEqual(proof.payment.actor_id, 'ally')
        self.assertEqual(proof.payment.scope_id, OFFER.id)
        self.assertIs(proof.reservation.slot.grant, ActionSlotGrant.STANDARD)
        self.assertFalse(hasattr(proof, 'actor_fate'))
        after = PcMeleeStep(before, proof).state
        healed = after.participant('pc')
        self.assertTrue(healed.injury.wounds[0].healed)
        self.assertEqual(healed.injury.wounds[0].roll_values, patient.injury.wounds[0].roll_values)
        self.assertEqual(healed.daily_wounds, patient.daily_wounds)
        self.assertEqual(healed.fate, patient.fate)
        self.assertEqual(healed.weapon_inventory, patient.weapon_inventory)
        self.assertEqual(after.enemy('ally'), priest)
        self.assertFalse(hasattr(after.enemy('ally').state, 'fate'))
        owner = actor_faith(after, 'ally')
        self.assertEqual(owner.observance.miracles.uses, (proof.payment,))
        self.assertEqual(owner.observance.miracles.access.miracles_spent, 1)
        self.assertEqual(owner.observance.miracles.access.available_miracles, 0)
        self.assertEqual(after.round_state.active_turn.actor_id, 'ally')
        self.assertEqual(after.round_state.round_number, 2)
        self.assertEqual(len(after.round_state.active_turn.action_slots), 1)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        with self.assertRaises((TypeError, ValueError)):
            PcMeleeStep(after, proof)
        with self.assertRaises(ValueError):
            build_pc_miracle(after, 'ally', OFFER.id)

    def test_allied_profile_priest_heals_actual_pc_wound_with_own_lifetime_use(self):
        source = priest_source()
        with self.assertRaisesRegex(ValueError, 'faith'):
            initial_pc_melee_state(source)
        state = paid_other_patient(prepare_pc_melee_state(source))
        state = settle(strike(start_attack(finish_turn(state)), attacker_value=10))
        state = settle(strike(start_attack(finish_turn(state)), values=(1,)))
        self.assert_actual_recovery(next_round(state), CombatSide.PLAYERS_AND_ALLIES)

    def test_opposing_profile_priest_can_heal_pc_without_pc_fate_or_source_rebinding(self):
        source = priest_source(opposing=True)
        with self.assertRaisesRegex(ValueError, 'faith'):
            initial_pc_melee_state(source)
        state = settle(strike(start_attack(prepare_pc_melee_state(source)), attacker_value=10))
        state = paid_other_patient(finish_turn(state))
        state = settle(strike(start_attack(finish_turn(state)), values=(1,)))
        state = next_round(state)
        state = settle(strike(start_attack(state), attacker_value=10))
        self.assert_actual_recovery(finish_turn(state), CombatSide.OPPOSITION)
