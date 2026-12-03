"""Actual native Prayer history, authoritative observations and closed admission."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_pc_initial_morr_prayer import source,allied_source
from tests.unit.test_talent_execution_boundary import NoDraw
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcMeleeScenarioResult,PcMeleeOutcome,prepare_pc_melee_state,initial_pc_melee_state,
)
from towr.domain.turn_models import CombatTurnStartRequest
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.rules.turn_resolution import start_combat_turn
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest


def paid_step():
    initial=prepare_pc_melee_state(source())
    paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','minion1'))
    return PcMeleeStep(initial,paid)


def judgement(state,kind,label='gm:judgement'):
    event=FaithObservanceEvent(label,'pc',state.source.id,kind,label+':source',
        state.source.battlefield.faith_context.gm_confirmation_id)
    return PcFaithGmJudgementProof(event,len(state.history))


class PcFaithJournalTests(TestCase):
    def test_single_event_append_avoids_duplicate_prefix_replay_and_keeps_cold_readmission(self):
        import towr.domain.pc_faith_journal_models as journal
        state=paid_step().state
        unchanged=deepcopy(state)
        proof=judgement(state,FaithObservanceKind.BREACH)
        original=journal._prefix_values
        # Count full audits, not time: append should admit its before frame
        # and let the ordinary after constructor audit the resulting prefix.
        with patch.object(journal,'_prefix_values',wraps=original) as audits:
            after=PcMeleeStep(state,proof).state
        self.assertGreaterEqual(audits.call_count,1)
        self.assertLessEqual(audits.call_count,2)
        self.assertEqual(state,unchanged)
        self.assertEqual(after.history,(*state.history,proof))
        self.assertFalse(after.faith_actors[0].observance.benefits_active)
        self.assertFalse(after.morr_protections[0].current_contact.active)
        # A new object outside the measured append still takes ordinary
        # constructor validation; no trusted/cached-after frame is required.
        copied=deepcopy(after)
        with patch.object(journal,'_prefix_values',wraps=original) as cold_audits:
            cold=replace(copied)
        self.assertGreaterEqual(cold_audits.call_count,1)
        self.assertEqual(cold,after)

    def test_generated_profile_and_champion_allies_use_the_same_paid_history_without_fate(self):
        for champion in (False,True):
            with self.subTest(champion=champion):
                initial=prepare_pc_melee_state(allied_source(champion=champion))
                paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'ally','pc'))
                active=PcMeleeStep(initial,paid).state
                proof=PcMorrReleaseProof('release:ally','ally',paid.protection.contact.activation.instance_id,1)
                released=PcMeleeStep(active,proof).state
                self.assertTrue(active.morr_protections[0].current_contact.active)
                self.assertFalse(released.morr_protections[0].current_contact.active)
                self.assertEqual(released.enemies,initial.enemies)
                self.assertEqual(released.party,initial.party)
                self.assertEqual(released.round_state,paid.prayer.round_state)
                self.assertEqual(released.history,(paid,proof))
                self.assertFalse(hasattr(released.enemy('ally').state,'fate'))

    def test_paid_prayer_is_one_actual_step_and_preserves_all_other_resources(self):
        step=paid_step();before=step.source;after=step.state;paid=step.proof
        self.assertEqual(before.history,())
        self.assertIsNone(before.round_state.active_turn)
        self.assertEqual(after.history,(paid,))
        self.assertEqual(after.round_state,paid.prayer.round_state)
        self.assertEqual(after.morr_protections,(paid.protection,))
        self.assertTrue(after.morr_protections[0].current_contact.active)
        self.assertEqual(after.party,before.party)
        self.assertEqual(after.enemies,before.enemies)
        self.assertEqual(after.battlefield,before.battlefield)
        self.assertEqual(after.faith_actors,before.faith_actors)
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(replace(step),step)

    def test_actual_judgements_suspend_and_restore_unbroken_contact_without_repaying(self):
        state=paid_step().state
        breach=PcMeleeStep(state,judgement(state,FaithObservanceKind.BREACH)).state
        self.assertFalse(breach.morr_protections[0].current_contact.active)
        self.assertFalse(breach.morr_protections[0].current_contact.physically_broken)
        restored=PcMeleeStep(breach,judgement(breach,FaithObservanceKind.AMENDS,'gm:amends')).state
        self.assertTrue(restored.morr_protections[0].current_contact.active)
        self.assertEqual(restored.round_state,state.round_state)
        self.assertEqual(restored.party,state.party)
        self.assertEqual(restored.enemies,state.enemies)
        self.assertEqual(len(restored.history),3)

    def test_release_is_owned_prefix_bound_and_cannot_be_repeated(self):
        state=paid_step().state
        instance=state.morr_protections[0].contact.activation.instance_id
        proof=PcMorrReleaseProof('release','pc',instance,1)
        ended=PcMeleeStep(state,proof).state
        self.assertFalse(ended.morr_protections[0].current_contact.active)
        self.assertEqual(ended.round_state,state.round_state)
        for invalid in (replace(proof,id='again',after_step_count=2),
                replace(proof,id='foreign',actor_id='minion1'),
                replace(proof,id='other',instance_id='other'),
                replace(proof,id='stale',after_step_count=0)):
            with self.subTest(invalid=invalid),self.assertRaises((ValueError,TypeError)):
                PcMeleeStep(ended if invalid.id=='again' else state,invalid)

    def test_gm_consciousness_break_is_sticky_after_awareness_returns(self):
        state=paid_step().state
        def observation(current,label,value):
            return PcFaithGmConsciousnessProof(FaithConsciousnessFact(label,'pc',value),
                state.source.battlefield.faith_context.gm_confirmation_id,len(current.history))
        asleep=PcMeleeStep(state,observation(state,'gm:asleep',False)).state
        awake=PcMeleeStep(asleep,observation(asleep,'gm:awake-again',True)).state
        self.assertTrue(awake.faith_actors[0].current_consciousness.conscious)
        self.assertTrue(awake.morr_protections[0].current_contact.physically_broken)
        self.assertFalse(awake.morr_protections[0].current_contact.active)
        self.assertEqual(awake.party,state.party)
        self.assertEqual(awake.round_state,state.round_state)

    def test_initial_prayer_cannot_be_reused_after_a_step_or_a_prior_gm_event(self):
        step=paid_step()
        with self.assertRaises(ValueError):PcMeleeStep(step.state,step.proof)
        event=judgement(step.source,FaithObservanceKind.BREACH)
        observed=PcMeleeStep(step.source,event).state
        with self.assertRaisesRegex(ValueError,'replayed or rebased'):
            PcMeleeStep(observed,step.proof)

    def test_foreign_gm_battle_actor_or_paid_event_identity_cannot_supply_observance(self):
        state=paid_step().state;proof=judgement(state,FaithObservanceKind.BREACH)
        variants=(replace(proof,event=replace(proof.event,gm_confirmation_id='foreign')),
            replace(proof,event=replace(proof.event,battle_id='foreign')),
            replace(proof,event=replace(proof.event,actor_id='minion1')),
            replace(proof,event=replace(proof.event,event_id=state.history[0].source_request.id)),
            replace(proof,after_step_count=0))
        for invalid in variants:
            with self.subTest(invalid=invalid),self.assertRaises((ValueError,TypeError)):
                PcMeleeStep(state,invalid)

    def test_no_naked_health_clock_item_or_protection_edit_without_its_actual_proof(self):
        step=paid_step();state=step.state
        self.assertEqual(state,deepcopy(state))
        for changes in ({'morr_protections':()}, {'round_state':step.source.round_state},
                {'party':(replace(state.party[0],injury=replace(state.party[0].injury,dead=True)),)},
                {'history':()}, {'battlefield':None}):
            with self.subTest(changes=changes.keys()),self.assertRaises((ValueError,TypeError)):
                replace(state,**changes)
        with self.assertRaises(ValueError):
            replace(step.source,morr_protections=(step.proof.protection,))

    def test_source_cache_substitution_is_rejected_before_an_observation(self):
        state=deepcopy(paid_step().state)
        object.__setattr__(state.round_state,'round_number',True)
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(state,judgement(state,FaithObservanceKind.BREACH))

    def test_partial_paid_prefix_does_not_replace_missing_morr_creature_facts(self):
        step=paid_step();state=step.state
        for run in (lambda:initial_pc_melee_state(state.source),
                lambda:PcMeleeSimulationRequest(state.source,42,1),
                lambda:run_pc_melee_scenario(state.source,NoDraw()),
                lambda:PcMeleeScenarioResult(state.source,(step,),PcMeleeOutcome.ROUND_LIMIT)):
            with self.assertRaisesRegex(ValueError,'Morr weapon Favour requires actual creature nature'):run()
        ordinary=start_combat_turn(CombatTurnStartRequest('ordinary',step.source.round_state,'pc'))
        with self.assertRaisesRegex(ValueError,'Morr weapon Favour requires actual creature nature'):
            PcMeleeStep(step.source,ordinary)
