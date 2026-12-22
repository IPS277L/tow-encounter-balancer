"""Actual heard same-round Battle Howl from a successful Charge (GM VII117)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, native_document
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_battle_howl_models import (
    BATTLE_HOWL_RULE_ID, BattleHowlDeclaration, PcBattleHowlProof, PcBattleHowlEchoProof,
)
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.test_models import TestQuality
from towr.domain.turn_models import CombatSide


def battle(*,distance='medium',audible=True):
    source=magic_battle('sword',count=2,players=1,distance=distance,pc_strength=1)
    first,second=source.enemies
    priest=replace(first.definition.generated_components,
        support=NpcSupportSource('gm:ulric',battle_howl=True))
    return replace(source,enemies=(priest.participant(first.state.actor_id),second),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,
            battle_howls=(BattleHowlDeclaration(first.state.actor_id,1,(second.state.actor_id,),'gm:howl'),)),
        facts=replace(source.facts,no_ambush=False),
        music_acoustics=BattlefieldMusicAcoustics(audible))


def run(source):
    import json
    from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
    from towr.engine.pc_melee_runner import run_pc_melee_scenario
    restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
    if restored!=source:raise AssertionError('Battle Howl public source did not roundtrip')
    return tuple(pc_melee_proof_event(row.proof) for row in run_pc_melee_scenario(restored,Constant(1)).steps)


def run_observed(source):
    from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
    frames=[]
    def observe(before,proof,after):frames.append((before,pc_melee_proof_event(proof),after))
    result=run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(1),on_transition=observe)
    result.close()
    return frames


class BattleHowlNativeTests(TestCase):
    def test_successful_charge_and_actual_heard_echo(self):
        source=battle()
        priest,ally=(row.state.actor_id for row in source.enemies)
        proofs=run(source)
        howl=next(row for row in proofs if type(row) is PcBattleHowlProof)
        echo=next(row for row in proofs if type(row) is PcBattleHowlEchoProof)
        first=next(row for row in proofs if type(row) is PcAttackProof and row.request.actor_id==priest)
        second=next(row for row in proofs if type(row) is PcAttackProof and row.request.actor_id==ally)
        self.assertIsNotNone(first.request.charge_movement)
        self.assertIsNotNone(second.request.charge_movement)
        self.assertEqual(howl.attack_id,first.request.id)
        self.assertEqual(howl.listener_ids,(ally,))
        self.assertEqual(echo.howl_id,howl.id)
        self.assertEqual(echo.charge_id,second.request.charge_movement.source_request.id)
        self.assertLess(proofs.index(first),proofs.index(howl))
        self.assertLess(proofs.index(howl),proofs.index(echo))
        self.assertLess(proofs.index(echo),proofs.index(second))
        for row in (first,second):
            test=row.execution.resolution.attack.attacker_test
            self.assertEqual(BATTLE_HOWL_RULE_ID in test.trace.applied_rule_ids,row is second)
        self.assertIs(second.execution.resolution.attack.attacker_test.trace.quality,TestQuality.GLORIOUS)

    def test_no_howl_for_ordinary_close_attack(self):
        proofs=run(battle(distance='close'))
        self.assertTrue(any(type(row) is PcAttackProof for row in proofs))
        self.assertFalse(any(type(row) in (PcBattleHowlProof,PcBattleHowlEchoProof) for row in proofs))

    def test_actual_acoustic_denial(self):
        proofs=run(battle(audible=False))
        howl=next(row for row in proofs if type(row) is PcBattleHowlProof)
        self.assertEqual(howl.listener_ids,())
        self.assertFalse(any(type(row) is PcBattleHowlEchoProof for row in proofs))

    def test_actual_terrain_and_drained_override(self):
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof
        from towr.domain.pc_battle_howl_models import battle_howl_quality
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.condition_models import Condition
        source=battle()
        source=replace(source,battlefield=replace(source.battlefield,
            zone_features=(PcZoneFeatures(0,difficult_terrain=True),)))
        first,second=source.enemy_activation_order
        frames=run_observed(source)
        terrain=[(before,proof) for before,proof,_ in frames if type(proof) is PcTerrainTraversalProof]
        self.assertEqual([proof.request.actor_id for _,proof in terrain],[first,second])
        before,proof=terrain[1]
        self.assertNotIn(BATTLE_HOWL_RULE_ID,terrain[0][1].result.athletics_test_result.trace.applied_rule_ids)
        test=proof.request.athletics_test
        self.assertTrue(any(mod.rule_id==BATTLE_HOWL_RULE_ID for mod in test.quality_modifiers))
        snapshot=before.enemy(second)
        drained=replace(snapshot,state=replace(snapshot.state,injury=replace(snapshot.state.injury,
            conditions=snapshot.state.injury.conditions.with_condition(Condition.DRAINED))))
        view=MorrPhysicalView(before,{'enemies':tuple(drained if row.state.actor_id==second else row for row in before.enemies)})
        unmodified=replace(test,quality_modifiers=tuple(mod for mod in test.quality_modifiers if mod.rule_id!=BATTLE_HOWL_RULE_ID))
        self.assertEqual(battle_howl_quality(view,second,unmodified),unmodified)

    def test_swimming_is_glorious_only_on_actual_echoed_charge(self):
        from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact,WaterSwimmingTest
        from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
        source=battle()
        origin='arena:zone:1';target='arena:zone:0'
        water=WaterScene((WaterZoneFact('river','gm:river',target,True),),(
            WaterPassageFact('enter','gm:enter',origin,target,target,True,WaterSwimmingTest(1,origin)),
            WaterPassageFact('leave','gm:leave',target,origin,target,True,WaterSwimmingTest(1,target))))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        frames=run_observed(source)
        swimmers=[proof for _,row,_ in frames if type(row) is PcPortalManoeuvreProof
            for segment in row.segments for proof in segment.water_tests]
        self.assertEqual([row.request.actor_id for row in swimmers],[*source.enemy_activation_order,'pc'])
        self.assertEqual([BATTLE_HOWL_RULE_ID in row.fate.result.test.trace.applied_rule_ids for row in swimmers],
            [False,True,False])

    def test_echo_on_actual_off_turn_detachment_charge(self):
        from tests.integration.test_detachment_native import battle as detachment_battle
        from tests.support.talent_sources import paid_talent
        from towr.domain.talent_catalog import TalentId
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_detachment_models import DetachmentPermission
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        source=detachment_battle()
        a,b=source.enemies
        reflex=paid_talent(TalentId.LIGHTNING_REFLEXES)
        trooper=replace(a.definition.generated_components,initiative=5,talents=(reflex,),
            support=NpcSupportSource('gm:trooper',supporting_action=True,battle_howl=True))
        first,second=source.party
        second=replace(second,pc=replace(second.pc,initiative=5),talents=(reflex,))
        declaration=BattleHowlDeclaration(a.state.actor_id,1,(b.state.actor_id,),'gm:howl')
        source=replace(source,enemies=(trooper.participant(a.state.actor_id),b),party=(first,second),
            max_rounds=1,battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM,
                battle_howls=(declaration,)))
        frames=run_observed(source)
        before,proof,after=next((prior,row,following) for prior,row,following in frames
            if type(row) is PcImmediateStrikeProof and type(row.request.grant) is DetachmentPermission)
        echo=next(row for _,row,_ in frames if type(row) is PcBattleHowlEchoProof)
        self.assertEqual(echo.actor_id,b.state.actor_id)
        self.assertEqual(echo.charge_id,proof.request.grant.id)
        self.assertEqual(before.round_state,after.round_state)
        self.assertEqual(before.round_state.active_turn.actor_id,second.actor_id)
        self.assertIn(BATTLE_HOWL_RULE_ID,proof.execution.resolution.attack.attacker_test.trace.applied_rule_ids)
        resumed=next(row for _,row,_ in frames if type(row) is PcAttackProof and row.request.actor_id==second.actor_id)
        self.assertEqual(resumed.request.charge_reaction.request_id,proof.execution.request_id)
