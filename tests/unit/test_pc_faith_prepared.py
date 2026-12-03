"""Canonical public-frame Faith fallback; the public execution gate stays separate."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_melee_result_models import PcMeleeState,prepare_pc_melee_state,validate_pc_melee_state_source
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.engine.pc_melee_runner import run_pc_melee_scenario,complete_pc_melee_step
from towr.engine.pc_prepared import _run_canonical_faith
from towr.simulation._pc_melee_trial_observer import PcMeleeTrialObserver


class RecordingD10:
    def __init__(self):self.calls=[]
    def randint(self,low,high):
        if not low<=10<=high:raise AssertionError('the literal test source expects a d10')
        self.calls.append((low,high,10))
        return 10


def description(*,npc_owner=False):
    # First Faith acquisition gives its neutral Taal Favour but no action
    # Prayers or Miracles. This tests the backend independently of tactical
    # Prayer selection and keeps real ordinary turns on both sides.
    source=priest_source(held=True,rank=1,deity=DeityId.TAAL)
    if npc_owner:
        member=replace(source.party[0],talents=(),faith=None,talent_facts=None)
        priest=replace(npc(),talents=faith_talents(1,deity=DeityId.TAAL),
            faith=FaithBattleSource('gm:npc-favour',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        context=source.battlefield.faith_context
        source=replace(source,party=(member,),enemies=(priest.participant('minion1'),),
            battlefield=replace(source.battlefield,faith_context=replace(context,consciousness=(
                *context.consciousness,FaithConsciousnessFact('gm:npc-awake','minion1',True)))))
    return source


def without_faith(source):
    party=tuple(replace(member,talents=(),faith=None,talent_facts=None) for member in source.party)
    enemies=tuple(replace(row.definition.generated_components,talents=(),faith=None,talent_facts=None).participant(
        row.state.actor_id,side=row.state.side) for row in source.enemies)
    return replace(source,party=party,enemies=enemies,battlefield=replace(source.battlefield,faith_context=None))


class PcFaithPreparedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs=[]
        for npc_owner in (False,True):
            source=description(npc_owner=npc_owner)
            before=prepare_pc_melee_state(source)
            rng=RecordingD10();events=[]
            summary=_run_canonical_faith(before,rng,on_transition=lambda *event:events.append(event))
            cls.runs.append((source,before,summary,rng,events))

    def test_pc_and_npc_favour_runs_keep_the_same_literal_draws_as_ordinary_combat(self):
        for source,before,summary,rng,events in self.runs:
            with self.subTest(owner=before.faith_actors[0].actor_id):
                plain_rng=RecordingD10()
                plain=run_pc_melee_scenario(without_faith(source),plain_rng)
                self.assertEqual(rng.calls,plain_rng.calls)
                self.assertTrue(rng.calls)
                self.assertEqual(summary.outcome,plain.outcome)
                self.assertEqual(summary.executed_actions,plain.executed_actions)
                self.assertEqual(summary.started_rounds,plain.started_rounds)
                self.assertEqual(summary.source,source)
                self.assertIs(type(summary.state),PcMeleeState)
                self.assertTrue(summary.state.faith_combat_steps)
                self.assertFalse(hasattr(summary.state,'_owner'))
                self.assertFalse(hasattr(summary.state.enemy('minion1').state,'fate'))

    def test_observer_receives_raw_proof_and_each_actual_before_after_then_cold_replay(self):
        for source,initial,summary,rng,events in self.runs:
            with self.subTest(owner=initial.faith_actors[0].actor_id):
                observer=PcMeleeTrialObserver(source)
                current=initial
                calls=tuple(rng.calls)
                for before,proof,after in events:
                    self.assertIs(type(before),PcMeleeState)
                    self.assertIs(type(after),PcMeleeState)
                    self.assertIs(after.history[-1],proof)
                    self.assertIsNot(type(proof),PcFaithCombatProof)
                    self.assertEqual(before,current)
                    observer.observe(before,proof,after)
                    current=complete_pc_melee_step(current,proof).state
                    self.assertEqual(current,after)
                self.assertEqual(observer.observed_transitions,len(events))
                self.assertEqual(current,summary.state)
                self.assertEqual(tuple(rng.calls),calls)
                self.assertEqual(replace(summary.state),summary.state)

    def test_completed_summary_rechecks_action_count_and_public_close_does_not_invalidate_evidence(self):
        summary=self.runs[0][2]
        for count in (True,summary.executed_actions+1):
            with self.subTest(count=count),self.assertRaises(ValueError):replace(summary,executed_actions=count)
        with self.assertRaises(TypeError):replace(summary,state=summary.source)
        summary.close();summary.close()
        validate_pc_melee_state_source(summary.state)
        self.assertEqual(replace(summary),summary)

    def test_internal_seam_requires_exact_fresh_faith_source_and_callable_callback(self):
        source,initial,summary,rng,events=self.runs[0]
        for value in (source,object()):
            with self.subTest(value=type(value)),self.assertRaises(TypeError):
                _run_canonical_faith(value,RecordingD10())
        with self.assertRaises(ValueError):_run_canonical_faith(summary.state,RecordingD10())
        with self.assertRaises(ValueError):
            _run_canonical_faith(prepare_pc_melee_state(without_faith(source)),RecordingD10())
        with self.assertRaises(TypeError):_run_canonical_faith(initial,RecordingD10(),on_transition=True)

    def test_callback_cannot_poison_actual_public_evidence_without_readmission_failure(self):
        initial=prepare_pc_melee_state(description())
        def corrupt(before,proof,after):object.__setattr__(after,'faith_actors',())
        with self.assertRaises((TypeError,ValueError)):
            _run_canonical_faith(initial,RecordingD10(),on_transition=corrupt)
        # The callback changed its actual derived frame, not the initial body.
        validate_pc_melee_state_source(initial)
        self.assertEqual(initial.history,())
