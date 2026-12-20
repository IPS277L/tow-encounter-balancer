"""Table rolls 11–12 with confirmed minor manifestations and physical origins."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_pc_bilocation_combat import scenario, steps
from tests.integration.test_spatial_miscast_native import scene
from tests.integration.test_winds_talents_native import battle, run, stone
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_arcane_spill_models import ArcaneSpillStatus, PcArcaneSpill
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof, PcMiscastRollProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def declaration(caster='pc1', lore='illusion', **placement):
    return PcArcaneSpill(caster,lore,'A translucent bird crosses the battlefield','gm:spill',**placement)


class ArcaneSpillNativeTests(PcPreparedAssertions, TestCase):
    def test_bilocation_freezes_both_origins_and_the_declared_ground_zone(self):
        source = scenario(Range.CLOSE,reason=7)
        announced = declaration(zone=0)
        source = replace(source,battlefield=replace(source.battlefield,arcane_spills=(announced,)))
        request = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request
        self.assertEqual(request.scenario,source)
        values = [1]*5+[9,9]+[3,4,4]
        result = run_pc_melee_scenario(source,PrefixDice(values))
        roll, = steps(result,PcMiscastRollProof)
        self.assertEqual(roll.proof.result.total,11)
        notes = [step for step in steps(result,PcMagicEffectProof) if step.proof.task.arcane_spill is not None]
        self.assertEqual(len(notes),2)
        rows = [step.proof.task.arcane_spill for step in notes]
        self.assertEqual({row.origin_zone_id for row in rows},{'arena:zone:0','arena:zone:1'})
        self.assertEqual({row.zone_id for row in rows},{'arena:zone:0'})
        self.assertEqual({row.status for row in rows},{ArcaneSpillStatus.MANIFESTED,ArcaneSpillStatus.OUT_OF_RANGE})
        self.assertTrue(all(row.declaration == announced for row in rows))
        stagger = [step for step in steps(result,PcMagicEffectProof) if step.proof.task.kind is PcMagicTaskKind.STAGGER]
        self.assertEqual(len(stagger),2)
        with self.assertRaises(ValueError):
            step = notes[0]
            complete_pc_melee_step(step.source,replace(step.proof,task=replace(step.proof.task,
                arcane_spill=replace(rows[0],origin_zone_id='arena:zone:99'))))
        self.assert_same(source,factory=lambda _: PrefixDice(values))

    def test_unlearned_touched_lore_staggers_and_awaits_the_gm(self):
        source = battle(improvised_spells=(stone(),))
        with self.assertRaisesRegex(ValueError,'actually know'):
            replace(source,battlefield=replace(source.battlefield,
                arcane_spills=(declaration('pc','battle_magic'),)))
        result = run(source,(1,1,9,5,6))
        roll, = steps(result,PcMiscastRollProof)
        self.assertEqual(roll.proof.result.total,11)
        note, = result.state.magic_notes
        self.assertIs(note.arcane_spill.status,ArcaneSpillStatus.AWAITING_GM)
        self.assertIsNone(note.arcane_spill.lore_id)
        self.assertIsNone(result.unsupported)
        self.assertTrue(result.state.party[0].injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(result.state.party[0].magic.miscast_dice,0)

    def test_touched_caster_can_manifest_a_separately_studied_lore(self):
        from towr.domain.talent_models import TalentLoreFact

        source = battle(improvised_spells=(stone(),))
        caster, = source.party
        caster = replace(caster,talent_facts=replace(caster.talent_facts,
            lores=(TalentLoreFact('illusion',True),)))
        fact = declaration('pc')
        source = replace(source,party=(caster,),
            battlefield=replace(source.battlefield,arcane_spills=(fact,)))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        result = run(restored,(1,1,9,6,6))
        note, = result.state.magic_notes
        self.assertIs(note.arcane_spill.status,ArcaneSpillStatus.MANIFESTED)
        self.assertEqual(note.arcane_spill.lore_id,'illusion')
        self.assertIsNone(restored.party[0].wizard)

    def test_npc_manifests_a_known_lore_at_the_position_of_a_close_actor(self):
        source = scene()
        member, = source.party
        member = replace(member,wizard=None,talents=())
        original = mage(champion=True)
        talent, = original.talents
        npc = replace(original,reason=3,willpower=10,
            wizard=replace(original.wizard,wizard_level=1,lores=('necromancy',),
                memorised_spells=(PcSpellId.FACE_OF_DEATH,)),
            talents=(replace(talent,acquisitions=talent.acquisitions[:1]),))
        fact = declaration('minion1','necromancy',near_actor_id='pc1')
        source = replace(source,party=(member,),enemies=(npc.participant('minion1'),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,arcane_spills=(fact,)))
        result = run_pc_melee_scenario(source,PrefixDice((9,9,9,3,3,3,3)))
        roll, = steps(result,PcMiscastRollProof)
        self.assertEqual(roll.proof.result.total,12)
        step, = (step for step in steps(result,PcMagicEffectProof) if step.proof.task.arcane_spill is not None)
        note = step.proof.task.arcane_spill
        self.assertIs(note.status,ArcaneSpillStatus.MANIFESTED)
        self.assertEqual(note.lore_id,'necromancy')
        self.assertEqual(note.zone_id,step.source.battlefield.spatial.placement_for('pc1').zone_id)
        self.assertEqual(note.declaration,fact)
        self.assertEqual(step.proof.task.target_id,'minion1')
        self.assertIsNone(step.proof.fate_decline)

    def test_generated_lore_is_reserved_and_both_json_families_preserve_the_fact(self):
        document = generated_ward_document()
        document.pop('ongoing_spells')
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        document['search_space']['allowed_magic_sources'][1]['magic'].update(
            lores=['necromancy'],memorised_spells=['face_of_death'])
        document['scene']['arcane_spills'] = [dict(caster_id='generated-npc:2',lore_id='necromancy',
            description='A whisper emerges from the dust',near_actor_id='pc',gm_confirmation_id='gm:whisper')]
        command = parse_dynamic_encounter_request(json.dumps(document))
        request = command.request
        self.assertEqual(request._initial_spell_fixed_prefix(),2)
        rng = Random(31)
        first, caster = (request.sample_npc(rng,index=index) for index in range(2))
        self.assertIn('necromancy',caster.wizard.lores)
        caster = request.space.mutate(caster,rng,required_lores=request._required_magic_lores(1))
        request.scenario((first,caster),'initial-spill')
        expected = execute_dynamic_encounter(command)
        document['execution'] = dict(mode='process',workers=2)
        parallel = parse_dynamic_encounter_request(json.dumps(document))
        actual = execute_dynamic_encounter(parallel)
        self.assertEqual(actual,expected)
        report = json.loads(encode_dynamic_encounter_result(parallel,actual))
        for candidate in (*report['explored'],*report['validations']):
            replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            self.assertEqual(replay.request.scenario.battlefield.arcane_spills,request.battlefield.arcane_spills)
        document['search_space']['allowed_magic_sources'].pop()
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))
