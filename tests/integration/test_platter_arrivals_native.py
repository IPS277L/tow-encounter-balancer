"""Declared diners resolve to one actually arrived physical participant."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_platter_models import (PLATTER_RULE_ID, PlatterArrivalKind as Kind,
    PlatterArrivalSource, PlatterDiner, PlatterOfPeace, platter_diners, platter_prevents_violence)
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, prepare_pc_melee_state
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def meal(source, original, *arrivals):
    diners = (PlatterDiner(original), *(PlatterDiner(arrival_source=row) for row in arrivals))
    return replace(source,battlefield=replace(source.battlefield,
        platter_of_peace=PlatterOfPeace('meal','gm:meal',diners)))


class PlatterArrivalTests(PcPreparedAssertions, TestCase):
    def test_paid_miracle_binds_only_selected_spec_after_arrival(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_miracle_models import build_pc_miracle
        source = meal(reinforcement_source(),'minion1',PlatterArrivalSource(
            Kind.MIRACLE_REINFORCEMENT,'pc',source_id='gm:reinforcements',reinforcement_id='ally'))
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        before = prepare_pc_melee_state(source)
        self.assertEqual(platter_diners(before),{'minion1'})
        after = PcMeleeStep(before,build_pc_miracle(before,'pc','gm:reinforcements')).state
        beast, ally = after.reinforcements
        self.assertEqual(platter_diners(after),{'minion1',ally.source.actor_id})
        self.assertTrue(platter_prevents_violence(after,ally.source.actor_id,'minion1'))
        self.assertFalse(platter_prevents_violence(after,beast.source.actor_id,'minion1'))
        self.assertFalse(platter_prevents_violence(after,'minion1',beast.source.actor_id))

    def test_second_paid_prayer_summon_does_not_select_first_or_other_owner(self):
        from tests.integration.test_pc_summons import priest_scene, invocation
        from tests.integration.test_pc_morr_combat import finish_turn, commit
        from towr.domain.pc_melee_result_models import pc_melee_round_participants
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.rules.turn_resolution import advance_combat_round
        reference = PlatterArrivalSource(Kind.PRAYER_SUMMON,'pc',2)
        source = meal(priest_scene(),'minion1',reference)
        state = prepare_pc_melee_state(source)
        state = finish_turn(PcMeleeStep(state,invocation(state)).state)
        state = finish_turn(PcMeleeStep(state,invocation(state,'minion1')).state)
        self.assertEqual(platter_diners(state),{'minion1'})
        state = commit(state,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
            state.round_state,pc_melee_round_participants(state))))
        state = PcMeleeStep(state,invocation(state)).state
        first, opponent, second = state.summons
        self.assertEqual(platter_diners(state),{'minion1',second.source.actor_id})
        self.assertFalse(platter_prevents_violence(state,'minion1',first.source.actor_id))
        self.assertTrue(platter_prevents_violence(state,'minion1',second.source.actor_id))
        self.assertNotEqual(reference.actor(state),opponent.source.actor_id)

    def test_daemon_arrival_attack_fails_and_departure_ends_meal_membership(self):
        from tests.integration.test_daemon_rift_native import daemon_scene, BattleDice, DAEMON_ROLL, Course, DAEMON
        from tests.integration.test_spatial_miscast_native import effects
        from towr.domain.pc_daemon_rift_models import PcDaemonDeparture
        reference = PlatterArrivalSource(Kind.DAEMON_RIFT,'pc1')
        source = meal(daemon_scene(),'pc1',reference)
        result = run_pc_melee_scenario(source,BattleDice(DAEMON_ROLL))
        arrival, = effects(result,DAEMON)
        daemon = arrival.proof.result.actor_id
        self.assertNotIn(daemon,platter_diners(arrival.source))
        self.assertIn(daemon,platter_diners(arrival.state))
        attack, = (step for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id == daemon)
        self.assertEqual(attack.proof.request.kernel_request.attack.attacker_test.automatic_failure_rule_id,PLATTER_RULE_ID)
        self.assert_same(source,factory=lambda _:BattleDice(DAEMON_ROLL))
        departing = run_pc_melee_scenario(meal(daemon_scene(Course.FLEE_AND_PLOT),'pc1',reference),BattleDice(DAEMON_ROLL))
        departure, = (step for step in departing.steps if type(step.proof) is PcDaemonDeparture)
        self.assertIn(departure.proof.actor_id,platter_diners(departure.source))
        self.assertNotIn(departure.proof.actor_id,platter_diners(departure.state))

    def test_initial_skeleton_and_dynamic_replay_use_actual_declared_corpse(self):
        from tests.integration.test_instant_formal_spells import command_for,scenario_for
        from tests.integration.test_necromancy_corpse_spells import RAISE,raise_body,ENEMY
        from tests.integration.test_initial_raise_dead import source_for
        from tests.integration.test_initial_necromancy_items import seed
        from tests.integration.test_initial_battle_spells import with_spells
        from towr.domain.pc_raise_dead_models import PcInitialSkeletonAppearance
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter,encode_dynamic_encounter_result
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        reference = PlatterArrivalSource(Kind.RAISED_SKELETON,'pc',source_id='fallen')
        source = with_spells(source_for(raise_body('fallen',close=(ENEMY,))),seed(RAISE,('fallen',),days=2))
        source = meal(source,ENEMY,reference)
        result = run_pc_melee_scenario(source,Constant(1))
        appearance, = (step for step in result.steps if type(step.proof) is PcInitialSkeletonAppearance)
        actor = appearance.proof.arrival.actor_id
        self.assertEqual(platter_diners(appearance.source),{ENEMY})
        self.assertEqual(platter_diners(appearance.state),{ENEMY,actor})
        command=command_for(RAISE,count=1,initial_range='close',necromancy_corpses=[raise_body('fallen')],
            platter_of_peace={'id':'meal','gm_confirmation_id':'gm:meal','diners':[
                {'actor_id':ENEMY},{'arrival_source':{'kind':'raised_skeleton','owner_id':'pc','source_id':'fallen'}}]})
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        request=parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(request.scenario.battlefield.platter_of_peace,command.request.battlefield.platter_of_peace)
        self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
        actual=run_pc_melee_scenario(scenario_for(command),Constant(1))
        from towr.domain.pc_raise_dead_models import raised_skeleton_arrival
        step=next(step for step in actual.steps if raised_skeleton_arrival(step.proof) is not None)
        self.assertIn(raised_skeleton_arrival(step.proof).actor_id,platter_diners(step.state))

    def test_second_spectral_steed_does_not_inherit_first_meal(self):
        from tests.integration.test_instant_formal_spells import command_for,scenario_for
        from tests.integration.test_final_necromancy_spells import STEED,steed,effect_steps,PcMagicTaskKind
        from towr.domain.pc_spectral_steed_models import PcSpectralEnd
        source=scenario_for(command_for(STEED,count=1,allies=1,initial_range='close',
            spectral_steeds=[steed(recast_round=2)]))
        source=meal(replace(source,max_rounds=2),'generated-npc:1',
            PlatterArrivalSource(Kind.SPECTRAL_STEED,'pc',2,source_id='departed:steed'))
        result=run_pc_melee_scenario(source,Constant(1))
        first, second=effect_steps(result,PcMagicTaskKind.SPECTRAL_STEED)
        actor=first.proof.result.companion.snapshot.state.actor_id
        self.assertNotIn(actor,platter_diners(first.state))
        self.assertIn(actor,platter_diners(second.state))
        end, = (step for step in result.steps if type(step.proof) is PcSpectralEnd)
        self.assertNotIn(actor,platter_diners(end.state))

    def test_original_mount_only_dines_while_physically_detached(self):
        from tests.integration.test_back_in_saddle_ground_native import pc_ground_source
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_mount_retention_models import PcMountRetentionProof
        from towr.domain.pc_back_in_saddle_models import PcBackInSaddleRecoverProof
        source=meal(pc_ground_source(),'minion1',PlatterArrivalSource(Kind.MOUNT_COMPANION,'pc1'))
        rng=ScriptedD10([10]*3 + [1]*3 + [1]*3 + [10]*3 + [9] + [10]*3 + [1]*3)
        result=run_pc_melee_scenario(source,rng)
        rng.assert_exhausted()
        retained, = (step for step in result.steps if type(step.proof) is PcMountRetentionProof)
        remounted, = (step for step in result.steps if type(step.proof) is PcBackInSaddleRecoverProof)
        self.assertNotIn('pc1:mount',platter_diners(retained.source))
        self.assertIn('pc1:mount',platter_diners(retained.state))
        self.assertNotIn('pc1:mount',platter_diners(remounted.state))

    def test_source_admission_rejects_malformed_or_foreign_arrival(self):
        from tests.integration.test_daemon_rift_native import daemon_scene
        from towr.adapters.pc_melee_json import PcMeleeInputError
        reference=PlatterArrivalSource(Kind.DAEMON_RIFT,'pc1')
        source=meal(daemon_scene(),'pc1',reference)
        document=native_document(source)
        for fields in ({'owner_id':'missing'},{'kind':'raised_skeleton','source_id':'missing'},
                {'occurrence':0},{'source_id':'foreign'},{'reinforcement_id':'foreign'}):
            with self.subTest(fields=fields):
                raw=json.loads(json.dumps(document))
                raw['scenario']['battlefield']['platter_of_peace']['diners'][1]['arrival_source'].update(fields)
                with self.assertRaises(PcMeleeInputError):
                    parse_pc_melee_simulation_request(json.dumps(raw))
