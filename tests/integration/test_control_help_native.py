"""Paid Help stays with the declared test of the actual control manoeuvre."""
import json
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_steer_clear_native import chariot_request
from tests.support.magic_weapon_fixtures import native
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.talent_sources import paid_talent_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_chariot_models import PcChariotControlProof
from towr.domain.pc_control_help_models import selected_control_help
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_steer_clear_models import PcSteerClearProof
from towr.domain.pc_terrain_models import PcTerrainTraversalProof
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def assisted_control(control='chariot'):
    raw = chariot_request()
    driver = raw['party'][0]
    helper = deepcopy(driver)
    helper.update(actor_id='helper', talents=[])
    helper['characteristics']['reason'] = 3
    helper['skills']['recall'] = 5
    raw['party'].append(helper)
    raw['player_side_activation_order'] = ['helper', 'pc', 'passenger']
    raw['scene']['control_help'] = [dict(helper_id='helper', recipient_id='pc', round_number=1,
        skill='recall', control=control, gm_confirmation_id='gm:guide-the-route')]
    if control != 'chariot':
        driver['mount'] = 'horse'
        driver['characteristics']['agility'] = 3
        driver['skills']['athletics'] = 5
        driver['equipment']['weapons'] = [dict(id='actual:sword',weapon='sword',location='left_hand')]
        raw['scene'].pop('chariot_crossings')
        raw['scene'].update(range='medium')
    return raw


def compile_control(raw):
    command = parse_dynamic_encounter_request(json.dumps(raw))
    count = command.request.minimum_npcs
    rng = Random(1)
    source = command.request.scenario(tuple(command.request.sample_npc(rng) for _ in range(count)),
        'assisted-control')
    return parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario


class ControlHelpTests(PcPreparedAssertions, TestCase):
    def assert_paid_help(self, step, test, skill):
        helper, = (proof for event in step.source.history if type(proof := pc_melee_proof_event(event))
            is PcHelpProof and proof.request.actor_id == 'helper')
        self.assertEqual(helper.request.beneficiary_test_id, test.id)
        self.assertEqual(helper.request.beneficiary_skill, skill)
        self.assertTrue(helper.execution.slot.executed)
        self.assertEqual(sum(row.amount for row in test.dice_modifiers
            if row.rule_id == HELP_BONUS_RULE_ID), 3)

    def test_driver_moves_real_passenger_only_if_the_assisted_test_succeeds(self):
        from tests.unit.test_ingestion_models import exposure
        for succeeds in (False, True):
            with self.subTest(succeeds=succeeds):
                source = compile_control(assisted_control())
                fact = exposure(target='passenger', anchor_actor_id='pc',
                    failure_conditions=(Condition.STAGGERED,))
                source = replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
                roll = (1, 10, 10) if succeeds else (10,)*3
                rng = ScriptedD10((1,)*4 + (1,)*3 + (10,)*(source.party[1].pc.toughness + 4) + roll)
                step = first_step(source,PcChariotControlProof,rng=rng)
                rng.assert_exhausted()
                self.assert_paid_help(step,step.proof.test,Skill.DEXTERITY)
                self.assertEqual(step.proof.result.succeeded,succeeds)
                self.assertTrue(step.state.round_state.active_turn.action_slots[0].closed)
                spatial = step.state.battlefield.spatial
                self.assertEqual(spatial.placement_for('pc').zone_id,spatial.placement_for('passenger').zone_id)
                self.assertEqual(spatial.placement_for('pc').zone_id,'arena:zone:1' if succeeds else 'arena:zone:0')
                self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
                if succeeds:
                    cleared = first_step(source,PcSteerClearProof,before=step.state,rng=ScriptedD10(()))
                    self.assertEqual(cleared.proof.passenger_id,'passenger')
                    self.assertFalse(cleared.state.participant('passenger').injury.conditions.has(Condition.STAGGERED))

    def test_mounted_terrain_charge_spends_help_on_control_and_clears_the_rider(self):
        from tests.unit.test_ingestion_models import exposure
        source = compile_control(assisted_control('terrain'))
        fact = exposure(target='pc',anchor_actor_id='pc',failure_conditions=(Condition.STAGGERED,))
        source = replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        rng = ScriptedD10((1,)*3 + (10,)*(source.party[0].pc.toughness + 3) + (1,10,10))
        step = first_step(source,PcTerrainTraversalProof,rng=rng,matches=lambda event:event.request.actor_id=='pc')
        rng.assert_exhausted()
        self.assert_paid_help(step,step.proof.request.athletics_test,Skill.ATHLETICS)
        self.assertTrue(step.proof.result.athletics_test_result.succeeded)
        cleared = first_step(source,PcSteerClearProof,before=step.state,rng=ScriptedD10(()))
        self.assertEqual(cleared.proof.passenger_id,'pc')
        self.assertFalse(cleared.state.participant('pc').injury.conditions.has(Condition.STAGGERED))

    def test_absent_test_and_late_helper_leave_the_announcement_unused(self):
        raw = assisted_control('charge')
        raw['scene']['zone_features'] = []
        self.assertIsNone(selected_control_help(tactical_snapshot(compile_control(raw),actor='helper')))
        raw = assisted_control()
        raw['player_side_activation_order'] = ['pc', 'helper', 'passenger']
        source = compile_control(raw)
        step = first_step(source,PcChariotControlProof,rng=ScriptedD10((1,)*4))
        self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID for row in step.proof.test.dice_modifiers))

    def test_long_charge_and_extra_run_bind_to_the_exact_mounted_route(self):
        from tests.integration.test_pc_battlefield_manoeuvre_native import Misses
        from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof, PcBattlefieldRunProof
        from towr.domain.pc_battlefield_models import with_actor_placement
        from towr.domain.pc_help_models import build_declared_help_action
        from towr.domain.pc_melee_result_models import pc_melee_action_declaration
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.turn_models import (
            ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest, CombatTurnState,
        )
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.rules.turn_resolution import reserve_combat_action_slot

        for control in ('charge','run'):
            with self.subTest(control=control):
                raw = assisted_control(control)
                raw['scene'].update(range='long' if control=='charge' else 'extreme',zone_features=[])
                if control=='run':
                    raw['scene']['two_handed_max_range'] = 'short'
                    rider = raw['party'][0]
                    rider['characteristics']['ballistic_skill'] = 3
                    rider['skills'].update(shooting=5,awareness=4)
                    rider['equipment']['weapons'] = [dict(id='bow',weapon='warbow',location='both_hands')]
                    rider['ranged'] = dict(ammunition_supply_confirmed=True,
                        has_blackpowder_lore=None,has_blackpowder_kit=None)
                source = compile_control(raw)
                state = tactical_snapshot(source,actor='helper')
                field = replace(state.battlefield,spatial=replace(state.battlefield.spatial,
                    free_move_used_entity_ids=('pc',)))
                view = MorrPhysicalView(state,{'battlefield':field})
                helper_slot = reserve_combat_action_slot(CombatActionSlotRequest('help',view.round_state,'helper',
                    CombatActionDeclaration(CombatActionKind.HELP),ActionSlotGrant.STANDARD))
                view = MorrPhysicalView(view,{'round_state':helper_slot.state})
                selection = selected_control_help(view)
                self.assertIsNotNone(selection)
                help_request = build_declared_help_action(view,selection)
                rolls = ScriptedD10((1,1,1))
                help_proof = resolve_reserved_pc_step(view,rolls,_Decisions())
                rolls.assert_exhausted()
                self.assertEqual(help_request.beneficiary_test_id,help_proof.request.beneficiary_test_id)
                clock = replace(view.round_state,completed_turn_entity_ids=('helper',),
                    active_turn=CombatTurnState('pc',view.round_state.active_turn.side))
                rider_view = MorrPhysicalView(view,{'round_state':clock,'history':(help_proof,)})
                declaration = pc_melee_action_declaration(rider_view)
                self.assertEqual(declaration.manoeuvre.value,control)
                slot = reserve_combat_action_slot(CombatActionSlotRequest('control',clock,'pc',
                    declaration,ActionSlotGrant.STANDARD)).state
                rider_view = MorrPhysicalView(rider_view,{'round_state':slot})
                rolls = ScriptedD10((10,10,10,1,10,10))
                proof = resolve_reserved_pc_step(rider_view,rolls,_Decisions())
                rolls.assert_exhausted()
                if control=='charge':
                    self.assertIs(type(proof),PcBattlefieldChargeProof)
                    test = proof.request.athletics_test
                    self.assertTrue(proof.result.attack_allowed)
                else:
                    self.assertIs(type(proof),PcBattlefieldRunProof)
                    test = proof.extension_request.athletics_test
                    self.assertTrue(proof.extension_result.athletics_test_result.succeeded)
                self.assertEqual(test.id,selection[1])
                self.assertTrue(any(row.rule_id == HELP_BONUS_RULE_ID for row in test.dice_modifiers))
                # Translate both ends of the route without changing eligibility.
                moved = with_actor_placement(field,'pc','arena:zone:-1')
                moved = with_actor_placement(moved,'generated-npc:1','arena:zone:1' if control=='charge' else 'arena:zone:2')
                other = resolve_reserved_pc_step(MorrPhysicalView(rider_view,{'battlefield':moved}),Misses(),_Decisions())
                actual = other.request.athletics_test if control=='charge' else other.extension_request.athletics_test
                self.assertNotEqual(actual.id,test.id)
                self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID for row in actual.dice_modifiers))

    def test_invalid_announcements_fail_at_admission(self):
        for control, changes in (('chariot', {'recipient_id':'passenger'}),
                ('terrain', {'recipient_id':'passenger'}), ('chariot', {'helper_id':'generated-npc:1'}),
                ('chariot', {'round_number':1000})):
            with self.subTest(control=control,changes=changes), self.assertRaises(DynamicEncounterInputError):
                raw = assisted_control(control)
                raw['scene']['control_help'][0].update(changes)
                compile_control(raw)

    def test_generated_helper_funds_the_opposing_driver_without_pc_fate(self):
        raw = assisted_control()
        raw['party'] = raw['party'][:1]
        raw.pop('player_side_activation_order')
        raw['npc_count'] = dict(minimum=3,maximum=3)
        raw['scene']['ambush'] = 'opposition'
        raw['scene']['chariot_crossings'][0].update(driver_id='generated-npc:2',
            passenger_ids=['generated-npc:3'],from_zone=2)
        raw['scene']['control_help'][0].update(helper_id='generated-npc:1',recipient_id='generated-npc:2')
        raw['search_space'].update(initiative=[4],dexterity=[5],reason=[3],recall=[5])
        source = compile_control(raw)
        from tests.integration.test_pc_mounted_battlefield import Ones
        step = first_step(source,PcChariotControlProof,rng=Ones())
        helper, = (proof for event in step.source.history if type(proof := pc_melee_proof_event(event))
            is PcHelpProof and proof.request.actor_id=='generated-npc:1')
        self.assertEqual(step.proof.actor_id,'generated-npc:2')
        self.assertIsNone(step.proof.glorious)
        self.assertIsNone(step.proof.decline)
        self.assertEqual(helper.request.beneficiary_test_id,step.proof.test.id)
        self.assertEqual(step.proof.result.trace.rolled_dice,7)
        self.assertEqual(step.state.battlefield.spatial.placement_for('generated-npc:3').zone_id,'arena:zone:1')

    def test_player_helps_a_fixed_allied_driver(self):
        from tests.integration.test_pc_mounted_battlefield import Ones
        from tests.unit.test_talent_actor_source import npc
        from towr.adapters._pc_melee_scenario_json import generated_components_document

        raw = assisted_control()
        raw['party'] = raw['party'][1:]
        driver = replace(npc(), initiative=4, dexterity=5)
        raw['npc_allies'] = [{'actor_id':'driver','npc':generated_components_document(driver)}]
        raw['player_side_activation_order'] = ['helper','driver','passenger']
        raw['scene']['chariot_crossings'][0]['driver_id'] = 'driver'
        raw['scene']['control_help'][0]['recipient_id'] = 'driver'
        source = compile_control(raw)
        step = first_step(source,PcChariotControlProof,rng=Ones())
        self.assert_paid_help(step,step.proof.test,Skill.DEXTERITY)
        self.assertIsNone(step.proof.glorious)
        self.assertEqual(step.state.battlefield.spatial.placement_for('passenger').zone_id,'arena:zone:1')

    def test_free_terrain_roll_and_drained_driver_do_not_receive_help_dice(self):
        from tests.integration.test_pc_mounted_battlefield import Ones
        from tests.unit.test_ingestion_models import exposure
        raw = assisted_control('terrain')
        raw['scene']['range'] = 'extreme'
        source = compile_control(raw)
        step = first_step(source,PcTerrainTraversalProof,rng=Ones(),matches=lambda event:event.request.actor_id=='pc')
        self.assertFalse(step.source.round_state.active_turn.action_slots)
        self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID
            for row in step.proof.request.athletics_test.dice_modifiers))

        source = compile_control(assisted_control())
        fact = exposure(target='pc',anchor_actor_id='pc',failure_conditions=(Condition.DRAINED,))
        source = replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        rolls = ScriptedD10((1,)*7+(10,)*7)
        step = first_step(source,PcChariotControlProof,rng=rolls)
        rolls.assert_exhausted()
        helper, = (proof for event in step.source.history if type(proof := pc_melee_proof_event(event))
            is PcHelpProof and proof.request.actor_id=='helper')
        self.assertEqual(helper.execution.bonus.bonus_dice,3)
        self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID for row in step.proof.test.dice_modifiers))

    def test_prepared_and_spawned_control_agree_and_export_the_scene(self):
        raw = assisted_control('terrain')
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        battle = execute_dynamic_encounter(command)
        result = json.loads(encode_dynamic_encounter_result(command,battle))
        replay = result['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['control_help'],raw['scene']['control_help'])
        source = parse_pc_melee_simulation_request(json.dumps(replay)).request.scenario
        trial = PcMeleeSimulationRequest(source,42,2)
        ordinary = run_pc_melee_simulation(trial)
        self.assertEqual(ordinary,run_pc_melee_simulation_parallel(trial,workers=2,batch_size=1))
        self.assert_same(source)
