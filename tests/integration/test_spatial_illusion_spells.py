"""Actual spatial Illusions through the native and prepared battle owners."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import magic_battle, native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_battlefield_movement_models import battlefield_path_available
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.pc_scene_feature_models import scene_attack_visibility, scene_sight_clear
from towr.domain.pc_spatial_illusion_models import (
    BEAST, BEAST_RULE_ID, COLUMN, COLUMN_RULE_ID, BeastSceneAction, PcCrystalColumn, PcCrystalColumnCrossing,
    PcShimmeringBeast, PcShimmeringBeastAction,
    PcShimmeringBeastProof, ShimmeringBeastSize, live_columns, live_shimmering_beasts,
)
from towr.domain.test_models import QualityModifier, Skill, TestQuality
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


ENEMY = 'generated-npc:1'


def column_source(**facts):
    return scenario_for(command_for(COLUMN,count=1,crystal_columns=[
        dict(caster_id='pc',first_zone=0,second_zone=1,gm_confirmation_id='gm:column',**facts)]))


def beast_source(kind, *, size='human_sized'):
    return scenario_for(command_for(BEAST,count=1,shimmering_beasts=[
        dict(caster_id='pc',zone=1,size=size,appearance='wolf',gm_confirmation_id='gm:beast')],
        shimmering_beast_actions=[
            dict(caster_id='pc',actor_id=ENEMY,round_number=1,kind=kind,gm_confirmation_id='gm:reaction')]))


class SpatialIllusionTests(PcPreparedAssertions, TestCase):
    def test_column_distinguishes_crossing_sight_and_declared_shot(self):
        for facts in ({}, dict(informed_actor_ids=[ENEMY],known_shots=[[ENEMY,'pc']])):
            with self.subTest(facts=facts):
                source = column_source(**facts)
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                self.assertEqual(restored,source)
                battle = run_pc_melee_scenario(restored,Constant(1))
                cast, = completed_casting_proofs(battle.state.history)
                step = next(step for step in battle.steps if getattr(step.proof,'casting',None) == cast)
                state = step.state
                field = state.battlefield
                home = field.spatial.placement_for('pc').zone_id
                far = field.spatial.placement_for(ENEMY).zone_id
                self.assertTrue(battlefield_path_available(state,'pc',(far,)))
                self.assertEqual(battlefield_path_available(state,ENEMY,(home,)),bool(facts))
                self.assertFalse(scene_sight_clear(state,ENEMY,'pc'))
                visibility = scene_attack_visibility(state,ENEMY,'pc',Skill.SHOOTING)
                self.assertFalse(visibility.visible)
                self.assertEqual(visibility.column_blocks_attack,not facts)
                self.assertTrue(live_columns(state))
                self.assert_same(source,factory=lambda seed:Constant(1))

    def test_actual_charge_by_caster_removes_column_before_attack(self):
        source = replace(column_source(),max_rounds=2)
        battle = run_pc_melee_scenario(source,Constant(1))
        crossing, = [step for step in battle.steps if type(step.proof) is PcCrystalColumnCrossing]
        self.assertTrue(live_columns(crossing.source))
        self.assertFalse(live_columns(crossing.state))
        self.assertEqual(crossing.proof.movement_index,len(crossing.source.history)-1)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(crossing.source,replace(crossing.proof,movement_index=0))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_actual_crossbow_shot_through_column_requires_known_position_and_is_grim(self):
        source = magic_battle('crossbow',distance='long')
        npc = mage(champion=True)
        npc = replace(npc,willpower=10,wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=(COLUMN,)))
        for known in ((),(('pc',ENEMY),)):
            with self.subTest(known=known):
                scene = replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,crystal_columns=(
                    PcCrystalColumn(ENEMY,0,1,'gm:column',known_shots=known),))
                battle_source = replace(source,battlefield=scene,facts=replace(source.facts,no_ambush=False),
                    enemies=(npc.participant(ENEMY),))
                battle = run_pc_melee_scenario(battle_source,Constant(1))
                attacks = [step.proof for step in battle.steps if type(step.proof) is PcAttackProof]
                self.assertEqual(len(attacks),int(bool(known)))
                if known:
                    test = attacks[0].request.kernel_request.attack.attacker_test
                    self.assertIn(QualityModifier(COLUMN_RULE_ID,TestQuality.GRIM),test.quality_modifiers)

    def test_beast_sizes_and_actual_awareness_gate(self):
        for size in ShimmeringBeastSize:
            with self.subTest(size=size):
                source = beast_source('inspect',size=size.value)
                enemy, = source.enemies
                npc = replace(enemy.definition.generated_components,initiative=4,awareness=5)
                member, = source.party
                member = replace(member,pc=replace(member.pc,reason=4),talent_facts=None)
                scene = source.battlefield
                scene = replace(scene,shimmering_beast_actions=(*scene.shimmering_beast_actions,
                    PcShimmeringBeastAction('pc',ENEMY,1,BeastSceneAction.ATTACK,'gm:attack')))
                restored = replace(source,party=(member,),enemies=(npc.participant(ENEMY),),battlefield=scene)
                battle = run_pc_melee_scenario(restored,Constant(1))
                cast, = completed_casting_proofs(battle.state.history)
                self.assertIs(cast.spell_id,BEAST)
                self.assertEqual(cast.ongoing_origin.instance.preflight.definition.casting_value,size.casting_value)
                check, = [step for step in battle.steps if type(step.proof) is PcShimmeringBeastProof]
                beast, = live_shimmering_beasts(check.state)
                self.assertIn(ENEMY,beast.recognized_by)
                self.assertGreaterEqual(check.proof.result.effective_successes,beast.potency)
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(check.source,replace(check.proof,zone_id='fake:zone'))

    def test_beast_takes_actual_melee_action_without_spawning_a_combatant(self):
        source = beast_source('attack')
        battle = run_pc_melee_scenario(source,Constant(1))
        attack, = [step for step in battle.steps if type(step.proof) is PcShimmeringBeastProof]
        self.assertIs(attack.proof.offer.kind,BeastSceneAction.ATTACK)
        self.assertEqual(attack.state.round_state.active_turn.action_slots[-1].execution,attack.proof.receipt)
        self.assertEqual(attack.state.live_enemies,attack.source.live_enemies)
        self.assertEqual(attack.state.party,attack.source.party)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(attack.source,replace(attack.proof,receipt=None))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_beast_moves_and_failed_inspection_leaves_the_declared_attack_available(self):
        source = beast_source('inspect')
        scene = source.battlefield
        source = replace(source,battlefield=replace(scene,shimmering_beasts=(
            replace(scene.shimmering_beasts[0],zone=0),),shimmering_beast_actions=(
                *scene.shimmering_beast_actions,PcShimmeringBeastAction('pc','pc',1,BeastSceneAction.MOVE,'gm:move',1),
                PcShimmeringBeastAction('pc',ENEMY,1,BeastSceneAction.ATTACK,'gm:attack'))))
        battle = run_pc_melee_scenario(source,PrefixDice((1,1,1)))
        move, inspect, attack = [step for step in battle.steps if type(step.proof) is PcShimmeringBeastProof]
        self.assertNotEqual(move.proof.beast.zone_id,move.proof.zone_id)
        self.assertEqual(attack.proof.zone_id,move.proof.zone_id)
        self.assertLess(inspect.proof.result.effective_successes,inspect.proof.beast.potency)
        self.assertIsNotNone(attack.proof.receipt)

    def test_npc_cast_and_pc_shot_spend_a_loaded_crossbow(self):
        source = magic_battle('crossbow',distance='long')
        npc = mage(champion=True)
        npc = replace(npc,willpower=10,wizard=replace(npc.wizard,lores=('illusion',),memorised_spells=(BEAST,)))
        scene = replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,shimmering_beasts=(
            PcShimmeringBeast(ENEMY,1,ShimmeringBeastSize.HUMAN_SIZED,'wolf','gm:beast'),),
            shimmering_beast_actions=(PcShimmeringBeastAction(ENEMY,'pc',1,BeastSceneAction.ATTACK,'gm:shot'),))
        source = replace(source, battlefield=scene,facts=replace(source.facts,no_ambush=False),
            enemies=(npc.participant(ENEMY),))
        battle = run_pc_melee_scenario(source,Constant(1))
        attack, = [step for step in battle.steps if type(step.proof) is PcShimmeringBeastProof]
        self.assertEqual(attack.proof.actor_id,'pc')
        self.assertTrue(attack.proof.previous_reload.loaded)
        self.assertFalse(attack.proof.reload.loaded)
        self.assertEqual(attack.state.enemies,attack.source.enemies)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_beast_ends_at_actual_victory(self):
        source = scenario_for(command_for(BEAST,count=1,allies=1,initial_range='close',shimmering_beasts=[
            dict(caster_id='pc',zone=0,size='human_sized',appearance='wolf',gm_confirmation_id='gm:wolf')]))
        caster,ally = source.party
        ally = replace(ally,pc=replace(ally.pc,strength=8,weapon_skill=8,melee=9),talent_facts=None)
        npc = replace(source.enemies[0].definition.generated_components,
            toughness=1,agility=1,defence=2,talents=(),talent_facts=None)
        battle = run_pc_melee_scenario(replace(source,party=(caster,ally),enemies=(npc.participant(ENEMY),)),Constant(1))
        end = battle.steps[-1]
        self.assertTrue(live_shimmering_beasts(end.source))
        self.assertFalse(live_shimmering_beasts(end.state))

    def test_wizard_inspects_the_beast_with_glorious_awareness(self):
        source = beast_source('inspect')
        npc = mage(champion=True)
        npc = replace(npc,initiative=4,awareness=5,wizard=replace(npc.wizard,memorised_spells=()))
        battle = run_pc_melee_scenario(replace(source,enemies=(npc.participant(ENEMY),)),Constant(1))
        proof, = [step.proof for step in battle.steps if type(step.proof) is PcShimmeringBeastProof]
        self.assertIn(QualityModifier(BEAST_RULE_ID,TestQuality.GLORIOUS),proof.test.quality_modifiers)
        self.assertIsNone(proof.glorious)

    def test_incidental_inspection_precedes_npc_equipping_its_weapon(self):
        from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof

        source = beast_source('inspect')
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,strength=8,weapon_skill=8,melee=9),talent_facts=None)
        npc = replace(source.enemies[0].definition.generated_components,
            toughness=1,agility=1,defence=2,talents=(),talent_facts=None)
        battle = run_pc_melee_scenario(replace(source,party=(caster,),enemies=(npc.participant(ENEMY),)),Constant(1))
        inspect = next(i for i,step in enumerate(battle.steps) if type(step.proof) is PcShimmeringBeastProof)
        equip = next(i for i,step in enumerate(battle.steps) if type(step.proof) is PcNpcWeaponEquipProof)
        self.assertLess(inspect,equip)

    def test_actual_dispel_removes_the_beast(self):
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_formal_spell_scene_models import PcRuntimeDispelAccess
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        source = scenario_for(command_for(BEAST,count=1,initial_range='close',shimmering_beasts=[
            dict(caster_id='pc',zone=0,size='beast',appearance='wolf',gm_confirmation_id='gm:wolf')]))
        access = PcRuntimeDispelAccess('pc',BEAST,(ENEMY,),'gm:dispel')
        npc = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        source = replace(source,enemies=(npc.participant(ENEMY),),
            battlefield=replace(source.battlefield,runtime_dispel_access=(access,)))
        battle = run_pc_melee_scenario(source,PrefixDice((1,)*3+(10,)*6+(1,)*30))
        dispel, = [step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof]
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(live_shimmering_beasts(dispel.source))
        self.assertFalse(live_shimmering_beasts(dispel.state))

    def test_dynamic_search_keeps_the_beast_declarations_in_process_replay(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(BEAST,count=1,shimmering_beasts=[
            dict(caster_id='pc',zone=1,size='beast',appearance='wolf',gm_confirmation_id='gm:wolf')],
            shimmering_beast_actions=[
                dict(caster_id='pc',actor_id=ENEMY,round_number=1,kind='inspect',gm_confirmation_id='gm:inspect')])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.shimmering_beasts,command.request.battlefield.shimmering_beasts)
        self.assertEqual(request.scenario.battlefield.shimmering_beast_actions,
            command.request.battlefield.shimmering_beast_actions)
        self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
