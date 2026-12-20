"""Previously enchanted blood and skulls use the native physical item owners."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_corpse_spells import ENEMY, corpse
from tests.integration.test_necromancy_item_spells import blood, skull, order, vitae_source
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import checks
from tests.unit.test_ingestion_models import exposure
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import AttackOutcome
from towr.domain.condition_models import Condition
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_necromancy_item_models import SKULL, VITAE, live_necromancy_items
from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, PcOngoingDispelCommitProof
from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof
from towr.domain.pc_vitae_models import PcVitaeProof, vitae_exposures
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def seed(spell, items, *, caster='pc', potency=3, days=None, access=()):
    return PcInitialSpellSeed(f'start:{spell.value}',spell.value,caster,potency,(),
        'gm:previous-release',access,target_item_ids=items,remaining_days=days)


class InitialNecromancyItemTests(PcPreparedAssertions, TestCase):
    def test_vial_treats_wound_and_consumes_only_its_actual_source(self):
        source = with_spells(unmemorised(vitae_source()),seed(VITAE,('vial',),days=2))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(source,restored)
        battle = run_pc_melee_scenario(restored,PrefixDice((10,)*13+(1,)*3))
        drink, = checks(battle,PcVitaeProof)
        self.assertTrue(drink.source.party[0].injury.conditions.has(Condition.DRAINED))
        self.assertFalse(drink.state.party[0].injury.conditions.has(Condition.DRAINED))
        self.assertFalse(drink.state.party[0].injury.conditions.has(Condition.BURDENED))
        self.assertTrue(drink.state.party[0].injury.wounds[0].treated)
        self.assertFalse(drink.state.party[0].injury.wounds[0].healed)
        self.assertFalse(live_necromancy_items(drink.state,VITAE))
        self.assertEqual(vitae_exposures(drink.state,'pc'),(drink.proof.exposure,))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(drink.state,drink.proof)
        self.assert_same(source,factory=lambda _:PrefixDice((10,)*13+(1,)*3))

    def test_vial_expires_by_remaining_days_and_requires_matching_species_for_drinking(self):
        source = unmemorised(vitae_source(species='dwarf',duration=True))
        source = with_spells(source,seed(VITAE,('vial',),days=2))
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        boundaries = checks(battle,PcSpellRoundAdvanceProof)
        self.assertEqual(tuple(bool(live_necromancy_items(step.state,VITAE)) for step in boundaries),(True,False,False))
        self.assertFalse(checks(battle,PcVitaeProof))
        self.assertFalse(vitae_exposures(battle.state,'pc'))

    def test_dawn_and_sunrise_before_first_round_count_as_one_day(self):
        source = unmemorised(vitae_source())
        scene = replace(source.battlefield,environment_boundaries=(
            PcEnvironmentBoundary('day:dawn','gm:dawn',1,EnvironmentMoment.DAWN),
            PcEnvironmentBoundary('day:sunrise','gm:sunrise',1,EnvironmentMoment.SUNRISE)))
        source = replace(source,battlefield=scene)
        for days,expected in ((1,False),(2,True)):
            with self.subTest(days=days):
                prepared = with_spells(source,seed(VITAE,('vial',),days=days))
                self.assertEqual(bool(live_necromancy_items(initial_pc_melee_state(prepared),VITAE)),expected)

    def test_npc_drinks_its_vial_before_ordinary_weapon_preparation(self):
        source = unmemorised(scenario_for(command_for(VITAE,count=1,initial_range='close',
            necromancy_corpses=[corpse('body',access=(ENEMY,))],blood_vials=[blood(caster=ENEMY)])))
        wizard = mage(champion=True)
        npc = replace(wizard,reason=3,willpower=10,
            wizard=replace(wizard.wizard,lores=('necromancy',),memorised_spells=()))
        toxin = exposure(target=ENEMY,anchor_actor_id=ENEMY,round_number=1,rating=8,
            environmental=True,failure_conditions=(Condition.DRAINED,))
        source = replace(source,enemies=(npc.participant(ENEMY),),
            battlefield=replace(source.battlefield,toxin_exposures=(toxin,)))
        source = with_spells(source,seed(VITAE,('vial',),caster=ENEMY,days=2))
        battle = run_pc_melee_scenario(source,PrefixDice(()))
        drink, = checks(battle,PcVitaeProof)
        self.assertEqual(drink.proof.item.caster_id,ENEMY)
        self.assertTrue(drink.source.enemy(ENEMY).state.injury.conditions.has(Condition.DRAINED))
        self.assertFalse(drink.state.enemy(ENEMY).state.injury.conditions.has(Condition.DRAINED))
        self.assertFalse(hasattr(drink.state.enemy(ENEMY).state,'fate'))

    def test_starting_skull_hits_or_returns_and_can_be_destroyed(self):
        source = unmemorised(scenario_for(command_for(SKULL,count=1,initial_range='close',
            necromancy_corpses=[corpse('body'),corpse('second')],
            thinking_skulls=[skull(),skull('other','second')],skull_orders=[order()],
            skull_strikes=[dict(actor_id=ENEMY,skull_id='skull',round_number=1,gm_confirmation_id='gm:strike')])))
        source = with_spells(source,seed(SKULL,('skull','other')))
        for dice,hit in ((Constant(1),True),(PrefixDice((10,)*3+(1,)*40),False)):
            with self.subTest(hit=hit):
                battle = run_pc_melee_scenario(source,dice)
                bash, = checks(battle,PcSkullAttackProof)
                self.assertEqual(bash.proof.result.outcome is AttackOutcome.HIT,hit)
                self.assertEqual(bash.source.round_state,bash.state.round_state)
                self.assertEqual(tuple(item.item_id for item in live_necromancy_items(bash.state,SKULL)),
                    ('other',) if hit else ('skull','other'))
                if not hit:
                    strike, = checks(battle,PcSkullBreakProof)
                    self.assertTrue(strike.proof.destroyed)
                self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assert_same(source,factory=lambda _:PrefixDice((10,)*3+(1,)*40))

    def test_skull_expires_at_victory_and_vial_keeps_its_days(self):
        source = unmemorised(scenario_for(command_for(SKULL,count=1,allies=1,initial_range='close',
            necromancy_corpses=[corpse('body')],thinking_skulls=[skull()],blood_vials=[blood()])))
        caster,ally = source.party
        ally = replace(ally,pc=replace(ally.pc,strength=10,weapon_skill=8,melee=9),talent_facts=None)
        npc = replace(source.enemies[0].definition.generated_components,toughness=1,agility=1,defence=2,
            talents=(),talent_facts=None)
        source = replace(source,party=(caster,ally),enemies=(npc.participant(ENEMY),))
        source = with_spells(source,seed(SKULL,('skull',)),seed(VITAE,('vial',),days=1))
        battle = run_pc_melee_scenario(source,Constant(1))
        end, = checks(battle,PcOngoingBattleEndProof)
        self.assertEqual(end.proof.instance_ids,(seed(SKULL,('skull',)).instance_id,))
        self.assertFalse(live_necromancy_items(battle.state,SKULL))
        self.assertTrue(live_necromancy_items(battle.state,VITAE))

    def test_both_initial_item_spells_use_the_normal_dispelling(self):
        source = unmemorised(scenario_for(command_for(SKULL,count=1,initial_range='close',
            necromancy_corpses=[corpse('body')],thinking_skulls=[skull()],blood_vials=[blood()])))
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        witness = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        source = replace(source,party=(caster,),enemies=(witness.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        for spell,item,days in ((SKULL,'skull',None),(VITAE,'vial',2)):
            with self.subTest(spell=spell):
                battle = run_pc_melee_scenario(with_spells(source,seed(spell,(item,),days=days,access=(ENEMY,))),Constant(1))
                step, = checks(battle,PcOngoingDispelCommitProof)
                self.assertTrue(step.proof.result.ended)
                self.assertTrue(live_necromancy_items(step.source,spell))
                self.assertFalse(live_necromancy_items(step.state,spell))

    def test_generated_necromancer_uses_confirmed_items_and_replay(self):
        document = generated_ward_document()
        actor = 'generated-npc:2'
        document['search_space']['allowed_magic_sources'][1]['magic'].update(lores=['necromancy'],memorised_spells=[])
        document['scene'].update(necromancy_corpses=[corpse('body',access=(actor,))],
            thinking_skulls=[skull(caster=actor)],blood_vials=[blood(caster=actor)],
            skull_orders=[order(caster=actor,target='pc')])
        common = dict(caster_id=actor,potency=3,gm_confirmation_id='gm:prior',
            accessible_actor_ids=[],recipient_ids=[])
        document['ongoing_spells'] = [
            dict(common,instance_id='start:skull',spell=SKULL.value,target_item_ids=['skull']),
            dict(common,instance_id='start:vial',spell=VITAE.value,target_item_ids=['vial'],remaining_days=2)]
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['scene']['range'] = 'close'
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        for index,changes in ((0,{'target_item_ids':['vial']}),(1,{'remaining_days':4}),
                (0,{'recipient_ids':['pc']}),(1,{'target_item_ids':['vial','skull']})):
            bad = deepcopy(document)
            bad['ongoing_spells'][index].update(changes)
            with self.subTest(changes=changes), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['ongoing_spells'].append(dict(bad['ongoing_spells'][0],instance_id='start:duplicate'))
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['scene']['necromancy_corpses'] = [corpse('pc',access=(actor,))]
        bad['scene']['thinking_skulls'][0]['corpse_id'] = 'pc'
        bad['scene']['blood_vials'][0]['corpse_id'] = 'pc'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        state = initial_pc_melee_state(replay.scenario)
        self.assertEqual(live_necromancy_items(state,SKULL)[0].caster_id,actor)
        self.assertEqual(live_necromancy_items(state,VITAE)[0].caster_id,actor)
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in replay.scenario.ongoing_spells),
            command.request.ongoing_spells)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
