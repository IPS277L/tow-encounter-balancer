"""A paid deferred cure becomes physical healing only at its actual boundary."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from tests.integration.test_pc_world_prayers import miss_turn
from tests.integration.test_pc_morr_combat import start_attack,strike,finish_turn,commit,Constant
from tests.integration.test_pc_terminal_prayer_healing import FirstSuccesses
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourTestPurpose
from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt,FaithHealingBoundary,FaithHealingMoment
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.pc_melee_result_models import (
    prepare_pc_melee_state,PcMeleeStep,PcWoundCompletionProof,PcFateDecline,
    build_pc_wound_completion,pc_melee_round_participants,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action,pc_prayer_test_request
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcTearsPrayerEffect,pc_prayer_injury_id,_independent_conditions
from towr.domain.pc_prayer_healing_lifecycle_models import (
    PcFaithHealingBoundaryProof,PcDeferredTearsProof,pc_deferred_tears_due,
    pc_prayer_current_period,expected_pc_deferred_tears,
)
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.rules.turn_resolution import advance_combat_round
from towr.rules.test_resolution import resolve_test,KeepAllFailures
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def wounded_healer(*,source_transform=None,wound_values=(3,)):
    from tests.unit.test_talent_actor_source import npc
    from tests.unit.test_faith_sources import faith_talents
    from towr.domain.faith_battle_source_models import FaithBattleSource
    from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
    from towr.domain.talent_models import TalentOwnerFacts
    from towr.domain.talent_catalog import TalentOrigin
    from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
    scene=source()
    member=scene.party[0]
    member=replace(member,target_priority=('minion1','healer'),defeat_decisions=(
        member.defeat_decisions[0],replace(member.defeat_decisions[0],target_id='healer')))
    healer=replace(npc(),talents=faith_talents(2,deity=DeityId.SHALLYA),faith=FaithBattleSource('gm:healer',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),reason=3,willpower=5,endurance=4)
    context=replace(scene.battlefield.faith_context,consciousness=(*scene.battlefield.faith_context.consciousness,
        FaithConsciousnessFact('gm:healer-awake','healer',True)),creatures=(
        FaithCreatureFact('minion1',False),FaithCreatureFact('healer',False)))
    scene=replace(scene,party=(member,),enemies=(*scene.enemies,healer.participant('healer')),
        enemy_activation_order=('minion1','healer'),battlefield=replace(scene.battlefield,faith_context=context),max_rounds=3)
    if source_transform is not None:scene=source_transform(scene)
    before=prepare_pc_melee_state(scene)
    protected=PcMeleeStep(before,execute_pc_morr_prayer(build_pc_morr_prayer(before,'pc','pc'))).state
    wounded=strike(start_attack(finish_turn(protected)),wound_values)
    completed=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
    completed=commit(wounded,PcWoundCompletionProof(completed,
        PcFateDecline('pc',wounded.pending_wound.request_id,'wound',member.fate_policy)))
    from towr.engine.pc_pending_resolution import resolve_pending_pc_step
    from towr.engine.pc_melee_runner import _Decisions
    while completed.pending:
        completed=commit(completed,resolve_pending_pc_step(completed,Constant(10),_Decisions()))
    return finish_turn(completed)


def delayed(before,successes):
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'healer',PrayerId.SHALLYAS_TEARS,('pc',)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    request=pc_prayer_test_request(before,'healer',action.id+':willpower',Skill.WILLPOWER,
        purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
    rolled=PrayerTestResult(request,resolve_test(request.test,FirstSuccesses(successes),decisions=KeepAllFailures()))
    healing=ShallyaTearsAttempt(paid,'pc',pc_prayer_injury_id(before,'pc',1),pc_prayer_current_period(before),
        before.participant('pc').injury,1,rolled,_independent_conditions(before,'pc'))
    return PcMeleeStep(before,PcPrayerEffectProof(action,PcTearsPrayerEffect(healing))).state


def boundary(before,identifier,moment):
    actual=FaithHealingBoundary(identifier,'gm:'+identifier,pc_prayer_current_period(before),identifier+':period',moment)
    return PcFaithHealingBoundaryProof(before,actual,before.source.battlefield.faith_context.gm_confirmation_id)


class PcDeferredTearsTests(TestCase):
    @classmethod
    def setUpClass(cls):cls.before=wounded_healer()

    def test_two_successes_need_actual_night_then_one_mandatory_completed_cure(self):
        paid=delayed(self.before,2)
        self.assertFalse(paid.participant('pc').injury.wounds[0].healed)
        self.assertEqual(pc_deferred_tears_due(paid),())
        with self.assertRaisesRegex(ValueError,'unfinished combat turn'):
            boundary(paid,'impossible:night',FaithHealingMoment.NIGHT)
        ended=finish_turn(paid)
        night=boundary(ended,'actual:night',FaithHealingMoment.NIGHT)
        slept=PcMeleeStep(ended,night).state
        self.assertFalse(slept.participant('pc').injury.wounds[0].healed)
        self.assertEqual(len(pc_deferred_tears_due(slept)),1)
        with self.assertRaisesRegex(ValueError,'complete healing due'):
            boundary(slept,'skip:due',FaithHealingMoment.DAWN)
        proof=expected_pc_deferred_tears(slept)
        self.assertIs(type(proof),PcDeferredTearsProof)
        healed=PcMeleeStep(slept,proof).state
        self.assertTrue(healed.participant('pc').injury.wounds[0].healed)
        for field in ('fate','daily_wounds','weapon_inventory','tool_inventory'):
            self.assertEqual(getattr(healed.participant('pc'),field),getattr(ended.participant('pc'),field))
        self.assertEqual(healed.round_state,ended.round_state)
        self.assertEqual(pc_deferred_tears_due(healed),())
        with self.assertRaises(ValueError):PcMeleeStep(healed,proof)

    def test_one_success_survives_dawn_and_night_and_heals_only_at_actual_downtime(self):
        paid=finish_turn(delayed(self.before,1))
        dawned=PcMeleeStep(paid,boundary(paid,'actual:dawn',FaithHealingMoment.DAWN)).state
        self.assertEqual(pc_deferred_tears_due(dawned),())
        slept=PcMeleeStep(dawned,boundary(dawned,'actual:night',FaithHealingMoment.NIGHT)).state
        self.assertEqual(pc_deferred_tears_due(slept),())
        rested=PcMeleeStep(slept,boundary(slept,'actual:rest',FaithHealingMoment.DOWNTIME)).state
        proof=expected_pc_deferred_tears(rested)
        self.assertEqual(tuple(row.id for row in proof.healing.prior_boundaries),('actual:dawn','actual:night'))
        healed=PcMeleeStep(rested,proof).state
        self.assertTrue(healed.participant('pc').injury.wounds[0].healed)
        self.assertEqual(healed.participant('pc').daily_wounds,self.before.participant('pc').daily_wounds)
        self.assertEqual(healed.participant('pc').fate,self.before.participant('pc').fate)

    def test_actual_deferred_terminal_cure_applies_c41_function_and_preserves_ground_items(self):
        from tests.integration.test_pc_terminal_prayer_healing import healer_terminal_scene,paid_healing
        from tests.integration.test_pc_morr_combat import terminal_equipped_patient
        from towr.domain.pc_terminal_body_models import terminal_body_allows_actions,terminal_body_allows_movement
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        _,accepted=terminal_equipped_patient(healer_terminal_scene())
        before=finish_turn(accepted);original=before.participant('patient')
        action,attempt=paid_healing(before,2)
        paid=PcMeleeStep(before,PcPrayerEffectProof(action,PcTearsPrayerEffect(attempt))).state
        self.assertEqual(paid.participant('patient'),original)
        ended=finish_turn(paid)
        slept=PcMeleeStep(ended,boundary(ended,'actual:terminal-night',FaithHealingMoment.NIGHT)).state
        cure=expected_pc_deferred_tears(slept)
        self.assertIsNotNone(cure.restoration)
        healed=PcMeleeStep(slept,cure).state
        patient=healed.participant('patient');ledger=healed.morr_protections[0]
        self.assertTrue(patient.injury.wounds[2].healed)
        self.assertEqual(patient.injury.wounds[:2],original.injury.wounds[:2])
        self.assertEqual(patient.injury,ledger.state)
        self.assertFalse(ledger.dead)
        self.assertEqual(ledger.pending_causes,())
        self.assertTrue(terminal_body_allows_actions(patient));self.assertTrue(terminal_body_allows_movement(patient))
        self.assertEqual(patient.terminal_body[0].restoration,cure.restoration)
        self.assertIs(patient.weapon_inventory.active.location,WeaponItemLocation.DROPPED)
        self.assertIs(patient.tool_inventory.items[0].location,WeaponItemLocation.DROPPED)
        self.assertEqual(patient.weapon_inventory,original.weapon_inventory)
        self.assertEqual(patient.tool_inventory,original.tool_inventory)
        self.assertEqual(patient.fate,original.fate)
        self.assertEqual(patient.daily_wounds,original.daily_wounds)
        self.assertEqual(healed.round_state,ended.round_state)
