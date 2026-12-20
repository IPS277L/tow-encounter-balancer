"""Confirmed columns and haunted ground are active before the first turn."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_battlefield_spells import ground_battle, raw
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_spatial_illusion_spells import column_source
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_ally_recover_models import pc_recover_removable
from towr.domain.pc_battlefield_models import PcAirspaceSpec, with_actor_placement
from towr.domain.pc_battlefield_movement_models import battlefield_path_available
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_melee_result_models import PcTurnEndProof, initial_pc_melee_state
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_necromancy_battlefield_models import (
    DWELLERS, PcDwellersBurial, buried_by_dwellers, dwellers_in_zone, dwellers_prevent_standing,
)
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_scene_feature_models import scene_attack_visibility, scene_sight_clear, scene_zone_features
from towr.domain.pc_spatial_illusion_models import COLUMN, PcCrystalColumn, PcCrystalColumnCrossing, live_columns
from towr.domain.pc_terrain_models import PcTerrainTraversalProof
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


ENEMY = 'generated-npc:1'
ZONE = 'arena:zone:1'


def unmemorised(source):
    caster, *other = source.party
    caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=()))
    return replace(source,party=(caster,*other))


def spatial_seed(spell, *, caster='pc', turns=2, access=(), zone=ZONE):
    return PcInitialSpellSeed(f'initial:{spell.value}',spell.value,caster,3,
        (caster,) if spell is COLUMN else (),'gm:previous-release',access,remaining_turns=turns,
        cast_zone_id=zone if spell is DWELLERS else None)


class InitialSpatialSpellTests(PcPreparedAssertions, TestCase):
    def test_column_blocks_uninformed_movement_and_visually_obscures_declared_shot(self):
        source = unmemorised(column_source(known_shots=[[ENEMY,'pc']]))
        source = with_spells(source,spatial_seed(COLUMN))
        recovered = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(source,recovered)
        initial = initial_pc_melee_state(recovered)
        self.assertTrue(battlefield_path_available(initial,'pc',(ZONE,)))
        self.assertFalse(battlefield_path_available(initial,ENEMY,('arena:zone:0',)))
        self.assertFalse(scene_sight_clear(initial,ENEMY,'pc'))
        self.assertFalse(scene_attack_visibility(initial,ENEMY,'pc',Skill.SHOOTING).column_blocks_attack)

    def test_caster_crosses_and_removes_confirmed_column_before_attacking(self):
        source = with_spells(unmemorised(column_source()),spatial_seed(COLUMN))
        result = run_pc_melee_scenario(source,Constant(1))
        step, = (row for row in result.steps if type(raw(row)) is PcCrystalColumnCrossing)
        crossing = raw(step)
        self.assertEqual(crossing.instance_id,source.ongoing_spells[0].instance.id)
        self.assertTrue(live_columns(step.source))
        self.assertFalse(live_columns(step.state))
        self.assertFalse(completed_casting_proofs(result.state.history))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source,replace(crossing,movement_index=crossing.movement_index+1))

    def test_instant_relocation_across_column_does_not_count_as_crossing(self):
        source = scene()
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=(*caster.wizard.lores,'illusion')))
        source = replace(source,party=(caster,),battlefield=replace(source.battlefield,
            crystal_columns=(PcCrystalColumn('pc1',0,1,'gm:edge'),)))
        source = with_spells(source,spatial_seed(COLUMN,caster='pc1',turns=3))
        battle = run_pc_melee_scenario(source,BattleDice((4,4,4,5),destination=1))
        move, = effects(battle,PcMagicTaskKind.MISCAST_TRANSPORT)
        self.assertEqual(move.source.battlefield.spatial.placement_for('pc1').zone_id,'arena:zone:0')
        self.assertEqual(move.state.battlefield.spatial.placement_for('pc1').zone_id,ZONE)
        self.assertTrue(live_columns(battle.state))
        self.assertFalse(any(type(raw(step)) is PcCrystalColumnCrossing for step in battle.steps))

    def test_dwellers_uses_normal_terrain_and_buries_a_confirmed_death(self):
        for disposition in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                source = unmemorised(ground_battle(disposition))
                source = with_spells(source,spatial_seed(DWELLERS))
                result = run_pc_melee_scenario(source,Constant(1))
                self.assertTrue(any(type(raw(step)) is PcTerrainTraversalProof for step in result.steps))
                self.assertFalse(completed_casting_proofs(result.state.history))
                dead = disposition is NpcDefeatDisposition.KILLED
                self.assertEqual(buried_by_dwellers(result.state,ENEMY),dead)
                if dead:
                    burial, = (step for step in result.steps if type(raw(step)) is PcDwellersBurial)
                    self.assertEqual(raw(burial).spell_instance_id,source.ongoing_spells[0].instance.id)
                    with self.assertRaises(ValueError):
                        complete_pc_melee_step(burial.source,replace(raw(burial),spell_instance_id='foreign'))

    def test_turn_end_releases_prone_actor_in_confirmed_zone(self):
        source = unmemorised(scenario_for(command_for(DWELLERS,count=1,initial_range='close')))
        source = with_spells(source,spatial_seed(DWELLERS,turns=1,zone='arena:zone:0'))
        result = run_pc_melee_scenario(source,Constant(1))
        turn_end = next(step for step in result.steps if type(raw(step)) is PcTurnEndProof
            and raw(step).result.completed_turn.actor_id=='pc')
        zone = 'arena:zone:0'
        self.assertTrue(scene_zone_features(turn_end.source,zone).difficult_terrain)
        self.assertFalse(dwellers_in_zone(turn_end.state,zone))
        def prone_view(state):
            member = state.participant('pc')
            prone = replace(member,injury=replace(member.injury,
                conditions=member.injury.conditions.with_condition(Condition.PRONE)))
            field = with_actor_placement(state.battlefield,'pc',zone)
            return prone,MorrPhysicalView(state,{'party':(prone,),'battlefield':field})
        before, trapped = prone_view(turn_end.source)
        after, released = prone_view(turn_end.state)
        self.assertTrue(dwellers_prevent_standing(trapped,'pc'))
        self.assertFalse(pc_recover_removable(before,Condition.PRONE,state=trapped))
        self.assertTrue(pc_recover_removable(after,Condition.PRONE,state=released))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_enemy_dispeller_removes_the_confirmed_spatial_effect(self):
        for spell, source in ((DWELLERS,scenario_for(command_for(DWELLERS,count=1))),(COLUMN,column_source())):
            with self.subTest(spell=spell):
                caster, = unmemorised(source).party
                caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
                    talent_facts=replace(caster.talent_facts,reason=1))
                enemy = replace(mage(champion=True),wizard=None,talents=(free_dispeller(),),
                    willpower=8,reason=6,endurance=6).participant(ENEMY)
                source = replace(source,party=(caster,),enemies=(enemy,),
                    facts=replace(source.facts,no_ambush=False),
                    battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
                result = run_pc_melee_scenario(with_spells(source,spatial_seed(spell,access=(ENEMY,))),Constant(1))
                dispel, = (step for step in result.steps if type(raw(step)) is PcOngoingDispelCommitProof)
                self.assertTrue(raw(dispel).result.ended)
                self.assertEqual(raw(dispel).live_effect_target_ids,(ENEMY,) if spell is DWELLERS else ('pc',))
                active = live_columns if spell is COLUMN else lambda state:dwellers_in_zone(state,ZONE)
                self.assertTrue(active(dispel.source))
                self.assertFalse(active(dispel.state))

    def test_incomplete_or_impossible_initial_spatial_sources_are_rejected(self):
        column = unmemorised(column_source())
        with self.assertRaisesRegex(ValueError,'declared scene edge'):
            with_spells(replace(column,battlefield=replace(column.battlefield,crystal_columns=())),spatial_seed(COLUMN))
        duplicate = replace(spatial_seed(COLUMN),instance_id='init:duplicate')
        with self.assertRaisesRegex(ValueError,'one active edge'):
            with_spells(column,spatial_seed(COLUMN),duplicate)
        ground = unmemorised(scenario_for(command_for(DWELLERS,count=1)))
        ground = replace(ground,battlefield=replace(ground.battlefield,airspace=PcAirspaceSpec()))
        for zone in ('before:courtyard','arena:air:1'):
            with self.subTest(zone=zone), self.assertRaisesRegex(ValueError,'existing ground Zone'):
                with_spells(ground,spatial_seed(DWELLERS,zone=zone))

    def test_generated_casters_and_spatial_sources_survive_public_replay(self):
        document = generated_ward_document()
        document['search_space']['allowed_magic_sources'][1]['magic'].update(
            lores=['necromancy','illusion'],memorised_spells=[])
        document['scene']['crystal_columns'] = [dict(caster_id='generated-npc:2',first_zone=0,
            second_zone=1,gm_confirmation_id='gm:edge')]
        common = dict(caster_id='generated-npc:2',potency=3,remaining_turns=1,
            gm_confirmation_id='gm:prior',accessible_actor_ids=['pc'])
        document['ongoing_spells'] = [
            dict(common,instance_id='start:column',spell=COLUMN.value,recipient_ids=['generated-npc:2']),
            dict(common,instance_id='start:dwellers',spell=DWELLERS.value,cast_zone_id=ZONE,recipient_ids=[]),
        ]
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        request = command.request
        self.assertEqual(request._initial_spell_fixed_prefix(),2)
        self.assertEqual(set(request.sample_npc(Random(42),index=1).wizard.lores),{'illusion','necromancy'})
        bad = deepcopy(document)
        bad['ongoing_spells'][1]['recipient_ids'] = [ENEMY]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        state = initial_pc_melee_state(replay.scenario)
        self.assertTrue(live_columns(state))
        self.assertTrue(dwellers_in_zone(state,ZONE))
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in replay.scenario.ongoing_spells),
            request.ongoing_spells)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
