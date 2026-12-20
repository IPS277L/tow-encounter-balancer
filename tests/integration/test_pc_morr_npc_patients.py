"""Paid native Prayer and real combat for NPC patients on either side.

Every clock, Wound, item loss and later Prayer belongs to an actual prefix;
the fixtures never install a pre-wounded patient or fabricate a late frame.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_initial_morr_prayer import source as priest_source,allied_source
from tests.integration.test_pc_morr_combat import patient_scene,commit,finish_turn,start_attack,Constant
from tests.support.faith_terminal_facts import terminal_facts
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.unit.test_talent_actor_source import npc
from towr.domain.armour_models import ArmourLoadout,ShieldKind
from towr.domain.condition_models import Condition
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.injury_models import ProfileStateChangeRequest,WoundConditionEffect
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_faith_observation_models import PcMorrReleaseProof,PcFaithGmConsciousnessProof
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcFateDecline,PcAttackProof,PcWoundCompletionProof,PcProfileWoundProof,
    prepare_pc_melee_state,build_pc_melee_attack,build_pc_wound_completion,
    pc_melee_action_id,pc_melee_round_participants,
)
from towr.domain.pc_melee_models import PcMeleePolicy,PcMeleeWeapon
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_npc_champion_models import npc_champion_body
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide,CombatRoundAdvanceRequest,CombatTurnStartRequest
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def champion():
    return replace(npc(),weapons=initial_generated_weapons(GeneratedWeapon.AXE),
        armour=ArmourLoadout(shield=ShieldKind.SHIELD),
        injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)


def allied_patient_scene(enemy_count=4):
    base=patient_scene(enemy_count=enemy_count)
    return replace(base,party=(base.party[0],),pc_activation_order=('pc',),
        npc_allies=(champion().participant('patient',side=CombatSide.PLAYERS_AND_ALLIES),),
        player_side_activation_order=('pc','patient'),enemy_target_priority=('patient','pc'),
        npc_defeat_decisions=tuple(MinionDefeatDecision('patient',actor,NpcDefeatDisposition.KILLED,True)
            for actor in base.enemy_activation_order))


def enemy_patient_scene():
    base=patient_scene(enemy_count=1)
    ids=('attacker1','attacker2','attacker3')
    sample=make_pc_melee_scenario(weapon=PcMeleeWeapon.SWORD).party[0]
    attackers=tuple(replace(sample,actor_id=actor,pc=replace(sample.pc,id=actor+':profile'),
        fate=replace(sample.fate,actor_id=actor),target_priority=('patient',),
        policy=PcMeleePolicy.AUTOMATIC_COMBAT,
        defeat_decisions=(MinionDefeatDecision(actor,'patient',NpcDefeatDisposition.KNOCKED_OUT,True),))
        for actor in ids)
    priest=replace(base.party[0],target_priority=('patient',),
        defeat_decisions=(MinionDefeatDecision('pc','patient',NpcDefeatDisposition.KNOCKED_OUT,True),))
    context=replace(base.battlefield.faith_context,creatures=(FaithCreatureFact('patient',False),))
    return replace(base,party=(priest,*attackers),pc_activation_order=('pc',*ids),
        enemies=(champion().participant('patient'),),enemy_activation_order=('patient',),
        enemy_target_priority=('attacker1','pc','attacker2','attacker3'),
        battlefield=replace(base.battlefield,faith_context=context))


def pray(state,actor,target):
    result=execute_pc_morr_prayer(build_pc_morr_prayer(state,actor,target))
    return PcMeleeStep(state,result).state,result


def complete_actual_wound(state):
    actor=state.pending_actor_id
    from towr.domain.pc_npc_champion_models import npc_champion_wound_completion
    request=(build_pc_wound_completion(state) if actor in state.source.pc_activation_order
        else npc_champion_wound_completion(state))
    result=complete_character_wound_lifecycle(request)
    decline=(PcFateDecline(actor,state.pending_wound.request_id,'wound',
        state.source.participant(actor).fate_policy) if actor in state.source.pc_activation_order else None)
    return commit(state,PcWoundCompletionProof(result,decline))


def strike_actual(state,values=()):
    """The existing deterministic attack fixture, including NPC-versus-NPC."""
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
    from towr.engine.pc_melee_runner import _Decisions
    from towr.rules.test_resolution import resolve_test
    from towr.rules.attack_resolution import _resolve_attack_after_tests
    from towr.rules.kernel import _resolve_kernel_attack_after_test
    from towr.rules.attack_action_execution import _complete_attack_action
    from towr.rules.protection_preparation import prepare_protection
    intent=build_pc_attack_weapon_intent(state)
    request,protection_request=build_pc_melee_attack(state,weapon_intent=intent)
    attacker=resolve_test(request.kernel_request.attack.attacker_test,Constant(1))
    defender=(None if request.kernel_request.attack.defender_test is None else
        resolve_test(request.kernel_request.attack.defender_test,Constant(10)))
    attack=_resolve_attack_after_tests(request.kernel_request.attack,attacker,defender)
    resolution=_resolve_kernel_attack_after_test(request.kernel_request,attack,SequenceRandom(values),
        decisions=pc_attack_decisions(state,request,_Decisions()))
    execution=_complete_attack_action(request,resolution)
    pc=(request.actor_id if request.actor_id in state.source.pc_activation_order else
        request.target_id if request.target_id in state.source.pc_activation_order else None)
    test=(request.kernel_request.attack.attacker_test if request.actor_id==pc else
        request.kernel_request.attack.defender_test) if pc is not None else None
    decline=(None if test is None else
        PcFateDecline(pc,test.id,'test',state.source.participant(pc).fate_policy))
    proof=PcAttackProof(request,prepare_protection(protection_request),execution,decline,weapon_intent=intent)
    return commit(state,replace(proof,magic_weapon=prepare_magic_weapon_attack(state,request,execution,intent)))


def acknowledge_profile(state):
    if state.pending and type(state.pending[0]) is ProfileStateChangeRequest:
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        decision=pc_profile_wound_decision(state,latest_pc_kernel_attack(state)) if state.pending[0].defeated else None
        return commit(state,PcProfileWoundProof(state.pending[0],decision))
    return state


def next_priest_turn(state):
    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r'+str(state.round_state.round_number)+':advance',state.round_state,
        pc_melee_round_participants(state))))
    return commit(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,'pc')+':start',state.round_state,'pc')))


def champion_recover(state):
    from towr.domain.pc_npc_champion_models import npc_champion_recover_request,PcNpcChampionRecoverProof
    from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
    from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
    from towr.domain.pc_heavy_wound_models import critical_for_action
    from towr.domain.turn_models import CombatActionKind
    body=npc_champion_body(state,state.round_state.active_turn.actor_id)
    request=npc_champion_recover_request(state)
    result=expected_pc_standard_recover(request)
    injury=battlefield_recovered_injury(body.injury,result)
    injury=critical_for_action(replace(body,injury=injury),CombatActionKind.RECOVER,
        removes_prone=body.injury.conditions.has(Condition.PRONE) and not injury.conditions.has(Condition.PRONE))
    return commit(state,PcNpcChampionRecoverProof(request,result,body.injury,injury))


def first_allied_action(state):
    # The whole player side acts before the opposition. This actual allied
    # Attack removes minion1; the remaining enemies then wound the patient.
    return acknowledge_profile(strike_actual(start_attack(finish_turn(state))))


class PcMorrNpcPatientTests(TestCase):
    def test_protected_champion_has_real_standard_recover_and_turn_end_without_fate(self):
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        state,_=pray(prepare_pc_melee_state(allied_patient_scene(enemy_count=2)),'pc','patient')
        state=first_allied_action(state)
        state=complete_actual_wound(strike_actual(start_attack(finish_turn(state)),(5,)))
        state=commit(state,resolve_pending_pc_step(state,Constant(10),_Decisions()))
        self.assertTrue(npc_champion_body(state,'patient').injury.conditions.has(Condition.PRONE))
        state=next_priest_turn(finish_turn(state))
        state,_=pray(state,'pc','patient')
        state=start_attack(finish_turn(state))
        self.assertEqual(state.round_state.active_turn.actor_id,'patient')
        body=npc_champion_body(state,'patient')
        recovered=champion_recover(state)
        current=npc_champion_body(recovered,'patient')
        self.assertFalse(current.injury.conditions.has(Condition.PRONE))
        self.assertFalse(any(type(effect) is WoundConditionEffect and effect.condition is Condition.PRONE
            for effect in current.injury.active_wound_effects))
        self.assertEqual(current.injury.wounds,body.injury.wounds)
        self.assertEqual(current.daily_wounds,body.daily_wounds)
        self.assertTrue(recovered.round_state.active_turn.action_slots[-1].executed)
        self.assertEqual(recovered.morr_protections[0].state,current.injury)
        ended=finish_turn(recovered)
        self.assertIn('patient',ended.round_state.completed_turn_entity_ids)
        self.assertIsNone(ended.history[-1].fate_decline)
        self.assertFalse(hasattr(npc_champion_body(ended,'patient'),'fate'))

    def test_real_allied_and_enemy_champion_wounds_drop_and_last_release_have_one_body(self):
        for allied in (True,False):
            with self.subTest(allied=allied):
                description=allied_patient_scene() if allied else enemy_patient_scene()
                state,first_prayer=pray(prepare_pc_melee_state(description),'pc','patient')
                original=npc_champion_body(state,'patient')
                if allied:state=first_allied_action(state)
                for values in ((1,),(1,1),(10,8,6)):
                    state=complete_actual_wound(strike_actual(start_attack(finish_turn(state)),values))
                accepted=state
                body=npc_champion_body(accepted,'patient')
                self.assertEqual(tuple(row.table_total for row in body.injury.wounds),(1,2,24))
                self.assertEqual(body.daily_wounds.wound_count,3)
                self.assertFalse(body.injury.dead)
                self.assertEqual(body.body_facts,())
                self.assertEqual(len(body.terminal_body),1)
                self.assertIs(body.weapon_inventory.active.location,WeaponItemLocation.DROPPED)
                self.assertEqual(body.weapon_inventory.active.id,original.weapon_inventory.active.id)
                self.assertIsNone(getattr(accepted.history[-1],'fate_decline',None))
                self.assertFalse(hasattr(body,'fate'))
                self.assertEqual(accepted.morr_protections[0].state,body.injury)
                self.assertEqual(replace(accepted),accepted)
                state=finish_turn(accepted)
                if not allied:
                    # The enemy's first real turn follows the PC side. Its
                    # new anatomy lacks a hand for the dropped Axe and Shield.
                    state=champion_recover(start_attack(state))
                    state=finish_turn(state)
                state=next_priest_turn(state)
                state,second_prayer=pray(state,'pc','patient')
                self.assertEqual(len(state.morr_protections),1)
                self.assertEqual(len(state.morr_protections[0].current_contacts),2)
                before=state.enemy('patient').state.injury
                state=PcMeleeStep(state,PcMorrReleaseProof('release:first','pc',
                    first_prayer.contact.activation.instance_id,len(state.history))).state
                self.assertFalse(state.enemy('patient').state.injury.dead)
                self.assertTrue(state.morr_protections[0].protected)
                state=PcMeleeStep(state,PcMorrReleaseProof('release:last','pc',
                    second_prayer.contact.activation.instance_id,len(state.history))).state
                self.assertTrue(state.enemy('patient').state.injury.dead)
                self.assertEqual(state.enemy('patient').state.injury.wounds,before.wounds)
                self.assertIn('patient',state.round_state.excluded_turn_entity_ids)

    def test_champion_self_prayer_and_late_external_prayer_keep_npc_fate_absent_and_gm_incapacity_independent(self):
        description=allied_source(champion=True)
        priest=priest_source().party[0]
        context=replace(description.battlefield.faith_context,
            creatures=(FaithCreatureFact('minion1',False),),
            consciousness=(*description.battlefield.faith_context.consciousness,
                FaithConsciousnessFact('gm:pc-awake','pc',True)),
            terminal_wounds=tuple(replace(fact,id=fact.id+':'+fact.target_id)
                for fact in (*terminal_facts('pc'),*terminal_facts('ally'))))
        enemies=tuple(replace(row.definition.generated_components,
            weapons=initial_generated_weapons(GeneratedWeapon.AXE)).participant(row.state.actor_id)
            for row in description.enemies)
        description=replace(description,party=(priest,),enemies=enemies,
            battlefield=replace(description.battlefield,faith_context=context))
        state,own=pray(prepare_pc_melee_state(description),'ally','ally')
        self.assertIsNone(own.actor_fate)
        self.assertTrue(own.prayer.slot.executed)
        self.assertEqual(own.prayer.slot.execution.actor_id,'ally')
        state,external=pray(finish_turn(state),'pc','ally')
        state=complete_actual_wound(strike_actual(start_attack(finish_turn(state)),(1,)))
        before=npc_champion_body(state,'ally')
        self.assertEqual(tuple(row.table_total for row in before.injury.wounds),(1,))
        self.assertEqual(len(state.morr_protections[0].current_contacts),2)
        asleep=PcFaithGmConsciousnessProof(FaithConsciousnessFact('gm:ally-asleep','ally',False),
            context.gm_confirmation_id,len(state.history))
        state=PcMeleeStep(state,asleep).state
        ledger=state.morr_protections[0]
        body=npc_champion_body(state,'ally')
        self.assertTrue(body.injury.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(body.injury.dead)
        self.assertEqual(body.injury.wounds,before.injury.wounds)
        self.assertFalse(ledger.contact_for(own.contact.activation.instance_id).active)
        self.assertTrue(ledger.contact_for(external.contact.activation.instance_id).active)
        awake=PcFaithGmConsciousnessProof(FaithConsciousnessFact('gm:ally-awake-again','ally',True),
            context.gm_confirmation_id,len(state.history))
        state=PcMeleeStep(state,awake).state
        self.assertFalse(npc_champion_body(state,'ally').injury.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(state.morr_protections[0].contact_for(own.contact.activation.instance_id).active)
        self.assertEqual(npc_champion_body(state,'ally').injury.wounds,before.injury.wounds)
