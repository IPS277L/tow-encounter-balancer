"""Prepared source rules; full native forced-Hazard receipt coverage is separate."""
from dataclasses import replace
from copy import copy
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_falling import view
from tests.unit.test_faith_morr_shared_protection import body_ledger
from towr.domain.faith_morr_hazard_models import MorrHazardProfileWound,HazardNpcDefeatSource
from towr.domain.faith_portal_forced_models import PortalForcedHazardFact, PortalForcedHazardKind
from towr.domain.injury_models import ProfileInjuryState, ProfileNpcType, ProfileWoundRequest, WoundNegationOption
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.condition_models import Condition
from towr.domain.pc_falling_models import (
    PcFallingProof, expected_pc_falling_request, falling_hazard_request, falling_profile_disposition,
    forced_hazard_profile_disposition, validate_falling_companion_mortality,validate_concrete_hazard_mortality,
)
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.test_resolution import resolve_test


def concrete_hazard(disposition=NpcDefeatDisposition.KILLED):
    return PortalForcedHazardFact('actual:landing-hazard', 'gm:landing-hazard',
        PortalForcedHazardKind.ENVIRONMENTAL, 2, True, (), profile_defeat_disposition=disposition)


class MorrHazardMortalitySourceTests(TestCase):
    def test_actual_knockout_source_is_separate_from_defeat_and_death(self):
        from towr.domain.pc_morr_observation_models import pc_npc_knockout_source
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        prepared=view(npc=True)
        request=expected_pc_falling_request(prepared)
        test=resolve_test(request.avoidance_test,SequenceRandom((10,10)))
        result=resolve_hazard(falling_hazard_request(request,test),SequenceRandom(()))
        proof=PcFallingProof(request,test,result,npc_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        self.assertEqual(pc_npc_knockout_source((proof,),request.actor_id),
            (0,request.id+':defeat'))
        self.assertIsNone(_confirmed_death_source((proof,),request.actor_id))
        unknown=replace(proof,npc_disposition=None)
        self.assertIsNone(pc_npc_knockout_source((unknown,),request.actor_id))
        killed=replace(proof,npc_disposition=NpcDefeatDisposition.KILLED)
        self.assertIsNone(pc_npc_knockout_source((killed,),request.actor_id))
        self.assertEqual(_confirmed_death_source((killed,),request.actor_id),request.id+':defeat')

    def test_initial_defeat_source_rejects_an_old_ko_in_a_malformed_later_killed_frame(self):
        # Negative cache-forgery input, deliberately not a valid native journal.
        prepared=view(npc=True)
        request=expected_pc_falling_request(prepared)
        test=resolve_test(request.avoidance_test,SequenceRandom((10,10)))
        result=resolve_hazard(falling_hazard_request(request,test),SequenceRandom(()))
        ko=PcFallingProof(request,test,result,npc_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        killed=replace(ko,npc_disposition=NpcDefeatDisposition.KILLED)
        frame=copy(initial_pc_melee_state(prepared.source))
        object.__setattr__(frame,'history',(ko,killed))
        object.__setattr__(frame,'enemies',tuple(replace(row,state=replace(row.state,injury=result.profile_wound.state))
            if row.state.actor_id==request.actor_id else row for row in frame.enemies))
        with self.assertRaisesRegex(ValueError,'cannot resurrect'):
            HazardNpcDefeatSource(frame,0,request.actor_id)

    def test_concrete_environmental_defeat_does_not_borrow_an_attack_pair(self):
        state=view(npc=True)
        with self.assertRaisesRegex(ValueError,'own GM profile outcome'):
            validate_concrete_hazard_mortality(state,'minion1',concrete_hazard(None),2)
        validate_concrete_hazard_mortality(state,'minion1',concrete_hazard(),2)
        validate_concrete_hazard_mortality(state,'minion1',concrete_hazard(None),0)

    def test_stagger_price_preflight_counts_one_possible_wound_and_requires_actual_repeat(self):
        state=view()
        body=state.companions[0]
        injury=replace(body.snapshot.state.injury,
            conditions=body.snapshot.state.injury.conditions.with_condition(Condition.STAGGERED))
        def place(value):
            state.companions=(replace(body,snapshot=replace(body.snapshot,state=replace(body.snapshot.state,injury=value))),
                *state.companions[1:])
            state.morr_protections=(body_ledger(body=value,target=body.snapshot.state.actor_id),)
        place(injury)
        actor=body.snapshot.state.actor_id
        fact=replace(concrete_hazard(None),rating=5,failure_causes_wound=False,
            failure_conditions=(Condition.STAGGERED,))
        validate_falling_companion_mortality(state,actor,1,True,hazard=fact,stagger_price=True)
        validate_concrete_hazard_mortality(state,actor,fact,5)
        place(replace(injury,wounds=injury.wound_limit-1))
        with self.assertRaisesRegex(ValueError,'actual GM mortality source'):
            validate_falling_companion_mortality(state,actor,1,True,hazard=fact,stagger_price=True)
        with self.assertRaisesRegex(ValueError,'own GM profile outcome'):
            validate_concrete_hazard_mortality(state,actor,fact,5)
        validate_falling_companion_mortality(state,actor,1,True,
            hazard=replace(fact,profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT),stagger_price=True)
        place(replace(injury,wounds=injury.wound_limit-1,conditions=injury.conditions.without_condition(Condition.STAGGERED)))
        validate_falling_companion_mortality(state,actor,1,True,hazard=fact,stagger_price=True)
        validate_concrete_hazard_mortality(state,actor,fact,5)

    def test_real_profile_defeat_uses_the_concrete_gm_outcome_without_an_attacker(self):
        request = ProfileWoundRequest('actual:hazard-wound', ProfileNpcType.BRUTE,
            ProfileInjuryState(1, 2), target_id='actual:retained-animal')
        wound = resolve_profile_wound(request)
        self.assertEqual(wound.wounds_inflicted, 1)
        self.assertTrue(wound.state.defeated)
        for disposition in (NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
            fact = concrete_hazard(disposition)
            self.assertIs(forced_hazard_profile_disposition(fact, wound), disposition)
        self.assertIsNone(forced_hazard_profile_disposition(concrete_hazard(None), wound))

    def test_negated_wound_and_undefeated_body_cannot_create_a_new_death(self):
        option = WoundNegationOption('RULE-TEST:actual-profile-ward')

        class Decisions:
            def choose_profile_wound_negation(self, **kwargs):
                return option.rule_id

        request = ProfileWoundRequest('actual:negated-hazard', ProfileNpcType.BRUTE,
            ProfileInjuryState(1, 2), negation_options=(option,))
        negated = resolve_profile_wound(request, decisions=Decisions())
        self.assertEqual(negated.wounds_inflicted, 0)
        self.assertIsNone(forced_hazard_profile_disposition(concrete_hazard(), negated))
        accepted = resolve_profile_wound(replace(request, state=ProfileInjuryState(0, 3), negation_options=()))
        self.assertEqual(accepted.wounds_inflicted, 1)
        self.assertFalse(accepted.state.defeated)
        self.assertIsNone(forced_hazard_profile_disposition(concrete_hazard(), accepted))

    def test_protected_companion_preflight_requires_its_real_concrete_outcome(self):
        state = view()
        animal = state.companions[0].snapshot.state
        state.morr_protections = (body_ledger(body=animal.injury, target=animal.actor_id),)
        with self.assertRaisesRegex(ValueError, 'actual GM mortality source'):
            validate_falling_companion_mortality(state, animal.actor_id, 2, True)
        with self.assertRaisesRegex(ValueError, 'actual GM mortality source'):
            validate_falling_companion_mortality(state, animal.actor_id, 2, True, hazard=concrete_hazard(None))
        for disposition in (NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
            validate_falling_companion_mortality(state, animal.actor_id, 2, True,
                hazard=concrete_hazard(disposition))
        self.assertEqual(animal.injury.wounds, 0)
        self.assertFalse(state.morr_protections[0].dead)
        self.assertEqual(state.morr_protections[0].pending_causes, ())

    def test_preflight_cannot_substitute_a_boolean_or_unrelated_wound_consequence(self):
        state = view()
        actor = state.companions[0].snapshot.state.actor_id
        with self.assertRaises(TypeError):
            validate_falling_companion_mortality(state, actor, 2, True, hazard=True)
        with self.assertRaises(ValueError):
            validate_falling_companion_mortality(state, actor, 2, False, hazard=concrete_hazard())
        with self.assertRaises(TypeError):
            forced_hazard_profile_disposition(True, True)

    def test_ordinary_falling_keeps_its_existing_real_gm_pair_source(self):
        state = view(npc=True)
        request = expected_pc_falling_request(state)
        test = resolve_test(request.avoidance_test, SequenceRandom([10, 10]))
        result = resolve_hazard(falling_hazard_request(request, test), SequenceRandom([]))
        self.assertIs(falling_profile_disposition(state, request.actor_id, result, request=request),
            NpcDefeatDisposition.KNOCKED_OUT)
        self.assertIs(falling_profile_disposition(state, request.actor_id, result), NpcDefeatDisposition.KNOCKED_OUT)
        with self.assertRaises(ValueError):
            falling_profile_disposition(state, 'another-animal', result, request=request)

    def test_receipt_rejects_a_prepared_view_or_an_ordinary_nonconcrete_hazard(self):
        state = view(npc=True)
        request = expected_pc_falling_request(state)
        test = resolve_test(request.avoidance_test, SequenceRandom([10, 10]))
        result = resolve_hazard(falling_hazard_request(request, test), SequenceRandom([]))
        proof = PcFallingProof(request, test, result, npc_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        with self.assertRaises(TypeError):
            MorrHazardProfileWound(state, proof)
        with self.assertRaisesRegex(ValueError, 'concrete GM defeat source'):
            MorrHazardProfileWound(initial_pc_melee_state(state.source), proof)
