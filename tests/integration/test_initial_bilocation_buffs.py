"""Physical recipients of previously cast buffs in both current JSON1 families."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_initial_bilocation import declaration, seed
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.support.magic_weapon_battles import native_document
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError
from towr.domain.pc_bilocation_models import InitialSpellBody, PcInitialSpellBody
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.talent_catalog import TalentId


def caster_source():
    source = unmemorised(scenario_for(command_for(PcSpellId.BILOCATION,count=1,
        initial_range='close',bilocations=[declaration()])))
    member, = source.party
    return replace(source,party=(replace(member,wizard=replace(member.wizard,
        lores=('illusion','battle_magic','elementalism','necromancy'))),))


def generated_document():
    raw = generated_ward_document()
    actor = 'generated-npc:2'
    raw['max_rounds'] = 1
    raw['targets']['started_rounds'] = dict(numerator=1,denominator=1)
    raw['scene'].update(range='close',bilocations=[declaration(actor,zone=1)])
    raw['search_space']['allowed_magic_sources'][1]['magic'].update(
        lores=['illusion','battle_magic'],memorised_spells=[])
    raw['search_space']['allowed_talents'] = ['magic_resistance']
    raw['ongoing_spells'][0].update(recipient_bodies=[dict(actor_id=actor,body='second')])
    raw['ongoing_spells'].append(dict(instance_id='start:copy',spell='bilocation',caster_id=actor,
        potency=1,recipient_ids=[actor],gm_confirmation_id='gm:prior-copy',accessible_actor_ids=[]))
    return raw


class InitialBilocationBuffContractTests(TestCase):
    def test_generated_ward_search_and_replay_keep_physical_recipient(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from tests.integration.test_pc_morr_combat import Constant
        from tests.integration.test_pc_bilocation_combat import steps
        from towr.domain.pc_bilocation_combat import PcBilocationChannelStart, PcBilocationChannelEnd
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
        from towr.domain.armour_models import armour_is_worn

        raw = generated_document()
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['execution'] = dict(mode='sequential')
        # Keep the ward through the actual second-body turn.
        raw['ongoing_spells'][0]['accessible_actor_ids'] = []
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(PcInitialSpellSeed.from_initial(replay.scenario.ongoing_spells[0]),command.request.ongoing_spells[0])
        actor = 'generated-npc:2'
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        start, = steps(battle,PcBilocationChannelStart)
        end, = steps(battle,PcBilocationChannelEnd)
        self.assertTrue(ongoing_armour_sources(start.state,actor))
        self.assertFalse(ongoing_armour_sources(end.state,actor))
        worn = armour_is_worn(replay.scenario.enemy(actor).definition.generated_components.armour)
        self.assertEqual(start.state.enemy(actor).state.current_resilience.total,
            end.state.enemy(actor).state.current_resilience.total + (1 if worn else 2))
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

    def test_native_roundtrip_keeps_one_historical_recipient_and_exact_body(self):
        source = caster_source()
        for spell in (PcSpellId.HAMMERHAND,PcSpellId.GLITTERING_ROBE,PcSpellId.FIERY_AEGIS,
                PcSpellId.OAKEN_SHIELD,PcSpellId.FLEETFOOT,PcSpellId.RALLY,PcSpellId.FACE_OF_DEATH):
            for body in InitialSpellBody:
                with self.subTest(spell=spell,body=body):
                    fields = {}
                    if spell in (PcSpellId.HAMMERHAND,PcSpellId.GLITTERING_ROBE,
                            PcSpellId.FLEETFOOT,PcSpellId.RALLY):
                        fields['remaining_turns'] = 1
                    if spell in (PcSpellId.FLEETFOOT,PcSpellId.RALLY):
                        fields['cast_zone_id'] = 'arena:zone:0'
                    # Set duration at construction for spells requiring it.
                    buff = PcInitialSpellSeed('start:buff',spell.value,'pc',1,('pc',),'gm:buff',(),
                        recipient_bodies=(PcInitialSpellBody('pc',body),),**fields)
                    actual = with_spells(source,seed('pc'),buff)
                    restored = parse_pc_melee_simulation_request(json.dumps(native_document(actual))).request.scenario
                    self.assertEqual(restored,actual)
                    self.assertEqual(PcInitialSpellSeed.from_initial(restored.ongoing_spells[1]),buff)
                    self.assertEqual(tuple(effect.target_id for effect in
                        restored.ongoing_spells[1].instance.execution.follow_ups),('pc',))

    def test_confirmed_ward_uses_the_second_body_before_and_after_focus(self):
        from towr.domain.pc_bilocation_combat import (
            bilocation_body_targets, bilocation_body_view, expected_bilocation_appearance,
        )
        from towr.domain.pc_fire_spell_models import fire_ward_potency
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.engine.pc_melee_runner import complete_pc_melee_step

        source = caster_source()
        buff = replace(prior_spell(PcSpellId.FIERY_AEGIS,('pc',),potency=3),
            recipient_bodies=(PcInitialSpellBody('pc',InitialSpellBody.SECOND),))
        source = with_spells(source,seed('pc'),buff)
        state = initial_pc_melee_state(source)
        self.assertEqual(fire_ward_potency(state,'pc'),0)
        appearance = expected_bilocation_appearance(state)
        state = complete_pc_melee_step(state,appearance).state
        targets = bilocation_body_targets(state,'pc')
        parked = next(target for placement,target in targets.items() if placement != 'pc')
        self.assertEqual(fire_ward_potency(state,'pc'),0)
        second = bilocation_body_view(state,parked)
        self.assertEqual(fire_ward_potency(second,'pc'),3)
        self.assertEqual(fire_ward_potency(bilocation_body_view(second,targets['pc']),'pc'),0)

    def test_initial_vanhel_still_requires_a_confirmed_skeleton_or_zombie(self):
        from tests.integration.test_necromancy_formal_spells import undead

        source = caster_source()
        buff = replace(prior_spell(PcSpellId.VANHELS_DANSE_MACABRE,('pc',),potency=1),
            recipient_bodies=(PcInitialSpellBody('pc',InitialSpellBody.SECOND),))
        with self.assertRaisesRegex(ValueError,'Skeleton or Zombie'):
            with_spells(source,seed('pc'),buff)
        # Construct this fact through the actual wire owner to validate the enums.
        actual = unmemorised(scenario_for(command_for(PcSpellId.BILOCATION,count=1,
            initial_range='close',bilocations=[declaration()],
            undead_creatures=[undead('pc',form='skeleton',speed='slow')])))
        member, = actual.party
        actual = replace(actual,party=(replace(member,wizard=replace(member.wizard,
            lores=('illusion','necromancy'))),))
        actual = with_spells(actual,seed('pc'),buff)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(actual))).request.scenario
        self.assertEqual(restored,actual)

    def test_failed_fixed_bilocation_does_not_invent_body_recipients(self):
        raw = generated_ward_document()
        raw['max_rounds'] = 1
        raw['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        raw['scene'].update(range='close',bilocations=[declaration()])
        mage = raw['party'][0]
        mage['magic']['lores'].append('illusion')
        mage['talents'].append(dict(id='magic_resistance',acquisitions=[
            dict(phase='advancement',funding='xp',choice=None,devotion_confirmed=None)]))
        raw['ongoing_spells'][0].update(caster_id='pc',recipient_ids=['pc'])
        raw['ongoing_spells'].append(dict(instance_id='start:copy',spell='bilocation',caster_id='pc',
            potency=1,recipient_ids=['pc'],gm_confirmation_id='gm:prior-copy',accessible_actor_ids=[]))
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        rng = Random(23)
        source = request.scenario(tuple(request.sample_npc(rng,index=index)
            for index in range(request.minimum_npcs)),'fixed:resistant')
        self.assertFalse(source.ongoing_spells[1].instance.execution.follow_ups)
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario,source)
        raw['ongoing_spells'][0]['recipient_bodies'] = [dict(actor_id='pc',body='both')]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_native_rejects_missing_foreign_duplicate_or_inactive_body(self):
        source = caster_source()
        spell = replace(prior_spell(PcSpellId.OAKEN_SHIELD,('pc',)),
            recipient_bodies=(PcInitialSpellBody('pc',InitialSpellBody.SECOND),))
        actual = with_spells(source,seed('pc'),spell)
        raw = native_document(actual)
        for edit in ('missing','foreign','duplicate','enum','inactive','unrelated spell'):
            with self.subTest(edit=edit):
                bad = deepcopy(raw)
                spells = bad['scenario']['ongoing_spells']
                if edit == 'missing':
                    del spells[1]['recipient_bodies']
                elif edit == 'foreign':
                    spells[1]['recipient_bodies'][0]['actor_id'] = 'generated-npc:1'
                elif edit == 'duplicate':
                    spells[1]['recipient_bodies'].append(dict(actor_id='pc',body='first'))
                elif edit == 'enum':
                    spells[1]['recipient_bodies'][0]['body'] = 'third'
                elif edit == 'inactive':
                    spells.pop(0)
                else:
                    spells[0]['recipient_bodies'] = [dict(actor_id='pc',body='first')]
                with self.assertRaises(PcMeleeSimulationInputError):
                    parse_pc_melee_simulation_request(json.dumps(bad))

    def test_dynamic_generation_keeps_real_copy_for_confirmed_buff(self):
        raw = generated_document()
        actor = 'generated-npc:2'
        command = parse_dynamic_encounter_request(json.dumps(raw))
        request = command.request
        self.assertEqual(request._initial_spell_fixed_prefix(),2)
        rng = Random(23)
        roster = tuple(request.sample_npc(rng,index=index) for index in range(request.minimum_npcs))
        npc = roster[1]
        self.assertNotIn(TalentId.MAGIC_RESISTANCE,{talent.id for talent in npc.talents})
        self.assertEqual(set(npc.wizard.lores),{'illusion','battle_magic'})
        self.assertEqual(request._forbidden_initial_spell_talents(1),frozenset((TalentId.MAGIC_RESISTANCE,)))
        candidate = request.space.mutate(npc,rng,required_lores=request._required_magic_lores(1),
            forbidden_talents=request._forbidden_initial_spell_talents(1))
        self.assertNotIn(TalentId.MAGIC_RESISTANCE,{talent.id for talent in candidate.talents})
        source = request.scenario((roster[0],candidate),'generated:buff')
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        self.assertEqual(restored.ongoing_spells[0].recipient_bodies,
            (PcInitialSpellBody(actor,InitialSpellBody.SECOND),))
        self.assertTrue(restored.ongoing_spells[1].instance.execution.follow_ups)
        from towr.domain.pc_bilocation_combat import (
            bilocation_body_targets, bilocation_body_view, expected_bilocation_appearance,
        )
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
        from towr.engine.pc_melee_runner import complete_pc_melee_step

        first = initial_pc_melee_state(restored)
        original = first.enemy(actor).state.current_resilience
        appearance = expected_bilocation_appearance(first)
        first = complete_pc_melee_step(first,appearance).state
        targets = bilocation_body_targets(first,actor)
        parked = next(target for placement,target in targets.items() if placement != actor)
        self.assertFalse(ongoing_armour_sources(first,actor))
        self.assertEqual(first.enemy(actor).state.current_resilience,original)
        second = bilocation_body_view(first,parked)
        self.assertEqual(ongoing_armour_sources(second,actor),(restored.ongoing_spells[0],))
        self.assertGreater(second.enemy(actor).state.current_resilience.total,original.total)
        for edit in ('missing','foreign','duplicate','inactive'):
            with self.subTest(edit=edit):
                bad = deepcopy(raw)
                buff = bad['ongoing_spells'][0]
                if edit == 'missing':
                    del buff['recipient_bodies']
                elif edit == 'foreign':
                    buff['recipient_bodies'][0]['actor_id'] = 'generated-npc:1'
                elif edit == 'duplicate':
                    buff['recipient_bodies'].append(dict(actor_id=actor,body='first'))
                else:
                    bad['ongoing_spells'].pop()
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(bad))
