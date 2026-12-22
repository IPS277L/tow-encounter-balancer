"""Actual paid arrivals and real K1 receipts in honest component owner views.

Only the initial Miracle birth is a complete native frame. Later views expose
the actual body bank, clock and K1 pending work to one projection at a time;
they do not claim a native journal prefix or manufacture native admission.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from towr.domain.brute_wound_models import BruteWoundSource
from tests.unit.test_faith_miracle_reinforcements import authored,components
from tests.unit.test_summon_defeat_consumer import prepare_attack,execute,NoRoll
from towr.domain._pc_wound_projection import project_pc_wound_step
from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileNpcType,ProfileWoundRequest
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_actor_models import pc_actor_npc_snapshot,pc_actor_npc_update
from towr.domain.pc_melee_result_models import PcAttackerStaggerProof,PcProfileWoundProof
from towr.domain.pc_npc_wound_models import pc_creature_profile_wound_state
from towr.domain.pc_summon_defeat_models import (
    pc_summon_profile_defeat_decision,validate_pc_summon_defeat_source,
)
from towr.rules.kernel import profile_wound_request_for_kernel
from towr.rules.injury_resolution import resolve_profile_wound


class WoundOwnerView:
    def __init__(self,before,**changes):
        self.before=before
        self.changes=changes
    def __getattr__(self,name):
        return self.changes[name] if name in self.changes else getattr(self.before,name)
    def enemy(self,actor):
        original=next((row for row in self.enemies if row.state.actor_id==actor),None)
        if original is not None:return original
        arrival=next((row for row in self.reinforcements if row.source.actor_id==actor),None)
        return arrival.snapshot if arrival is not None else pc_actor_npc_snapshot(self,actor)


def injury_view(state,actor,injury):
    return WoundOwnerView(state,**pc_actor_npc_update(state,actor,injury=injury))


def after_attack(state,proof):
    result=proof.execution.resolution
    changed=pc_actor_npc_update(state,proof.request.target_id,injury=result.target_state)
    return WoundOwnerView(state,**changed,round_state=proof.execution.state,
        pending=result.follow_ups,pending_wound=result.pending_character_wound,
        history=(*state.history,proof))


def project(state,proof):
    return project_pc_wound_step(state,proof,lambda **updates:updates,
        pc_actor='pc',member=state.participant('pc'),draw_hand=None)


class ReinforcementWoundOwnerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_miracle_models import build_pc_miracle
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        template=offer.reinforcements[0]
        specs=(*offer.reinforcements,
            replace(template,id='generic-brute',npc=authored()),
            replace(template,id='champion',npc=components(champion=True)),
            replace(template,id='banded-brute',npc=replace(authored(),definition=replace(authored().definition,
                brute_wounds=BruteWoundSource('gm:band',drained_from_wounds=1)))))
        offer=replace(offer,reinforcements=specs)
        def birth(outcome):
            selected=replace(context,miracle_offers=(offer,),summon_defeat_disposition=outcome)
            declared=replace(source,battlefield=replace(source.battlefield,faith_context=selected))
            before=prepare_pc_melee_state(declared)
            return PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        cls.birth=birth(NpcDefeatDisposition.KILLED)
        cls.unknown_birth=birth(None)
        cls.foe=source.enemy_activation_order[0]

    def test_white_wolf_ack_uses_actual_source_and_adds_only_its_first_wound_band(self):
        row=self.birth.reinforcements[0]
        proof=execute(prepare_attack(self.birth,self.foe,row.source.actor_id))
        state=after_attack(self.birth,proof)
        result=proof.execution.resolution.profile_wound
        self.assertEqual(result.state.wounds,1)
        self.assertFalse(result.state.conditions.has(Condition.DRAINED))
        updates=project(state,PcProfileWoundProof(result.state_change,None))
        self.assertEqual(updates['pending'],())
        self.assertEqual(updates['reinforcements'][0].snapshot.state.injury.wounds,1)
        self.assertTrue(updates['reinforcements'][0].snapshot.state.injury.conditions.has(Condition.DRAINED))
        self.assertEqual(updates['reinforcements'][1:],state.reinforcements[1:])
        self.assertEqual(updates['round_state'].participants,state.round_state.participants)
        closed=WoundOwnerView(state,**updates)
        with self.assertRaises(ValueError):project(closed,PcProfileWoundProof(result.state_change,None))

    def test_authored_brute_does_not_inherit_white_wolf_drained(self):
        row=self.birth.reinforcements[2]
        proof=execute(prepare_attack(self.birth,self.foe,row.source.actor_id))
        state=after_attack(self.birth,proof)
        result=proof.execution.resolution.profile_wound
        self.assertEqual(result.state.wounds,1)
        updates=project(state,PcProfileWoundProof(result.state_change,None))
        self.assertEqual(updates['reinforcements'][2].snapshot.state.injury,result.state)
        self.assertFalse(updates['reinforcements'][2].snapshot.state.injury.conditions.has(Condition.DRAINED))

    def test_actual_arrival_uses_its_confirmed_brute_band(self):
        row=self.birth.reinforcements[4]
        proof=execute(prepare_attack(self.birth,self.foe,row.source.actor_id))
        state=after_attack(self.birth,proof)
        result=proof.execution.resolution.profile_wound
        updates=project(state,PcProfileWoundProof(result.state_change,None))
        self.assertEqual(updates['reinforcements'][4].snapshot.state.injury.wounds,1)
        self.assertTrue(updates['reinforcements'][4].snapshot.state.injury.conditions.has(Condition.DRAINED))

    def test_wolf_helper_preserves_current_independent_condition_and_rejects_foreign_source(self):
        row=self.birth.reinforcements[0]
        proof=execute(prepare_attack(self.birth,self.foe,row.source.actor_id))
        result=proof.execution.resolution.profile_wound
        request=profile_wound_request_for_kernel(proof.request.kernel_request,proof.execution.resolution)
        current=replace(result.state,conditions=result.state.conditions.with_condition(Condition.BLINDED))
        injury=pc_creature_profile_wound_state(row.source,current,request,result)
        self.assertTrue(injury.conditions.has(Condition.BLINDED))
        self.assertTrue(injury.conditions.has(Condition.DRAINED))
        with self.assertRaises(ValueError):pc_creature_profile_wound_state(row.source,
            replace(current,wounds=0),request,result)
        with self.assertRaises(ValueError):pc_creature_profile_wound_state(row.source,current,
            replace(request,target_id=self.birth.reinforcements[2].source.actor_id),result)

    def test_negated_actual_wolf_wound_adds_no_band_or_profile_ack(self):
        row=self.birth.reinforcements[0]
        proof=execute(prepare_attack(self.birth,self.foe,row.source.actor_id,negation=True),negate=True)
        result=proof.execution.resolution.profile_wound
        self.assertEqual(result.wounds_inflicted,0)
        request=profile_wound_request_for_kernel(proof.request.kernel_request,proof.execution.resolution)
        self.assertIs(pc_creature_profile_wound_state(row.source,result.state,request,result),result.state)
        self.assertIsNone(pc_summon_profile_defeat_decision(self.birth,proof))
        with self.assertRaises(ValueError):project(after_attack(self.birth,proof),PcProfileWoundProof(result.state_change,None))

    def test_defeated_arrival_ack_retains_actual_pair_and_scene_disposition(self):
        row=self.birth.reinforcements[1]
        proof=execute(prepare_attack(self.birth,self.foe,row.source.actor_id))
        result=proof.execution.resolution.profile_wound
        self.assertTrue(result.state.defeated)
        decision=pc_summon_profile_defeat_decision(self.birth,proof)
        self.assertEqual((decision.attacker_id,decision.target_id),(self.foe,row.source.actor_id))
        self.assertIs(decision.disposition,NpcDefeatDisposition.KILLED)
        state=after_attack(self.birth,proof)
        updates=project(state,PcProfileWoundProof(result.state_change,decision))
        self.assertTrue(updates['reinforcements'][1].snapshot.state.injury.defeated)
        self.assertIn(row.source.actor_id,updates['round_state'].excluded_turn_entity_ids)
        with self.assertRaises(ValueError):project(state,PcProfileWoundProof(result.state_change,
            replace(decision,disposition=NpcDefeatDisposition.KNOCKED_OUT)))

    def test_arrival_miss_stagger_updates_actual_attacker_bank_once(self):
        row=self.birth.reinforcements[0]
        request,protection,intent=prepare_attack(self.birth,row.source.actor_id,self.foe)
        proof=execute((request,protection,intent),rng=SequenceRandom((10,)*12))
        state=after_attack(self.birth,proof)
        self.assertIsNone(proof.execution.resolution.profile_wound)
        source=state.pending[0]
        updates=project(state,PcAttackerStaggerProof(source))
        self.assertTrue(updates['reinforcements'][0].snapshot.state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(updates['reinforcements'][1:],state.reinforcements[1:])
        with self.assertRaises(ValueError):project(WoundOwnerView(state,**updates),PcAttackerStaggerProof(source))

    def test_arrival_attack_pending_owner_requires_the_exact_remaining_kernel_queue(self):
        from towr.domain.pc_companion_attack_models import companion_attack_pending_owner
        row=self.birth.reinforcements[0]
        for actor,target in ((row.source.actor_id,self.foe),(self.foe,row.source.actor_id)):
            with self.subTest(actor=actor):
                proof=execute(prepare_attack(self.birth,actor,target))
                state=WoundOwnerView(after_attack(self.birth,proof),pending_actor_id=target)
                self.assertEqual(companion_attack_pending_owner(state),target)
                self.assertIsNone(companion_attack_pending_owner(
                    WoundOwnerView(state,pending_actor_id='pc')))
                self.assertIsNone(companion_attack_pending_owner(
                    WoundOwnerView(state,pending=(*state.pending,*state.pending))))

    def test_missing_arrival_defeat_outcome_rejected_before_attack_dice(self):
        state=self.unknown_birth
        row=state.reinforcements[1]
        prepared=prepare_attack(state,self.foe,row.source.actor_id)
        rng=NoRoll()
        with self.assertRaisesRegex(ValueError,'before RNG'):
            validate_pc_summon_defeat_source(state,self.foe,prepared[0].kernel_request)
            execute(prepared,rng=rng)
        self.assertFalse(rng.called)

    def test_arrival_attacker_uses_actual_id_and_scene_fact_for_original_target(self):
        row=self.birth.reinforcements[0]
        prepared=prepare_attack(self.birth,row.source.actor_id,self.foe)
        validate_pc_summon_defeat_source(self.birth,row.source.actor_id,prepared[0].kernel_request)
        proof=execute(prepared)
        decision=pc_summon_profile_defeat_decision(self.birth,proof)
        self.assertEqual((decision.attacker_id,decision.target_id),(row.source.actor_id,self.foe))
        self.assertNotEqual(decision.attacker_id,row.source.summoner_id)
        self.assertIs(decision.disposition,NpcDefeatDisposition.KILLED)

    def test_second_wolf_wound_keeps_real_defeat_without_another_band(self):
        row=self.birth.reinforcements[0]
        first=resolve_profile_wound(ProfileWoundRequest('component:prior-wound',ProfileNpcType.BRUTE,
            row.snapshot.state.injury,target_id=row.source.actor_id))
        initial=injury_view(self.birth,row.source.actor_id,first.state)
        proof=execute(prepare_attack(initial,self.foe,row.source.actor_id))
        result=proof.execution.resolution.profile_wound
        self.assertEqual((result.state_change.previous_wounds,result.state_change.current_wounds),(1,2))
        decision=pc_summon_profile_defeat_decision(initial,proof)
        state=after_attack(initial,proof)
        updates=project(state,PcProfileWoundProof(result.state_change,decision))
        self.assertEqual(updates['reinforcements'][0].snapshot.state.injury,result.state)
        self.assertFalse(result.state.conditions.has(Condition.DRAINED))

    def test_repeated_stagger_uses_same_actual_first_wolf_wound_ack(self):
        row=self.birth.reinforcements[0]
        initial=injury_view(self.birth,row.source.actor_id,replace(row.snapshot.state.injury,
            conditions=row.snapshot.state.injury.conditions.with_condition(Condition.STAGGERED)))
        prepared=prepare_attack(initial,self.foe,row.source.actor_id)
        from tests.unit.test_k1_stagger_resolution import FixedStaggerDecision
        from towr.domain.condition_models import StaggerChoice
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.rules.attack_action_execution import execute_attack_action
        request,protection,intent=prepared
        execution=execute_attack_action(request,SequenceRandom((1,10,10)),
            decisions=FixedStaggerDecision(StaggerChoice.SUFFER_WOUND))
        proof=PcAttackProof(request,protection,execution,None,weapon_intent=intent)
        result=proof.execution.resolution
        self.assertIsNotNone(result.stagger)
        self.assertEqual(result.profile_wound.state.wounds,1)
        state=after_attack(initial,proof)
        updates=project(state,PcProfileWoundProof(result.profile_wound.state_change,None))
        body=updates['reinforcements'][0].snapshot.state.injury
        self.assertTrue(body.conditions.has(Condition.DRAINED))
        self.assertFalse(body.conditions.has(Condition.STAGGERED))

    def test_arrived_champion_keeps_actual_character_queue_daily_registration_and_no_fate(self):
        from towr.domain.pc_npc_champion_models import (
            npc_champion_pending_owner,npc_champion_wound_completion,project_npc_champion_step_updates,
        )
        from towr.domain.pc_melee_result_models import PcWoundCompletionProof
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        row=self.birth.reinforcements[3]
        proof=execute(prepare_attack(self.birth,self.foe,row.source.actor_id),rng=SequenceRandom((1,)*12))
        result=proof.execution.resolution
        self.assertIsNone(result.profile_wound)
        self.assertIsNotNone(result.pending_character_wound)
        state=WoundOwnerView(after_attack(self.birth,proof),pending_actor_id=row.source.actor_id)
        self.assertEqual(npc_champion_pending_owner(state),row.source.actor_id)
        completion=complete_character_wound_lifecycle(npc_champion_wound_completion(state))
        receipt=PcWoundCompletionProof(completion,None)
        updates=project_npc_champion_step_updates(state,receipt)
        self.assertEqual(updates['reinforcements'][3].snapshot.state.injury,completion.state)
        self.assertEqual(updates['npc_champions'][0].daily_wounds,completion.daily_wounds)
        self.assertIsNotNone(completion.daily_registration)
        self.assertIsNone(completion.fate_burn)
        self.assertIsNone(completion.near_miss_application)
        self.assertNotIn('party',updates)
        self.assertEqual(updates['reinforcements'][:3],state.reinforcements[:3])
