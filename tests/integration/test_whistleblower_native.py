"""Whistleblower pays an actual Recover and calls finite Town Watch (GM1.1 VII97)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_whistleblower_models import (
    PcWhistleblowerArrivalProof, PcWhistleblowerSignalProof, WhistleblowerCall,
    WhistleblowerReinforcement, WHISTLEBLOWER_RETREAT_RULE_ID, whistleblower_retreat_pursuit,
)
from towr.domain.turn_models import CombatActionKind, CombatSide, CombatTurnStartResult
from towr.engine.pc_melee_runner import complete_pc_melee_step


def watch_battle(*, count=2, rounds=1, ambush=False, ally=False, fate=0, reinforcement_toughness=20,
        caller_toughness=20,distance='close',pc_strength=3):
    source = magic_battle('sword',count=count,rounds=rounds,fate=fate,distance=distance,pc_strength=pc_strength)
    original = source.enemies[0]
    actor = original.state.actor_id if not ally else 'watch:ally'
    npc = replace(original.definition.generated_components,
        support=NpcSupportSource('gm:watch',whistleblower=True),toughness=caller_toughness)
    zone = source.facts.zone_id + ':zone:0'
    reinforcement = WhistleblowerReinforcement('new',replace(npc,toughness=reinforcement_toughness),
        zone,True,('pc',))
    call = WhistleblowerCall('call','gm:call',actor,1,(reinforcement,),NpcDefeatDisposition.KNOCKED_OUT)
    battlefield = replace(source.battlefield,whistleblower_calls=(call,),
        ambushing_side=CombatSide.OPPOSITION if ambush else None)
    if ally:
        from towr.domain.minion_defeat_models import MinionDefeatDecision
        allies = (npc.participant(actor,side=CombatSide.PLAYERS_AND_ALLIES),)
        decisions = tuple(decision for enemy in source.enemies for decision in (
            MinionDefeatDecision(actor,enemy.state.actor_id,NpcDefeatDisposition.KILLED,True),
            MinionDefeatDecision(enemy.state.actor_id,actor,NpcDefeatDisposition.KILLED,True)))
        return replace(source,npc_allies=allies,player_side_activation_order=(actor,'pc'),
            enemy_target_priority=(actor,'pc'),npc_defeat_decisions=decisions,battlefield=battlefield)
    return replace(source,enemies=(npc.participant(actor),*source.enemies[1:]),
        battlefield=battlefield,facts=replace(source.facts,no_ambush=not ambush))


def steps(result,kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class WhistleblowerTests(PcPreparedAssertions, TestCase):
    def test_paid_recover_and_one_actual_next_turn_arrival(self):
        source = watch_battle()
        result = run_native(self,source,Constant(10))
        signal, = steps(result,PcWhistleblowerSignalProof)
        proof = pc_melee_proof_event(signal.proof)
        self.assertIs(proof.source_execution.declaration.kind,CombatActionKind.RECOVER)
        self.assertEqual(signal.source.round_state.active_turn.action_slots[-1].execution,proof.source_execution)
        self.assertEqual(signal.source.round_state,signal.state.round_state)
        arrival, = steps(result,PcWhistleblowerArrivalProof)
        body, = pc_melee_proof_event(arrival.proof).arrivals
        self.assertEqual(body.signal,proof)
        self.assertIsNone(arrival.source.round_state.active_turn)
        self.assertEqual(body.first_turn_round,1)
        self.assertIs(body.initial_snapshot.state.side,CombatSide.OPPOSITION)
        self.assertEqual(arrival.state.enemy(body.actor_id),body.initial_snapshot)
        self.assertTrue(any(row.turn.actor_id==body.actor_id for row in result.state.history
            if type(row) is CombatTurnStartResult))
        self.assertTrue(any(row.request.actor_id==body.actor_id for row in result.state.history
            if type(row) is PcAttackProof))
        self.assertFalse(hasattr(result.state.enemy(body.actor_id).state,'fate'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(signal.state,signal.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(arrival.state,arrival.proof)

    def test_final_turn_without_next_round_retains_only_the_signal(self):
        result = run_native(self,watch_battle(count=1),Constant(10))
        self.assertEqual(len(steps(result,PcWhistleblowerSignalProof)),1)
        self.assertFalse(steps(result,PcWhistleblowerArrivalProof))
        self.assertFalse(result.state.reinforcements)

    def test_end_of_round_call_arrives_before_next_round_and_waits_for_its_turn(self):
        result = run_native(self,watch_battle(count=1,rounds=2),Constant(10))
        arrival, = steps(result,PcWhistleblowerArrivalProof)
        body, = pc_melee_proof_event(arrival.proof).arrivals
        self.assertEqual(arrival.source.round_state.round_number,1)
        self.assertEqual(body.first_turn_round,2)
        self.assertNotIn(body.actor_id,{row.entity_id for row in arrival.state.round_state.participants})
        turns = tuple(step for step in steps(result,CombatTurnStartResult)
            if pc_melee_proof_event(step.proof).turn.actor_id==body.actor_id)
        turn, = turns
        self.assertEqual(turn.state.round_state.round_number,2)

    def test_allied_watch_calls_allies_without_a_pc_resource(self):
        result = run_native(self,watch_battle(count=1,ally=True),Constant(10))
        arrival, = steps(result,PcWhistleblowerArrivalProof)
        body, = pc_melee_proof_event(arrival.proof).arrivals
        self.assertIs(body.initial_snapshot.state.side,CombatSide.PLAYERS_AND_ALLIES)
        self.assertEqual(body.first_turn_round,1)
        self.assertTrue(any(row.turn.actor_id==body.actor_id for row in result.state.history
            if type(row) is CombatTurnStartResult))

    def test_arrived_watch_defeat_uses_its_own_declared_outcome(self):
        from towr.domain.pc_melee_result_models import PcProfileWoundProof
        source = watch_battle(count=1,ambush=True,distance='short',pc_strength=8,reinforcement_toughness=1)
        result = run_native(self,source,Constant(1))
        arrival, = steps(result,PcWhistleblowerArrivalProof)
        body, = pc_melee_proof_event(arrival.proof).arrivals
        defeat, = (pc_melee_proof_event(step.proof) for step in steps(result,PcProfileWoundProof)
            if pc_melee_proof_event(step.proof).decision is not None
            and pc_melee_proof_event(step.proof).decision.target_id==body.actor_id)
        self.assertIs(defeat.decision.disposition,NpcDefeatDisposition.KNOCKED_OUT)
        self.assertTrue(result.state.enemy(body.actor_id).state.injury.defeated)
        self.assertFalse(result.state.reinforcements[0].departed)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_actual_signaled_pursuer_makes_retreat_athletics_grim(self):
        from towr.domain.fate_models import FateSessionState, FateTacticalRetreatSpendRequest
        from towr.domain.retreat_models import (GroupRetreatDeclaration, RetreatEscapeAttempt,
            RetreatEscapeMethod, RetreatPursuitResolutionRequest)
        from towr.domain.test_models import Skill, TestProfile, TestQuality, TestRequest
        from towr.rules.fate_resolution import spend_fate_for_tactical_retreat
        source = watch_battle(count=1,ambush=True,fate=1)
        result = run_native(self,source,Constant(10))
        arrival, = steps(result,PcWhistleblowerArrivalProof)
        state = arrival.state
        call = source.battlefield.whistleblower_calls[0]
        retreat = GroupRetreatDeclaration('retreat',source.id,'pc',('pc',),('pc',),state.round_state)
        fate = FateSessionState('session','pc',1,1)
        cover = spend_fate_for_tactical_retreat(FateTacticalRetreatSpendRequest('cover',fate,retreat)).retreat_result
        attempt = RetreatEscapeAttempt('pc',RetreatEscapeMethod.ATHLETICS_TEST,
            TestRequest('escape',TestProfile(3,4)),Skill.ATHLETICS)
        request = RetreatPursuitResolutionRequest('pursuit',cover,(call.actor_id,),(attempt,))
        modified = whistleblower_retreat_pursuit(state,request)
        modifier, = modified.attempts[0].test.quality_modifiers
        self.assertIs(modifier.quality,TestQuality.GRIM)
        self.assertEqual(modifier.rule_id,WHISTLEBLOWER_RETREAT_RULE_ID)
        self.assertEqual(modified,whistleblower_retreat_pursuit(state,modified))
        lore = RetreatEscapeAttempt('pc',RetreatEscapeMethod.LORE_AUTOMATIC_SUCCESS,
            lore_id='city',automatic_success_approval_id='gm:lore')
        lore_request = replace(request,attempts=(lore,))
        self.assertEqual(lore_request,whistleblower_retreat_pursuit(state,lore_request))
