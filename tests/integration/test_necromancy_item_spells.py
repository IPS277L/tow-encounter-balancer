"""Finite necromantic items through native Casting, paid actions and replay."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_corpse_spells import ENEMY, corpse
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.unit.test_ingestion_models import exposure
from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result, execute_dynamic_encounter
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import AttackOutcome, ImpactOutcome
from towr.domain.condition_models import Condition
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_necromancy_item_models import SKULL, VITAE, PcSkullOrder, live_necromancy_items
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof, spell_plan
from towr.domain.pc_screaming_skull_models import PcSkullAttackProof, PcSkullBreakProof
from towr.domain.pc_vitae_models import PcVitaeProof, vitae_exposures
from towr.domain.turn_models import CombatActionKind
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def blood(*, species='human', caster='pc'):
    return dict(id='vial', corpse_id='body', caster_id=caster, donor_species=species, caster_species='human',
        recent_death_confirmation_id='gm:recent', gm_confirmation_id='gm:blood', corruption_degree='profane')


def skull(identifier='skull', corpse_id='body', caster='pc'):
    return dict(id=identifier, corpse_id=corpse_id, caster_id=caster,
        thinking_being_confirmation_id='gm:thinking', gm_confirmation_id='gm:skull')


def order(skull_id='skull', caster='pc', target=ENEMY):
    return dict(caster_id=caster, skull_id=skull_id, target_id=target, round_number=1, gm_confirmation_id='gm:bash')


def vitae_source(*, species='human', duration=False, aftermath=()):
    source = scenario_for(command_for(VITAE, count=1, initial_range='close', necromancy_corpses=[corpse('body')],
        blood_vials=[blood(species=species)], aftermath=list(aftermath)))
    toxin = exposure(target='pc', anchor_actor_id='pc', round_number=2, rating=4, environmental=True,
        failure_causes_wound=True, failure_conditions=(Condition.DRAINED, Condition.BURDENED))
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
    boundaries = tuple(PcEnvironmentBoundary(f'dawn:{number}', 'gm:dawn', number, EnvironmentMoment.DAWN)
        for number in (2, 3, 4)) if duration else ()
    if duration:
        toxin = replace(toxin, round_number=4, failure_causes_wound=False)
    return replace(source, max_rounds=4 if duration else 2, battlefield=replace(source.battlefield,
        toxin_exposures=(toxin,), environment_boundaries=boundaries))


def vitae_dice(seed=None):
    return PrefixDice((1,)*3 + (10,)*13 + (1,)*3)


class NecromancyVitaeTests(PcPreparedAssertions, TestCase):
    def test_paid_recover_treats_the_actual_wound_and_consumes_one_exact_vial(self):
        source = vitae_source()
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored, vitae_dice())
        drink, = (step for step in battle.steps if type(step.proof) is PcVitaeProof)
        actor = 'pc'
        before = drink.source.participant(actor)
        after = drink.state.participant(actor)
        self.assertTrue(before.injury.conditions.has(Condition.DRAINED))
        self.assertTrue(before.injury.conditions.has(Condition.BURDENED))
        self.assertFalse(after.injury.conditions.has(Condition.DRAINED))
        self.assertFalse(after.injury.conditions.has(Condition.BURDENED))
        wound, = after.injury.wounds
        self.assertEqual(wound.table_total, before.injury.wounds[0].table_total)
        self.assertTrue(wound.treated)
        self.assertFalse(wound.healed)
        self.assertEqual(after.daily_wounds, before.daily_wounds)
        self.assertIs(drink.proof.result.slot.declaration.kind, CombatActionKind.RECOVER)
        self.assertTrue(drink.proof.result.slot.closed)
        self.assertFalse(live_necromancy_items(drink.state, VITAE))
        self.assertEqual(vitae_exposures(drink.state, actor), (drink.proof.exposure,))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(drink.source, replace(drink.proof, exposure=None))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(drink.state, drink.proof)
        self.assert_same(source, factory=vitae_dice)

    def test_cast_and_species_are_separate_and_an_undrunk_vial_adds_no_exposure(self):
        battle = run_pc_melee_scenario(vitae_source(species='dwarf'), vitae_dice())
        cast, = completed_casting_proofs(battle.state.history)
        self.assertEqual(cast.spell_id, VITAE)
        self.assertTrue(live_necromancy_items(battle.state, VITAE))
        self.assertFalse(vitae_exposures(battle.state, 'pc'))
        self.assertFalse(any(type(step.proof) is PcVitaeProof for step in battle.steps))
        self.assertFalse(battle.state.participant('pc').injury.wounds[0].treated)

    def test_elapsed_day_removes_eligibility_before_the_next_turn(self):
        source = vitae_source(duration=True)
        from towr.domain.pc_ongoing_lifetime_models import PcSpellRoundAdvanceProof
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*3))
        boundaries = tuple(step.state for step in battle.steps if type(step.proof) is PcSpellRoundAdvanceProof)
        self.assertEqual(tuple(bool(live_necromancy_items(state, VITAE)) for state in boundaries), (True, True, False))
        self.assertFalse(any(type(step.proof) is PcVitaeProof for step in battle.steps))

    def test_hostile_wizard_drinks_its_own_vial_with_no_fate(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.turn_models import CombatSide

        source = scenario_for(command_for(VITAE, count=1, initial_range='close',
            necromancy_corpses=[corpse('body', access=(ENEMY,))], blood_vials=[blood(caster=ENEMY)]))
        original = mage(champion=True)
        npc = replace(original, reason=3, willpower=10,
            wizard=replace(original.wizard, lores=('necromancy',), memorised_spells=(VITAE,)))
        toxin = exposure(target=ENEMY, anchor_actor_id=ENEMY, round_number=2, rating=8,
            environmental=True, failure_conditions=(Condition.DRAINED,))
        scene = replace(source.battlefield, ambushing_side=CombatSide.OPPOSITION, toxin_exposures=(toxin,))
        source = replace(source, max_rounds=2, enemies=(npc.participant(ENEMY),),
            facts=replace(source.facts, no_ambush=False), battlefield=scene)
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*3))
        drink, = (step for step in battle.steps if type(step.proof) is PcVitaeProof)
        self.assertEqual(drink.proof.item.caster_id, ENEMY)
        self.assertTrue(pc_actor_injury(drink.source, ENEMY).conditions.has(Condition.DRAINED))
        self.assertFalse(pc_actor_injury(drink.state, ENEMY).conditions.has(Condition.DRAINED))
        self.assertFalse(hasattr(drink.state.enemy(ENEMY).state, 'fate'))

    def test_aftermath_includes_only_actual_drinking(self):
        from towr.domain.corruption_models import ChaosExposureDegree
        from towr.domain.pc_aftermath_models import pc_aftermath_targets
        from towr.domain.pc_melee_result_models import PcMeleeOutcome

        aftermath = dict(id='day', target_id='pc', gm_confirmation_id='gm:day',
            vitae_failure_condition='drained', chaos=dict(failure_condition='drained',
                exposures=[dict(id='other:exposure', degree='subtle')]))
        source = vitae_source(aftermath=(aftermath,))
        scene = source.battlefield
        for species in ('human', 'dwarf'):
            with self.subTest(species=species):
                vial, = scene.blood_vials
                variant = replace(source, battlefield=replace(scene, blood_vials=(replace(vial, donor_species=species),)))
                battle = run_pc_melee_scenario(variant, vitae_dice())
                (fact, actor), = pc_aftermath_targets(battle.state, PcMeleeOutcome.OBJECTIVE_ACHIEVED)
                self.assertEqual(actor, 'pc')
                expected = (ChaosExposureDegree.SUBTLE,)
                if species == 'human':
                    expected += (ChaosExposureDegree.PROFANE,)
                self.assertEqual(tuple(row.degree for row in fact.chaos.exposures), expected)


class ScreamingSkullTests(PcPreparedAssertions, TestCase):
    def test_one_release_turn_order_hits_and_ignites_through_armour(self):
        source = scenario_for(command_for(SKULL, count=1, initial_range='close',
            necromancy_corpses=[corpse('body'), corpse('second'), corpse('far', zone=1)],
            thinking_skulls=[skull(), skull('other', 'second'), skull('far-skull', 'far')], skull_orders=[order()]))
        initial = tactical_snapshot(source, 'pc')
        self.assertEqual(spell_plan(initial, 'pc', 1, only_spell=SKULL).targets, ('skull',))
        self.assertEqual(spell_plan(initial, 'pc', 3, only_spell=SKULL).targets, ('skull', 'other'))
        npc = source.enemies[0].definition.generated_components
        source = replace(source, enemies=(replace(npc, toughness=10).participant(ENEMY),))
        battle = run_pc_melee_scenario(source, Constant(1))
        bash, = (step for step in battle.steps if type(step.proof) is PcSkullAttackProof)
        self.assertIs(bash.proof.result.outcome, AttackOutcome.HIT)
        self.assertIs(bash.proof.result.impact, ImpactOutcome.STAGGERED)
        self.assertEqual(bash.proof.result.damage, 6 + bash.proof.result.success_margin)
        self.assertEqual(bash.source.round_state, bash.state.round_state)
        self.assertEqual(tuple(item.item_id for item in live_necromancy_items(bash.state, SKULL)), ('other',))
        fire, = (step for step in battle.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.SPELL_CONDITION)
        self.assertEqual(fire.proof.result.state.magical_fire_hazard_rating, 2)
        hit, = (step for step in battle.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.DAMAGE)
        self.assertEqual(hit.proof.task.value, bash.proof.result.damage)
        self.assertFalse(hit.state.enemy(ENEMY).state.injury.wounds)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(bash.source, replace(bash.proof, item=replace(bash.proof.item, item_id='other')))
        with self.assertRaises(ValueError):
            replace(source.battlefield, skull_orders=(*source.battlefield.skull_orders,
                PcSkullOrder('pc', 'other', ENEMY, 1, 'gm:duplicate')))
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_missed_order_returns_and_an_enemy_can_destroy_it_with_a_paid_attack(self):
        source = scenario_for(command_for(SKULL, count=1, initial_range='close',
            necromancy_corpses=[corpse('body')], thinking_skulls=[skull()], skull_orders=[order()],
            skull_strikes=[dict(actor_id=ENEMY, skull_id='skull', round_number=1, gm_confirmation_id='gm:strike')]))
        dice = (1,)*3 + (10,)*3 + (1,)*12
        battle = run_pc_melee_scenario(source, PrefixDice(dice))
        bash, = (step for step in battle.steps if type(step.proof) is PcSkullAttackProof)
        strike, = (step for step in battle.steps if type(step.proof) is PcSkullBreakProof)
        self.assertIs(bash.proof.result.outcome, AttackOutcome.MISS)
        self.assertEqual(live_necromancy_items(bash.state, SKULL), (bash.proof.item,))
        self.assertTrue(strike.proof.destroyed)
        self.assertIs(strike.proof.receipt.declaration.kind, CombatActionKind.ATTACK)
        self.assertFalse(live_necromancy_items(strike.state, SKULL))
        self.assertFalse(battle.state.enemy(ENEMY).state.injury.conditions.has(Condition.ABLAZE))
        self.assert_same(source, factory=lambda seed: PrefixDice(dice))

    def test_hostile_wizard_orders_its_own_skull_against_a_pc(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.turn_models import CombatSide

        source = scenario_for(command_for(SKULL, count=1, initial_range='close',
            necromancy_corpses=[corpse('body', access=(ENEMY,))], thinking_skulls=[skull(caster=ENEMY)],
            skull_orders=[order(caster=ENEMY, target='pc')]))
        npc = mage(champion=True)
        caster = replace(npc, reason=3, willpower=10,
            wizard=replace(npc.wizard, lores=('necromancy',), memorised_spells=(SKULL,)))
        source = replace(source, enemies=(caster.participant(ENEMY),),
            facts=replace(source.facts, no_ambush=False), battlefield=replace(source.battlefield,
                ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(source, Constant(1))
        bash, = (step for step in battle.steps if type(step.proof) is PcSkullAttackProof)
        self.assertEqual(bash.proof.order.caster_id, ENEMY)
        self.assertEqual(bash.proof.order.target_id, 'pc')
        self.assertFalse(hasattr(bash.state.enemy(ENEMY).state, 'fate'))

    def test_ranged_strike_destroying_a_skull_spends_a_loaded_crossbow(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_necromancy_item_models import PcSkullStrike, PcThinkingSkull
        from towr.domain.pc_necromancy_corpse_models import PcNecromancyCorpse
        from towr.domain.turn_models import CombatSide

        source = magic_battle('crossbow', distance='medium')
        npc = mage(champion=True)
        npc = replace(npc, reason=3, willpower=10, wizard=replace(npc.wizard, lores=('necromancy',), memorised_spells=(SKULL,)))
        scene = replace(source.battlefield, ambushing_side=CombatSide.OPPOSITION,
            necromancy_corpses=(PcNecromancyCorpse('body', 1, 'gm:body', 'gm:death', (ENEMY,)),),
            thinking_skulls=(PcThinkingSkull('skull', 'body', ENEMY, 'gm:thinking', 'gm:skull'),),
            skull_strikes=(PcSkullStrike('pc', 'skull', 1, 'gm:shoot'),))
        source = replace(source, battlefield=scene, facts=replace(source.facts, no_ambush=False),
            enemies=(npc.participant(ENEMY),))
        battle = run_pc_melee_scenario(source, Constant(1))
        strike, = (step for step in battle.steps if type(step.proof) is PcSkullBreakProof)
        self.assertTrue(strike.proof.destroyed)
        self.assertTrue(strike.proof.previous_reload.loaded)
        self.assertFalse(strike.proof.reload.loaded)
        self.assertFalse(live_necromancy_items(strike.state, SKULL))

    def test_unused_skulls_including_a_returned_skull_expire_at_victory(self):
        from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof

        source = scenario_for(command_for(SKULL, count=1, allies=1, initial_range='close',
            necromancy_corpses=[corpse('body'), corpse('second')], thinking_skulls=[skull(), skull('other', 'second')],
            skull_orders=[order()]))
        caster, ally = source.party
        ally = replace(ally, pc=replace(ally.pc, strength=10, weapon_skill=8, melee=9), talent_facts=None)
        enemy = source.enemies[0].definition.generated_components
        enemy = replace(enemy, toughness=1, agility=1, defence=2, talents=(), talent_facts=None)
        source = replace(source, party=(caster, ally), enemies=(enemy.participant(ENEMY),))
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*3 + (10,)*3 + (1,)*30))
        bash, = (step for step in battle.steps if type(step.proof) is PcSkullAttackProof)
        self.assertIs(bash.proof.result.outcome, AttackOutcome.MISS)
        ending, = (step for step in battle.steps if type(step.proof) is PcOngoingBattleEndProof)
        self.assertEqual(tuple(item.item_id for item in live_necromancy_items(ending.source, SKULL)), ('skull', 'other'))
        self.assertFalse(live_necromancy_items(ending.state, SKULL))

    def test_dispel_retires_the_live_skull_before_a_later_order(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        source = scenario_for(command_for(SKULL, count=1, initial_range='close',
            necromancy_corpses=[corpse('body')], thinking_skulls=[skull()],
            runtime_dispel_access=[dict(caster_id='pc', spell='screaming_skull',
                accessible_actor_ids=[ENEMY], gm_confirmation_id='gm:dispel')]))
        original = mage(champion=True)
        npc = replace(original, reason=6, willpower=8, wizard=replace(original.wizard, memorised_spells=()),
            talents=(*original.talents, free_dispeller()))
        scene = replace(source.battlefield, skull_orders=(PcSkullOrder('pc', 'skull', ENEMY, 2, 'gm:order'),))
        source = replace(source, max_rounds=2, enemies=(npc.participant(ENEMY),), battlefield=scene)
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*3 + (10,)*6 + (1,)*30))
        dispel, = (step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(live_necromancy_items(dispel.source, SKULL))
        self.assertFalse(live_necromancy_items(dispel.state, SKULL))
        self.assertFalse(any(type(step.proof) is PcSkullAttackProof for step in battle.steps))

    def test_both_json_families_keep_the_order_in_a_process_replay(self):
        command = command_for(SKULL, count=1, initial_range='close',
            necromancy_corpses=[corpse('body')], thinking_skulls=[skull()], skull_orders=[order()])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command, result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.skull_orders, command.request.battlefield.skull_orders)
        self.assertEqual(request.scenario.battlefield.thinking_skulls, command.request.battlefield.thinking_skulls)
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request, workers=2, batch_size=1))
