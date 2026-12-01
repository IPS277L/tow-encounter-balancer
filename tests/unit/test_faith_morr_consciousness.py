"""Explicit GM incapacity is an independent cause, never a fabricated Wound."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.faith_terminal_facts import terminal_facts
from tests.unit.test_faith_morr_death import protection,fixed_wound
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_morr_consciousness_models import MorrConsciousnessChange
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof


def change(before,previous,conscious,*,label='gm:change',terminal=(),independent=frozenset(),index=1):
    proof=PcFaithGmConsciousnessProof(FaithConsciousnessFact(label,previous.actor_id,conscious),'gm:scene',index)
    return MorrConsciousnessChange(proof,previous,before,terminal,independent)


class MorrConsciousnessTests(TestCase):
    def test_false_and_true_change_only_actual_gm_incapacity_without_wound_healing_or_death(self):
        ledger=protection();initial=FaithConsciousnessFact('gm:awake','hero',True)
        lost=change(ledger.state,initial,False)
        asleep=append_morr_mortality(ledger,lost)
        self.assertTrue(asleep.state.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(asleep.state.wounds,ledger.state.wounds)
        self.assertEqual(asleep.state.active_wound_effects,ledger.state.active_wound_effects)
        self.assertEqual(asleep.pending_causes,ledger.pending_causes)
        self.assertEqual(asleep.current_contacts,ledger.current_contacts)
        self.assertEqual(asleep.consciousness_fact,lost.fact)
        self.assertFalse(asleep.dead)
        awakened=append_morr_mortality(asleep,change(asleep.state,lost.fact,True,label='gm:wake',index=2))
        self.assertEqual(awakened.state,ledger.state)
        self.assertEqual(awakened.state.wounds,())

    def test_repeat_false_does_not_reclassify_its_own_condition_as_an_independent_source(self):
        ledger=protection();fact=FaithConsciousnessFact('gm:awake','hero',True)
        first=change(ledger.state,fact,False)
        ledger=append_morr_mortality(ledger,first)
        second=change(ledger.state,first.fact,False,label='gm:still-out',index=2,
            independent=ledger.consciousness_independent_conditions)
        ledger=append_morr_mortality(ledger,second)
        self.assertEqual(ledger.consciousness_independent_conditions,frozenset())
        ledger=append_morr_mortality(ledger,change(ledger.state,second.fact,True,label='gm:awake-again',index=3))
        self.assertFalse(ledger.state.conditions.has(Condition.DEFENCELESS))

    def test_initial_independent_defenceless_survives_the_full_consciousness_cycle(self):
        state=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.DEFENCELESS,))))
        ledger=protection(state);fact=FaithConsciousnessFact('gm:awake','hero',True)
        with self.assertRaises(ValueError):change(state,fact,False)
        first=change(state,fact,False,independent=frozenset((Condition.DEFENCELESS,)))
        ledger=append_morr_mortality(ledger,first)
        second=change(ledger.state,first.fact,False,label='gm:still-out',index=2,
            independent=ledger.consciousness_independent_conditions)
        ledger=append_morr_mortality(ledger,second)
        awake=change(ledger.state,second.fact,True,label='gm:wake',index=3,
            independent=ledger.consciousness_independent_conditions)
        ledger=append_morr_mortality(ledger,awake)
        self.assertEqual(ledger.state,state)

    def test_true_cannot_remove_an_actual_wound_defenceless_source_even_if_independent_input_is_empty(self):
        ledger=protection()
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(fixed_wound(20,ledger.state)))
        initial=FaithConsciousnessFact('gm:awake','hero',True)
        first=change(ledger.state,initial,False)
        ledger=append_morr_mortality(ledger,first)
        before=ledger.state
        ledger=append_morr_mortality(ledger,change(before,first.fact,True,label='gm:wake',index=2))
        self.assertEqual(ledger.state,before)
        self.assertTrue(ledger.state.conditions.has(Condition.DEFENCELESS))

    def test_true_cannot_override_actual_terminal_unconsciousness_or_erase_mortal_causes(self):
        fact=replace(terminal_facts('hero')[0],conscious=False,voluntary_actions_allowed=False)
        ledger=protection(terminal_wound_facts=(fact,))
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(fixed_wound(24,ledger.state)))
        initial=FaithConsciousnessFact('gm:out','hero',False)
        receipt=change(ledger.state,initial,True,terminal=ledger.terminal_wounds)
        after=append_morr_mortality(ledger,receipt)
        self.assertEqual(after.state,ledger.state)
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertTrue(after.state.conditions.has(Condition.DEFENCELESS))
        with self.assertRaises(ValueError):
            append_morr_mortality(ledger,change(ledger.state,initial,True))

    def test_profile_body_preserves_actual_wound_counts_and_defeat_while_applying_incapacity(self):
        state=ProfileInjuryState(0,1)
        ledger=protection(state);fact=FaithConsciousnessFact('gm:awake','hero',True)
        first=change(state,fact,False)
        ledger=append_morr_mortality(ledger,first)
        self.assertTrue(ledger.state.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(replace(ledger.state,conditions=state.conditions),state)
        ledger=append_morr_mortality(ledger,change(ledger.state,first.fact,True,label='gm:wake',index=2))
        self.assertEqual(ledger.state,state)

    def test_full_body_prefix_fact_types_and_once_only_source_are_required(self):
        ledger=protection();initial=FaithConsciousnessFact('gm:awake','hero',True)
        first=change(ledger.state,initial,False)
        after=append_morr_mortality(ledger,first)
        with self.assertRaises(ValueError):append_morr_mortality(after,first)
        with self.assertRaises(ValueError):
            append_morr_mortality(after,change(after.state,initial,True,label='gm:wake',index=2))
        with self.assertRaises(ValueError):
            append_morr_mortality(ledger,change(ledger.state,replace(initial,actor_id='foreign'),False))
        with self.assertRaises(ValueError):
            replace(first,previous_fact=replace(initial,id=first.proof.id))
        with self.assertRaises(TypeError):replace(first,independent_conditions=frozenset((Condition.PRONE,)))
        forged=deepcopy(first);object.__setattr__(forged.proof.fact,'conscious',0)
        with self.assertRaises(TypeError):replace(forged)
        with self.assertRaises(ValueError):
            replace(first,previous_state=replace(ledger.state,dead=True))
