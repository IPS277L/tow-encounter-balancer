"""Arcane equipment uses real Wizard and physical sources in both JSON1 families."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.unit.test_c24_common_actor_sources import document
from tests.unit.test_c26_magic_sources import magic_source
from tests.unit.test_generated_inventory_sampling import ChooseCandidate, space
from towr.adapters._pc_melee_scenario_json import generated_magic_sources_document, generated_components_document, scenario_document
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.arcane_item_models import ArcaneItems, CrystalBallStudy, WyrdstoneUse
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.tool_inventory_models import ToolItemSource, ToolKind
from towr.domain.weapon_inventory_models import WeaponItemLocation


def bundle():
    source=magic_source(spells=(PcSpellId.LIGHTNING_BLAST,))
    items=ArcaneItems(book_of_ashur='ashur',book_literacy_confirmed=True,
        staff_of_power='item:1',crystal_ball=True,
        crystal_ball_studies=(CrystalBallStudy(1,'r1:pc:attack'),),
        dispel_scrolls=('r1:pc:casting:execute:counter:15:generated-npc:1:willpower',),
        wyrdstone=(WyrdstoneUse('r1:generated-npc:1:willpower',3),))
    return replace(source,wizard=replace(source.wizard,arcane_items=items),tools=(
        ToolItemSource('ashur',ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None),))


class ArcaneItemSourceTests(TestCase):
    def test_allowed_source_samples_actual_staff_and_book_and_numeric_profiles(self):
        source=bundle()
        allowed=space(weapon=(GeneratedWeapon.STAFF,GeneratedWeapon.SWORD),weapon_count=(1,),
            allowed_magic_sources=(source,))
        for seed in range(4):
            npc=allowed.sample(Random(seed),required_magic=source)
            self.assertTrue(allowed.contains(npc))
            self.assertEqual(npc.wizard,source.wizard)
            self.assertEqual(npc.tools,source.tools)
            self.assertEqual(npc.weapons[0].kind.value,'staff')
            self.assertIsNotNone(npc.awareness)
            self.assertIsNotNone(npc.initiative)
            raw=generated_components_document(npc)
            self.assertEqual(parse_character_file(json.dumps(raw),'npc'),raw)
            changed=allowed.mutate(npc,ChooseCandidate(lambda row:row.wizard is None))
            self.assertFalse(changed.tools)
            self.assertTrue(allowed.contains(changed))
            self.assertEqual(allowed.resample_numeric((npc,),Random(1)).composition[0].wizard,npc.wizard)
        with self.assertRaisesRegex(ValueError,'Staff of Power'):
            space(weapon=(GeneratedWeapon.SWORD,),allowed_magic_sources=(source,))

    def test_optional_hail_source_cannot_replace_required_staff(self):
        from towr.domain.enchanted_item_models import EnchantedItems,HailArrowUse
        wizard=bundle()
        hail=EnchantedItems(hail_arrows=(HailArrowUse('arrow',1,'item:1','pc'),))
        allowed=space(weapon=(GeneratedWeapon.STAFF,GeneratedWeapon.WARBOW),weapon_count=(1,),
            allowed_magic_sources=(wizard,),enchanted_items=(EnchantedItems(),hail),shield=(None,))
        for seed in range(4):
            npc=allowed.sample(Random(seed),required_magic=wizard)
            self.assertEqual(npc.weapons[0].kind.value,'staff')
            self.assertEqual(npc.enchanted_items,EnchantedItems())
            self.assertTrue(allowed.contains(npc))

    def test_current_dynamic_and_native_roundtrip_bind_only_actual_battle_ids(self):
        raw=document('elemental-mage')
        pc=raw['party'][0]
        pc['equipment']['weapons'][0]['weapon']='staff'
        pc['equipment']['tools']=[dict(id='ashur',kind='grimoire',hands_required=1,location='carried')]
        pc['characteristics']['initiative']=3
        pc['skills']['awareness']=5
        pc['magic']['arcane_items']=dict(book_of_ashur='ashur',book_literacy_confirmed=True,
            staff_of_power=pc['equipment']['weapons'][0]['id'],crystal_ball=True,
            crystal_ball_studies=[dict(round_number=1,attack_id='r1:generated-npc:1:attack')],
            wyrdstone=[dict(test_id='r1:'+pc['actor_id']+':willpower',successes=2)])
        source=bundle()
        raw['search_space']=dict(document('npc-magic')['search_space'],weapon=['staff'],weapon_count=[1],allowed_magic_sources=generated_magic_sources_document((source,)))
        self.assertEqual(parse_character_file(json.dumps(pc),'player'),pc)
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        npc=request.space.sample(Random(1),required_magic=source)
        native=request.scenario((npc,), 'arcane-roundtrip')
        self.assertEqual(native.party[0].wizard.arcane_items.crystal_ball_studies[0].attack_id,
            native.id+':r1:generated-npc:1:attack')
        self.assertEqual(native.enemies[0].definition.generated_components.wizard.arcane_items.wyrdstone[0].test_id,
            native.id+':r1:generated-npc:1:willpower')
        self.assertEqual(npc.wizard,source.wizard)
        wire=dict(schema_version='1',kind='pc_melee_simulation',request_id=native.id,
            ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(native),
            simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(wire)).request.scenario,native)
        malformed=deepcopy(raw)
        malformed['party'][0]['magic']['arcane_items']['staff_of_power']='not-a-staff'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(malformed))
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(malformed['party'][0]),'player')

    def test_closed_sources_reject_forged_and_overspent_declarations(self):
        with self.assertRaises(ValueError):
            ArcaneItems(crystal_ball_studies=(CrystalBallStudy(1,'attack'),))
        with self.assertRaises(ValueError):
            ArcaneItems(dispel_scrolls=('test','test'))
        with self.assertRaises(ValueError):
            ArcaneItems(wyrdstone=(WyrdstoneUse('test'),WyrdstoneUse('test')))
        with self.assertRaises(ValueError):
            WyrdstoneUse('test',True)
        source=bundle()
        raw=generated_magic_sources_document((source,))[0]
        raw['magic']['arcane_items']['unknown']=True
        from towr.adapters._pc_melee_scenario_json import parse_generated_magic_sources
        with self.assertRaises(DynamicEncounterInputError):
            parse_generated_magic_sources([raw],path='/magic',error_type=DynamicEncounterInputError)

    def test_dynamic_search_parallel_replay_keeps_actual_item_declarations(self):
        from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result,execute_dynamic_encounter
        raw=document('elemental-mage')
        raw['search_space']=dict(document('npc-magic')['search_space'],weapon=['staff'],weapon_count=[1],
            allowed_magic_sources=[],allowed_talents=[])
        raw['max_rounds']=1
        raw['npc_count']=dict(minimum=1,maximum=1)
        raw['targets']['started_rounds']=dict(numerator=1,denominator=1)
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        pc=raw['party'][0]
        pc['equipment']['weapons'][0]['weapon']='staff'
        pc['magic']['arcane_items']=dict(staff_of_power=pc['equipment']['weapons'][0]['id'],
            wyrdstone=[dict(test_id='r1:'+pc['actor_id']+':willpower',successes=2)])
        command=parse_dynamic_encounter_request(json.dumps(raw))
        sequential=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        process=parse_dynamic_encounter_request(json.dumps(dict(raw,execution=dict(mode='process',workers=1))))
        parallel=json.loads(encode_dynamic_encounter_result(process,execute_dynamic_encounter(process)))
        for field in ('explored','validations'):
            self.assertEqual(sequential[field],parallel[field])
            candidate,=sequential[field]
            replay=candidate['replay']
            source=parse_pc_melee_simulation_request(json.dumps(replay)).request.scenario
            self.assertEqual(source.party[0].wizard.arcane_items.wyrdstone[0].test_id,
                source.id+':r1:'+pc['actor_id']+':willpower')

    def test_book_and_crystal_in_familiar_bundle(self):
        from tests.unit.test_generated_familiar_sources import source as familiar_source
        from towr.domain.talent_catalog import FamiliarEffect
        base=familiar_source(FamiliarEffect.BOOKREST,wizard=True)
        magic=bundle()
        base=replace(base,wizard=magic)
        allowed=space(weapon=(GeneratedWeapon.STAFF,),weapon_count=(1,),allowed_familiar_sources=(base,))
        npc=allowed.sample(Random(1),required_familiar=base)
        self.assertTrue(allowed.contains(npc))
        self.assertEqual(npc.tools,magic.tools)
        self.assertIsNotNone(npc.awareness)
        self.assertEqual(npc.wizard.arcane_items,magic.wizard.arcane_items)
