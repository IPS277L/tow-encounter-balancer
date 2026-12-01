"""A real accepted native Wound grants one actual Glorious weapon Attack."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_prayer_effects import connected
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_ulric_favour_models import ULRIC_NEXT_MELEE_RULE_ID
from towr.domain.pc_melee_result_models import (PcMeleeStep,PcWoundCompletionProof,PcFateDecline,
    build_pc_wound_completion,pc_melee_round_participants,build_pc_melee_attack)
from towr.domain.pc_ulric_favour_models import pc_ulric_ledger
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.rules.turn_resolution import advance_combat_round
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


class PcUlricFavourTests(TestCase):
    def test_paid_winter_weapon_and_real_wound_keep_damage_and_consume_next_attack_once(self):
        before,proof=connected(PrayerId.WINTERS_BITE,max_rounds=2)
        active=PcMeleeStep(before,proof).state
        pending=strike(start_attack(finish_turn(active)),(3,))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
        wounded=commit(pending,PcWoundCompletionProof(completion,PcFateDecline('pc',pending.pending_wound.request_id,
            'wound',pending.source.participant('pc').fate_policy)))
        ended=finish_turn(wounded)
        advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(ended.source.id+':r1:advance',ended.round_state,
            pc_melee_round_participants(ended))))
        ready=start_attack(advanced)
        first=build_pc_melee_attack(ready)[0]
        again=build_pc_melee_attack(ready)[0]
        self.assertEqual(first,again)
        qualities=first.kernel_request.attack.attacker_test.quality_modifiers
        self.assertEqual(sum(row.rule_id==ULRIC_NEXT_MELEE_RULE_ID for row in qualities),1)
        impact=first.kernel_request.attack.impact_spec
        self.assertTrue(impact.magical_source)
        self.assertEqual(sum(row.amount for row in impact.damage_modifiers if row.rule_id=='RULE-FAITH-003:winters-bite'),1)
        self.assertEqual(len(pc_ulric_ledger(ready,'pc').pending_wounds),1)
        from towr.rules.test_resolution import RerollAllFailures
        attacked=strike(ready,test_decisions=RerollAllFailures())
        ledger=pc_ulric_ledger(attacked,'pc')
        self.assertEqual(ledger.pending_wounds,())
        self.assertEqual(len(ledger.consumed_wound_ids),1)
        self.assertEqual(attacked.participant('pc').fate,ready.participant('pc').fate)
