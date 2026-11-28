"""Prepared C27 clock boundaries, not complete battle or casualty journals.

Casts use actual admitted Wizard sources and canonical Casting/Test/Commit
execution. Later completed prefixes, exclusions and clinical Conditions are
explicit input boundaries; their causes are deliberately not invented here.
"""
from dataclasses import dataclass,replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_hammerhand_lifetime_native import hammerhand_scene
from tests.integration.test_hammerhand_npc_native import npc_hammerhand_scene
from tests.support.talent_sources import free_talent
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_countercasting_models import (
    complete_pc_casting_test,project_pc_casting_window,build_pc_casting_commit,
)
from towr.domain.pc_magic_models import build_pc_casting_request,guarded_casting_test
from towr.domain.pc_melee_result_models import (
    initial_pc_melee_state,PcMeleeStep,PcFateDecline,PcIncapacitatedTurnEndProof,pc_melee_action_id,
)
from towr.domain.pc_ongoing_lifetime_models import (
    PcSpellRoundAdvanceProof,pc_cast_spell_lifetimes,active_hammerhand_effect,
)
from towr.domain.turn_models import (
    CombatRoundState,CombatTurnStartRequest,CombatTurnEndResult,CombatRoundAdvanceRequest,
    CombatActionDeclaration,CombatActionKind,CombatActionSlotRequest,ActionSlotGrant,ImproviseKind,
)
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import (
    start_combat_turn,reserve_combat_action_slot,advance_combat_round,
)


@dataclass(frozen=True)
class ClockView:
    """Only source membership and retained clock evidence, no staged actor body."""
    source: object
    history: tuple
    companions: tuple=()


def two_opponents(*,caster_last=False):
    source=npc_hammerhand_scene(allied=False)
    other=hammerhand_scene().enemies[0].definition.generated_components.participant('minion2')
    mage=source.enemies[0]
    opponents=(other,mage) if caster_last else (mage,other)
    member=replace(source.party[0],target_priority=tuple(enemy.state.actor_id for enemy in opponents),
        defeat_decisions=tuple(MinionDefeatDecision('pc1',enemy.state.actor_id,
            NpcDefeatDisposition.KNOCKED_OUT,True) for enemy in opponents))
    return replace(source,party=(member,),enemies=opponents,
        enemy_activation_order=tuple(enemy.state.actor_id for enemy in opponents))


def cast_boundary(source,actor):
    """Stage earlier turns, then execute one actual local Casting continuation."""
    state=initial_pc_melee_state(source)
    order=(*source.player_activation_order,*source.enemy_activation_order)
    clock=replace(state.round_state,completed_turn_entity_ids=order[:order.index(actor)])
    started=start_combat_turn(CombatTurnStartRequest('prepared:cast:start',clock,actor))
    declaration=CombatActionDeclaration(CombatActionKind.IMPROVISE,
        improvise_kind=ImproviseKind.SPELL,improvise_approach_id='battle_magic')
    slot=reserve_combat_action_slot(CombatActionSlotRequest('prepared:cast:slot',started.state,
        actor,declaration,ActionSlotGrant.STANDARD))
    state=replace(state,round_state=slot.state)
    request=build_pc_casting_request(state)
    test=resolve_test(guarded_casting_test(request.casting_request),SequenceRandom((1,10,10,10,10)))
    decline=(PcFateDecline(actor,request.casting_request.test.id,'test',source.participant(actor).fate_policy)
        if actor in source.pc_activation_order else None)
    rolled=complete_pc_casting_test(state,test,decline,None)
    window=project_pc_casting_window(state,rolled)
    commit=build_pc_casting_commit(window)
    after=PcMeleeStep(window,commit).state
    if commit.casting.ongoing_origin is None:
        raise AssertionError('the actual prepared Casting must release Hammerhand')
    return window,commit,after


def view(state,*events,cast=None,companions=None):
    history=state.history if cast is None else (cast,)
    return ClockView(state.source,(*history,*events),state.companions if companions is None else companions)


def actionless_pc_end(state,participants=None):
    """A genuine native own End at an explicitly prepared Defenceless boundary."""
    actor='pc1'
    member=state.participant(actor)
    member=replace(member,injury=replace(member.injury,
        conditions=member.injury.conditions.with_condition(Condition.DEFENCELESS)))
    # Stage only the completed prior-round snapshot, then admit the real
    # source-retaining advance so combat and battlefield journals agree.
    closed=replace(state.round_state,active_turn=None,excluded_turn_entity_ids=(),
        completed_turn_entity_ids=tuple(row.entity_id for row in state.round_state.participants))
    state=replace(state,round_state=closed,
        party=tuple(member if row.actor_id==actor else row for row in state.party))
    from towr.domain.pc_melee_result_models import pc_melee_round_participants
    request=CombatRoundAdvanceRequest(f'{state.source.id}:r1:advance',closed,
        participants or pc_melee_round_participants(state))
    state=PcMeleeStep(state,PcSpellRoundAdvanceProof(request,advance_combat_round(request))).state
    clock=state.round_state
    start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',clock,actor))
    state=PcMeleeStep(state,start).state
    combat=state.round_state
    clock=replace(combat,active_turn=None,completed_turn_entity_ids=(*combat.completed_turn_entity_ids,actor))
    result=CombatTurnEndResult(pc_melee_action_id(state,actor)+':end',clock,combat.active_turn,
        clock.next_side,clock.round_complete,
        ('RULE-COMBAT-001:rounds-sides-turns','RULE-HEALTH-008:defenceless-turn'))
    proof=PcIncapacitatedTurnEndProof(result,None)
    return PcMeleeStep(state,proof).state,proof


class NativeSpellClockBoundaryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.middle=cast_boundary(two_opponents(),'minion1')
        cls.final=cast_boundary(two_opponents(caster_last=True),'minion1')
        cls.pc=cast_boundary(hammerhand_scene(),'pc1')

    def test_mid_round_exclusion_is_bridged_by_the_actual_next_turn_start(self):
        _,_,state=self.middle
        clock=CombatRoundState(2,state.round_state.participants,
            completed_turn_entity_ids=('pc1',),excluded_turn_entity_ids=('minion1',))
        start=start_combat_turn(CombatTurnStartRequest('prepared:r2:minion2:start',clock,'minion2'))
        self.assertEqual(pc_cast_spell_lifetimes(view(state))[0].future_turn_ends,0)
        lifetime,=pc_cast_spell_lifetimes(view(state,start))
        self.assertEqual(lifetime.future_turn_ends,1)
        self.assertTrue(lifetime.boundaries[0].retained_slot)
        self.assertIs(lifetime.boundaries[0].proof,start)
        self.assertIsNone(lifetime.boundaries[0].clock.active_turn)
        self.assertEqual(lifetime.boundaries[0].clock.completed_turn_entity_ids,('pc1',))
        self.assertEqual(lifetime.active_effects,())

    def final_round_boundary(self):
        _,_,state=self.final
        closing=CombatRoundState(2,state.round_state.participants,
            completed_turn_entity_ids=('pc1','minion2'),excluded_turn_entity_ids=('minion1',))
        next_participants=tuple(row for row in closing.participants if row.entity_id!='minion1')
        request=CombatRoundAdvanceRequest(state.source.id+':r2:advance',closing,next_participants)
        return state,PcSpellRoundAdvanceProof(request,advance_combat_round(request))

    def test_full_round_advance_preserves_the_excluded_final_slot_in_its_closing_clock(self):
        state,boundary=self.final_round_boundary()
        lifetime,=pc_cast_spell_lifetimes(view(state,boundary))
        self.assertEqual(lifetime.future_turn_ends,1)
        self.assertIs(lifetime.boundaries[0].proof,boundary)
        self.assertIs(lifetime.boundaries[0].clock,boundary.request.state)
        self.assertEqual(lifetime.boundaries[0].clock.round_number,2)
        self.assertEqual(boundary.result.state.round_number,3)
        self.assertTrue(lifetime.boundaries[0].retained_slot)
        self.assertEqual(lifetime.active_effects,())

    def test_round_advance_requires_the_full_real_source_and_canonical_result(self):
        state,boundary=self.final_round_boundary()
        with self.assertRaises(TypeError):PcSpellRoundAdvanceProof(None,boundary.result)
        with self.assertRaises(ValueError):
            replace(boundary,result=replace(boundary.result,state=replace(boundary.result.state,round_number=4)))
        prepared=replace(state,round_state=boundary.request.state)
        with self.assertRaisesRegex(ValueError,'full native round-advance source'):
            PcMeleeStep(prepared,boundary.result)
        forged_request=replace(boundary.request,id='foreign:advance')
        forged=PcSpellRoundAdvanceProof(forged_request,advance_combat_round(forged_request))
        with self.assertRaisesRegex(ValueError,'closing clock|participant source'):
            PcMeleeStep(prepared,forged)

    def test_actual_actionless_own_end_advances_the_clock_without_an_action(self):
        _,_,state=self.pc
        after,proof=actionless_pc_end(state)
        lifetime,=pc_cast_spell_lifetimes(after)
        self.assertEqual(proof.result.completed_turn.action_slots,())
        self.assertEqual(lifetime.future_turn_ends,1)
        self.assertFalse(lifetime.boundaries[0].retained_slot)
        self.assertIs(lifetime.boundaries[0].proof,proof)
        self.assertEqual(lifetime.active_effects,())

    def test_direct_and_committed_cast_sources_are_both_recognized(self):
        _,commit,state=self.middle
        direct=view(state,cast=commit.casting)
        wrapped=view(state,cast=commit)
        self.assertEqual(pc_cast_spell_lifetimes(direct)[0].origin,pc_cast_spell_lifetimes(wrapped)[0].origin)
        self.assertEqual(active_hammerhand_effect(direct,'minion1'),active_hammerhand_effect(wrapped,'minion1'))
        self.assertIsNotNone(active_hammerhand_effect(direct,'minion1'))

    def test_origin_alteration_is_rejected_by_the_canonical_commit_builder(self):
        window,commit,_=self.middle
        origin=commit.casting.ongoing_origin
        foreign=replace(origin,instance=replace(origin.instance,battle_id='foreign:battle'))
        forged=replace(commit,casting=replace(commit.casting,ongoing_origin=foreign))
        with self.assertRaises(ValueError):PcMeleeStep(window,forged)
        omitted=replace(commit,casting=replace(commit.casting,ongoing_origin=None))
        with self.assertRaises(ValueError):PcMeleeStep(window,omitted)

    def test_new_companion_is_merged_at_its_committed_rider_position(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_mount_models import CombatMount,expected_pc_dismount
        from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
        from towr.domain.pc_melee_result_models import pc_melee_round_participants
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.talent_catalog import TalentId
        source=hammerhand_scene(pc_count=2)
        rider=replace(source.party[1],mount=CombatMount.HORSE,
            talents=(free_talent(TalentId.BACK_IN_THE_SADDLE),))
        source=replace(source,party=(source.party[0],rider),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG),
            facts=replace(source.facts,unmounted=False,can_leave_zone=True,all_opponents_close=True))
        _,_,state=cast_boundary(source,'pc1')
        # The Prone cause is a prepared body fact. Dismount and C11 retention
        # themselves are real, committed source-bound native continuations.
        rider=state.participant('pc2')
        rider=replace(rider,injury=replace(rider.injury,
            conditions=rider.injury.conditions.with_condition(Condition.PRONE)))
        state=replace(state,party=(state.participant('pc1'),rider))
        state=PcMeleeStep(state,expected_pc_dismount(state)).state
        retention=expected_pc_mount_retention(state)
        self.assertIsNotNone(retention)
        state=PcMeleeStep(state,retention).state
        after,_=actionless_pc_end(state,pc_melee_round_participants(state))
        lifetime,=pc_cast_spell_lifetimes(after)
        self.assertEqual(lifetime.boundaries[0].activation_order,('pc1','pc2','pc2:mount','minion1'))
        self.assertEqual(lifetime.future_turn_ends,1)
