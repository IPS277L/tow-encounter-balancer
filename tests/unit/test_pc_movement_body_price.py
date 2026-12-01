"""Literal current body observations; no complete native journal is claimed."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle
from tests.unit.test_faith_morr_death import protection, fixed_wound
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_body_use_models import MorrBodyUse, MorrBodyUseKind
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound, append_morr_mortality
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_movement_body_models import apply_pc_movement_body_price


class MovementBodyPriceTests(TestCase):
    def test_current_protected_w14_pays_real_body_receipt_preserving_health_daily_and_fate(self):
        original=initial_pc_melee_state(magic_battle('staff'))
        ledger=protection(battle_id=original.source.id,target_id='pc')
        wound=fixed_wound(14,target_id='pc')
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(wound))
        before=copy(original)
        object.__setattr__(before,'morr_protections',(ledger,))
        object.__setattr__(before,'party',tuple(replace(row,injury=ledger.state)
            if row.actor_id=='pc' else row for row in before.party))
        updates={}
        apply_pc_movement_body_price(before,updates,'pc','actual-movement:body')
        actual=updates['morr_protections'][0]
        receipt=actual.entries[-1]
        self.assertIs(type(receipt),MorrBodyUse)
        self.assertIs(receipt.kind,MorrBodyUseKind.MOVEMENT)
        self.assertEqual(receipt.previous_state,ledger.state)
        self.assertTrue(actual.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(pc_actor_injury(MorrPhysicalView(before,updates),'pc'),actual.state)
        self.assertEqual(actual.state.wounds,ledger.state.wounds)
        self.assertEqual(actual.daily_wounds,ledger.daily_wounds)
        self.assertEqual(actual.pending_causes,ledger.pending_causes)
        self.assertEqual(updates['party'][0].fate,before.party[0].fate)
        count=len(actual.entries)
        apply_pc_movement_body_price(before,updates,'pc','another-actual-movement:body')
        self.assertEqual(len(updates['morr_protections'][0].entries),count)
