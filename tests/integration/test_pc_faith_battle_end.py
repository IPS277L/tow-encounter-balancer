"""Actual terminal Prayer expiry; round budgets retain their real sources."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike
from tests.integration.test_pc_world_prayers import miss_turn
from tests.integration.test_pc_miracle_revival import settle
from towr.domain.faith_catalog import PrayerId
from towr.domain.talent_models import DeityId
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,PcMeleeOutcome,pc_melee_round_participants,validate_pc_melee_state_source
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect,pc_active_prayer_sources
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_faith_battle_end_models import PcFaithBattleEndProof,expected_pc_faith_battle_end,pc_faith_battle_ended
from towr.domain.pc_shield_models import pc_shield_resilience
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.rules.turn_resolution import advance_combat_round


def paid_source(*,rounds):
    source=replace(priest_source(held=True,deity=DeityId.MYRMIDIA),max_rounds=rounds)
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.SHIELD_OF_MYRMIDIA,('pc',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    return before,PcMeleeStep(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state


class PcFaithBattleEndTests(TestCase):
    def test_true_battle_end_expires_actual_shield_without_erasing_payment_body_or_fate(self):
        initial,state=paid_source(rounds=2)
        self.assertEqual(pc_shield_resilience(state,'pc').total,pc_shield_resilience(initial,'pc').total+1)
        state=miss_turn(finish_turn(state))
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(state.source.id+':r1:advance',
            state.round_state,pc_melee_round_participants(state))))
        state=settle(strike(start_attack(state)))
        self.assertFalse(state.live_enemies)
        self.assertTrue(pc_active_prayer_sources(state))
        proof=expected_pc_faith_battle_end(state)
        self.assertIs(proof.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(len(proof.expired_instance_ids),1)
        after=PcMeleeStep(state,proof).state
        self.assertTrue(pc_faith_battle_ended(after))
        self.assertEqual(pc_active_prayer_sources(after),())
        self.assertEqual(pc_shield_resilience(after,'pc').total,pc_shield_resilience(initial,'pc').total)
        self.assertEqual(after.participant('pc').injury,state.participant('pc').injury)
        self.assertEqual(after.participant('pc').fate,state.participant('pc').fate)
        self.assertEqual(after.participant('pc').weapon_inventory,state.participant('pc').weapon_inventory)
        self.assertEqual(after.faith_actors,state.faith_actors)
        self.assertIsNone(expected_pc_faith_battle_end(after))
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)
        bad=deepcopy(proof);object.__setattr__(bad,'expired_instance_ids',())
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,bad)
        validate_pc_melee_state_source(pickle.loads(pickle.dumps(after)))

    def test_actual_round_limit_preserves_shield_and_cannot_create_battle_end(self):
        _,state=paid_source(rounds=1)
        state=miss_turn(finish_turn(state))
        self.assertTrue(state.round_state.round_complete)
        self.assertEqual(state.round_state.round_number,state.source.max_rounds)
        self.assertTrue(state.live_enemies)
        self.assertTrue(pc_active_prayer_sources(state))
        self.assertIsNone(expected_pc_faith_battle_end(state))
        with self.assertRaises((TypeError,ValueError)):PcFaithBattleEndProof(state,PcMeleeOutcome.ROUND_LIMIT)
        with self.assertRaises((TypeError,ValueError)):PcFaithBattleEndProof(state,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
