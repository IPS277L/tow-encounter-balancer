"""Actual paid standard Recover changes Conditions without healing mortality."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_death import fixed_wound,potion_recover,protection,released
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_morr_recover_models import MorrStandardRecover
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,WoundConditionEffect,WoundEffectDuration
from towr.domain.magic_models import WizardMagicState
from towr.domain.recover_models import (
    RecoverMode,RecoverStandardChoice,RecoverConditionTarget,RecoverActionExecutionRequest,
)
from towr.domain.turn_models import (
    CombatRoundState,CombatTurnParticipant,CombatSide,CombatTurnStartRequest,
    CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant,
)
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def standard_recover(body,*,actor='hero',target='hero',label='recover',remove_staggered=True,remove_prone=True):
    participants=(CombatTurnParticipant(actor,CombatSide.PLAYERS_AND_ALLIES),)
    if target!=actor:participants+= (CombatTurnParticipant(target,CombatSide.PLAYERS_AND_ALLIES),)
    participants+=(CombatTurnParticipant('foe',CombatSide.OPPOSITION),)
    clock=start_combat_turn(CombatTurnStartRequest(label+':start',CombatRoundState(2,participants),actor)).state
    clock=reserve_combat_action_slot(CombatActionSlotRequest(label+':reserve',clock,actor,
        CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD)).state
    selected=RecoverConditionTarget(target,body.conditions,None if actor==target else True)
    choice=RecoverStandardChoice(WizardMagicState(),
        staggered_target=selected if remove_staggered and body.conditions.has(Condition.STAGGERED) else None,
        prone_target=selected if remove_prone and body.conditions.has(Condition.PRONE) else None)
    request=RecoverActionExecutionRequest(label,clock,actor,body.conditions if actor==target else ConditionState(),
        True,1,RecoverMode.STANDARD,choice)
    return execute_recover_action(request,SequenceRandom(()))


class MorrStandardRecoverTests(TestCase):
    def test_fatal_wound_recover_next_real_wound_and_release_keep_one_mortality_lineage(self):
        initial=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.PRONE,))))
        ledger=protection(initial)
        first=fixed_wound(24,ledger.state)
        protected=append_morr_mortality(ledger,MorrFixedCharacterWound(first))
        paid=standard_recover(protected.state,actor='helper')
        recovered=append_morr_mortality(protected,MorrStandardRecover('hero',protected.state,paid))
        self.assertFalse(recovered.dead)
        self.assertFalse(recovered.state.conditions.has(Condition.PRONE))
        self.assertEqual(recovered.state.wounds,protected.state.wounds)
        self.assertEqual(recovered.pending_causes,protected.pending_causes)
        self.assertEqual(recovered.daily_wounds,protected.daily_wounds)
        second=fixed_wound(3,recovered.state,'second',daily_wounds=recovered.daily_wounds,
            consumed=first.consumed_pending_ids)
        injured=append_morr_mortality(recovered,MorrFixedCharacterWound(second))
        self.assertFalse(injured.dead)
        self.assertEqual(len(injured.state.wounds),2)
        self.assertEqual(len(injured.pending_causes),1)
        ended=append_morr_mortality(injured,released(injured.current_contact))
        self.assertTrue(ended.dead)
        self.assertTrue(ended.state.dead)
        self.assertFalse(ended.state.wounds[0].healed)
        self.assertEqual(ended.daily_wounds,second.daily_wounds)

    def test_mortality_does_not_accept_reused_or_stale_standard_recover(self):
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.PRONE,))))
        ledger=protection(body)
        receipt=MorrStandardRecover('hero',body,standard_recover(body))
        recovered=append_morr_mortality(ledger,receipt)
        with self.assertRaises((TypeError,ValueError)):
            append_morr_mortality(recovered,receipt)
        unselected=CharacterInjuryState()
        noop=MorrStandardRecover('hero',unselected,standard_recover(unselected,label='noop'))
        once=append_morr_mortality(recovered,noop)
        with self.assertRaisesRegex(ValueError,'identity cannot be repeated'):
            append_morr_mortality(once,noop)

    def test_actual_removal_clears_only_matching_until_removed_effect_without_healing(self):
        body=fixed_wound(9).state
        receipt=MorrStandardRecover('hero',body,standard_recover(body))
        removed=tuple(effect for effect in body.active_wound_effects
            if type(effect) is WoundConditionEffect and effect.condition is Condition.PRONE
            and effect.duration is WoundEffectDuration.UNTIL_REMOVED)
        self.assertTrue(removed)
        self.assertFalse(receipt.state.conditions.has(Condition.PRONE))
        self.assertEqual(receipt.state.active_wound_effects,
            tuple(effect for effect in body.active_wound_effects if effect not in removed))
        self.assertTrue(receipt.state.active_wound_effects)  # Actual movement restriction survives.
        self.assertEqual(receipt.state.wounds,body.wounds)
        self.assertFalse(receipt.state.wounds[0].healed)

    def test_effect_for_a_condition_not_removed_by_this_recover_is_retained(self):
        body=fixed_wound(9).state
        body=replace(body,conditions=body.conditions.with_condition(Condition.STAGGERED))
        receipt=MorrStandardRecover('hero',body,standard_recover(body,remove_prone=False))
        self.assertTrue(receipt.state.conditions.has(Condition.PRONE))
        self.assertFalse(receipt.state.conditions.has(Condition.STAGGERED))
        self.assertEqual(receipt.state.active_wound_effects,body.active_wound_effects)

    def test_paid_self_recover_preserves_actual_wounds_effects_and_unrelated_conditions(self):
        body=fixed_wound(10).state
        body=replace(body,conditions=body.conditions.with_condition(Condition.STAGGERED).with_condition(Condition.PRONE))
        paid=standard_recover(body)
        receipt=MorrStandardRecover('hero',body,paid)
        self.assertTrue(paid.slot.executed)
        self.assertEqual(receipt.source_id,paid.request_id)
        self.assertFalse(receipt.state.conditions.has(Condition.STAGGERED))
        self.assertFalse(receipt.state.conditions.has(Condition.PRONE))
        self.assertEqual(receipt.state.wounds,body.wounds)
        self.assertEqual(receipt.state.active_wound_effects,body.active_wound_effects)
        self.assertEqual(receipt.state.dead,body.dead)
        self.assertEqual(receipt.state.conditions.conditions,body.conditions.conditions-{Condition.STAGGERED,Condition.PRONE})
        self.assertEqual(replace(receipt),receipt)

    def test_explicit_allied_recipient_receives_only_its_own_actual_changes(self):
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.PRONE,Condition.DRAINED))))
        paid=standard_recover(body,actor='helper')
        receipt=MorrStandardRecover('hero',body,paid)
        self.assertEqual(receipt.state.conditions.conditions,frozenset((Condition.DRAINED,)))
        with self.assertRaisesRegex(ValueError,'actual chosen recipient'):
            MorrStandardRecover('other',body,paid)

    def test_profile_counters_and_defeat_flags_are_preserved_without_character_conversion(self):
        body=ProfileInjuryState(1,1,conditions=ConditionState(frozenset((Condition.PRONE,Condition.STAGGERED))),defeated=True)
        paid=standard_recover(body,actor='helper')
        receipt=MorrStandardRecover('hero',body,paid)
        self.assertIs(type(receipt.state),ProfileInjuryState)
        self.assertEqual((receipt.state.wounds,receipt.state.wound_limit,receipt.state.defeated),(1,1,True))
        self.assertEqual(receipt.state.conditions,ConditionState())

    def test_real_noop_self_recover_is_an_action_not_a_fictitious_condition_removal(self):
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.CRITICALLY_INJURED,))))
        paid=standard_recover(body)
        receipt=MorrStandardRecover('hero',body,paid)
        self.assertEqual(paid.resolution.condition_changes,())
        self.assertEqual(receipt.state,body)
        self.assertTrue(paid.slot.executed)
        with self.assertRaisesRegex(ValueError,'actual chosen recipient'):
            MorrStandardRecover('unselected',body,paid)

    def test_stale_body_unpaid_result_and_aliased_source_are_not_accepted(self):
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.PRONE,))))
        paid=standard_recover(body)
        with self.assertRaisesRegex(ValueError,'stale injury Conditions'):
            MorrStandardRecover('hero',CharacterInjuryState(),paid)
        for field,value in (('request_id','alias'),):
            malformed=deepcopy(paid);object.__setattr__(malformed,field,value)
            with self.assertRaises((TypeError,ValueError)):MorrStandardRecover('hero',body,malformed)
        unpaid=deepcopy(paid);object.__setattr__(unpaid.slot,'execution',None)
        with self.assertRaises((TypeError,ValueError)):MorrStandardRecover('hero',body,unpaid)

    def test_cached_child_scalar_types_and_condition_sources_are_readmitted(self):
        body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.PRONE,))))
        paid=standard_recover(body)
        malformed=deepcopy(paid);object.__setattr__(malformed.source_request,'slot_index',True)
        with self.assertRaises((TypeError,ValueError)):MorrStandardRecover('hero',body,malformed)
        malformed=deepcopy(paid)
        object.__setattr__(malformed.resolution.condition_changes[0],'removed_conditions',(Condition.DRAINED,))
        with self.assertRaises((TypeError,ValueError)):MorrStandardRecover('hero',body,malformed)

    def test_healing_potion_cannot_be_laundered_as_nonhealing_standard_recover(self):
        body=fixed_wound(22).state
        paid=potion_recover(body,1)
        with self.assertRaisesRegex(ValueError,'Potion healing'):
            MorrStandardRecover('hero',body,paid)
