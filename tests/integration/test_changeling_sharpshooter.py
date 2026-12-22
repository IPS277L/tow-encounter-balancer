"""GM VII114/186. One physical rifle and one grant for the active humanoid."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_changeling_native import active_disguise_sample
from tests.integration.test_changeling_ranged import ranged_scenario
from tests.integration.test_sharpshooter_native import MissThenReload, request
from tests.integration.test_throwing_weapon_execution import Threes
from tests.support.magic_weapon_battles import run_native
from towr.domain.aim_models import AimFollowUpOutcome
from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
from towr.domain.pc_changeling_models import (
    ChangelingBlockedProof, ChangelingBlockReason, ChangelingTransformationProof,
)
from towr.domain.pc_melee_result_models import (
    PcAttackProof, PcProfileWoundProof, pc_melee_proof_event, validate_pc_melee_state_source,
)
from towr.domain.pc_npc_aim_models import PcNpcAimConsumptionProof, PcNpcAimProof, current_npc_aim
from towr.domain.pc_npc_psychology_models import actor_npc_support
from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
from towr.domain.pc_rapid_reload_models import rapid_reload_source
from towr.domain.pc_scene_feature_models import difficult_terrain_crossed
from towr.domain.talent_action_grant_models import SHARPSHOOTER_RAPID_RELOAD_RULE_ID
from towr.domain.turn_models import CombatActionSlotResult
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee


def sharpshooter_disguise():
    raw = request()
    raw['scene']['changelings'] = [dict(actor_id='generated-npc:1', gm_confirmation_id='gm:spirit',
        humanoid_identity_id='sharpshooter', murder_aspect_round=2, disguise_round=3)]
    raw['max_rounds'] = 4
    raw['search_space'].update(injury_policy=['brute'], wound_limit=[2],
        allowed_brute_wound_sources=[dict(gm_confirmation_id='gm:w1', cancel_aim=True)])
    return raw


class ChangelingSharpshooterTests(TestCase):
    def test_rifle_spent_recovered_and_reloaded_by_the_same_disguise_in_woodland(self):
        raw = sharpshooter_disguise()
        raw['scene']['wilderness_zones'] = [dict(index=1, gm_confirmation_id='gm:woods',
            wilderness=True, woodland=True, vegetation=True, woodland_difficult_terrain=True)]
        source = ranged_scenario(raw, 0)
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, MissThenReload())
        change, back = (s for s in result.steps if type(s.proof) is ChangelingTransformationProof)
        pickup, = (s for s in result.steps if type(s.proof) is PcBriarrootWeaponPickupProof)
        first, last = (s.proof.result for s in result.steps if type(s.proof) is PcNpcRangedReloadProof)
        shots = [s.proof for s in result.steps if type(s.proof) is PcAttackProof and s.proof.npc_ranged_shot]
        rifle = first.state.weapon_instance_id
        self.assertEqual(pickup.proof.pickup.weapon_id, rifle)
        self.assertEqual(len(shots), 2)
        original = source.enemies[0].definition.support
        self.assertTrue(original.snipers_nest)
        self.assertEqual(rapid_reload_source(change.source, actor), original)
        self.assertIsNone(rapid_reload_source(change.state, actor))
        self.assertEqual(rapid_reload_source(back.state, actor), original)
        spirit = actor_npc_support(change.state, actor)
        self.assertTrue(spirit.child_of_the_forest)
        self.assertFalse(spirit.snipers_nest)
        zone = change.source.battlefield.spatial.placement_for(actor).zone_id
        for frame in (change.source, change.state, pickup.state):
            self.assertEqual(difficult_terrain_crossed(frame, actor, frame.battlefield, (), moved=True), ())
        self.assertEqual(difficult_terrain_crossed(change.source, 'pc', change.source.battlefield,
            (zone,), moved=True), (zone,))
        for shot, reload in zip(shots, (first, last), strict=True):
            grant = shot.execution.slot.rapid_reload
            self.assertEqual(grant.owned_talent, original)
            self.assertEqual(grant.rule_id, SHARPSHOOTER_RAPID_RELOAD_RULE_ID)
            self.assertEqual(grant.source_reload, reload)
            self.assertEqual(grant.weapon_instance_id, rifle)
            self.assertEqual(reload.state.required_successes, 3)
        spent = shots[0].npc_ranged_shot.execution.weapon_state
        self.assertFalse(spent.loaded)
        for step in (change, back):
            item = step.state.enemy(actor).state.weapon_inventory.item(rifle)
            self.assertIs(item.location, WeaponItemLocation.DROPPED)
            self.assertEqual(item.reload, spent)
        self.assertEqual(last.previous_state, spent)
        validate_pc_melee_state_source(result.state)

        state = back.state
        index, reservation = next((i, event) for i, event in enumerate(state.history)
            if type(event) is CombatActionSlotResult and event.slot.rapid_reload is not None)
        grant = replace(reservation.slot.rapid_reload, owned_talent=replace(original, gm_confirmation_id='gm:other'))
        slot = replace(reservation.slot, rapid_reload=grant)
        turn = reservation.state.active_turn
        altered = replace(turn, action_slots=(turn.action_slots[0], slot))
        forged = replace(reservation, slot=slot, state=replace(reservation.state, active_turn=altered))
        with self.assertRaisesRegex(ValueError, 'Changeling Rapid Reload'):
            replace(state, history=(*state.history[:index], forged, *state.history[index + 1:]))
        with self.assertRaisesRegex(ValueError, 'Changeling'):
            replace(state, history=(*state.history, reservation))

    def test_extreme_aim_is_lost_on_the_next_action_in_murder_aspect(self):
        raw = sharpshooter_disguise()
        raw['scene'].update(range='extreme', two_handed_max_range='extreme', ambush='opposition')
        raw['max_rounds'] = 3
        source = ranged_scenario(raw, 0)
        actor = source.enemy_activation_order[0]
        events = []

        def observe(before, proof, after):
            event = pc_melee_proof_event(proof)
            if type(event) in (ChangelingTransformationProof, PcNpcAimConsumptionProof, PcNpcAimProof):
                events.append((event, current_npc_aim(after, actor)))

        result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Threes(), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            (aim, ready), (change, held), (spent, lost), (back, restored) = events
            self.assertEqual(aim.result.slot.rapid_reload.rule_id, SHARPSHOOTER_RAPID_RELOAD_RULE_ID)
            self.assertEqual(ready, aim.result)
            self.assertEqual(held, ready)
            self.assertEqual(change.actor_id, actor)
            self.assertEqual(spent.follow_up.source_request.aim, ready)
            self.assertIs(spent.follow_up.outcome, AimFollowUpOutcome.LOST)
            self.assertIsNone(lost)
            self.assertEqual(back.actor_id, actor)
            self.assertIsNone(restored)
        finally:
            result.close()

    def test_extreme_aim_lost_to_first_wound_before_blocked_change(self):
        raw = sharpshooter_disguise()
        raw['scene'].update(range='extreme', two_handed_max_range='extreme', ambush='opposition')
        raw['search_space'].update(toughness=[1], agility=[1], athletics=[2])
        raw['party'][0]['characteristics']['ballistic_skill'] = 5
        raw['max_rounds'] = 3
        source = ranged_scenario(raw, 0)
        actor = source.enemy_activation_order[0]
        result = run_native(self, source, Threes())
        aim, = (s.proof.result for s in result.steps if type(s.proof) is PcNpcAimProof)
        self.assertEqual(aim.slot.rapid_reload.rule_id, SHARPSHOOTER_RAPID_RELOAD_RULE_ID)
        first = next(s for s in result.steps if type(s.proof) is PcProfileWoundProof)
        self.assertEqual(current_npc_aim(first.source, actor), aim)
        self.assertIsNone(current_npc_aim(first.state, actor))
        blocked, = (s for s in result.steps if type(s.proof) is ChangelingBlockedProof)
        self.assertIs(blocked.proof.reason, ChangelingBlockReason.PROFILE_WOUNDS)
        self.assertIsNone(current_npc_aim(blocked.state, actor))
        self.assertFalse(any(type(s.proof) is ChangelingTransformationProof for s in result.steps))

    def test_only_compatible_rifles_and_complete_sources_survive_generation_and_mutation(self):
        from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
        from towr.domain.generated_npc_models import GeneratedWeapon

        raw = sharpshooter_disguise()
        space = raw['search_space']
        compatible, = space['allowed_support_sources']
        mixed = dict(compatible, gm_confirmation_id='gm:other', whistleblower=True)
        space['allowed_support_sources'].append(mixed)
        request, npc = active_disguise_sample(raw, 0)
        filtered = request._mounted_scene_space(request.space, 0)
        self.assertEqual(filtered.allowed_support_sources, (npc.support,))
        self.assertTrue(npc.brute_wounds.cancel_aim)
        for seed in range(6):
            mutated = filtered.mutate(npc, Random(seed))
            self.assertTrue(filtered.contains(mutated))
            self.assertEqual(mutated.support, npc.support)
            request.scenario((mutated,), 'mutated')
        with self.assertRaisesRegex(ValueError, 'Changeling'):
            request.scenario((replace(npc, support=request.space.allowed_support_sources[1]),), 'mixed')
        space['allowed_support_sources'] = [mixed]
        with self.assertRaisesRegex(DynamicEncounterInputError, 'Changeling.*Sharpshooter'):
            active_disguise_sample(raw, 0)
        space['weapon'].append('sword')
        request, fallback = active_disguise_sample(raw, 0)
        self.assertEqual(request._mounted_scene_space(request.space, 0).weapon, (GeneratedWeapon.SWORD,))
        self.assertIsNone(fallback.support)
        self.assertIsNone(fallback.ranged)

    def test_talent_and_innate_reload_share_one_grant_per_success(self):
        raw = sharpshooter_disguise()
        raw['search_space']['allowed_talents'] = ['rapid_reload']
        source = ranged_scenario(raw, 3)
        profile = source.enemies[0].definition
        talent, = profile.talents
        self.assertTrue(profile.support.rapid_reload)
        slots = []
        def observe(before, proof, after):
            event = pc_melee_proof_event(proof)
            if type(event) is CombatActionSlotResult and event.slot.rapid_reload is not None:
                slots.append(event.slot)

        result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), MissThenReload(), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            self.assertEqual([(slot.index, slot.rapid_reload.round_number) for slot in slots], [(2, 1), (2, 4)])
            self.assertEqual([slot.rapid_reload.owned_talent for slot in slots], [talent, talent])
        finally:
            result.close()

    def test_saved_ally_keeps_rifle_and_ability_in_dynamic_replay_and_workers(self):
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.adapters.dynamic_encounter_json import (
            parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
        )
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel

        raw = sharpshooter_disguise()
        _, npc = active_disguise_sample(raw, 0)
        saved = parse_character_file(json.dumps(generated_components_document(npc)), 'npc')
        raw['npc_allies'] = [dict(actor_id='ally', npc=saved)]
        raw['scene']['changelings'][0].update(actor_id='ally')
        raw['search_space'].update(weapon=['sword'], initial_loaded=[True], defence=[2], strength=[2],
            weapon_skill=[1], athletics=[2], agility=[1], allowed_support_sources=[], allowed_brute_wound_sources=[])
        raw['max_rounds'] = 3
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.generated_components, npc)
        events = []
        def observe(before, proof, after):
            event = pc_melee_proof_event(proof)
            if type(event) in (ChangelingTransformationProof, PcBriarrootWeaponPickupProof) or (
                    type(event) is PcAttackProof and event.npc_ranged_shot is not None):
                events.append(event)

        result = run_prepared_pc_melee(prepare_pc_melee_scenario(replay.scenario),
            MissThenReload(), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            shot, change, back, pickup = events
            self.assertEqual(shot.request.actor_id, 'ally')
            self.assertEqual(shot.execution.slot.rapid_reload.owned_talent, npc.support)
            self.assertFalse(change.after.definition.support.rapid_reload)
            self.assertEqual(back.after.definition.support, npc.support)
            self.assertFalse(hasattr(back.after.state, 'fate'))
            self.assertEqual(pickup.pickup.weapon_id, shot.execution.slot.rapid_reload.weapon_instance_id)
        finally:
            result.close()
        trials = replace(replay, trials=2)
        self.assertEqual(run_pc_melee_simulation(trials),
            run_pc_melee_simulation_parallel(trials, workers=2, batch_size=1))
