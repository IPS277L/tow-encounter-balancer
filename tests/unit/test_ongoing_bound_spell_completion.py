"""Bound spells need both real action-paid dispelling and destroyed inventory."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_ongoing_spell_resolution import instance, active_round, request
from towr.domain.bound_spell_object_models import (
    BoundSpellCarriedObjectSource, BoundSpellObjectDestructionPermission,
    BoundSpellObjectDestructionMethod, BoundSpellObjectDestructionRequest,
    BOUND_OBJECT_DESTRUCTION_RULE_ID,
)
from towr.domain.condition_models import ConditionState
from towr.domain.inventory_models import CarriedInventoryState, TrappingSnapshot
from towr.domain.ongoing_spell_models import (
    OngoingBoundSpellCompletionRequest, OngoingSpellDispelEndRequest,
    OngoingSpellStatus,
)
from towr.domain.spatial_models import SpatialBattleState, SpatialEntityPlacement, ZoneGraph
from towr.domain.test_models import TestRequest, TestProfile
from towr.rules.bound_spell_object_resolution import execute_bound_spell_object_destruction
from towr.rules.ongoing_spell_resolution import resolve_ongoing_dispel, complete_bound_ongoing_dispel


def destroy(spell, *, number=1, battle='battle', method=BoundSpellObjectDestructionMethod.OBVIOUS):
    item=TrappingSnapshot(spell.bound_object.item_id,'actual:amulet','first',True)
    other=TrappingSnapshot('unrelated','actual:coin','first',True)
    physical=BoundSpellCarriedObjectSource(spell.bound_object.physical_source_id,spell.bound_object,item)
    permission=BoundSpellObjectDestructionPermission('permission',physical,'gm:method',method,
        None if method is BoundSpellObjectDestructionMethod.OBVIOUS else 2)
    clock=active_round(number=number,approach=BOUND_OBJECT_DESTRUCTION_RULE_ID,improvise=method.improvise_kind)
    spatial=SpatialBattleState(ZoneGraph(('zone',)),tuple(SpatialEntityPlacement(actor.entity_id,
        actor.side.value,'zone') for actor in clock.participants),number)
    source=BoundSpellObjectDestructionRequest('destroy:'+str(number),battle,permission,
        CarriedInventoryState('first',(item,other)),clock,1,ConditionState(),spatial,
        None if method is BoundSpellObjectDestructionMethod.OBVIOUS else TestRequest('destruction:brawn',TestProfile(1,5)))
    return execute_bound_spell_object_destruction(source,SequenceRandom(()) if source.test is None else SequenceRandom((1,)))


def completed_dispel(spell, number=2):
    return resolve_ongoing_dispel(request(spell=spell,number=number))


class OngoingBoundSpellCompletionTests(TestCase):
    def test_one_actual_destroyed_object_satisfies_two_independent_spell_bindings(self):
        from towr.domain.ongoing_spell_models import OngoingSpellInstance
        from towr.rules.spell_target_preflight import resolve_spell_target_preflight
        from towr.rules.spell_cast_execution import resolve_spell_cast_targets
        first=instance(cv=1,bound=True)
        preflight=replace(first.preflight,id='second:preflight',
            source=replace(first.preflight.source,resolution_id='second:cast'))
        execution=resolve_spell_cast_targets(resolve_spell_target_preflight(preflight).execution_request)
        second=OngoingSpellInstance('second',first.battle_id,preflight,execution,first.bound_object)
        physical=destroy(first,number=3)
        results=[]
        for number,spell in enumerate((first,second),1):
            dispel=completed_dispel(spell,number)
            results.append(complete_bound_ongoing_dispel(OngoingBoundSpellCompletionRequest(
                'complete:'+spell.id,dispel,physical,dispel.source.lifetime)))
        self.assertEqual(results[0].source.destruction,results[1].source.destruction)
        self.assertTrue(set(results[0].end_request.effect_ids).isdisjoint(results[1].end_request.effect_ids))
        self.assertNotEqual(results[0].end_request.id,results[1].end_request.id)

    def test_both_orders_require_both_facts_and_preserve_exact_effect_ids(self):
        spell=instance(cv=1,bound=True)
        for destroy_round,dispel_round in ((1,2),(2,1)):
            with self.subTest(destruction_round=destroy_round):
                physical=destroy(spell,number=destroy_round)
                dispel=completed_dispel(spell,dispel_round)
                self.assertTrue(dispel.awaiting_object_destruction)
                self.assertIsNone(dispel.end_request)
                self.assertIsNone(physical.inventory.trapping(spell.bound_object.item_id))
                self.assertEqual(tuple(item.id for item in physical.inventory.trappings),('unrelated',))
                result=complete_bound_ongoing_dispel(OngoingBoundSpellCompletionRequest(
                    'complete',dispel,physical,dispel.source.lifetime))
                self.assertEqual(result.end_request.effect_ids,spell.effect_ids)
                self.assertEqual(result.end_request.instance,spell)
                self.assertEqual(result.end_request.bound_completion.destruction,physical)
                self.assertTrue(physical.round_state.active_turn.action_slots[0].executed)
                self.assertTrue(dispel.round_state.active_turn.action_slots[0].executed)
                self.assertEqual(replace(result.end_request),result.end_request)
                renamed=complete_bound_ongoing_dispel(replace(result.source,id='another-request-alias'))
                self.assertEqual(renamed.end_request.id,result.end_request.id)

    def test_missing_progress_or_failed_destruction_cannot_end_spell(self):
        spell=instance(cv=4,bound=True)
        partial=completed_dispel(spell)
        with self.assertRaises(ValueError):
            OngoingBoundSpellCompletionRequest('incomplete',partial,destroy(spell),partial.source.lifetime)
        spell=instance(cv=1,bound=True)
        dispel=completed_dispel(spell)
        failed=destroy(spell,method=BoundSpellObjectDestructionMethod.BRAWN)
        self.assertFalse(failed.destroyed)
        with self.assertRaises(ValueError):
            OngoingBoundSpellCompletionRequest('not-destroyed',dispel,failed,dispel.source.lifetime)

    def test_foreign_physical_source_battle_and_same_action_slot_are_rejected(self):
        spell=instance(cv=1,bound=True)
        dispel=completed_dispel(spell)
        other=replace(spell,bound_object=replace(spell.bound_object,physical_source_id='other:physical'))
        for physical in (destroy(other),destroy(spell,battle='other-battle'),destroy(spell,number=2)):
            with self.subTest(reference=physical.reference,battle=physical.battle_id):
                with self.assertRaises(ValueError):
                    OngoingBoundSpellCompletionRequest('foreign',dispel,physical,dispel.source.lifetime)

    def test_no_direct_id_only_bound_cleanup_or_unrelated_lifetime(self):
        spell=instance(cv=1,bound=True)
        with self.assertRaises(ValueError):
            OngoingSpellDispelEndRequest('no-physical-proof',spell,'dispel',spell.effect_ids)
        dispel=completed_dispel(spell)
        physical=destroy(spell)
        for lifetime in (replace(dispel.source.lifetime,instance_id='other'),
                         replace(dispel.source.lifetime,status=OngoingSpellStatus.EXPIRED,ended_reason_id='actual:expiry')):
            with self.assertRaises(ValueError):
                OngoingBoundSpellCompletionRequest('stale',dispel,physical,lifetime)

    def test_cleanup_does_not_clear_mandatory_miscasts(self):
        spell=instance(cv=1,bound=True)
        dispel=resolve_ongoing_dispel(request(spell=spell,number=2,values=(1,9,9),level=1))
        result=complete_bound_ongoing_dispel(OngoingBoundSpellCompletionRequest(
            'complete',dispel,destroy(spell),dispel.source.lifetime))
        self.assertEqual(result.pending_miscasts,dispel.pending_miscasts)
        self.assertEqual(result.pending_miscasts[0].pool_dice_count,2)

    def test_forged_cached_inventory_progress_and_effect_ids_are_rejected(self):
        spell=instance(cv=1,bound=True)
        dispel=completed_dispel(spell)
        physical=destroy(spell)
        source=OngoingBoundSpellCompletionRequest('complete',dispel,physical,dispel.source.lifetime)
        result=complete_bound_ongoing_dispel(source)
        with self.assertRaises(ValueError):
            replace(result.end_request,effect_ids=('foreign:effect',))
        with self.assertRaises(ValueError):
            replace(result.end_request,final_dispel_action_id='other-action')
        object.__setattr__(physical,'inventory',physical.previous_inventory)
        with self.assertRaises(ValueError):
            replace(source)
