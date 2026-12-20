"""Spell Recast uses actual native releases, targets, clocks and replay."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_melee_fixtures import with_pc_melee_brute
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_countercasting_models import PcCastingTestProof, completed_casting_proofs
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
from towr.domain.pc_spell_recast_models import PcMiscastRecastTarget, RecastFailure
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


RECAST = PcMagicTaskKind.MISCAST_RECAST
RECAST_TOTAL = (5, 6, 6, 6)


def recast_source(spell=PcSpellId.LIGHTNING_BLAST, target='minion1', *, rounds=1, **options):
    source = magic_scenario(reason=3, willpower=10, rounds=rounds, enemies=1, spells=(spell,),
        lores=('battle_magic' if spell is PcSpellId.FLEETFOOT else 'elementalism',))
    declaration = PcMiscastRecastTarget('pc1', spell.value, 'gm:recast', (target,), **options)
    return replace(source, battlefield=replace(scene().battlefield, miscast_recast_targets=(declaration,)),
        facts=scene().facts)


class TwoRecasts:
    def __init__(self):
        attempt = (9, 9, 9) + RECAST_TOTAL
        self.dice = iter((*attempt, 10, 10, *attempt))
        self.choices = []

    def randint(self, lower, upper):
        if lower == 0:
            choice = min(1, upper)
            self.choices.append((upper, choice))
            return choice
        return next(self.dice, 10)


class SpellRecastTests(PcPreparedAssertions, TestCase):
    def test_repeat_runs_real_damage_without_paying_for_another_casting_action(self):
        source = recast_source()
        battle = run_pc_melee_scenario(source, BattleDice(RECAST_TOTAL))
        step, = effects(battle, RECAST)
        original, repeated = completed_casting_proofs(battle.state.history)
        self.assertEqual(step.proof.result.selection.selected_option.option_id, original.source_id)
        self.assertEqual(repeated.targets.follow_ups[0].potency, 1)
        self.assertEqual(repeated.targets.follow_ups[0].target_id, 'minion1')
        self.assertEqual(step.source.round_state, step.state.round_state)
        self.assertEqual(sum(type(row) is PcCastingTestProof for row in battle.state.history), 1)
        cast, repeat = effects(battle, PcMagicTaskKind.DAMAGE)
        self.assertEqual(cast.state.enemy('minion1').state.injury.wounds, 0)
        self.assertEqual(repeat.state.enemy('minion1').state.injury.wounds, 1)
        self.assertIsNone(battle.unsupported)
        self.assert_same(source, factory=lambda seed: BattleDice(RECAST_TOTAL))

        edited = replace(step.proof.result.selection, selected_index=999)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source, replace(step.proof, result=replace(step.proof.result, selection=edited)))

    def test_repeat_is_a_distinct_ticket_for_the_next_miscast(self):
        source = with_pc_melee_brute(recast_source(rounds=2), 'minion1', wound_limit=5)
        dice = TwoRecasts()
        battle = run_pc_melee_scenario(source, dice)
        first, second = effects(battle, RECAST)
        self.assertEqual(dice.choices, [(0, 0), (2, 1)])
        self.assertEqual(second.proof.result.selection.selected_option.option_id,
            first.proof.result.release.source_id)
        self.assertEqual(len(completed_casting_proofs(battle.state.history)), 4)

    def test_unavailable_target_keeps_the_selection_without_replacement(self):
        source = recast_source(target='withdrawn')
        battle = run_pc_melee_scenario(source, BattleDice(RECAST_TOTAL))
        step, = effects(battle, RECAST)
        original, = completed_casting_proofs(battle.state.history)
        self.assertEqual(step.proof.result.selection.selected_option.option_id, original.source_id)
        self.assertIs(step.proof.result.failure, RecastFailure.TARGET_UNAVAILABLE)
        self.assertIsNone(step.proof.result.release)
        self.assertEqual(len(effects(battle, PcMagicTaskKind.DAMAGE)), 1)
        self.assertIsNone(battle.unsupported)

    def test_empty_history_and_missing_confirmation_are_distinct(self):
        source = recast_source()
        caster, = source.party
        weak = replace(caster, pc=replace(caster.pc, willpower=1))
        empty = run_pc_melee_scenario(replace(source, party=(weak,)),
            BattleDice((7, 8, 8)))
        step, = effects(empty, RECAST)
        self.assertIs(step.proof.result.failure, RecastFailure.NO_RELEASES)
        self.assertIsNone(step.proof.result.selection)
        missing = run_pc_melee_scenario(replace(source,
            battlefield=replace(source.battlefield, miscast_recast_targets=())), BattleDice(RECAST_TOTAL))
        step, = effects(missing, RECAST)
        self.assertIs(step.proof.result.failure, RecastFailure.NO_DECLARATION)
        self.assertIsNotNone(step.proof.result.selection)
        self.assertIsNone(missing.unsupported)

    def test_timed_repeat_has_its_own_future_turn_lifetime(self):
        source = recast_source(PcSpellId.FLEETFOOT, 'pc1', rounds=2)
        battle = run_pc_melee_scenario(source, BattleDice(RECAST_TOTAL, follow_up=1))
        step, = effects(battle, RECAST)
        original, repeated = pc_cast_spell_lifetimes(step.state)
        self.assertTrue(original.active)
        self.assertTrue(repeated.active)
        self.assertNotEqual(original.instance.id, repeated.instance.id)
        self.assertEqual(repeated.origin.creation_clock, step.source.round_state)
        self.assertEqual(repeated.future_turn_ends, 0)
        original, repeated = pc_cast_spell_lifetimes(battle.state)
        self.assertTrue(original.active)
        self.assertFalse(repeated.active)
        self.assertEqual(repeated.future_turn_ends, 1)

    def test_improvised_repeat_uses_new_gm_target_and_preserves_its_definition(self):
        from tests.integration.test_improvised_spell_tiers import source_for, spell_for
        from towr.domain.pc_improvised_spell_models import ImprovisedTier

        spell = spell_for(ImprovisedTier.PETTY)
        source = source_for(spell, reason=3, rounds=1, enemies=2)
        declaration = PcMiscastRecastTarget('pc1', spell.id, 'gm:recast', ('minion2',))
        source = replace(source, battlefield=replace(source.battlefield, miscast_recast_targets=(declaration,)))
        battle = run_pc_melee_scenario(source, BattleDice(RECAST_TOTAL))
        original, repeated = completed_casting_proofs(battle.state.history)
        self.assertEqual(original.targets.selected_target_id, 'minion1')
        self.assertEqual(repeated.targets.selected_target_id, 'minion2')
        self.assertEqual(repeated.spell_id, replace(spell, target_id='minion2'))
        self.assertEqual(repeated.targets.spell_rule_id, original.targets.spell_rule_id)

    def test_held_weapon_gets_real_athletics_against_repeat_smash(self):
        from tests.integration.test_battle_object_spells import smash_command
        from towr.domain.pc_smash_models import PcSmashDamage, PcSmashThreshold
        from towr.domain.weapon_inventory_models import WeaponItemLocation

        source = scenario_for(smash_command(held=True))
        held, = source.battlefield.smash_objects
        door = replace(held, id='door', zone=0, owner_id=None, weapon_source_id=None,
            thresholds=(PcSmashThreshold(1, PcSmashDamage.DISABLED),))
        caster, = source.party
        acquired, = caster.talents
        caster = replace(caster, wizard=replace(caster.wizard, wizard_level=1),
            talents=(replace(acquired, acquisitions=acquired.acquisitions[:1]),))
        enemy = source.enemies[0].definition.generated_components
        enemy = replace(enemy, athletics=4, agility=4).participant('generated-npc:1')
        declaration = PcMiscastRecastTarget('pc', 'smash', 'gm:recast', (held.id,))
        source = replace(source, party=(caster,), enemies=(enemy,), battlefield=replace(source.battlefield,
            smash_objects=(door, held), miscast_recast_targets=(declaration,)))
        for follow_up, expected in ((1, WeaponItemLocation.HELD), (10, WeaponItemLocation.SPENT)):
            with self.subTest(follow_up=follow_up):
                battle = run_pc_melee_scenario(source, BattleDice(RECAST_TOTAL, follow_up=follow_up))
                step, = effects(battle, PcMagicTaskKind.RECAST_SMASH_RESISTANCE)
                self.assertIsNone(step.proof.glorious)
                self.assertEqual(step.proof.task.target_id, held.id)
                item = battle.state.enemy('generated-npc:1').state.weapon_inventory.item(held.weapon_id)
                self.assertIs(item.location, expected)

    def test_bilocation_uses_one_roll_and_frozen_history_for_both_bodies(self):
        from tests.integration.test_pc_bilocation_combat import scenario
        from towr.domain.pc_magic_models import PcMiscastRollProof
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange

        source = scenario(RangedWeaponRange.CLOSE, reason=7)
        declaration = PcMiscastRecastTarget('pc1', 'bilocation', 'gm:recast', ('pc1',))
        source = replace(source, battlefield=replace(source.battlefield, miscast_recast_targets=(declaration,)))

        class BilocationDice:
            def __init__(self):
                self.values = iter((1, 1, 1, 1, 1, 9, 9, 7, 8, 8))
                self.selection_ranges = []

            def randint(self, lower, upper):
                if lower == 0:
                    self.selection_ranges.append((lower, upper))
                    return 0
                return next(self.values, 10)

        dice = BilocationDice()
        battle = run_pc_melee_scenario(source, dice)
        first, second = effects(battle, RECAST)
        self.assertNotEqual(first.proof.task.bilocation_target, second.proof.task.bilocation_target)
        self.assertEqual(dice.selection_ranges, [(0, 0), (0, 0)])
        self.assertEqual(sum(type(row) is PcMiscastRollProof for row in battle.state.history), 1)
        for step in (first, second):
            self.assertIs(step.proof.result.failure, RecastFailure.TARGET_UNAVAILABLE)
            self.assertIsNone(step.proof.result.release)

    def test_wind_blast_repeats_into_the_declared_empty_zone(self):
        source = scenario_for(command_for(PcSpellId.WIND_BLAST, count=1, miscast_recast_targets=[
            dict(caster_id='pc', spell='wind_blast', gm_confirmation_id='gm:winds', zones=[-1])]))
        caster, = source.party
        acquired, = caster.talents
        caster = replace(caster, wizard=replace(caster.wizard, wizard_level=1),
            talents=(replace(acquired, acquisitions=acquired.acquisitions[:1]),))
        battle = run_pc_melee_scenario(replace(source, party=(caster,)), BattleDice(RECAST_TOTAL))
        step, = effects(battle, RECAST)
        release = step.proof.result.release
        self.assertEqual(release.targets.selected_target_id, source.facts.zone_id + ':zone:-1')
        self.assertEqual(release.targets.follow_ups, ())
        self.assertIsNone(battle.unsupported)

    def test_npc_caster_repeats_its_own_release_without_fate(self):
        from tests.integration.test_c26_npc_magic_native import scene as npc_scene
        from towr.domain.turn_models import CombatSide

        source = npc_scene()
        enemy = source.enemies[0].definition.generated_components
        talent, = enemy.talents
        spell = PcSpellId.LIGHTNING_BLAST
        mage = replace(enemy, willpower=10, talents=(replace(talent, acquisitions=talent.acquisitions[:1]),),
            wizard=replace(enemy.wizard, wizard_level=1, memorised_spells=(spell,)))
        declaration = PcMiscastRecastTarget('minion1', spell.value, 'gm:recast', ('pc1',))
        source = replace(source, enemies=(mage.participant('minion1'),),
            facts=replace(scene().facts, no_ambush=False),
            battlefield=replace(scene().battlefield, ambushing_side=CombatSide.OPPOSITION,
                miscast_recast_targets=(declaration,)))
        battle = run_pc_melee_scenario(source, BattleDice(RECAST_TOTAL))
        step, = effects(battle, RECAST)
        release = step.proof.result.release
        self.assertEqual(release.actor_id, 'minion1')
        self.assertEqual(release.targets.follow_ups[0].target_id, 'pc1')
        self.assertIsNone(step.proof.glorious)

    def test_recast_selects_the_named_physical_body_or_records_unavailability(self):
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_bilocation import seed
        from tests.integration.test_pc_bilocation_combat import hostile_spell_scenario
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_spell_recast_models import PcRecastRecipientBody
        from towr.domain.turn_models import CombatSide

        for toughness, body, expected in (
                (20, BilocationBody.FIRST, 'pc1'),
                (20, BilocationBody.SECOND, 'start:bilocation:pc1:cast:bilocation-body'),
                (20, None, None), (1, BilocationBody.SECOND, None)):
            with self.subTest(toughness=toughness, body=body):
                source = hostile_spell_scenario(PcSpellId.LIGHTNING_BLAST,'elementalism',toughness=toughness)
                enemy = source.enemies[0].definition.generated_components
                talent, = enemy.talents
                mage = replace(enemy, reason=3, talents=(replace(talent,acquisitions=talent.acquisitions[:1]),),
                    wizard=replace(enemy.wizard,wizard_level=1))
                recipients = () if body is None else (PcRecastRecipientBody('pc1',body),)
                declaration = PcMiscastRecastTarget('minion1','lightning_blast','gm:recast',('pc1',),
                    recipient_bodies=recipients)
                source = with_spells(replace(source,enemies=(mage.participant('minion1'),),
                    facts=replace(source.facts,no_ambush=False),battlefield=replace(source.battlefield,
                        ambushing_side=CombatSide.OPPOSITION,miscast_recast_targets=(declaration,))),seed())
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                self.assertEqual(restored,source)
                battle = run_pc_melee_scenario(restored,BattleDice(RECAST_TOTAL))
                step, = effects(battle,RECAST)
                damage = effects(battle,PcMagicTaskKind.DAMAGE)
                self.assertIsNone(battle.unsupported)
                if expected is None:
                    self.assertIs(step.proof.result.failure,RecastFailure.TARGET_UNAVAILABLE)
                    self.assertEqual(len(damage),1)
                else:
                    self.assertIsNone(step.proof.result.failure)
                    self.assertEqual(len(damage),2)
                    self.assertEqual(damage[-1].proof.task.bilocation_target.body_id,expected)
                    if body is BilocationBody.FIRST:
                        self.assert_same(restored,factory=lambda _:BattleDice(RECAST_TOTAL))

    def test_dynamic_and_native_json_and_spawned_process_replay(self):
        from towr.simulation.pc_melee_models import pc_melee_trial_seed
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        spell = PcSpellId.LIGHTNING_BLAST
        command = command_for(spell, count=1, initial_range='close', miscast_recast_targets=[
            dict(caster_id='pc', spell=spell.value, gm_confirmation_id='gm:recast',
                target_ids=['generated-npc:1'], round_number=1)])
        native = scenario_for(command)
        self.assertEqual(native.battlefield.miscast_recast_targets,
            command.request.battlefield.miscast_recast_targets)

        from tests.integration.test_initial_bilocation_buffs import generated_document
        from towr.adapters.dynamic_encounter_json import (DynamicEncounterInputError,
            encode_dynamic_encounter_result,execute_dynamic_encounter,parse_dynamic_encounter_request)

        document = generated_document()
        actor = 'generated-npc:2'
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        document['scene']['miscast_recast_targets'] = [dict(caster_id='pc',spell=spell.value,
            gm_confirmation_id='gm:recast',target_ids=[actor],recipient_bodies=[dict(actor_id=actor,body='second')])]
        bounded = parse_dynamic_encounter_request(json.dumps(document))
        report = json.loads(encode_dynamic_encounter_result(bounded,execute_dynamic_encounter(bounded)))
        native = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request.scenario
        self.assertEqual(native.battlefield.miscast_recast_targets,bounded.request.battlefield.miscast_recast_targets)
        document['scene']['miscast_recast_targets'][0]['recipient_bodies'][0]['body'] = 'both'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(document))

        source = recast_source()
        for seed in range(10_000):
            rng = Random(pc_melee_trial_seed(seed, 0))
            casting = [rng.randint(1, 10) for _ in range(3)]
            if casting.count(9) == 3 and sum(rng.randint(1, 10) for _ in range(4)) in (23, 24):
                break
        else:
            self.fail('no deterministic Spell Recast sample')
        document = native_document(source)
        document['simulation']['master_seed'] = str(seed)
        replay = parse_pc_melee_simulation_request(json.dumps(document)).request
        self.assertEqual(replay.scenario, source)
        battle = run_pc_melee_scenario(replay.scenario, Random(replay.seed_for(0)))
        self.assertIsNotNone(effects(battle, RECAST)[0].proof.result.release)
        self.assertEqual(run_pc_melee_simulation(replay),
            run_pc_melee_simulation_parallel(replay, workers=2, batch_size=1))
