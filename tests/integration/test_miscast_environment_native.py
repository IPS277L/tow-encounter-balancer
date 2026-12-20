"""Food Spoiled and Unnatural Weather in the shared battle and both JSON1 families."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_elemental_weather_spells import end_hazard
from tests.integration.test_feared_foe_native import observation_scene
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import scenario as bilocation_scenario
from tests.integration.test_spatial_miscast_native import BattleDice, effects
from tests.integration.test_sunlight_blindness_native import bow_wizard
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import ResilienceProfile
from towr.domain.miscast_effect_models import MiscastFoodState
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcPettyHazardExposure
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcMeleeOutcome
from towr.domain.pc_miscast_environment_models import (
    PcFoodStock, PcUnnaturalWeather, active_weather_task_ids, spoiled_food_ids,
)
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


FOOD = PcMagicTaskKind.FOOD_SPOILED
WEATHER = PcMagicTaskKind.UNNATURAL_WEATHER


def stock(identifier, state=MiscastFoodState.FRESH, **placement):
    return PcFoodStock(identifier,state,f'gm:{identifier}',**placement)


def weather_fact(**changes):
    return dict(dict(caster_id='pc',description='Snow in Sommerzeit',gm_confirmation_id='gm:weather',
        zones=[0],duration_rounds=1,hazard_ids=['snow']),**changes)


def hazard_fact(identifier='snow', zone=0, triggers=('turn_end',)):
    return dict(id=identifier,zone=zone,kind='snow',gm_confirmation_id=f'gm:{identifier}',
        hazard=dict(end_hazard(),triggers=list(triggers)))


def generated_weather_scene(*, initial_range='close', triggers=('turn_end',), extra_hazards=()):
    command = command_for(PcSpellId.LIGHTNING_BLAST,count=1,initial_range=initial_range,
        unnatural_weather=[weather_fact()],weather_hazards=[hazard_fact(triggers=triggers),*extra_hazards])
    source = scenario_for(command)
    member, = source.party
    talent, = member.talents
    member = replace(member,wizard=replace(member.wizard,wizard_level=1),
        talents=(replace(talent,acquisitions=talent.acquisitions[:1]),),
        pc=replace(member.pc,reason=3,willpower=10),talent_facts=None)
    enemy, = source.enemies
    enemy = replace(enemy.definition.generated_components,toughness=15).participant(enemy.state.actor_id)
    return replace(source,party=(member,),enemies=(enemy,),max_rounds=2)


def exposures(result, hazard_id='snow'):
    return tuple(step for step in result.steps if type(step.proof) is PcPettyHazardExposure
        and step.proof.task.ambient_hazard_id == hazard_id)


class MiscastEnvironmentTests(PcPreparedAssertions, TestCase):
    def test_food_spoils_fresh_ground_and_carried_stocks_only_within_long_range(self):
        source = bow_wizard()
        stocks = (stock('cheese',zone=1),stock('bread',carrier_id='pc1'),stock('apples',carrier_id='minion1'),
            stock('preserves',MiscastFoodState.PRESERVED,zone=0),stock('distant-milk',zone=3))
        source = replace(source,battlefield=replace(source.battlefield,food_stocks=stocks))
        result = run_pc_melee_scenario(source,BattleDice((2,2,2,3)))
        step, = effects(result,FOOD)
        self.assertEqual(step.proof.result.origin_zone_id,'arena:zone:0')
        self.assertEqual(step.proof.result.spoiled,stocks[:3])
        self.assertEqual(spoiled_food_ids(result.state),{'cheese','bread','apples'})
        self.assertIsNone(result.unsupported)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source,replace(step.proof,
                result=replace(step.proof.result,spoiled=(*stocks[:3],stocks[3]))))

    def test_bilocation_spoils_shared_stocks_once_and_reaches_from_both_zones(self):
        source = bilocation_scenario(Range.CLOSE,reason=7)
        stocks = (stock('middle',zone=1),stock('east',zone=3),stock('west',zone=-2))
        source = replace(source,battlefield=replace(source.battlefield,food_stocks=stocks))
        dice = [1]*5+[9,9]+[3,3,3]
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first, second = effects(result,FOOD)
        by_zone = {step.proof.result.origin_zone_id:{row.id for row in step.proof.result.spoiled}
            for step in (first,second)}
        self.assertIn('west',by_zone['arena:zone:0'])
        self.assertIn('east',by_zone['arena:zone:1'])
        self.assertIn('middle',by_zone[first.proof.result.origin_zone_id])
        self.assertTrue(by_zone['arena:zone:0'].isdisjoint(by_zone['arena:zone:1']))
        self.assertEqual(spoiled_food_ids(result.state),{'middle','east','west'})

    def test_weather_changes_only_linked_exposure_during_its_declared_lifetime(self):
        source = generated_weather_scene(extra_hazards=(hazard_fact('ambient'),))
        dice = [9,9,9,3,4,4,4]
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        change, = effects(result,WEATHER)
        self.assertEqual(change.proof.result.declaration,source.battlefield.unnatural_weather[0])
        self.assertEqual(active_weather_task_ids(change.state),(change.proof.task.id,))
        self.assertFalse(active_weather_task_ids(result.state))
        snow = exposures(result)
        self.assertEqual({(step.source.round_state.round_number,step.proof.task.target_id) for step in snow},
            {(1,'pc'),(1,'generated-npc:1')})
        self.assertEqual(len(snow),2)
        self.assertEqual({step.source.round_state.round_number for step in exposures(result,'ambient')},{1,2})
        other_roll = run_pc_melee_scenario(source,BattleDice((2,2,2,3)))
        self.assertFalse(exposures(other_roll))
        self.assertTrue(exposures(other_roll,'ambient'))
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_weather_entry_is_caused_by_movement_after_activation(self):
        source = generated_weather_scene(initial_range='medium',triggers=('entry',))
        result = run_pc_melee_scenario(source,BattleDice((3,4,4,4)))
        change, = effects(result,WEATHER)
        entry, = exposures(result)
        target = entry.proof.task.target_id
        self.assertEqual(target,'generated-npc:1')
        self.assertNotEqual(change.state.battlefield.spatial.placement_for(target).zone_id,'arena:zone:0')
        self.assertEqual(entry.source.battlefield.spatial.placement_for(target).zone_id,'arena:zone:0')
        self.assertIn(':entry:',entry.proof.id)

    def test_weather_does_not_expose_a_fighter_who_entered_before_the_miscast(self):
        source = generated_weather_scene(initial_range='medium',triggers=('entry',))
        source = replace(source,facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        result = run_pc_melee_scenario(source,PrefixDice([10,9,9,9,3,4,4,4]))
        change, = effects(result,WEATHER)
        target = 'generated-npc:1'
        self.assertNotEqual(result.steps[0].source.battlefield.spatial.placement_for(target).zone_id,'arena:zone:0')
        self.assertEqual(change.source.battlefield.spatial.placement_for(target).zone_id,'arena:zone:0')
        self.assertFalse(exposures(result))

    def test_bilocation_records_the_weather_from_each_physical_body(self):
        source = bilocation_scenario(Range.CLOSE,reason=7)
        fact = PcUnnaturalWeather('pc1','Sleet','gm:weather',(0,1),2)
        source = replace(source,battlefield=replace(source.battlefield,unnatural_weather=(fact,)))
        result = run_pc_melee_scenario(source,PrefixDice([1]*5+[9,9]+[5,5,5]))
        first, second = effects(result,WEATHER)
        self.assertEqual({row.proof.result.origin_zone_id for row in (first,second)},
            {'arena:zone:0','arena:zone:1'})
        self.assertEqual(active_weather_task_ids(second.state),(first.proof.task.id,second.proof.task.id))

    def test_weather_without_declaration_still_records_the_table_outcome(self):
        source = observation_scene()
        step, = effects(run_pc_melee_scenario(source,BattleDice((3,4,4,4))),WEATHER)
        self.assertIsNone(step.proof.result.declaration)
        self.assertFalse(active_weather_task_ids(step.state))

    def test_end_of_battle_closes_weather_and_validates_the_receipt(self):
        source = observation_scene()
        fact = PcUnnaturalWeather('pc1','Sleet','gm:weather',(0,),3)
        enemy, = source.enemies
        resilience = ResilienceProfile(20)
        enemy = replace(enemy,definition=replace(enemy.definition,resilience=resilience),
            state=replace(enemy.state,current_resilience=resilience))
        source = replace(source,enemies=(enemy,),max_rounds=3,
            battlefield=replace(source.battlefield,unnatural_weather=(fact,)))
        result = run_pc_melee_scenario(source,PrefixDice([9,9,9,3,4,4,4]+[1]*20))
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        change, = effects(result,WEATHER)
        ending, = (step for step in result.steps if type(step.proof) is PcOngoingBattleEndProof)
        self.assertEqual(ending.proof.weather_task_ids,(change.proof.task.id,))
        self.assertFalse(active_weather_task_ids(result.state))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(ending.source,replace(ending.proof,weather_task_ids=()))

    def test_both_json1_families_require_confirmed_stocks_and_hazards(self):
        provisions = [dict(id='milk',state='fresh',carrier_id='generated-npc:1',gm_confirmation_id='gm:milk'),
            dict(id='pickles',state='preserved',zone=0,gm_confirmation_id='gm:pickles')]
        options = dict(initial_range='close',count=1,food_stocks=provisions,
            unnatural_weather=[weather_fact()],weather_hazards=[hazard_fact()])
        source = scenario_for(command_for(PcSpellId.LIGHTNING_BLAST,**options))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        with self.assertRaisesRegex(ValueError,'present in every admitted scene'):
            command_for(PcSpellId.LIGHTNING_BLAST,**dict(options,
                food_stocks=[dict(provisions[0],carrier_id='generated-npc:2')]))
        for declaration in (weather_fact(hazard_ids=['unknown']),weather_fact(zones=[1])):
            with self.subTest(declaration=declaration), self.assertRaisesRegex(ValueError,'only declared weather'):
                command_for(PcSpellId.LIGHTNING_BLAST,**dict(options,unnatural_weather=[declaration]))

    def test_spawned_process_repeats_a_weather_miscast(self):
        source = generated_weather_scene()
        document = native_document(source)
        document['simulation']['master_seed'] = '174'
        request = parse_pc_melee_simulation_request(json.dumps(document)).request
        result = run_pc_melee_scenario(request.scenario,Random(request.seed_for(0)))
        self.assertTrue(effects(result,WEATHER))
        self.assertTrue(exposures(result))
        sequential = run_pc_melee_simulation(request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
