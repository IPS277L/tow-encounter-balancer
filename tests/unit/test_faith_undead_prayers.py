"""Real boundary crossings, undead Wounds and corpse consecration, PG145."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_prayer_catalog_actions import prepared_prayer
from towr.domain.condition_models import Condition, ConditionState,ConditionApplicationRequest
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_action_models import execute_faith_prayer,faith_prayer_declaration
from towr.domain.faith_portal_condition_models import PortalDrainedApplication,PortalDrainedCleanup,PortalDrainedConditionLedger
from towr.domain.faith_timed_condition_models import ExternalPrayerConditionApplication
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestRequest, PrayerTestResult
from towr.domain.faith_undead_prayer_models import (
    FaithUndeadCreatureFact, UndeadMind, PortalShapeKind, PortalSide, PortalThresholdShape,
    PortalThreshold, PortalCrossingGeometry, PortalCasterStatus, PortalCasterPresence,
    PortalCrossingRequest, PortalCrossingResult, PortalThresholdHistory, PortalDawnBoundary,
    FaithCorpseFact, LastRitesUndeadFact, LastRitesConsecration, corpse_necromancy_permitted,
    LastRitesMinionDestruction, LastRitesWoundPreparation, LastRitesWoundResult, LastRitesHistory,
)
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundRequest, CharacterWoundType,
    LastRitesMinionDestructionCause, ProfileInjuryState, ProfileNpcType, ProfileWoundRequest,
)
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.spatial_models import SpatialBattleState, SpatialEntityPlacement, ZoneGraph, ZoneConnection
from towr.domain.test_models import Skill, TestRequest, TestProfile, OpposedSide, TieBreak, OpposedTestRequest
from towr.domain.turn_models import CombatRoundState,CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest, CharacterWoundLifecycleCompletionRequest
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle, complete_character_wound_lifecycle


def battlefield(*, target_zone='near', caster='pc', target='npc', close=True):
    graph = ZoneGraph(('near', 'adjacent'), (ZoneConnection('near', 'adjacent'),))
    return PcBattlefieldState(SpatialBattleState(graph, (
        SpatialEntityPlacement(caster, 'allies', 'near'),
        SpatialEntityPlacement(target, 'enemies', target_zone))), ((caster, target),) if close else ())


def paid(prayer, target, *, field=None, actor='pc', label='first'):
    request = prepared_prayer(prayer, actor=actor)
    request = replace(request, id=label + ':prayer', activation=replace(request.activation,
        instance_id=label + ':instance', activation_action_id=label + ':prayer', target_ids=(target,)))
    result = execute_faith_prayer(request)
    return PaidPrayerEffectSource(result, result.observance,
        battlefield() if field is None else field)


def wp(actor, identifier):
    return PrayerTestRequest(actor, Skill.WILLPOWER, TestRequest(identifier, TestProfile(1, 5)))


def threshold(*, label='first', shape=PortalShapeKind.CIRCLE):
    source = paid(PrayerId.PORTALS_THRESHOLD, label + ':boundary', label=label)
    return PortalThreshold(source, PortalThresholdShape(label + ':boundary', 'gm:shape', shape, ('near',)),
        wp('pc', label + ':activation-willpower'))


def crossing(portal, label='cross', *, sentient=True, from_side=PortalSide.FIRST,
        caster_status=PortalCasterStatus.PRESENT, source=None, conditions=None):
    field = portal.source.activation_battlefield
    if caster_status is PortalCasterStatus.LEFT:
        field = replace(field, spatial=replace(field.spatial,
            placements=tuple(row for row in field.spatial.placements if row.entity_id != 'pc')), close_pairs=())
    current = portal.source if source is None else source
    mind = UndeadMind.SENTIENT if sentient else UndeadMind.MINDLESS
    tests = current.active and sentient
    return PortalCrossingRequest(label, portal, current, FaithUndeadCreatureFact('gm:undead', 'npc', mind),
        PortalCrossingGeometry('gm:crossing', portal.shape.boundary_id, 'npc', from_side,
            PortalSide.SECOND if from_side is PortalSide.FIRST else PortalSide.FIRST, 'near', 'near', 'near'),
        field, ConditionState() if conditions is None else conditions,
        PortalCasterPresence('gm:caster', 'pc', caster_status),
        wp('npc', label + ':creature') if tests else None,
        wp('pc', label + ':current-caster') if tests and caster_status is PortalCasterStatus.PRESENT else None,
        TieBreak('RULE-TEST:general-initiator', OpposedSide.INITIATOR) if tests else None)


def crossed(request, *, creature_die=1, caster_die=10):
    if request.creature_willpower is None:
        return PortalCrossingResult(request)
    one = PrayerTestResult(request.creature_willpower,
        resolve_test(request.creature_willpower.test, SequenceRandom((creature_die,))))
    other = PrayerTestResult(request.opposing_willpower,
        resolve_test(request.opposing_willpower.test, SequenceRandom((caster_die,))))
    opposition = complete_opposed_test(OpposedTestRequest(request.id + ':opposed',
        one.source.test, other.source.test, request.tie_break), one.test, other.test)
    return PortalCrossingResult(request, one, other, opposition)


class FaithUndeadPrayerTests(TestCase):
    def test_skeletal_traction_crossing_binds_the_actual_carriage_and_animal(self):
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_vehicle_portal_models import PortalVehicleTractionBody
        from towr.domain.pc_vehicle_source_models import (
            CombatVehicleKind, PcCombatVehicleSource, PcCombatVehicleState, VehicleTractionAnimal,
        )

        portal = threshold()
        request = crossing(portal, sentient=False)
        animal = VehicleTractionAnimal('skeletal-steed', CombatMount.SKELETAL_STEED)
        vehicle = PcCombatVehicleSource('cart', 'gm:cart', CombatVehicleKind.TRADE_CART,
            'npc', traction_present=1, traction_required=1, traction_animals=(animal,))
        current = PcCombatVehicleState(vehicle, 'near', ('npc',), 'npc', 0, 0, 0,
            staggered_traction_ids=(animal.id,))
        conditions = ConditionState(frozenset((Condition.STAGGERED,)))
        body = PortalVehicleTractionBody(current, 'npc', animal, 'enemies', conditions)
        request = replace(request, creature=replace(request.creature, actor_id=animal.id),
            geometry=replace(request.geometry, actor_id=animal.id),
            creature_conditions=conditions, traction_subject=body)
        result = PortalCrossingResult(request)
        self.assertFalse(result.passed)
        self.assertIsNone(result.creature_test)
        self.assertEqual(request.physical_actor_id, animal.id)
        for forged in (replace(body, side_id='allies'), replace(body, vehicle=replace(current, zone_id='adjacent'))):
            with self.assertRaisesRegex(ValueError, 'actual carriage side and Zone'):
                replace(request, traction_subject=forged)
        with self.assertRaisesRegex(ValueError, 'actual undead animal and own Conditions'):
            replace(request, creature_conditions=ConditionState())

    def test_same_physical_line_retains_every_invocation_with_one_actual_drained_application(self):
        from towr.domain.faith_portal_condition_models import PortalDrainedGroupApplication
        one=threshold()
        request=prepared_prayer(PrayerId.PORTALS_THRESHOLD,second=True)
        request=replace(request,id='another:prayer',activation=replace(request.activation,
            instance_id='another:instance',activation_action_id='another:prayer',target_ids=(one.shape.boundary_id,)))
        payment=execute_faith_prayer(request)
        source=PaidPrayerEffectSource(payment,payment.observance,battlefield())
        two=PortalThreshold(source,one.shape,wp('pc','another:activation'))
        histories=tuple(PortalThresholdHistory(portal,(crossed(crossing(portal,portal.id+':cross')),))
            for portal in (one,two))
        causes=tuple(history.drained_causes[0] for history in histories)
        group=PortalDrainedGroupApplication('one:physical:application',histories,causes)
        self.assertEqual(len(group.causes),2)
        self.assertTrue(group.result.state.has(Condition.DRAINED))
        self.assertFalse(group.result.was_already_present)
        with self.assertRaises((TypeError,ValueError)):
            PortalDrainedGroupApplication('alias',(histories[0],histories[0]),(causes[0],causes[0]))
        with self.assertRaises(ValueError):
            PortalDrainedGroupApplication('stale',histories,(causes[1],causes[0]))

    def test_mindless_cannot_cross_even_with_acrobatic_or_no_action_cost_invented(self):
        portal = threshold()
        result = crossed(crossing(portal, sentient=False))
        self.assertFalse(result.passed)
        self.assertIsNone(result.creature_test)
        history = PortalThresholdHistory(portal, (result,))
        self.assertEqual(history.drained_causes, ())
        self.assertTrue(history.active)
        self.assertFalse(hasattr(result, 'action_slot'))

    def test_sentient_true_opposed_willpower_and_double_zero(self):
        for dice, expected in (((1, 10), True), ((10, 1), False), ((10, 10), False), ((1, 1), True)):
            with self.subTest(dice=dice):
                portal = threshold()
                result = crossed(crossing(portal), creature_die=dice[0], caster_die=dice[1])
                self.assertEqual(result.passed, expected)
                history = PortalThresholdHistory(portal, (result,))
                self.assertEqual(len(history.drained_causes), int(expected))

    def test_same_zone_circle_keeps_actual_positions_and_independent_drained_sources(self):
        portal = threshold()
        before = ConditionState(frozenset((Condition.DRAINED,)))
        first = crossed(crossing(portal, conditions=before))
        history = PortalThresholdHistory(portal, (first,))
        cause = history.drained_causes[0]
        applied = resolve_condition_application(cause.application)
        self.assertTrue(applied.was_already_present)
        self.assertEqual(first.request.geometry.origin_zone_id, first.request.geometry.destination_zone_id)
        self.assertEqual(first.request.battlefield, portal.source.activation_battlefield)
        returned = crossed(crossing(portal, 'return', from_side=PortalSide.SECOND, conditions=applied.state))
        history = replace(history, events=(*history.events, returned))
        self.assertEqual(history.drained_causes, ())
        self.assertEqual(history.removed_source_ids, (cause.source_id,))
        self.assertTrue(before.has(Condition.DRAINED))  # independent source was never removed
        self.assertTrue(applied.state.has(Condition.DRAINED))

    def test_unrelated_barrier_cause_is_not_removed_by_return(self):
        one = threshold()
        two = threshold(label='second')
        first = PortalThresholdHistory(one, (crossed(crossing(one)),))
        other = PortalThresholdHistory(two, (crossed(crossing(two, 'other')),))
        returned = crossed(crossing(one, 'return', from_side=PortalSide.SECOND))
        first = replace(first, events=(*first.events, returned))
        self.assertEqual(first.drained_causes, ())
        self.assertEqual(len(other.drained_causes), 1)

    def test_current_caster_source_is_required_and_frozen_source_only_after_death_or_departure(self):
        portal = threshold()
        for status in (PortalCasterStatus.DEAD, PortalCasterStatus.LEFT):
            with self.subTest(status=status):
                request = crossing(portal, caster_status=status)
                self.assertIsNone(request.current_caster_willpower)
                self.assertNotEqual(request.opposing_willpower.test.id, portal.activation_willpower.test.id)
                self.assertEqual(request.opposing_willpower.test.profile, portal.activation_willpower.test.profile)
                self.assertTrue(crossed(request).passed)
                self.assertFalse(hasattr(request.opposing_willpower, 'action'))
        present = crossing(portal)
        with self.assertRaises((TypeError, ValueError)):
            replace(present, current_caster_willpower=None)
        with self.assertRaises(ValueError):
            replace(crossing(portal, caster_status=PortalCasterStatus.DEAD), current_caster_willpower=wp('pc', 'fake'))

    def test_following_dawn_expires_barrier_and_all_its_own_drained_causes(self):
        portal = threshold()
        passed = crossed(crossing(portal))
        dawn = PortalDawnBoundary('dawn', 'gm:actual-dawn', 'battle', portal.id)
        history = PortalThresholdHistory(portal, (passed, dawn))
        self.assertFalse(history.active)
        cause=PortalThresholdHistory(portal,(passed,)).drained_causes[0]
        self.assertEqual(history.drained_causes,())
        self.assertEqual(history.removed_source_ids,(cause.source_id,))
        with self.assertRaises(ValueError):
            replace(history, events=(*history.events, crossed(crossing(portal, 'late', from_side=PortalSide.SECOND))))
        with self.assertRaises(ValueError):
            PortalThresholdHistory(portal, (dawn, dawn))

    def test_actual_dawn_condition_cleanup_preserves_independent_drained_and_other_conditions(self):
        for independent in (False,True):
            with self.subTest(independent=independent):
                before=ConditionState(frozenset((Condition.PRONE,Condition.DRAINED) if independent else (Condition.PRONE,)))
                portal=threshold()
                history=PortalThresholdHistory(portal,(crossed(crossing(portal,conditions=before)),))
                cause=history.drained_causes[0]
                application=PortalDrainedApplication(history,cause,resolve_condition_application(cause.application))
                dawn=PortalDawnBoundary('dawn','gm:actual-dawn','battle',portal.id)
                after=replace(history,events=(*history.events,dawn))
                cleanup=PortalDrainedCleanup(history,after)
                ledger=PortalDrainedConditionLedger((('npc',before),),(application,cleanup))
                self.assertEqual(ledger.conditions_for('npc'),before)
                self.assertEqual(ledger.active_causes,())
                self.assertEqual(cleanup.removed_causes,(cause,))
                self.assertEqual(ledger.histories,(after,))

    def test_real_independent_drained_added_after_crossing_survives_portals_dawn(self):
        portal=threshold()
        history=PortalThresholdHistory(portal,(crossed(crossing(portal)),))
        cause=history.drained_causes[0]
        application=PortalDrainedApplication(history,cause,resolve_condition_application(cause.application))
        request=ConditionApplicationRequest('actual:external-drained',application.result.state,Condition.DRAINED,'actual:other-source')
        external=ExternalPrayerConditionApplication('npc',request,resolve_condition_application(request))
        after=replace(history,events=(*history.events,PortalDawnBoundary('dawn','gm:dawn','battle',portal.id)))
        ledger=PortalDrainedConditionLedger((('npc',ConditionState()),),(application,external,PortalDrainedCleanup(history,after)))
        self.assertTrue(ledger.conditions_for('npc').has(Condition.DRAINED))
        self.assertEqual(ledger.active_causes,())

    def test_return_cleanup_removes_exactly_its_own_boundary_source_then_other_dawn_cleans_the_rest(self):
        one=threshold()
        first=PortalThresholdHistory(one,(crossed(crossing(one,'first-cross')),))
        first_cause=first.drained_causes[0]
        first_application=PortalDrainedApplication(first,first_cause,resolve_condition_application(first_cause.application))
        # A genuinely separately paid later-round Portal, not an alias of the
        # first Prayer's actual action slot.
        two=threshold(label='second')
        template=two.source.payment.source_request
        start=start_combat_turn(CombatTurnStartRequest('turn:2:pc',
            CombatRoundState(2,template.round_state.participants),'pc'))
        reserved=reserve_combat_action_slot(CombatActionSlotRequest('reserve:second',start.state,'pc',
            faith_prayer_declaration(PrayerId.PORTALS_THRESHOLD),ActionSlotGrant.STANDARD))
        request=replace(template,round_state=reserved.state,turn_start=start,
            activation=replace(template.activation,activation_round=2,activation_turn_id=start.request_id))
        payment=execute_faith_prayer(request)
        field=replace(two.source.activation_battlefield,spatial=replace(two.source.activation_battlefield.spatial,round_number=2))
        two=replace(two,source=PaidPrayerEffectSource(payment,payment.observance,field))
        second=PortalThresholdHistory(two,(crossed(crossing(two,'second-cross',conditions=first_application.result.state)),))
        second_cause=second.drained_causes[0]
        second_application=PortalDrainedApplication(second,second_cause,resolve_condition_application(second_cause.application))
        returned=crossing(one,'actual:return',from_side=PortalSide.SECOND,conditions=second_application.result.state)
        returned=replace(returned,battlefield=replace(returned.battlefield,spatial=replace(returned.battlefield.spatial,round_number=2)))
        first_after=replace(first,events=(*first.events,crossed(returned)))
        events=(first_application,second_application,PortalDrainedCleanup(first,first_after))
        ledger=PortalDrainedConditionLedger((('npc',ConditionState()),),events)
        self.assertEqual(tuple(row.source_id for row in ledger.active_causes),(second_cause.source_id,))
        self.assertTrue(ledger.conditions_for('npc').has(Condition.DRAINED))
        second_after=replace(second,events=(*second.events,PortalDawnBoundary('second:dawn','gm:dawn','battle',two.id)))
        ledger=replace(ledger,events=(*events,PortalDrainedCleanup(second,second_after)))
        self.assertFalse(ledger.conditions_for('npc').has(Condition.DRAINED))

    def test_actual_portal_application_cleanup_replay_and_forged_condition_results_are_rejected(self):
        portal=threshold()
        history=PortalThresholdHistory(portal,(crossed(crossing(portal)),))
        cause=history.drained_causes[0]
        application=PortalDrainedApplication(history,cause,resolve_condition_application(cause.application))
        after=replace(history,events=(*history.events,PortalDawnBoundary('dawn','gm:dawn','battle',portal.id)))
        cleanup=PortalDrainedCleanup(history,after)
        initial=(('npc',ConditionState()),)
        for events in ((application,application),(cleanup,),(application,cleanup,cleanup)):
            with self.assertRaises(ValueError):PortalDrainedConditionLedger(initial,events)
        with self.assertRaises(ValueError):PortalDrainedApplication(history,cause,replace(application.result,blocked=True))
        with self.assertRaises(ValueError):PortalDrainedCleanup(history,history)
        with self.assertRaises(ValueError):PortalDrainedConditionLedger((('npc',ConditionState(frozenset((Condition.PRONE,)))),),(application,))
        forged=deepcopy(PortalDrainedConditionLedger(initial,(application,cleanup)))
        object.__setattr__(forged,'current',initial)
        # The actual post-dawn state is indeed initial, so forge its retained
        # cause bank instead of treating an equal value as corruption.
        object.__setattr__(forged,'active_causes',(cause,))
        with self.assertRaises(TypeError):forged.conditions_for('npc')

    def test_crossing_sources_geometry_and_aliases_are_rejected(self):
        portal = threshold()
        request = crossing(portal)
        for changes in (
            {'creature_willpower':wp('pc', 'wrong-owner')},
            {'creature_willpower':replace(request.creature_willpower, skill=Skill.ENDURANCE)},
            {'geometry':replace(request.geometry, boundary_id='foreign')},
            {'geometry':replace(request.geometry, origin_zone_id='adjacent')},
            {'geometry':replace(request.geometry, crossing_zone_id='adjacent')},
            {'current_source':paid(PrayerId.LAST_RITES, 'npc')},
        ):
            with self.subTest(changes=changes), self.assertRaises((TypeError, ValueError)):
                replace(request, **changes)
        result = crossed(request)
        with self.assertRaises(ValueError):
            PortalThresholdHistory(portal, (result, result))
        with self.assertRaises(ValueError):
            PortalThresholdHistory(portal, (result, crossed(crossing(portal, 'wrong-side'))))
        with self.assertRaises(ValueError):
            replace(portal.shape, zone_ids=('one', 'two', 'three'))

    def test_forged_willpower_and_result_cache_fail_cold_admission(self):
        result = crossed(crossing(threshold()))
        forged = deepcopy(result)
        object.__setattr__(forged, 'passed', False)
        with self.assertRaises((TypeError, ValueError)):
            PortalThresholdHistory(result.request.threshold, (forged,))
        forged = deepcopy(result)
        object.__setattr__(forged.creature_test.test.trace, 'successes', 7)
        with self.assertRaises((TypeError, ValueError)):
            PortalThresholdHistory(result.request.threshold, (forged,))

    def test_corpse_consecration_blocks_necromancy_without_inventing_death(self):
        source = paid(PrayerId.LAST_RITES, 'corpse')
        corpse = FaithCorpseFact('corpse', 'near', 'gm:corpse', 'gm:confirmed-death', ('pc',))
        consecration = LastRitesConsecration(source, corpse)
        self.assertTrue(corpse_necromancy_permitted(corpse, ()))
        self.assertFalse(corpse_necromancy_permitted(corpse, (consecration,)))
        moved = replace(corpse, zone_id='adjacent', gm_confirmation_id='gm:body-moved', ritual_access_actor_ids=())
        self.assertFalse(corpse_necromancy_permitted(moved, (consecration,)))
        LastRitesHistory('battle', (consecration,))
        self.assertFalse(hasattr(consecration, 'injury'))
        with self.assertRaises(ValueError):
            LastRitesConsecration(source, replace(corpse, ritual_access_actor_ids=()))
        with self.assertRaises(ValueError):
            corpse_necromancy_permitted(corpse, (consecration, consecration))
        with self.assertRaises(ValueError):
            corpse_necromancy_permitted(replace(corpse, death_confirmation_id='different-death'), (consecration,))

    def test_minion_destroyed_without_a_wound_or_staggered_for_both_sides(self):
        for actor, target in (('pc', 'npc'), ('npc', 'pc')):
            with self.subTest(actor=actor):
                source = paid(PrayerId.LAST_RITES, target, actor=actor)
                creature = LastRitesUndeadFact('gm:undead', target)
                before = ProfileInjuryState(0, 1)
                result = LastRitesMinionDestruction(source, creature, before, ProfileNpcType.MINION)
                self.assertTrue(result.state.defeated)
                self.assertEqual(result.state.wounds, 0)
                self.assertEqual(result.state.conditions, before.conditions)
                self.assertIs(type(result.state.defeat_cause), LastRitesMinionDestructionCause)
                LastRitesHistory('battle', (result,))
                with self.assertRaises(ValueError):
                    replace(result, npc_type=ProfileNpcType.BRUTE)

    def test_direct_minion_cause_cannot_defeat_other_profiles_or_add_wounds(self):
        cause = LastRitesMinionDestructionCause('paid:last-rites')
        for changes in ({'wound_limit':3}, {'defeated':False}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(ProfileInjuryState(0, 1, defeated=True, defeat_cause=cause), **changes)
        with self.assertRaises(ValueError):
            replace(cause, rule_id='RULE-OTHER')

    def test_last_rites_preserves_preexisting_hp_and_needs_actual_nonlethal_life_source(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        source=paid(PrayerId.LAST_RITES,'npc')
        fact=LastRitesUndeadFact('gm:undead','npc')
        before=ProfileInjuryState(1,1,defeated=True)
        decision=MinionDefeatDecision('pc','npc',NpcDefeatDisposition.KNOCKED_OUT,True)
        result=LastRitesMinionDestruction(source,fact,before,ProfileNpcType.MINION,
            previous_defeat_decision=decision)
        self.assertEqual((result.previous_state.wounds,result.state.wounds),(1,1))
        self.assertEqual(result.state.conditions,before.conditions)
        with self.assertRaises((TypeError,ValueError)):
            replace(result,previous_defeat_decision=None)
        with self.assertRaises((TypeError,ValueError)):
            replace(result,previous_defeat_decision=replace(decision,disposition=NpcDefeatDisposition.KILLED))

    def test_last_rites_known_book_undeath_does_not_invent_a_gm_mind_class(self):
        from towr.domain.undead_minion_models import UndeadMinionSource
        actual=LastRitesUndeadFact(None,'npc',canonical_undead_source=UndeadMinionSource('npc'))
        self.assertIsNone(actual.gm_confirmation_id)
        self.assertFalse(hasattr(actual,'mind'))
        with self.assertRaises((TypeError,ValueError)):
            replace(actual,gm_confirmation_id='invented:gm')
        with self.assertRaises((TypeError,ValueError)):
            replace(actual,canonical_undead_source=UndeadMinionSource('other'))

    def test_other_undead_get_one_genuine_wound_not_instant_champion_death(self):
        source = paid(PrayerId.LAST_RITES, 'npc')
        creature = LastRitesUndeadFact('gm:undead', 'npc')
        identifier = source.activation.activation_action_id + ':last-rites:wound'
        for npc_type, policy in ((ProfileNpcType.BRUTE, TargetInjuryPolicy.BRUTE),
                (ProfileNpcType.MONSTROSITY, TargetInjuryPolicy.MONSTROSITY)):
            with self.subTest(policy=policy):
                request = ProfileWoundRequest(identifier, npc_type, ProfileInjuryState(0, 3), target_id='npc')
                prep = LastRitesWoundPreparation(source, creature, policy, request)
                result = LastRitesWoundResult(prep, resolve_profile_wound(request))
                self.assertEqual(result.result.wounds_inflicted, 1)
                self.assertFalse(result.result.state.defeated)
                LastRitesHistory('battle', (result,))
        request = CharacterWoundRequest(identifier, CharacterInjuryState(), CharacterWoundType.CHAMPION)
        prep = LastRitesWoundPreparation(source, creature, TargetInjuryPolicy.CHAMPION, request)
        roll = roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest('table', 'npc', request), SequenceRandom((1,)))
        completed = complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest('complete', roll,
            roll.wound_result.state, DailyWoundState('day', 'npc'), 'register'))
        result = LastRitesWoundResult(prep, completed)
        self.assertFalse(result.result.state.dead)
        self.assertEqual(len(result.result.state.wounds), 1)

    def test_undead_close_is_real_for_minion_and_other_injury_policies(self):
        source = paid(PrayerId.LAST_RITES, 'npc', field=battlefield(close=False))
        creature = LastRitesUndeadFact('gm', 'npc')
        with self.assertRaisesRegex(ValueError, 'Close Range'):
            LastRitesMinionDestruction(source, creature, ProfileInjuryState(0, 1), ProfileNpcType.MINION)
        wound = ProfileWoundRequest(source.activation.activation_action_id + ':last-rites:wound',
            ProfileNpcType.BRUTE, ProfileInjuryState(0, 3), target_id='npc')
        with self.assertRaisesRegex(ValueError, 'Close Range'):
            LastRitesWoundPreparation(source, creature, TargetInjuryPolicy.BRUTE, wound)

    def test_last_rites_receipt_wound_alias_and_target_forgery_are_rejected(self):
        source = paid(PrayerId.LAST_RITES, 'npc')
        creature = LastRitesUndeadFact('gm', 'npc')
        effect = LastRitesMinionDestruction(source, creature, ProfileInjuryState(0, 1), ProfileNpcType.MINION)
        with self.assertRaises(ValueError):
            LastRitesHistory('battle', (effect, deepcopy(effect)))
        with self.assertRaises(ValueError):
            replace(effect, creature=replace(creature, actor_id='other'))
        wound = ProfileWoundRequest(source.activation.activation_action_id + ':last-rites:wound',
            ProfileNpcType.BRUTE, ProfileInjuryState(0, 3), target_id='npc')
        prep = LastRitesWoundPreparation(source, creature, TargetInjuryPolicy.BRUTE, wound)
        with self.assertRaises(ValueError):
            replace(prep, wound=replace(wound, base_wounds=2))
        with self.assertRaises(ValueError):
            replace(prep, wound=replace(wound, target_id='foreign'))
