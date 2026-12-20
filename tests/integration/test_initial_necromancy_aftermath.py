"""Confirmed historical Necromancy consequences through native and dynamic combat."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_final_necromancy_spells import age, boundary, roundtrip
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_corpse_spells import ENEMY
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
from towr.domain.pc_curse_of_years_models import CURSE, PcInitialAgeing, ageing_history, ageing_conditions
from towr.domain.pc_elemental_weather_models import EnvironmentMoment
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
from towr.domain.pc_seance_models import SEANCE, PcInitialVoiceLoss, has_spoken_voice
from towr.domain.pc_truthbound_models import allowed_spoken_words
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def prior_age(*, actor=ENEMY, caster='pc', dice=(1, 2), identifier='age:prior'):
    return dict(id=identifier, caster_id=caster, actor_id=actor, dice=list(dice), gm_confirmation_id='gm:prior-age')


def prior_voice(caster='pc'):
    return dict(id='voice:prior', caster_id=caster, gm_confirmation_id='gm:prior-theft')


class InitialNecromancyAftermathTests(PcPreparedAssertions, TestCase):
    def test_confirmed_age_accumulates_and_later_cast_uses_actual_age(self):
        source = scenario_for(command_for(CURSE, count=1, initial_range='close', age_facts=[age(27)],
            initial_ageing=[prior_age(), prior_age(dice=(2,), identifier='age:second')]))
        self.assertEqual(roundtrip(source), source)
        battle = run_pc_melee_scenario(source, Constant(1))
        first, second = checks(battle, PcInitialAgeing)
        self.assertEqual([(entry.age_before, entry.age_after) for entry in ageing_history(battle.state, ENEMY)],
            [(20, 23), (23, 25), (25, 28)])
        self.assertFalse(completed_casting_proofs(second.state.history))
        self.assertTrue(ageing_history(battle.state, ENEMY)[-1].permanent)
        self.assertEqual(ageing_conditions(battle.state, ENEMY), frozenset((Condition.DRAINED,)))
        proof = pc_melee_proof_event(first.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.source, replace(proof, result=replace(proof.result, dice=(3,))))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.state, proof)
        self.assert_same(source, factory=lambda _: Constant(1))

    def test_temporary_age_expires_at_actual_victory_and_keeps_independent_disease(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.faith_scene_models import FaithSceneContext
        base = unmemorised(scenario_for(command_for(CURSE, count=1, allies=1, initial_range='close',
            age_facts=[age(80)], initial_ageing=[prior_age()])))
        caster, fighter = base.party
        fighter = replace(fighter, pc=replace(fighter.pc, strength=10, weapon_skill=8, melee=9), talent_facts=None)
        enemy = replace(base.enemies[0].definition.generated_components, toughness=1, agility=1, defence=2,
            talents=(), talent_facts=None)
        base = replace(base, party=(caster, fighter), enemies=(enemy.participant(ENEMY),))
        for disease in (False, True):
            with self.subTest(disease=disease):
                source = base
                if disease:
                    ailment = FaithAilment('sickness', 'gm:sickness', FaithAilmentKind.DISEASE,
                        frozenset((Condition.DRAINED,)))
                    context = FaithSceneContext('gm:scene', (), (), ailments=(FaithAilmentState(ENEMY, (ailment,)),))
                    source = replace(base, battlefield=replace(base.battlefield, faith_context=context))
                battle = run_pc_melee_scenario(source, Constant(1))
                opening, = checks(battle, PcInitialAgeing)
                self.assertTrue(opening.state.enemy(ENEMY).state.injury.conditions.has(Condition.DRAINED))
                self.assertTrue(checks(battle, PcOngoingBattleEndProof))
                self.assertFalse(ageing_conditions(battle.state, ENEMY))
                self.assertEqual(ageing_history(battle.state, ENEMY)[-1].age_after, 23)
                self.assertEqual(battle.state.enemy(ENEMY).state.injury.conditions.has(Condition.DRAINED), disease)

    def test_voice_loss_uses_calendar_including_first_round(self):
        base = unmemorised(scenario_for(command_for(SEANCE, count=1, initial_range='close',
            initial_stolen_voices=[prior_voice()])))
        for rise in (None, 1, 2):
            with self.subTest(rise=rise):
                source = replace(base, max_rounds=2, battlefield=replace(base.battlefield,
                    environment_boundaries=() if rise is None else (boundary(EnvironmentMoment.MANNSLIEB_RISE, rise),)))
                self.assertEqual(roundtrip(source), source)
                battle = run_pc_melee_scenario(source, Constant(1))
                opening, = checks(battle, PcInitialVoiceLoss)
                self.assertEqual(has_spoken_voice(opening.state, 'pc'), rise == 1)
                self.assertEqual(allowed_spoken_words(opening.state, 'pc', 'Speak', None), 'Speak' if rise == 1 else None)
                self.assertEqual(has_spoken_voice(battle.state, 'pc'), rise is not None)
                self.assertFalse(completed_casting_proofs(battle.state.history))
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(opening.state, pc_melee_proof_event(opening.proof))
        self.assert_same(base, factory=lambda _: Constant(1))

    def test_dynamic_caster_requires_lore_and_replay_retains_both_facts(self):
        document = generated_ward_document()
        document.pop('ongoing_spells')
        caster = 'generated-npc:2'
        document['search_space']['allowed_magic_sources'][1]['magic'].update(lores=['necromancy'], memorised_spells=[])
        document['scene'].update(age_facts=[age(50)], initial_ageing=[prior_age(caster=caster)],
            initial_stolen_voices=[prior_voice(caster)])
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1, denominator=1)
        document['search'].update(max_candidates=1, exploration_trials=1, finalist_trials=1, top_k=1, max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        request = command.request
        self.assertEqual(request._initial_spell_fixed_prefix(), 2)
        rng = Random(23)
        for _ in range(3):
            npc = request.sample_npc(rng, index=1)
            self.assertIn('necromancy', npc.wizard.lores)
            npc = request.space.mutate(npc, rng, required_lores=request._required_magic_lores(1))
            self.assertIn('necromancy', npc.wizard.lores)
        for update in (dict(actor_id='missing'), dict(caster_id='missing'), dict(dice=[True]), dict(dice=[]), dict(dice=[11])):
            bad = deepcopy(document)
            bad['scene']['initial_ageing'][0].update(update)
            with self.subTest(update=update), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['search_space']['allowed_magic_sources'].pop()
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['scene']['initial_stolen_voices'].append(dict(prior_voice(caster), id='duplicate'))
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command, result))['explored'][0]['replay']
        simulation = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(simulation.scenario.battlefield.initial_ageing, request.battlefield.initial_ageing)
        self.assertEqual(simulation.scenario.battlefield.initial_stolen_voices, request.battlefield.initial_stolen_voices)
        self.assertEqual(run_pc_melee_simulation(simulation),
            run_pc_melee_simulation_parallel(simulation, workers=2, batch_size=1))

    def test_silence_blocks_spoken_summoning_but_allows_mental_throw_voice(self):
        from tests.integration.test_final_necromancy_spells import steed, effect_steps
        from tests.integration.test_voice_and_apparition_spells import VOICE, VOICE_FACT
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_seance_models import PcInitialStolenVoice
        from towr.domain.pc_spectral_steed_models import STEED
        source = scenario_for(command_for(STEED, count=1, allies=1, initial_range='close',
            spectral_steeds=[steed()], initial_stolen_voices=[prior_voice()]))
        battle = run_pc_melee_scenario(replace(source, max_rounds=2, battlefield=replace(source.battlefield,
            environment_boundaries=(boundary(EnvironmentMoment.MANNSLIEB_RISE, 2),))), Constant(1))
        cast, = effect_steps(battle, PcMagicTaskKind.SPECTRAL_STEED)
        self.assertEqual(cast.source.round_state.round_number, 2)
        source = scenario_for(command_for(VOICE, count=1, initial_range='close', throw_voices=[VOICE_FACT]))
        caster, = source.party
        caster = replace(caster, wizard=replace(caster.wizard, lores=('illusion', 'necromancy')))
        source = replace(source, party=(caster,), battlefield=replace(source.battlefield,
            initial_stolen_voices=(PcInitialStolenVoice(**prior_voice()),)))
        battle = run_pc_melee_scenario(source, Constant(1))
        delivery, = effect_steps(battle, PcMagicTaskKind.THROW_VOICE)
        self.assertFalse(has_spoken_voice(delivery.source, 'pc'))
        self.assertEqual(delivery.proof.result.heard_by, (ENEMY,))

    def test_initial_ageing_on_player_and_npc_champion(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_curse_of_years_models import PcInitialAgeingFact
        from towr.domain.pc_seance_models import PcInitialStolenVoice
        base = unmemorised(scenario_for(command_for(CURSE, count=1, initial_range='close',
            age_facts=[dict(age(21), actor_id='pc'), age(21)])))
        npc = mage(champion=True)
        npc = replace(npc, wizard=replace(npc.wizard, lores=('necromancy',), memorised_spells=()))
        proof_pc = PcInitialAgeingFact('age:pc', ENEMY, 'pc', (2,), 'gm:age')
        proof_npc = PcInitialAgeingFact('age:npc', 'pc', ENEMY, (3,), 'gm:age')
        voice = PcInitialStolenVoice('voice:npc', ENEMY, 'gm:voice')
        source = replace(base, enemies=(npc.participant(ENEMY),), battlefield=replace(base.battlefield,
            initial_ageing=(proof_pc, proof_npc), initial_stolen_voices=(voice,)))
        result = run_pc_melee_scenario(source, Constant(1))
        _, second = checks(result, PcInitialAgeing)
        for actor in ('pc', ENEMY):
            self.assertTrue(pc_actor_injury(second.state, actor).conditions.has(Condition.DRAINED))
            self.assertTrue(ageing_history(result.state, actor)[-1].permanent)
        self.assertEqual(second.state.participant('pc').fate, second.source.participant('pc').fate)
        self.assertFalse(has_spoken_voice(result.state, ENEMY))
        self.assert_same(source, factory=lambda _: Constant(1))

    def test_initial_ageing_requires_unambiguous_body_and_living_target(self):
        from tests.integration.test_initial_bilocation import declaration, seed
        from tests.integration.test_initial_battle_spells import with_spells
        from towr.domain.pc_curse_of_years_models import PcInitialAgeingFact
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.faith_undead_prayer_models import UndeadMind
        from towr.domain.undead_creature_models import UndeadCreature
        source = unmemorised(scenario_for(command_for(PcSpellId.BILOCATION, count=1,
            initial_range='close', bilocations=[declaration()], age_facts=[dict(age(40), actor_id='pc')])))
        caster, = source.party
        caster = replace(caster, wizard=replace(caster.wizard, lores=('illusion', 'necromancy')))
        source = with_spells(replace(source, party=(caster,)), seed('pc'))
        fact = PcInitialAgeingFact('age:prior', 'pc', 'pc', (2,), 'gm:age')
        with self.assertRaisesRegex(ValueError, 'physical body source'):
            replace(source, battlefield=replace(source.battlefield, initial_ageing=(fact,)))
        with self.assertRaisesRegex(ValueError, 'living target'):
            replace(source.battlefield, initial_ageing=(fact,),
                undead_creatures=(UndeadCreature('pc', 'gm:undead', UndeadMind.MINDLESS),))

    def test_temporary_age_expiry_preserves_morr_mortality_journal(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_pc_morr_combat import patient_scene, finish_turn
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.domain.pc_curse_of_years_models import PcAgeFact, PcInitialAgeingFact, MorrAgeingExpiry, expected_initial_ageing
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer, execute_pc_morr_prayer
        from towr.engine.pc_melee_runner import _run_pc_melee_loop
        source = patient_scene(enemy_count=1)
        priest, patient = source.party
        patient = replace(patient, pc=replace(patient.pc, strength=10, weapon_skill=8, melee=9))
        enemy = replace(mage(), toughness=1, agility=1,
            wizard=replace(mage().wizard, lores=('necromancy',), memorised_spells=()))
        context = source.battlefield.faith_context
        context = replace(context, terminal_wounds=(*context.terminal_wounds,
            *(replace(row, id=row.id + ':pc') for row in terminal_facts('pc'))))
        source = replace(source, party=(priest, patient), enemies=(enemy.participant('minion1'),),
            battlefield=replace(source.battlefield, faith_context=context,
                age_facts=(PcAgeFact('patient', 20, 80, 'gm:age'),),
                initial_ageing=(PcInitialAgeingFact('prior:age', 'minion1', 'patient', (2,), 'gm:prior'),)))
        state = prepare_pc_melee_state(source)
        state = complete_pc_melee_step(state, expected_initial_ageing(state)).state
        state = complete_pc_melee_step(state, execute_pc_morr_prayer(build_pc_morr_prayer(state, 'pc', 'patient'))).state
        state = finish_turn(state)
        final = _run_pc_melee_loop(state, Constant(1),
            lambda before, proof: complete_pc_melee_step(before, proof).state,
            lambda after, *_: after)
        ledger, = final.morr_protections
        self.assertEqual(ledger.state, final.participant('patient').injury)
        self.assertFalse(ledger.state.conditions.has(Condition.DRAINED))
        self.assertEqual(sum(type(row) is MorrAgeingExpiry for row in ledger.entries), 1)
