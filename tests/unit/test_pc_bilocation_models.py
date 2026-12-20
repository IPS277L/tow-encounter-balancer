from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from towr.domain.magic_models import (
    CastingTestRequest,
    MiscastPoolResolutionRequest,
    MiscastRollRequest,
    MiscastTableEntryId,
    SpellCastRequest,
    WizardMagicState,
)
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.bilocation_impact_models import BilocationHarm, BilocationImpactTarget
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_battlefield_models import (
    PcBattlefieldSpec, battlefield_range, build_pc_battlefield, with_actor_placement,
)
from towr.domain.pc_bilocation_models import (
    BILOCATION_DEFINITION,
    BilocationBody,
    PcBilocation,
    PcBilocationBodies,
    PcBilocationBodyState,
    PcBilocationCasting,
    PcBilocationTurn,
    place_bilocation_body,
    start_bilocation,
)
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind, pc_miscast_tasks, pc_spatial_miscast_tasks
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import HazardExposureRequest, HazardResolutionRequest, TargetInjuryPolicy
from towr.domain.test_models import Skill, TestProfile, TestRequest
from towr.rules.casting_test_resolution import resolve_casting_test
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test
from towr.rules.miscast_pool_resolution import resolve_miscast_pool_increase
from towr.rules.miscast_resolution import resolve_miscast_roll


class PcBilocationCastingTests(TestCase):
    def test_exact_casting_progress_stays_local_and_nines_share_the_pool(self):
        body = BilocationBody.FIRST
        magic = PcBilocationCasting.start(WizardMagicState())
        first = resolve_casting_test(CastingTestRequest(
            'first-cast', 'wizard', 'illusion', TestRequest('first-test', TestProfile(2, 5)),
            magic.for_body(body)), SequenceRandom([1, 9]))
        first_pool = resolve_miscast_pool_increase(MiscastPoolResolutionRequest(
            'first-pool', first.follow_ups[0], first.state, 1))
        magic = magic.with_body_result(body, first_pool.state)
        self.assertIsNone(first_pool.roll_request)
        self.assertEqual(magic.for_body(body.other), WizardMagicState(miscast_dice=1))

        second = resolve_casting_test(CastingTestRequest(
            'second-cast', 'wizard', 'battle_magic', TestRequest('second-test', TestProfile(3, 5)),
            magic.for_body(body.other)), SequenceRandom([1, 1, 9]))
        second_pool = resolve_miscast_pool_increase(MiscastPoolResolutionRequest(
            'second-pool', second.follow_ups[0], second.state, 1))
        magic = magic.with_body_result(body.other, second_pool.state)
        self.assertEqual(second_pool.roll_request.pool_dice_count, 2)
        self.assertEqual(magic.for_body(body), WizardMagicState(2, 1, 'illusion', 1))
        self.assertEqual(magic.surviving_magic(body), WizardMagicState(2, 2, 'battle_magic', 2))
        self.assertEqual(magic.surviving_magic(body.other), WizardMagicState(2, 1, 'illusion', 1))

    def test_clearing_one_pool_preserves_the_other_bodys_progress(self):
        first = WizardMagicState(0, 3, 'illusion', 2)
        magic = PcBilocationCasting(2, first=first, second=WizardMagicState(0, 1, 'battle_magic', 1))
        cleared = magic.with_body_result(BilocationBody.SECOND, WizardMagicState())
        self.assertEqual(cleared.surviving_magic(BilocationBody.SECOND), first)
        self.assertEqual(cleared.surviving_magic(BilocationBody.FIRST), WizardMagicState())
        with self.assertRaises(ValueError):
            PcBilocationCasting(2, first=WizardMagicState(miscast_dice=1))


class PcBilocationBodyTests(TestCase):
    def setUp(self):
        self.field = build_pc_battlefield(PcBattlefieldSpec(
            RangedWeaponRange.MEDIUM, RangedWeaponRange.LONG), ('wizard', 'ally'), ('enemy',), 'arena')
        self.source = PcBilocation('wizard', 'arena:zone:1', 'gm-bilocation',
            (PcBilocationTurn(2, BilocationBody.SECOND), PcBilocationTurn(3, BilocationBody.FIRST)))
        self.cast = SpellCastRequest('bilocation-cast', 'wizard', 'RULE-SPELL-004:bilocation',
            'illusion', 5, 2, 'RULE-MAGIC-004:cast-or-wait')

    def test_declared_bodies_and_initial_close_reach(self):
        self.assertIsNone(self.source.physical_body_for(1))
        self.assertIs(self.source.physical_body_for(2), BilocationBody.SECOND)
        self.assertIs(self.source.physical_body_for(3), BilocationBody.FIRST)
        with self.assertRaises(ValueError):
            replace(self.source, turns=(self.source.turns[0], self.source.turns[0]))

        field = place_bilocation_body(self.field, self.source, 'second')
        self.assertIs(battlefield_range(field, 'wizard', 'second'), RangedWeaponRange.CLOSE)
        self.assertIs(battlefield_range(field, 'ally', 'second'), RangedWeaponRange.MEDIUM)
        with self.assertRaises(ValueError):
            place_bilocation_body(self.field, replace(self.source, second_zone_id='arena:zone:2'), 'second')
        with self.assertRaises(ValueError):
            place_bilocation_body(self.field, self.source, 'ally')

    def test_both_reveal_orders_keep_only_the_survivors_position_and_progress(self):
        field, initial = start_bilocation(self.field, self.source, self.cast, ConditionState(), WizardMagicState())
        second_id = initial.second.placement.entity_id
        field = with_actor_placement(field, second_id, 'arena:zone:1', close_to_ids=('enemy',))
        field = replace(field, spatial=replace(field.spatial, gave_ground_entity_ids=(second_id,),
            free_move_used_entity_ids=('wizard', second_id), difficult_terrain_tested_entity_ids=('wizard',)))
        first = PcBilocationBodyState(field.spatial.placement_for('wizard'),
            ConditionState(frozenset((Condition.STAGGERED,))))
        second = PcBilocationBodyState(field.spatial.placement_for(second_id),
            ConditionState(frozenset((Condition.PRONE,))))
        body1_magic = WizardMagicState(0, 3, 'illusion', 2)
        body2_magic = WizardMagicState(0, 2, 'battle_magic', 1)
        bodies = PcBilocationBodies(self.source, initial.effect, first, second,
            PcBilocationCasting(2, body1_magic, body2_magic))
        with self.assertRaises(ValueError):
            replace(bodies, effect=replace(initial.effect, target_id='ally'))

        retained_second, former_second = bodies.reveal(field, 'wizard')
        self.assertEqual(former_second.body.placement, retained_second.spatial.placement_for('wizard'))
        self.assertEqual(former_second.body.conditions, second.conditions)
        self.assertEqual(former_second.magic, replace(body2_magic, miscast_dice=2))
        self.assertIs(battlefield_range(retained_second, 'wizard', 'enemy'), RangedWeaponRange.CLOSE)
        self.assertEqual(retained_second.spatial.gave_ground_entity_ids, ('wizard',))
        self.assertEqual(retained_second.spatial.free_move_used_entity_ids, ('wizard',))
        self.assertEqual(retained_second.spatial.difficult_terrain_tested_entity_ids, ())

        retained_first, former_first = bodies.reveal(field, second_id)
        self.assertEqual(former_first.body, first)
        self.assertEqual(former_first.magic, replace(body1_magic, miscast_dice=2))
        self.assertIs(battlefield_range(retained_first, 'wizard', 'ally'), RangedWeaponRange.CLOSE)
        self.assertEqual(retained_first.spatial.gave_ground_entity_ids, ())
        self.assertEqual(retained_first.spatial.free_move_used_entity_ids, ('wizard',))
        self.assertEqual(retained_first.spatial.difficult_terrain_tested_entity_ids, ('wizard',))
        for retained in (retained_second, retained_first):
            with self.assertRaises(ValueError):
                retained.spatial.placement_for(second_id)
        with self.assertRaises(ValueError):
            bodies.reveal(field, 'enemy')
        with self.assertRaises(ValueError):
            bodies.reveal(with_actor_placement(field, second_id, 'arena:zone:2'), second_id)

    def test_release_requires_actual_bilocation_and_positive_potency(self):
        self.assertEqual(BILOCATION_DEFINITION.casting_value, 5)
        args = (ConditionState(), WizardMagicState(miscast_dice=1))
        self.assertIsNone(start_bilocation(self.field, self.source, replace(self.cast, base_potency=0), *args))
        with self.assertRaises(ValueError):
            start_bilocation(self.field, self.source, replace(self.cast, casting_value=4), *args)
        with self.assertRaises(ValueError):
            start_bilocation(self.field, self.source, replace(self.cast, caster_id='ally'), *args)

    def test_failed_wounding_hazard_reveals_but_success_and_condition_only_do_not(self):
        _, bodies = start_bilocation(self.field,self.source,self.cast,ConditionState(),WizardMagicState())
        target = BilocationImpactTarget(bodies.effect,bodies.second.placement.entity_id)
        hazard = HazardExposureRequest('fire','fire:test',1,Skill.ENDURANCE,'RULE-HAZARD:test',True,())
        failed = resolve_test(TestRequest('fire:test',TestProfile(1,5)),SequenceRandom([10]))
        passed = resolve_test(TestRequest('fire:test',TestProfile(1,5)),SequenceRandom([1]))
        injury = CharacterInjuryState()
        request = HazardResolutionRequest('hazard','wizard',hazard,failed,TargetInjuryPolicy.PLAYER,injury,
            bilocation_target=target)
        result = resolve_hazard(request,SequenceRandom([]))
        self.assertIs(result.bilocation_reveal.harm,BilocationHarm.WOUND)
        self.assertEqual(result.bilocation_reveal.target,target)
        self.assertEqual(result.state,injury)
        self.assertIsNone(resolve_hazard(replace(request,avoidance_test=passed),
            SequenceRandom([])).bilocation_reveal)
        consequence = resolve_hazard(replace(request,exposure=replace(hazard,inflicts_wound=False,
            failure_conditions=(Condition.PRONE,))),SequenceRandom([]))
        self.assertIsNone(consequence.bilocation_reveal)
        self.assertTrue(consequence.state.conditions.has(Condition.PRONE))


class PcSpatialMiscastTests(TestCase):
    def test_same_roll_reaches_an_overlapping_target_twice(self):
        field = build_pc_battlefield(PcBattlefieldSpec(
            RangedWeaponRange.MEDIUM, RangedWeaponRange.LONG), ('first', 'second'),
            ('near-first', 'overlap', 'near-second', 'distant'), 'arena')
        field = with_actor_placement(field, 'second', 'arena:zone:1', close_to_ids=('overlap',))
        field = with_actor_placement(field, 'overlap', 'arena:zone:0', close_to_ids=('second',))
        field = with_actor_placement(field, 'near-first', 'arena:zone:0')
        field = with_actor_placement(field, 'distant', 'arena:zone:2')
        request = MiscastRollRequest('miscast', 'casting-test', 'first', 3)
        roll = resolve_miscast_roll(request, WizardMagicState(miscast_dice=3), SequenceRandom([7, 7, 8]))

        tasks = pc_spatial_miscast_tasks(roll.entry.id, 'effect', ('first', 'second'), ('first', 'second'),
            ('near-first', 'overlap', 'near-second', 'distant'), field)

        self.assertIs(roll.entry.id, MiscastTableEntryId.UNNATURAL_WIND)
        self.assertEqual(tuple(task.target_id for task in tasks),
            ('first', 'near-first', 'overlap', 'second', 'overlap', 'near-second'))
        self.assertTrue(all(task.kind is PcMagicTaskKind.PRONE and task.note is roll.entry.id for task in tasks))
        self.assertEqual(len({task.id for task in tasks}), len(tasks))

    def test_single_body_preserves_existing_task_identity_and_an_unknown_entry_stops(self):
        entry = MiscastTableEntryId.EAR_DAMAGE
        self.assertEqual(
            pc_spatial_miscast_tasks(entry, 'effect', ('wizard',), ('wizard',), ('npc',), None),
            pc_miscast_tasks(entry, 'effect', 'wizard', ('wizard',), ('npc',)),
        )
        self.assertIsNone(pc_spatial_miscast_tasks(
            MiscastTableEntryId.SPELL_RECAST, 'effect', ('wizard',), ('wizard',), ('npc',), None))

    def test_two_origins_require_distinct_known_positions(self):
        ids = ('one', 'two')
        field = build_pc_battlefield(PcBattlefieldSpec(
            RangedWeaponRange.CLOSE, RangedWeaponRange.LONG), ids, ('npc',), 'arena')
        invalid_origins = ((ids, ids, None), (('one', 'one'), ids, field),
            (('one', 'unknown'), ('one', 'unknown'), field))
        for bodies, party, geometry in invalid_origins:
            with self.subTest(bodies=bodies, geometry=geometry is not None), self.assertRaises(ValueError):
                pc_spatial_miscast_tasks(MiscastTableEntryId.EAR_DAMAGE, 'effect', bodies, party, (), geometry)
