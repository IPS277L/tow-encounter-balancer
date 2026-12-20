"""Battle-duration wards and undead buffs confirmed before the first turn."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_elemental_fire_spells import heat
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_formal_spells import undead
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request, validate_dynamic_encounter_document,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_fire_spell_models import fire_ward_potency
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import (
    PcAttackProof, PcMeleeOutcome, initial_pc_melee_state, pc_melee_proof_event,
)
from towr.domain.pc_necromancy_models import VANHEL_MELEE_DIE, vanhel_effects
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, PcOngoingDispelCommitProof
from towr.engine.pc_melee_runner import run_pc_melee_scenario


AEGIS = PcSpellId.FIERY_AEGIS
VANHEL = PcSpellId.VANHELS_DANSE_MACABRE


def prior_spell(spell, recipients, *, identifier='initial:spell', caster='pc', potency=3, access=()):
    return PcInitialSpellSeed(identifier,spell.value,caster,potency,recipients,'gm:previous-release',access)


def with_spells(source, *spells):
    return replace(source,ongoing_spells=tuple(spell.bind(source) for spell in spells))


class InitialBattleSpellTests(PcPreparedAssertions, TestCase):
    def test_initial_aegis_blocks_actual_heat_and_reduces_magical_fire(self):
        source = scenario_for(command_for(AEGIS,count=1,initial_range='close',fire_zones=[heat()]))
        caster, = source.party
        enemy = mage(champion=True)
        enemy = replace(enemy,willpower=10,reason=3,wizard=replace(enemy.wizard,
            memorised_spells=(PcSpellId.FIRE_BREATH,)))
        source = replace(source,party=(replace(caster,wizard=replace(caster.wizard,memorised_spells=())),),
            enemies=(enemy.participant('generated-npc:1'),))
        source = with_spells(source,prior_spell(AEGIS,('pc',),potency=2,identifier='ward:weaker'),
            prior_spell(AEGIS,('pc',),potency=3,identifier='ward:stronger'))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        result = run_pc_melee_scenario(restored,Constant(1))
        breath, = completed_casting_proofs(result.state.history)
        self.assertIs(breath.spell_id,PcSpellId.FIRE_BREATH)
        own_fire_effects = [step.proof for step in result.steps
            if type(step.proof) is PcMagicEffectProof and step.proof.task.target_id == 'pc']
        immune = next(row for row in own_fire_effects if row.task.ambient_hazard_id == 'furnace')
        self.assertIsNone(immune.result)
        damage = next(row for row in own_fire_effects if row.task.kind is PcMagicTaskKind.DAMAGE)
        self.assertEqual(damage.task.value,1)
        self.assertEqual(fire_ward_potency(result.state,'pc'),3)
        self.assert_same(restored,factory=lambda _: Constant(1))

    def test_initial_vanhel_has_one_speed_step_and_one_die_then_ends_at_victory(self):
        source = scenario_for(command_for(VANHEL,count=1,allies=1,initial_range='close',
            undead_creatures=[undead('ally:1',form='skeleton',speed='slow')]))
        caster, skeleton = source.party
        caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=(),
            lores=('necromancy','elementalism')))
        skeleton = replace(skeleton,pc=replace(skeleton.pc,strength=10,weapon_skill=6,melee=6))
        source = replace(source,party=(caster,skeleton),max_rounds=2)
        source = with_spells(source,prior_spell(VANHEL,('ally:1',),identifier='danse:first'),
            prior_spell(VANHEL,('ally:1',),identifier='danse:second'),
            prior_spell(AEGIS,('ally:1',),identifier='ward:ally'))
        initial = initial_pc_melee_state(source)
        self.assertEqual(len(vanhel_effects(initial,'ally:1')),2)
        self.assertIs(pc_battlefield_actor_speed(initial,'ally:1'),MovementSpeed.NORMAL)
        self.assertEqual(fire_ward_potency(initial,'ally:1'),3)
        result = run_pc_melee_scenario(source,Constant(1))
        strike = next(proof for step in result.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcAttackProof
            and proof.request.actor_id == 'ally:1')
        self.assertEqual(strike.request.kernel_request.attack.attacker_test.dice_modifiers.count(VANHEL_MELEE_DIE),1)
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        end, = (row for row in result.state.history if type(row) is PcOngoingBattleEndProof)
        self.assertEqual(end.instance_ids,('danse:first','danse:second','ward:ally'))
        self.assertIs(pc_battlefield_actor_speed(result.state,'ally:1'),MovementSpeed.SLOW)
        self.assertEqual(fire_ward_potency(result.state,'ally:1'),0)
        self.assertFalse(completed_casting_proofs(result.state.history))

    def test_dispel_removes_the_selected_prior_source_and_leaves_the_other(self):
        source = scenario_for(command_for(VANHEL,count=1,allies=1,initial_range='close',
            undead_creatures=[undead('ally:1',form='zombie')]))
        caster, ally = source.party
        caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=()),
            pc=replace(caster.pc,reason=1),talent_facts=replace(caster.talent_facts,reason=1))
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        source = replace(source,party=(caster,ally),enemies=(enemy.participant('generated-npc:1'),))
        source = with_spells(source,prior_spell(VANHEL,('ally:1',),identifier='danse:chosen',
            access=('generated-npc:1',)),prior_spell(VANHEL,('ally:1',),identifier='danse:retained'))
        result = run_pc_melee_scenario(source,PrefixDice((10,)*6+(1,)*6))
        step, = (step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcOngoingDispelCommitProof)
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.result.ended)
        self.assertEqual(proof.result.source.instance.id,'danse:chosen')
        self.assertEqual(tuple(row.instance.id for row,_ in vanhel_effects(step.state,'ally:1')),('danse:retained',))
        self.assertIs(pc_battlefield_actor_speed(step.state,'ally:1'),MovementSpeed.FAST)

    def test_generated_danse_keeps_its_necromancer_and_verified_recipient_in_replay(self):
        document = generated_ward_document()
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,
            top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        document['search_space']['allowed_magic_sources'][1]['magic'].update(
            lores=['necromancy'],memorised_spells=[])
        document['ongoing_spells'][0].update(spell=VANHEL.value,recipient_ids=['generated-npc:1'])
        document['scene']['undead_creatures'] = [undead('generated-npc:1',form='skeleton',speed='slow')]
        document['party'][0]['magic']['lores'] = ['elementalism']
        document['ongoing_spells'].append(dict(instance_id='start:aegis',spell=AEGIS.value,caster_id='pc',
            potency=2,recipient_ids=['generated-npc:1'],gm_confirmation_id='gm:prior-enemy-ward',
            accessible_actor_ids=['pc']))
        command = parse_dynamic_encounter_request(json.dumps(document))
        rng = Random(31)
        roster = tuple(command.request.sample_npc(rng,index=index) for index in range(2))
        source = command.request.scenario(roster,'initial-vanhel')
        self.assertIn('necromancy',roster[1].wizard.lores)
        state = initial_pc_melee_state(source)
        self.assertIs(pc_battlefield_actor_speed(state,'generated-npc:1'),MovementSpeed.NORMAL)
        self.assertFalse(vanhel_effects(state,'generated-npc:2'))
        self.assertEqual(fire_ward_potency(state,'generated-npc:1'),2)
        result = execute_dynamic_encounter(command)
        document['execution'] = dict(mode='process',workers=2)
        process = parse_dynamic_encounter_request(json.dumps(document))
        parallel = execute_dynamic_encounter(process)
        self.assertEqual(parallel,result)
        report = json.loads(encode_dynamic_encounter_result(process,parallel))
        validate_dynamic_encounter_document(report,'result')
        for candidate in (*report['explored'],*report['validations']):
            replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row)
                for row in replay.request.scenario.ongoing_spells),command.request.ongoing_spells)

    def test_creature_targets_and_battle_duration_are_checked(self):
        with self.assertRaises(ValueError):
            prior_spell(AEGIS,('pc','ally:1'))
        with self.assertRaises(ValueError):
            prior_spell(VANHEL,('pc','ally:1'),potency=1)
        with self.assertRaises(ValueError):
            replace(prior_spell(AEGIS,('pc',)),remaining_turns=1)
        source = scenario_for(command_for(VANHEL,count=1,allies=1,
            undead_creatures=[undead('ally:1')]))
        with self.assertRaisesRegex(ValueError,'confirmed Skeleton or Zombie'):
            with_spells(source,prior_spell(VANHEL,('ally:1',)))

        document = generated_ward_document()
        document['ongoing_spells'][0].update(spell=VANHEL.value,recipient_ids=['generated-npc:1'])
        document['search_space']['allowed_magic_sources'][1]['magic'].update(
            lores=['necromancy'],memorised_spells=[])
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))
        document['scene']['undead_creatures'] = [undead('generated-npc:1',form='zombie')]
        document['ongoing_spells'][0]['remaining_turns'] = 1
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))
