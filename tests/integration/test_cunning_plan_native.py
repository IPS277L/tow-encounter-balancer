"""One spoken Goblin signal causes actual legal immediate Give Ground (GM VII164)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle,native_document
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_cunning_plan_models import (
    CunningPlanDeclaration,PcCunningPlanSignalProof,PcCunningPlanRetreatProof,
)
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.turn_models import CombatSide


def battle(*,audible=True,range='medium',zone='arena:zone:1'):
    source=magic_battle('sword',count=3,players=1,rounds=1,distance=range,pc_strength=1)
    first,second,other=source.enemies
    boss=replace(first.definition.generated_components,
        support=NpcSupportSource('gm:boss',goblin=True,cunning_plan=True))
    goblin=replace(second.definition.generated_components,
        support=NpcSupportSource('gm:goblin',goblin=True))
    declaration=CunningPlanDeclaration(first.state.actor_id,1,zone,'gm:plan')
    return replace(source,enemies=(boss.participant(first.state.actor_id),goblin.participant(second.state.actor_id),other),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,cunning_plans=(declaration,)),
        facts=replace(source.facts,no_ambush=False),music_acoustics=BattlefieldMusicAcoustics(audible))


def run(source):
    from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
    frames=[]
    def observe(before,proof,after):frames.append((before,pc_melee_proof_event(proof),after))
    result=run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(1),on_transition=observe)
    result.close()
    return frames


class CunningPlanNativeTests(TestCase):
    def test_signal_and_both_goblins_give_ground_then_keep_ordinary_actions(self):
        import json
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        source=battle()
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        frames=run(restored)
        boss,goblin,other=source.enemy_activation_order
        signals=[proof for _,proof,_ in frames if type(proof) is PcCunningPlanSignalProof]
        self.assertEqual(len(signals),1)
        signal=signals[0]
        self.assertEqual(signal.recipient_ids,(boss,goblin))
        retreats=[frame for frame in frames if type(frame[1]) is PcCunningPlanRetreatProof]
        self.assertEqual([proof.actor_id for _,proof,_ in retreats],[boss,goblin])
        for before,proof,after in retreats:
            self.assertEqual(proof.nearest_enemy_id,'pc')
            self.assertIsNotNone(proof.give_ground_result)
            self.assertEqual(proof.give_ground_result.destination_zone_id,'arena:zone:2')
            self.assertEqual(before.round_state,after.round_state)
            self.assertEqual(before.battlefield.spatial.free_move_used_entity_ids,
                after.battlefield.spatial.free_move_used_entity_ids)
            self.assertIn(proof.actor_id,after.battlefield.spatial.gave_ground_entity_ids)
            self.assertNotIn(other,after.battlefield.spatial.gave_ground_entity_ids)
        from towr.domain.pc_melee_result_models import PcAttackProof
        self.assertTrue(any(type(row) is PcAttackProof and row.request.actor_id==goblin for _,row,_ in frames))
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        before,proof,after=retreats[0]
        with self.assertRaises((TypeError,ValueError)):
            complete_pc_melee_step(before,retreats[1][1])
        with self.assertRaises((TypeError,ValueError)):
            complete_pc_melee_step(after,proof)
        with self.assertRaises((TypeError,ValueError)):
            complete_pc_melee_step(before,signal)
        # A cold observer cannot skip the pop-up movement to an ordinary slot.
        from towr.domain.turn_models import CombatActionSlotResult
        reserve=next(row for _,row,_ in frames if type(row) is CombatActionSlotResult)
        with self.assertRaises((TypeError,ValueError)):
            complete_pc_melee_step(before,reserve)

    def test_unheard_ally_does_not_retreat(self):
        frames=run(battle(audible=False))
        signal=next(row for _,row,_ in frames if type(row) is PcCunningPlanSignalProof)
        self.assertEqual(signal.recipient_ids,(signal.actor_id,))
        retreats=[row for _,row,_ in frames if type(row) is PcCunningPlanRetreatProof]
        self.assertEqual(tuple(row.actor_id for row in retreats),(signal.actor_id,))

    def test_blocked_ground_is_attempt_only_without_replacement_wound(self):
        from towr.domain.pc_scene_feature_models import PcPhysicalObstacle
        source=battle()
        source=replace(source,battlefield=replace(source.battlefield,
            physical_obstacles=(PcPhysicalObstacle('wall',1,2,1,'gm:wall'),)))
        frames=run(source)
        retreats=[frame for frame in frames if type(frame[1]) is PcCunningPlanRetreatProof]
        self.assertEqual(len(retreats),2)
        for before,proof,after in retreats:
            self.assertEqual(proof.nearest_enemy_id,'pc')
            self.assertIsNone(proof.segment)
            self.assertIsNone(proof.give_ground_result)
            self.assertEqual(before.battlefield,after.battlefield)
            self.assertEqual(before.round_state,after.round_state)
            self.assertEqual(before.enemies,after.enemies)

    def test_actual_water_crossing_can_refuse_retreat_without_fictitious_price(self):
        from towr.domain.pc_cunning_plan_models import expected_cunning_plan_signal,execute_pc_cunning_plan_retreat
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,pc_melee_action_id
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact,WaterSwimmingTest
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        from towr.rules.turn_resolution import start_combat_turn
        source=battle()
        origin='arena:zone:1';target='arena:zone:2'
        water=WaterScene((WaterZoneFact('river','gm:river',target,True),),(
            WaterPassageFact('enter','gm:enter',origin,target,target,True,WaterSwimmingTest(1,origin)),))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        state=prepare_pc_melee_state(source)
        actor=source.enemy_activation_order[0]
        start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',state.round_state,actor))
        state=complete_pc_melee_step(state,start).state
        state=complete_pc_melee_step(state,expected_cunning_plan_signal(state)).state
        for value in (1,10):
            proof=execute_pc_cunning_plan_retreat(state,Constant(value))
            receipt,=proof.segment.water_tests
            self.assertEqual(receipt.passed,value==1)
            self.assertEqual(proof.give_ground_result is not None,value==1)
            after=complete_pc_melee_step(state,proof).state
            self.assertEqual(after.round_state,state.round_state)
            self.assertEqual(after.battlefield.spatial.placement_for(actor).zone_id,target if value==1 else origin)
            self.assertEqual(after.enemy(actor).state.injury.wounds,state.enemy(actor).state.injury.wounds)
