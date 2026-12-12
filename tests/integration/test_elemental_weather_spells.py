"""The PG1.4 VIII165 calendar, spring and weather effects in the native battle."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_elemental_weather_models import (
    ComfortMode, comfort_mode, spring_supply, storm_cover, water_need_met,
)
from towr.domain.pc_magic_models import PcMagicEffectProof, PcPettyHazardExposure
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def zone(index, **facts):
    return dict(zone=index,gm_confirmation_id=f'gm:zone:{index}',**facts)


def event(moment, round_number, **facts):
    return dict(id=f'event:{moment}',gm_confirmation_id=f'gm:{moment}',moment=moment,round_number=round_number,**facts)


def end_hazard():
    return dict(avoidance_skill='endurance',rating=1,inflicts_wound=False,
        triggers=['turn_end'],failure_conditions=['prone'])


def completed(battle):
    return tuple(cast for cast in completed_casting_proofs(battle.state.history) if cast.targets is not None)


class ElementalWeatherSpellTests(PcPreparedAssertions, TestCase):
    def test_dispel_ends_the_actual_storm_zone_effect(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        actor = 'generated-npc:1'
        spell = PcSpellId.EYE_OF_THE_STORM
        raw_access = dict(caster_id='pc',spell=spell.value,accessible_actor_ids=[actor],gm_confirmation_id='gm:dispel')
        source = scenario_for(command_for(spell,initial_range='close',count=1,
            environment_zones=[zone(0,eye_of_the_storm=True)],runtime_dispel_access=[raw_access]))
        dispeller = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        battle = run_pc_melee_scenario(replace(source,enemies=(dispeller.participant(actor),)),
            PrefixDice((1,)*3+(10,)*6+(1,)*30))
        dispel, = [step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof]
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(storm_cover(dispel.source,'arena:zone:1','arena:zone:0'))
        self.assertFalse(storm_cover(dispel.state,'arena:zone:1','arena:zone:0'))

    def test_comfort_covers_nonadjacent_zones_and_ends_at_first_solar_boundary(self):
        weather = [
            zone(0,id='frost',kind='cold',hazard=end_hazard()),
            zone(0,id='wind',kind='wind',hazard=end_hazard()),
        ]
        source = scenario_for(command_for(PcSpellId.COMFORT,count=1,environment_zones=[
            zone(-1,comfort='warm'),zone(0,comfort='warm'),zone(1,comfort='warm'),zone(2,comfort='warm')],
            weather_hazards=weather,environment_boundaries=[event('sunset',2),event('sunrise',3)]))
        # Spell setup remains declared but the initial reading loses the middle Zone.
        selected = tuple(row for row in source.battlefield.environment_zones if row.zone!=0)
        nonadjacent = replace(source,battlefield=replace(source.battlefield,environment_zones=selected))
        battle = run_pc_melee_scenario(nonadjacent,Constant(1))
        cast, = completed(battle)
        self.assertEqual({effect.target_id for effect in cast.targets.follow_ups},{'arena:zone:-1','arena:zone:1'})
        source = replace(source,max_rounds=2)
        battle = run_pc_melee_scenario(source,Constant(1))
        before_sunset = next(step.source for step in battle.steps if step.source.round_state.round_number==1
            and comfort_mode(step.source,'arena:zone:0') is ComfortMode.WARM)
        self.assertIs(comfort_mode(before_sunset,'arena:zone:0'),ComfortMode.WARM)
        trials = {(step.source.round_state.round_number,step.proof.task.ambient_hazard_id):step.proof.result
            for step in battle.steps if type(step.proof) is PcMagicEffectProof and step.proof.task.target_id=='pc'}
        self.assertIsNone(trials[1,'frost'])
        self.assertIsNotNone(trials[1,'wind'])
        earlier_lifetime = pc_cast_spell_lifetimes(battle.state)[0]
        self.assertTrue(earlier_lifetime.environment_expired)
        self.assertFalse(earlier_lifetime.ended)

    def test_cold_mode_enables_only_the_declared_cold_exposure(self):
        declaration = zone(0,id='cold',kind='cold',comfort_cold_only=True,hazard=end_hazard())
        source = scenario_for(command_for(PcSpellId.COMFORT,count=1,initial_range='close',
            environment_zones=[zone(0,comfort='cold')],weather_hazards=[declaration]))
        battle = run_pc_melee_scenario(source,Constant(1))
        self.assertIs(comfort_mode(battle.state,'arena:zone:0'),ComfortMode.COLD)
        tests = [proof for proof in battle.state.history if type(proof) is PcMagicEffectProof]
        self.assertTrue(tests)
        self.assertTrue(all(proof.result is not None for proof in tests))

    def test_spring_flows_to_confirmed_need_and_rain_unlocks_the_area(self):
        command = command_for(PcSpellId.CREATE_SPRING,count=1,spring_sites=[
            zone(0,area_id='valley',downhill_zones=[1]),zone(-1,area_id='valley')],
            water_needs=[zone(0,id='need',round_number=1,minimum_potency=3,hazard=end_hazard()),
                zone(1,id='downhill',round_number=1,minimum_potency=3)],
            environment_boundaries=[event('dawn',2),event('rainfall',3,area_id='valley')])
        source = replace(scenario_for(command),max_rounds=3)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        self.assertEqual([cast.ongoing_origin.creation_round for cast in completed(battle)],[1,3])
        first_water = next(step for step in battle.steps if type(step.proof) is PcPettyHazardExposure
            and step.proof.task.ambient_hazard_id=='need')
        self.assertEqual(spring_supply(first_water.source,'arena:zone:1'),3)
        self.assertTrue(water_need_met(first_water.source,source.battlefield.water_needs[1]))
        self.assertEqual(spring_supply(first_water.source,'arena:zone:2'),0)
        water_proof = next(proof for proof in battle.state.history if type(proof) is PcMagicEffectProof
            and proof.task.id==first_water.proof.task.id)
        self.assertIsNone(water_proof.result)
        dry = next(step.source for step in battle.steps if step.source.round_state.round_number==2)
        self.assertEqual(spring_supply(dry,'arena:zone:1'),0)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first_water.source,replace(first_water.proof,
                task=replace(first_water.proof.task,ambient_hazard_id='fake')))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_rain_unlocks_the_same_site_before_the_first_spring_expires(self):
        source = scenario_for(command_for(PcSpellId.CREATE_SPRING,count=1,initial_range='close',
            spring_sites=[zone(0,area_id='valley')],
            environment_boundaries=[event('rainfall',2,area_id='valley')]))
        battle = run_pc_melee_scenario(replace(source,max_rounds=2),Constant(1))
        self.assertEqual([(cast.ongoing_origin.creation_round,cast.targets.selected_target_id)
            for cast in completed(battle)],[(1,'arena:zone:0'),(2,'arena:zone:0')])
        self.assertEqual(spring_supply(battle.state,'arena:zone:0'),3)

    def test_storm_cover_depends_on_actual_attack_origin_and_survives_sunset(self):
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_scene_feature_models import scene_attack_visibility, SCENE_COVER_RULE_ID
        from towr.domain.test_models import Skill

        source = scenario_for(command_for(PcSpellId.EYE_OF_THE_STORM,count=1,
            environment_zones=[zone(-1,eye_of_the_storm=True),zone(0,eye_of_the_storm=True)],
            environment_boundaries=[event('sunset',2),event('sunrise',3)]))
        battle = run_pc_melee_scenario(replace(source,max_rounds=3),Constant(1))
        frame = next(step.source for step in battle.steps if step.source.round_state.round_number==2)
        enemy = 'generated-npc:1'
        def inspect(origin):
            view = MorrPhysicalView(frame,{'battlefield':with_actor_placement(frame.battlefield,enemy,origin)})
            return scene_attack_visibility(view,enemy,'pc',Skill.SHOOTING)
        outside = inspect('arena:zone:2')
        self.assertEqual((outside.cover,outside.concealment), (True,True))
        self.assertEqual([(row.rule_id,row.amount) for row in outside.modifiers],[(SCENE_COVER_RULE_ID,-1)])
        self.assertEqual(inspect('arena:zone:-1').modifiers,())
        self.assertEqual(inspect('arena:zone:0').modifiers,())
        before_recast = next(step.source for step in battle.steps if step.source.round_state.round_number==3)
        self.assertFalse(storm_cover(before_recast,'arena:zone:2','arena:zone:0'))

    def test_npc_storm_applies_cover_to_a_real_incoming_shot(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.condition_models import Condition
        from towr.domain.pc_elemental_weather_models import PcEnvironmentZone, PcWeatherHazard, WeatherKind
        from towr.domain.pc_improvised_spell_models import PettyHazard, PettyHazardTrigger
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.pc_scene_feature_models import SCENE_COVER_RULE_ID
        from towr.domain.test_models import Skill
        from towr.domain.turn_models import CombatSide

        actor = 'generated-npc:1'
        source = magic_battle('longbow',distance='long')
        caster = mage(champion=True)
        caster = replace(caster,willpower=10,wizard=replace(caster.wizard,memorised_spells=(PcSpellId.EYE_OF_THE_STORM,)))
        gale = PcWeatherHazard('gale',1,WeatherKind.WIND,'gm:gale',
            PettyHazard(Skill.ENDURANCE,1,False,(Condition.PRONE,),(PettyHazardTrigger.TURN_END,)))
        source = replace(source,enemies=(caster.participant(actor),),
            facts=replace(source.facts,daylight_confirmed=True,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,
                environment_zones=(PcEnvironmentZone(1,'gm:storm',eye_of_the_storm=True),),
                weather_hazards=(gale,)))
        battle = run_pc_melee_scenario(source,Constant(1))
        cast, = completed(battle)
        self.assertEqual((cast.actor_id,cast.targets.selected_target_id),(actor,'arena:zone:1'))
        self.assertIsNone(cast.glorious)
        protection, = [proof for proof in battle.state.history if type(proof) is PcMagicEffectProof
            and proof.task.target_id==actor and proof.task.ambient_hazard_id=='gale']
        self.assertIsNone(protection.result)
        shot, = [step for step in battle.steps if type(step.proof) is PcAttackProof]
        self.assertEqual(shot.source.battlefield.spatial.placement_for('pc').zone_id,'arena:zone:0')
        self.assertIn((SCENE_COVER_RULE_ID,-1),[(row.rule_id,row.amount)
            for row in shot.proof.request.kernel_request.attack.attacker_test.dice_modifiers])

    def test_dynamic_replay_and_process_keep_calendar_facts(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(PcSpellId.EYE_OF_THE_STORM,count=1,
            environment_zones=[zone(0,eye_of_the_storm=True)],environment_boundaries=[event('sunrise',1)])
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = report['explored'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['environment_boundaries'][0]['moment'],'sunrise')
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
