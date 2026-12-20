"""Confirmed manifestations share the live Beast and Earth Spirit owners."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_earth_spirit_spell import command_steps, earth_battle, order
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import checks
from tests.integration.test_spatial_illusion_spells import ENEMY, beast_source
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_battlefield_models import PcAirspaceSpec
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_earth_spirit_models import EARTH_SPIRIT, EarthSpiritOrderKind, live_earth_spirits
from towr.domain.pc_improvised_spell_models import PettyHazardTrigger
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_models import PcMagicEffectProof, PcPettyHazardExposure
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_melee_result_models import PcMeleeOutcome, initial_pc_melee_state
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, PcOngoingDispelCommitProof
from towr.domain.pc_npc_weapon_inventory import PcNpcWeaponEquipProof
from towr.domain.pc_scene_feature_models import scene_zone_features
from towr.domain.pc_spatial_illusion_models import (
    BEAST, BEAST_RULE_ID, BeastSceneAction, PcShimmeringBeastAction, PcShimmeringBeastProof,
    ShimmeringBeastSize, live_shimmering_beasts,
)
from towr.domain.test_models import QualityModifier, TestQuality
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


BEAST_FACT = dict(caster_id='pc',zone=0,size='mighty',appearance='wyvern',gm_confirmation_id='gm:beast')


def manifestation(spell, zone, *, caster='pc', access=()):
    return PcInitialSpellSeed(f'initial:{spell.value}',spell.value,caster,3,(),
        'gm:previous-release',access,cast_zone_id=f'arena:zone:{zone}')


class InitialManifestationTests(PcPreparedAssertions, TestCase):
    def test_beast_sizes_survive_native_roundtrip_and_first_turn_inspection(self):
        wizard = mage(champion=True)
        observer = replace(wizard,initiative=4,awareness=5,wizard=replace(wizard.wizard,memorised_spells=()))
        for size in ShimmeringBeastSize:
            with self.subTest(size=size):
                source = unmemorised(beast_source('inspect',size=size.value))
                source = replace(source,enemies=(observer.participant(ENEMY),))
                source = with_spells(source,manifestation(BEAST,1))
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                self.assertEqual(restored,source)
                self.assertEqual(restored.ongoing_spells[0].instance.casting_value,size.casting_value)
                original, = live_shimmering_beasts(initial_pc_melee_state(restored))
                self.assertEqual(original.zone_id,'arena:zone:1')
                battle = run_pc_melee_scenario(restored,Constant(1))
                step, = checks(battle,PcShimmeringBeastProof)
                self.assertEqual(step.proof.beast.instance_id,original.instance_id)
                self.assertIn(QualityModifier(BEAST_RULE_ID,TestQuality.GLORIOUS),step.proof.test.quality_modifiers)
                self.assertEqual(live_shimmering_beasts(step.state)[0].recognized_by,{ENEMY})
                self.assertFalse(completed_casting_proofs(battle.state.history))

    def test_beast_moves_and_an_unconvinced_observer_spends_an_attack(self):
        source = unmemorised(beast_source('attack'))
        scene = source.battlefield
        move = PcShimmeringBeastAction('pc','pc',1,BeastSceneAction.MOVE,'gm:move',1)
        source = replace(source,battlefield=replace(scene,shimmering_beasts=(
            replace(scene.shimmering_beasts[0],zone=0),),shimmering_beast_actions=(move,*scene.shimmering_beast_actions)))
        source = with_spells(source,manifestation(BEAST,0))
        battle = run_pc_melee_scenario(source,Constant(1))
        moved, attack = checks(battle,PcShimmeringBeastProof)
        self.assertEqual(moved.proof.beast.zone_id,'arena:zone:0')
        self.assertEqual(moved.proof.zone_id,'arena:zone:1')
        self.assertEqual(attack.proof.zone_id,moved.proof.zone_id)
        self.assertEqual(attack.state.round_state.active_turn.action_slots[-1].execution,attack.proof.receipt)
        self.assertEqual(attack.state.party,attack.source.party)
        self.assertEqual(attack.state.enemies,attack.source.enemies)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(attack.source,replace(attack.proof,zone_id='arena:zone:0'))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_declared_illusion_attack_precedes_the_same_actors_paid_spirit_order(self):
        source = unmemorised(beast_source('attack'))
        wizard = mage(champion=True)
        enemy = replace(wizard,fellowship=6,leadership=4,wizard=replace(wizard.wizard,
            lores=('elementalism',),memorised_spells=()))
        command = replace(order(1,EarthSpiritOrderKind.MOVE,destination_zone=2,rebellion_zone=-1),actor_id=ENEMY)
        source = replace(source,enemies=(enemy.participant(ENEMY),),
            battlefield=replace(source.battlefield,earth_spirit_orders=(command,)))
        source = with_spells(source,manifestation(BEAST,1),manifestation(EARTH_SPIRIT,1,caster=ENEMY))
        battle = run_pc_melee_scenario(source,Constant(1))
        attack, = checks(battle,PcShimmeringBeastProof)
        self.assertIs(attack.proof.offer.kind,BeastSceneAction.ATTACK)
        self.assertIsNotNone(attack.proof.receipt)
        self.assertFalse(command_steps(battle))

    def test_earth_orders_use_the_initial_zone_and_normal_action_budget(self):
        source = unmemorised(earth_battle(order(1,EarthSpiritOrderKind.COVER),
            order(2,EarthSpiritOrderKind.MOVE,destination_zone=2,rebellion_zone=-1),
            order(3,EarthSpiritOrderKind.DIFFICULT_TERRAIN)))
        source = with_spells(source,manifestation(EARTH_SPIRIT,1))
        spirit, = live_earth_spirits(initial_pc_melee_state(source))
        self.assertEqual(spirit.zone_id,'arena:zone:1')
        self.assertIsNone(spirit.order)
        battle = run_pc_melee_scenario(source,Constant(1))
        cover, move, terrain = command_steps(battle)
        self.assertIsNone(cover.proof.execution)
        self.assertTrue(scene_zone_features(cover.state,'arena:zone:1').cover)
        self.assertTrue(move.proof.execution.test_result.succeeded)
        self.assertTrue(move.state.round_state.active_turn.action_slots[-1].executed)
        self.assertIsNone(scene_zone_features(move.state,'arena:zone:1'))
        self.assertTrue(scene_zone_features(move.state,'arena:zone:2').cover)
        self.assertTrue(scene_zone_features(terrain.state,'arena:zone:2').difficult_terrain)
        self.assertFalse(scene_zone_features(terrain.state,'arena:zone:2').cover)
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_earth_hazard_uses_actual_occupants_once_with_initial_source(self):
        source = unmemorised(earth_battle(order(1,EarthSpiritOrderKind.HAZARD,
            hazard_triggers=(PettyHazardTrigger.APPEARANCE,),
            profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT),initial_range='long'))
        source = with_spells(source,manifestation(EARTH_SPIRIT,2))
        battle = run_pc_melee_scenario(source,Constant(1))
        command, = command_steps(battle)
        self.assertEqual(command.proof.appearance_subjects,(ENEMY,))
        exposure, = checks(battle,PcPettyHazardExposure)
        self.assertEqual(exposure.proof.cast_id,source.ongoing_spells[0].instance.preflight.source.resolution_id)
        self.assertEqual(exposure.proof.task.spell_hazard.rating,3)
        check, = (step for step in checks(battle,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.SPELL_HAZARD)
        self.assertEqual(check.proof.task.target_id,ENEMY)
        self.assertIsNotNone(check.proof.result)

    def test_dispel_uses_each_spell_cost_and_battle_end_removes_both(self):
        source = unmemorised(scenario_for(command_for(EARTH_SPIRIT,count=1,allies=1,initial_range='close',
            shimmering_beasts=[BEAST_FACT])))
        caster, ally = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','elementalism')),
            pc=replace(caster.pc,reason=1,willpower=1),talent_facts=replace(caster.talent_facts,reason=1))
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        duel = replace(source,party=(caster,ally),enemies=(enemy.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        for spell,live,cost in ((BEAST,live_shimmering_beasts,4),(EARTH_SPIRIT,live_earth_spirits,5)):
            with self.subTest(spell=spell):
                battle = run_pc_melee_scenario(with_spells(duel,manifestation(spell,0,access=(ENEMY,))),Constant(1))
                dispel, = checks(battle,PcOngoingDispelCommitProof)
                self.assertTrue(dispel.proof.result.ended)
                self.assertEqual(dispel.proof.result.source.instance.casting_value,cost)
                self.assertTrue(live(dispel.source))
                self.assertFalse(live(dispel.state))
        ally = replace(ally,pc=replace(ally.pc,strength=8,weapon_skill=8,melee=9),talent_facts=None)
        npc = replace(source.enemies[0].definition.generated_components,toughness=1,agility=1,defence=2,
            talents=(),talent_facts=None)
        victory = replace(source,party=(caster,ally),enemies=(npc.participant(ENEMY),))
        victory = with_spells(victory,manifestation(BEAST,0),manifestation(EARTH_SPIRIT,0))
        battle = run_pc_melee_scenario(victory,Constant(1))
        self.assertIs(battle.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        end, = checks(battle,PcOngoingBattleEndProof)
        self.assertEqual(end.proof.instance_ids,tuple(row.instance.id for row in victory.ongoing_spells))
        for live in (live_shimmering_beasts,live_earth_spirits):
            self.assertTrue(live(end.source))
            self.assertFalse(live(end.state))

    def test_rejects_foreign_zone_wrong_size_and_missing_command_skill(self):
        source = unmemorised(beast_source('attack'))
        with self.assertRaisesRegex(ValueError,'declared caster and ground Zone'):
            with_spells(source,manifestation(BEAST,0))
        beast = manifestation(BEAST,1)
        bound = beast.bind(source)
        resized = replace(source.battlefield.shimmering_beasts[0],size=ShimmeringBeastSize.MIGHTY)
        changed = replace(source,battlefield=replace(source.battlefield,shimmering_beasts=(resized,)))
        with self.assertRaises(ValueError):
            replace(changed,ongoing_spells=(bound,))
        with self.assertRaisesRegex(ValueError,'one instance'):
            with_spells(source,beast,replace(beast,instance_id='duplicate:beast'))
        earth = unmemorised(earth_battle(order(1,EarthSpiritOrderKind.MOVE,destination_zone=2,rebellion_zone=0),
            airspace=PcAirspaceSpec()))
        with self.assertRaisesRegex(ValueError,'existing ground Zone'):
            with_spells(earth,replace(manifestation(EARTH_SPIRIT,1),cast_zone_id='arena:air:1'))
        caster, = earth.party
        earth = replace(earth,party=(replace(caster,pc=replace(caster.pc,leadership=None)),))
        with self.assertRaises(ValueError):
            with_spells(earth,manifestation(EARTH_SPIRIT,1))

    def test_dynamic_pins_both_lores_and_process_replay_preserves_sources(self):
        document = generated_ward_document()
        document['search_space']['allowed_magic_sources'][1]['magic'].update(
            lores=['illusion','elementalism'],memorised_spells=[])
        actor = 'generated-npc:2'
        document['scene']['shimmering_beasts'] = [dict(BEAST_FACT,caster_id=actor)]
        document['scene']['earth_spirit_orders'] = [
            dict(actor_id=actor,round_number=1,kind='cover',gm_confirmation_id='gm:earth:cover'),
            dict(actor_id=actor,round_number=2,kind='move',gm_confirmation_id='gm:earth:move',
                destination_zone=1,rebellion_zone=-1)]
        document['max_rounds'] = 2
        document['targets']['started_rounds'] = dict(numerator=2,denominator=1)
        common = dict(caster_id=actor,potency=3,gm_confirmation_id='gm:prior',accessible_actor_ids=[],
            recipient_ids=[],cast_zone_id='arena:zone:0')
        document['ongoing_spells'] = [dict(common,instance_id=f'start:{spell.value}',spell=spell.value)
            for spell in (BEAST,EARTH_SPIRIT)]
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        self.assertEqual(command.request._initial_spell_fixed_prefix(),2)
        for index,change in ((0,{'cast_zone_id':'arena:zone:1'}),(1,{'cast_zone_id':'other:zone:0'}),
                (0,{'remaining_turns':1}),(1,{'recipient_ids':['pc']})):
            with self.subTest(change=change):
                bad = deepcopy(document)
                bad['ongoing_spells'][index].update(change)
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        state = initial_pc_melee_state(replay.scenario)
        self.assertEqual(set(replay.scenario.enemy(actor).definition.generated_components.wizard.lores),
            {'illusion','elementalism'})
        self.assertEqual(live_shimmering_beasts(state)[0].caster_id,actor)
        self.assertEqual(live_earth_spirits(state)[0].caster_id,actor)
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in replay.scenario.ongoing_spells),
            command.request.ongoing_spells)
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        cover, move = command_steps(battle)
        self.assertIsNone(cover.proof.execution)
        self.assertIsNotNone(move.proof.execution)
        self.assertEqual(move.proof.actor_id,actor)
        self.assertFalse(any(step.proof.actor_id == actor and step.source.round_state.round_number == 2
            for step in checks(battle,PcNpcWeaponEquipProof)))
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
