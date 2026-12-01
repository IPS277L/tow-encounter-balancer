"""Actual condition folds, independent causes and source-specific Prayer expiry."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.unit.test_faith_prayer_conditions import (source,drowned,battlefield,end,start,recover_end,round_advance,PARTICIPANTS)
from towr.domain.condition_models import (Condition,ConditionState,StaggerChoice,ConditionApplicationRequest,
    EffectClassification,EffectImmunity)
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_action_models import FaithPrayerActionRequest,execute_faith_prayer,faith_prayer_declaration
from towr.domain.faith_prayer_condition_models import BlazingSunRequest,BlazingSunResult
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_timed_condition_models import (AppliedDrowned,AppliedBlazing,
    PrayerTimedExpiry,TimedPrayerConditionLedger,ExternalPrayerConditionApplication)
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.turn_models import CombatRoundState,CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.rules.stagger_resolution import resolve_stagger
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


class Choose:
    def __init__(self,choice):self.choice=choice
    def choose_repeated_stagger(self,*,request,allowed_choices):return self.choice


def applied_drowned(conditions=ConditionState(),*,paid=None,choice=None):
    result=drowned(conditions=conditions,paid=paid)
    return AppliedDrowned(result,resolve_stagger(result.stagger_request,decisions=Choose(choice)))


def drowned_expiry(application):
    clock=end(application.deadline)
    if clock.current_clock.next_side is not None and 'ally' not in clock.current_clock.completed_turn_entity_ids:
        clock=recover_end(clock,'ally')
    clock=recover_end(clock,'npc')
    return PrayerTimedExpiry(clock)


def applied_sun(*,ally=ConditionState(),enemy=ConditionState()):
    field=with_actor_placement(battlefield(),'npc','a')
    paid=source(PrayerId.BLAZING_SUN,field=field)
    result=BlazingSunResult(BlazingSunRequest(paid,(('ally',ally),('npc',enemy))))
    return AppliedBlazing(result,tuple(resolve_condition_application(row) for row in result.applications))


def sun_expiry(application):
    clock=end(application.deadline)
    clock=recover_end(clock,'ally')
    clock=recover_end(clock,'npc')
    clock=round_advance(clock)
    clock=recover_end(clock,'pc')
    return PrayerTimedExpiry(clock)


def ally_prayer_source():
    template=source(PrayerId.DROWNED_MANS_FACE)
    ledger=FaithObservanceLedger(replace(template.observance.source,actor_id='ally'))
    turn=start_combat_turn(CombatTurnStartRequest('turn:1:ally',
        CombatRoundState(1,PARTICIPANTS,completed_turn_entity_ids=('pc',)),'ally'))
    reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserve:ally',turn.state,'ally',
        faith_prayer_declaration(PrayerId.DROWNED_MANS_FACE),ActionSlotGrant.STANDARD))
    activation=replace(template.activation,instance_id='instance:ally',actor_id='ally',
        source=ledger.miracles.access,activation_turn_id=turn.request_id,activation_action_id='prayer:ally')
    request=FaithPrayerActionRequest('prayer:ally',ledger,reserved.state,turn,ConditionState(),1,activation,())
    payment=execute_faith_prayer(request)
    return PaidPrayerEffectSource(payment,ledger,battlefield())


class FaithTimedConditionTests(TestCase):
    def test_actual_drowned_stagger_and_ground_ban_expire_together_without_changing_other_conditions(self):
        initial=ConditionState(frozenset((Condition.DRAINED,)))
        application=applied_drowned(initial)
        ledger=TimedPrayerConditionLedger((('npc',initial),),(application,))
        self.assertEqual(ledger.conditions_for('npc').conditions,frozenset((Condition.DRAINED,Condition.STAGGERED)))
        self.assertTrue(ledger.give_ground_prohibited('npc'))
        self.assertEqual(len(ledger.active_causes),1)
        expired=replace(ledger,events=(*ledger.events,drowned_expiry(application)))
        self.assertEqual(expired.conditions_for('npc'),initial)
        self.assertFalse(expired.give_ground_prohibited('npc'))
        self.assertEqual(expired.active_causes,())
        self.assertEqual(pickle.loads(pickle.dumps(expired)),expired)

    def test_preexisting_stagger_is_independent_and_actual_prone_price_survives_expiry(self):
        initial=ConditionState(frozenset((Condition.STAGGERED,)))
        application=applied_drowned(initial,choice=StaggerChoice.FALL_PRONE)
        ledger=TimedPrayerConditionLedger((('npc',initial),),(application,drowned_expiry(application)))
        self.assertEqual(ledger.conditions_for('npc').conditions,frozenset((Condition.STAGGERED,Condition.PRONE)))
        self.assertFalse(ledger.give_ground_prohibited('npc'))
        self.assertEqual(ledger.pending_wounds,())

    def test_actual_wound_price_remains_pending_and_never_becomes_a_fake_injury_body(self):
        initial=ConditionState(frozenset((Condition.STAGGERED,Condition.PRONE)))
        application=applied_drowned(initial)
        self.assertTrue(application.wound_pending)
        ledger=TimedPrayerConditionLedger((('npc',initial),),(application,))
        self.assertEqual(ledger.pending_wounds,(application,))
        self.assertEqual(ledger.conditions_for('npc'),initial)
        self.assertFalse(hasattr(ledger,'wounds'))
        self.assertNotIn(StaggerChoice.GIVE_GROUND,application.stagger.allowed_choices)

    def test_two_paid_sources_keep_independent_stagger_causes_until_their_actual_expiries(self):
        first=applied_drowned()
        second=applied_drowned(first.stagger.state,paid=ally_prayer_source(),choice=StaggerChoice.FALL_PRONE)
        first_clock=end(first.deadline)
        first_clock,_=start(first_clock,'ally')
        first_clock=end(first_clock,clock=second.source.payment.round_state)
        first_clock=recover_end(first_clock,'npc')
        second_clock=end(second.deadline)
        second_clock=recover_end(second_clock,'npc')
        ledger=TimedPrayerConditionLedger((('npc',ConditionState()),),
            (first,second,PrayerTimedExpiry(first_clock)))
        self.assertEqual(len(ledger.active_causes),1)
        self.assertTrue(ledger.conditions_for('npc').has(Condition.STAGGERED))
        self.assertTrue(ledger.give_ground_prohibited('npc'))
        ledger=replace(ledger,events=(*ledger.events,PrayerTimedExpiry(second_clock)))
        self.assertEqual(ledger.conditions_for('npc').conditions,frozenset((Condition.PRONE,)))
        self.assertFalse(ledger.give_ground_prohibited('npc'))

    def test_blazing_applies_actual_blinded_to_allies_and_enemies_and_never_to_a_spatial_object(self):
        application=applied_sun()
        initial=(('pc',ConditionState()),('ally',ConditionState()),('npc',ConditionState()))
        ledger=TimedPrayerConditionLedger(initial,(application,))
        self.assertFalse(ledger.conditions_for('pc').has(Condition.BLINDED))
        self.assertTrue(ledger.conditions_for('ally').has(Condition.BLINDED))
        self.assertTrue(ledger.conditions_for('npc').has(Condition.BLINDED))
        self.assertEqual({cause.target_id for cause in ledger.active_causes},{'ally','npc'})
        with self.assertRaises(ValueError):ledger.conditions_for('other')
        expired=replace(ledger,events=(*ledger.events,sun_expiry(application)))
        self.assertEqual(expired.current,initial)

    def test_preexisting_blinded_and_other_independent_conditions_survive_suns_expiry(self):
        ally=ConditionState(frozenset((Condition.BLINDED,Condition.PRONE)))
        enemy=ConditionState(frozenset((Condition.DRAINED,)))
        application=applied_sun(ally=ally,enemy=enemy)
        ledger=TimedPrayerConditionLedger((('ally',ally),('npc',enemy)),(application,sun_expiry(application)))
        self.assertEqual(ledger.conditions_for('ally'),ally)
        self.assertEqual(ledger.conditions_for('npc'),enemy)

    def test_actual_independent_blinded_added_after_prayer_survives_its_expiry(self):
        application=applied_sun()
        initial=(('ally',ConditionState()),('npc',ConditionState()))
        first=TimedPrayerConditionLedger(initial,(application,))
        request=ConditionApplicationRequest('actual:other-blinding',first.conditions_for('ally'),
            Condition.BLINDED,'actual:other-blinding-rule')
        external=ExternalPrayerConditionApplication('ally',request,resolve_condition_application(request))
        self.assertTrue(external.result.was_already_present)
        final=TimedPrayerConditionLedger(initial,(application,external,sun_expiry(application)))
        self.assertTrue(final.conditions_for('ally').has(Condition.BLINDED))
        self.assertFalse(final.conditions_for('npc').has(Condition.BLINDED))
        with self.assertRaises(ValueError):TimedPrayerConditionLedger(initial,(application,external,external))

    def test_blocked_external_source_gives_no_independent_cause_and_stagger_bypass_is_rejected(self):
        application=applied_sun()
        initial=(('pc',ConditionState()),('ally',ConditionState()),('npc',ConditionState()))
        # This is a separate, genuinely classified external effect. The Sun's
        # physical flash is never reclassified to manufacture an immunity.
        request=ConditionApplicationRequest('actual:external',ConditionState(),Condition.BLINDED,
            'actual:mental-effect',EffectClassification.PSYCHOLOGICAL,
            (EffectImmunity(EffectClassification.PSYCHOLOGICAL,'actual:immunity'),))
        external=ExternalPrayerConditionApplication('pc',request,resolve_condition_application(request))
        self.assertTrue(external.result.blocked)
        ledger=TimedPrayerConditionLedger(initial,(application,external,sun_expiry(application)))
        self.assertFalse(ledger.conditions_for('pc').has(Condition.BLINDED))
        stagger=ConditionApplicationRequest('bypass',ConditionState(),Condition.STAGGERED,'actual:stagger-rule')
        with self.assertRaises(ValueError):ExternalPrayerConditionApplication('pc',stagger,resolve_condition_application(stagger))

    def test_forged_blocked_or_incomplete_applications_cannot_grant_or_suppress_a_condition_cause(self):
        application=applied_sun()
        first=application.applications[0]
        with self.assertRaises(ValueError):replace(application,applications=(replace(first,blocked=True),application.applications[1]))
        with self.assertRaises(TypeError):replace(application,applications=application.applications[:1])
        with self.assertRaises(ValueError):replace(application,applications=(application.applications[1],first))
        drowned_application=applied_drowned()
        with self.assertRaises(ValueError):replace(drowned_application,stagger=replace(drowned_application.stagger,wound_requested=True))
        with self.assertRaises(ValueError):AppliedDrowned(drowned(first=(8,9,10)),drowned_application.stagger)

    def test_duplicate_actual_paid_slot_cannot_recur_under_new_invocation_action_and_test_ids(self):
        first=applied_drowned()
        source_request=first.source.payment.source_request
        aliased=replace(source_request,id='alias',activation=replace(source_request.activation,
            instance_id='alias',activation_action_id='alias'))
        payment=execute_faith_prayer(aliased)
        paid=PaidPrayerEffectSource(payment,payment.observance,first.source.activation_battlefield)
        second=applied_drowned(first.stagger.state,paid=paid,choice=StaggerChoice.FALL_PRONE)
        self.assertEqual(first.source.payment.source_request.round_state,second.source.payment.source_request.round_state)
        with self.assertRaisesRegex(ValueError,'paid action slot'):
            TimedPrayerConditionLedger((('npc',ConditionState()),),(first,second))

    def test_actual_expiry_rejects_replay_unknown_sources_unexpired_flags_and_clock_rewinds(self):
        application=applied_drowned()
        expiry=drowned_expiry(application)
        initial=(('npc',ConditionState()),)
        with self.assertRaises(ValueError):PrayerTimedExpiry(application.deadline)
        with self.assertRaises(ValueError):TimedPrayerConditionLedger(initial,(expiry,))
        with self.assertRaises(ValueError):TimedPrayerConditionLedger(initial,(application,expiry,expiry))
        with self.assertRaises(ValueError):TimedPrayerConditionLedger(initial,(application,application))
        forged=deepcopy(expiry)
        object.__setattr__(forged.deadline,'expired',True)
        object.__setattr__(forged.deadline,'boundaries',())
        with self.assertRaises(ValueError):replace(forged)

    def test_body_sources_and_cold_derived_projection_cannot_be_replaced(self):
        application=applied_drowned()
        with self.assertRaises(ValueError):TimedPrayerConditionLedger((('npc',ConditionState(frozenset((Condition.PRONE,)))),),(application,))
        with self.assertRaises(ValueError):TimedPrayerConditionLedger((('npc',ConditionState()),('npc',ConditionState())),())
        ledger=TimedPrayerConditionLedger((('npc',ConditionState()),),(application,))
        forged=deepcopy(ledger)
        object.__setattr__(forged,'active_causes',())
        with self.assertRaises(ValueError):forged.conditions_for('npc')
        with self.assertRaises(TypeError):replace(ledger,events=list(ledger.events))
