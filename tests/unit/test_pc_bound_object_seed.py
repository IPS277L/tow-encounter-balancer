"""C32 initial bound weapons retain real physical source and explicit GM facts."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from tests.integration.test_ongoing_dispelling_native import scene
from towr.adapters._ongoing_spell_json import initial_ongoing_spells_document,parse_initial_ongoing_spells
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError,parse_dynamic_encounter_request
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.domain.bound_spell_object_models import (
    BoundSpellObjectDestructionMethod as Method,BoundSpellWeaponObjectSource,
)
from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory


EXAMPLE=Path('docs/examples/dynamic/initial-spells.request.json')


def skilled_source():
    scenario=scene(include_dispeller=False)
    party=tuple(replace(member,pc=replace(member.pc,brawn=4)) for member in scenario.party)
    enemies=tuple(replace(enemy.definition.generated_components,brawn=4).participant(enemy.state.actor_id)
        for enemy in scenario.enemies)
    return replace(scenario,party=party,enemies=enemies)


def seed_for(scenario,actor,*,method=Method.OBVIOUS,target=None,hands=0):
    inventory=(initial_pc_weapon_inventory(scenario.participant(actor))
        if actor in scenario.pc_activation_order else
        next(row.state.weapon_inventory for row in initial_pc_npc_weapon_inventories(scenario)
            if row.state.actor_id==actor))
    unit=inventory.items[0]
    return PcBoundWeaponSeed(actor,unit.source_item_id,unit.unit_index,'gm:physical-method',method,target,hands),unit


def document():
    raw=json.loads(EXAMPLE.read_text(encoding='utf-8'))
    raw['party'][0]['skills']['brawn']=4
    raw['ongoing_spells'][0]['bound_object']=dict(kind='weapon',owner_actor_id='pc',
        source_item_id='weapon:1',unit_index=0,gm_confirmation_id='gm:physical-method',
        method='obvious',required_successes=None,hands_required=0)
    return raw


class PcBoundObjectSeedTests(TestCase):
    def test_real_pc_and_generated_enemy_units_bind_without_synthetic_trappings(self):
        scenario=skilled_source()
        for actor in ('pc1','minion1'):
            with self.subTest(actor=actor):
                seed,unit=seed_for(scenario,actor,method=Method.EXACTING_BRAWN,target=3,hands=2)
                permission=seed.bind(scenario,'actual:spell')
                self.assertIs(type(permission.object_source),BoundSpellWeaponObjectSource)
                self.assertEqual(permission.id,'actual:spell:bound-destruction')
                other=seed.bind(scenario,'another:spell')
                self.assertEqual(permission.object_source.reference,other.object_source.reference)
                self.assertNotEqual(permission.id,other.id)
                self.assertEqual(permission.object_source.reference.item_id,unit.id)
                self.assertEqual(permission.object_source.weapon,unit)
                self.assertEqual(permission.object_source.inventory_owner_actor_id,actor)
                self.assertEqual(permission.method,Method.EXACTING_BRAWN)
                self.assertEqual(permission.required_successes,3)
                self.assertEqual(permission.gm_confirmation_id,seed.gm_confirmation_id)
                self.assertEqual(seed.hands_required,2)
                self.assertFalse(hasattr(permission,'fate'))

    def test_source_stock_unit_index_selects_exactly_one_actual_throwing_unit(self):
        raw=document()
        actor=raw['party'][0]
        actor['characteristics']['ballistic_skill']=3
        actor['skills']['throwing']=4
        actor['equipment']['weapons'][0].update(weapon='throwing_axe',quantity=3)
        raw['ongoing_spells'][0]['bound_object']['unit_index']=1
        command=parse_dynamic_encounter_request(json.dumps(raw))
        scenario=command.request.scenario((command.request.space.sample(Random(0)),),'stack:candidate')
        row=scenario.ongoing_spells[0]
        inventory=initial_pc_weapon_inventory(scenario.participant('pc'))
        permission=row.bound_object.bind(scenario,row.instance.id)
        self.assertEqual(permission.object_source.weapon,inventory.items[1])
        self.assertNotEqual(permission.object_source.reference.item_id,inventory.items[0].id)
        self.assertEqual(permission.object_source.weapon.unit_index,1)
        self.assertEqual(len(inventory.items),3)

    def test_seed_retains_exact_types_method_target_and_explicit_hand_count(self):
        scenario=skilled_source()
        seed,_=seed_for(scenario,'pc1')
        for changes in ({'owner_actor_id':''},{'source_item_id':' '},{'gm_confirmation_id':''},
                {'unit_index':True},{'unit_index':-1},{'hands_required':True},{'hands_required':-1},
                {'hands_required':3},{'method':'obvious'},{'required_successes':1},
                {'method':Method.BRAWN},{'method':Method.EXACTING_BRAWN,'required_successes':True},
                {'method':Method.BRAWN,'required_successes':0}):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError)):
                replace(seed,**changes)
        for hands in (0,1,2):
            self.assertEqual(replace(seed,hands_required=hands).hands_required,hands)

    def test_missing_owner_stock_and_unit_are_rejected_before_binding(self):
        scenario=skilled_source()
        seed,_=seed_for(scenario,'pc1')
        for changes in ({'owner_actor_id':'absent'},{'source_item_id':'absent'},{'unit_index':1}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                replace(seed,**changes).bind(scenario,'actual:spell')
        from tests.support.pc_melee_fixtures import make_pc_melee_party_scenario
        opaque=make_pc_melee_party_scenario(pc_count=1,enemy_count=1)
        with self.assertRaisesRegex(ValueError,'real initial physical weapon inventory'):
            replace(seed,owner_actor_id='minion1').bind(opaque,'actual:spell')

    def test_brawn_methods_require_actual_owner_skill_but_obvious_destruction_does_not(self):
        scenario=skilled_source()
        member=scenario.party[0]
        scenario=replace(scenario,ongoing_spells=(),party=(replace(member,pc=replace(member.pc,brawn=None)),))
        seed,_=seed_for(scenario,'pc1')
        seed.bind(scenario,'actual:spell')
        for method in (Method.BRAWN,Method.EXACTING_BRAWN):
            with self.subTest(owner='pc1',method=method),self.assertRaisesRegex(ValueError,'actual Brawn'):
                replace(seed,method=method,required_successes=2).bind(scenario,'actual:spell')
        components=replace(scenario.enemies[0].definition.generated_components,brawn=None)
        scenario=replace(scenario,enemies=(components.participant('minion1'),))
        seed,_=seed_for(scenario,'minion1')
        seed.bind(scenario,'actual:spell')
        for method in (Method.BRAWN,Method.EXACTING_BRAWN):
            with self.subTest(owner='minion1',method=method),self.assertRaisesRegex(ValueError,'actual Brawn'):
                replace(seed,method=method,required_successes=2).bind(scenario,'actual:spell')

    def test_initial_seed_native_codec_and_candidate_rebinding_preserve_full_gm_source(self):
        scenario=skilled_source()
        bare=replace(scenario,ongoing_spells=())
        bound,_=seed_for(bare,'pc1',method=Method.BRAWN,target=2,hands=1)
        seed=replace(PcInitialSpellSeed.from_initial(scenario.ongoing_spells[0]),bound_object=bound)
        for battle_id in ('candidate:one','candidate:two'):
            candidate=replace(bare,id=battle_id)
            row=seed.bind(candidate)
            candidate=replace(candidate,ongoing_spells=(row,))
            self.assertEqual(row.instance.battle_id,battle_id)
            self.assertEqual(row.instance.bound_object,bound.bind(candidate,row.instance.id).object_source.reference)
            self.assertEqual(PcInitialSpellSeed.from_initial(row),seed)
            encoded=initial_ongoing_spells_document((row,))
            self.assertEqual(encoded[0]['bound_object']['hands_required'],1)
            self.assertEqual(encoded[0]['bound_object']['required_successes'],2)
            self.assertEqual(parse_initial_ongoing_spells(encoded,candidate,path='/ongoing_spells',
                error_type=PcMeleeInputError),(row,))
            from towr.adapters._pc_melee_scenario_json import scenario_document
            from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
            envelope=dict(schema_version='1',kind='pc_melee_simulation',request_id='bound:roundtrip',
                ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(candidate),
                simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))
            restored=parse_pc_melee_simulation_request(json.dumps(envelope))
            self.assertEqual(restored.request.scenario,candidate)

    def test_dynamic_fixed_ally_can_own_the_bound_weapon(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        raw=document()
        ally=mage()
        raw['npc_allies']=[dict(actor_id='ally:mage',npc=generated_components_document(ally))]
        unit=ally.weapons[0]
        raw['ongoing_spells'][0]['bound_object'].update(owner_actor_id='ally:mage',source_item_id=unit.id)
        command=parse_dynamic_encounter_request(json.dumps(raw))
        scenario=command.request.scenario((command.request.space.sample(Random(0)),),'actual:ally')
        row=scenario.ongoing_spells[0]
        permission=row.bound_object.bind(scenario,row.instance.id)
        actual=next(value.state.weapon_inventory for value in initial_pc_npc_weapon_inventories(scenario)
            if value.state.actor_id=='ally:mage')
        self.assertEqual(permission.object_source.weapon,actual.items[0])
        self.assertEqual(permission.object_source.inventory_owner_actor_id,'ally:mage')

    def test_dynamic_random_npc_or_missing_inventory_binding_is_rejected_before_search(self):
        original=document()
        for changes in ({'owner_actor_id':'generated-npc:1'},{'owner_actor_id':'absent'},
                {'source_item_id':'absent'},{'unit_index':20}):
            raw=deepcopy(original)
            raw['ongoing_spells'][0]['bound_object'].update(changes)
            with self.subTest(changes=changes),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))

    def test_current_json_schema_requires_complete_binding_and_method_specific_target(self):
        original=document()
        parse_dynamic_encounter_request(json.dumps(original))
        for changes in ({'kind':'trapping'},{'hands_required':True},{'hands_required':3},
                {'unit_index':True},{'method':'unrecognised'},{'method':'brawn'},
                {'required_successes':1},{'extra':True}):
            raw=deepcopy(original)
            raw['ongoing_spells'][0]['bound_object'].update(changes)
            with self.subTest(changes=changes),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))
        for name in original['ongoing_spells'][0]['bound_object']:
            raw=deepcopy(original)
            raw['ongoing_spells'][0]['bound_object'].pop(name)
            with self.subTest(missing=name),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))
        for method in ('brawn','exacting_brawn'):
            raw=deepcopy(original)
            raw['ongoing_spells'][0]['bound_object'].update(method=method,required_successes=2,hands_required=2)
            parsed=parse_dynamic_encounter_request(json.dumps(raw))
            self.assertEqual(parsed.request.ongoing_spells[0].bound_object.method.value,method)
            raw['party'][0]['skills'].pop('brawn')
            with self.assertRaisesRegex(DynamicEncounterInputError,'actual Brawn'):
                parse_dynamic_encounter_request(json.dumps(raw))
        raw=deepcopy(original)
        raw['ongoing_spells'][0]['bound_object']=None
        self.assertIsNone(parse_dynamic_encounter_request(json.dumps(raw)).request.ongoing_spells[0].bound_object)
