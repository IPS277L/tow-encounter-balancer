"""C38 functional facts remain distinct from consciousness and ordinary Wounds."""
from dataclasses import dataclass,replace,field
from unittest import TestCase

from tests.support.faith_terminal_facts import terminal_facts
from tests.unit.test_faith_morr_death import protection,fixed_wound
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.injury_models import WoundConditionEffect
from towr.domain.pc_heavy_wound_models import available_sides,usable_hands,PcBodyFactKind as K,PcBodyFact
from towr.domain.pc_melee_models import PcWeaponHand as H
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponInventoryState


def protected(fact):
    ledger=protection(terminal_wound_facts=(fact,))
    receipt=MorrFixedCharacterWound(fixed_wound(24,ledger.state))
    return append_morr_mortality(ledger,receipt),receipt


@dataclass(frozen=True)
class AnatomicalBody:
    injury:object
    terminal_body:tuple
    body_facts:tuple=()
    weapon_inventory:WeaponInventoryState=field(default_factory=WeaponInventoryState)
    shield:object=None
    weapon_hand:object=None


class MorrIncapacityTests(TestCase):
    def test_only_unconsciousness_adds_defenceless_without_inventing_a_duration_or_wound(self):
        for conscious in (True,False):
            with self.subTest(conscious=conscious):
                fact=replace(terminal_facts('hero')[0],conscious=conscious,voluntary_actions_allowed=False)
                ledger,receipt=protected(fact)
                self.assertEqual(ledger.state.conditions.has(Condition.DEFENCELESS),not conscious)
                self.assertEqual(ledger.state.wounds,receipt.state.wounds)
                self.assertFalse(any(type(effect) is WoundConditionEffect and effect.condition is Condition.DEFENCELESS
                    for effect in ledger.state.active_wound_effects))
                self.assertFalse(ledger.dead)
                self.assertFalse(ledger.terminal_allows_voluntary_actions)

    def test_actual_severed_arm_is_absent_from_future_side_rolls_without_row20(self):
        fact=replace(terminal_facts('hero')[0],crushed_limbs=(MorrLimb.LEFT_LEG,),
            severed_limbs=(MorrLimb.RIGHT_ARM,),usable_hands=(WeaponGrip.LEFT,))
        ledger,_=protected(fact)
        body=AnatomicalBody(ledger.state,ledger.terminal_wounds)
        self.assertEqual(available_sides(body,(K.LOST_ARM,)),(H.LEFT,))
        self.assertEqual(available_sides(body,(K.LOST_LEG,)),(H.LEFT,H.RIGHT),'a crushed leg is still present')
        self.assertEqual(usable_hands(body),(H.LEFT,))
        self.assertEqual(body.body_facts,())
        self.assertEqual(tuple(wound.table_total for wound in ledger.state.wounds),(24,))

    def test_crushed_arm_stays_present_but_cannot_be_a_usable_arm(self):
        ledger,_=protected(terminal_facts('hero')[0])
        body=AnatomicalBody(ledger.state,ledger.terminal_wounds)
        self.assertEqual(available_sides(body,(K.LOST_ARM,)),(H.LEFT,H.RIGHT))
        self.assertEqual(available_sides(body,(K.UNUSABLE_ARM,K.LOST_ARM)),(H.RIGHT,))
        self.assertEqual(available_sides(body,(K.LOST_LEG,)),(H.LEFT,))

    def test_existing_clutch_moves_only_to_an_actual_usable_hand_or_becomes_defenceless(self):
        from towr.domain._pc_heavy_wound_projection import reconcile_clutch
        for can_act in (True,False):
            with self.subTest(can_act=can_act):
                facts=terminal_facts('hero')
                fact=replace(facts[0],voluntary_actions_allowed=can_act)
                ledger=protection(terminal_wound_facts=(fact,))
                first=fixed_wound(18,ledger.state,'gut')
                ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(first))
                terminal=fixed_wound(24,ledger.state,'limb',daily_wounds=ledger.daily_wounds,
                    consumed=first.consumed_pending_ids)
                ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(terminal))
                body=AnatomicalBody(ledger.state,ledger.terminal_wounds,(PcBodyFact(K.CLUTCH_STOMACH,1,H.LEFT),))
                after=reconcile_clutch(body)
                if can_act:
                    self.assertEqual(after.body_facts,(PcBodyFact(K.CLUTCH_STOMACH,1,H.RIGHT),))
                else:
                    self.assertEqual(after.body_facts,())
                    self.assertTrue(after.injury.conditions.has(Condition.DEFENCELESS))

    def test_body_response_cannot_remove_the_actual_terminal_bank_to_reuse_a_lost_arm(self):
        from tests.integration.test_pc_initial_morr_prayer import source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcBodyConsequenceProof
        from towr.domain.faith_morr_wound_follow_up_models import MorrBodyConsequence
        fact=replace(terminal_facts('pc')[0],crushed_limbs=(MorrLimb.RIGHT_LEG,),
            severed_limbs=(MorrLimb.LEFT_ARM,),usable_hands=(WeaponGrip.RIGHT,))
        ledger=protection(target_id='pc',terminal_wound_facts=(fact,))
        first=fixed_wound(24,ledger.state,target_id='pc')
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(first))
        lost=fixed_wound(20,ledger.state,'second',target_id='pc',daily_wounds=ledger.daily_wounds,
            consumed=first.consumed_pending_ids)
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(lost))
        body=replace(prepare_pc_melee_state(source()).participant('pc'),injury=ledger.state,
            daily_wounds=ledger.daily_wounds,terminal_body=())
        proof=PcBodyConsequenceProof(lost.wound_effect.follow_ups[0],1,H.LEFT)
        receipt=MorrBodyConsequence('forged-without-terminal-bank',body,proof,3)
        with self.assertRaisesRegex(ValueError,'actual terminal Wound application bank'):
            append_morr_mortality(ledger,receipt)

    def test_terminal_clutch_receipt_preserves_mortal_cause_and_cannot_repeat_even_without_health_delta(self):
        from tests.integration.test_pc_initial_morr_prayer import source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.faith_morr_wound_follow_up_models import MorrTerminalClutch
        ledger=protection(target_id='pc')
        first=fixed_wound(18,ledger.state,'gut',target_id='pc')
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(first))
        last=fixed_wound(24,ledger.state,'limb',target_id='pc',daily_wounds=ledger.daily_wounds,
            consumed=first.consumed_pending_ids)
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(last))
        body=replace(prepare_pc_melee_state(source()).participant('pc'),injury=ledger.state,
            daily_wounds=ledger.daily_wounds,terminal_body=ledger.terminal_wounds,
            body_facts=(PcBodyFact(K.CLUTCH_STOMACH,1,H.LEFT),))
        receipt=MorrTerminalClutch(body,3)
        after=append_morr_mortality(ledger,receipt)
        self.assertEqual(receipt.after.body_facts,(PcBodyFact(K.CLUTCH_STOMACH,1,H.RIGHT),))
        self.assertEqual(after.state,ledger.state)
        self.assertEqual(after.daily_wounds,ledger.daily_wounds)
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertFalse(after.dead)
        with self.assertRaises(ValueError):append_morr_mortality(after,receipt)
        with self.assertRaises(ValueError):MorrTerminalClutch(receipt.after,3)
