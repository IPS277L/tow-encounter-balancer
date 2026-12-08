"""Opening priority and protection use the actual native battle and replay."""
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from tests.integration.test_careful_aim_native import scene
from tests.integration.test_throwing_weapon_execution import Threes
from tests.integration.test_throwing_weapon_json import native_document
from tests.integration.test_stand_and_shoot_native import threes_for_seed
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.talent_sources import free_talent, paid_talent
from towr.domain.pc_battlefield_movement_models import battlefield_path_available
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof, hidden_from_short_size
from towr.domain.pc_scene_feature_models import scene_attack_visibility
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.short_size_models import ShortSizeHidingSpot, ShortSizePassage, short_size_tie_preferences
from towr.domain.condition_models import Condition
from towr.domain.test_models import OpposedSide, TieBreak
from towr.domain.talent_tie_models import compose_talent_tie_break
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.domain.generated_npc_models import GeneratedRangedFacts, GeneratedWeapon
from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep
from towr.domain.pc_turn_start_models import pc_turn_start_evidence
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentAcquisitionPhase, TalentFunding
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation.pc_melee_process import PcMeleeProcessSession
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


class OpeningTalentsTests(TestCase):
    def test_short_size_rolls_stealth_in_plain_sight_and_spends_the_opening_once(self):
        source = scene(npc_careful=True, throwing=False)
        player = source.party[0]
        player = replace(player, pc=replace(player.pc, stealth=10, agility=4),
            talents=(free_talent(TalentId.SHORT_SIZE),))
        npc_id = source.enemies[0].state.actor_id
        enemy = replace(source.enemies[0].definition.generated_components,
            initiative=4, awareness=2, toughness=20, talents=(), talent_facts=None,
            weapons=initial_generated_weapons(GeneratedWeapon.PISTOL, initially_loaded=True),
            ranged=GeneratedRangedFacts(1,2,True,True,True), dexterity=4)
        source = replace(source, party=(player,), enemies=(enemy.participant(npc_id),), max_rounds=3,
            npc_ranged_policies=(pc_npc_ranged_policy_for_generated(enemy,npc_id),),
            battlefield=replace(source.battlefield, short_size_hiding=(ShortSizeHidingSpot('under-bench', 0, npc_id),)))
        source = replace(source, battlefield=replace(source.battlefield, initial_range=RangedWeaponRange.CLOSE),
            facts=replace(source.facts, all_opponents_close=True))
        request = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request
        result = run_pc_melee_scenario(request.scenario, Threes())
        proof, = (row for row in result.state.history if type(row) is PcShortSizeHidingProof)
        self.assertIsNotNone(proof.result.hidden_attack_opportunity)
        self.assertFalse(proof.request.has_cover_or_concealment)
        self.assertEqual(proof.result.opposed_test_result.initiator.trace.initial_values, (3, 3, 3, 3))
        shots = tuple(row for row in result.state.history if type(row) is PcAttackProof
            and row.request.actor_id == player.actor_id)
        self.assertTrue(shots)
        self.assertIsNone(shots[0].request.kernel_request.attack.defender_test)
        self.assertFalse(shots[0].protection.source_request.defender_is_aware)
        strike = next(row for row in result.steps if row.proof is shots[0])
        self.assertTrue(hidden_from_short_size(strike.source, player.actor_id, npc_id))
        self.assertFalse(scene_attack_visibility(strike.source, npc_id, player.actor_id, Skill.SHOOTING).visible)
        self.assertFalse(hidden_from_short_size(strike.state, player.actor_id, npc_id))
        self.assertTrue(scene_attack_visibility(strike.state, npc_id, player.actor_id, Skill.SHOOTING).visible)
        step, = (row for row in result.steps if type(row.proof) is PcShortSizeHidingProof)
        changed = replace(proof, battlefield=replace(proof.battlefield, spatial=proof.result.spatial_state))
        with self.assertRaisesRegex(ValueError, 'preceding physical field'):
            PcMeleeStep(step.source, changed)

    def test_short_passage_and_burden_use_independent_physical_sources(self):
        source = scene(npc_careful=True, throwing=False)
        player = replace(source.party[0], talents=(free_talent(TalentId.SHORT_SIZE),))
        enemy = source.enemies[0]
        npc_id = enemy.state.actor_id
        large_weapon = replace(enemy.definition.generated_components,
            weapons=initial_generated_weapons(GeneratedWeapon.GREATSWORD), ranged=None,
            talents=(free_talent(TalentId.SHORT_SIZE),), talent_facts=None)
        source = replace(source, party=(player,), enemies=(large_weapon.participant(npc_id),),
            npc_ranged_policies=(), battlefield=replace(source.battlefield,
                short_size_passages=(ShortSizePassage(0, 1),)))
        state = initial_pc_melee_state(source)
        path = (f'{source.facts.zone_id}:zone:1',)
        self.assertTrue(battlefield_path_available(state, player.actor_id, path))
        self.assertTrue(state.enemy(npc_id).state.injury.conditions.has(Condition.BURDENED))
        self.assertFalse(state.participant(player.actor_id).injury.conditions.has(Condition.BURDENED))
        ordinary = initial_pc_melee_state(replace(source, party=(replace(player, talents=()),)))
        self.assertFalse(battlefield_path_available(ordinary, player.actor_id, path))

    def test_short_size_strength_and_agility_preferences_use_c2(self):
        talent = (free_talent(TalentId.SHORT_SIZE),)
        normal = TieBreak('ordinary', OpposedSide.INITIATOR)
        def compare(own, left, other, right):
            return compose_talent_tie_break(normal,
                short_size_tie_preferences(own,left,other,right,enemy_action=True))
        self.assertIs(compare(talent, Skill.BRAWN, (), Skill.ENDURANCE).winner, OpposedSide.OPPONENT)
        self.assertIs(compare((), Skill.MELEE, talent, Skill.ATHLETICS).winner, OpposedSide.OPPONENT)
        self.assertEqual(compare(talent, Skill.BRAWN, talent, Skill.TOIL), normal)

    def test_reflexes_cross_side_priority_and_actual_ambush_protection(self):
        source = scene()
        regular, reflex = source.party
        talent = paid_talent(TalentId.LIGHTNING_REFLEXES)
        reflex = replace(reflex, pc=replace(reflex.pc, initiative=5), talents=(talent,))
        enemy, = source.enemies
        npc = replace(enemy.definition.generated_components,
            weapons=initial_generated_weapons(GeneratedWeapon.STAFF), ranged=None, dexterity=None,
            initiative=5, talents=(talent,))
        enemy_id = enemy.state.actor_id
        source = replace(source, party=(regular, reflex), enemies=(npc.participant(enemy_id),),
            npc_ranged_policies=(), max_rounds=2,
            battlefield=replace(source.battlefield, ambushing_side=CombatSide.OPPOSITION),
            facts=replace(source.facts, no_ambush=False))
        document = native_document(source)
        restored = parse_pc_melee_simulation_request(json.dumps(document)).request.scenario
        self.assertEqual(restored, source)
        result = run_pc_melee_scenario(restored, Threes())
        first_round, second_round = ([start.turn.actor_id for row in result.state.history
            if (start := pc_turn_start_evidence(row)) is not None and start.state.round_number == number]
            for number in (1, 2))
        self.assertEqual(first_round, [enemy_id, reflex.actor_id, regular.actor_id])
        self.assertEqual(second_round, [enemy_id, regular.actor_id, reflex.actor_id])
        attack = next(row for row in result.state.history if type(row) is PcAttackProof
            and row.request.actor_id == enemy_id)
        self.assertEqual(attack.request.target_id, reflex.actor_id)
        self.assertIs(attack.protection.source_request.selected_skill, Skill.ATHLETICS)

        ordinary = replace(source, enemy_target_priority=(regular.actor_id, reflex.actor_id))
        result = run_pc_melee_scenario(ordinary, Threes())
        attack = next(row for row in result.state.history if type(row) is PcAttackProof
            and row.request.actor_id == enemy_id)
        self.assertEqual(attack.request.target_id, regular.actor_id)
        self.assertIsNone(attack.request.kernel_request.attack.defender_test)
        self.assertFalse(attack.protection.source_request.defender_is_aware)

    def test_dynamic_sources_generate_npc_hiding_and_preserve_process_replay(self):
        raw = json.loads(Path('docs/examples/dynamic/search.request.json').read_text())
        observer = raw['party'][0]
        raw['party'] = [observer]
        observer['characteristics']['initiative'] = 1
        observer['skills']['awareness'] = 2
        raw['search_space'].update(allowed_talents=['lightning_reflexes', 'short_size'], initiative=[5],
            weapon=['staff'], toughness=[6], stealth=[6])
        raw['scene'].update(ambush='players_and_allies', short_size_passages=[dict(first_zone=0, second_zone=1)],
            short_size_hiding=[dict(id='under-table', zone=0, larger_observer_id=observer['actor_id'])])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(42)
        proposed = (command.request.sample_npc(rng) for _ in range(24))
        npc = next(member for member in proposed if {talent.id for talent in member.talents}
            == {TalentId.LIGHTNING_REFLEXES, TalentId.SHORT_SIZE})
        self.assertEqual((npc.initiative, npc.stealth), (5, 6))
        size = next(talent for talent in npc.talents if talent.id is TalentId.SHORT_SIZE)
        self.assertIs(size.acquisitions[0].phase, TalentAcquisitionPhase.CREATION)
        self.assertIs(size.acquisitions[0].funding, TalentFunding.XP)
        scenario = command.request.scenario((npc,), 'opening-talents:dynamic')
        request = parse_pc_melee_simulation_request(json.dumps(native_document(scenario))).request
        self.assertEqual(request.scenario, scenario)
        result = run_pc_melee_scenario(request.scenario, Threes())
        proof, = (row for row in result.state.history if type(row) is PcShortSizeHidingProof)
        self.assertEqual(proof.actor_id, 'generated-npc:1')
        self.assertIsNotNone(proof.result.hidden_attack_opportunity)
        self.assertIsNone(proof.decline)
        self.assertIsNone(proof.glorious)
        sequential = run_pc_melee_simulation(request, rng_factory=threes_for_seed)
        with PcMeleeProcessSession(workers=2, batch_size=1) as session:
            self.assertEqual(session.run(request, rng_factory=threes_for_seed), sequential)
        raw['scene']['short_size_hiding'][0]['larger_observer_id'] = 'absent'
        with self.assertRaisesRegex(DynamicEncounterInputError, 'present in every candidate'):
            parse_dynamic_encounter_request(json.dumps(raw))
