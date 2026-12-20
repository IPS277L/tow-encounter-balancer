"""Weather, spring runoff and calendar deadlines for confirmed pre-battle casts."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_elemental_weather_spells import completed, end_hazard, event, zone
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_elemental_weather_models import (
    ComfortMode, comfort_mode, spring_area_locked, spring_supply, storm_cover, water_need_met,
)
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import initial_pc_melee_state, pc_melee_proof_event
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


COMFORT = PcSpellId.COMFORT
STORM = PcSpellId.EYE_OF_THE_STORM
SPRING = PcSpellId.CREATE_SPRING
ENEMY = 'generated-npc:1'
HOME = 'arena:zone:0'
RUNOFF = 'arena:zone:1'
WEST = 'arena:zone:-2'


def prior_environment(spell, zones, *, potency=3, access=()):
    return PcInitialSpellSeed(f'initial:{spell.value}',spell.value,'pc',potency,(),
        'gm:previous-release',access,target_zone_ids=zones)


def round_start(battle, round_number):
    return next(step.source for step in battle.steps if step.source.round_state.round_number == round_number)


class InitialEnvironmentSpellTests(PcPreparedAssertions, TestCase):
    def test_comfort_uses_declared_nonadjacent_zones_until_sunset_and_only_changes_temperature(self):
        source = scenario_for(command_for(COMFORT,count=1,initial_range='close',
            environment_zones=[zone(0,comfort='warm'),zone(-2,comfort='cold')],
            weather_hazards=[zone(0,id='frost',kind='cold',hazard=end_hazard()),
                zone(0,id='wind',kind='wind',hazard=end_hazard())],
            environment_boundaries=[event('sunset',2),event('sunrise',3)]))
        source = with_spells(replace(unmemorised(source),max_rounds=2),
            prior_environment(COMFORT,(HOME,WEST),potency=2))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        first = round_start(battle,1)
        self.assertIs(comfort_mode(first,HOME),ComfortMode.WARM)
        self.assertIs(comfort_mode(first,WEST),ComfortMode.COLD)
        self.assertIsNone(comfort_mode(first,'arena:zone:-1'))
        self.assertIsNone(comfort_mode(round_start(battle,2),HOME))
        rolls = {(step.source.round_state.round_number,proof.task.ambient_hazard_id):proof.result
            for step in battle.steps if type(proof := pc_melee_proof_event(step.proof)) is PcMagicEffectProof
            and proof.task.target_id=='pc'}
        self.assertIsNone(rolls[1,'frost'])
        self.assertIsNotNone(rolls[1,'wind'])
        self.assertIsNotNone(rolls[2,'frost'])
        self.assertFalse(completed(battle))

    def test_eye_of_the_storm_survives_sunset_and_applies_cover_until_sunrise(self):
        source = scenario_for(command_for(STORM,count=1,initial_range='close',
            environment_zones=[zone(0,eye_of_the_storm=True),zone(-2,eye_of_the_storm=True)],
            weather_hazards=[zone(0,id='gale',kind='wind',hazard=end_hazard())],
            environment_boundaries=[event('sunset',2),event('sunrise',3)]))
        source = with_spells(replace(unmemorised(source),max_rounds=3),
            prior_environment(STORM,(HOME,WEST),potency=2))
        battle = run_pc_melee_scenario(source,Constant(1))
        for number in (1,2):
            active = round_start(battle,number)
            self.assertTrue(storm_cover(active,RUNOFF,HOME))
            self.assertFalse(storm_cover(active,WEST,HOME))
        self.assertFalse(storm_cover(round_start(battle,3),RUNOFF,HOME))
        rolls = {step.source.round_state.round_number:proof.result for step in battle.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcMagicEffectProof
            and proof.task.target_id=='pc' and proof.task.ambient_hazard_id=='gale'}
        self.assertIsNone(rolls[1])
        self.assertIsNone(rolls[2])
        self.assertIsNotNone(rolls[3])

    def test_spring_expires_at_dawn_and_rain_unlocks_the_area(self):
        source = scenario_for(command_for(SPRING,count=1,initial_range='close',
            spring_sites=[zone(0,area_id='valley',downhill_zones=[1]),zone(-1,area_id='valley')],
            water_needs=[zone(1,id='water',round_number=1,minimum_potency=3)],
            environment_boundaries=[event('dawn',2),event('rainfall',3,area_id='valley')]))
        source = with_spells(replace(source,max_rounds=3),prior_environment(SPRING,(HOME,)))
        sites = source.battlefield.spring_sites
        battle = run_pc_melee_scenario(source,Constant(1))
        first = round_start(battle,1)
        self.assertTrue(water_need_met(first,source.battlefield.water_needs[0]))
        self.assertEqual(spring_supply(first,RUNOFF),3)
        self.assertTrue(all(spring_area_locked(first,site) for site in sites))
        dry = round_start(battle,2)
        self.assertEqual(spring_supply(dry,RUNOFF),0)
        self.assertTrue(all(spring_area_locked(dry,site) for site in sites))
        rainy = round_start(battle,3)
        self.assertTrue(all(not spring_area_locked(rainy,site) for site in sites))
        cast, = completed(battle)
        self.assertEqual(cast.ongoing_origin.creation_round,3)
        self.assertEqual(spring_supply(battle.state,RUNOFF),3)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_dispelling_a_spring_ends_runoff_but_leaves_the_rain_lock(self):
        source = scenario_for(command_for(SPRING,count=1,initial_range='close',
            spring_sites=[zone(0,area_id='valley',downhill_zones=[1])]))
        caster, = unmemorised(source).party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        dispeller = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        source = replace(source,party=(caster,),enemies=(dispeller.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        source = with_spells(source,prior_environment(SPRING,(HOME,),access=(ENEMY,)))
        battle = run_pc_melee_scenario(source,Constant(1))
        dispel, = (step for step in battle.steps if type(pc_melee_proof_event(step.proof)) is PcOngoingDispelCommitProof)
        proof = pc_melee_proof_event(dispel.proof)
        self.assertTrue(proof.result.ended)
        self.assertEqual(set(proof.live_effect_target_ids),{'pc',ENEMY})
        self.assertEqual(spring_supply(dispel.source,RUNOFF),3)
        self.assertEqual(spring_supply(dispel.state,RUNOFF),0)
        self.assertTrue(spring_area_locked(dispel.state,source.battlefield.spring_sites[0]))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(dispel.source,replace(proof,live_effect_target_ids=()))

    def test_admission_rejects_bad_zones_and_does_not_invent_elapsed_turns(self):
        source = scenario_for(command_for(COMFORT,count=1,
            environment_zones=[zone(0,comfort='warm'),zone(1,eye_of_the_storm=True)]))
        for target in ('before:camp','arena:air:0',RUNOFF):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError,'actual declared ground Zones'):
                with_spells(source,prior_environment(COMFORT,(target,)))
        confirmed = prior_environment(COMFORT,(HOME,),potency=1)
        for changes in (dict(remaining_turns=1),dict(target_zone_ids=(HOME,RUNOFF)),dict(target_zone_ids=(HOME,HOME))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(confirmed,**changes)
        dawn = event('sunrise',1)
        source = scenario_for(command_for(COMFORT,count=1,environment_zones=[zone(0,comfort='warm')],
            environment_boundaries=[dawn]))
        state = initial_pc_melee_state(with_spells(source,confirmed))
        self.assertIsNone(comfort_mode(state,HOME))

    def test_generated_environment_source_survives_public_replay(self):
        doc = generated_ward_document()
        doc['scene']['environment_zones'] = [zone(0,comfort='warm',eye_of_the_storm=True)]
        doc['scene']['spring_sites'] = [zone(1,area_id='valley',downhill_zones=[0])]
        doc['scene']['environment_boundaries'] = [event('sunset',2)]
        doc['search_space']['allowed_magic_sources'][0]['magic']['memorised_spells'] = []
        common = dict(caster_id='generated-npc:2',potency=3,recipient_ids=[],
            gm_confirmation_id='gm:prior-environment',accessible_actor_ids=[])
        doc['ongoing_spells'] = [dict(common,instance_id=spell.value,spell=spell.value,target_zone_ids=[target])
            for spell,target in ((COMFORT,HOME),(STORM,HOME),(SPRING,RUNOFF))]
        doc['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        doc['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(doc))
        self.assertIn('elementalism',command.request.sample_npc(Random(42),index=1).wizard.lores)
        bad = deepcopy(doc)
        bad['ongoing_spells'][0]['target_zone_ids'] = []
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in replay.scenario.ongoing_spells),
            command.request.ongoing_spells)
        initial = initial_pc_melee_state(replay.scenario)
        self.assertIs(comfort_mode(initial,HOME),ComfortMode.WARM)
        self.assertTrue(storm_cover(initial,RUNOFF,HOME))
        self.assertEqual(spring_supply(initial,HOME),3)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
