"""Initial mounts use the real spectral arrival, riding and expiry owners."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_final_necromancy_spells import STEED, boundary, steed
from tests.integration.test_initial_necromancy_items import seed, with_spells, unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import checks
from tests.support.magic_weapon_battles import native_document, magic_battle
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_battlefield_models import PcAirspaceSpec, PcVisibilityFact, battlefield_is_midair
from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_elemental_weather_models import EnvironmentMoment
from towr.domain.pc_falling_models import PcFallingProof
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_mount_models import pc_is_mounted, mount_resilience_bonus, mounted_can_fly
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects
from towr.domain.pc_spectral_steed_models import PcSpectralArrival, PcSpectralEnd, PcSpectralMountProof, spectral_arrivals
from towr.domain.turn_models import CombatSide, CombatTurnStartResult
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

ENEMY = 'generated-npc:1'


def starting(source, *, access=(), caster='pc'):
    return with_spells(source,seed(STEED,('departed:steed',),caster=caster,access=access))


def source_for(**facts):
    return unmemorised(scenario_for(command_for(STEED,count=1,allies=1,initial_range='close',
        spectral_steeds=[steed(**facts)])))


class InitialSpectralSteedTests(PcPreparedAssertions, TestCase):
    def test_detached_steed_is_present_before_turn_and_mounting_is_paid(self):
        source = starting(source_for())
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        appearance, = checks(battle,PcSpectralArrival)
        self.assertFalse(appearance.source.history)
        self.assertFalse(pc_is_mounted(appearance.state,'ally:1'))
        self.assertEqual(appearance.proof.round_number,0)
        self.assertIn(appearance.proof.companion.snapshot.state.actor_id,
            tuple(row.entity_id for row in appearance.state.round_state.participants))
        mount, = checks(battle,PcSpectralMountProof)
        self.assertTrue(pc_is_mounted(mount.state,'ally:1'))
        self.assertEqual(mount_resilience_bonus(mount.state,'ally:1'),1)
        self.assertFalse(completed_casting_proofs(battle.state.history))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.source,replace(appearance.proof,instance_id='forged'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.state,appearance.proof)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_potency_multiple_riders_and_unique_current_invocation(self):
        second = dict(steed(rider='pc',initially_mounted=True),id='second:steed',
            departed_mount_confirmation_id='gm:second-departure')
        source = unmemorised(scenario_for(command_for(STEED,count=1,allies=1,initial_range='close',
            spectral_steeds=[steed(),second])))
        prior = seed(STEED,('departed:steed','second:steed'),potency=2)
        source = with_spells(source,prior)
        battle = run_pc_melee_scenario(source,Constant(1))
        arrivals = checks(battle,PcSpectralArrival)
        self.assertEqual(tuple(row.proof.source.rider_id for row in arrivals),('ally:1','pc'))
        self.assertTrue(pc_is_mounted(arrivals[-1].state,'pc'))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        with self.assertRaises(ValueError):
            replace(prior,potency=1)
        with self.assertRaises(ValueError):
            with_spells(source,seed(STEED,('departed:steed',)),
                replace(seed(STEED,('second:steed',)),instance_id='start:duplicate'))

    def test_detached_remote_mount_takes_its_own_first_round_turn(self):
        source = source_for()
        scene = replace(source.battlefield,spectral_steeds=(
            replace(source.battlefield.spectral_steeds[0],zone=-3),))
        source = starting(replace(source,battlefield=scene))
        battle = run_pc_melee_scenario(source,Constant(1))
        appearance, = checks(battle,PcSpectralArrival)
        body = appearance.proof.companion.snapshot.state.actor_id
        turn, = (row for row in checks(battle,CombatTurnStartResult) if row.proof.turn.actor_id == body)
        self.assertEqual(turn.state.round_state.round_number,1)
        self.assertFalse(checks(battle,PcSpectralMountProof))

    def test_previous_mount_and_sunrise_before_first_round(self):
        source = starting(source_for(initially_mounted=True))
        battle = run_pc_melee_scenario(source,Constant(1))
        appearance, = checks(battle,PcSpectralArrival)
        self.assertTrue(pc_is_mounted(appearance.state,'ally:1'))
        self.assertFalse(checks(battle,PcSpectralMountProof))
        self.assertEqual(mount_resilience_bonus(appearance.state,'ally:1'),1)
        dawn = replace(source,battlefield=replace(source.battlefield,environment_boundaries=(
            boundary(EnvironmentMoment.SUNRISE,1),)))
        state = initial_pc_melee_state(dawn)
        self.assertFalse(active_initial_spell_effects(state,dawn.ongoing_spells[0]))
        battle = run_pc_melee_scenario(dawn,Constant(1))
        self.assertFalse(checks(battle,PcSpectralArrival))
        self.assertFalse(spectral_arrivals(battle.state))

    def test_morrslieb_flight_and_sunrise_use_the_actual_fall(self):
        source = unmemorised(scenario_for(command_for(STEED,count=1,allies=1,initial_range='short',
            spectral_steeds=[steed(initially_mounted=True)])))
        crossbow = magic_battle('crossbow',distance='long').party[0]
        caster,rider = source.party
        rider = replace(rider,pc=replace(crossbow.pc,id='spectral-rider'),initial_weapon_hand=crossbow.initial_weapon_hand,
            combat_equipment=crossbow.combat_equipment)
        field = replace(source.battlefield,airspace=PcAirspaceSpec(),environment_boundaries=(
            boundary(EnvironmentMoment.MORRSLIEB_VISIBLE,1),boundary(EnvironmentMoment.SUNRISE,3)),
            visibility=(PcVisibilityFact(ENEMY,'ally:1',False),PcVisibilityFact('pc',ENEMY,False)))
        source = starting(replace(source,party=(caster,rider),max_rounds=3,battlefield=field))
        battle = run_pc_melee_scenario(source,Constant(1))
        appear, = checks(battle,PcSpectralArrival)
        self.assertTrue(mounted_can_fly(appear.state,'ally:1'))
        self.assertTrue(any(battlefield_is_midair(row.state.battlefield,'ally:1') for row in checks(battle,PcBattlefieldMoveProof)))
        end = next(row for row in checks(battle,PcSpectralEnd) if row.proof.falling)
        fall = next(row for row in checks(battle,PcFallingProof) if row.proof.request.actor_id=='ally:1')
        self.assertEqual(fall.proof.request.source_dismount,end.proof)
        self.assertFalse(battlefield_is_midair(fall.state.battlefield,'ally:1'))
        self.assertFalse(spectral_arrivals(battle.state))

    def test_recasting_replaces_initial_steed(self):
        source = scenario_for(command_for(STEED,count=1,allies=1,initial_range='close',
            spectral_steeds=[steed(recast_round=2,initially_mounted=True)]))
        source = starting(replace(source,max_rounds=2))
        battle = run_pc_melee_scenario(source,Constant(1))
        initial, = checks(battle,PcSpectralArrival)
        expiry, = checks(battle,PcSpectralEnd)
        self.assertEqual(expiry.proof.arrival,initial.proof)
        self.assertFalse(active_initial_spell_effects(expiry.state,source.ongoing_spells[0]))
        new, = spectral_arrivals(battle.state)
        self.assertNotEqual(new.instance_id,initial.proof.instance_id)
        self.assertEqual(new.round_number,2)

    def test_dispel_retires_initial_mounted_steed(self):
        source = source_for(rider='pc',initially_mounted=True)
        caster,*allies = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        witness = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        source = replace(source,party=(caster,*allies),enemies=(witness.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(starting(source,access=(ENEMY,)),Constant(1))
        dispel, = checks(battle,PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        end, = checks(battle,PcSpectralEnd)
        self.assertFalse(pc_is_mounted(end.state,'pc'))
        self.assertFalse(spectral_arrivals(end.state))

    def test_rare_mount_and_confirmed_origin(self):
        from towr.domain.pc_mount_models import CombatMount, RiderKind
        source = source_for(rider='pc',mount='demigryph',rider_kind='human',
            skull_item_id='gm:prior-skull',initially_mounted=True)
        source = starting(source)
        battle = run_pc_melee_scenario(source,Constant(1))
        appear, = checks(battle,PcSpectralArrival)
        self.assertEqual(mount_resilience_bonus(appear.state,'pc'),1)
        self.assertEqual(appear.proof.companion.snapshot.definition.wound_limit,3)
        self.assertFalse(completed_casting_proofs(battle.state.history))
        bad_steed = replace(source.battlefield.spectral_steeds[0],mount=CombatMount.PEGASUS,rider_kind=RiderKind.ELF)
        with self.assertRaises(ValueError):
            replace(source,battlefield=replace(source.battlefield,spectral_steeds=(bad_steed,)))

    def test_starting_portal_sides_and_attached_body(self):
        from towr.domain.faith_undead_prayer_models import PortalSide
        from towr.domain.pc_portal_prayer_models import pc_portal_sides, pc_portal_physical_subjects
        from towr.domain.pc_spectral_steed_models import expected_initial_spectral_arrival
        zone = 'arena:zone:0'
        context = dict(gm_confirmation_id='gm:portal',consciousness=[],terminal_wounds=[],
            portal_scene=dict(gm_confirmation_id='gm:portal',
                boundaries=[dict(shape=dict(boundary_id='line',gm_confirmation_id='gm:line',kind='line',
                    zone_ids=[zone]),accessible_actor_ids=['pc'],routes=[])],
                initial_sides=[dict(id='gm:side',gm_confirmation_id='gm:side',boundary_id='line',
                    actor_id='pc',zone_id=zone,side='first')]))
        for mounted in (False,True):
            facts = {} if mounted else dict(portal_sides=[dict(boundary_id='line',side='second')])
            source = unmemorised(scenario_for(command_for(STEED,count=1,initial_range='close',
                spectral_steeds=[steed(rider='pc',initially_mounted=mounted,**facts)],faith_context=context)))
            source = starting(source)
            initial = initial_pc_melee_state(source)
            state = complete_pc_melee_step(initial,expected_initial_spectral_arrival(initial)).state
            sides = {row.actor_id:row.side for row in pc_portal_sides(state)}
            self.assertEqual(sides['pc:mount'],PortalSide.FIRST if mounted else PortalSide.SECOND)
            if mounted:
                subjects = pc_portal_physical_subjects(state,'pc')
                self.assertEqual(tuple(actor for actor,_ in subjects),('pc','pc:mount'))
            else:
                bad = replace(source.battlefield.spectral_steeds[0],portal_sides=())
                with self.assertRaises(ValueError):
                    replace(source,battlefield=replace(source.battlefield,spectral_steeds=(bad,)))

    def test_generated_rider_keeps_mount_and_lore_constraints_and_replays(self):
        document = generated_ward_document()
        actor = 'generated-npc:2'
        document['search_space']['allowed_magic_sources'][1]['magic'].update(lores=['necromancy'],memorised_spells=[])
        document['search_space']['mount'] = [None,'horse']
        document['scene'].update(range='close',spectral_steeds=[steed(caster=actor,rider=actor,initially_mounted=True)])
        document['ongoing_spells'] = [dict(instance_id='start:steed',spell=STEED.value,caster_id=actor,
            potency=2,recipient_ids=[],gm_confirmation_id='gm:prior',accessible_actor_ids=[],
            target_item_ids=['departed:steed'])]
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        request = command.request
        rng = Random(42)
        for _ in range(3):
            candidate = request.sample_npc(rng,index=1)
            self.assertIsNone(candidate.mount)
            self.assertIn('necromancy',candidate.wizard.lores)
            changed = request.space.mutate(candidate,rng,required_lores=request._required_magic_lores(1),
                required_spectral_steed=request._required_spectral_steed(1))
            self.assertIsNone(changed.mount)
        bad = deepcopy(document)
        bad['search_space']['mount'] = ['horse']
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        for change in ({'target_item_ids':['missing']},{'remaining_turns':1},{'recipient_ids':['pc']}):
            bad = deepcopy(document)
            bad['ongoing_spells'][0].update(change)
            with self.subTest(change=change),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        appear, = checks(battle,PcSpectralArrival)
        self.assertTrue(pc_is_mounted(appear.state,actor))
        self.assertFalse(hasattr(appear.state.enemy(actor).state,'fate'))
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
