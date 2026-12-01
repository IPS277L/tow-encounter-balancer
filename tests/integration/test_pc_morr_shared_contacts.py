"""Actual paid native Prayers share a body and retain independent contacts."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import (
    patient_scene,commit,finish_turn,start_attack,strike,
)
from tests.support.faith_terminal_facts import terminal_facts
from towr.domain.condition_models import Condition
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_initial_morr_prayer_models import (
    build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer,
)
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_melee_models import PcFatePolicy,PcNearMissPolicy
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcWoundCompletionProof,PcFateDecline,prepare_pc_melee_state,
    build_pc_wound_completion,pc_melee_action_id,pc_melee_round_participants,
)
from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatTurnStartRequest
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def shared_scene(target='patient',*,terminal_unconscious=False,near_miss=False):
    """Two real acquired priests, an ordinary PC and three actual attackers."""
    description=patient_scene()
    first=description.participant('pc')
    second=replace(first,actor_id='priest:2',pc=replace(first.pc,id='priest:2-profile'),
        fate=replace(first.fate,actor_id='priest:2'),
        faith=replace(first.faith,gm_confirmation_id='gm:priest:2'),combat_equipment=(),
        defeat_decisions=tuple(replace(row,attacker_id='priest:2') for row in first.defeat_decisions))
    if near_miss:
        first=replace(first,fate_policy=PcFatePolicy.CONFIGURED,near_miss_policy=PcNearMissPolicy(24,0))
    context=description.battlefield.faith_context
    outcomes=terminal_facts(target)
    if terminal_unconscious:
        # These are the GM's declared future outcomes in the scene source,
        # before any Prayer or Wound. No actual body/history is rewritten.
        outcomes=tuple(replace(row,conscious=False,voluntary_actions_allowed=False,
            voluntary_movement_allowed=False) for row in outcomes)
    context=replace(context,consciousness=(*context.consciousness,
        FaithConsciousnessFact('gm:priest:2:awake','priest:2',True)),terminal_wounds=outcomes)
    return replace(description,party=(first,second,description.participant('patient')),
        pc_activation_order=('pc','priest:2','patient'),enemy_target_priority=(target,
            *tuple(actor for actor in ('pc','priest:2','patient') if actor!=target)),
        battlefield=replace(description.battlefield,faith_context=context))


def pay_both(target='patient',*,first_target=None,terminal_unconscious=False,near_miss=False):
    initial=prepare_pc_melee_state(shared_scene(target,terminal_unconscious=terminal_unconscious,
        near_miss=near_miss))
    first=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc',
        target if first_target is None else first_target))
    first_state=PcMeleeStep(initial,first).state
    before_second=finish_turn(first_state)
    second=execute_pc_morr_prayer(build_pc_morr_prayer(before_second,'priest:2',target))
    return initial,first_state,before_second,second,PcMeleeStep(before_second,second).state


def complete_actual_wound(state,actor):
    request=build_pc_wound_completion(state)
    completion=complete_character_wound_lifecycle(request)
    decline=(None if request.near_miss is not None else
        PcFateDecline(actor,state.pending_wound.request_id,'wound',state.source.participant(actor).fate_policy))
    return commit(state,PcWoundCompletionProof(completion,decline))


def mortal_patient(double,target='patient'):
    # Both priests have paid their own ordinary action. The ordinary PC's
    # actual Attack completes the player side before three genuine NPC turns.
    state=strike(start_attack(finish_turn(double)))
    state=complete_actual_wound(strike(start_attack(finish_turn(state)),(1,)),target)
    state=complete_actual_wound(strike(start_attack(finish_turn(state)),(1,1)),target)
    pending=strike(start_attack(finish_turn(state)),(10,8,6))
    return pending,complete_actual_wound(pending,target)


def judge(state,actor,kind,label):
    event=FaithObservanceEvent(label,actor,state.source.id,kind,label+':source',
        state.source.battlefield.faith_context.gm_confirmation_id)
    return PcMeleeStep(state,PcFaithGmJudgementProof(event,len(state.history))).state


def observe_consciousness(state,actor,conscious,label):
    fact=FaithConsciousnessFact(label,actor,conscious)
    proof=PcFaithGmConsciousnessProof(fact,
        state.source.battlefield.faith_context.gm_confirmation_id,len(state.history))
    return PcMeleeStep(state,proof).state


def next_priest_turn(state):
    ended=finish_turn(state)
    advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
        ended.source.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
    return commit(advanced,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(advanced,'pc')+':start',advanced.round_state,'pc')))


class PcMorrSharedContactTests(TestCase):
    def assert_cold_readmission(self,state):
        # The constructor audits every source/proof field in the copied DAG.
        # Comparing the two whole DAGs again expands every shared old frame
        # once per path; compare the admitted result's concrete owners instead.
        admitted=replace(deepcopy(state))
        self.assertIsNot(admitted,state)
        self.assertEqual(admitted.source,state.source)
        self.assertEqual(admitted.party,state.party)
        self.assertEqual(admitted.enemies,state.enemies)
        self.assertEqual(admitted.round_state,state.round_state)
        self.assertEqual(admitted.morr_protections,state.morr_protections)
        self.assertEqual(len(admitted.history),len(state.history))
        self.assertEqual(tuple(row.after_step_count for row in admitted.faith_combat_steps),
            tuple(row.after_step_count for row in state.faith_combat_steps))
    @classmethod
    def setUpClass(cls):
        cls.initial,cls.first,cls.before_second,cls.second,cls.double=pay_both()
        cls.pending,cls.mortal=mortal_patient(cls.double)

    def test_late_paid_prayer_appends_a_contact_to_one_existing_actual_body(self):
        state=self.double
        self.assertEqual(self.before_second.round_state.active_turn,None)
        self.assertEqual(self.second.turn_start.turn.actor_id,'priest:2')
        self.assertEqual(self.second.source_request.source,self.before_second)
        self.assertEqual(state.history,(*self.before_second.history,self.second))
        self.assertEqual(len(state.morr_protections),1)
        ledger=state.morr_protections[0]
        self.assertEqual(len(ledger.current_contacts),2)
        self.assertEqual(tuple(row.activation.actor_id for row in ledger.current_contacts),('pc','priest:2'))
        self.assertTrue(all(row.active for row in ledger.current_contacts))
        self.assertTrue(ledger.protected)
        self.assertEqual(ledger.initial_state,self.initial.participant('patient').injury)
        self.assertEqual(ledger.state,state.participant('patient').injury)
        self.assertEqual(state.party,self.before_second.party)
        self.assert_cold_readmission(state)
        with self.assertRaises((TypeError,ValueError)):
            PcMeleeStep(state,self.second)
        with self.assertRaises((TypeError,ValueError)):
            replace(state,morr_protections=self.first.morr_protections)

    def test_one_body_records_fatal_wound_once_while_either_priest_protects_it(self):
        state=self.mortal
        self.assertIsNotNone(self.pending.pending_wound)
        self.assertEqual(tuple(row.table_total for row in state.participant('patient').injury.wounds),(1,2,24))
        self.assertFalse(state.participant('patient').injury.dead)
        self.assertNotIn('patient',state.round_state.excluded_turn_entity_ids)
        ledger=state.morr_protections[0]
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertEqual(len(ledger.terminal_wounds),1)
        self.assertEqual(state.participant('patient').daily_wounds.wound_count,3)
        self.assertEqual(len(ledger.current_contacts),2)
        self.assertTrue(ledger.protected)

    def test_one_breach_is_independent_and_last_loss_confirms_pending_death(self):
        state=judge(self.mortal,'pc',FaithObservanceKind.BREACH,'gm:first-breach')
        self.assertFalse(state.participant('patient').injury.dead)
        self.assertEqual(tuple(row.active for row in state.morr_protections[0].current_contacts),(False,True))
        self.assertTrue(state.morr_protections[0].protected)
        state=judge(state,'pc',FaithObservanceKind.AMENDS,'gm:first-amends')
        self.assertTrue(all(row.active for row in state.morr_protections[0].current_contacts))
        state=judge(state,'priest:2',FaithObservanceKind.BREACH,'gm:second-breach')
        self.assertFalse(state.participant('patient').injury.dead)
        ended=judge(state,'pc',FaithObservanceKind.BREACH,'gm:last-breach')
        self.assertTrue(ended.participant('patient').injury.dead)
        self.assertTrue(ended.morr_protections[0].dead)
        self.assertFalse(ended.morr_protections[0].protected)
        # Its ordinary turn was already completed before the NPC Wounds;
        # confirming death must not rewrite that actual round history.
        self.assertIn('patient',ended.round_state.completed_turn_entity_ids)
        self.assertNotIn('patient',ended.round_state.excluded_turn_entity_ids)
        self.assertEqual(ended.participant('patient').injury.wounds,self.mortal.participant('patient').injury.wounds)
        self.assertEqual(ended.participant('patient').daily_wounds,self.mortal.participant('patient').daily_wounds)
        self.assert_cold_readmission(ended)

    def test_voluntary_release_of_one_contact_on_real_owner_turn_preserves_other_priest(self):
        state=next_priest_turn(self.mortal)
        contact=state.morr_protections[0].current_contacts[0]
        proof=PcMorrReleaseProof('release:first-only','pc',contact.activation.instance_id,len(state.history))
        released=PcMeleeStep(state,proof).state
        self.assertFalse(released.participant('patient').injury.dead)
        self.assertEqual(released.round_state,state.round_state)
        self.assertTrue(released.morr_protections[0].current_contacts[0].physically_broken)
        self.assertTrue(released.morr_protections[0].current_contacts[1].active)
        self.assertEqual(released.history,(*state.history,proof))
        ended=judge(released,'priest:2',FaithObservanceKind.BREACH,'gm:last-after-release')
        self.assertTrue(ended.participant('patient').injury.dead)
        self.assertIn('patient',ended.round_state.excluded_turn_entity_ids)
        with self.assertRaises((TypeError,ValueError)):
            PcMeleeStep(released,replace(proof,id='release:repeat',after_step_count=len(released.history)))

    def test_self_priest_loses_injured_hand_contact_but_another_priest_keeps_him_alive(self):
        _,_,_,_,double=pay_both('pc')
        pending,state=mortal_patient(double,'pc')
        # A table roll is provisional until the actual Fate decision. Its
        # lethal anatomy must not permanently break an existing contact.
        self.assertTrue(pending.morr_protections[0].current_contacts[0].active)
        self.assertFalse(pending.morr_protections[0].current_contacts[0].physically_broken)
        priest=state.participant('pc')
        ledger=state.morr_protections[0]
        self.assertEqual(tuple(row.table_total for row in priest.injury.wounds),(1,2,24))
        self.assertFalse(priest.injury.dead)
        self.assertEqual(len(ledger.current_contacts),2)
        self.assertTrue(ledger.current_contacts[0].physically_broken)
        self.assertFalse(ledger.current_contacts[0].active)
        self.assertTrue(ledger.current_contacts[1].active)
        self.assertEqual(ledger.state,priest.injury)
        ended=judge(state,'priest:2',FaithObservanceKind.BREACH,'gm:self-last-breach')
        self.assertTrue(ended.participant('pc').injury.dead)
        self.assertIn('pc',ended.round_state.completed_turn_entity_ids)
        self.assertNotIn('pc',ended.round_state.excluded_turn_entity_ids)
        self.assertEqual(ended.participant('pc').injury.wounds,priest.injury.wounds)

    def test_near_miss_cancellation_preserves_real_self_and_external_contacts(self):
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
        initial,_,_,_,double=pay_both('pc',near_miss=True)
        pending,state=mortal_patient(double,'pc')
        self.assertEqual(pending.pending_wound.wound_result.table_roll.total,24)
        self.assertTrue(pending.pending_wound.wound_result.state.dead)
        self.assertTrue(all(row.active for row in pending.morr_protections[0].current_contacts))
        self.assertTrue(all(not row.physically_broken for row in pending.morr_protections[0].current_contacts))
        completion=state.history[-1].completion
        self.assertIs(completion.outcome,CharacterWoundLifecycleOutcome.NEAR_MISS)
        self.assertEqual(completion.near_miss_application.cancelled_wound.table_total,24)
        self.assertIsNotNone(completion.fate_burn)
        self.assertEqual(completion.fate_burn.previous_state,initial.participant('pc').fate)
        self.assertEqual(state.participant('pc').fate,completion.fate_burn.state)
        self.assertEqual(state.participant('pc').fate.rating,initial.participant('pc').fate.rating-1)
        self.assertEqual(tuple(row.table_total for row in state.participant('pc').injury.wounds),(1,2))
        self.assertEqual(state.participant('pc').daily_wounds.wound_count,2)
        self.assertFalse(state.participant('pc').injury.dead)
        self.assertEqual(state.participant('pc').terminal_body,())
        ledger=state.morr_protections[0]
        self.assertEqual(ledger.pending_causes,())
        self.assertEqual(ledger.terminal_wounds,())
        self.assertEqual(ledger.state,state.participant('pc').injury)
        self.assertTrue(all(row.active for row in ledger.current_contacts))
        self.assertTrue(all(not row.physically_broken for row in ledger.current_contacts))
        self.assertTrue(ledger.protected)

    def test_real_terminal_hand_loss_updates_another_body_contact_in_the_shared_bank(self):
        _,_,_,_,double=pay_both('pc',first_target='patient')
        self.assertEqual(tuple(row.target_id for row in double.morr_protections),('patient','pc'))
        self.assertEqual(tuple(row.current_contacts[0].activation.actor_id
            for row in double.morr_protections),('pc','priest:2'))
        _,state=mortal_patient(double,'pc')
        patient,priest=state.morr_protections
        self.assertFalse(patient.current_contacts[0].active)
        self.assertTrue(patient.current_contacts[0].physically_broken)
        self.assertTrue(priest.current_contacts[0].active)
        self.assertFalse(state.participant('pc').injury.dead)
        self.assertFalse(state.participant('patient').injury.dead)
        self.assertEqual(patient.state,state.participant('patient').injury)
        self.assertEqual(priest.state,state.participant('pc').injury)
        self.assertEqual(patient.pending_causes,())
        self.assertEqual(len(priest.pending_causes),1)
        ended=judge(state,'priest:2',FaithObservanceKind.BREACH,'gm:chain-last-breach')
        self.assertTrue(ended.participant('pc').injury.dead)
        self.assertFalse(ended.participant('patient').injury.dead)
        self.assertTrue(ended.morr_protections[0].current_contacts[0].physically_broken)
        self.assertEqual(ended.morr_protections[0].state,state.participant('patient').injury)
        self.assert_cold_readmission(ended)

    def test_gm_unconsciousness_breaks_only_own_contact_and_true_removes_its_own_flag(self):
        _,_,_,_,state=pay_both('pc')
        before=state.participant('pc')
        asleep=observe_consciousness(state,'pc',False,'gm:self:unconscious')
        priest=asleep.participant('pc')
        contacts=asleep.morr_protections[0].current_contacts
        self.assertTrue(priest.injury.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(priest.injury.dead)
        self.assertTrue(contacts[0].physically_broken)
        self.assertFalse(contacts[0].active)
        self.assertFalse(contacts[0].latest.caster_conscious)
        self.assertTrue(contacts[1].active)
        self.assertTrue(asleep.morr_protections[0].protected)
        self.assertEqual(asleep.round_state,state.round_state)
        awake=observe_consciousness(asleep,'pc',True,'gm:self:awake-again')
        self.assertFalse(awake.participant('pc').injury.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(awake.participant('pc').injury,before.injury)
        self.assertEqual(awake.participant('pc').daily_wounds,before.daily_wounds)
        self.assertFalse(awake.participant('pc').injury.dead)
        self.assertTrue(awake.morr_protections[0].current_contacts[0].physically_broken)
        self.assertFalse(awake.morr_protections[0].current_contacts[0].active)
        self.assertTrue(awake.morr_protections[0].current_contacts[1].active)
        self.assertEqual(awake.round_state,state.round_state)

    def test_gm_true_does_not_remove_independent_terminal_unconsciousness(self):
        _,_,_,_,double=pay_both('pc',terminal_unconscious=True)
        _,state=mortal_patient(double,'pc')
        before=state.participant('pc')
        self.assertFalse(state.morr_protections[0].terminal_wounds[0].facts.conscious)
        self.assertTrue(before.injury.conditions.has(Condition.DEFENCELESS))
        asleep=observe_consciousness(state,'pc',False,'gm:terminal:unconscious')
        awake=observe_consciousness(asleep,'pc',True,'gm:terminal:awake-report')
        self.assertTrue(awake.participant('pc').injury.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(awake.participant('pc').injury.dead)
        self.assertEqual(awake.participant('pc').injury.wounds,before.injury.wounds)
        self.assertEqual(awake.participant('pc').daily_wounds,before.daily_wounds)
        self.assertEqual(awake.participant('pc').terminal_body,before.terminal_body)
        self.assertFalse(awake.morr_protections[0].current_contacts[0].active)
        self.assertTrue(awake.morr_protections[0].current_contacts[1].active)
        self.assertEqual(len(awake.morr_protections[0].pending_causes),1)
        self.assert_cold_readmission(awake)

