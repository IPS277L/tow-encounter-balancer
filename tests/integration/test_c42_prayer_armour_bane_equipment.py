"""One real Myrmidia aura, NPC Shield lifecycle and accepted Armour Bane HIT."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,Constant
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.talent_sources import paid_talent
from tests.unit.test_pc_prayer_action import description
from tests.unit.test_talent_actor_source import npc
from towr.domain.armour_models import ArmourLoadout,BodyArmour,ShieldKind
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.generated_npc_models import GeneratedNpc,GeneratedRangedFacts,GeneratedWeapon
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_armour_bane_models import build_armour_bane_application,armour_bane_applications
from towr.domain.pc_melee_result_models import (PcMeleeStep,PcAttackProof,prepare_pc_melee_state,
    build_pc_melee_attack,pc_melee_round_participants,pc_melee_action_id,pc_melee_next_actor,
    pc_melee_action_declaration)
from towr.domain.pc_npc_ranged_models import (complete_pc_npc_ranged_shot,pc_npc_ranged_weapon,
    build_pc_npc_ranged_reload,PcNpcRangedReloadProof)
from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
from towr.domain.pc_npc_shield_models import expected_npc_shield_drop,build_npc_shield_pickup,complete_npc_shield_pickup
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import (CombatRoundAdvanceRequest,CombatSide,CombatTurnStartRequest,
    CombatActionSlotRequest,ActionSlotGrant)
from towr.rules.attack_action_execution import _complete_attack_action
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.kernel import _resolve_kernel_attack_after_test
from towr.rules.protection_preparation import prepare_protection
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.reload_resolution import execute_reload_action
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn,reserve_combat_action_slot


def scene():
    base=description(PrayerId.SHIELD_OF_MYRMIDIA)
    gunner=GeneratedNpc(3,3,20,3,4,4,initial_generated_weapons(GeneratedWeapon.PISTOL,initially_loaded=True),
        ArmourLoadout((BodyArmour.LIGHT,),BodyArmour.LIGHT,None,ShieldKind.SHIELD),
        defence=4,ranged=GeneratedRangedFacts(3,4,True,True,True),initiative=3,dexterity=5)
    attacker=replace(npc(),toughness=20,weapons=initial_generated_weapons(GeneratedWeapon.AXE),
        talents=(paid_talent(TalentId.ARMOUR_BANE),))
    return replace(base,max_rounds=3,enemies=(attacker.participant('minion1'),),
        npc_allies=(gunner.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
        player_side_activation_order=('pc','ally'),enemy_target_priority=('ally','pc'),
        npc_ranged_policies=(pc_npc_ranged_policy_for_generated(gunner,'ally'),),
        npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),
            MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True)))


def prayer(before):
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.SHIELD_OF_MYRMIDIA,('pc',)))
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    return PcMeleeStep(before,PcPrayerEffectProof(action,PcOngoingPrayerEffect(source))).state


def hit(before,*,attacker_value=1):
    from towr.domain.test_models import Skill
    intent=build_pc_attack_weapon_intent(before)
    request,protection=build_pc_melee_attack(before,weapon_intent=intent)
    attack=request.kernel_request.attack
    attacker=resolve_test(attack.attacker_test,Constant(attacker_value))
    defender=None if attack.defender_test is None else resolve_test(attack.defender_test,Constant(10))
    result=_resolve_kernel_attack_after_test(request.kernel_request,
        _resolve_attack_after_tests(attack,attacker,defender),SequenceRandom(()))
    execution=_complete_attack_action(request,result)
    loss=build_armour_bane_application(before,request,execution,intent.attack_use)
    shot=(complete_pc_npc_ranged_shot(before,request,request,execution)
        if intent.attack_skill is Skill.SHOOTING else None)
    return commit(before,PcAttackProof(request,prepare_protection(protection),execution,None,
        weapon_intent=intent,armour_bane=loss,npc_ranged_shot=shot))


class C42PrayerEquipmentTests(TestCase):
    def test_real_hit_drop_reload_and_paid_pickup_preserve_aura_and_one_loss(self):
        active=prayer(prepare_pc_melee_state(scene()))
        self.assertEqual(active.enemy('ally').state.current_resilience.bonus,3)
        ready=start_attack(finish_turn(active))
        shot=hit(ready)
        self.assertFalse(pc_npc_ranged_weapon(shot,'ally').loaded)
        incoming=start_attack(finish_turn(shot))
        struck=hit(incoming)
        self.assertEqual(tuple(row.reduction for row in armour_bane_applications(struck,'ally')),(1,))
        self.assertEqual((struck.enemy('ally').state.current_resilience.bonus,
            struck.enemy('ally').state.current_resilience.non_armour_bonus),(2,0))
        ended=finish_turn(struck)
        advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
            ended.source.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
        repeated=prayer(advanced)
        ended=finish_turn(repeated)
        actor=pc_melee_next_actor(ended)
        # Free Shield release precedes reserving Reload: its declaration
        # itself requires the actual now-available second hand.
        drop_ready=commit(ended,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(ended,actor)+':start',ended.round_state,actor)))
        proof=expected_npc_shield_drop(drop_ready)
        self.assertIsNotNone(proof)
        self.assertEqual(len(proof.prayer_resilience.sources),2)
        after=commit(drop_ready,proof)
        protection=after.enemy('ally').state.current_resilience
        self.assertFalse(after.enemy('ally').state.holds_shield)
        self.assertEqual((protection.total,protection.without_armour),(21,20))
        self.assertEqual(len(armour_bane_applications(after,'ally')),1)
        self.assertEqual(after.round_state.active_turn.action_slots,())
        with self.assertRaises((TypeError,ValueError)):
            replace(proof,prayer_resilience=None)
        actor='ally'
        reserved=commit(after,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(after,actor)+':reserve',after.round_state,actor,
            pc_melee_action_declaration(after),ActionSlotGrant.STANDARD)))
        reload=build_pc_npc_ranged_reload(reserved)
        loaded=commit(reserved,PcNpcRangedReloadProof(reload,execute_reload_action(reload,Constant(1))))
        self.assertTrue(pc_npc_ranged_weapon(loaded,'ally').loaded)
        self.assertEqual(loaded.enemy('ally').state.current_resilience,protection)
        missed=hit(start_attack(finish_turn(loaded)),attacker_value=10)
        self.assertEqual(missed.pending,())
        ended=finish_turn(missed)
        advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
            ended.source.id+':r2:advance',ended.round_state,pc_melee_round_participants(ended))))
        repeated=prayer(advanced)
        ready=start_attack(finish_turn(repeated))
        pickup=build_npc_shield_pickup(ready)
        self.assertIsNotNone(pickup)
        returned=complete_npc_shield_pickup(ready,pickup,execute_recover_action(pickup,Constant(1)))
        final=commit(ready,returned)
        actual=final.enemy('ally').state.current_resilience
        self.assertTrue(final.enemy('ally').state.holds_shield)
        self.assertEqual((actual.total,actual.without_armour),(22,20))
        self.assertEqual(armour_bane_applications(final,'ally'),armour_bane_applications(after,'ally'))
        self.assertEqual(len(final.round_state.active_turn.action_slots),1)
        self.assertTrue(final.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(len(returned.prayer_resilience.sources),3)
        with self.assertRaises((TypeError,ValueError)):
            replace(returned,prayer_resilience=None)
