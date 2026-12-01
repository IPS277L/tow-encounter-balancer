"""C47 applies a real threshold to rider and attached animal separately."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.portal_mounts import mounted_portal_scene
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_undead_prayer_models import UndeadMind,PortalSide
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent,prepare_pc_portal_effect,build_pc_portal_movement,execute_pc_portal_movement,
    pc_portal_histories,pc_portal_drained_conditions,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_mount_models import CombatMount


def active(**kwargs):
    before=prepare_pc_melee_state(mounted_portal_scene(**kwargs))
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.PORTALS_THRESHOLD,('actual:mounted-line',)))
    return PcMeleeStep(before,PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action))).state


def cross(before,*,reverse=False,dice=()):
    identifier=pc_melee_action_id(before,'pc')+':portal-move:'+str(len(before.history))
    zone=before.battlefield.spatial.placement_for('pc').zone_id
    intent=PcPortalLocalMoveIntent(identifier+':local','pc','actual:mounted-line',zone,
        PortalSide.SECOND if reverse else PortalSide.FIRST,
        PortalSide.FIRST if reverse else PortalSide.SECOND,close_to_ids=('minion1',))
    proof=execute_pc_portal_movement(build_pc_portal_movement(before,intent),SequenceRandom(dice))
    return PcMeleeStep(before,proof).state,proof


class PortalMountedTests(TestCase):
    def test_return_and_shared_dawn_remove_only_the_mounts_actual_portal_source(self):
        from tests.integration.test_pc_world_prayers import next_pc_round,miss_turn
        from tests.integration.test_pc_morr_combat import commit,finish_turn
        from tests.integration.test_pc_deferred_tears import boundary
        from towr.domain.faith_healing_prayer_models import FaithHealingMoment
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.rules.turn_resolution import start_combat_turn
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
        before=active(mind=UndeadMind.SENTIENT)
        crossed,_=cross(before,dice=(1,1,10,10,10))
        following=next_pc_round(crossed)
        ready=commit(following,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(following,'pc')+':start',following.round_state,'pc')))
        returned,proof=cross(ready,reverse=True,dice=(1,1,10,10,10))
        self.assertEqual(pc_portal_histories(returned)[0].drained_causes,())
        self.assertFalse(pc_actor_injury(returned,'pc:mount').conditions.has(Condition.DRAINED))
        self.assertNotIn(Condition.DRAINED,pc_prayer_ongoing_conditions(returned,'pc:mount'))
        self.assertEqual(pc_actor_injury(returned,'pc:mount').wounds,pc_actor_injury(before,'pc:mount').wounds)
        # A fresh execution from the earlier real prefix is an independent
        # history, never a reset of this animal inside the returned battle.
        ended=miss_turn(finish_turn(crossed))
        dawn=boundary(ended,'actual:mounted-dawn',FaithHealingMoment.DAWN)
        expired=PcMeleeStep(ended,dawn).state
        self.assertFalse(pc_portal_histories(expired)[0].active)
        self.assertEqual(pc_portal_drained_conditions(expired,'pc:mount'),frozenset())
        self.assertFalse(pc_actor_injury(expired,'pc:mount').conditions.has(Condition.DRAINED))
        self.assertNotIn(Condition.DRAINED,pc_prayer_ongoing_conditions(expired,'pc:mount'))
        self.assertEqual(pc_actor_injury(expired,'pc:mount').wounds,pc_actor_injury(ended,'pc:mount').wounds)
        self.assertTrue(expired.mounts[0].mounted)
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in expired.round_state.participants))

    def test_actual_ground_dismount_leaves_the_mindless_animal_before_the_threshold(self):
        from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount,execute_pc_portal_dismount
        from towr.domain.pc_actor_models import pc_companion_turn_eligible
        before=active()
        identifier=pc_melee_action_id(before,'pc')+':portal-dismount:'+str(len(before.history))
        zone=before.battlefield.spatial.placement_for('pc').zone_id
        intent=PcPortalLocalMoveIntent(identifier+':local','pc','actual:mounted-line',zone,
            PortalSide.FIRST,PortalSide.SECOND,close_to_ids=('minion1',))
        request=build_pc_portal_dismount(before,'pc',intent)
        proof=execute_pc_portal_dismount(request,SequenceRandom(()))
        after=PcMeleeStep(before,proof).state
        self.assertFalse(after.mounts[0].mounted)
        self.assertFalse(proof.result.blocked)
        self.assertEqual(proof.result.crossings,())
        self.assertEqual(proof.result.test_fates,())
        self.assertEqual(after.companions[0].snapshot,before.companions[0].snapshot)
        self.assertEqual(after.battlefield.spatial.placement_for('pc:mount').zone_id,zone)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in after.round_state.participants))
        self.assertFalse(pc_companion_turn_eligible(after,'pc:mount'))
        sides={(fact.actor_id,fact.side) for fact in proof.result.sides}
        self.assertIn(('pc',PortalSide.SECOND),sides)
        self.assertIn(('pc:mount',PortalSide.FIRST),sides)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(replace(deepcopy(after)),after)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)
        from tests.integration.test_pc_world_prayers import next_pc_round,miss_turn
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.pc_melee_result_models import pc_melee_next_actor
        from towr.domain.pc_companion_turn_models import expected_companion_wait
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_allows_outnumbering
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.rules.turn_resolution import start_combat_turn
        next_round=next_pc_round(after)
        self.assertTrue(pc_companion_turn_eligible(next_round,'pc:mount'))
        self.assertIn('pc:mount',tuple(row.entity_id for row in next_round.round_state.participants))
        self.assertFalse(pc_battlefield_allows_outnumbering(next_round,'pc'))
        while pc_melee_next_actor(next_round)!='pc:mount':
            self.assertIn(pc_melee_next_actor(next_round),('pc','minion1'))
            next_round=miss_turn(next_round)
        waiting=commit(next_round,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(next_round,'pc:mount')+':start',next_round.round_state,'pc:mount')))
        actual=waiting.companions[0].snapshot
        identifier=pc_melee_action_id(waiting,'pc:mount')+':portal-move:'+str(len(waiting.history))
        animal_intent=PcPortalLocalMoveIntent(identifier+':local','pc:mount','actual:mounted-line',zone,
            PortalSide.FIRST,PortalSide.SECOND)
        with self.assertRaisesRegex(ValueError,'passive companion policy'):
            build_pc_portal_movement(waiting,animal_intent)
        waited=commit(waiting,expected_companion_wait(waiting))
        self.assertEqual(waited.companions[0].snapshot,actual)
        self.assertIn('pc:mount',waited.round_state.completed_turn_entity_ids)

    def test_a_failed_foot_permission_does_not_undo_the_real_dismount_or_its_one_move(self):
        from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount,execute_pc_portal_dismount
        before=active(rider_undead=True)
        identifier=pc_melee_action_id(before,'pc')+':portal-dismount:'+str(len(before.history))
        zone=before.battlefield.spatial.placement_for('pc').zone_id
        intent=PcPortalLocalMoveIntent(identifier+':local','pc','actual:mounted-line',zone,
            PortalSide.FIRST,PortalSide.SECOND,close_to_ids=('minion1',))
        proof=execute_pc_portal_dismount(build_pc_portal_dismount(before,'pc',intent),
            SequenceRandom((10,10,10,1,1,1)))
        after=PcMeleeStep(before,proof).state
        self.assertTrue(proof.result.blocked)
        self.assertFalse(after.mounts[0].mounted)
        self.assertEqual(proof.result.battlefield.spatial.free_move_used_entity_ids,())
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertEqual(after.companions[0].snapshot,before.companions[0].snapshot)
        self.assertEqual(after.companions[0].retained_since_round,1)
        self.assertEqual(pc_portal_histories(after)[0].drained_causes,())
        self.assertTrue(all(fact.side is PortalSide.FIRST for fact in proof.result.sides))
    def test_mindless_attached_animal_blocks_the_living_rider_without_a_new_entity_or_test(self):
        before=active()
        after,proof=cross(before)
        self.assertTrue(proof.result.blocked)
        self.assertEqual(len(proof.result.crossings),1)
        self.assertEqual(proof.result.crossings[0].request.creature.actor_id,'pc:mount')
        self.assertIsNotNone(proof.result.crossings[0].request.attached_subject)
        self.assertEqual(proof.result.test_fates,())
        self.assertEqual(after.battlefield,before.battlefield)
        self.assertEqual(after.round_state,before.round_state)
        self.assertEqual(after.party,before.party)
        self.assertEqual(after.companions,before.companions)
        self.assertTrue(after.mounts[0].mounted)
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in after.battlefield.spatial.placements))
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in after.round_state.participants))
        self.assertEqual(replace(deepcopy(after)),after)

    def test_sentient_attached_animal_uses_its_own_willpower_and_drained_without_rider_fate(self):
        before=active(mind=UndeadMind.SENTIENT)
        after,proof=cross(before,dice=(1,1,10,10,10))
        actual=proof.result.crossings[0]
        self.assertEqual(actual.creature_test.source.actor_id,'pc:mount')
        self.assertEqual(actual.creature_test.source.test.profile.base_dice,2)
        self.assertEqual(actual.creature_test.source.test.profile.threshold,3)
        self.assertTrue(pc_actor_injury(after,'pc:mount').conditions.has(Condition.DRAINED))
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertIsNone(proof.result.test_fates[0].glorious)
        self.assertIsNone(proof.result.test_fates[0].decline)
        self.assertEqual(pc_actor_injury(after,'pc:mount').wounds,pc_actor_injury(before,'pc:mount').wounds)
        self.assertEqual(after.battlefield.spatial.placements,before.battlefield.spatial.placements)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertNotIn('pc:mount',tuple(row.entity_id for row in after.round_state.participants))
        self.assertEqual(tuple(cause.actor_id for cause in pc_portal_histories(after)[0].drained_causes),('pc:mount',))
        self.assertEqual(replace(deepcopy(after)),after)

    def test_two_undead_bodies_keep_separate_checks_and_sources_on_one_shared_crossing(self):
        before=active(mind=UndeadMind.SENTIENT,rider_undead=True)
        after,proof=cross(before,dice=(1,1,1,10,10,10,1,1,10,10,10))
        self.assertEqual(tuple(row.request.creature.actor_id for row in proof.result.crossings),('pc','pc:mount'))
        self.assertEqual(len(proof.result.test_fates),4)
        for actor in ('pc','pc:mount'):
            self.assertTrue(pc_actor_injury(after,actor).conditions.has(Condition.DRAINED))
            self.assertEqual(pc_portal_drained_conditions(after,actor),frozenset((Condition.DRAINED,)))
        self.assertEqual(tuple(cause.actor_id for cause in pc_portal_histories(after)[0].drained_causes),('pc','pc:mount'))
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertEqual(after.participant('pc').injury.wounds,before.participant('pc').injury.wounds)
        self.assertEqual(pc_actor_injury(after,'pc:mount').wounds,pc_actor_injury(before,'pc:mount').wounds)

    def test_complete_book_horse_source_proves_living_without_fabricating_a_gm_mind(self):
        before=active(mount=CombatMount.HORSE,mind=None)
        after,proof=cross(before)
        self.assertFalse(proof.result.blocked)
        self.assertEqual(proof.result.crossings,())
        self.assertEqual(proof.result.test_fates,())
        self.assertEqual(after.companions,before.companions)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
