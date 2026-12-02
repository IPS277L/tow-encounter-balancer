"""C52: actual Portal payment, enemy Howl and source-derived arrival side."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import finish_turn
from tests.integration.test_pc_summons import invocation, priest_scene
from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import (
    FaithPortalScene, PortalActorSideFact, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation,
)
from towr.domain.faith_undead_prayer_models import PortalShapeKind, PortalSide, PortalThresholdShape
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_melee_result_models import PcMeleeStep, prepare_pc_melee_state
from towr.domain.pc_portal_prayer_models import (
    PortalMovementBudget, PortalMovementPlan, PortalRouteSegmentRequest,
    _segment_paths, execute_pc_portal_segment, pc_portal_segment_view, pc_portal_sides,
    prepare_pc_portal_effect,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_summon_registry_models import pc_creature_undead_status, pc_summon_turn_eligible
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


_OMITTED = object()


def portal_priest_scene(side, *, confirmation=_OMITTED, known_owner=True):
    source = priest_scene()
    priest = description(PrayerId.PORTALS_THRESHOLD).party[0]
    priest = replace(priest, pc=replace(priest.pc, reason=3, willpower=5))
    source = replace(source, party=(priest,),
        facts=replace(source.facts, all_opponents_close=True),
        battlefield=replace(source.battlefield, initial_range=RangedWeaponRange.CLOSE))
    initial = prepare_pc_melee_state(source)
    zone = initial.battlefield.spatial.placement_for('minion1').zone_id
    opposite = PortalSide.SECOND if side is PortalSide.FIRST else PortalSide.FIRST
    boundary = PortalThresholdShape('actual:summon-circle', 'gm:summon-circle', PortalShapeKind.CIRCLE, (zone,))
    routes = (
        PortalRouteFact('actual:cross-arrival-side', 'gm:cross-arrival-side', zone, zone,
            PortalRouteRelation.CROSSING, zone, side, opposite, 1),
        PortalRouteFact('actual:return-arrival-side', 'gm:return-arrival-side', zone, zone,
            PortalRouteRelation.CROSSING, zone, opposite, side, 1),
    )
    context = source.battlefield.faith_context
    sides = (PortalActorSideFact('gm:pc-circle-side', context.gm_confirmation_id,
        boundary.boundary_id, 'pc', zone, PortalSide.FIRST),)
    if known_owner:
        sides = (*sides, PortalActorSideFact('gm:enemy-circle-side', context.gm_confirmation_id,
            boundary.boundary_id, 'minion1', zone, side))
    portal = FaithPortalScene(context.gm_confirmation_id,
        (PortalBoundaryOffer(boundary, ('pc', 'minion1'), routes),), (), sides)
    changes = dict(portal_scene=portal)
    if confirmation is not _OMITTED:
        changes['summon_arrival_same_portal_side_confirmed'] = confirmation
    return replace(source, battlefield=replace(source.battlefield, faith_context=replace(context, **changes)))


def paid_threshold(side, **context):
    before = prepare_pc_melee_state(portal_priest_scene(side, **context))
    action = execute_pc_prayer_action(build_pc_prayer_action(before, 'pc', PrayerId.PORTALS_THRESHOLD,
        ('actual:summon-circle',)))
    proof = PcPrayerEffectProof(action, prepare_pc_portal_effect(before, action))
    return finish_turn(PcMeleeStep(before, proof).state)


class PcSummonPortalTests(TestCase):
    def test_paid_enemy_howl_arrives_on_actual_owner_side_for_both_sides_and_replays(self):
        for side in PortalSide:
            with self.subTest(side=side):
                before = paid_threshold(side, confirmation=True)
                proof = invocation(before, 'minion1')
                after = PcMeleeStep(before, proof).state
                wolf, = after.summons
                facts = pc_portal_sides(after)
                owner = next(row for row in facts if row.actor_id == 'minion1')
                arrival = next(row for row in facts if row.actor_id == wolf.source.actor_id)
                self.assertIs(owner.side, side)
                self.assertIs(arrival.side, side)
                self.assertEqual((arrival.boundary_id, arrival.zone_id), (owner.boundary_id, owner.zone_id))
                self.assertEqual(arrival.gm_confirmation_id, after.source.battlefield.faith_context.gm_confirmation_id)
                self.assertEqual(after.source, before.source)
                self.assertEqual(after.enemies, before.enemies)
                self.assertEqual(after.round_state.participants, before.round_state.participants)
                self.assertNotIn(wolf.source.actor_id, tuple(row.entity_id for row in after.round_state.participants))
                self.assertFalse(pc_summon_turn_eligible(after, wolf.source.actor_id))
                self.assertEqual(replace(deepcopy(after)), after)
                self.assertEqual(pc_portal_sides(replace(deepcopy(after))), facts)
                with self.assertRaises((TypeError, ValueError)):
                    PcMeleeStep(after, proof)
                forged = deepcopy(after)
                object.__setattr__(forged, 'summons', ())
                with self.assertRaises((TypeError, ValueError)):
                    replace(forged)

    def test_false_or_missing_same_side_confirmation_and_unknown_owner_side_reject(self):
        for options in ({}, dict(confirmation=False), dict(confirmation=True, known_owner=False)):
            with self.subTest(options=options):
                before = paid_threshold(PortalSide.FIRST, **options)
                with self.assertRaisesRegex(ValueError, 'same-side|current Portal side'):
                    invocation(before, 'minion1')
                self.assertEqual(before.summons, ())
                self.assertEqual(tuple(row.actor_id for row in pc_portal_sides(before)),
                    ('pc', 'minion1') if options.get('known_owner', True) else ('pc',))

    def test_inserted_non_undead_wolf_uses_actual_side_in_concrete_crossing_segment(self):
        for side in PortalSide:
            with self.subTest(side=side):
                before = paid_threshold(side, confirmation=True)
                after = PcMeleeStep(before, invocation(before, 'minion1')).state
                wolf, = after.summons
                actor = wolf.source.actor_id
                self.assertIs(pc_creature_undead_status(after, actor), False)
                zone = after.battlefield.spatial.placement_for(actor).zone_id
                opposite = PortalSide.SECOND if side is PortalSide.FIRST else PortalSide.FIRST
                # This exact component is a physical route phase. It grants
                # the newborn creature no current turn, free move or action.
                plan = PortalMovementPlan(actor, after.round_state, after.battlefield,
                    pc_actor_injury(after, actor).conditions, MovementSpeed.FAST, (), (), PortalMovementBudget.FORCED,
                    local_boundary_id='actual:summon-circle', local_from_side=side, local_to_side=opposite,
                    physical_path_ids=('actual:cross-arrival-side',))
                request = PortalRouteSegmentRequest('actual:wolf-portal-segment', pc_portal_segment_view(after), plan)
                paths = _segment_paths(request)
                self.assertEqual(paths[0][2][0][1].id, 'actual:cross-arrival-side')
                automatic = replace(request, plan=replace(plan,
                    budget=PortalMovementBudget.MANOEUVRE, physical_path_ids=()))
                self.assertEqual(_segment_paths(automatic)[0][2][0][1].id, 'actual:cross-arrival-side')
                result = execute_pc_portal_segment(request, SequenceRandom(()))
                self.assertFalse(result.blocked)
                self.assertEqual(result.crossings, ())
                self.assertEqual(result.test_fates, ())
                self.assertIs(next(row.side for row in result.sides if row.actor_id == actor), opposite)
                self.assertEqual(result.battlefield.spatial.free_move_used_entity_ids, ())
                self.assertNotIn('round_state', result.updates)
                reverse = replace(plan, local_from_side=opposite, local_to_side=side)
                with self.assertRaises(ValueError):
                    _segment_paths(replace(request, plan=reverse))
