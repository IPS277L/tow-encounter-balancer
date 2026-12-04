"""Only unambiguous PG77 eligibility; actual K1 retreat and no activation."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.talent_sources import paid_talent, free_talent
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.resolution_models import GiveGroundRequest, GiveGroundResolutionRequest
from towr.domain.spatial_models import SpatialBattleState, SpatialEntityPlacement, ZoneConnection, ZoneGraph
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_interceptor_models import InterceptorEligibility, interceptor_eligible
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.turn_models import CombatSide
from towr.rules.spatial_resolution import resolve_give_ground


PLAYERS = CombatSide.PLAYERS_AND_ALLIES
OPPOSITION = CombatSide.OPPOSITION


def source(*, actor_zone='a', target_side=OPPOSITION, round_number=1):
    before = SpatialBattleState(ZoneGraph(('a', 'b', 'c'),
        (ZoneConnection('a', 'b'), ZoneConnection('b', 'c'))), (
            SpatialEntityPlacement('interceptor', PLAYERS.value, actor_zone),
            SpatialEntityPlacement('retreater', target_side.value, 'a'),
            SpatialEntityPlacement('other-enemy', OPPOSITION.value, actor_zone)),
        round_number=round_number)
    ground = resolve_give_ground(GiveGroundResolutionRequest(GiveGroundRequest('actual:impact'),
        before, 'retreater', 'b', ConditionState()))
    return InterceptorEligibility('interceptor', PLAYERS, target_side, round_number,
        paid_talent(TalentId.INTERCEPTOR), TalentOwnerFacts(agility=5), ConditionState(),
        ground, False)


class InterceptorEligibilityTests(TestCase):
    def test_completed_enemy_retreat_into_or_out_of_actual_actor_zone_qualifies(self):
        for zone in ('a', 'b'):
            with self.subTest(zone=zone):
                context = source(actor_zone=zone)
                self.assertTrue(interceptor_eligible(context))
                self.assertEqual(context.actor_zone_id, zone)
                self.assertEqual(context.target_id, 'retreater')
                self.assertEqual(context.give_ground.state.placement_for('retreater').zone_id, 'b')
                self.assertEqual(context.give_ground.state.gave_ground_entity_ids, ('retreater',))

    def test_unrelated_zone_and_friendly_retreat_do_not_qualify(self):
        self.assertFalse(interceptor_eligible(source(actor_zone='c')))
        self.assertFalse(interceptor_eligible(source(target_side=PLAYERS)))

    def test_staggered_or_any_actual_close_enemy_blocks_eligibility(self):
        context = source()
        self.assertFalse(interceptor_eligible(replace(context,
            actor_conditions=ConditionState(frozenset((Condition.STAGGERED,))))))
        for enemy in ('retreater', 'other-enemy'):
            with self.subTest(enemy=enemy):
                self.assertFalse(interceptor_eligible(replace(context, close_enemy_ids=(enemy,))))
        # These are not additional PG77 eligibility prohibitions. Actual move
        # and attack capabilities will be checked by the later native owner.
        for condition in (Condition.PRONE, Condition.DRAINED, Condition.BLINDED):
            self.assertTrue(interceptor_eligible(replace(context,
                actor_conditions=ConditionState(frozenset((condition,))))))

    def test_once_round_is_checked_without_spending_or_changing_the_actual_receipt(self):
        context = source(round_number=2)
        before = deepcopy(context.give_ground)
        self.assertTrue(interceptor_eligible(context))
        self.assertTrue(interceptor_eligible(deepcopy(context)))
        self.assertEqual(context.give_ground, before)
        self.assertFalse(context.used_in_round)
        self.assertFalse(interceptor_eligible(replace(context, used_in_round=True)))
        with self.assertRaises(ValueError):
            replace(context, round_number=3)

    def test_paid_requirements_and_real_creation_free_waiver_are_preserved(self):
        context = source()
        with self.assertRaises(ValueError):
            replace(context, owner_facts=TalentOwnerFacts(agility=4))
        free = replace(context, talent=free_talent(TalentId.INTERCEPTOR),
            owner_facts=TalentOwnerFacts(agility=1))
        self.assertTrue(interceptor_eligible(free))
        self.assertEqual(free.talent, free_talent(TalentId.INTERCEPTOR))
        with self.assertRaises(ValueError):
            replace(context, talent=free_talent(TalentId.IRON_GUT))

    def test_selected_or_illegal_retreat_cannot_masquerade_as_completed_movement(self):
        context = source()
        with self.assertRaises(ValueError):
            replace(context, give_ground=replace(context.give_ground, source_request=None))
        forged = deepcopy(context.give_ground)
        object.__setattr__(forged.source_request, 'crosses_obstacle', True)
        with self.assertRaises(ValueError):
            replace(context, give_ground=forged)

    def test_forged_current_side_actor_and_close_witnesses_are_rejected(self):
        context = source()
        for changes in (dict(actor_side=OPPOSITION), dict(target_side=PLAYERS),
                dict(actor_id='missing'), dict(actor_id='retreater'),
                dict(close_enemy_ids=('missing',)), dict(close_enemy_ids=('interceptor',)),
                dict(close_enemy_ids=('other-enemy', 'other-enemy'))):
            with self.subTest(changes=changes), self.assertRaises((ValueError, KeyError)):
                replace(context, **changes)
        for changes in (dict(round_number=True), dict(used_in_round=1),
                dict(actor_side=PLAYERS.value), dict(close_enemy_ids=['other-enemy'])):
            with self.subTest(changes=changes), self.assertRaises(TypeError):
                replace(context, **changes)

    def test_cold_poisoned_body_talent_and_cached_result_cannot_be_readmitted(self):
        context = source()
        for poison in ('body', 'talent', 'eligible', 'integer-alias'):
            forged = deepcopy(context)
            if poison == 'body':
                object.__setattr__(forged, 'actor_conditions', ConditionState(frozenset((Condition.STAGGERED,))))
            elif poison == 'talent':
                object.__setattr__(forged.talent, 'id', TalentId.HOLD_THE_LINE)
            elif poison == 'eligible':
                object.__setattr__(forged, 'eligible', False)
            else:
                object.__setattr__(forged, 'eligible', 1)
            with self.subTest(poison=poison), self.assertRaises((ValueError, TypeError)):
                interceptor_eligible(forged)


class InterceptorObservationTests(TestCase):
    def test_interception_has_its_own_round_capacity_without_an_ordinary_action(self):
        from tests.support.pc_tactics_fixtures import automatic_source
        from towr.simulation.pc_immediate_attack_statistics import (
            PcImmediateAttackCount,immediate_attack_count_actors,validate_immediate_attack_counts,
        )
        scenario=automatic_source(pc_count=1)
        member=replace(scenario.party[0],pc=replace(scenario.party[0].pc,agility=5),
            talents=(paid_talent(TalentId.INTERCEPTOR),))
        scenario=replace(scenario,party=(member,))
        self.assertEqual(immediate_attack_count_actors(scenario),('pc1',))
        validate_immediate_attack_counts((PcImmediateAttackCount('pc1',1),),scenario,started_rounds=1,actions=0)
        with self.assertRaises(ValueError):
            validate_immediate_attack_counts((PcImmediateAttackCount('pc1',2),),scenario,started_rounds=1,actions=0)
        member=replace(member,pc=replace(member.pc,brawn=4,strength=5),
            talents=(*member.talents,paid_talent(TalentId.BASH_ATTACK)))
        scenario=replace(scenario,party=(member,))
        with self.assertRaises(ValueError):
            validate_immediate_attack_counts((PcImmediateAttackCount('pc1',2),),scenario,started_rounds=1,actions=0)
        validate_immediate_attack_counts((PcImmediateAttackCount('pc1',2),),scenario,started_rounds=1,actions=1)
