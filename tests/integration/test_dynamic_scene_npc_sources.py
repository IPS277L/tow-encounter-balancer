"""Dynamic scene source admission and search for new NPC mechanisms."""
from copy import deepcopy
import json
from random import Random
from unittest import TestCase

from tests.integration.test_dynamic_npc_special_sources import document
from towr.adapters.dynamic_encounter_json import (parse_dynamic_encounter_request, execute_dynamic_encounter,
    encode_dynamic_encounter_result)
from towr.domain.weapon_inventory_models import weapon_unit_id
from towr.domain.tool_inventory_models import tool_item_id


class DynamicSceneNpcSourcesTests(TestCase):
    def search(self, raw, predicate, *, process=False):
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(3):
            composition=tuple(command.request.sample_npc(Random(seed),index=index)
                for index in range(command.request.minimum_npcs))
            self.assertTrue(predicate(composition))
            command.request.scenario(composition, 'probe')
        result=execute_dynamic_encounter(command)
        self.assertTrue(result.finalists)
        self.assertTrue(all(predicate(row.composition) for row in (*result.explored,*result.validations)))
        self.assertEqual(json.loads(encode_dynamic_encounter_result(command,result))['source_request'],raw)
        if process:
            request=deepcopy(raw)
            request['execution']=dict(mode='process',workers=1)
            self.assertEqual(execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(request))),result)
        return result

    def test_pets_on_actual_generated_actor(self):
        raw=document()
        raw['scene']['trained_pets']=[dict(owner_id='generated-npc:1',kind='dog',gm_confirmation_id='gm:dog')]
        self.search(raw,lambda _:True,process=True)

    def test_lurker_and_persuasion(self):
        raw=document()
        raw['party'][0]['characteristics'].update(initiative=4,fellowship=4)
        raw['party'][0]['skills'].update(awareness=4,charm=4)
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:footpad',lurker=True,heard_it_all_before=True)]
        raw['scene']['prebattle_spots']=[dict(id='spot',observer_id='pc',footpad_id='generated-npc:1',gm_confirmation_id='gm:spot')]
        raw['scene']['persuade_opportunities']=[dict(id='deal',actor_id='pc',target_id='generated-npc:1',round_number=1,
            gm_confirmation_id='gm:deal',reason='Safe passage',skill='charm',outcome='withdraw')]
        self.search(raw,lambda row:row[0].support.lurker and row[0].stealth is not None and row[0].willpower is not None)

    def test_generated_weapon_professional_pride(self):
        raw=document()
        raw['npc_count']={'minimum':2,'maximum':2}
        raw['search_space']['weapon_count']=[1,2]
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:artisan',professional_pride=True)]
        raw['scene']['professional_pride_purchases']=[dict(id='purchase',buyer_id='generated-npc:1',artisan_id='generated-npc:2',
            gm_confirmation_id='gm:purchase',item_id=weapon_unit_id('generated-npc:1','item:2',0))]
        self.search(raw,lambda row:row[1].support.professional_pride and 'item:2' in {item.id for item in row[0].weapons})

    def test_pump_wagon_forces_actual_snotlings(self):
        raw=document()
        raw['search_space']['allowed_swarm_sources']=[dict(extermination_successes=5,gm_confirmation_id='gm:rats'),
            dict(extermination_successes=6,gm_confirmation_id='gm:snotlings')]
        raw['scene']['combat_vehicles']=[dict(id='pump',driver_id='generated-npc:1',kind='pump_wagon',gm_confirmation_id='gm:pump',initial_faults=3)]
        raw['scene']['vehicle_attacks']=[dict(id='attack',vehicle_id='pump',attacker_id='pc',round_number=1)]
        self.search(raw,lambda row:row[0].swarm is not None and row[0].swarm.extermination_successes==6,process=True)


    def test_dynamic_changeling_transformation(self):
        raw=document()
        raw['search_space'].update(armour=[None,'light_armour'],shield=[None],weapon=['staff'],weapon_count=[1],
            injury_policy=['minion','champion'],allowed_talents=[])
        raw['scene']['changelings']=[dict(actor_id='generated-npc:1',gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1)]
        from towr.domain.pc_changeling_models import validate_transformable_disguise
        def compatible(row):
            validate_transformable_disguise(row[0]);return True
        self.search(raw,compatible,process=True)

    def test_dynamic_changeling_return(self):
        raw=document()
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        raw['search_space'].update(armour=['heavy_armour'],shield=['shield'],weapon=['staff'],weapon_count=[1],
            injury_policy=['champion'],allowed_talents=[],strength=[2],toughness=[20])
        raw['party'][0]['characteristics'].update(toughness=20)
        raw['scene']['changelings']=[dict(actor_id='generated-npc:1',gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        self.search(raw,lambda row:row[0].mount is None,process=True)

    def test_generated_physical_theft_reserves_weapon_and_tool(self):
        raw=document()
        raw['npc_count']={'minimum':2,'maximum':2}
        raw['search_space']['weapon_count']=[1,2]
        raw['search_space']['allowed_grooming_kits']=[dict(id='kit',kind='grooming_kit',hands_required=1,location='carried')]
        raw['scene']['thievable_items']=[dict(id='weapon',owner_id='generated-npc:1',kind='trapping',gm_confirmation_id='gm:actual',
            physical=dict(kind='weapon',unit_id=weapon_unit_id('generated-npc:1','item:2',0))),
            dict(id='tool',owner_id='generated-npc:1',kind='trapping',gm_confirmation_id='gm:actual',
            physical=dict(kind='tool',unit_id=tool_item_id('generated-npc:1','kit')))]
        self.search(raw,lambda row:'item:2' in {item.id for item in row[0].weapons} and 'kit' in {item.id for item in row[0].tools})

    def test_dynamic_physical_theft_changes_holder_in_trials(self):
        raw=document()
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        raw['search_space'].update(weapon=['sword'],weapon_count=[2],initiative=[1],awareness=[2],
            toughness=[12],allowed_talents=[])
        raw['party'][0]['characteristics'].update(initiative=5,toughness=12)
        raw['party'][0]['skills'].update(dexterity=5,awareness=5)
        raw['scene']['thievable_items']=[dict(id='weapon',owner_id='generated-npc:1',kind='trapping',
            gm_confirmation_id='gm:actual',physical=dict(kind='weapon',unit_id=weapon_unit_id('generated-npc:1','item:2',0)))]
        raw['scene']['prebattle_pickpockets']=[dict(id='lift',thief_id='pc',owner_id='generated-npc:1',
            item_id='weapon',gm_confirmation_id='gm:pick')]
        self.search(raw,lambda row:len(row[0].weapons)==2,process=True)

    def test_arrival_theft_and_third_pickup_preserve_generated_positions_and_stock(self):
        from dataclasses import replace
        from tests.integration.test_beast_arrival_commands import dynamic_request,arrival_offer
        from tests.integration.test_distract_native import first_step
        from tests.integration.test_native_monstrosity import Constant
        from towr.adapters._faith_json import faith_scene_context_document
        from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from tests.support.magic_weapon_battles import native_document
        from towr.domain.faith_beast_goal_models import BeastGoalKind
        from towr.domain.pc_npc_ranged_source_models import possible_transferred_weapon_kinds
        from towr.domain.pc_thieving_blighter_models import PcThievingBlighterTheftProof,thievable_item_owner
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.domain.weapon_catalog import WeaponKind
        from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation

        raw=dynamic_request()
        raw['npc_count']={'minimum':2,'maximum':3}
        raw['party'][0]['characteristics'].update(initiative=4)
        raw['party'][0]['skills'].update(awareness=4)
        raw['search_space'].update(allowed_support_sources=[dict(gm_confirmation_id='gm:thief',thieving_blighter=True)],
            initiative=[4],dexterity=[4],awareness=[4],stealth=[4])
        context=arrival_offer(goal_kind=BeastGoalKind.HOLD,enemy='generated-npc:1')
        offer,=context.miracle_offers
        spec,=offer.reinforcements
        source=replace(spec.npc,initiative=3,awareness=3,
            weapons=(*spec.npc.weapons,WeaponItemSource('spare',WeaponKind.DAGGER,WeaponItemLocation.CARRIED,None)))
        context=replace(context,miracle_offers=(replace(offer,reinforcements=(replace(spec,npc=source),)),))
        raw['scene']['faith_context']=faith_scene_context_document(context)
        reference=dict(kind='miracle_reinforcement',owner_id='pc',source_id=offer.id,reinforcement_id=spec.id,occurrence=1)
        raw['scene']['thievable_items']=[dict(id='loot',owner_arrival_source=reference,kind='trapping',
            gm_confirmation_id='gm:loot',physical=dict(kind='weapon',source_item_id='spare'))]
        raw['scene']['thieving_blighter_attempts']=[dict(thief_id='generated-npc:1',owner_arrival_source=reference,
            item_id='loot',round_number=1,gm_confirmation_id='gm:theft')]
        raw['scene']['stolen_item_pickups']=[dict(actor_id='generated-npc:2',item_id='loot',round_number=1,
            gm_confirmation_id='gm:pickup')]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        request=command.request
        self.assertEqual(request._initial_spell_fixed_prefix(),2)
        composition=tuple(request.sample_npc(Random(index),index=index) for index in range(2))
        self.assertTrue(composition[0].support.thieving_blighter)
        scenario=request.scenario(composition,'arrival-theft')
        for actor in scenario.enemy_activation_order:
            self.assertEqual(possible_transferred_weapon_kinds(scenario,actor),(WeaponKind.DAGGER,))
        replay=parse_pc_melee_simulation_request(json.dumps(native_document(scenario))).request.scenario
        self.assertEqual(replay.battlefield,scenario.battlefield)
        theft=first_step(replay,PcThievingBlighterTheftProof,rng=Constant(1))
        proof=pc_melee_proof_event(theft.proof)
        self.assertTrue(proof.successful)
        arrival,=theft.state.reinforcements
        self.assertEqual(proof.attempt.owner_id,arrival.source.actor_id)
        self.assertEqual(proof.physical_receipt.item.physical.unit_id,weapon_unit_id(arrival.source.actor_id,'spare',0))
        self.assertEqual(thievable_item_owner(theft.state,'loot'),'generated-npc:1')
        result=execute_dynamic_encounter(command)
        report=json.loads(encode_dynamic_encounter_result(command,result))
        for candidate in (*report['explored'],*report['validations']):
            admitted=parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request.scenario
            self.assertEqual(admitted.battlefield.thievable_items,scenario.battlefield.thievable_items)
        for mutation in ('stock','owner','pickup'):
            with self.subTest(mutation=mutation):
                malformed=deepcopy(raw)
                if mutation=='stock':malformed['scene']['thievable_items'][0]['physical']['source_item_id']='missing'
                elif mutation=='owner':malformed['scene']['thievable_items'][0]['owner_arrival_source']['owner_id']='missing'
                else:malformed['scene']['stolen_item_pickups'][0]['actor_id']='generated-npc:3'
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(malformed))

    def test_vehicle_boarding_dynamic_generated_passenger(self):
        raw=document()
        raw['npc_count']={'minimum':2,'maximum':2}
        raw['scene']['combat_vehicles']=[dict(id='cart',driver_id='generated-npc:1',kind='trade_cart',
            gm_confirmation_id='gm:cart',traction_required=1,traction_present=1)]
        raw['scene']['vehicle_boardings']=[dict(id='board',vehicle_id='cart',actor_id='generated-npc:2',round_number=1,
            gm_confirmation_id='gm:board',mode='board')]
        self.search(raw,lambda row:row[0].mount is None and row[1].mount is None and row[1].endurance is not None,process=True)
