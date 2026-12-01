"""C40 actual paid opposed conditions and next-own-turn/retained-slot expiry."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.faith_prayers import prepared_prayer
from tests.unit.test_faith_prayer_action import actual_recover
from towr.domain.condition_models import Condition,ConditionState,StaggerChoice
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_action_models import FaithPrayerActionRequest,execute_faith_prayer,faith_prayer_declaration
from towr.domain.faith_prayer_condition_models import (DrownedManPrayerRequest,DrownedManPrayerResult,
    drowned_man_give_ground_prohibited,BlazingSunRequest,BlazingSunResult,blazing_sun_effect_active)
from towr.domain.faith_prayer_duration_models import (PrayerTurnDeadline,PrayerTurnEndEvidence,
    PrayerTurnStartEvidence,PrayerRoundAdvanceEvidence,advance_prayer_deadline,validate_prayer_turn_deadline)
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest,PrayerTestResult
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph,ZoneConnection
from towr.domain.test_models import Skill,TestRequest,TestProfile,OpposedTestRequest,TieBreak,OpposedSide
from towr.domain.turn_models import (CombatRoundState,CombatTurnParticipant,CombatSide,CombatTurnStartRequest,
    CombatTurnEndRequest,CombatRoundAdvanceRequest,CombatActionSlotRequest,ActionSlotGrant)
from towr.rules.opposed_test import resolve_opposed_test
from towr.rules.stagger_resolution import resolve_stagger
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import start_combat_turn,end_combat_turn,advance_combat_round,reserve_combat_action_slot


PARTICIPANTS=(CombatTurnParticipant('pc',CombatSide.PLAYERS_AND_ALLIES),
    CombatTurnParticipant('ally',CombatSide.PLAYERS_AND_ALLIES),CombatTurnParticipant('npc',CombatSide.OPPOSITION))


def battlefield():
    graph=ZoneGraph(('a','b','c','d'),tuple(ZoneConnection(a,b) for a,b in (('a','b'),('b','c'),('c','d'))))
    places=tuple(SpatialEntityPlacement(actor,side,zone) for actor,side,zone in (
        ('pc','players','a'),('ally','players','a'),('npc','enemies','c'),('other','enemies','a')))
    return PcBattlefieldState(SpatialBattleState(graph,places),())


def source(prayer,*,actor='pc',participants=PARTICIPANTS,completed=(),field=None):
    template=prepared_prayer(prayer,actor=actor)
    ledger=template.observance
    start=start_combat_turn(CombatTurnStartRequest('turn:1:'+actor,
        CombatRoundState(1,participants,completed_turn_entity_ids=completed),actor))
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserve:'+actor,start.state,actor,
        faith_prayer_declaration(prayer),ActionSlotGrant.STANDARD))
    target=('npc' if actor=='pc' else 'pc') if prayer is PrayerId.DROWNED_MANS_FACE else actor
    activation=replace(template.activation,target_ids=(target,),activation_turn_id=start.request_id,
        activation_action_id='prayer:'+actor,instance_id='instance:'+actor)
    request=FaithPrayerActionRequest('prayer:'+actor,ledger,reserved.state,start,ConditionState(),1,activation,())
    payment=execute_faith_prayer(request)
    return PaidPrayerEffectSource(payment,ledger,battlefield() if field is None else field)


def drowned(*,conditions=ConditionState(),first=(1,2,3),second=(8,9,10),paid=None,tie=OpposedSide.OPPONENT):
    paid=source(PrayerId.DROWNED_MANS_FACE) if paid is None else paid
    actor=paid.activation.actor_id
    target=paid.activation.target_ids[0]
    will=PrayerTestRequest(actor,Skill.WILLPOWER,TestRequest('actual:willpower',TestProfile(3,5)))
    end=PrayerTestRequest(target,Skill.ENDURANCE,TestRequest('actual:endurance',TestProfile(3,5)))
    opposed=OpposedTestRequest('actual:opposed',will.test,end.test,TieBreak('actual:tie',tie))
    request=DrownedManPrayerRequest(paid,target,will,end,opposed,conditions)
    return DrownedManPrayerResult(request,resolve_opposed_test(opposed,SequenceRandom([*first,*second])))


def end(deadline,*,clock=None):
    clock=deadline.current_clock if clock is None else clock
    actor=clock.active_turn.actor_id
    request=CombatTurnEndRequest(f'end:{clock.round_number}:{actor}',clock,actor)
    return advance_prayer_deadline(deadline,PrayerTurnEndEvidence('battle',request,end_combat_turn(request)))


def start(deadline,actor,*,clock=None):
    clock=deadline.current_clock if clock is None else clock
    request=CombatTurnStartRequest(f'turn:{clock.round_number}:{actor}',clock,actor)
    event=PrayerTurnStartEvidence('battle',request,start_combat_turn(request))
    return advance_prayer_deadline(deadline,event),event.result


def recover_end(deadline,actor):
    deadline,started=start(deadline,actor)
    return end(deadline,clock=actual_recover(started).round_state)


def round_advance(deadline,participants=PARTICIPANTS):
    request=CombatRoundAdvanceRequest('round:'+str(deadline.current_clock.round_number+1),deadline.current_clock,participants)
    return advance_prayer_deadline(deadline,PrayerRoundAdvanceEvidence('battle',request,advance_combat_round(request)))


class PrayerPreparedTestTests(TestCase):
    def test_exact_prepared_test_and_recorded_dice_are_preserved_without_invented_successes(self):
        request=PrayerTestRequest('pc',Skill.WILLPOWER,TestRequest('actual',TestProfile(3,5)))
        actual=resolve_test(request.test,SequenceRandom([1,7,10]))
        result=PrayerTestResult(request,actual)
        self.assertEqual(result.test.effective_successes,1)
        self.assertEqual(pickle.loads(pickle.dumps(result)),result)
        with self.assertRaises(TypeError):replace(request,skill='willpower')
        with self.assertRaises(ValueError):PrayerTestResult(replace(request,test=replace(request.test,id='foreign')),actual)
        forged=deepcopy(actual)
        object.__setattr__(forged.trace,'successes',3)
        with self.assertRaises(ValueError):PrayerTestResult(request,forged)
        forged=deepcopy(request)
        object.__setattr__(forged.test,'dice_modifiers',[])
        with self.assertRaises(TypeError):replace(forged)


class PrayerTurnDeadlineTests(TestCase):
    def test_caster_deadline_waits_through_current_turn_and_real_next_turn_end(self):
        deadline=PrayerTurnDeadline(source(PrayerId.BLAZING_SUN),'pc')
        self.assertEqual(deadline.activation_order,('pc','ally','npc'))
        self.assertEqual(deadline.due_round,2)
        deadline=end(deadline)
        self.assertFalse(deadline.expired)
        deadline=recover_end(deadline,'ally')
        deadline=recover_end(deadline,'npc')
        deadline=round_advance(deadline)
        deadline,started=start(deadline,'pc')
        self.assertFalse(deadline.expired)
        deadline=end(deadline,clock=actual_recover(started).round_state)
        self.assertTrue(deadline.expired)
        self.assertEqual(deadline.current_clock.completed_turn_entity_ids,('pc',))
        validate_prayer_turn_deadline(deadline)
        with self.assertRaises(ValueError):advance_prayer_deadline(deadline,deadline.boundaries[-1])

    def test_target_next_turn_uses_actual_current_round_queue_or_next_round_if_already_acted(self):
        deadline=drowned().deadline
        self.assertEqual(deadline.due_round,1)
        deadline=end(deadline)
        deadline=recover_end(deadline,'ally')
        self.assertFalse(deadline.expired)
        deadline=recover_end(deadline,'npc')
        self.assertTrue(deadline.expired)
        paid=source(PrayerId.DROWNED_MANS_FACE,actor='npc',completed=('pc','ally'))
        later=drowned(paid=paid).deadline
        self.assertEqual(later.subject_id,'pc')
        self.assertEqual(later.due_round,2)

    def test_departed_caster_uses_former_first_slot_without_ghost_turn_or_action(self):
        value=source(PrayerId.BLAZING_SUN)
        deadline=PrayerTurnDeadline(value,'pc')
        excluded=replace(deadline.current_clock,active_turn=None,excluded_turn_entity_ids=('pc',))
        deadline,started=start(deadline,'ally',clock=excluded)
        self.assertFalse(deadline.expired)
        deadline=end(deadline,clock=actual_recover(started).round_state)
        deadline=recover_end(deadline,'npc')
        deadline=round_advance(deadline,PARTICIPANTS[1:])
        self.assertTrue(deadline.expired)
        self.assertIsNone(deadline.current_clock.active_turn)
        self.assertEqual(deadline.current_clock.completed_turn_entity_ids,())
        self.assertEqual(tuple(row.entity_id for row in deadline.current_clock.participants),('ally','npc'))
        self.assertFalse(any(type(row) is PrayerTurnStartEvidence and row.request.actor_id=='pc' for row in deadline.boundaries))

    def test_departed_target_waits_for_its_original_later_slot_and_real_predecessor(self):
        deadline=drowned().deadline
        deadline=end(deadline)
        excluded=replace(deadline.current_clock,excluded_turn_entity_ids=('npc',))
        deadline,started=start(deadline,'ally',clock=excluded)
        self.assertFalse(deadline.expired)
        deadline=end(deadline,clock=actual_recover(started).round_state)
        self.assertTrue(deadline.expired)
        self.assertEqual(deadline.current_clock.completed_turn_entity_ids,('pc','ally'))
        self.assertNotIn('npc',deadline.current_clock.completed_turn_entity_ids)

    def test_round_number_alone_or_forged_queued_progress_cannot_expire_a_prayer(self):
        value=source(PrayerId.BLAZING_SUN)
        deadline=PrayerTurnDeadline(value,'pc')
        fabricated=replace(value.payment.round_state,active_turn=None,completed_turn_entity_ids=('pc','ally','npc'))
        request=CombatRoundAdvanceRequest('skip:round',fabricated,PARTICIPANTS)
        event=PrayerRoundAdvanceEvidence('battle',request,advance_combat_round(request))
        with self.assertRaises(ValueError):advance_prayer_deadline(deadline,event)
        forged=deepcopy(deadline)
        object.__setattr__(forged,'expired',True)
        with self.assertRaises(ValueError):validate_prayer_turn_deadline(forged)
        with self.assertRaises(ValueError):PrayerTurnDeadline(value,'npc')
        with self.assertRaises(ValueError):PrayerTurnDeadline(source(PrayerId.WATERWALK),'pc')
        event_request=CombatTurnEndRequest('end:actual',value.payment.round_state,'pc')
        actual=PrayerTurnEndEvidence('other-battle',event_request,end_combat_turn(event_request))
        with self.assertRaises(ValueError):advance_prayer_deadline(deadline,actual)
        with self.assertRaises(TypeError):replace(deadline,boundaries=[actual])

    def test_original_queue_and_prior_payment_cannot_be_rewritten_by_a_later_boundary(self):
        value=source(PrayerId.BLAZING_SUN)
        deadline=PrayerTurnDeadline(value,'pc')
        request=CombatTurnEndRequest('end:actual',value.payment.round_state,'pc')
        result=end_combat_turn(request)
        with self.assertRaises(ValueError):PrayerTurnEndEvidence('battle',request,replace(result,state=replace(result.state,round_number=2)))
        changed=replace(request,state=replace(request.state,participants=(PARTICIPANTS[1],PARTICIPANTS[0],PARTICIPANTS[2])))
        event=PrayerTurnEndEvidence('battle',changed,end_combat_turn(changed))
        with self.assertRaises(ValueError):advance_prayer_deadline(deadline,event)


class DrownedManPrayerTests(TestCase):
    def test_actual_willpower_endurance_win_creates_pending_stagger_and_common_no_ground_deadline(self):
        result=drowned()
        self.assertTrue(result.successful)
        self.assertIsNotNone(result.stagger_request)
        self.assertFalse(result.stagger_request.can_leave_zone)
        self.assertTrue(drowned_man_give_ground_prohibited(result,result.deadline))
        actual=resolve_stagger(result.stagger_request)
        self.assertTrue(actual.state.has(Condition.STAGGERED))
        self.assertEqual(result.source.target_conditions,ConditionState())
        deadline=end(result.deadline)
        deadline=recover_end(deadline,'ally')
        deadline=recover_end(deadline,'npc')
        self.assertFalse(drowned_man_give_ground_prohibited(result,deadline))

    def test_repeated_stagger_executes_lawful_price_instead_of_silently_reapplying_condition(self):
        result=drowned(conditions=ConditionState(frozenset((Condition.STAGGERED,Condition.PRONE))))
        actual=resolve_stagger(result.stagger_request)
        self.assertEqual(actual.selected_choice,StaggerChoice.SUFFER_WOUND)
        self.assertTrue(actual.wound_requested)
        self.assertNotIn(StaggerChoice.GIVE_GROUND,actual.allowed_choices)
        self.assertEqual(actual.state,result.source.target_conditions)

    def test_ties_and_two_failures_use_actual_opposed_source_and_never_create_free_conditions(self):
        both=drowned(first=(8,9,10),second=(8,9,10))
        self.assertFalse(both.successful)
        self.assertIsNone(both.deadline)
        self.assertIsNone(both.stagger_request)
        lost=drowned(first=(1,8,10),second=(1,8,10),tie=OpposedSide.OPPONENT)
        won=drowned(first=(1,8,10),second=(1,8,10),tie=OpposedSide.INITIATOR)
        self.assertFalse(lost.successful)
        self.assertTrue(won.successful)

    def test_condition_preparation_rejects_wrong_skill_actor_range_and_forged_test_arithmetic(self):
        value=drowned()
        for changes in (dict(willpower=replace(value.source.willpower,skill=Skill.ENDURANCE)),
                dict(endurance=replace(value.source.endurance,actor_id='ally'))):
            with self.assertRaises(ValueError):replace(value.source,**changes)
        outside=with_actor_placement(battlefield(),'npc','d')
        with self.assertRaises(ValueError):drowned(paid=source(PrayerId.DROWNED_MANS_FACE,field=outside))
        with self.assertRaises(ValueError):replace(value,opposed=replace(value.opposed,success_margin=99))
        forged=deepcopy(value.opposed)
        object.__setattr__(forged.initiator.trace,'successes',99)
        with self.assertRaises(ValueError):replace(value,opposed=forged)
        with self.assertRaises(TypeError):replace(value.source,target_conditions=ConditionState({Condition.PRONE.value}))


class BlazingSunPrayerTests(TestCase):
    def test_every_other_actual_creature_in_zone_includes_allies_but_not_adjacent_close(self):
        field=with_actor_placement(battlefield(),'npc','b',close_to_ids=('pc',))
        value=source(PrayerId.BLAZING_SUN,field=field)
        request=BlazingSunRequest(value,(('ally',ConditionState()),))
        result=BlazingSunResult(request)
        self.assertEqual(tuple(row.condition for row in result.applications),(Condition.BLINDED,))
        self.assertEqual(tuple(row.state for row in result.applications),(ConditionState(),))
        self.assertEqual(result.deadline.subject_id,'pc')
        self.assertTrue(blazing_sun_effect_active(result,result.deadline))
        for actors in ((('other',ConditionState()),),(('pc',ConditionState()),('ally',ConditionState()),('other',ConditionState())),
                (('ally',ConditionState()),('other',ConditionState()),('npc',ConditionState()))):
            with self.assertRaises(ValueError):BlazingSunRequest(value,actors)

    def test_blinded_source_expires_at_actual_next_caster_turn_end_and_rejects_foreign_deadlines(self):
        result=BlazingSunResult(BlazingSunRequest(source(PrayerId.BLAZING_SUN),
            (('ally',ConditionState()),)))
        deadline=end(result.deadline)
        deadline=recover_end(deadline,'ally')
        deadline=recover_end(deadline,'npc')
        deadline=round_advance(deadline)
        self.assertTrue(blazing_sun_effect_active(result,deadline))
        deadline=recover_end(deadline,'pc')
        self.assertFalse(blazing_sun_effect_active(result,deadline))
        with self.assertRaises(ValueError):blazing_sun_effect_active(result,drowned().deadline)
        forged=deepcopy(result)
        object.__setattr__(forged,'applications',())
        with self.assertRaises(ValueError):blazing_sun_effect_active(forged,result.deadline)

    def test_spatial_fastener_is_not_a_creature_or_a_blinded_target(self):
        # The placement named "other" is deliberately absent from the actual
        # encounter roster. Its identifier/side never determines its species.
        field=with_actor_placement(battlefield(),'npc','a')
        value=source(PrayerId.BLAZING_SUN,field=field)
        result=BlazingSunResult(BlazingSunRequest(value,(('ally',ConditionState()),('npc',ConditionState()))))
        self.assertEqual(len(result.applications),2)
        with self.assertRaises(ValueError):BlazingSunRequest(value,
            (('ally',ConditionState()),('npc',ConditionState()),('other',ConditionState())))
