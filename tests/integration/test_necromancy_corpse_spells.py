"""Confirmed remains through combat Casting and both public JSON1 paths."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result, execute_dynamic_encounter
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_magic_models import PcMagicEffectProof, spell_plan
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_necromancy_corpse_models import PcFinalActReenactment
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


FINAL = PcSpellId.THE_FINAL_ACT
RAISE = PcSpellId.RAISE_THE_DEAD
ENEMY = 'generated-npc:1'


def corpse(actor, *, zone=0, access=('pc',), actions=('reaches for a cup', 'collapses')):
    return dict(corpse_id=actor, zone=zone, gm_confirmation_id=f'gm:body:{actor}',
        death_confirmation_id=f'gm:death:{actor}', ritual_access_actor_ids=access, dying_actions=actions)


def final_acts(battle):
    return tuple(step for step in battle.steps if type(step.proof) is PcMagicEffectProof
        and type(step.proof.result) is PcFinalActReenactment)


def raise_body(actor, *, weapon='spear', target=ENEMY, access=('pc',), close=()):
    return dict(corpse(actor, access=access), raising=dict(weapon=weapon,
        order={} if target is None else dict(target_id=target), close_actor_ids=close))


def raised_bodies(battle):
    from towr.domain.pc_raise_dead_models import raised_skeleton_arrival
    return tuple(arrival for step in battle.steps
        if (arrival := raised_skeleton_arrival(step.proof)) is not None)


class FinalActTests(PcPreparedAssertions, TestCase):
    def test_paid_last_rites_excludes_the_same_body_from_necromancy(self):
        from tests.integration.test_pc_last_rites import pray
        from tests.integration.test_pc_world_prayers import initial
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_necromancy_corpse_models import PcNecromancyCorpse, available_necromancy_corpses
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state

        original, caster = initial(PrayerId.LAST_RITES)
        remains = PcNecromancyCorpse('local:corpse', 0, 'gm:body', 'gm:death', (caster,), ('falls',))
        scene = replace(original.source.battlefield, necromancy_corpses=(remains,))
        before = prepare_pc_melee_state(replace(original.source, battlefield=scene))
        self.assertEqual(tuple(row.corpse_id for row in available_necromancy_corpses(before, caster)),
            (remains.corpse_id,))
        after, _ = pray(before, caster, remains.corpse_id)
        self.assertEqual(available_necromancy_corpses(after, caster), ())

    def test_potency_only_selects_confirmed_accessible_dead_bodies(self):
        source = scenario_for(command_for(FINAL, count=1, initial_range='close', necromancy_corpses=[
            corpse('first'), corpse(ENEMY), corpse('far', zone=1),
            corpse('inaccessible', access=(ENEMY,)), corpse('second'), corpse('unobserved', actions=()),
        ]))
        frame = tactical_snapshot(source, 'pc')
        self.assertEqual(spell_plan(frame, 'pc', 1, only_spell=FINAL).targets, ('first',))
        self.assertEqual(spell_plan(frame, 'pc', 5, only_spell=FINAL).targets, ('first', 'second'))
        self.assertEqual(spell_plan(frame, 'pc', 5, only_spell=FINAL, maximum_targets=1).targets, ('first',))

    def test_cast_records_actions_and_cold_replay_rejects_replaced_account(self):
        source = scenario_for(command_for(FINAL, count=1, initial_range='close',
            necromancy_corpses=[corpse('first'), corpse('second')]))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored, Constant(1))
        steps = final_acts(battle)
        self.assertEqual(tuple(step.proof.result.corpse.corpse_id for step in steps), ('first', 'second'))
        for step in steps:
            self.assertEqual(step.proof.result.dying_actions, ('reaches for a cup', 'collapses'))
            self.assertEqual(step.state.party, step.source.party)
            self.assertEqual(step.state.enemies, step.source.enemies)
            self.assertEqual(step.state.battlefield, step.source.battlefield)
        step = steps[0]
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source, replace(step.proof,
                result=replace(step.proof.result, dying_actions=('survives',))))
        self.assert_same(restored, factory=lambda seed: Constant(1))

    def test_dynamic_search_keeps_source_in_sequential_and_process_replay(self):
        command = command_for(FINAL, count=1, initial_range='close', necromancy_corpses=[corpse('first')])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command, result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.necromancy_corpses, command.request.battlefield.necromancy_corpses)
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request, workers=2, batch_size=1))


class RaiseDeadTests(PcPreparedAssertions, TestCase):
    def test_raise_dead_source_is_kept_in_dynamic_process_replay(self):
        command = command_for(RAISE, count=1, initial_range='close',
            necromancy_corpses=[raise_body('fallen')])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command, result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.necromancy_corpses, command.request.battlefield.necromancy_corpses)
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request, workers=2, batch_size=1))

    def test_book_profile_joins_round_two_and_obeys_changed_order(self):
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.pc_raise_dead_models import PcSkeletonOrderProof, SKELETON_FEARSOME
        from towr.domain.pc_undead_minion_models import pc_undead_minion_source
        from towr.domain.turn_models import CombatSide, CombatTurnStartResult

        other = 'generated-npc:2'
        source = scenario_for(command_for(RAISE, count=2, initial_range='close',
            necromancy_corpses=[raise_body('fallen', close=(ENEMY, other))],
            raise_dead_orders=[dict(caster_id='pc', corpse_id='fallen', round_number=2,
                order=dict(target_id=other), gm_confirmation_id='gm:order')]))
        source = replace(source, max_rounds=2)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored, Constant(1))
        arrival, = raised_bodies(battle)
        profile = arrival.initial_snapshot.definition
        self.assertEqual((arrival.npc.speed, profile.resilience.toughness, profile.resilience.bonus),
            (MovementSpeed.SLOW, 3, 1))
        self.assertIs(arrival.initial_snapshot.state.side, CombatSide.PLAYERS_AND_ALLIES)
        self.assertFalse(hasattr(battle.state.enemy(arrival.actor_id).state, 'fate'))
        self.assertIsNotNone(pc_undead_minion_source(battle.state, arrival.actor_id))
        turn, = (step for step in battle.steps if type(step.proof) is CombatTurnStartResult
            and step.proof.turn.actor_id == arrival.actor_id)
        self.assertEqual(turn.state.round_state.round_number, 2)
        order, = (step for step in battle.steps if type(step.proof) is PcSkeletonOrderProof)
        self.assertEqual(order.source.round_state, order.state.round_state)
        strike, = (step for step in battle.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id == arrival.actor_id)
        self.assertEqual(strike.proof.request.target_id, other)
        self.assertIn(SKELETON_FEARSOME, tuple(row.rule_id
            for row in strike.proof.request.kernel_request.attack.secondary_effects))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(order.source, replace(order.proof, skeleton_id='foreign'))

    def test_hostile_wizard_has_two_slots_and_one_exposure_for_one_cast(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_raise_dead_models import raise_dead_exposures
        from towr.domain.turn_models import CombatSide

        rows = [raise_body(f'fallen:{index}', weapon='warbow', target='pc', access=(ENEMY,))
            for index in range(3)]
        source = scenario_for(command_for(FINAL, count=1, initial_range='close', necromancy_corpses=rows,
            raise_dead_corruption=[dict(caster_id=ENEMY, degree='profane', gm_confirmation_id='gm:exposure')]))
        original = mage(champion=True)
        enemy = replace(original, reason=4, willpower=10,
            wizard=replace(original.wizard, lores=('necromancy',), memorised_spells=(RAISE,)))
        source = replace(source, enemies=(enemy.participant(ENEMY),))
        battle = run_pc_melee_scenario(source, Constant(1))
        arrivals = raised_bodies(battle)
        self.assertEqual(tuple(row.corpse.corpse_id for row in arrivals), ('fallen:0', 'fallen:1'))
        self.assertTrue(all(row.initial_snapshot.state.side is CombatSide.OPPOSITION for row in arrivals))
        self.assertEqual(tuple(row.id for row in raise_dead_exposures(battle.state, ENEMY)), (arrivals[0].cast_id,))
        self.assertFalse(raise_dead_exposures(battle.state, 'pc'))
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_warbow_shoots_and_horde_help_spends_a_slot_without_a_test(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_melee_result_models import PcAttackProof, PcNpcHelpProof
        from towr.domain.pc_raise_dead_models import SKELETON_HORDE

        ally = 'ally:1'
        source = scenario_for(command_for(RAISE, count=1, allies=1, initial_range='close', necromancy_corpses=[
            raise_body('first', weapon='warbow', target=None, close=(ENEMY, ally)),
            raise_body('second', weapon='warbow'),
        ]))
        # A helper ties up the enemy at Close. The second bow can still shoot
        # from Short. Both raised bodies share the caster's actual side.
        from tests.integration.test_c26_npc_magic_native import mage
        caster, fighter = source.party
        fighter = replace(fighter, pc=replace(fighter.pc, weapon_skill=1, melee=2, strength=1))
        enemy = replace(mage(), wizard=None, talents=(), strength=1)
        source = replace(source, max_rounds=2, party=(caster, fighter), enemies=(enemy.participant(ENEMY),))
        battle = run_pc_melee_scenario(source, PrefixDice((1, 1, 1) + (10,)*8 + (1,)*25))
        first, second = raised_bodies(battle)
        shot, = (step.proof for step in battle.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id == second.actor_id)
        self.assertIsNotNone(shot.npc_ranged_shot)
        self.assertEqual(shot.request.target_id, ENEMY)
        helper, = (step for step in battle.steps if type(step.proof) is PcNpcHelpProof
            and step.proof.request.actor_id == first.actor_id)
        self.assertEqual(helper.proof.request.beneficiary_id, ally)
        self.assertEqual(helper.proof.execution.bonus.rule_id, SKELETON_HORDE)
        self.assertTrue(helper.proof.execution.slot.closed)
        strike, = (step.proof for step in battle.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id == ally and step.source.round_state.round_number == 2)
        modifier, = (row for row in strike.request.kernel_request.attack.attacker_test.dice_modifiers
            if row.rule_id == SKELETON_HORDE)
        self.assertEqual(modifier.amount, 1)
        self.assertTrue(modifier.bypasses_pool_cap)

    def test_expiry_returns_remains_and_releases_the_slot(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_last_rites_models import pc_last_rites_corpse_facts
        from towr.domain.pc_raise_dead_models import PcSkeletonExpiryProof

        source = scenario_for(command_for(RAISE, count=1, initial_range='close',
            environment_boundaries=[dict(id=f'day:{day}', gm_confirmation_id=f'gm:dawn:{day}',
                round_number=day, moment='dawn') for day in (2, 3, 4)],
            necromancy_corpses=[raise_body('fallen', target=None)]))
        source = replace(source, max_rounds=4)
        battle = run_pc_melee_scenario(source, PrefixDice((1, 1, 1, 10)))
        first = raised_bodies(battle)[0]
        self.assertEqual(first.potency, 3)
        expiry, = (step for step in battle.steps if type(step.proof) is PcSkeletonExpiryProof)
        self.assertEqual(expiry.proof.skeleton_ids, (first.actor_id,))
        self.assertEqual(expiry.proof.round_number, 4)
        self.assertTrue(expiry.state.reinforcements[0].departed)
        self.assertEqual(tuple(row.corpse_id for row in pc_last_rites_corpse_facts(expiry.state)), ('fallen',))
        self.assertFalse(any(row.entity_id == first.actor_id for row in expiry.state.battlefield.spatial.placements))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(expiry.source, replace(expiry.proof, corpses=()))

    def test_released_skeleton_uses_normal_casting_dispelling(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
        from towr.domain.pc_raise_dead_models import PcSkeletonExpiryProof

        source = scenario_for(command_for(RAISE, count=1, initial_range='close',
            necromancy_corpses=[raise_body('fallen')],
            runtime_dispel_access=[dict(caster_id='pc', spell='raise_the_dead',
                accessible_actor_ids=[ENEMY], gm_confirmation_id='gm:dispel')]))
        original = mage(champion=True)
        npc = replace(original, reason=6, willpower=8, wizard=replace(original.wizard, memorised_spells=()),
            talents=(*original.talents, free_dispeller()))
        source = replace(source, enemies=(npc.participant(ENEMY),))
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*3 + (10,)*6 + (1,)*30))
        dispel, = (step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        expiry, = (step for step in battle.steps if type(step.proof) is PcSkeletonExpiryProof)
        self.assertEqual(expiry.proof.skeleton_ids, (raised_bodies(battle)[0].actor_id,))
        self.assertTrue(expiry.state.reinforcements[0].departed)

    def test_end_of_day_uses_worst_actual_exposure_and_skips_an_uncast_spell(self):
        from towr.domain.corruption_models import ChaosExposureDegree, CorruptionStage
        from towr.domain.pc_aftermath_models import pc_aftermath_targets
        from towr.domain.pc_melee_result_models import PcMeleeOutcome

        fixed_exposure = dict(id='ruin', degree='subtle')
        exposure = dict(caster_id='pc', degree='soul_searing', gm_confirmation_id='gm:necro-taint')
        aftermath = dict(id='taint', target_id='pc', gm_confirmation_id='gm:end-day',
            raise_dead_failure_condition='drained', chaos=dict(exposures=[fixed_exposure],
                failure_condition='drained'))
        source = scenario_for(command_for(RAISE, count=1, allies=1, initial_range='close',
            necromancy_corpses=[raise_body('fallen')], raise_dead_corruption=[exposure], aftermath=[aftermath]))
        caster, fighter = source.party
        fighter = replace(fighter, pc=replace(fighter.pc, weapon_skill=8, melee=8, strength=10))
        enemy = source.enemies[0].definition.generated_components
        source = replace(source, party=(caster, fighter),
            enemies=(replace(enemy, weapon_skill=1, toughness=2, defence=2,
                talents=(), talent_facts=None).participant(ENEMY),))
        battle = run_pc_melee_scenario(source, Constant(1))
        self.assertIs(battle.outcome, PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        row, = battle.aftermath
        self.assertEqual(tuple(value.degree for value in row.opportunity.chaos.exposures),
            (ChaosExposureDegree.SUBTLE, ChaosExposureDegree.SOUL_SEARING))
        self.assertIsNone(row.corruption_roll)
        self.assertIs(row.corruption_stage, CorruptionStage.VULNERABLE)
        fact, = pc_aftermath_targets(run_pc_melee_scenario(
            replace(source, battlefield=replace(source.battlefield, necromancy_corpses=())),
            Constant(1)).state, PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(len(fact[0].chaos.exposures), 1)
