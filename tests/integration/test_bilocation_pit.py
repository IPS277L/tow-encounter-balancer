"""Pit burial follows the physical bodies through focus changes and revelation."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_bilocation import declaration, seed
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import hostile_spell_scenario, scenario, steps
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.bilocation_impact_models import BilocationHarm
from towr.domain.condition_models import Condition
from towr.domain.pc_bilocation_combat import (
    PcBilocationChannelEnd, PcBilocationChannelStart, PcBilocationRevealProof, bilocation_body_targets,
    parked_bilocation_bodies,
)
from towr.domain.pc_bilocation_models import BilocationBody, PcBilocationTurn
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_pit_of_despair_models import (
    PcInitialPitBurial, PcInitialPitFact, PcPitDeadline, PcPitRelease, active_pit_burials, burial_placement,
    pit_burial,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def initial_pit(*burials):
    source = unmemorised(scenario(RangedWeaponRange.MEDIUM,damage=1))
    caster, = source.party
    caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','battle_magic')))
    fact, = source.battlefield.bilocations
    fact = replace(fact,turns=(PcBilocationTurn(1,BilocationBody.FIRST),PcBilocationTurn(2,BilocationBody.FIRST)))
    source = with_spells(replace(source,max_rounds=2,party=(caster,),
        battlefield=replace(source.battlefield,bilocations=(fact,))),seed())
    facts = tuple(PcInitialPitFact(f'pit:{body.value}','pc1','pc1','gm:prior-burial',rounds,body)
        for body,rounds in burials)
    return replace(source,battlefield=replace(source.battlefield,initial_pit_burials=facts))


class BilocationPitTests(PcPreparedAssertions, TestCase):
    def test_actual_zone_selects_each_body_and_resistance_is_separate(self):
        for second_zone, expected in ((0,2),(1,1)):
            with self.subTest(second_zone=second_zone):
                source = hostile_spell_scenario(PcSpellId.PIT_OF_DESPAIR,'battle_magic',second_zone=second_zone)
                battle = run_pc_melee_scenario(source,Constant(1))
                checks = steps(battle,PcMagicEffectProof)
                tasks = tuple(step.proof.task for step in checks)
                self.assertEqual(len(tasks),expected)
                self.assertTrue(all(task.kind is PcMagicTaskKind.PIT_RESISTANCE and task.target_id == 'pc1'
                    for task in tasks))
                self.assertEqual(len({task.bilocation_target for task in tasks}),expected)
                self.assertEqual({row.bilocation_target for row in active_pit_burials(battle.state)},
                    {task.bilocation_target for task in tasks})
                self.assertFalse(steps(battle,PcBilocationRevealProof))
                self.assertIsNone(battle.unsupported)
                if expected == 2:
                    with self.assertRaises(ValueError):
                        complete_pc_melee_step(checks[1].source,replace(checks[1].proof,
                            task=replace(tasks[1],bilocation_target=tasks[0].bilocation_target)))

    def test_initial_fatal_body_leaves_its_free_copy_and_does_not_skip_its_turn(self):
        source = initial_pit((BilocationBody.FIRST,1))
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        battle = run_pc_melee_scenario(source,Constant(1))
        initial, = steps(battle,PcInitialPitBurial)
        first = initial.proof.burial.bilocation_target
        self.assertEqual(first.body_id,'pc1')
        start, = steps(battle,PcBilocationChannelStart)
        end, = steps(battle,PcBilocationChannelEnd)
        self.assertIsNone(pit_burial(start.state,'pc1'))
        self.assertEqual(pit_burial(end.state,'pc1'),initial.proof.burial)
        deadline, = steps(battle,PcPitDeadline)
        reveal, = steps(battle,PcBilocationRevealProof)
        self.assertEqual(deadline.source.round_state.round_number,2)
        self.assertEqual(reveal.proof.impact.target,first)
        self.assertIs(reveal.proof.impact.harm,BilocationHarm.DEATH)
        self.assertFalse(reveal.state.party[0].injury.dead)
        self.assertFalse(active_pit_burials(reveal.state))
        self.assertFalse(bilocation_body_targets(reveal.state,'pc1'))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_failed_resistance_buries_first_body_while_success_drops_second_prone(self):
        source = hostile_spell_scenario(PcSpellId.PIT_OF_DESPAIR,'battle_magic',second_zone=0)
        caster, = source.party
        source = replace(source,party=(replace(caster,pc=replace(caster.pc,agility=6,athletics=6)),))
        battle = run_pc_melee_scenario(source,PrefixDice((1,)*11+(10,)*6+(1,)*6))
        failed,successful = steps(battle,PcMagicEffectProof)
        self.assertEqual(failed.proof.result.effective_successes,0)
        self.assertEqual(successful.proof.result.effective_successes,successful.proof.task.value)
        self.assertTrue(successful.state.party[0].injury.conditions.has(Condition.PRONE))
        self.assertFalse(parked_bilocation_bodies(successful.state)[0][2].has(Condition.PRONE))
        row, = active_pit_burials(successful.state)
        self.assertEqual(row.bilocation_target,failed.proof.task.bilocation_target)
        self.assertIsNone(pit_burial(successful.state,'pc1'))

    def test_both_initial_burials_keep_independent_deadlines_and_kill_surviving_body(self):
        source = initial_pit((BilocationBody.FIRST,1),(BilocationBody.SECOND,1))
        battle = run_pc_melee_scenario(source,Constant(1))
        first, second = steps(battle,PcInitialPitBurial)
        two = active_pit_burials(second.state)
        self.assertEqual(two,(first.proof.burial,second.proof.burial))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,replace(second.proof,
                burial=replace(second.proof.burial,bilocation_target=first.proof.burial.bilocation_target)))
        reveal, = steps(battle,PcBilocationRevealProof)
        self.assertEqual(reveal.proof.impact.target,first.proof.burial.bilocation_target)
        self.assertEqual(active_pit_burials(reveal.state),(second.proof.burial,))
        self.assertEqual(pit_burial(reveal.state,'pc1'),second.proof.burial)
        self.assertEqual(tuple(step.proof.burial for step in steps(battle,PcPitDeadline)),two)
        self.assertTrue(battle.state.party[0].injury.dead)

    def test_ally_releases_parked_body_at_its_actual_position(self):
        source = unmemorised(scenario_for(command_for(PcSpellId.BILOCATION,count=1,allies=1,
            initial_range='long',bilocations=[declaration(zone=1,body='second')])))
        caster,ally = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','battle_magic')))
        ally = replace(ally,pc=replace(ally.pc,brawn=5))
        source = with_spells(replace(source,party=(caster,ally)),seed('pc'))
        fact = PcInitialPitFact('pit:first','pc','pc','gm:prior-burial',body=BilocationBody.FIRST)
        source = replace(source,battlefield=replace(source.battlefield,initial_pit_burials=(fact,)))
        battle = run_pc_melee_scenario(source,Constant(1))
        release, = steps(battle,PcPitRelease)
        self.assertEqual(release.proof.actor_id,ally.actor_id)
        self.assertEqual(release.proof.burial.bilocation_target.body_id,'pc')
        self.assertNotEqual(burial_placement(release.source,release.proof.burial),'pc')
        self.assertTrue(release.proof.test.succeeded)
        self.assertFalse(active_pit_burials(release.state))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(release.state,release.proof)

    def test_dynamic_guaranteed_mage_keeps_both_lores_and_exact_burial_source(self):
        actor = 'generated-npc:2'
        document = generated_ward_document()
        document['search_space']['allowed_magic_sources'][1]['magic'].update(
            lores=['illusion','battle_magic'],memorised_spells=[])
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['scene']['range'] = 'close'
        document['scene']['bilocations'] = [declaration(actor,zone=1)]
        document['ongoing_spells'] = [dict(instance_id='start:generated',spell='bilocation',caster_id=actor,
            potency=2,recipient_ids=[actor],gm_confirmation_id='gm:prior',accessible_actor_ids=[])]
        fact = dict(id='pit:prior',caster_id=actor,actor_id=actor,gm_confirmation_id='gm:prior',body='second')
        document['scene']['initial_pit_burials'] = [fact]
        request = parse_dynamic_encounter_request(json.dumps(document)).request
        rng = Random(23)
        roster = tuple(request.sample_npc(rng,index=index) for index in range(request.minimum_npcs))
        self.assertEqual(set(roster[1].wizard.lores),{'illusion','battle_magic'})
        source = request.scenario(roster,'generated:pit')
        battle = run_pc_melee_scenario(source,Constant(1))
        opening, = steps(battle,PcInitialPitBurial)
        self.assertEqual(opening.proof.burial.bilocation_target.body_id,'start:generated:cast:bilocation-body')
        fact.pop('body')
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))
        fact['body'] = 'second'
        document.pop('ongoing_spells')
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))
