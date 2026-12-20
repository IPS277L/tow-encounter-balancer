"""Confirmed pre-battle zone spells retain their original targets and clock."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
from towr.domain.pc_formal_buff_models import active_formal_effects
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcTurnEndProof, initial_pc_melee_state, pc_melee_proof_event
from towr.domain.talent_catalog import TalentId
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def zonal_seed(spell, recipients, *, caster='pc', potency=3, turns=2, access=()):
    return PcInitialSpellSeed(f'initial:{spell.value}', spell.value, caster, potency, recipients,
        'gm:previous-release', access, remaining_turns=turns, cast_zone_id='before:courtyard')


def with_zone_spells(source, *spells):
    return replace(source, ongoing_spells=tuple(spell.bind(source) for spell in spells))


class InitialZonalSpellTests(PcPreparedAssertions, TestCase):
    def test_fleetfoot_applies_to_named_allies_and_expires_per_recipient(self):
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof

        source = scenario_for(command_for(PcSpellId.FLEETFOOT,count=1,allies=2,initial_range='long'))
        caster, resistant, other = source.party
        caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=()))
        resistant = replace(resistant,talents=(paid_talent(TalentId.MAGIC_RESISTANCE),))
        source = replace(source,party=(caster,resistant,other),max_rounds=2)
        spell = zonal_seed(PcSpellId.FLEETFOOT,('pc','ally:1'))
        source = with_zone_spells(source,spell)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        initial = initial_pc_melee_state(restored)
        self.assertIs(pc_battlefield_actor_speed(initial,'pc'),MovementSpeed.FAST)
        self.assertIs(pc_battlefield_actor_speed(initial,'ally:1'),MovementSpeed.FAST)
        self.assertIs(pc_battlefield_actor_speed(initial,'ally:2'),MovementSpeed.NORMAL)
        self.assertEqual(active_formal_effects(initial,PcSpellId.FLEETFOOT,'ally:1')[0].potency,2)
        self.assertEqual(source.ongoing_spells[0].instance.preflight.selected_target_id,spell.cast_zone_id)
        result = run_pc_melee_scenario(restored,PrefixDice(()))
        move = next(proof for step in result.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcBattlefieldMoveProof
            and proof.actor_id == 'pc')
        self.assertIs(move.speed,MovementSpeed.FAST)
        first_end = next(step for step in result.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcTurnEndProof
            and proof.result.completed_turn.actor_id == 'pc')
        self.assertIs(pc_battlefield_actor_speed(first_end.state,'ally:1'),MovementSpeed.NORMAL)
        self.assertIs(pc_battlefield_actor_speed(first_end.state,'pc'),MovementSpeed.FAST)
        self.assertFalse(active_formal_effects(result.state,PcSpellId.FLEETFOOT,'pc'))
        self.assert_same(restored, factory=lambda _: PrefixDice(()))

    def test_rally_allows_paid_willpower_without_repeating_the_cast_time_roll(self):
        from towr.domain.pc_broken_battlefield_models import pc_broken_has_enemy_in_zone
        from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.test_models import Skill

        source = scenario_for(command_for(PcSpellId.RALLY,count=1,allies=1,initial_range='close',
            toxin_exposures=[dict(id='fear',gm_confirmation_id='gm:fear',round_number=1,
                phase='before_turn',anchor_actor_id='pc',target_id='ally:1',kind='alcohol',
                avoidance_skill='endurance',rating=6,failure_causes_wound=False,failure_conditions=['broken'])]))
        caster, ally = source.party
        source = replace(source,party=(replace(caster,wizard=replace(caster.wizard,memorised_spells=())),ally))
        source = with_zone_spells(source,zonal_seed(PcSpellId.RALLY,('ally:1',)))
        result = run_pc_melee_scenario(source,PrefixDice(()))
        recover = next(step for step in result.steps if type(proof := pc_melee_proof_event(step.proof))
            is PcConditionRecoverProof and proof.request.actor_id == 'ally:1')
        request = pc_melee_proof_event(recover.proof).request
        self.assertTrue(pc_broken_has_enemy_in_zone(recover.source,'ally:1'))
        self.assertIs(request.choice.test_skill,Skill.WILLPOWER)
        self.assertEqual(request.rally,source.ongoing_spells[0].instance.execution.follow_ups[0])
        self.assertFalse(completed_casting_proofs(result.state.history))
        self.assertFalse(any(type(row) is PcMagicEffectProof and row.task.kind is PcMagicTaskKind.RALLY
            for row in result.state.history))

    def test_generated_rally_with_the_caster_outside_its_recipient_list(self):
        from towr.adapters.dynamic_encounter_json import (
            encode_dynamic_encounter_result, execute_dynamic_encounter, validate_dynamic_encounter_document,
        )
        from towr.domain.pc_condition_recover_models import PcConditionRecoverProof

        document = generated_ward_document()
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,
            top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        document['ongoing_spells'][0].update(spell='rally',cast_zone_id='before:road',remaining_turns=1,
            recipient_ids=['generated-npc:1'])
        document['scene']['toxin_exposures'] = [dict(id='fear',gm_confirmation_id='gm:fear',round_number=1,
            phase='before_turn',anchor_actor_id='pc',target_id='generated-npc:1',kind='alcohol',
            avoidance_skill='endurance',rating=6,failure_causes_wound=False,failure_conditions=['broken'])]
        command = parse_dynamic_encounter_request(json.dumps(document))
        request = command.request
        self.assertEqual(request._initial_spell_fixed_prefix(),2)
        rng = Random(31)
        composition = tuple(request.sample_npc(rng,index=index) for index in range(2))
        self.assertIsNotNone(composition[0].reason)
        self.assertIsNotNone(composition[0].willpower)
        self.assertIn('battle_magic',composition[1].wizard.lores)
        scenario = request.scenario(composition,'initial-rally')
        initial = initial_pc_melee_state(scenario)
        self.assertTrue(active_formal_effects(initial,PcSpellId.RALLY,'generated-npc:1'))
        self.assertFalse(active_formal_effects(initial,PcSpellId.RALLY,'generated-npc:2'))
        battle = run_pc_melee_scenario(scenario,PrefixDice((10,)*60))
        recovered, = (proof for step in battle.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcConditionRecoverProof
            and proof.request.actor_id == 'generated-npc:1')
        self.assertEqual(recovered.request.rally,scenario.ongoing_spells[0].instance.execution.follow_ups[0])
        result = execute_dynamic_encounter(command)
        document['execution'] = dict(mode='process',workers=2)
        process = parse_dynamic_encounter_request(json.dumps(document))
        parallel = execute_dynamic_encounter(process)
        self.assertEqual(parallel,result)
        report = json.loads(encode_dynamic_encounter_result(process,parallel))
        validate_dynamic_encounter_document(report,'result')
        for candidate in (*report['explored'], *report['validations']):
            replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            row, = replay.request.scenario.ongoing_spells
            self.assertEqual(PcInitialSpellSeed.from_initial(row),request.ongoing_spells[0])

    def test_dispel_removes_the_chosen_zonal_source_from_all_its_recipients(self):
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        document = generated_ward_document()
        document['ongoing_spells'][0].update(spell='fleetfoot',cast_zone_id='before:road',remaining_turns=2,
            potency=2)
        document['search_space']['allowed_magic_sources'][1]['magic']['memorised_spells'] = []
        request = parse_dynamic_encounter_request(json.dumps(document)).request
        member, = request.party
        member = replace(member,talents=(free_dispeller(),),wizard=None,
            pc=replace(member.pc,reason=5,willpower=9),
            talent_facts=replace(member.talent_facts,reason=5))
        request = replace(request,party=(member,),max_rounds=1,target_rounds=1)
        rng = Random(31)
        first, caster = (request.sample_npc(rng,index=index) for index in range(2))
        caster = replace(caster,willpower=min(request.space.willpower))
        source = request.scenario((first,caster),'initial-zonal-dispel')
        result = run_pc_melee_scenario(source,PrefixDice((1,)*5+(10,)*60))
        commit, = (step for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcOngoingDispelCommitProof)
        proof = pc_melee_proof_event(commit.proof)
        self.assertTrue(proof.result.ended)
        self.assertEqual(proof.result.source.instance,source.ongoing_spells[0].instance)
        for actor in ('generated-npc:1','generated-npc:2'):
            self.assertTrue(active_formal_effects(commit.source,PcSpellId.FLEETFOOT,actor))
            self.assertFalse(active_formal_effects(commit.state,PcSpellId.FLEETFOOT,actor))

    def test_zone_is_required_only_for_zonal_spells_and_recipient_quota_is_enforced(self):
        spell = zonal_seed(PcSpellId.FLEETFOOT,('pc',))
        for changes in (dict(cast_zone_id=None),dict(cast_zone_id=' '),dict(recipient_ids=()),
                dict(recipient_ids=('pc','ally'),potency=1,remaining_turns=1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(spell,**changes)
        with self.assertRaises(ValueError):
            replace(spell,spell='hammerhand')
        base = generated_ward_document()
        base['ongoing_spells'][0].update(spell='rally',remaining_turns=1,recipient_ids=['generated-npc:1'])
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(base))
        base['ongoing_spells'][0].update(cast_zone_id='before:road',recipient_ids=['pc'])
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(base))
