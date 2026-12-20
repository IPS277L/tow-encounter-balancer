"""Real native paid Prayer, enemy turn, incoming Attack and mortal Wound."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch
from copy import deepcopy

from tests.helpers import SequenceRandom
from tests.integration.test_pc_initial_morr_prayer import source
from tests.unit.test_talent_actor_source import npc
from tests.integration.test_pc_faith_journal import judgement
from tests.support.faith_terminal_facts import terminal_facts
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from towr.domain.faith_observance_models import FaithObservanceKind
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_faith_observation_models import PcMorrReleaseProof
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcFateDecline,PcAttackProof,PcWoundCompletionProof,PcTurnEndProof,
    PcMeleeState,prepare_pc_melee_state,pc_melee_action_id,pc_melee_next_actor,pc_melee_action_declaration,
    build_pc_melee_attack,build_pc_wound_completion,pc_melee_round_participants,initial_pc_melee_state,
)
from towr.domain.turn_models import (CombatTurnEndRequest,CombatTurnStartRequest,
    CombatActionSlotRequest,ActionSlotGrant,CombatRoundAdvanceRequest,CombatActionSlotResult)
from towr.domain.npc_roster_models import NpcProtectionProfile
from towr.domain.test_models import Skill,InlineProfile
from towr.rules.turn_resolution import end_combat_turn,start_combat_turn,reserve_combat_action_slot,advance_combat_round
from towr.rules.test_resolution import resolve_test
from towr.rules.attack_resolution import _resolve_attack_after_tests
from towr.rules.kernel import _resolve_kernel_attack_after_test
from towr.rules.attack_action_execution import _complete_attack_action
from towr.rules.protection_preparation import prepare_protection
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


class Constant:
    def __init__(self,value):self.value=value
    def randint(self,low,high):
        assert low<=self.value<=high
        return self.value


def patient_scene(*,enemy_count=3):
    base=source()
    priest=base.party[0]
    patient=replace(priest,actor_id='patient',talents=(),faith=None,talent_facts=None,
        fate=replace(priest.fate,actor_id='patient'),pc=replace(priest.pc,id='patient-profile'),
        defeat_decisions=tuple(replace(value,attacker_id='patient') for value in priest.defeat_decisions),
        combat_equipment=())
    ids=tuple('minion'+str(index+1) for index in range(enemy_count))
    from towr.domain.faith_scene_models import FaithCreatureFact
    context=replace(base.battlefield.faith_context,terminal_wounds=terminal_facts('patient'),
        creatures=tuple(FaithCreatureFact(actor,False) for actor in ids))
    party=tuple(replace(row,target_priority=ids,defeat_decisions=tuple(
        replace(row.defeat_decisions[0],target_id=actor) for actor in ids)) for row in (priest,patient))
    enemies=tuple(replace(row,definition=replace(row.definition,protection=(
        NpcProtectionProfile('authored:athletics',Skill.ATHLETICS,InlineProfile(2,4)),)))
        for row in make_pc_melee_scenario(enemy_count=enemy_count).enemies)
    return replace(base,party=party,pc_activation_order=('pc','patient'),
        enemies=enemies,enemy_activation_order=ids,
        enemy_target_priority=('patient','pc'),battlefield=replace(base.battlefield,faith_context=context),max_rounds=2)


def commit(state,proof):
    from towr.engine.pc_melee_runner import complete_pc_melee_step
    return complete_pc_melee_step(state,proof).state


def paid_patient(description=None):
    initial=prepare_pc_melee_state(patient_scene() if description is None else description)
    paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','patient'))
    return PcMeleeStep(initial,paid).state


def finish_turn(state):
    actor=state.round_state.active_turn.actor_id
    result=end_combat_turn(CombatTurnEndRequest(pc_melee_action_id(state,actor)+':end',state.round_state,actor))
    decline=(PcFateDecline(actor,result.request_id,'action',state.source.participant(actor).fate_policy)
        if actor in state.source.pc_activation_order else None)
    return commit(state,PcTurnEndProof(result,decline))


def start_attack(state):
    actor=pc_melee_next_actor(state)
    state=commit(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,actor)+':start',state.round_state,actor)))
    state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
        pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
    return state


def strike(state,values=(),*,attacker_value=1,test_decisions=None):
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    intent=build_pc_attack_weapon_intent(state)
    request,protection_request=build_pc_melee_attack(state,weapon_intent=intent)
    attacker=resolve_test(request.kernel_request.attack.attacker_test,Constant(attacker_value),decisions=test_decisions)
    defender=(None if request.kernel_request.attack.defender_test is None
        else resolve_test(request.kernel_request.attack.defender_test,Constant(10),decisions=test_decisions))
    attack=_resolve_attack_after_tests(request.kernel_request.attack,attacker,defender)
    rng=SequenceRandom(values)
    from towr.engine.pc_melee_runner import _Decisions
    from towr.domain.pc_give_ground_models import pc_attack_decisions
    resolution=_resolve_kernel_attack_after_test(request.kernel_request,attack,rng,
        decisions=pc_attack_decisions(state,request,_Decisions()))
    execution=_complete_attack_action(request,resolution)
    pc=(request.actor_id if request.actor_id in state.source.pc_activation_order else
        request.target_id if request.target_id in state.source.pc_activation_order else None)
    test=(None if pc is None else request.kernel_request.attack.attacker_test if request.actor_id==pc
        else request.kernel_request.attack.defender_test)
    decline=None if test is None else PcFateDecline(pc,test.id,'test',state.source.participant(pc).fate_policy)
    proof=PcAttackProof(request,prepare_protection(protection_request),execution,decline,weapon_intent=intent)
    from towr.domain.pc_magic_weapon_models import prepare_magic_weapon_attack
    proof=replace(proof,magic_weapon=prepare_magic_weapon_attack(state,request,execution,intent))
    return commit(state,proof)


def incoming_attack(state,values=(1,)):
    # Complete both real player turns before the opposition's actual turn.
    state=start_attack(finish_turn(state))
    state=strike(state)
    return strike(start_attack(finish_turn(state)),values)


def complete_wound(state):
    request=build_pc_wound_completion(state)
    completion=complete_character_wound_lifecycle(request)
    decline=PcFateDecline('patient',state.pending_wound.request_id,'wound',
        state.source.participant('patient').fate_policy)
    return commit(state,PcWoundCompletionProof(completion,decline))


class PcMorrCombatTests(TestCase):
    def test_new_gm_body_facts_wait_for_the_actual_wound_and_mandatory_responses(self):
        from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.condition_models import Condition
        pending=self.struck
        fact=FaithConsciousnessFact('gm:between-complete-injuries','pc',False)
        proof=PcFaithGmConsciousnessProof(fact,
            pending.source.battlefield.faith_context.gm_confirmation_id,len(pending.history))
        with self.assertRaisesRegex(ValueError,'Wound/Fate and mandatory consequences'):
            PcMeleeStep(pending,proof)
        committed=self.first
        after=PcMeleeStep(committed,replace(proof,after_step_count=len(committed.history))).state
        self.assertFalse(after.faith_actors[0].current_consciousness.conscious)
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.DEFENCELESS))

    @classmethod
    def setUpClass(cls):
        cls.paid=paid_patient()
        cls.struck=incoming_attack(cls.paid)
        cls.first=complete_wound(cls.struck)
        cls.second=complete_wound(strike(start_attack(finish_turn(cls.first)),(1,1)))
        cls.final_pending=strike(start_attack(finish_turn(cls.second)),(10,8,6))
        cls.accepted=complete_wound(cls.final_pending)
        ended=finish_turn(cls.accepted)
        advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
            ended.source.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
        cls.next_turn=commit(advanced,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(advanced,'pc')+':start',advanced.round_state,'pc')))

    def test_real_native_attack_defers_accepted_death_before_excluding_the_patient(self):
        accepted=self.accepted
        self.assertIsNotNone(self.struck.pending_wound)
        self.assertEqual(tuple(row.table_total for row in accepted.participant('patient').injury.wounds),(1,2,24))
        self.assertEqual(accepted.participant('patient').injury.wounds[-1].table_total,24)
        self.assertFalse(accepted.participant('patient').injury.dead)
        self.assertNotIn('patient',accepted.round_state.excluded_turn_entity_ids)
        self.assertEqual(len(accepted.morr_protections[0].pending_causes),1)
        self.assertEqual(accepted.participant('patient').daily_wounds.wound_count,3)
        self.assertIs(type(accepted.history[-1]),PcWoundCompletionProof)
        self.assertEqual(len(accepted.faith_combat_steps),19)
        ended=PcMeleeStep(accepted,judgement(accepted,FaithObservanceKind.BREACH)).state
        self.assertTrue(ended.participant('patient').injury.dead)
        self.assertNotIn('patient',tuple(row.actor_id for row in ended.live_party))
        self.assertEqual(ended.participant('patient').injury.wounds,accepted.participant('patient').injury.wounds)

    def test_voluntary_release_in_next_real_turn_excludes_patient_before_its_turn(self):
        state=self.next_turn
        self.assertEqual(state.round_state.round_number,2)
        self.assertNotIn('patient',state.round_state.completed_turn_entity_ids)
        self.assertIn('patient',tuple(row.actor_id for row in state.live_party))
        proof=PcMorrReleaseProof('release:next-turn','pc',
            state.morr_protections[0].contact.activation.instance_id,len(state.history))
        ended=PcMeleeStep(state,proof).state
        self.assertTrue(ended.participant('patient').injury.dead)
        self.assertIn('patient',ended.round_state.excluded_turn_entity_ids)
        self.assertEqual(ended.round_state.active_turn,state.round_state.active_turn)
        self.assertEqual(ended.participant('patient').daily_wounds,state.participant('patient').daily_wounds)

    def test_actual_carried_weapon_draw_breaks_contact_before_confirming_patient_death(self):
        from towr.domain.pc_weapon_inventory import expected_pc_weapon_swap
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        state=self.next_turn
        proof=expected_pc_weapon_swap(state)
        self.assertIsNotNone(proof,'the actual automatic tactic must prepare its carried weapon')
        self.assertTrue(proof.changes_equipment)
        before=state.participant('pc').weapon_inventory
        self.assertTrue(all(item.location is WeaponItemLocation.CARRIED for item in before.items))
        ended=commit(state,proof)
        contact=ended.morr_protections[0].current_contact
        self.assertTrue(contact.physically_broken)
        self.assertFalse(contact.active)
        self.assertFalse(contact.latest.touching_confirmed)
        self.assertEqual(contact.latest.inventory,ended.participant('pc').weapon_inventory)
        self.assertEqual(ended.participant('pc').weapon_inventory,proof.state)
        self.assertEqual(tuple(item.id for item in proof.state.items),tuple(item.id for item in before.items))
        self.assertTrue(ended.participant('patient').injury.dead)
        self.assertIn('patient',ended.round_state.excluded_turn_entity_ids)
        self.assertEqual(ended.participant('patient').daily_wounds,state.participant('patient').daily_wounds)
        self.assertEqual(ended.round_state.active_turn,state.round_state.active_turn)
        self.assertIs(ended.history[-1],proof)
        # Restored observance cannot repair physical contact or resurrect.
        restored=PcMeleeStep(ended,judgement(ended,FaithObservanceKind.BREACH)).state
        amends=judgement(restored,FaithObservanceKind.AMENDS,'gm:amends-after-draw')
        restored=PcMeleeStep(restored,amends).state
        self.assertFalse(restored.morr_protections[0].current_contact.active)
        self.assertTrue(restored.participant('patient').injury.dead)

    def test_actual_movement_after_terminal_wound_ends_contact_and_confirms_death(self):
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move,execute_pc_faith_free_move
        state=self.next_turn
        origin=state.battlefield.spatial.placement_for('pc').zone_id
        path=(state.battlefield.spatial.graph.adjacent_zone_ids(origin)[0],)
        proof=execute_pc_faith_free_move(build_pc_faith_free_move(state,'pc',path))
        ended=PcMeleeStep(state,proof).state
        self.assertTrue(ended.participant('patient').injury.dead)
        self.assertIn('patient',ended.round_state.excluded_turn_entity_ids)
        self.assertEqual(ended.morr_protections[0].current_contact.latest.battlefield,ended.battlefield)
        self.assertEqual(ended.participant('patient').daily_wounds,state.participant('patient').daily_wounds)
        self.assertEqual(ended.battlefield.spatial.free_move_used_entity_ids,('pc',))

    def test_actual_terminal_body_controls_hands_and_routes_without_invented_row20_effects(self):
        from towr.domain.pc_heavy_wound_models import usable_hands
        from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
        from towr.domain.pc_battlefield_movement_models import battlefield_path_available
        from towr.domain.pc_melee_models import PcWeaponHand
        from towr.domain.condition_models import Condition
        from towr.domain.pc_morr_combat_models import validate_morr_combat_scope
        state=self.accepted;member=state.participant('patient')
        self.assertEqual(member.terminal_body,state.morr_protections[0].terminal_wounds)
        self.assertEqual(usable_hands(member),(PcWeaponHand.RIGHT,))
        self.assertTrue(terminal_body_allows_actions(member))
        self.assertEqual(member.body_facts,())
        self.assertFalse(member.injury.conditions.has(Condition.DEFENCELESS))
        origin=state.battlefield.spatial.placement_for('patient').zone_id
        path=(state.battlefield.spatial.graph.adjacent_zone_ids(origin)[0],)
        self.assertFalse(battlefield_path_available(state,'patient',path))
        self.assertTrue(battlefield_path_available(state,'pc',path))
        # Another actor's real action is not blocked by the patient's anatomy.
        slot=next(proof for proof in reversed(state.history) if type(proof) is CombatActionSlotResult)
        validate_morr_combat_scope(state,slot)
        with self.assertRaises((TypeError,ValueError)):
            replace(state,party=tuple(replace(row,terminal_body=()) if row.actor_id=='patient' else row
                for row in state.party))

    def test_original_history_and_complete_before_frame_cannot_be_replaced(self):
        state=self.first
        with self.assertRaises((ValueError,TypeError)):replace(state,faith_combat_steps=())
        with self.assertRaises((ValueError,TypeError)):
            replace(state,faith_combat_steps=(*state.faith_combat_steps,state.faith_combat_steps[-1]))
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(state,PcFaithCombatProof(self.paid,state.history[-1]))
        poisoned=deepcopy(state)
        object.__setattr__(poisoned.party[1].injury,'dead',0)
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(poisoned,judgement(poisoned,FaithObservanceKind.BREACH))

    def test_native_patient_sequence_does_not_supply_terminal_facts_for_the_priest(self):
        with self.assertRaisesRegex(ValueError,'all four actual terminal Wound outcomes for pc'):
            initial_pc_melee_state(self.accepted.source)

    def test_protected_wound_never_constructs_an_intermediate_confirmed_dead_frame(self):
        original=PcMeleeState.__post_init__
        def check(frame):
            if frame.pending_wound is None and frame.morr_protections:
                patient=next(row for row in frame.party if row.actor_id=='patient')
                if not frame.morr_protections[0].dead:
                    self.assertFalse(patient.injury.dead,'protected mortality must precede native construction')
            original(frame)
        with patch.object(PcMeleeState,'__post_init__',check):
            accepted=complete_wound(self.final_pending)
        self.assertEqual(accepted,self.accepted)


class GeneratedPcMorrCombatTests(TestCase):
    def test_generated_components_keep_the_same_actual_attack_and_wound_owner(self):
        description=patient_scene()
        components=replace(npc(),strength=5,agility=4)
        description=replace(description,enemies=(components.participant('minion1'),*description.enemies[1:]))
        struck=incoming_attack(paid_patient(description))
        accepted=complete_wound(struck)
        self.assertEqual(accepted.source.enemy('minion1').definition.generated_components,components)
        self.assertEqual(accepted.participant('patient').injury.wounds[-1].table_total,1)
        self.assertEqual(accepted.morr_protections[0].state,accepted.participant('patient').injury)
        self.assertFalse(accepted.morr_protections[0].dead)


def equipped_terminal_scene(*,shield=False,overload=False):
    from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
    from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
    from tests.support.pc_shield_scenarios import shield_loadout
    from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
    from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
    from towr.domain.attack_models import ResilienceProfile
    description=patient_scene();patient=description.party[1]
    # This real held tool and the other held implement occupy distinct hands.
    tool=ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.HELD,WeaponGrip.RIGHT)
    if shield:
        patient=replace(patient,pc=replace(patient.pc,tools=(tool,)),shield=shield_loadout(PcWeaponHand.LEFT))
    else:
        patient=replace(patient,pc=replace(patient.pc,strength=1,weapon=PcMeleeWeapon.SWORD,tools=(tool,)),
            initial_weapon_hand=PcWeaponHand.LEFT,
            combat_equipment=(PcWeaponItem('blade',PcMeleeWeapon.SWORD,PcItemLocation.HELD,PcWeaponHand.LEFT),))
        if overload:
            patient=replace(patient,combat_equipment=(*patient.combat_equipment,
                PcWeaponItem('spare',PcMeleeWeapon.DAGGER,PcItemLocation.CARRIED,None)))
    # Numeric authored opponents withstand the patient's first real hit.
    # The ordinary hit/Staggered path still runs; no dead Minion is skipped.
    enemies=tuple(replace(row,definition=replace(row.definition,resilience=ResilienceProfile(6)),
        state=replace(row.state,current_resilience=ResilienceProfile(6))) for row in description.enemies)
    # The continuation scene explicitly has no carried weapon for the
    # unarmed priest; automatic tactics must not silently draw one while
    # claiming to keep two free hands in contact with the patient.
    priest=replace(description.party[0],combat_equipment=()) if overload else description.party[0]
    return replace(description,party=(priest,patient),enemies=enemies)


def terminal_equipped_patient(description):
    state=complete_wound(incoming_attack(paid_patient(description)))
    state=complete_wound(strike(start_attack(finish_turn(state)),(1,1)))
    pending=strike(start_attack(finish_turn(state)),(10,9,6))
    return pending,complete_wound(pending)


def terminal_patient_turn(ended):
    """Real priest action, optional NPC defeat, then the actual empty PC turn."""
    from towr.domain.injury_models import ProfileStateChangeRequest
    from towr.domain.pc_melee_result_models import PcProfileWoundProof,PcIncapacitatedTurnEndProof
    from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
    from towr.domain.turn_models import CombatTurnEndResult
    from towr.domain.condition_models import Condition
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
        ended.source.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
    priest=strike(start_attack(advanced))
    if priest.pending and type(priest.pending[0]) is ProfileStateChangeRequest:
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        decision=pc_profile_wound_decision(priest,latest_pc_kernel_attack(priest)) if priest.pending[0].defeated else None
        priest=commit(priest,PcProfileWoundProof(priest.pending[0],decision))
    patient=finish_turn(priest)
    patient=commit(patient,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(patient,'patient')+':start',patient.round_state,'patient')))
    critical=None
    if patient.participant('patient').injury.conditions.has(Condition.CRITICALLY_INJURED):
        from towr.domain.pc_melee_result_models import PcCriticalProof,_pc_test,pc_after_test
        from towr.domain.critical_injury_models import CriticalInjuryTestRequest
        from towr.rules.critical_injury_resolution import resolve_critical_injury_test
        action_id=pc_melee_action_id(patient,'patient')
        test_request=_pc_test(patient,'patient',action_id+':critical:endurance',Skill.ENDURANCE)
        test=resolve_test(test_request,Constant(10))
        result=resolve_critical_injury_test(CriticalInjuryTestRequest(action_id+':critical','patient',
            pc_after_test(patient,'patient'),test_request.id),test)
        critical=PcCriticalProof(test_request,result,PcFateDecline('patient',test_request.id,'test',
            patient.source.participant('patient').fate_policy))
    clock=patient.round_state;turn=clock.active_turn
    after=replace(clock,active_turn=None,completed_turn_entity_ids=(*clock.completed_turn_entity_ids,'patient'))
    reason=('RULE-HEALTH-008:defenceless-turn' if patient.participant('patient').injury.conditions.has(Condition.DEFENCELESS)
        else 'RULE-FAITH-003:terminal-incapacity-turn')
    proof=PcIncapacitatedTurnEndProof(CombatTurnEndResult(pc_melee_action_id(patient,'patient')+':end',
        after,turn,after.next_side,after.round_complete,
        ('RULE-COMBAT-001:rounds-sides-turns',reason)),critical)
    return patient,commit(patient,proof)


class PcMorrTerminalEquipmentTests(TestCase):
    def test_real_fatal_wound_loss_removes_carrying_without_healing_or_extra_action(self):
        from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
        from towr.domain.condition_models import Condition
        pending,accepted=terminal_equipped_patient(equipped_terminal_scene(overload=True))
        self.assertTrue(pending.participant('patient').injury.conditions.has(Condition.BURDENED))
        member=accepted.participant('patient');ledger=accepted.morr_protections[0]
        self.assertFalse(member.injury.conditions.has(Condition.BURDENED))
        self.assertFalse(member.injury.dead)
        self.assertEqual(member.injury,ledger.state)
        carrying=tuple(row for row in ledger.entries if type(row) is MorrTerminalCarrying)
        self.assertEqual(len(carrying),1)
        self.assertEqual(carrying[0].state,ledger.state)
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertEqual(member.daily_wounds.wound_count,3)
        self.assertIs(type(accepted.history[-1]),PcWoundCompletionProof)
        ended=finish_turn(accepted)
        self.assertEqual(ended.morr_protections,accepted.morr_protections)
        self.assertEqual(ended.participant('patient'),member)
        patient,closed=terminal_patient_turn(ended)
        self.assertEqual(patient.round_state.active_turn.actor_id,'patient')
        self.assertEqual(patient.morr_protections[0].current_contact,accepted.morr_protections[0].current_contact)
        self.assertEqual(closed.participant('patient'),member)
        self.assertFalse(member.injury.dead)
        self.assertEqual(closed.morr_protections,patient.morr_protections)
        self.assertEqual(closed.history[-1].result.completed_turn.action_slots,())
        self.assertEqual(pc_melee_next_actor(closed),'minion2')

    def test_real_empty_turn_preserves_critical_consequence_and_expires_only_actual_timed_wound(self):
        from towr.domain.condition_models import Condition
        from towr.domain.faith_morr_death_models import MorrCriticalTest
        from towr.domain.faith_morr_expiry_models import MorrActionlessWoundExpiry
        description=equipped_terminal_scene(overload=True)
        state=complete_wound(incoming_attack(paid_patient(description),(6,)))
        state=complete_wound(strike(start_attack(finish_turn(state)),(9,8)))
        state=complete_wound(strike(start_attack(finish_turn(state)),(10,9,6)))
        self.assertEqual(tuple(row.table_total for row in state.participant('patient').injury.wounds),(6,17,25))
        patient,closed=terminal_patient_turn(finish_turn(state))
        before=patient.participant('patient');after=closed.participant('patient');ledger=closed.morr_protections[0]
        self.assertTrue(before.injury.conditions.has(Condition.DRAINED))
        self.assertFalse(after.injury.conditions.has(Condition.DRAINED))
        self.assertTrue(after.injury.conditions.has(Condition.BURDENED))
        self.assertTrue(after.injury.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(before.injury.conditions.has(Condition.DEFENCELESS))
        self.assertTrue(after.injury.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(closed.history[-1].critical.result.state.dead)
        self.assertFalse(after.injury.dead)
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertIs(type(ledger.entries[-2]),MorrCriticalTest)
        self.assertIs(type(ledger.entries[-1]),MorrActionlessWoundExpiry)
        self.assertEqual(after.injury.wounds,before.injury.wounds)
        self.assertEqual(after.daily_wounds,before.daily_wounds)
        self.assertEqual(after.weapon_inventory,before.weapon_inventory)
        self.assertEqual(after.fate,before.fate)
        self.assertEqual(after.timed_wounds,())
        self.assertEqual(closed.history[-1].result.completed_turn.action_slots,())
        released=PcMeleeStep(closed,judgement(closed,FaithObservanceKind.BREACH)).state
        self.assertTrue(released.participant('patient').injury.dead)
        self.assertEqual(released.participant('patient').injury.wounds,after.injury.wounds)
        self.assertFalse(released.participant('patient').injury.conditions.has(Condition.DRAINED))

    def test_real_defenceless_critical_death_is_deferred_before_frame_and_expiry(self):
        from towr.domain.condition_models import Condition
        from towr.domain.faith_morr_expiry_models import MorrActionlessWoundExpiry
        description=equipped_terminal_scene(overload=True)
        state=complete_wound(incoming_attack(paid_patient(description),(6,)))
        state=complete_wound(strike(start_attack(finish_turn(state)),(9,8)))
        state=complete_wound(strike(start_attack(finish_turn(state)),(10,10,2)))
        self.assertEqual(tuple(row.table_total for row in state.participant('patient').injury.wounds),(6,17,22))
        self.assertEqual(state.morr_protections[0].terminal_wounds,())
        self.assertEqual(state.morr_protections[0].pending_causes,())
        original=PcMeleeState.__post_init__
        def no_intermediate_death(frame):
            if frame.pending_wound is None and frame.morr_protections and not frame.morr_protections[0].dead:
                self.assertFalse(frame.participant('patient').injury.dead)
            original(frame)
        with patch.object(PcMeleeState,'__post_init__',no_intermediate_death):
            patient,closed=terminal_patient_turn(finish_turn(state))
        before=patient.participant('patient');after=closed.participant('patient');ledger=closed.morr_protections[0]
        self.assertTrue(before.injury.conditions.has(Condition.DEFENCELESS))
        self.assertTrue(closed.history[-1].critical.result.state.dead)
        self.assertFalse(after.injury.dead)
        self.assertFalse(after.injury.conditions.has(Condition.DRAINED))
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertEqual(ledger.pending_causes[0].cause_key[0],'critical')
        self.assertIs(type(ledger.entries[-1]),MorrActionlessWoundExpiry)
        self.assertEqual(after.injury.wounds,before.injury.wounds)
        self.assertEqual(after.daily_wounds,before.daily_wounds)
        self.assertEqual(after.weapon_inventory,before.weapon_inventory)
        self.assertEqual(after.fate,before.fate)
        released=PcMeleeStep(closed,judgement(closed,FaithObservanceKind.BREACH)).state
        self.assertTrue(released.participant('patient').injury.dead)
        self.assertEqual(released.participant('patient').injury.wounds,after.injury.wounds)

    def test_real_accepted_wound_drops_weapon_and_tool_at_actual_position_once(self):
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        pending,accepted=terminal_equipped_patient(equipped_terminal_scene())
        before=pending.participant('patient');member=accepted.participant('patient')
        self.assertEqual(member.injury.wounds[-1].table_total,25)
        self.assertFalse(member.injury.dead)
        self.assertIs(member.weapon_inventory.active.location,WeaponItemLocation.DROPPED)
        self.assertIs(member.tool_inventory.items[0].location,WeaponItemLocation.DROPPED)
        self.assertEqual(member.weapon_inventory.active.source,before.weapon_inventory.active.source)
        self.assertEqual(member.tool_inventory.items[0].source,before.tool_inventory.items[0].source)
        ground=accepted.battlefield.spatial.placement_for('patient').zone_id
        self.assertEqual(member.tool_inventory.items[0].dropped_zone_id,ground)
        self.assertEqual(len(accepted.briarroot_dropped_weapons),1)
        self.assertEqual(accepted.briarroot_dropped_weapons[0].ground.zone_id,ground)
        ended=finish_turn(accepted)
        self.assertEqual(ended.briarroot_dropped_weapons,accepted.briarroot_dropped_weapons)
        self.assertEqual(ended.participant('patient'),member)
        # Full before-source replay rejects putting either physical item back.
        for body in (replace(member,weapon_inventory=before.weapon_inventory),
                replace(member,tool_inventory=before.tool_inventory)):
            with self.assertRaises((TypeError,ValueError)):
                replace(accepted,party=(accepted.party[0],body))

    def test_real_accepted_wound_drops_shield_and_tool_with_matching_markers(self):
        from towr.domain.pc_shield_models import PcShieldLocation,_shield_marker_id
        _,accepted=terminal_equipped_patient(equipped_terminal_scene(shield=True))
        member=accepted.participant('patient')
        self.assertIs(member.shield.location,PcShieldLocation.DROPPED)
        self.assertIsNone(member.weapon_inventory.shield_hand)
        self.assertEqual(member.shield.ground.zone_id,member.tool_inventory.items[0].dropped_zone_id)
        marker=accepted.battlefield.spatial.placement_for(_shield_marker_id('patient'))
        self.assertEqual(marker.zone_id,member.shield.ground.zone_id)
        self.assertEqual(member.weapon_inventory.items,())
        with self.assertRaises((TypeError,ValueError)):
            replace(accepted,battlefield=replace(accepted.battlefield,spatial=replace(
                accepted.battlefield.spatial,placements=tuple(row for row in accepted.battlefield.spatial.placements
                    if row.entity_id!=marker.entity_id))))
