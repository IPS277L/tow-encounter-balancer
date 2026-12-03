"""Finite C57 goals preserve actual GM offers and final Willpower sources."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from jsonschema import ValidationError
from tests.unit.test_faith_world_prayers import paid,wp
from towr.adapters._faith_world_json import (faith_world_context_document,parse_faith_world_context,
    validate_faith_world_document)
from towr.adapters.ranged_json_errors import RangedInputError
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_beast_goal_models import (BeastGoalKind,BeastCombatGoal,BeastCommandExit,
    BeastCommandBinding,beast_order_for_offer)
from towr.domain.faith_world_context_models import BeastCommandOffer,FaithWorldContext
from towr.domain.faith_world_prayer_models import LordOfTheWildResult


def offer(*,goal=None,misunderstood=None):
    return BeastCommandOffer('gm:beast','beast','actual:order',True,False,False,('pc',),
        BeastCombatGoal(BeastGoalKind.ATTACK,target_id='npc') if goal is None else goal,misunderstood)


def binding(source=None,*,values=(1,1),order=None):
    source=offer() if source is None else source
    test=wp(values=values)
    result=LordOfTheWildResult(paid(PrayerId.LORD_OF_THE_WILD,('beast',)),
        beast_order_for_offer(source,test) if order is None else order,test)
    return BeastCommandBinding(result,source)


class FaithBeastGoalTests(TestCase):
    def test_exit_statistics_require_a_declared_combat_exit_for_that_actual_npc(self):
        from tests.integration.test_pc_beast_commands import command_scene
        from towr.simulation.pc_melee_models import PcNpcExitCount,validate_npc_exit_counts
        before,original=command_scene(BeastGoalKind.HOLD)
        source=before.source
        counts=(PcNpcExitCount(original.beast_id,1),)
        with self.assertRaises(ValueError):
            validate_npc_exit_counts(counts,source,trials=1,exit_trials=1)
        goal=BeastCombatGoal(BeastGoalKind.LEAVE,exit=BeastCommandExit('gm:exit',
            before.battlefield.spatial.placement_for(original.beast_id).zone_id))
        context=source.battlefield.faith_context
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
            world=replace(context.world,beast_orders=(replace(original,combat_goal=goal),)))))
        validate_npc_exit_counts(counts,source,trials=1,exit_trials=1)
        with self.assertRaises(ValueError):
            validate_npc_exit_counts((PcNpcExitCount(original.beast_id,2),),source,trials=1,exit_trials=1)

    def test_exit_references_an_existing_local_physical_portal_path_before_rng(self):
        from tests.unit.test_faith_portal_scene import physical_scene
        portal=physical_scene()
        goal=BeastCombatGoal(BeastGoalKind.LEAVE,
            exit=BeastCommandExit('gm:exit','room',portal_path_id='actual:step-back'))
        world=FaithWorldContext('gm:scene',('pc','beast','npc'),beast_orders=(offer(goal=goal),))
        world.validate_scene('gm:scene',world.actor_ids,('room','door','outside'),portal_scene=portal)
        wire=faith_world_context_document(world)
        validate_faith_world_document(wire)
        self.assertEqual(parse_faith_world_context(wire),world)
        for path in (None,'not-declared','actual:enter'):
            invalid=replace(world,beast_orders=(replace(world.beast_orders[0],
                combat_goal=replace(goal,exit=replace(goal.exit,portal_path_id=path))),))
            with self.subTest(path=path),self.assertRaises(ValueError):
                invalid.validate_scene('gm:scene',invalid.actor_ids,('room','door','outside'),portal_scene=portal)

    def test_all_six_goals_have_closed_meaning_and_round_trip_current_json(self):
        goals=(BeastCombatGoal(BeastGoalKind.ATTACK,target_id='npc'),
            BeastCombatGoal(BeastGoalKind.MOVE,zone_id='far'),
            BeastCombatGoal(BeastGoalKind.FOLLOW,target_id='ally'),
            BeastCombatGoal(BeastGoalKind.HOLD),BeastCombatGoal(BeastGoalKind.CEASE),
            BeastCombatGoal(BeastGoalKind.LEAVE,exit=BeastCommandExit('gm:exit','near')))
        for goal in goals:
            with self.subTest(kind=goal.kind):
                world=FaithWorldContext('gm:world',('pc','ally','npc','beast'),beast_orders=(offer(goal=goal),))
                world.validate_scene('gm:world',world.actor_ids,('near','far'))
                wire=faith_world_context_document(world)
                validate_faith_world_document(wire)
                self.assertEqual(parse_faith_world_context(wire),world)
                self.assertEqual(binding(offer(goal=goal)).goal,goal)

    def test_goal_shapes_do_not_borrow_actors_zones_exits_or_execute_order_text(self):
        for args in (dict(kind='attack',target_id='npc'),dict(kind=BeastGoalKind.ATTACK),
                dict(kind=BeastGoalKind.HOLD,target_id='npc'),dict(kind=BeastGoalKind.FOLLOW,zone_id='near'),
                dict(kind=BeastGoalKind.MOVE,target_id='npc'),dict(kind=BeastGoalKind.LEAVE),
                dict(kind=BeastGoalKind.CEASE,exit=BeastCommandExit('gm:exit','near'))):
            with self.subTest(args=args),self.assertRaises((TypeError,ValueError)):BeastCombatGoal(**args)
        with self.assertRaises((TypeError,ValueError)):BeastCommandExit('gm:exit','near',False)
        original=offer()
        relabelled=replace(original,intended_order_id='kill everything; teleport to moon')
        self.assertEqual(binding(relabelled).goal,original.combat_goal)

    def test_only_actual_final_one_uses_the_declared_misunderstanding(self):
        source=offer(misunderstood=BeastCombatGoal(BeastGoalKind.HOLD))
        ordinary=binding(source,values=(1,1))
        marginal=binding(source,values=(1,))
        failed=binding(source,values=(10,))
        self.assertEqual(ordinary.goal,source.combat_goal)
        self.assertEqual(marginal.goal,source.misunderstood_goal)
        self.assertTrue(marginal.result.order.complication_applied)
        self.assertEqual(marginal.result.order.complication_test_id,marginal.result.willpower.source.test.id)
        self.assertIsNone(failed.goal)
        self.assertFalse(failed.result.order.complication_applied)
        self.assertEqual(binding(values=(1,)).goal,source.combat_goal)
        with self.assertRaises((TypeError,ValueError)):
            replace(source,combat_goal=None)

    def test_real_test_offer_owner_and_cached_goal_cannot_be_substituted(self):
        original=binding(offer(misunderstood=BeastCombatGoal(BeastGoalKind.HOLD)),values=(1,))
        with self.assertRaises((TypeError,ValueError)):
            replace(original,offer=replace(original.offer,accessible_actor_ids=('other',)))
        with self.assertRaises((TypeError,ValueError)):
            replace(original,offer=replace(original.offer,intended_order_id='another'))
        forged=deepcopy(original);object.__setattr__(forged,'goal',original.offer.combat_goal)
        from towr.domain.faith_world_models import world_source
        with self.assertRaises((TypeError,ValueError)):world_source(forged,BeastCommandBinding)
        ordinary=binding(original.offer,values=(1,1))
        with self.assertRaises((TypeError,ValueError)):
            binding(original.offer,values=(1,1),order=original.result.order)
        self.assertFalse(ordinary.result.order.complication_applied)

    def test_source_rejects_predicted_actors_unknown_zones_and_self_targets(self):
        with self.assertRaises(ValueError):
            offer(goal=BeastCombatGoal(BeastGoalKind.ATTACK,target_id='beast'))
        with self.assertRaises(ValueError):
            FaithWorldContext('gm:world',('pc','beast'),beast_orders=(offer(),))
        source=FaithWorldContext('gm:world',('pc','beast','npc'),
            beast_orders=(offer(goal=BeastCombatGoal(BeastGoalKind.LEAVE,exit=BeastCommandExit('gm:exit','absent'))),))
        with self.assertRaises(ValueError):source.validate_scene('gm:world',source.actor_ids,('near','far'))

    def test_schema_and_parser_reject_open_goal_objects_and_foreign_goal_fields(self):
        world=FaithWorldContext('gm:world',('pc','beast','npc'),beast_orders=(offer(),))
        wire=faith_world_context_document(world)
        for mutation in ('kind','extra','zone_id'):
            raw=deepcopy(wire)
            raw['beast_orders'][0]['combat_goal'][mutation]='arbitrary command'
            with self.subTest(mutation=mutation):
                with self.assertRaises(ValidationError):validate_faith_world_document(raw)
                with self.assertRaises(RangedInputError):parse_faith_world_context(raw)

    def test_unsafe_or_ununderstood_offer_does_not_create_an_accepted_combat_goal(self):
        for changes in (dict(within_understanding=False),dict(great_danger=True),dict(far_from_hunting_grounds=True)):
            with self.subTest(changes=changes):
                actual=binding(replace(offer(),**changes))
                self.assertIsNone(actual.result.accepted_order_id)
                self.assertIsNone(actual.goal)
