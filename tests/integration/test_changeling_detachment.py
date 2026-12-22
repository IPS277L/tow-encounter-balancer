"""GM VII100, 113, 186. Only an active humanoid role can initiate or answer an entry."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_changeling_native import active_disguise_sample
from tests.integration.test_changeling_ranged import ranged_document
from tests.integration.test_detachment_native import battle, raw, strike_step
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import native_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
from towr.domain.pc_changeling_models import ChangelingDisguise, ChangelingTransformationProof
from towr.domain.pc_detachment_models import DetachmentTrigger, _support_actors, detachment_plan
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_interceptor_models import PcInterceptorOpenProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event, validate_pc_melee_state_source
from towr.domain.pc_npc_ranged_models import pc_npc_ranged_weapon
from towr.domain.reload_models import ranged_weapon_is_loaded
from towr.domain.test_models import Skill
from towr.domain.weapon_catalog import WeaponKind
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee


def shifted(source, *pairs, rounds=2):
    offers = tuple(ChangelingDisguise(actor, 'gm:'+actor, 'human', murder_aspect_round=n,
        disguise_round=n+1 if n < rounds else None) for actor, n in pairs)
    return replace(source, max_rounds=rounds, battlefield=replace(source.battlefield, changelings=offers))


class ChangelingDetachmentTests(TestCase):
    def test_returned_trooper_and_militia_react_once_after_real_pickup(self):
        base = battle()
        a, b = base.enemy_activation_order
        source = shifted(base, (a, 1), (b, 1))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        result = run_pc_melee_scenario(restored, Constant(10))
        self.assertIsNone(result.unsupported)
        changes = [raw(s) for s in result.steps if type(raw(s)) is ChangelingTransformationProof]
        self.assertEqual([(e.actor_id, e.aspect is None) for e in changes],
            [(a, False), (b, False), (a, True), (b, True)])
        windows = [raw(s) for s in result.steps if type(raw(s)) is PcInterceptorOpenProof]
        self.assertEqual([(w.source.round_state.round_number, w.trigger.target_id, w.candidates)
            for w in windows], [(2, 'pc', (b,)), (2, 'ally:1', ())])
        earlier = next((i, raw(s)) for i, s in enumerate(result.steps)
            if type(raw(s)) is PcBattlefieldChargeProof and raw(s).actor_id == 'ally:1')
        index, charge = earlier
        self.assertEqual(charge.previous.spatial.round_number, 1)
        old = DetachmentTrigger(index, a, charge.actor_id, charge.previous, charge.state)
        self.assertEqual(set(_support_actors(windows[0].source)), {a, b})
        self.assertFalse(_support_actors(windows[0].source, entry_index=index))
        self.assertIsNone(detachment_plan(windows[0].source, old, b))
        pickup, = (raw(s) for s in result.steps if type(raw(s)) is PcBriarrootWeaponPickupProof)
        self.assertEqual(pickup.actor_id, b)
        self.assertEqual(pickup.actor.state.weapon_inventory.active_item_id, pickup.pickup.weapon_id)
        self.assertIn(pickup.pickup.weapon_id, [drop.weapon_id for drop in changes[1].weapon_drops])
        step = strike_step(result)
        strike = raw(step)
        grant = strike.request.grant
        self.assertEqual((grant.trigger.trooper_id, grant.actor_id, grant.skill), (a, b, Skill.MELEE))
        self.assertTrue(grant.charge)
        self.assertEqual(strike.request.decision.use.primary_item_id, pickup.pickup.weapon_id)
        self.assertEqual(step.source.round_state, step.state.round_state)
        self.assertEqual(sum(type(raw(s)) is PcImmediateStrikeProof for s in result.steps), 1)
        validate_pc_melee_state_source(result.state)
        with self.assertRaisesRegex(ValueError, 'Changeling Detachment'):
            replace(step.state, history=(*step.state.history, strike))
        with self.assertRaisesRegex(ValueError, 'Changeling Detachment'):
            replace(result.state, history=(*result.state.history, windows[0]))

    def test_spirit_cannot_call_a_loaded_crossbow_or_answer_as_militia(self):
        for weapon, role in ((WeaponKind.CROSSBOW, 0), (None, 1)):
            with self.subTest(role=role):
                base = battle(weapon)
                trooper, militia = base.enemy_activation_order
                source = shifted(base, (base.enemy_activation_order[role], 1), rounds=1)
                events = []

                def observe(before, proof, after):
                    event = pc_melee_proof_event(proof)
                    if type(event) is PcBattlefieldChargeProof and event.actor_id == 'ally:1':
                        self.assertEqual(set(_support_actors(before)), {militia if role == 0 else trooper})
                        events.append(DetachmentTrigger(len(before.history), trooper, event.actor_id,
                            event.previous, event.state))
                        if weapon is not None:
                            self.assertTrue(ranged_weapon_is_loaded(pc_npc_ranged_weapon(before, militia)))
                    if type(event) in (ChangelingTransformationProof, PcInterceptorOpenProof, PcImmediateStrikeProof):
                        events.append(event)

                result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Constant(10), on_transition=observe)
                try:
                    self.assertIsNone(result.unsupported)
                    self.assertEqual(events[0].actor_id, base.enemy_activation_order[role])
                    self.assertIs(type(events[1]), DetachmentTrigger)
                    if role == 0:
                        self.assertEqual(len(events), 2)
                    else:
                        opening, = events[2:]
                        self.assertEqual(opening.candidates, ())
                finally:
                    result.close()

    def test_shot_uses_loaded_crossbow_before_either_disguise_changes(self):
        base = battle(WeaponKind.CROSSBOW)
        a, b = base.enemy_activation_order
        source = shifted(base, (a, 2), (b, 2))
        events = []

        def observe(before, proof, after):
            event = pc_melee_proof_event(proof)
            if type(event) is PcImmediateStrikeProof:
                self.assertEqual(before.round_state, after.round_state)
                self.assertTrue(ranged_weapon_is_loaded(pc_npc_ranged_weapon(before, b)))
                spent = pc_npc_ranged_weapon(after, b)
                self.assertFalse(ranged_weapon_is_loaded(spent))
                events.append((event, spent))
            if type(event) is ChangelingTransformationProof:
                events.append(event)

        result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Constant(10), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            (shot, spent), first, second = events
            grant = shot.request.grant
            self.assertEqual((grant.trigger.trooper_id, grant.actor_id, grant.skill), (a, b, Skill.SHOOTING))
            self.assertFalse(grant.charge)
            self.assertEqual(shot.request.decision.use.primary_item_id, spent.weapon_instance_id)
            self.assertEqual((first.actor_id, second.actor_id), (a, b))
            inventory = second.after.state.weapon_inventory
            self.assertEqual(inventory.item(spent.weapon_instance_id).reload, spent)
        finally:
            result.close()

    def test_generated_roles_survive_mutation_and_saved_allies_use_native_target_priority(self):
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.adapters.dynamic_encounter_json import (
            parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
        )
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel

        doc = ranged_document()
        doc['max_rounds'] = 2
        doc['targets']['started_rounds']['numerator'] = 2
        doc['npc_count'].update(minimum=2, maximum=2)
        doc['scene'].update(range='medium', ambush='opposition')
        template, = doc['scene']['changelings']
        template.pop('disguise_round')
        space = doc['search_space']
        space.pop('brawn')
        space.update(allowed_talents=['lightning_reflexes'], allowed_support_sources=[
            dict(gm_confirmation_id='gm:trooper', supporting_action=True),
            dict(gm_confirmation_id='gm:militia', detachment=True),
            dict(gm_confirmation_id='gm:other', detachment=True, whistleblower=True)])
        request, trooper = active_disguise_sample(doc, 0)
        self.assertTrue(trooper.support.supporting_action)
        self.assertTrue(trooper.talents)
        filtered = request._mounted_scene_space(request.space, 0)
        self.assertEqual(len(filtered.allowed_support_sources), 2)
        for seed in range(6):
            mutated = filtered.mutate(trooper, Random(seed))
            self.assertTrue(filtered.contains(mutated))
            if mutated.support is not None:
                self.assertFalse(mutated.support.whistleblower)
        space.update(allowed_talents=[], weapon=['crossbow'])
        _, militia = active_disguise_sample(doc, 2)
        self.assertTrue(militia.support.detachment)
        actors = ('trooper', 'militia')
        doc['scene']['changelings'] = [dict(template, actor_id=actor, humanoid_identity_id=actor,
            gm_confirmation_id='gm:shape:'+actor) for actor in actors]
        doc['npc_allies'] = [dict(actor_id=actor, npc=parse_character_file(
            json.dumps(generated_components_document(npc)), 'npc'))
            for actor, npc in zip(actors, (trooper, militia), strict=True)]
        space.update(weapon=['sword'], strength=[2], allowed_support_sources=[])
        command = parse_dynamic_encounter_request(json.dumps(doc))
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(tuple(a.definition.generated_components for a in replay.scenario.npc_allies),
            (trooper, militia))
        # Prioritise the trooper in the native scenario so the second enemy
        # closes with him while the allied militia is still in the next zone.
        source = replace(replay.scenario, enemy_target_priority=('trooper', 'pc', 'militia'))
        shots = []

        def observe(before, proof, after):
            event = pc_melee_proof_event(proof)
            if type(event) is PcImmediateStrikeProof:
                shots.append(event.request.grant)
                self.assertFalse(ranged_weapon_is_loaded(pc_npc_ranged_weapon(after, 'militia')))
                self.assertFalse(hasattr(after.enemy('militia').state, 'fate'))

        result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Constant(10), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            shot, = shots
            self.assertEqual((shot.trigger.trooper_id, shot.actor_id, shot.skill), (*actors, Skill.SHOOTING))
        finally:
            result.close()
        trials = replace(replay, scenario=source, trials=2)
        self.assertEqual(run_pc_melee_simulation(trials),
            run_pc_melee_simulation_parallel(trials, workers=2, batch_size=1))
