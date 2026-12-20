"""The last three Necromancy spells through actual native combat phases."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_corpse_spells import ENEMY, corpse
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_curse_of_years_models import CURSE, ageing_history
from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_seance_models import SEANCE, has_spoken_voice
from towr.domain.pc_spectral_steed_models import STEED, PcSpectralEnd, PcSpectralMountProof, spectral_arrivals
from towr.engine.pc_melee_runner import complete_pc_melee_step, initial_pc_melee_state, run_pc_melee_scenario


def age(threshold):
    return dict(actor_id=ENEMY, age=20, permanent_drained_age=threshold, gm_confirmation_id='gm:age')


def boundary(moment, number):
    return PcEnvironmentBoundary(f'{moment.value}:{number}', 'gm:calendar', number, moment)


def steed(*, rider='ally:1', caster='pc', mount='horse', **facts):
    return dict(id='departed:steed', caster_id=caster, rider_id=rider, zone=0, mount=mount,
        departed_mount_confirmation_id='gm:departure', gm_confirmation_id='gm:steed', **facts)


def effect_steps(battle, kind):
    return tuple(step for step in battle.steps if type(step.proof) is PcMagicEffectProof
        and step.proof.task.kind is kind)


def roundtrip(source):
    return parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario


class FinalNecromancyTests(PcPreparedAssertions, TestCase):
    def test_age_roll_uses_potency_and_accumulates_to_permanent_drained(self):
        source = scenario_for(command_for(CURSE, count=1, initial_range='close', age_facts=[age(24)]))
        source = replace(source, max_rounds=2)
        battle = run_pc_melee_scenario(source, Constant(1))
        first, second = effect_steps(battle, PcMagicTaskKind.CURSE_OF_YEARS)
        self.assertEqual((first.proof.result.age_before, first.proof.result.age_after), (20, 23))
        self.assertFalse(first.proof.result.permanent)
        self.assertEqual((second.proof.result.age_before, second.proof.result.age_after), (23, 26))
        self.assertTrue(second.proof.result.permanent)
        self.assertEqual(second.proof.result.dice, (1, 1, 1))
        self.assertTrue(battle.state.enemy(ENEMY).state.injury.conditions.has(Condition.DRAINED))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,replace(second.proof,
                result=replace(second.proof.result,age_before=20)))
        self.assertEqual(roundtrip(source), source)

    def test_temporary_ageing_expires_at_victory_and_keeps_added_years(self):
        source = scenario_for(command_for(CURSE, count=1, allies=1, initial_range='close', age_facts=[age(80)]))
        caster, fighter = source.party
        fighter = replace(fighter, pc=replace(fighter.pc, strength=10, weapon_skill=8, melee=9), talent_facts=None)
        enemy = source.enemies[0].definition.generated_components
        enemy = replace(enemy, toughness=1, agility=1, defence=2, talents=(), talent_facts=None)
        source = replace(source, party=(caster, fighter), enemies=(enemy.participant(ENEMY),))
        battle = run_pc_melee_scenario(source, Constant(1))
        applied, = effect_steps(battle, PcMagicTaskKind.CURSE_OF_YEARS)
        self.assertTrue(applied.state.enemy(ENEMY).state.injury.conditions.has(Condition.DRAINED))
        self.assertFalse(battle.state.enemy(ENEMY).state.injury.conditions.has(Condition.DRAINED))
        self.assertEqual(ageing_history(battle.state, ENEMY)[-1].age_after, 23)
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_actual_keepsake_and_bounded_dialogue_with_moonrise(self):
        base = scenario_for(command_for(SEANCE, count=1, allies=1, initial_range='close',
            necromancy_corpses=[corpse('body')]))
        item = initial_pc_melee_state(base).party[0].weapon_inventory.items[0].id
        offer = dict(id='seance', caster_id='pc', corpse_id='body', spirit_name='Farmer',
            item_id=item, familiarity_confirmation_id='gm:name', recently_departed_confirmation_id='gm:recent',
            valued_item_confirmation_id='gm:keepsake', gm_confirmation_id='gm:seance',
            questions=[dict(speaker_id='ally:1', question='Where is the key?', answer='In the well.'),
                dict(speaker_id='ally:1',question='What lies beyond?',answer=None,about_morr_realm=True),
                dict(speaker_id='ally:1',question='Who saw you?',answer='A guard.')],
            theft_at_question=2)
        source = scenario_for(command_for(SEANCE, count=1, allies=1, initial_range='close',
            necromancy_corpses=[corpse('body')], seances=[offer]))
        source = replace(source,max_rounds=2,battlefield=replace(source.battlefield,environment_boundaries=(
            boundary(EnvironmentMoment.MANNSLIEB_RISE, 2),)))
        self.assertEqual(roundtrip(source), source)
        battle = run_pc_melee_scenario(source, Constant(1))
        step, = effect_steps(battle, PcMagicTaskKind.SEANCE)
        self.assertEqual(tuple(question.answer for question in step.proof.result.questions), ('In the well.', None))
        self.assertTrue(has_spoken_voice(step.source,'pc'))
        self.assertFalse(has_spoken_voice(step.state,'pc'))
        self.assertTrue(has_spoken_voice(battle.state,'pc'))
        invalid = replace(source, battlefield=replace(source.battlefield,
            seances=(replace(source.battlefield.seances[0],item_id='foreign-item'),)))
        self.assertFalse(effect_steps(run_pc_melee_scenario(invalid,Constant(1)),PcMagicTaskKind.SEANCE))

    def test_hostile_wizard_uses_same_ageing_and_mount_banks(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_mount_models import pc_is_mounted
        from towr.domain.turn_models import CombatSide

        for spell in (CURSE,STEED):
            with self.subTest(spell=spell):
                source = scenario_for(command_for(spell,count=1,initial_range='close',
                    age_facts=[dict(age(40),actor_id='pc')] if spell is CURSE else [],
                    spectral_steeds=[steed(rider=ENEMY,caster=ENEMY)] if spell is STEED else []))
                original = mage(champion=True)
                npc = replace(original,reason=3,willpower=10,
                    wizard=replace(original.wizard,lores=('necromancy',),memorised_spells=(spell,)))
                source = replace(source,max_rounds=2,enemies=(npc.participant(ENEMY),),
                    facts=replace(source.facts,no_ambush=False),
                    battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
                battle = run_pc_melee_scenario(source,Constant(1))
                if spell is CURSE:
                    self.assertTrue(pc_actor_injury(battle.state,'pc').conditions.has(Condition.DRAINED))
                else:
                    paid, = (step for step in battle.steps if type(step.proof) is PcSpectralMountProof)
                    self.assertEqual(paid.proof.actor_id,ENEMY)
                    self.assertTrue(pc_is_mounted(paid.state,ENEMY))
                    self.assertEqual(paid.state.enemy(ENEMY).state.current_resilience.total,
                        paid.source.enemy(ENEMY).state.current_resilience.total+1)

    def test_rare_mount_needs_an_actual_possessed_skull_and_uses_its_profile(self):
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_companion_effect_models import companion_profile
        from towr.domain.pc_magic_models import spell_plan
        from towr.domain.pc_mount_models import CombatMount

        base = scenario_for(command_for(STEED,count=1,allies=1,initial_range='close'))
        item = initial_pc_melee_state(base).party[0].weapon_inventory.items[0].id
        source = scenario_for(command_for(STEED,count=1,allies=1,initial_range='close',
            spectral_steeds=[steed(mount='demigryph',rider_kind='human',skull_item_id=item)]))
        absent = replace(source,battlefield=replace(source.battlefield,
            spectral_steeds=(replace(source.battlefield.spectral_steeds[0],skull_item_id='other'),)))
        self.assertFalse(spell_plan(tactical_snapshot(absent,'pc'),'pc',3,only_spell=STEED).targets)
        battle = run_pc_melee_scenario(source,Constant(1))
        paid, = (step for step in battle.steps if type(step.proof) is PcSpectralMountProof)
        profile = companion_profile(paid.state,'ally:1:mount')
        self.assertIs(profile.kind,CombatMount.DEMIGRYPH)
        self.assertEqual(profile.definition.wound_limit,3)

    def test_arrives_unmounted_and_an_appointed_ally_pays_recover_at_close(self):
        from towr.domain.pc_mount_models import mount_resilience_bonus, pc_is_mounted
        from towr.domain.turn_models import CombatActionKind

        source = scenario_for(command_for(STEED, count=1, allies=1, initial_range='close', spectral_steeds=[steed()]))
        self.assertEqual(roundtrip(source), source)
        battle = run_pc_melee_scenario(source, Constant(1))
        appear, = effect_steps(battle,PcMagicTaskKind.SPECTRAL_STEED)
        self.assertFalse(pc_is_mounted(appear.state,'ally:1'))
        paid, = (step for step in battle.steps if type(step.proof) is PcSpectralMountProof)
        self.assertEqual(paid.proof.actor_id,'ally:1')
        self.assertIs(paid.proof.result.slot.declaration.kind,CombatActionKind.RECOVER)
        self.assertTrue(pc_is_mounted(paid.state,'ally:1'))
        self.assertEqual(mount_resilience_bonus(paid.state,'ally:1'),1)
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_recast_retires_the_first_body_before_the_new_one_appears(self):
        source = scenario_for(command_for(STEED, count=1, allies=1, initial_range='close', spectral_steeds=[steed(recast_round=2)]))
        battle = run_pc_melee_scenario(replace(source,max_rounds=2), Constant(1))
        first, second = effect_steps(battle,PcMagicTaskKind.SPECTRAL_STEED)
        ended, = (step for step in battle.steps if type(step.proof) is PcSpectralEnd)
        self.assertTrue(ended.proof.disappears)
        self.assertFalse(spectral_arrivals(ended.state))
        self.assertNotEqual(first.proof.result.instance_id,second.proof.result.instance_id)
        self.assertFalse(second.source.mounts)
        self.assertFalse(second.source.companions)

    def test_dispel_retires_the_actual_spectral_body(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        source = scenario_for(command_for(STEED, count=1, initial_range='close',
            spectral_steeds=[steed(rider='pc')],
            runtime_dispel_access=[dict(caster_id='pc', spell='spectral_steed',
                accessible_actor_ids=[ENEMY], gm_confirmation_id='gm:dispel')]))
        original = mage(champion=True)
        npc = replace(original, reason=6, willpower=8, wizard=replace(original.wizard, memorised_spells=()),
            talents=(*original.talents, free_dispeller()))
        source = replace(source, enemies=(npc.participant(ENEMY),))
        battle = run_pc_melee_scenario(source, PrefixDice((1,)*3 + (10,)*6 + (1,)*30))
        dispel, = (step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(spectral_arrivals(dispel.source))
        ended, = (step for step in battle.steps if type(step.proof) is PcSpectralEnd)
        self.assertTrue(ended.proof.disappears)
        self.assertFalse(spectral_arrivals(ended.state))
        self.assertFalse(ended.state.companions)

    def test_visible_moon_permits_flight_and_sunrise_uses_ordinary_falling(self):
        from towr.domain.pc_battlefield_models import PcAirspaceSpec, battlefield_is_midair
        from towr.domain.pc_falling_models import PcFallingProof
        from towr.domain.pc_mount_models import mounted_can_fly
        from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
        from tests.support.magic_weapon_battles import magic_battle

        source = scenario_for(command_for(STEED,count=1,allies=1,initial_range='short',
            spectral_steeds=[steed()]))
        crossbow = magic_battle('crossbow',distance='long').party[0]
        caster, rider = source.party
        rider = replace(rider, pc=replace(crossbow.pc,id='spectral-rider'), initial_weapon_hand=crossbow.initial_weapon_hand,
            combat_equipment=crossbow.combat_equipment)
        field = replace(source.battlefield,airspace=PcAirspaceSpec(),environment_boundaries=(
            boundary(EnvironmentMoment.MORRSLIEB_VISIBLE,1),boundary(EnvironmentMoment.SUNRISE,3)))
        from towr.domain.pc_battlefield_models import PcVisibilityFact
        field = replace(field,visibility=(PcVisibilityFact(ENEMY,'ally:1',False), PcVisibilityFact('pc',ENEMY,False),))
        source = replace(source,party=(caster,rider),max_rounds=3,battlefield=field)
        battle = run_pc_melee_scenario(source,PrefixDice((1,1,1)))
        paid = next(step for step in battle.steps if type(step.proof) is PcSpectralMountProof)
        self.assertTrue(mounted_can_fly(paid.state,'ally:1'))
        self.assertTrue(any(type(step.proof) is PcBattlefieldMoveProof and battlefield_is_midair(step.state.battlefield,'ally:1')
            for step in battle.steps))
        end = next(step for step in battle.steps if type(step.proof) is PcSpectralEnd and step.proof.falling)
        fall = next(step for step in battle.steps if type(step.proof) is PcFallingProof)
        self.assertTrue(end.proof.disappears)
        self.assertEqual(fall.proof.request.source_dismount,end.proof)
        self.assertFalse(battlefield_is_midair(fall.state.battlefield,'ally:1'))
    def test_dynamic_search_replay_preserves_the_actual_summoning_declaration(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(STEED,count=1,allies=1,initial_range='close',spectral_steeds=[steed()])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.spectral_steeds,command.request.battlefield.spectral_steeds)
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
