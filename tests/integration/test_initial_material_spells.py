"""Confirmed material damage and fire enter native combat before its first turn."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_final_necromancy_spells import roundtrip
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import checks
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_extinguish_models import PcExtinguishProof
from towr.domain.pc_initial_material_models import PcInitialCombustion, PcInitialRustDestruction, PcInitialSmash
from towr.domain.pc_magic_models import PcPettyHazardExposure
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_rust_models import RustDamage, rust_damage, rust_object_disabled
from towr.domain.pc_smash_models import smash_scene_object_disabled
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

ENEMY = 'generated-npc:1'
FIRE = PcSpellId.SPONTANEOUS_COMBUSTION


def rust(identifier, kind, **facts):
    return dict(id=identifier, kind=kind, gm_confirmation_id='gm:prior-rust', **facts)


def smash(identifier, **facts):
    return dict(id=identifier, caster_id='pc', touch_confirmed=True, mundane_confirmed=True,
        size_or_part_confirmed=True, gm_confirmation_id='gm:prior-smash',
        thresholds=[dict(minimum_potency=1, damage='disabled'), dict(minimum_potency=3, damage='destroyed')], **facts)


def burning_object(zone=0):
    return dict(id='tree',zone=zone,minimum_potency=2,gm_confirmation_id='gm:tree',initially_burning=True,
        hazard=dict(rating=1,avoidance_skill='endurance',inflicts_wound=False,failure_conditions=['prone'],
            triggers=['appearance','entry','turn_end']))


class InitialMaterialSpellsTests(PcPreparedAssertions, TestCase):
    def test_destroyed_weapon_and_disabled_object_open_once_without_casting_or_opposition(self):
        scene = dict(rust_objects=[rust('blade','weapon',owner_id=ENEMY,weapon_source_id='item:1',initially_destroyed=True),
            rust('lock','mechanism',zone=0,initially_destroyed=True)],
            smash_objects=[smash('door',zone=2,initial_potency=1)])
        source = unmemorised(scenario_for(command_for(FIRE,count=1,initial_range='close',**scene)))
        self.assertEqual(roundtrip(source),source)
        battle = run_pc_melee_scenario(source,Constant(1))
        weapon,lock = checks(battle,PcInitialRustDestruction)
        door, = checks(battle,PcInitialSmash)
        unit = weapon.state.enemy(ENEMY).state.weapon_inventory.items[0]
        self.assertIs(unit.location,WeaponItemLocation.SPENT)
        self.assertTrue(rust_object_disabled(lock.state,'lock'))
        self.assertTrue(smash_scene_object_disabled(door.state,'door'))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assertEqual(rust_damage(battle.state),{'blade':RustDamage.DESTROYED,'lock':RustDamage.DESTROYED})
        proof = pc_melee_proof_event(weapon.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(weapon.source,replace(proof,result=replace(proof.result,damage=RustDamage.RUSTED)))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(weapon.state,proof)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_smash_of_held_weapon_preserves_source_and_never_rerolls_athletics(self):
        from towr.domain.pc_smash_models import PcSmashOpposition
        source = unmemorised(scenario_for(command_for(PcSpellId.SMASH,count=1,initial_range='close',
            smash_objects=[smash('weapon',owner_id=ENEMY,weapon_source_id='item:1',initial_potency=1)])))
        battle = run_pc_melee_scenario(source,Constant(1))
        destroyed, = checks(battle,PcInitialSmash)
        before = destroyed.source.enemy(ENEMY).state.weapon_inventory.items[0]
        after = destroyed.state.enemy(ENEMY).state.weapon_inventory.items[0]
        self.assertEqual(after.source,before.source)
        self.assertIs(after.location,WeaponItemLocation.SPENT)
        self.assertFalse(checks(battle,PcSmashOpposition))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_initial_rust_destruction_removes_armour_shield_and_barding(self):
        from towr.domain.armour_models import ArmourLoadout,BodyArmour,HelmetKind,ShieldKind
        from towr.domain.pc_armour_models import actor_armour
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_npc_shield_models import NpcShieldLocation
        from towr.domain.pc_companion_models import mount_companion_actor_id
        from tests.integration.test_c26_npc_magic_native import mage, GeneratedWeapon, initial_generated_weapons
        base = unmemorised(scenario_for(command_for(FIRE,count=1,initial_range='close')))
        npc = replace(mage(),strength=2,mount=CombatMount.HORSE,
            armour=ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY,HelmetKind.HELMET,ShieldKind.SHIELD,True),
            weapons=initial_generated_weapons(GeneratedWeapon.SWORD))
        from towr.domain.pc_rust_models import PcRustObject,RustObjectKind
        rows = tuple(PcRustObject(kind.value,kind,'gm:destroyed',owner_id=ENEMY,initially_destroyed=True)
            for kind in (RustObjectKind.BODY_ARMOUR,RustObjectKind.HELMET,RustObjectKind.SHIELD,RustObjectKind.BARDING))
        source = replace(base,enemies=(npc.participant(ENEMY),),facts=replace(base.facts,unmounted=False),
            battlefield=replace(base.battlefield,rust_objects=rows))
        battle = run_pc_melee_scenario(source,Constant(1))
        first,*_,last = checks(battle,PcInitialRustDestruction)
        self.assertTrue(first.source.enemy(ENEMY).state.injury.conditions.has(Condition.BURDENED))
        self.assertFalse(first.state.enemy(ENEMY).state.injury.conditions.has(Condition.BURDENED))
        self.assertEqual(actor_armour(last.state,ENEMY),ArmourLoadout())
        self.assertIsNone(last.state.enemy(ENEMY).state.weapon_inventory.shield_hand)
        self.assertIs(last.state.npc_shields[0].location,NpcShieldLocation.DESTROYED)
        mount = mount_companion_actor_id(ENEMY)
        self.assertEqual(next(row.snapshot.state.current_resilience.bonus for row in last.state.companions
            if row.snapshot.state.actor_id == mount),0)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_initial_magical_fire_preserves_rating_and_uses_actual_extinguish(self):
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = unmemorised(scenario_for(command_for(FIRE,count=1,initial_range='close',
            initial_burning_actors=[dict(actor_id=ENEMY,potency=4,gm_confirmation_id='gm:prior-fire')])))
        self.assertEqual(roundtrip(source),source)
        failed = run_pc_melee_scenario(source,Constant(10))
        opening, = checks(failed,PcInitialCombustion)
        self.assertEqual(opening.state.enemy(ENEMY).state.injury.conditions.magical_fire_hazard_rating,4)
        hazard, = checks(failed,PcWeaponHazardProof)
        self.assertEqual(pc_melee_proof_event(hazard.proof).request.exposure.rating,4)
        recovered = run_pc_melee_scenario(source,Constant(1))
        extinguish, = checks(recovered,PcExtinguishProof)
        self.assertEqual(extinguish.state.enemy(ENEMY).state.injury.conditions.ablaze_rating,0)
        self.assertFalse(completed_casting_proofs(recovered.state.history))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_existing_object_fire_uses_entry_and_turn_end_without_repeating_appearance(self):
        source = unmemorised(scenario_for(command_for(FIRE,count=1,initial_range='extreme',
            combustible_objects=[burning_object(2)])))
        battle = run_pc_melee_scenario(source,Constant(1))
        exposures = [pc_melee_proof_event(step.proof) for step in checks(battle,PcPettyHazardExposure)]
        self.assertTrue(any(':entry:' in proof.id for proof in exposures))
        self.assertTrue(all(':appearance:' not in proof.id for proof in exposures))
        self.assertTrue(all(proof.task.ambient_hazard_id == 'tree' for proof in exposures))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_dynamic_replay_and_strict_material_declarations(self):
        from tests.integration.test_dynamic_initial_spells import generated_ward_document
        doc = generated_ward_document()
        doc.pop('ongoing_spells')
        doc['scene'].update(rust_objects=[rust('blade','weapon',owner_id=ENEMY,weapon_source_id='item:1',initially_destroyed=True)],
            smash_objects=[smash('door',zone=0,initial_potency=2)],combustible_objects=[burning_object()],
            initial_burning_actors=[dict(actor_id='generated-npc:2',potency=2,gm_confirmation_id='gm:prior-fire')])
        doc['max_rounds'] = 1
        doc['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        doc['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        doc['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(doc))
        self.assertEqual(command.request._initial_spell_fixed_prefix(),2)
        for field, update in (('rust_objects',dict(initially_rusted=True)),('rust_objects',dict(owner_id='missing')),
                ('smash_objects',dict(initial_potency=0)),('initial_burning_actors',dict(potency=True)),
                ('initial_burning_actors',dict(actor_id='missing')),('combustible_objects',dict(initially_burning=1))):
            bad = deepcopy(doc)
            bad['scene'][field][0].update(update)
            with self.subTest(field=field,update=update),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]['replay']
        simulation = parse_pc_melee_simulation_request(json.dumps(replay)).request
        for name in ('rust_objects','smash_objects','initial_burning_actors','combustible_objects'):
            self.assertEqual(getattr(simulation.scenario.battlefield,name),getattr(command.request.battlefield,name))
        self.assertEqual(run_pc_melee_simulation(simulation),run_pc_melee_simulation_parallel(simulation,workers=2,batch_size=1))

    def test_destroyed_weighted_net_is_unavailable_in_both_banks_and_backup_remains(self):
        from random import Random
        from tests.integration.test_dynamic_weighted_net import document
        from towr.domain.pc_weighted_net_models import PcNetLocation
        raw = document()
        raw['party'] = raw['party'][:1]
        raw['scene']['smash_objects'] = [smash('net',owner_id=raw['party'][0]['actor_id'],
            weapon_source_id=raw['party'][0]['equipment']['weapons'][0]['id'],initial_potency=3)]
        raw['scene']['smash_objects'][0]['caster_id'] = raw['party'][0]['actor_id']
        raw['scene']['rust_objects'] = [rust('enemy-net','weapon',owner_id=ENEMY,weapon_source_id='item:1',initially_destroyed=True)]
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        source = request.scenario((request.sample_npc(Random(0),index=0),),'material:net')
        battle = run_pc_melee_scenario(source,Constant(1))
        opening, = checks(battle,PcInitialSmash)
        self.assertTrue(all(row.location is PcNetLocation.SPENT for row in opening.state.weighted_nets))
        self.assertTrue(any(unit.location is not WeaponItemLocation.SPENT for unit in opening.state.party[0].weapon_inventory.items))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_existing_mundane_fire_is_warded_but_initial_magical_rating_survives(self):
        from tests.integration.test_initial_battle_spells import AEGIS, prior_spell, with_spells
        from towr.domain.pc_fire_spell_models import exposed_fire_rating
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.pc_actor_models import pc_actor_injury
        source = unmemorised(scenario_for(command_for(AEGIS,count=1,initial_range='close',
            initial_burning_actors=[dict(actor_id='pc',potency=4,gm_confirmation_id='gm:prior-fire')],
            combustible_objects=[burning_object()])))
        source = with_spells(source,prior_spell(AEGIS,('pc',),potency=3))
        source = replace(source,battlefield=replace(source.battlefield,faith_context=FaithSceneContext('gm:scene',(),())))
        result = run_pc_melee_scenario(source,Constant(10))
        opening, = checks(result,PcInitialCombustion)
        self.assertIs(type(opening.proof),PcFaithCombatProof)
        conditions = pc_actor_injury(opening.state,'pc').conditions
        self.assertEqual(exposed_fire_rating(opening.state,'pc',conditions),4)
        self.assertEqual(conditions.magical_fire_hazard_rating,4)
        self.assertEqual(opening.state.participant('pc').fate,opening.source.participant('pc').fate)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_destroyed_item_conflicts_with_initial_enchantment_and_initial_fire_needs_body(self):
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_bilocation import declaration, seed
        from tests.integration.test_initial_item_spells import prepared_sword, prior_item, SWORD
        from towr.domain.pc_rust_models import PcRustObject, RustObjectKind
        from towr.domain.pc_initial_material_models import PcInitialBurningActor
        source = with_spells(prepared_sword(),prior_item(SWORD,'pc',weapon_source_item_id='weapon:1'))
        destroyed = PcRustObject('blade',RustObjectKind.WEAPON,'gm:prior',owner_id='pc',
            weapon_source_id='weapon:1',initially_destroyed=True)
        with self.assertRaisesRegex(ValueError,'intact physical weapon'):
            replace(source,battlefield=replace(source.battlefield,rust_objects=(destroyed,)))
        source = unmemorised(scenario_for(command_for(PcSpellId.BILOCATION,count=1,
            initial_range='close',bilocations=[declaration()])))
        source = with_spells(source,seed('pc'))
        with self.assertRaisesRegex(ValueError,'physical body source'):
            replace(source,battlefield=replace(source.battlefield,
                initial_burning_actors=(PcInitialBurningActor('pc',3,'gm:prior'),)))
