"""Real enemy Tanglefoot remains mandatory after Portal and C47 movement."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.portal_mounts import mounted_portal_scene
from tests.unit.test_faith_sources import faith_talents
from tests.integration.test_pc_morr_combat import commit,finish_turn,Constant
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.faith_world_context_models import FaithWorldContext
from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_melee_result_models import (
    prepare_pc_melee_state,PcMeleeStep,pc_melee_action_id,pc_melee_round_participants,PcFateDecline,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent,prepare_pc_portal_effect,build_pc_portal_movement,execute_pc_portal_movement,
)
from towr.domain.pc_portal_dismount_models import build_pc_portal_dismount,execute_pc_portal_dismount
from towr.domain.pc_prayer_terrain_models import pc_prayer_terrain_difficult
from towr.domain.pc_terrain_models import expected_pc_terrain_traversal,PcTerrainTraversalProof
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts,DeityId
from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatTurnStartRequest
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn
from towr.rules.difficult_terrain_resolution import resolve_difficult_terrain_traversal


def ready():
    source=mounted_portal_scene(mount=CombatMount.HORSE,mind=None)
    enemy=source.enemies[0]
    priest=replace(enemy.definition.generated_components,talents=faith_talents(2,deity=DeityId.TAAL),
        faith=FaithBattleSource('gm:taal',True,0),talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
        reason=3,willpower=5,endurance=4)
    zone=source.facts.zone_id+':zone:0';vegetation=VegetatedPrayerZone('gm:actual-vegetation',zone,True)
    context=source.battlefield.faith_context
    world=FaithWorldContext(context.gm_confirmation_id,('pc','minion1'),vegetation=(vegetation,))
    context=replace(context,world=world,consciousness=(*context.consciousness,
        FaithConsciousnessFact('gm:taal-awake','minion1',True)))
    source=replace(source,enemies=(priest.participant('minion1'),),
        battlefield=replace(source.battlefield,faith_context=context))
    before=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.PORTALS_THRESHOLD,('actual:mounted-line',)))
    before=PcMeleeStep(before,PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action))).state
    enemy_turn=finish_turn(before)
    action=execute_pc_prayer_action(build_pc_prayer_action(enemy_turn,'minion1',PrayerId.TANGLEFOOT,(zone,)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,enemy_turn.battlefield)
    active=PcMeleeStep(enemy_turn,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid,vegetation))).state
    ended=finish_turn(active)
    following=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
        ended.round_state,pc_melee_round_participants(ended))))
    return commit(following,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(following,'pc')+':start',following.round_state,'pc')))


class PortalTerrainTests(TestCase):
    def exercise(self,*,dismount):
        before=ready();zone=before.battlefield.spatial.placement_for('pc').zone_id
        self.assertTrue(pc_prayer_terrain_difficult(before,'pc',zone))
        self.assertFalse(pc_prayer_terrain_difficult(before,'minion1',zone))
        label=':portal-dismount:' if dismount else ':portal-move:'
        identifier=pc_melee_action_id(before,'pc')+label+str(len(before.history))
        intent=PcPortalLocalMoveIntent(identifier+':local','pc','actual:mounted-line',zone,
            PortalSide.FIRST,PortalSide.SECOND,
            close_to_ids=('minion1',))
        proof=(execute_pc_portal_dismount(build_pc_portal_dismount(before,'pc',intent),SequenceRandom(()))
            if dismount else execute_pc_portal_movement(build_pc_portal_movement(before,intent),SequenceRandom(())))
        moved=PcMeleeStep(before,proof).state
        required=expected_pc_terrain_traversal(moved)
        self.assertIsNotNone(required)
        self.assertEqual(required.movement_index,len(before.history))
        self.assertEqual(required.crossed_zone_ids,(zone,))
        self.assertEqual(required.previous,moved.battlefield)
        self.assertEqual(required.traversal.state,proof.request.plan.previous.spatial)
        from towr.domain.pc_melee_result_models import pc_melee_action_declaration
        from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.turn_resolution import reserve_combat_action_slot
        reserved=reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(moved,'pc')+':reserve',moved.round_state,'pc',
            pc_melee_action_declaration(moved),ActionSlotGrant.STANDARD))
        with self.assertRaisesRegex(ValueError,'Difficult Terrain crossing'):
            commit(moved,reserved)
        result=resolve_difficult_terrain_traversal(required.traversal,Constant(10))
        decline=PcFateDecline('pc',required.athletics_test.id,'test',moved.source.participant('pc').fate_policy)
        completion=PcTerrainTraversalProof(required,result,decline)
        after=commit(moved,completion)
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.PRONE))
        self.assertEqual(after.participant('pc').fate,moved.participant('pc').fate)
        self.assertEqual(after.participant('pc').injury.wounds,moved.participant('pc').injury.wounds)
        self.assertEqual(after.round_state,moved.round_state)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,moved.battlefield.spatial.free_move_used_entity_ids)
        self.assertIsNone(expected_pc_terrain_traversal(after))
        with self.assertRaises((TypeError,ValueError)):commit(after,completion)
        if dismount:
            self.assertEqual(after.companions[0].snapshot,moved.companions[0].snapshot)
            self.assertFalse(after.mounts[0].mounted)
        else:
            from towr.domain.pc_mount_models import expected_pc_dismount
            forced=expected_pc_dismount(after)
            self.assertIsNotNone(forced)
            detached=commit(after,forced)
            self.assertFalse(detached.mounts[0].mounted)

    def test_paid_enemy_tanglefoot_follows_a_real_same_zone_portal_crossing(self):self.exercise(dismount=False)
    def test_paid_enemy_tanglefoot_follows_the_real_post_dismount_foot_phase(self):self.exercise(dismount=True)
