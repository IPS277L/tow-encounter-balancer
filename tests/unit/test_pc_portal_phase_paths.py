"""Concrete physical paths, not Zone equality, govern each Portal phase."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.portal_mounts import mounted_portal_scene
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import PortalRouteFact,PortalRouteRelation
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_portal_prayer_models import (
    PortalMovementPlan,PortalMovementBudget,PortalRouteSegmentRequest,
    pc_portal_segment_view,execute_pc_portal_segment,prepare_pc_portal_effect,
    pc_portal_known_route_blocked,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.movement_models import MovementSpeed


def active(*,clear_detour=True,neighbor=False):
    source=mounted_portal_scene()
    field=source.battlefield;context=field.faith_context;scene=context.portal_scene
    offer=scene.boundaries[0];zone=offer.shape.zone_ids[0]
    clear=PortalRouteFact('actual:clear-detour','gm:clear-detour',zone,zone,PortalRouteRelation.CLEAR)
    if neighbor:
        destination=prepare_pc_melee_state(source).battlefield.spatial.graph.adjacent_zone_ids(zone)[0]
        from towr.domain.faith_undead_prayer_models import PortalSide
        cross=PortalRouteFact('actual:neighbor-cross','gm:neighbor-cross',zone,destination,
            PortalRouteRelation.CROSSING,zone,PortalSide.FIRST,PortalSide.SECOND,1)
        clear=PortalRouteFact('actual:neighbor-clear','gm:neighbor-clear',zone,destination,PortalRouteRelation.CLEAR)
        offer=replace(offer,routes=(*offer.routes,cross))
    scene=replace(scene,boundaries=(replace(offer,routes=(*offer.routes,*((clear,) if clear_detour else ()))),))
    source=replace(source,facts=replace(source.facts,all_opponents_close=False),
        battlefield=replace(field,initial_range=RangedWeaponRange.SHORT,
            faith_context=replace(context,portal_scene=scene)))
    state=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.PORTALS_THRESHOLD,('actual:mounted-line',)))
    return PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_portal_effect(state,action))).state


class PortalPhasePathTests(TestCase):
    def test_known_route_query_uses_the_actual_clear_alternative_instead_of_a_mindless_crossing(self):
        for detour in (False,True):
            before=active(clear_detour=detour,neighbor=True)
            zone=before.battlefield.spatial.placement_for('pc').zone_id
            destination=before.battlefield.spatial.graph.adjacent_zone_ids(zone)[0]
            self.assertEqual(pc_portal_known_route_blocked(before,'pc',(destination,)),not detour)

    def test_explicit_clear_same_zone_path_reaches_close_without_crossing_or_free_move_charge(self):
        before=active()
        plan=PortalMovementPlan('pc',before.round_state,before.battlefield,before.participant('pc').injury.conditions,
            MovementSpeed.FAST,(),('minion1',),PortalMovementBudget.MANOEUVRE,
            physical_path_ids=('actual:clear-detour',))
        result=execute_pc_portal_segment(PortalRouteSegmentRequest('actual:clear-segment',
            pc_portal_segment_view(before),plan),SequenceRandom(()))
        self.assertIs(battlefield_range(result.battlefield,'pc','minion1'),RangedWeaponRange.CLOSE)
        self.assertEqual(result.crossings,())
        self.assertEqual(result.test_fates,())
        self.assertFalse(result.blocked)
        self.assertEqual(result.battlefield.spatial.free_move_used_entity_ids,())
        self.assertNotIn('round_state',result.updates)
        self.assertEqual(replace(result),result)
        # A distinct actual path crosses the ward. The same mindless animal
        # blocks it, with no manufactured Test or Close relation.
        crossing=replace(plan,physical_path_ids=('actual:mount-path:0',))
        refused=execute_pc_portal_segment(PortalRouteSegmentRequest('actual:crossing-segment',
            pc_portal_segment_view(before),crossing),SequenceRandom(()))
        self.assertTrue(refused.blocked)
        self.assertIs(battlefield_range(refused.battlefield,'pc','minion1'),RangedWeaponRange.SHORT)
        self.assertEqual(refused.test_fates,())
        automatic=execute_pc_portal_segment(PortalRouteSegmentRequest('actual:automatic-path',
            pc_portal_segment_view(before),replace(plan,physical_path_ids=())),SequenceRandom(()))
        self.assertFalse(automatic.blocked)
        self.assertEqual(automatic.crossings,())
        self.assertIs(battlefield_range(automatic.battlefield,'pc','minion1'),RangedWeaponRange.CLOSE)
        # A forced physical trajectory is source-selected, not a voluntary
        # detour. Its conditional clear resolution is chosen only on refusal.
        forced=execute_pc_portal_segment(PortalRouteSegmentRequest('actual:forced-trajectory',
            pc_portal_segment_view(before),replace(plan,budget=PortalMovementBudget.FORCED,
                physical_path_ids=())),SequenceRandom(()))
        self.assertTrue(forced.blocked)
        self.assertEqual(forced.test_fates,())

    def test_forced_budget_and_exact_route_ids_do_not_invent_free_move_or_unknown_paths(self):
        before=active()
        plan=PortalMovementPlan('pc',before.round_state,before.battlefield,before.participant('pc').injury.conditions,
            MovementSpeed.FAST,(),(),PortalMovementBudget.FORCED,
            physical_path_ids=('actual:clear-detour',))
        actual=execute_pc_portal_segment(PortalRouteSegmentRequest('actual:forced-segment',
            pc_portal_segment_view(before),plan),SequenceRandom(()))
        self.assertEqual(actual.battlefield,before.battlefield)
        with self.assertRaisesRegex(ValueError,'actual GM path'):
            execute_pc_portal_segment(PortalRouteSegmentRequest('actual:unknown',pc_portal_segment_view(before),
                replace(plan,physical_path_ids=('missing',))),SequenceRandom(()))
        with self.assertRaises(ValueError):replace(plan,physical_path_ids=('first','second'))
