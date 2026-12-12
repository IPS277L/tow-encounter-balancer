"""Actual paid Portal, physical movement, sequential Tests and own Drained."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import (
    FaithPortalScene,PortalBoundaryOffer,PortalRouteFact,PortalRouteRelation,PortalActorSideFact,
)
from towr.domain.faith_undead_prayer_models import (
    FaithUndeadCreatureFact,UndeadMind,PortalThresholdShape,PortalShapeKind,PortalSide,
)
from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent,prepare_pc_portal_effect,build_pc_portal_movement,
    execute_pc_portal_movement,pc_portal_histories,pc_portal_drained_conditions,
)


def scene(*,mind=UndeadMind.SENTIENT,ailment=False,source_transform=None):
    source=description(PrayerId.PORTALS_THRESHOLD);member=source.party[0]
    member=replace(member,pc=replace(member.pc,reason=3,willpower=5),
        fate=replace(member.fate,rating=0,session_spend_limit=0))
    source=replace(source,party=(member,),max_rounds=3)
    initial=prepare_pc_melee_state(source)
    zone=initial.battlefield.spatial.placement_for('pc').zone_id
    shape=PortalThresholdShape('actual:circle','gm:shape',PortalShapeKind.CIRCLE,(zone,))
    paths=(PortalRouteFact('path:enter','gm:enter',zone,zone,PortalRouteRelation.CROSSING,zone,
        PortalSide.FIRST,PortalSide.SECOND,1),
        PortalRouteFact('path:return','gm:return',zone,zone,PortalRouteRelation.CROSSING,zone,
            PortalSide.SECOND,PortalSide.FIRST,1))
    context=source.battlefield.faith_context
    from towr.domain.faith_scene_models import FaithCreatureFact
    context=replace(context,creatures=(FaithCreatureFact('minion1',False),))
    if ailment:
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentState,FaithAilmentKind
        context=replace(context,ailments=(FaithAilmentState('pc',(
            FaithAilment('actual:poison','gm:poison',FaithAilmentKind.POISON,frozenset((Condition.DRAINED,))),)),))
    portal=FaithPortalScene(context.gm_confirmation_id,(PortalBoundaryOffer(shape,('pc',),paths),),
        (FaithUndeadCreatureFact('gm:undead','pc',mind),),
        (PortalActorSideFact('gm:initial-side','gm:side',shape.boundary_id,'pc',zone,PortalSide.FIRST),))
    source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,portal_scene=portal)))
    if source_transform is not None:source=source_transform(source)
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.PORTALS_THRESHOLD,(shape.boundary_id,)))
    proof=PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action))
    return PcMeleeStep(before,proof).state


def local(before,*,reverse=False,dice=(1,1,1,10,10,10),decisions=None):
    actor='pc';identifier=pc_melee_action_id(before,actor)+':portal-move:'+str(len(before.history))
    zone=before.battlefield.spatial.placement_for(actor).zone_id
    intent=PcPortalLocalMoveIntent(identifier+':local',actor,'actual:circle',zone,
        PortalSide.SECOND if reverse else PortalSide.FIRST,
        PortalSide.FIRST if reverse else PortalSide.SECOND,() if reverse else ('minion1',))
    request=build_pc_portal_movement(before,intent)
    return execute_pc_portal_movement(request,SequenceRandom(dice),decisions)


def ordered_scene():
    from tests.integration.test_pc_initial_morr_prayer import allied_source
    from tests.integration.test_pc_morr_combat import finish_turn
    from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
    source=allied_source();pc=description(PrayerId.PORTALS_THRESHOLD).party[0]
    pc=replace(pc,pc=replace(pc.pc,reason=3,willpower=5),
        fate=replace(pc.fate,rating=0,session_spend_limit=0))
    ally=source.npc_allies[0]
    generated=replace(ally.definition.generated_components,reason=3,willpower=5)
    source=replace(source,party=(pc,),npc_allies=(generated.participant('ally',side=ally.state.side),),max_rounds=3)
    actual=prepare_pc_melee_state(source)
    origin=actual.battlefield.spatial.placement_for('pc').zone_id
    destination=actual.battlefield.spatial.graph.adjacent_zone_ids(origin)[0]
    offers=tuple(PortalBoundaryOffer(PortalThresholdShape('line:'+str(index),'gm:line:'+str(index),
        PortalShapeKind.LINE,(origin,destination)),('ally','pc'),(
        PortalRouteFact('actual:directed-path','gm:route:'+str(index),origin,destination,
            PortalRouteRelation.CROSSING,destination,PortalSide.FIRST,PortalSide.SECOND,index),))
        for index in (1,2))
    context=source.battlefield.faith_context
    portal=FaithPortalScene(context.gm_confirmation_id,offers,
        (FaithUndeadCreatureFact('gm:undead','pc',UndeadMind.SENTIENT),),tuple(
        PortalActorSideFact('side:'+str(index),'gm:initial','line:'+str(index),'pc',origin,PortalSide.FIRST)
        for index in (1,2)))
    context=replace(context,portal_scene=portal,
        consciousness=(*context.consciousness,FaithConsciousnessFact('gm:pc-awake','pc',True)),
        creatures=(FaithCreatureFact('minion1',False),FaithCreatureFact('ally',False)))
    before=prepare_pc_melee_state(replace(source,battlefield=replace(source.battlefield,faith_context=context)))
    for actor,boundary in (('ally','line:1'),('pc','line:2')):
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.PORTALS_THRESHOLD,(boundary,)))
        before=PcMeleeStep(before,PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action))).state
        if actor=='ally':before=finish_turn(before)
    return before,destination


class PcPortalPrayerTests(TestCase):
    def test_ordered_second_line_refusal_retains_real_zone_prefix_and_first_drained_source(self):
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
        before,destination=ordered_scene()
        intent=build_pc_faith_free_move(before,'pc',(destination,))
        request=build_pc_portal_movement(before,intent)
        proof=execute_pc_portal_movement(request,SequenceRandom((1,1,1,10,10,10,10,10,10,1,1,1)))
        after=PcMeleeStep(before,proof).state
        self.assertTrue(proof.result.blocked)
        self.assertTrue(proof.result.moved)
        self.assertEqual(proof.result.completed_zone_ids,(destination,))
        self.assertEqual(after.battlefield.spatial.placement_for('pc').zone_id,destination)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertTrue(proof.result.crossings[0].passed)
        self.assertFalse(proof.result.crossings[1].passed)
        self.assertTrue(proof.result.crossings[1].request.creature_conditions.has(Condition.DRAINED))
        histories=pc_portal_histories(after)
        self.assertEqual(tuple(len(row.drained_causes) for row in histories),(1,0))
        self.assertIn(Condition.DRAINED,pc_prayer_ongoing_conditions(after,'pc'))
        with self.assertRaises((TypeError,ValueError)):
            replace(proof,result=replace(proof.result,crossings=tuple(reversed(proof.result.crossings))))

    def test_return_through_same_line_removes_only_the_actual_portal_drained_cause(self):
        from tests.integration.test_pc_world_prayers import next_pc_round
        before=scene()
        crossed=PcMeleeStep(before,local(before)).state
        following=next_pc_round(crossed)
        # A real turn-start opens the next own movement budget; crossing
        # grants no new turn or ordinary action.
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.rules.turn_resolution import start_combat_turn
        started=commit(following,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(following,'pc')+':start',following.round_state,'pc')))
        returned=PcMeleeStep(started,local(started,reverse=True,dice=(1,1,1,10,10,10))).state
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
        self.assertEqual(pc_portal_histories(returned)[0].drained_causes,())
        self.assertFalse(returned.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertNotIn(Condition.DRAINED,pc_prayer_ongoing_conditions(returned,'pc'))

    def test_actual_shared_dawn_expires_the_line_and_preserves_independent_poison_drained(self):
        from tests.integration.test_pc_world_prayers import miss_turn
        from tests.integration.test_pc_morr_combat import finish_turn
        from tests.integration.test_pc_deferred_tears import boundary
        from towr.domain.faith_healing_prayer_models import FaithHealingMoment
        before=scene(ailment=True)
        crossed=PcMeleeStep(before,local(before)).state
        ended=miss_turn(finish_turn(crossed))
        proof=boundary(ended,'actual:dawn',FaithHealingMoment.DAWN)
        after=PcMeleeStep(ended,proof).state
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions, pc_prayer_non_ailment_conditions
        self.assertFalse(pc_portal_histories(after)[0].active)
        self.assertEqual(pc_portal_drained_conditions(after,'pc'),frozenset())
        self.assertNotIn(Condition.DRAINED,pc_prayer_non_ailment_conditions(after,'pc'))
        self.assertIn(Condition.DRAINED,pc_prayer_ongoing_conditions(after,'pc'))
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertEqual(after.participant('pc').injury.wounds,ended.participant('pc').injury.wounds)

    def test_paid_local_crossing_rolls_real_opposition_then_spends_movement_and_delivers_drained(self):
        before=scene()
        proof=local(before)
        after=PcMeleeStep(before,proof).state
        self.assertFalse(proof.result.blocked)
        self.assertEqual(len(proof.result.crossings),1)
        self.assertEqual(len(proof.result.test_fates),2)
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertEqual(pc_portal_drained_conditions(after,'pc'),frozenset((Condition.DRAINED,)))
        self.assertEqual(len(pc_portal_histories(after)[0].drained_causes),1)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(after.participant('pc').injury.wounds,before.participant('pc').injury.wounds)
        self.assertEqual(replace(deepcopy(after)),after)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)
        with self.assertRaises((TypeError,ValueError)):replace(after,battlefield=before.battlefield)

    def test_mindless_refusal_records_no_fake_test_or_movement_or_condition(self):
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move,execute_pc_faith_free_move
        from towr.domain.pc_battlefield_movement_models import expected_pc_action_positioning
        from towr.domain.pc_portal_prayer_models import pc_portal_failed_voluntary_intent
        before=scene(mind=UndeadMind.MINDLESS)
        zone=before.battlefield.spatial.placement_for('pc').zone_id
        destination=before.battlefield.spatial.graph.adjacent_zone_ids(zone)[0]
        bare=execute_pc_faith_free_move(build_pc_faith_free_move(before,'pc',(destination,)))
        with self.assertRaisesRegex(ValueError,'Portal geometry'):
            PcMeleeStep(before,bare)
        proof=local(before,dice=())
        after=PcMeleeStep(before,proof).state
        self.assertTrue(proof.result.blocked)
        self.assertEqual(proof.result.test_fates,())
        self.assertEqual(after.battlefield,before.battlefield)
        self.assertEqual(after.party,before.party)
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(pc_portal_histories(after)[0].drained_causes,())
        self.assertIs(pc_portal_failed_voluntary_intent(after,'pc'),proof)
        self.assertIsNone(expected_pc_action_positioning(after))

