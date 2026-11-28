"""Actual paid carried-object destruction, with no imaginary HP/access flag."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from towr.domain.bound_spell_object_models import (
    BOUND_OBJECT_DESTRUCTION_RULE_ID,BoundSpellCarriedObjectSource,
    BoundSpellObjectDestructionPermission,BoundSpellObjectDestructionMethod as Method,
    BoundSpellObjectDestructionRequest,BoundSpellObjectDestructionResult,
)
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.inventory_models import CarriedInventoryState,TrappingSnapshot
from towr.domain.ongoing_spell_models import BoundSpellObjectReference
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.test_models import TestProfile,TestRequest
from towr.domain.turn_models import (
    ActionSlotGrant,CombatRoundState,CombatSide,CombatTurnParticipant,CombatTurnStartRequest,
    CombatActionDeclaration,CombatActionKind,CombatActionSlotRequest,ImproviseKind,
)
from towr.rules.bound_spell_object_resolution import (
    execute_bound_spell_object_destruction,complete_bound_spell_object_destruction,
)
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


class NoDice:
    def randint(self,*args):raise AssertionError('obvious destruction must not invent a roll')


def request(*,method=Method.OBVIOUS,target=None,number=1,prefix='attempt',previous=(),owner='actor'):
    item=TrappingSnapshot('bound:item','carved:reliquary',owner,True)
    untouched=TrappingSnapshot('other:item','rope',owner,False)
    physical=BoundSpellCarriedObjectSource('actual:physical-source',
        BoundSpellObjectReference(item.id,'actual:physical-source'),item)
    permission=BoundSpellObjectDestructionPermission('gm:method',physical,'gm:confirmed',method,target)
    clock=CombatRoundState(number,(CombatTurnParticipant('actor',CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('enemy',CombatSide.OPPOSITION)))
    clock=start_combat_turn(CombatTurnStartRequest(prefix+':turn',clock,'actor')).state
    declaration=CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=method.improvise_kind,
        improvise_approach_id=BOUND_OBJECT_DESTRUCTION_RULE_ID)
    clock=reserve_combat_action_slot(CombatActionSlotRequest(prefix+':reserve',clock,'actor',declaration,
        ActionSlotGrant.STANDARD)).state
    spatial=SpatialBattleState(ZoneGraph(('real:zone',)),(
        SpatialEntityPlacement('actor',CombatSide.PLAYERS_AND_ALLIES.value,'real:zone'),
        SpatialEntityPlacement('enemy',CombatSide.OPPOSITION.value,'real:zone')),round_number=number)
    return BoundSpellObjectDestructionRequest(prefix,'battle',permission,
        CarriedInventoryState(owner,(untouched,item)),clock,1,ConditionState(),spatial,
        None if method is Method.OBVIOUS else TestRequest(prefix+':brawn',TestProfile(2,5)),previous)


class BoundSpellObjectDestructionTests(TestCase):
    def test_obvious_destruction_pays_one_real_action_and_removes_only_actual_item(self):
        source=request()
        result=execute_bound_spell_object_destruction(source,NoDice())
        self.assertIs(type(result),BoundSpellObjectDestructionResult)
        self.assertTrue(result.destroyed)
        self.assertEqual(result.destroyed_object,source.permission.object_source.trapping)
        self.assertEqual(result.previous_inventory,source.inventory)
        self.assertEqual(result.inventory.trappings,source.inventory.trappings[:1])
        self.assertEqual(result.inventory.owner_actor_id,'actor')
        self.assertEqual(result.reference,source.permission.object_source.reference)
        self.assertEqual(result.battle_id,'battle')
        self.assertEqual(result.actor_id,'actor')
        self.assertEqual(result.round_state.active_turn.action_slots[0].execution,result.action)
        self.assertEqual(result.action.source_request_id,source.id)
        self.assertEqual(result.action.result_request_id,result.request_id)
        self.assertIsNone(result.test_result)
        self.assertIsNone(result.progress)
        self.assertEqual(replace(result),result)

    def test_brawn_failure_spends_action_without_destroying_or_accumulating_basic_tests(self):
        first=execute_bound_spell_object_destruction(request(method=Method.BRAWN,target=2),SequenceRandom((1,10)))
        self.assertFalse(first.destroyed)
        self.assertEqual(first.inventory,first.previous_inventory)
        self.assertIsNotNone(first.round_state.active_turn.action_slots[0].execution)
        self.assertIsNone(first.progress)
        second=request(method=Method.BRAWN,target=2,number=2,prefix='second',previous=(first,))
        result=execute_bound_spell_object_destruction(second,SequenceRandom((1,10)))
        self.assertFalse(result.destroyed)
        final=request(method=Method.BRAWN,target=2,number=3,prefix='final',previous=(first,result))
        completed=execute_bound_spell_object_destruction(final,SequenceRandom((1,2)))
        self.assertTrue(completed.destroyed)
        self.assertEqual(completed.test_result.successes,2)

    def test_exacting_brawn_retains_actual_contributions_and_destroys_only_at_gm_target(self):
        first=execute_bound_spell_object_destruction(request(method=Method.EXACTING_BRAWN,target=3),
            SequenceRandom((1,10)))
        self.assertFalse(first.destroyed)
        self.assertEqual(first.progress.accumulated_successes,1)
        second=request(method=Method.EXACTING_BRAWN,target=3,number=2,prefix='second',previous=(first,))
        result=execute_bound_spell_object_destruction(second,SequenceRandom((1,2)))
        self.assertTrue(result.destroyed)
        self.assertEqual(result.progress.accumulated_successes,3)
        self.assertEqual(result.exacting.previous_progress,first.progress)
        self.assertEqual(result.progress.contributions[-1].contributor_id,'actor')
        self.assertEqual(result.inventory.trappings,first.previous_inventory.trappings[:1])
        with self.assertRaises(ValueError):
            request(method=Method.EXACTING_BRAWN,target=3,number=3,prefix='again',previous=(first,result))

    def test_failed_zero_progress_is_still_one_real_paid_attempt(self):
        result=execute_bound_spell_object_destruction(request(method=Method.EXACTING_BRAWN,target=3),
            SequenceRandom((10,10)))
        self.assertEqual(result.progress.accumulated_successes,0)
        self.assertEqual(len(result.progress.contributions),1)
        self.assertFalse(result.destroyed)
        self.assertEqual(result.inventory,result.previous_inventory)
        self.assertIsNotNone(result.round_state.active_turn.action_slots[0].execution)

    def test_foreign_custody_and_wrong_item_identity_cannot_become_access_by_a_flag(self):
        with self.assertRaisesRegex(ValueError,'custody transfer'):request(owner='enemy')
        source=request()
        other=replace(source.permission.object_source.trapping,definition_id='different:object')
        with self.assertRaises(ValueError):
            replace(source,inventory=CarriedInventoryState('actor',(other,)))
        with self.assertRaises(ValueError):
            replace(source,inventory=CarriedInventoryState('actor',source.inventory.trappings[:1]))
        with self.assertRaises(ValueError):
            replace(source.permission.object_source,reference=BoundSpellObjectReference('other:item','actual:physical-source'))
        with self.assertRaises(ValueError):
            replace(source.permission.object_source,id='different:source')

    def test_real_position_and_ordinary_action_are_required(self):
        source=request()
        with self.assertRaises(ValueError):replace(source,spatial=replace(source.spatial,round_number=2))
        with self.assertRaises(ValueError):replace(source,spatial=replace(source.spatial,
            placements=source.spatial.placements[1:]))
        with self.assertRaises(ValueError):replace(source,actor_conditions=ConditionState(frozenset((Condition.DEFENCELESS,))))
        result=execute_bound_spell_object_destruction(source,NoDice())
        with self.assertRaises(ValueError):replace(source,round_state=result.round_state)
        turn=source.round_state.active_turn
        declaration=replace(turn.action_slots[0].declaration,improvise_kind=ImproviseKind.SKILL)
        clock=replace(source.round_state,active_turn=replace(turn,
            action_slots=(replace(turn.action_slots[0],declaration=declaration),)))
        with self.assertRaises(ValueError):replace(source,round_state=clock)

    def test_prior_source_test_and_slot_are_canonical_and_once_only(self):
        first=execute_bound_spell_object_destruction(request(method=Method.EXACTING_BRAWN,target=4),SequenceRandom((1,10)))
        with self.assertRaises(ValueError):
            request(method=Method.EXACTING_BRAWN,target=4,prefix='second',previous=(first,))
        second=request(method=Method.EXACTING_BRAWN,target=4,number=2,prefix='second',previous=(first,))
        with self.assertRaises(ValueError):replace(second,test=first.source.test)
        forged=deepcopy(first)
        object.__setattr__(forged,'destroyed',True)
        with self.assertRaises(ValueError):replace(second,previous_attempts=(forged,))
        with self.assertRaises(ValueError):replace(second,battle_id='other:battle')
        with self.assertRaises(ValueError):replace(second,permission=replace(second.permission,required_successes=5))

    def test_completed_test_is_validated_before_any_inventory_mutation(self):
        source=request(method=Method.BRAWN,target=2)
        actual=execute_bound_spell_object_destruction(source,SequenceRandom((1,10)))
        forged=deepcopy(actual.test_result)
        object.__setattr__(forged.trace,'successes',2)
        with self.assertRaises(ValueError):complete_bound_spell_object_destruction(source,forged)
        with self.assertRaises(ValueError):complete_bound_spell_object_destruction(request(),actual.test_result)
        with self.assertRaises(ValueError):replace(source.permission,required_successes=True)

    def test_mutable_or_forged_clock_and_condition_snapshots_are_rejected(self):
        for select,field in ((lambda s:s.actor_conditions,'conditions'),
                             (lambda s:s.round_state.active_turn,'action_slots'),
                             (lambda s:s.spatial,'placements'),
                             (lambda s:s.spatial.graph,'zone_ids')):
            source=request()
            target=select(source)
            actual=getattr(target,field)
            object.__setattr__(target,field,set(actual) if field=='conditions' else list(actual))
            with self.subTest(field=field),self.assertRaises(ValueError):
                execute_bound_spell_object_destruction(source,NoDice())
