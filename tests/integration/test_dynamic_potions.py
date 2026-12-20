from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import unittest
from jsonschema import ValidationError

from tests.support.pc_potion_scenarios import enhancement_source
from towr.adapters.dynamic_encounter_json import (parse_dynamic_encounter_request,
    execute_dynamic_encounter, encode_dynamic_encounter_result, validate_dynamic_encounter_document)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request, encode_pc_melee_simulation_result
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


class DynamicPotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        document = json.loads(Path('docs/examples/dynamic/search.request.json').read_text(encoding='utf-8'))
        document['party'] = document['party'][:1]
        document['party'][0]['consumables'] = [
            dict(id='healing',kind='healing_potion',quantity=2,characteristic=None),
            dict(id='enhancement',kind='enhancement_potion',quantity=2,characteristic='weapon_skill')]
        document['npc_count'] = dict(minimum=2,maximum=2)
        document['max_rounds'] = 2
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        cls.document = document
        cls.command = parse_dynamic_encounter_request(json.dumps(document))
        cls.result = execute_dynamic_encounter(cls.command)
        cls.report = json.loads(encode_dynamic_encounter_result(cls.command,cls.result))

    def test_current_request_preserves_both_items_and_report_has_actual_ordered_counts(self):
        self.assertEqual(self.report['source_request'], self.document)
        self.assertEqual(len(self.command.request.party[0].consumables),2)
        candidate = self.report['explored'][0]
        actor = self.document['party'][0]['actor_id']
        self.assertEqual([(item['actor_id'],item['item_id']) for item in candidate['potion_use_counts']],
            [(actor,'healing'),(actor,'enhancement')])
        source = candidate['replay']['scenario']['party'][0]
        self.assertEqual(source['consumables'],self.document['party'][0]['consumables'])

    def test_downloaded_replay_reproduces_outcomes_and_consumption(self):
        candidate = self.report['explored'][0]
        command = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        result = run_pc_melee_simulation(command.request)
        summary = summarize_pc_melee_simulation(result)
        self.assertEqual([dict(actor_id=item.actor_id,item_id=item.item_id,count=item.count)
            for item in summary.potion_use_counts], candidate['potion_use_counts'])
        encoded = json.loads(encode_pc_melee_simulation_result(command,summary))
        self.assertEqual(encoded['summary']['potion_use_counts'],candidate['potion_use_counts'])

    def test_result_cannot_omit_consumption_for_an_inventory_replay(self):
        invalid = deepcopy(self.report)
        del invalid['explored'][0]['potion_use_counts']
        with self.assertRaises(ValidationError):
            validate_dynamic_encounter_document(invalid,kind='result')


class GeneratedPotionSourceTests(unittest.TestCase):
    def test_allowed_stock_and_drink_source_survive_search_and_native_replay(self):
        document = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        document['party'] = document['party'][:1]
        document['party'][0]['consumables'] = []
        document['npc_count'] = dict(minimum=1,maximum=1)
        document['max_rounds'] = 2
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        stock = [dict(id='enhance-i',kind='enhancement_potion',quantity=1,characteristic='initiative')]
        drink = dict(tankard=True,tankard_events=[
            dict(id='fill',round_number=1,kind='fill',gm_confirmation_id='gm:fill',liquid_id='water',potable=True),
            dict(id='drink',round_number=1,kind='drink',gm_confirmation_id='gm:drink')])
        document['search_space'].update(consumables=[stock],enchanted_items=[drink],allowed_talents=[])
        command = parse_dynamic_encounter_request(json.dumps(document))
        result = execute_dynamic_encounter(command)
        candidate = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]
        self.assertEqual(len(candidate['potion_use_counts']),1)
        self.assertEqual(candidate['potion_use_counts'][0]['item_id'],'enhance-i')
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario.enemies[0].definition.generated_components
        self.assertEqual(source.enchanted_items.tankard,True)
        self.assertEqual(source.consumables[0].id,'enhance-i')
        rec = run_pc_melee_simulation(replay.request)
        self.assertEqual(summarize_pc_melee_simulation(rec).potion_use_counts[0].count,
            candidate['potion_use_counts'][0]['count'])
        self.assertEqual(run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1),rec)
        invalid=deepcopy(candidate)
        del invalid['potion_use_counts']
        report=json.loads(encode_dynamic_encounter_result(command,result))
        report['explored'][0]=invalid
        with self.assertRaises(ValidationError):
            validate_dynamic_encounter_document(report,kind='result')


    def test_potion_id_cannot_be_reused_by_generated_weapon_or_mutation(self):
        from random import Random
        from towr.application.dynamic_encounter import NpcSearchSpace
        from towr.domain.potion_models import ConsumableItem, ConsumableKind
        stock = (ConsumableItem('item:1',ConsumableKind.ENHANCEMENT,1,'strength'),)
        space = NpcSearchSpace(consumables=(stock,),allowed_talents=(),weapon_count=(1,2))
        rng = Random(23)
        npc = space.sample(rng)
        self.assertTrue(space.contains(npc))
        for _ in range(10):
            self.assertNotIn('item:1',{item.id for item in npc.weapons})
            npc=space.mutate(npc,rng)
            self.assertTrue(space.contains(npc))


class GeneratedEnchantedCombatTests(unittest.TestCase):
    def test_allowed_carpet_and_hail_use_survive_native_replay(self):
        from towr.domain.enchanted_item_models import EnchantedItems,HailArrowUse
        from towr.domain.generated_npc_models import GeneratedWeapon
        from towr.domain.pc_battlefield_models import PcAirspaceSpec
        from towr.adapters._pc_melee_scenario_json import scenario_document
        from tests.integration.test_hail_arrow_native import hail_source
        from tests.support.magic_weapon_battles import native_document
        source=hail_source(rounds=2)
        member=source.party[0]
        source=replace(source,party=(replace(member,enchanted_items=replace(member.enchanted_items,
            flying_carpet=True,carpet_dismount_rounds=(2,))),),
            facts=replace(source.facts,unmounted=False),
            battlefield=replace(source.battlefield,airspace=PcAirspaceSpec()))
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        self.assertEqual(scenario_document(restored)['party'][0]['enchanted_items']['flying_carpet'],True)
        from towr.application.dynamic_encounter import NpcSearchSpace
        from random import Random
        space=NpcSearchSpace(enchanted_items=(EnchantedItems(flying_carpet=True,
            hail_arrows=(HailArrowUse('arrow',1,'item:1','pc'),)),),
            weapon=(GeneratedWeapon.WARBOW,),weapon_count=(1,),mount=(None,),shield=(None,),allowed_talents=())
        npc=space.sample(Random(1))
        self.assertTrue(space.contains(npc))
        self.assertEqual(npc.weapons[0].kind.value,'warbow')
        self.assertTrue(npc.enchanted_items.flying_carpet)


    def test_dynamic_search_keeps_declared_combat_items_and_replay(self):
        document=json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        document['party']=document['party'][:1]
        actor=document['party'][0]['actor_id']
        document['party'][0]['consumables']=[]
        document['npc_count']=dict(minimum=1,maximum=1)
        document['max_rounds']=2
        document['targets']['started_rounds']=dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['scene'].update(range='medium',two_handed_max_range='extreme',
            airspace={'fall_hazard_rating':2,'open_sky_confirmed':True})
        items={'flying_carpet':True,'gauntlet':True,'hail_arrows':[
            {'id':'arrow','round_number':1,'weapon_source_id':'item:1','target_id':actor}]}
        document['search_space'].update(enchanted_items=[items],allowed_talents=[],weapon=['warbow'],
            weapon_count=[1],shield=[None],mount=[None],barding=[False])
        command=parse_dynamic_encounter_request(json.dumps(document))
        result=execute_dynamic_encounter(command)
        candidate=json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]
        replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source=replay.request.scenario.enemies[0].definition.generated_components
        self.assertTrue(source.enchanted_items.gauntlet)
        self.assertTrue(source.enchanted_items.flying_carpet)
        self.assertEqual(source.enchanted_items.hail_arrows[0].target_id,actor)
        rec=run_pc_melee_simulation(replay.request)
        self.assertEqual(run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1),rec)

    def test_fixed_gauntlet_requires_generated_champion_and_roundtrips(self):
        document=json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        document['party']=document['party'][:1]
        document['npc_count']=dict(minimum=1,maximum=1)
        document['max_rounds']=1
        document['targets']['started_rounds']=dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['party'][0]['equipment']['enchanted_items']={
            'gauntlet':True,'gauntlet_challenges':[
                {'id':'duel','round_number':1,'target_id':'generated-npc:1'}]}
        document['search_space'].update(allowed_talents=[],injury_policy=['minion','champion'])
        command=parse_dynamic_encounter_request(json.dumps(document))
        result=execute_dynamic_encounter(command)
        candidate=json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]
        replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        self.assertEqual(replay.request.scenario.enemies[0].definition.injury_policy.value,'champion')
        self.assertTrue(replay.request.scenario.party[0].enchanted_items.gauntlet)
        document['search_space']['injury_policy']=['minion']
        from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))


class FinalEnchantedSourceTests(unittest.TestCase):
    def test_ring_initial_nonwizard_and_platter_roundtrip_dynamic(self):
        document=json.loads(Path('docs/examples/dynamic/generated-oaken-shield.request.json').read_text())
        document['search_space'].pop('allowed_magic_sources',None)
        document['search_space']['enchanted_items']=[{}, {'ring_of_taal':{'strictures_observed':True}}]
        document['ongoing_spells'][0]['ring_cast']=True
        document['scene']['platter_of_peace']={
            'id':'meal','gm_confirmation_id':'gm:meal','diners':[
                {'actor_id':'pc'},{'actor_id':'generated-npc:1'}], 'end_round':2,'end_reason':'removed'}
        document['npc_count']['maximum']=2
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        command=parse_dynamic_encounter_request(json.dumps(document))
        result=execute_dynamic_encounter(command)
        candidate=json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]
        replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source=replay.request.scenario
        caster=source.enemies[1].definition.generated_components
        self.assertIsNone(caster.wizard)
        self.assertTrue(caster.enchanted_items.ring_of_taal.strictures_observed)
        self.assertTrue(source.ongoing_spells[0].ring_cast)
        self.assertEqual(source.battlefield.platter_of_peace,command.request.battlefield.platter_of_peace)
        sequential=run_pc_melee_simulation(replay.request)
        self.assertEqual(run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1),sequential)

    def test_initial_ring_sampling_and_mutation_keep_observed_taal(self):
        from random import Random
        from tests.unit.test_generated_faith_sources import faith_source
        from towr.adapters._generated_faith_json import generated_faith_sources_document
        from towr.domain.pc_taal_ring_models import initial_ring_available
        from towr.domain.talent_models import DeityId
        document=json.loads(Path('docs/examples/dynamic/generated-oaken-shield.request.json').read_text())
        space=document['search_space']
        space.pop('allowed_magic_sources',None)
        space['enchanted_items']=[{}, {'ring_of_taal':{'strictures_observed':True}}]
        observed=faith_source(DeityId.TAAL)
        breached=replace(observed,faith=replace(observed.faith,strictures_observed=False))
        space['allowed_faith_sources']=generated_faith_sources_document((breached,observed))
        document['ongoing_spells'][0]['ring_cast']=True
        request=parse_dynamic_encounter_request(json.dumps(document)).request
        for seed in range(12):
            member=request.sample_npc(Random(seed),index=1)
            self.assertTrue(initial_ring_available(member))
        member=request.sample_npc(Random(0),index=1)
        allowed=replace(request.space,enchanted_items=request._enchanted_choices(1))
        from unittest.mock import Mock
        def choose_compatible(choices):
            self.assertTrue(all(initial_ring_available(candidate) for candidate in choices))
            return choices[0]
        rng=Mock(wraps=Random(1))
        rng.choice.side_effect=choose_compatible
        self.assertTrue(initial_ring_available(allowed.mutate(member,rng,required_ring=True)))

    def test_horn_native_and_generated_search_roundtrip(self):
        from tests.integration.test_silver_horn_native import horn_source
        from tests.support.magic_weapon_battles import native_document
        native=horn_source()
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(native_document(native))).request.scenario,native)
        document=json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        document['party']=document['party'][:1]
        document['npc_count']=dict(minimum=1,maximum=1)
        document['max_rounds']=1
        document['targets']['started_rounds']=dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['scene'].update(range='medium',music_acoustics={'audible_confirmed':True,'blocked_zone_pairs':[]})
        items={'silver_horn':True,'silver_horn_uses':[{'id':'horn','round_number':1,'recipients':[
            {'actor_id':'generated-npc:1','choice':'advance','enemy_id':document['party'][0]['actor_id'],
             'zone_id':'arena:zone:1'}]}]}
        document['search_space'].update(enchanted_items=[items],allowed_talents=[],
            allowed_lore_sets=[[{'id':'music','magic':False}]])
        command=parse_dynamic_encounter_request(json.dumps(document))
        result=execute_dynamic_encounter(command)
        candidate=json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]
        replay=parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source=replay.request.scenario
        self.assertTrue(source.enemies[0].definition.generated_components.enchanted_items.silver_horn)
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.pc_silver_horn_models import PcSilverHornActionProof
        actual=run_pc_melee_scenario(source,Constant(1))
        self.assertTrue(any(type(row) is PcSilverHornActionProof for row in actual.state.history))
        rec=run_pc_melee_simulation(replay.request)
        self.assertEqual(run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1),rec)
        items['silver_horn_uses'][0]['recipients'][0]['zone_id']='arena:zone:99'
        from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))

    def test_generated_ring_and_horn_keep_real_sources(self):
        from random import Random
        from towr.application.dynamic_encounter import NpcSearchSpace
        from towr.domain.enchanted_item_models import EnchantedItems
        from towr.domain.pc_silver_horn_models import SilverHornUse,SilverHornRecipient,SilverHornChoice
        from towr.domain.pc_taal_ring_models import RingOfTaal
        from towr.domain.talent_models import TalentLoreFact
        items=EnchantedItems(ring_of_taal=RingOfTaal(True),silver_horn=True,silver_horn_uses=(
            SilverHornUse('horn',1,(SilverHornRecipient('generated-npc:1',SilverHornChoice.REMOVE_BROKEN),)),))
        space=NpcSearchSpace(enchanted_items=(items,),allowed_talents=(),allowed_lore_sets=((TalentLoreFact('music'),),))
        for seed in range(3):
            npc=space.sample(Random(seed))
            self.assertTrue(space.contains(npc))
            self.assertIsNone(npc.wizard)
            self.assertEqual(npc.enchanted_items,items)
            self.assertIn(TalentLoreFact('music'),npc.talent_facts.lores)
            self.assertIsNotNone(npc.leadership)


class PotionProcessParityTests(unittest.TestCase):
    def test_process_pickling_and_summary_preserve_real_potion_costs(self):
        source = enhancement_source(rounds=2)
        request = PcMeleeSimulationRequest(source,42,2)
        sequential = run_pc_melee_simulation(request)
        parallel = run_pc_melee_simulation_parallel(request,workers=2,batch_size=1)
        self.assertEqual(sequential,parallel)
        self.assertEqual(summarize_pc_melee_simulation(sequential),summarize_pc_melee_simulation(parallel))
        self.assertEqual(replace(parallel),parallel)
        self.assertGreater(sum(item.count for record in sequential.records for item in record.potion_use_counts),0)


if __name__ == '__main__':
    unittest.main()
