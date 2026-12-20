"""Previously enchanted weapons and finite ammunition through actual combat."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_battle_object_spells import ammunition_command, arrows_fired, enchantment
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import AttackOutcome
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_formal_buff_models import active_formal_effects
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_smash_models import weapon_temporarily_magical
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import weapon_unit_id
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


AMMO = PcSpellId.IGNITE_MISSILES
SWORD = PcSpellId.FLAMING_SWORD
ENEMY = 'generated-npc:1'


def prior_item(spell, recipient, *, remaining=2, access=(), **item):
    return PcInitialSpellSeed('initial:'+spell.value,spell.value,'pc',4,(recipient,),
        'gm:previous-release',access,remaining_turns=remaining,**item)


def prepare_ammunition(*, shots, turns, rounds=3, access=()):
    source = scenario_for(ammunition_command(shots=shots,rounds=rounds))
    caster, archer = source.party
    caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=()))
    source = replace(source,party=(caster,archer))
    return with_spells(source,prior_item(AMMO,'archer',remaining=turns,access=access,ammunition_batch_id='batch'))


def prepared_sword():
    source = scenario_for(command_for(SWORD,count=1,initial_range='close'))
    caster, = source.party
    caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=()))
    return replace(source,party=(caster,))


class InitialItemSpellTests(PcPreparedAssertions, TestCase):
    def test_ammunition_debits_actual_shots_from_the_initial_remainder_including_a_miss(self):
        source = prepare_ammunition(shots=1,turns=3)
        success = run_pc_melee_scenario(source,Constant(1))
        shots = arrows_fired(success)
        self.assertEqual([enchantment(row) for row in shots],[(1,),(),()])
        self.assertFalse(completed_casting_proofs(success.state.history))
        # The mage attacks first, then the archer rolls four dice.
        miss = run_pc_melee_scenario(source,PrefixDice((1,)*3+(10,)*4+(1,)*30))
        missed_shots = arrows_fired(miss)
        self.assertIs(missed_shots[0].execution.resolution.attack.outcome,AttackOutcome.MISS)
        self.assertEqual([enchantment(row) for row in missed_shots],[(1,),(),()])

    def test_ammunition_expiry_uses_the_casters_clock_even_with_unused_arrows(self):
        source = prepare_ammunition(shots=9,turns=2)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        result = run_pc_melee_scenario(restored,Constant(1))
        self.assertEqual([enchantment(row) for row in arrows_fired(result)],[(1,),(),()])
        self.assert_same(restored,factory=lambda _:Constant(1))
        caster, archer = source.party
        caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=(AMMO,)))
        result = run_pc_melee_scenario(replace(source,party=(caster,archer)),Constant(1))
        self.assertFalse(completed_casting_proofs(result.state.history))

    def test_flaming_sword_applies_to_the_selected_weapon_from_the_first_attack(self):
        source = prepared_sword()
        member, = source.party
        weapon, = member.combat_equipment
        source = replace(source,party=(replace(member,combat_equipment=(weapon,
            replace(weapon,id='backup',location=type(weapon.location).CARRIED,hand=None))),))
        initial = prior_item(SWORD,'pc',remaining=1,weapon_source_item_id=weapon.id)
        enchanted = with_spells(source,initial)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(enchanted))).request.scenario
        self.assertEqual(restored,enchanted)
        result = run_pc_melee_scenario(restored,Constant(1))
        attack = next(row for row in result.steps if type(row.proof) is PcAttackProof and row.proof.request.actor_id=='pc')
        self.assertEqual(attack.proof.execution.resolution.target_state.conditions.magical_fire_hazard_rating,2)
        unit = weapon_unit_id('pc',weapon.id,0)
        self.assertTrue(weapon_temporarily_magical(attack.source,unit))
        self.assertFalse(weapon_temporarily_magical(result.state,unit))
        backup = with_spells(source,replace(initial,weapon_source_item_id='backup'))
        result = run_pc_melee_scenario(backup,Constant(1))
        attack = next(row.proof for row in result.steps if type(row.proof) is PcAttackProof and row.proof.request.actor_id=='pc')
        self.assertEqual(attack.execution.resolution.target_state.conditions.magical_fire_hazard_rating,0)

    def test_dispel_ends_an_ongoing_enchantment_on_a_physical_weapon(self):
        source = prepared_sword()
        member, = source.party
        member = replace(member,pc=replace(member.pc,reason=1,willpower=1),
            talent_facts=replace(member.talent_facts,reason=1))
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        source = replace(source,party=(member,),enemies=(enemy.participant(ENEMY),))
        source = with_spells(source,prior_item(SWORD,'pc',access=(ENEMY,),weapon_source_item_id='weapon:1'))
        result = run_pc_melee_scenario(source,Constant(1))
        step, = (row for row in result.steps if type(pc_melee_proof_event(row.proof)) is PcOngoingDispelCommitProof)
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.result.ended)
        self.assertEqual(proof.live_effect_target_ids,('pc',))
        unit = weapon_unit_id('pc','weapon:1',0)
        self.assertTrue(active_formal_effects(step.source,SWORD,unit))
        self.assertFalse(active_formal_effects(step.state,SWORD,unit))
        self.assertEqual(step.source.participant('pc').weapon_inventory,step.state.participant('pc').weapon_inventory)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source,replace(proof,live_effect_target_ids=(ENEMY,)))

    def test_generated_equipment_is_preserved_in_sampling_mutation_and_executable_replay(self):
        doc = generated_ward_document()
        doc['party'][0]['magic'].update(lores=['elementalism'],memorised_spells=[])
        doc['search_space'].update(weapon=['sword','shortbow','pistol'],weapon_count=[1,2],toughness=[15])
        doc['search_space']['allowed_magic_sources'][1]['magic']['memorised_spells'] = []
        doc['scene']['ignite_missiles'] = [dict(id='npc:arrows',recipient_id=ENEMY,
            ammunition='arrows',shot_count=1,gm_confirmation_id='gm:arrows')]
        sword = dict(instance_id='start:sword',spell=SWORD.value,caster_id='pc',potency=4,
            remaining_turns=3,recipient_ids=[ENEMY],weapon_source_item_id='item:2',
            gm_confirmation_id='gm:sword',accessible_actor_ids=[])
        ammo = dict(sword,instance_id='start:arrows',spell=AMMO.value,caster_id='generated-npc:2',
            ammunition_batch_id='npc:arrows')
        ammo.pop('weapon_source_item_id')
        doc['ongoing_spells'] = [sword,ammo]
        doc['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,
            top_k=1,max_total_trials=2)
        doc['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(doc))
        request = command.request
        rng = Random(31)
        required = request._required_spell_items(0)
        npc = request.sample_npc(rng,index=0)
        for _ in range(3):
            self.assertEqual({row.kind for row in npc.weapons},{WeaponKind.SWORD,WeaponKind.SHORTBOW})
            self.assertEqual(next(row.kind for row in npc.weapons if row.id=='item:2'),WeaponKind.SWORD)
            npc = request.space.mutate(npc,rng,required_spell_items=required)
        bad = deepcopy(doc)
        bad['search_space']['weapon_count'] = [1]
        with self.assertRaisesRegex(DynamicEncounterInputError,'no compatible Enchanted Items equipment'):
            parse_dynamic_encounter_request(json.dumps(bad))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command,result))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in replay.scenario.ongoing_spells),
            request.ongoing_spells)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

    def test_admission_rejects_an_absent_weapon_or_duplicate_batch(self):
        source = prepared_sword()
        with self.assertRaisesRegex(ValueError,'compatible physical weapon'):
            with_spells(source,prior_item(SWORD,'pc',weapon_source_item_id='missing'))
        source = prepare_ammunition(shots=1,turns=3)
        seed = PcInitialSpellSeed.from_initial(source.ongoing_spells[0])
        with self.assertRaisesRegex(ValueError,'same physical batch'):
            with_spells(source,seed,replace(seed,instance_id='other:initial'))
