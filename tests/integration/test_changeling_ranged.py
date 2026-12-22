"""Physical ranged actions across a real change of NPC profile (GM VII186)."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_changeling_native import active_disguise_document, active_disguise_sample
from tests.integration.test_throwing_weapon_execution import Threes
from tests.support.magic_weapon_battles import native_document, run_native
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
from towr.domain.pc_changeling_models import ChangelingTransformationProof
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event, validate_pc_melee_state_source
from towr.domain.pc_npc_aim_models import PcNpcAimProof, current_npc_aim
from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy
from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionSlotResult
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee


def ranged_document():
    raw = active_disguise_document()
    raw['search_space'].update(weapon_skill=[5], ballistic_skill=[5], initiative=[5],
        dexterity=[5], shooting=[6], melee=[4], brawn=[3], throwing=[5], awareness=[6])
    return raw


def ranged_scenario(raw, seed):
    request, npc = active_disguise_sample(raw, seed)
    return request.scenario((npc,), 'ranged-change')


class ChangelingRangedTests(TestCase):
    def test_aimed_reaction_spends_the_charge_before_the_profile_changes(self):
        raw = ranged_document()
        raw['search_space'].update(weapon=['pistol'], allowed_talents=['stand_and_shoot', 'lightning_reflexes'])
        raw['scene']['range'] = 'medium'
        raw['max_rounds'] = 3
        generated = ranged_scenario(raw, 0)
        source = parse_pc_melee_simulation_request(json.dumps(native_document(generated))).request.scenario
        self.assertEqual(source, generated)
        actor = source.enemy_activation_order[0]
        events = []
        def observe(before, proof, after):
            event = pc_melee_proof_event(proof)
            if type(event) in (PcNpcAimProof, PcImmediateStrikeProof, ChangelingTransformationProof,
                    PcBriarrootWeaponPickupProof):
                events.append((event, after))

        result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Threes(), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            (aim, aimed), (shot, spent), (change, transformed), (back, restored), (pickup, held) = events
            self.assertIs(type(shot.request.decision), StandAndShootGrant)
            self.assertEqual(shot.request.decision.aim, aim.result)
            self.assertEqual(shot.request.target_id, 'pc')
            self.assertEqual(current_npc_aim(aimed, actor), aim.result)
            self.assertTrue(aimed.enemy(actor).state.weapon_inventory.active.reload.loaded)
            self.assertEqual(shot.request.source_round, spent.round_state)
            self.assertIsNone(shot.glorious)
            self.assertEqual(shot.fate_decline.actor_id, shot.request.target_id)
            weapon = shot.weapon_intent.attack_use.primary_item_id
            self.assertEqual(change.weapon_drops[0].weapon_id, weapon)
            self.assertIsNone(back.aspect)
            self.assertEqual(pickup.pickup.weapon_id, weapon)
            for frame in (spent, transformed, restored, held):
                self.assertIsNone(current_npc_aim(frame, actor))
                self.assertFalse(frame.enemy(actor).state.weapon_inventory.item(weapon).reload.loaded)
            self.assertIsNone(pc_npc_ranged_policy(transformed, actor))
            self.assertIsNotNone(pc_npc_ranged_policy(restored, actor))
        finally:
            result.close()

    def assert_second_slot(self, result, actor):
        reservation, = (s for s in result.steps if type(s.proof) is CombatActionSlotResult
            and (s.proof.slot.quick_throw or s.proof.slot.rapid_reload))
        self.assertEqual(reservation.proof.slot.index, 2)
        changes = [s for s in result.steps if type(s.proof) is ChangelingTransformationProof]
        self.assertEqual([s.proof.actor_id for s in changes], [actor, actor])
        for step in changes:
            with self.assertRaisesRegex(ValueError, 'Changeling'):
                replace(step.state, history=(*step.state.history, reservation.proof))
        validate_pc_melee_state_source(result.state)
        return reservation.proof.slot

    def test_quick_throw_drops_only_the_backup_then_recovers_the_same_spear(self):
        raw = ranged_document()
        raw['search_space'].update(weapon=['throwing_spear', 'sword'], weapon_count=[2],
            allowed_talents=['quick_throw'])
        raw['scene'].update(range='medium', ambush='opposition')
        source = ranged_scenario(raw, 2)
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, Threes())
        slot = self.assert_second_slot(result, actor)
        first, second, natural, last = (s.proof for s in result.steps if type(s.proof) is PcAttackProof
            and s.proof.request.actor_id == actor)
        self.assertEqual(slot.quick_throw.throw_execution, first.execution)
        self.assertIsNotNone(first.request.charge_movement)
        self.assertIs(first.weapon_intent.attack_skill, Skill.THROWING)
        self.assertIsNone(second.request.charge_movement)
        self.assertIs(second.weapon_intent.attack_skill, Skill.MELEE)
        self.assertEqual(second.execution.slot.quick_throw, slot.quick_throw)
        spear = first.throwing_inventory.item.weapon_id
        sword = second.weapon_intent.attack_use.primary_item_id
        change, back = (s.proof for s in result.steps if type(s.proof) is ChangelingTransformationProof)
        self.assertEqual([row.weapon_id for row in change.weapon_drops], [sword])
        self.assertIsNone(natural.weapon_intent.attack_use)
        self.assertIs(back.after.state.weapon_inventory.item(spear).location, WeaponItemLocation.DROPPED)
        pickup, = (s.proof.pickup for s in result.steps if type(s.proof) is PcBriarrootWeaponPickupProof)
        self.assertEqual(pickup.weapon_id, spear)
        self.assertEqual(last.throwing_inventory.item.weapon_id, spear)
        self.assertIsNone(last.execution.slot.quick_throw)

    def test_rapid_reload_spent_pistol_stays_unloaded_until_real_next_reload(self):
        raw = ranged_document()
        raw['search_space'].update(weapon=['pistol'], initial_loaded=[False], allowed_talents=['rapid_reload'])
        source = ranged_scenario(raw, 0)
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, Threes())
        slot = self.assert_second_slot(result, actor)
        first, last = (s.proof.result for s in result.steps if type(s.proof) is PcNpcRangedReloadProof)
        shot, = (s.proof for s in result.steps if type(s.proof) is PcAttackProof and s.proof.npc_ranged_shot)
        self.assertEqual(slot.rapid_reload.source_reload, first)
        self.assertEqual(shot.execution.slot.rapid_reload, slot.rapid_reload)
        self.assertTrue(first.state.loaded)
        spent = shot.npc_ranged_shot.execution.weapon_state
        self.assertFalse(spent.loaded)
        weapon = first.state.weapon_instance_id
        self.assertEqual(spent.weapon_instance_id, weapon)
        for step in result.steps:
            if type(step.proof) in (ChangelingTransformationProof, PcBriarrootWeaponPickupProof):
                self.assertEqual(step.state.enemy(actor).state.weapon_inventory.item(weapon).reload, spent)
        self.assertEqual(last.previous_state, spent)
        self.assertTrue(last.state.loaded)
        self.assertIsNone(last.slot.rapid_reload)

    def test_generation_and_mutation_keep_actual_ranged_thresholds(self):
        from towr.domain.talent_actor_models import generated_talent_owner_facts

        for weapon, talents in (('throwing_spear', ['quick_throw']),
                ('pistol', ['rapid_reload', 'stand_and_shoot'])):
            raw = ranged_document()
            raw['search_space'].update(weapon=[weapon], allowed_talents=talents,
                initiative=[3, 4], weapon_skill=[3, 4], ballistic_skill=[3, 4])
            request, _ = active_disguise_sample(raw, 0)
            space = request._mounted_scene_space(request.space, 0)
            seen = set()
            for seed in range(22):
                initial = request.sample_npc(Random(seed), index=0)
                for npc in (initial, space.mutate(initial, Random(seed))):
                    facts = generated_talent_owner_facts(npc)
                    chosen = {row.id.value for row in npc.talents}
                    if 'quick_throw' in chosen:
                        self.assertGreaterEqual(facts.weapon_skill, 4)
                    if chosen & {'rapid_reload', 'quick_throw'}:
                        self.assertGreaterEqual(facts.ballistic_skill, 4)
                    if 'stand_and_shoot' in chosen:
                        self.assertGreaterEqual(facts.initiative, 4)
                        self.assertIsNotNone(npc.awareness)
                    seen.update(chosen)
            self.assertEqual(seen, set(talents))

    def test_saved_ally_reloads_in_dynamic_replay_and_process_workers(self):
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.adapters.dynamic_encounter_json import (
            parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
        )
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel

        raw = ranged_document()
        space = raw['search_space']
        space.update(weapon=['pistol'], initial_loaded=[False], allowed_talents=['rapid_reload'])
        _, npc = active_disguise_sample(raw, 0)
        saved = generated_components_document(npc)
        raw['npc_allies'] = [dict(actor_id='ally', npc=parse_character_file(json.dumps(saved), 'npc'))]
        raw['scene']['changelings'][0].update(actor_id='ally')
        space.update(allowed_talents=[], weapon=['sword'], initial_loaded=[True], defence=[2],
            strength=[2], weapon_skill=[1], athletics=[2], agility=[1])
        raw['max_rounds'] = 3
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.generated_components, npc)
        events = []
        def observe(before, proof, after):
            event = pc_melee_proof_event(proof)
            if type(event) is ChangelingTransformationProof or (
                    type(event) is PcAttackProof and event.npc_ranged_shot is not None):
                events.append(event)

        result = run_prepared_pc_melee(prepare_pc_melee_scenario(replay.scenario), Threes(), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            shot, change, back = events
            self.assertEqual(shot.execution.slot.rapid_reload.actor_id, 'ally')
            self.assertEqual(change.after.definition.talents, ())
            self.assertEqual(back.after.definition.talents, npc.talents)
            self.assertFalse(back.after.state.weapon_inventory.items[0].reload.loaded)
        finally:
            result.close()
        self.assertEqual(run_pc_melee_simulation(replay),
            run_pc_melee_simulation_parallel(replay, workers=2, batch_size=1))

    def test_partial_reload_survives_both_changes_and_cannot_be_erased_in_the_journal(self):
        from tests.integration.test_casting_window_native import PrefixDice

        raw = ranged_document()
        raw['search_space'].update(weapon=['pistol'], initial_loaded=[False], allowed_talents=['rapid_reload'])
        raw['scene']['ambush'] = 'opposition'
        source = ranged_scenario(raw, 0)
        result = run_native(self, source, PrefixDice([3, 10, 10, 10, 10] + [3] * 150))
        first, last = (s.proof.result for s in result.steps if type(s.proof) is PcNpcRangedReloadProof)
        self.assertEqual(first.state.exacting.accumulated_successes, 1)
        self.assertFalse(first.state.loaded)
        self.assertEqual(last.previous_state, first.state)
        self.assertTrue(last.state.loaded)
        self.assertFalse(any(type(s.proof) is PcAttackProof and s.proof.npc_ranged_shot
            for s in result.steps))
        change, back = (s for s in result.steps if type(s.proof) is ChangelingTransformationProof)
        for step in (change, back):
            self.assertEqual(step.proof.after.state.weapon_inventory.items[0].reload, first.state)

        def erase_progress(snapshot):
            inventory = snapshot.state.weapon_inventory
            unit, = inventory.items
            erased = replace(inventory, items=(replace(unit, reload=first.previous_state),))
            return replace(snapshot, state=replace(snapshot.state, weapon_inventory=erased))

        forged = replace(back.proof, before=erase_progress(back.proof.before), after=erase_progress(back.proof.after))
        with self.assertRaisesRegex(ValueError, 'preceding weapon resources'):
            replace(back.state, history=(*back.state.history[:-1], forged))
