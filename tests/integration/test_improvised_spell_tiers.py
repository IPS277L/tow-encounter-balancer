"""Improvisation uses the real casting, target, injury and replay owners."""
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import ResilienceProfile
from towr.domain.condition_models import Condition
from towr.domain.magic_models import SpellRange
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_battlefield_models import PcBattlefieldSpec, with_actor_placement
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_improvised_spell_models import (
    ImprovisedArea, ImprovisedCondition, ImprovisedTier, PcImprovisedSpell,
    PettyAreaTargets, PettyDuration, PettyEffect, actor_improvised_spells,
)
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof, spell_plan
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def spell_for(tier, **changes):
    return replace(PcImprovisedSpell('force', 'pc1', 'gm:force', 'battle_magic', 'minion1',
        PettyEffect.DAMAGE, 'A blast of force', SpellRange.CLOSE, tier=tier), **changes)


def source_for(spell, *, level=None, enemies=2, rounds=2, reason=10):
    source = magic_scenario(level=level or spell.rules.wizard_level, reason=reason, willpower=10,
        rounds=rounds, enemies=enemies, spells=(), lores=('battle_magic',))
    return replace(source, facts=replace(source.facts, can_leave_zone=True),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG,
        improvised_spells=(spell,)))


def emitted(battle, kind):
    return tuple(step.proof for step in battle.steps if type(step.proof) is PcMagicEffectProof
        and step.proof.task.kind is kind)


def numeric_resilience(npc, value):
    profile = ResilienceProfile(value)
    return replace(npc, definition=replace(npc.definition, resilience=profile),
        state=replace(npc.state, current_resilience=profile))


class ImprovisedSpellTierTests(PcPreparedAssertions, TestCase):
    def test_tier_price_and_actual_lore_and_level_gates(self):
        for tier, level, cv, damage in ((ImprovisedTier.PETTY, 1, 2, 4), (ImprovisedTier.CARDINAL, 2, 4, 5),
                (ImprovisedTier.ADVANCED, 3, 8, 6), (ImprovisedTier.MASTER, 4, 12, 8)):
            with self.subTest(tier=tier):
                spell = spell_for(tier)
                self.assertEqual(spell.casting_definition.casting_value, cv)
                self.assertEqual(spell.damage_base, damage)
                state = tactical_snapshot(source_for(spell, level=level))
                self.assertEqual(actor_improvised_spells(state, 'pc1'), (spell,))
                if level > 1:
                    lower = tactical_snapshot(source_for(spell, level=level-1))
                    self.assertFalse(actor_improvised_spells(lower, 'pc1'))
                other = tactical_snapshot(source_for(replace(spell, lore_id='illusion'), level=level))
                self.assertFalse(actor_improvised_spells(other, 'pc1'))
        master = spell_for(ImprovisedTier.MASTER, master_base_cv=15, range=SpellRange.LONG,
            extraordinary=True, extra_zones=(1,), area=ImprovisedArea.ZONE,
            additional_conditions=(ImprovisedCondition(Condition.DRAINED, serious=True),),
            duration=PettyDuration(1, caster_turns=2), profile_defeat_disposition=NpcDefeatDisposition.KILLED)
        self.assertEqual(master.casting_definition.casting_value, 46)
        with self.assertRaises(ValueError):
            spell_for(ImprovisedTier.CARDINAL, additional_wounds=1)
        with self.assertRaises(ValueError):
            spell_for(ImprovisedTier.MASTER, master_base_cv=11)

    def test_cardinal_targets_close_and_advanced_targets_the_whole_zone(self):
        for tier, area, expected, base in ((ImprovisedTier.CARDINAL, ImprovisedArea.CLOSE_TO_TARGET,
                ('minion1', 'minion2'), 3), (ImprovisedTier.ADVANCED, ImprovisedArea.ZONE,
                ('minion1', 'minion2', 'minion3'), 4)):
            with self.subTest(tier=tier):
                spell = spell_for(tier, area=area, area_targets=PettyAreaTargets.ENEMIES,
                    profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
                source = source_for(spell, enemies=3)
                state = tactical_snapshot(source)
                zone = state.battlefield.spatial.placement_for('minion1').zone_id
                field = with_actor_placement(state.battlefield, 'minion3', zone)
                field = replace(field, close_pairs=(('minion1','minion2'), ('minion1','pc1')))
                plan = spell_plan(MorrPhysicalView(state, {'battlefield':field}), 'pc1', 3, only_spell=spell)
                self.assertEqual(plan.targets, expected)
                self.assertEqual(spell.damage_base, base)

    def test_cardinal_close_range_includes_actor_across_zone_boundary(self):
        spell = spell_for(ImprovisedTier.CARDINAL, area=ImprovisedArea.CLOSE_TO_TARGET,
            area_targets=PettyAreaTargets.ENEMIES,
            profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        state = tactical_snapshot(source_for(spell, enemies=3))
        zone = state.battlefield.spatial.placement_for('minion1').zone_id
        adjacent = state.battlefield.spatial.graph.adjacent_zone_ids(zone)[0]
        field = with_actor_placement(state.battlefield, 'minion2', adjacent,close_to_ids=('minion1',))
        field = with_actor_placement(field,'minion3',adjacent)
        plan = spell_plan(MorrPhysicalView(state,{'battlefield':field}),'pc1',3,only_spell=spell)
        self.assertEqual(plan.targets,('minion1','minion2'))

    def test_cardinal_damage_can_also_stage_a_separate_stagger(self):
        spell = spell_for(ImprovisedTier.CARDINAL,
            additional_conditions=(ImprovisedCondition(Condition.STAGGERED),))
        source = source_for(spell, enemies=1, rounds=1)
        document = native_document(source)
        restored = parse_pc_melee_simulation_request(json.dumps(document)).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored, Constant(1))
        damage, = emitted(battle, PcMagicTaskKind.DAMAGE)
        stagger, = emitted(battle, PcMagicTaskKind.STAGGER)
        self.assertEqual(stagger.task.spell_effect_id, damage.task.id)
        self.assertIsNotNone(stagger.result)

    def test_advanced_adds_one_die_to_an_actual_character_wound(self):
        from tests.integration.test_c26_npc_magic_native import mage

        spell = spell_for(ImprovisedTier.ADVANCED, extra_wound_die=True)
        source = source_for(spell)
        champion = replace(mage(champion=True), toughness=1, wizard=None, talents=()).participant('minion1')
        source = replace(source, enemies=(champion, source.enemies[1]))
        battle = run_pc_melee_scenario(source, Constant(1))
        hit = emitted(battle, PcMagicTaskKind.DAMAGE)[0]
        self.assertEqual(hit.task.value, 16)
        self.assertEqual(hit.result.wound_result.table_roll.values, (1, 1))
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_master_additional_wounds_follow_the_primary_and_stop_at_defeat(self):
        from towr.domain.injury_models import ProfileInjuryState
        from towr.domain.resolution_models import TargetInjuryPolicy

        spell = spell_for(ImprovisedTier.MASTER, additional_wounds=3, area=ImprovisedArea.ZONE, range=SpellRange.LONG,
            area_targets=PettyAreaTargets.ENEMIES, profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        source = source_for(spell, enemies=2)
        first = numeric_resilience(source.enemies[0], 1)
        first = replace(first, definition=replace(first.definition, id='improvised:brute', injury_policy=TargetInjuryPolicy.BRUTE,
            wound_limit=3), state=replace(first.state, definition_id='improvised:brute',
                injury=ProfileInjuryState(wounds=0, wound_limit=3)))
        source = replace(source, enemies=(first, source.enemies[1]))
        battle = run_pc_melee_scenario(source, Constant(1))
        primary = next(row for row in emitted(battle, PcMagicTaskKind.DAMAGE) if row.task.target_id == 'minion1')
        extras = tuple(row for row in emitted(battle, PcMagicTaskKind.RANDOM_WOUND)
            if row.task.spell_effect_id == primary.task.id)
        self.assertEqual([None if row.result is None else row.result.wounds_inflicted for row in extras], [1,1,None])
        self.assertTrue(battle.state.enemy('minion1').state.injury.defeated)
        other = tuple(row for row in emitted(battle, PcMagicTaskKind.RANDOM_WOUND) if row.task.target_id == 'minion2')
        self.assertTrue(other)
        self.assertTrue(all(row.result is None for row in other))

    def test_multiple_conditions_have_one_cast_and_expire_with_its_clock(self):
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes

        spell = spell_for(ImprovisedTier.ADVANCED, effect=PettyEffect.CONDITION, condition=Condition.BLINDED,
            additional_conditions=(ImprovisedCondition(Condition.DEAFENED),), duration=PettyDuration(0, 1))
        source = source_for(spell)
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*10 + (10,)*100))
        conditions = emitted(battle, PcMagicTaskKind.SPELL_CONDITION)
        self.assertEqual(tuple(row.task.spell_condition for row in conditions), (Condition.BLINDED, Condition.DEAFENED))
        self.assertEqual(len({row.task.spell_effect_id for row in conditions}), 1)
        self.assertFalse(battle.state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        self.assertFalse(battle.state.enemy('minion1').state.injury.conditions.has(Condition.DEAFENED))
        self.assertFalse(pc_cast_spell_lifetimes(battle.state)[0].active)

    def test_master_narrative_accumulates_for_more_than_two_casting_turns(self):
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes

        spell = spell_for(ImprovisedTier.MASTER, effect=PettyEffect.NARRATIVE, target_id='pc1',
            master_base_cv=18, range=SpellRange.SHORT, description='Reveal a vision of a distant battle',
            duration=PettyDuration(0, 1))
        source = source_for(spell, rounds=3, reason=6, enemies=1)
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*6 + (10,) + (1,)*6 + (10,) + (1,)*6))
        casts = completed_casting_proofs(battle.state.history)
        released, = (cast for cast in casts if cast.spell_id == spell)
        self.assertEqual(len(casts), 3)
        self.assertEqual(released.targets.follow_ups[0].potency, 6)
        self.assertTrue(pc_cast_spell_lifetimes(battle.state)[0].active)
        self.assertFalse(emitted(battle, PcMagicTaskKind.DAMAGE))

    def test_dispel_ends_all_conditions_of_one_cast_at_its_full_cost(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        spell = spell_for(ImprovisedTier.ADVANCED, effect=PettyEffect.CONDITION, condition=Condition.BLINDED,
            additional_conditions=(ImprovisedCondition(Condition.DEAFENED),),
            duration=PettyDuration(0, accessible_actor_ids=('minion1',)))
        source = source_for(spell, enemies=1, rounds=3, reason=10)
        original = mage(champion=True)
        npc = replace(original, reason=10, willpower=10, wizard=replace(original.wizard, memorised_spells=()),
            talents=(*original.talents, free_dispeller()), weapons=(), strength=1, brawn=2)
        caster = source.party[0]
        source = replace(source, party=(replace(caster, pc=replace(caster.pc, willpower=8)),),
            enemies=(npc.participant('minion1'),))
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*51 + (10,)*10 + (1,)*30))
        ended = next(step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof
            and step.proof.result.ended)
        self.assertEqual(ended.proof.result.progress.required_successes, 10)
        for condition in (Condition.BLINDED, Condition.DEAFENED):
            self.assertTrue(ended.source.enemy('minion1').state.injury.conditions.has(condition))
            self.assertFalse(ended.state.enemy('minion1').state.injury.conditions.has(condition))

    def test_both_json1_families_require_tier_and_retain_it_in_replay(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = json.loads(Path('docs/examples/dynamic/elemental-mage.request.json').read_text(encoding='utf-8'))
        raw['party'][0]['magic']['memorised_spells'] = []
        raw['party'][0]['magic']['wizard_level'] = 2
        wizard = next(row for row in raw['party'][0]['talents'] if row['id'] == 'wizard')
        wizard['acquisitions'] = wizard['acquisitions'][:2]
        raw['party'][0]['characteristics']['reason'] = 10
        raw['party'][0]['skills']['willpower'] = 10
        raw['npc_count'] = {'minimum':1, 'maximum':1}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['scene'].update(range='close', improvised_spells=[dict(id='spark', actor_id='pc',
            target_id='generated-npc:1', lore_id='elementalism', gm_confirmation_id='gm:spark',
            description='Touch of flame', effect='damage', range='close', tier='cardinal')])
        raw['search'].update(max_candidates=1, exploration_trials=1, finalist_trials=1, top_k=1,
            max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        native = native_document(scenario_for(command))
        self.assertEqual(native['scenario']['battlefield']['improvised_spells'][0]['tier'], 'cardinal')
        for document, field, parse in ((raw, raw['scene'], parse_dynamic_encounter_request),
                (native, native['scenario']['battlefield'], parse_pc_melee_simulation_request)):
            row = field['improvised_spells'][0]
            tier = row.pop('tier')
            with self.assertRaises(ValueError):
                parse(json.dumps(document))
            row['tier'] = tier
            field['petty_spells'] = field.pop('improvised_spells')
            with self.assertRaises(ValueError):
                parse(json.dumps(document))
            field['improvised_spells'] = field.pop('petty_spells')
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command, result))
        replay = parse_pc_melee_simulation_request(json.dumps(report['validations'][0]['replay'])).request
        self.assertEqual(replay.scenario.battlefield.improvised_spells, command.request.battlefield.improvised_spells)
        sequential = run_pc_melee_simulation(replay)
        self.assertGreater(sequential.records[0].magic_counts[0].casting_actions, 0)
        self.assertEqual(sequential, run_pc_melee_simulation_parallel(replay, workers=2, batch_size=1))

    def test_generated_and_allied_npc_can_release_a_cardinal_spell(self):
        from random import Random
        from tests.integration.test_c26_npc_magic_native import mage, scene
        from towr.domain.turn_models import CombatSide

        raw = json.loads(Path('docs/examples/dynamic/npc-magic.request.json').read_text(encoding='utf-8'))
        raw['npc_count'] = {'minimum':1, 'maximum':1}
        raw['search_space'].update(reason=[6], willpower=[8], allowed_origins=['human'],
            weapon_skill=[1], melee=[2], strength=[1], ballistic_skill=[1], shooting=[2], armour=[None])
        allowed = raw['search_space']['allowed_magic_sources'][0]
        allowed['magic'].update(wizard_level=2, memorised_spells=[])
        allowed['talent']['acquisitions'] *= 2
        raw['search_space']['allowed_magic_sources'] = [allowed]
        actor_id, target = 'generated-npc:1', raw['party'][0]['actor_id']
        raw['party'][0]['characteristics'].update(toughness=10, weapon_skill=1, strength=1)
        raw['party'][0]['skills']['melee'] = 1
        raw['scene'].update(range='close', improvised_spells=[dict(id='spark', actor_id=actor_id,
            target_id=target, lore_id='elementalism', gm_confirmation_id='gm:spark',
            description='Touch of flame', effect='damage', range='close', tier='cardinal')])
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        rng = Random(42)
        wizard = next(row for row in (request.sample_npc(rng) for _ in range(32)) if row.wizard is not None)
        generated = request.scenario((wizard,), 'improvised:npc')
        ally = scene(ally=True, champion=True)
        model = replace(mage(champion=True), reason=6, willpower=8,
            wizard=replace(mage(champion=True).wizard, memorised_spells=()))
        member = model.participant('ally:mage', side=CombatSide.PLAYERS_AND_ALLIES)
        declaration = replace(request.battlefield.improvised_spells[0], actor_id='ally:mage', target_id='minion1')
        ally = replace(ally, npc_allies=(member,), facts=replace(ally.facts, can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG,
                improvised_spells=(declaration,)))
        for source, caster in ((generated, actor_id), (ally, 'ally:mage')):
            with self.subTest(caster=caster):
                battle = run_pc_melee_scenario(source, Constant(1))
                cast = next(row for row in completed_casting_proofs(battle.state.history) if row.actor_id == caster)
                self.assertIs(cast.spell_id.tier, ImprovisedTier.CARDINAL)
                self.assertIsNone(cast.glorious)
