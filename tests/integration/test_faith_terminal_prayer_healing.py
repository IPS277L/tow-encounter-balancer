"""C41 actual paid healing with source-bound restored anatomy and mortality."""
from copy import deepcopy
from dataclasses import dataclass,replace
from unittest import TestCase

from tests.support.faith_terminal_facts import terminal_facts
from tests.unit.test_faith_healing_prayers import attempt
from tests.unit.test_faith_morr_death import protection,fatal_wound,released
from towr.domain.condition_models import Condition
from towr.domain.faith_healing_prayer_models import ShallyaHealingHistory
from towr.domain.faith_morr_death_models import MorrCharacterWound,append_morr_mortality
from towr.domain.faith_morr_prayer_healing_models import MorrPrayerHealing
from towr.domain.faith_terminal_wound_models import MorrTerminalPrayerRestoration,MorrLimb,FaithTerminalRestorationOutcome
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_terminal_body_models import (
    validate_terminal_body,terminal_body_hands,terminal_body_allows_actions,
    terminal_body_allows_movement,terminal_body_conscious,
)
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.weapon_inventory_models import WeaponGrip


@dataclass(frozen=True)
class Body:
    actor_id:str
    injury:CharacterInjuryState
    terminal_body:tuple


def healed(ledger,*,hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),conscious=True,actions=True,movement=True):
    prayer=attempt(3,target='hero',body=ledger.state)
    original=ledger.terminal_wounds[0].facts
    outcome=FaithTerminalRestorationOutcome('restore:actual','gm:restoration','hero',original.entry_id,
        conscious,hands,actions,movement)
    restoration=MorrTerminalPrayerRestoration(original,prayer,outcome)
    return append_morr_mortality(ledger,MorrPrayerHealing(prayer,ShallyaHealingHistory((prayer,)),restoration=restoration))


class TerminalPrayerHealingTests(TestCase):
    def test_real_terminal_healing_restores_gm_allowed_function_and_clears_only_its_mortal_cause(self):
        for total in (25,26,27):
            with self.subTest(total=total):
                protected=append_morr_mortality(protection(),MorrCharacterWound(fatal_wound(total)))
                self.assertEqual(protected.terminal_usable_hands,())
                result=healed(protected)
                self.assertEqual(result.pending_causes,())
                self.assertTrue(result.state.wounds[0].healed)
                body=Body('hero',result.state,result.terminal_wounds)
                validate_terminal_body(body)
                self.assertEqual(terminal_body_hands(body),(PcWeaponHand.LEFT,PcWeaponHand.RIGHT))
                self.assertTrue(terminal_body_allows_actions(body))
                self.assertTrue(terminal_body_allows_movement(body))
                self.assertEqual(result.terminal_wounds[0].source,protected.terminal_wounds[0].source)
                self.assertEqual(result.terminal_wounds[0].facts,protected.terminal_wounds[0].facts)
                self.assertIsNotNone(result.terminal_wounds[0].restoration)
                self.assertFalse(append_morr_mortality(result,released(result.current_contact)).dead)

    def test_healed_crushed_arm_returns_but_severed_limb_is_still_absent(self):
        protected=append_morr_mortality(protection(),MorrCharacterWound(fatal_wound(24)))
        result=healed(protected,movement=False)
        actual=result.terminal_wounds[0].current_facts
        self.assertEqual(actual.crushed_limbs,())
        self.assertEqual(actual.severed_limbs,(MorrLimb.RIGHT_LEG,))
        self.assertEqual(result.terminal_usable_hands,(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertFalse(result.terminal_allows_voluntary_movement)
        self.assertFalse(append_morr_mortality(result,released(result.current_contact)).dead)

    def test_severed_arm_cannot_be_restored_and_terminal_metadata_cannot_rewind_healed_flag(self):
        facts=tuple(replace(row,severed_limbs=(MorrLimb.RIGHT_ARM,),usable_hands=())
            if row.entry_id.value=='appalling_strike' else row for row in terminal_facts('hero'))
        protected=append_morr_mortality(protection(terminal_wound_facts=facts),MorrCharacterWound(fatal_wound(24)))
        with self.assertRaisesRegex(ValueError,'severed arm'):healed(protected)
        result=healed(protected,hands=(WeaponGrip.LEFT,),movement=False)
        self.assertEqual(result.terminal_usable_hands,(WeaponGrip.LEFT,))
        with self.assertRaisesRegex(ValueError,'healed Wound'):
            validate_terminal_body(Body('hero',protected.state,result.terminal_wounds))

    def test_restored_consciousness_removes_only_its_own_terminal_incapacity(self):
        facts=tuple(replace(row,conscious=False,voluntary_actions_allowed=False,voluntary_movement_allowed=False)
            if row.entry_id.value=='pierced_heart' else row for row in terminal_facts('hero'))
        protected=append_morr_mortality(protection(terminal_wound_facts=facts),MorrCharacterWound(fatal_wound(26)))
        self.assertTrue(protected.state.conditions.has(Condition.DEFENCELESS))
        result=healed(protected)
        self.assertFalse(result.state.conditions.has(Condition.DEFENCELESS))
        self.assertTrue(terminal_body_conscious(Body('hero',result.state,result.terminal_wounds)))
        prayer=attempt(3,target='hero',body=protected.state,external=frozenset((Condition.DEFENCELESS,)))
        original=protected.terminal_wounds[0].facts
        restore=MorrTerminalPrayerRestoration(original,prayer,FaithTerminalRestorationOutcome(
            'restore:other','gm:after','hero',original.entry_id,True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,True))
        still=append_morr_mortality(protected,MorrPrayerHealing(prayer,ShallyaHealingHistory((prayer,)),restoration=restore))
        self.assertTrue(still.state.conditions.has(Condition.DEFENCELESS))

    def test_healing_cannot_clear_an_independent_terminal_wound_or_revive_confirmed_death(self):
        first=append_morr_mortality(protection(),MorrCharacterWound(fatal_wound(24)))
        second=append_morr_mortality(first,MorrCharacterWound(fatal_wound(26,first.state,'second',daily_wounds=first.daily_wounds)))
        result=healed(second,movement=False)
        self.assertEqual(len(result.pending_causes),1)
        self.assertEqual(result.terminal_usable_hands,())
        self.assertFalse(result.terminal_allows_voluntary_actions)
        dead=append_morr_mortality(result,released(result.current_contact))
        self.assertTrue(dead.dead)
        with self.assertRaises(ValueError):attempt(3,target='hero',body=dead.state,sequence=2)

    def test_restoration_cannot_borrow_another_actual_healing_or_hide_cached_anatomy(self):
        protected=append_morr_mortality(protection(),MorrCharacterWound(fatal_wound(26)))
        result=healed(protected)
        application=result.terminal_wounds[0]
        forged=deepcopy(application)
        object.__setattr__(forged.restoration.outcome,'usable_hands',[WeaponGrip.LEFT])
        with self.assertRaises((TypeError,ValueError)):validate_terminal_body(Body('hero',result.state,(forged,)))
        other=attempt(3,target='hero',body=protected.state,action='other',round_number=2)
        with self.assertRaises(ValueError):MorrPrayerHealing(other,ShallyaHealingHistory((other,)),restoration=application.restoration)
