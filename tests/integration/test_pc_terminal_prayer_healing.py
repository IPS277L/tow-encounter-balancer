"""C41 through real paid NPC Prayer and accepted native terminal damage."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import (
    Constant,equipped_terminal_scene,terminal_equipped_patient,finish_turn,
)
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourTestPurpose
from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt,ShallyaTearsOutcome
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.faith_terminal_wound_models import FaithTerminalRestorationOutcome,MorrTerminalPrayerRestoration
from towr.domain.injury_models import WoundEntryId
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import PcMeleeStep,pc_melee_next_actor
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action,pc_prayer_test_request
from towr.domain.pc_prayer_effect_models import (
    PcPrayerEffectProof,PcTearsPrayerEffect,pc_prayer_injury_id,_independent_conditions,
    pc_prayer_healing_history,
)
from towr.domain.pc_terminal_body_models import (
    terminal_body_hands,terminal_body_allows_actions,terminal_body_allows_movement,
)
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.test_models import Skill
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
from towr.rules.test_resolution import resolve_test,KeepAllFailures


def healer_terminal_scene():
    base=equipped_terminal_scene()
    healer=replace(npc(),talents=faith_talents(2,deity=DeityId.SHALLYA),
        faith=FaithBattleSource('gm:terminal-healer',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
        reason=4,willpower=5,endurance=4)
    enemy_ids=(*base.enemy_activation_order,'healer')
    party=tuple(replace(member,target_priority=enemy_ids,defeat_decisions=tuple(
        replace(member.defeat_decisions[0],target_id=target) for target in enemy_ids)) for member in base.party)
    restoration=FaithTerminalRestorationOutcome('restore:patient:bisection','gm:function-after-healing',
        'patient',WoundEntryId.BISECTION,True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,True)
    context=replace(base.battlefield.faith_context,
        consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:terminal-healer-awake','healer',True)),
        creatures=(*base.battlefield.faith_context.creatures,FaithCreatureFact('healer',False)),
        shallya_merciful_actor_ids=(),
        terminal_restorations=(restoration,))
    return replace(base,party=party,enemies=(*base.enemies,healer.participant('healer')),
        enemy_activation_order=enemy_ids,battlefield=replace(base.battlefield,faith_context=context))


class FirstSuccesses:
    """Explicit deterministic Test dice: n successes followed by failures."""
    def __init__(self,count):self.remaining=count
    def randint(self,low,high):
        value=1 if self.remaining else 10
        if self.remaining:self.remaining-=1
        assert low<=value<=high
        return value


def paid_healing(before,successes=None):
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'healer',PrayerId.SHALLYAS_TEARS,('patient',)))
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    prepared=pc_prayer_test_request(before,'healer',action.id+':willpower',Skill.WILLPOWER,
        purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
    rolled=resolve_test(prepared.test,Constant(1) if successes is None else FirstSuccesses(successes),
        decisions=KeepAllFailures())
    test=PrayerTestResult(prepared,rolled)
    return action,ShallyaTearsAttempt(source,'patient',pc_prayer_injury_id(before,'patient',3),
        before.source.day_id,before.participant('patient').injury,3,test,_independent_conditions(before,'patient'))


class PcTerminalPrayerHealingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.description=healer_terminal_scene()
        cls.pending,cls.accepted=terminal_equipped_patient(cls.description)
        cls.before=finish_turn(cls.accepted)

    def test_actual_npc_tears_restores_declared_function_without_retrieving_ground_items(self):
        before=self.before;patient=before.participant('patient')
        self.assertEqual(pc_melee_next_actor(before),'healer')
        self.assertEqual(tuple(wound.table_total for wound in patient.injury.wounds),(1,2,25))
        self.assertEqual(terminal_body_hands(patient),())
        self.assertFalse(terminal_body_allows_actions(patient))
        self.assertFalse(terminal_body_allows_movement(patient))
        self.assertIs(patient.weapon_inventory.active.location,WeaponItemLocation.DROPPED)
        self.assertIs(patient.tool_inventory.items[0].location,WeaponItemLocation.DROPPED)
        original=before.morr_protections[0].terminal_wounds[0]
        self.assertEqual(len(before.morr_protections[0].pending_causes),1)
        action,healing=paid_healing(before)
        self.assertGreaterEqual(healing.test.test.effective_successes,3)
        restoration=MorrTerminalPrayerRestoration(original.facts,healing,
            self.description.battlefield.faith_context.terminal_restorations[0])
        proof=PcPrayerEffectProof(action,PcTearsPrayerEffect(healing,restoration))
        after=PcMeleeStep(before,proof).state
        restored=after.participant('patient');ledger=after.morr_protections[0]
        self.assertIs(healing.outcome,ShallyaTearsOutcome.IMMEDIATE)
        self.assertTrue(restored.injury.wounds[2].healed)
        self.assertEqual(restored.injury.wounds[:2],patient.injury.wounds[:2])
        self.assertFalse(any(wound.healed for wound in restored.injury.wounds[:2]))
        self.assertEqual(restored.injury,ledger.state)
        self.assertFalse(restored.injury.dead)
        self.assertEqual(ledger.pending_causes,())
        self.assertEqual(terminal_body_hands(restored),(PcWeaponHand.LEFT,PcWeaponHand.RIGHT))
        self.assertTrue(terminal_body_allows_actions(restored))
        self.assertTrue(terminal_body_allows_movement(restored))
        self.assertEqual(restored.terminal_body[0].facts,original.facts)
        self.assertEqual(restored.terminal_body[0].source,original.source)
        self.assertEqual(restored.terminal_body[0].restoration,restoration)
        self.assertEqual(restored.daily_wounds,patient.daily_wounds)
        self.assertEqual(restored.fate,patient.fate)
        self.assertEqual(restored.weapon_inventory,patient.weapon_inventory)
        self.assertEqual(restored.tool_inventory,patient.tool_inventory)
        self.assertEqual(after.briarroot_dropped_weapons,before.briarroot_dropped_weapons)
        self.assertEqual(after.battlefield,before.battlefield)
        self.assertFalse(hasattr(after.enemy('healer').state,'fate'))
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(after.history[-1],proof)
        aliased=replace(healing,injury_id='unrelated:injury')
        with self.assertRaisesRegex(ValueError,'actual patient, injury'):
            PcPrayerEffectProof(action,PcTearsPrayerEffect(aliased,
                MorrTerminalPrayerRestoration(original.facts,aliased,restoration.outcome)))

    def test_one_or_two_successes_pay_and_record_the_promise_without_early_restoration(self):
        for successes,outcome in ((1,ShallyaTearsOutcome.NEXT_DOWNTIME),(2,ShallyaTearsOutcome.AFTER_ONE_NIGHT)):
            with self.subTest(successes=successes):
                before=self.before;patient=before.participant('patient')
                action,healing=paid_healing(before,successes)
                self.assertEqual(healing.test.test.effective_successes,successes)
                self.assertIs(healing.outcome,outcome)
                after=PcMeleeStep(before,PcPrayerEffectProof(action,PcTearsPrayerEffect(healing))).state
                self.assertEqual(after.participant('patient'),patient)
                self.assertEqual(after.morr_protections,before.morr_protections)
                self.assertEqual(terminal_body_hands(after.participant('patient')),())
                self.assertFalse(terminal_body_allows_actions(after.participant('patient')))
                self.assertEqual(after.briarroot_dropped_weapons,before.briarroot_dropped_weapons)
                self.assertEqual(after.battlefield,before.battlefield)
                self.assertEqual(pc_prayer_healing_history(after).events,(healing,))
                self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
                self.assertIsNone(after.participant('patient').terminal_body[0].restoration)
                with self.assertRaisesRegex(ValueError,'future promise'):
                    MorrTerminalPrayerRestoration(patient.terminal_body[0].facts,healing,
                        self.description.battlefield.faith_context.terminal_restorations[0])
