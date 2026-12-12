"""PG79/81 movement reactions, specific immunity and actual Recover."""
from dataclasses import replace
from random import Random
import unittest

from tests.support.magic_weapon_battles import Threes, magic_battle, run_native
from tests.support.talent_sources import paid_talent
from tests.integration.test_pc_broken_battlefield_native import mounted
from towr.application.dynamic_encounter import NpcSearchSpace
from towr.domain.condition_models import Condition, ConditionApplicationRequest, EffectClassification
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.pc_broken_battlefield_models import valour_recover_source
from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
from towr.domain.pc_give_ground_models import PcGiveGroundProof, PcAfterGiveGroundProof
from towr.domain.pc_melee_result_models import PcMeleeStep, initial_pc_melee_state
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.spatial_models import SpatialEntityPlacement
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.rules.spatial_resolution import resolve_give_ground
from tests.unit.test_k1_spatial_resolution import state as spatial_state, request as retreat_request


def defence_source(*, npc=False, unbreakable=False):
    scenario = magic_battle('staff', players=2 if npc else 1, count=1 if npc else 2,
        pc_ws=6 if npc else 1, npc_ws=1 if npc else 6)
    talents = (paid_talent(TalentId.RESOLUTE),)
    if unbreakable:
        talents += (paid_talent(TalentId.UNBREAKABLE),)
    if npc:
        target = scenario.enemies[0]
        definition = replace(target.definition.generated_components, reason=4, talents=talents)
        return replace(scenario, enemies=(definition.participant(target.state.actor_id),)), target.state.actor_id
    member = scenario.party[0]
    return replace(scenario, party=(replace(member, pc=replace(member.pc, reason=4), talents=talents),)), member.actor_id


def threes_for_seed(seed):
    return Threes()


class RetreatTalentsNativeTests(unittest.TestCase):
    def test_adjacent_enemy_zone_distinguishes_close_enemy_allied_presence_and_immunity(self):
        spatial = spatial_state(SpatialEntityPlacement('mover', 'heroes', 'zone:a'),
            SpatialEntityPlacement('attacker', 'enemies', 'zone:a'),
            SpatialEntityPlacement('enemy', 'enemies', 'zone:b'),
            SpatialEntityPlacement('ally', 'heroes', 'zone:b'))
        base = retreat_request(spatial)
        self.assertTrue(resolve_give_ground(base).conditions.has(Condition.BROKEN))
        resolute = replace(base, resolute=paid_talent(TalentId.RESOLUTE))
        self.assertFalse(resolve_give_ground(resolute).conditions.has(Condition.BROKEN))
        self.assertTrue(resolve_give_ground(replace(resolute, close_after=('enemy',))).conditions.has(Condition.BROKEN))
        valour = replace(base, valour=paid_talent(TalentId.VALOUR_OF_AGES))
        self.assertTrue(resolve_give_ground(valour).conditions.has(Condition.BROKEN))
        self.assertFalse(resolve_give_ground(replace(valour, ally_entity_ids=('ally',))).conditions.has(Condition.BROKEN))
        from towr.domain.talent_vow_models import initial_vow_conditions
        immune = initial_vow_conditions(base.mover_conditions, (paid_talent(TalentId.UNBREAKABLE),))
        actual = resolve_give_ground(replace(base, mover_conditions=immune))
        self.assertTrue(actual.entered_enemy_zone)
        self.assertTrue(actual.condition_application.blocked)
        with self.assertRaises(ValueError):
            replace(actual, condition_application=None)
        with self.assertRaises(ValueError):
            replace(valour, ally_entity_ids=('enemy',))

    def test_resolute_really_leaves_close_within_zone_and_spends_only_one_retreat(self):
        for npc in (False, True):
            with self.subTest(npc=npc):
                scenario, actor = defence_source(npc=npc)
                result = run_native(self, scenario)
                move, = (step for step in result.steps if type(step.proof) is PcGiveGroundProof
                    and step.proof.actor_id == actor)
                self.assertTrue(move.proof.request.within_zone)
                attacker = move.proof.request.away_from_entity_id
                self.assertIs(battlefield_range(move.source.battlefield, actor, attacker), RangedWeaponRange.CLOSE)
                self.assertIs(battlefield_range(move.state.battlefield, actor, attacker), RangedWeaponRange.SHORT)
                self.assertEqual(move.state.round_state, move.source.round_state)
                self.assertEqual(move.state.battlefield.spatial.free_move_used_entity_ids,
                    move.source.battlefield.spatial.free_move_used_entity_ids)
                self.assertEqual(move.state.battlefield.spatial.gave_ground_entity_ids.count(actor), 1)
                with self.assertRaises((ValueError, TypeError)):
                    PcMeleeStep(move.state, move.proof)

    def test_resolute_retreat_does_not_cross_a_paid_portal_on_the_adjacent_route(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_morr_combat import finish_turn, start_attack, strike
        from tests.integration.test_pc_world_prayers import miss_turn
        from tests.support.portal_give_ground import paid_portal_retreat
        from towr.domain.faith_portal_scene_models import PortalRouteFact, PortalRouteRelation
        from towr.domain.pc_portal_give_ground_models import build_pc_portal_give_ground, execute_pc_portal_give_ground

        def acquire(source):
            member = source.party[0]
            context = source.battlefield.faith_context
            scene = context.portal_scene
            boundary, = scene.boundaries
            adjacent, = boundary.routes
            same_zone = PortalRouteFact('gm:short-retreat', 'gm:short-retreat-clear',
                adjacent.origin_zone_id, adjacent.origin_zone_id, PortalRouteRelation.CLEAR)
            scene = replace(scene, boundaries=(replace(boundary, routes=(adjacent, same_zone)),))
            return replace(source, party=(replace(member, pc=replace(member.pc, reason=4),
                talents=(*member.talents, paid_talent(TalentId.RESOLUTE))),),
                battlefield=replace(source.battlefield, faith_context=replace(context, portal_scene=scene)))

        state, _ = paid_portal_retreat(lines=1, source_transform=acquire)
        state = strike(start_attack(miss_turn(finish_turn(state))))
        proof = execute_pc_portal_give_ground(build_pc_portal_give_ground(state), SequenceRandom(()))
        after = PcMeleeStep(state, proof).state
        self.assertTrue(proof.give_ground_result.source_request.within_zone)
        self.assertEqual(proof.fate_spends, ())
        self.assertEqual(after.round_state, state.round_state)
        self.assertEqual(after.battlefield.spatial.gave_ground_entity_ids, ('pc',))
        self.assertIs(battlefield_range(after.battlefield, 'pc', 'minion1'), RangedWeaponRange.SHORT)
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.DRAINED))

    def test_unbreakable_blocks_fearsome_and_unclassified_broken_with_one_source(self):
        for npc in (False, True):
            with self.subTest(npc=npc):
                scenario, target = defence_source(npc=npc, unbreakable=True)
                attacker = 'pc' if npc else 'generated-npc:1'
                scenario = mounted(scenario, attacker)
                result = run_native(self, scenario)
                after = next(step.proof for step in result.steps if type(step.proof) is PcAfterGiveGroundProof
                    and step.proof.actor_id == target)
                self.assertFalse(after.result.state.conditions.has(Condition.BROKEN))
                conditions = after.previous.conditions
                for classification in (EffectClassification.UNCLASSIFIED, EffectClassification.PSYCHOLOGICAL):
                    application = resolve_condition_application(ConditionApplicationRequest('test:broken',
                        conditions, Condition.BROKEN, 'test:cause', classification))
                    self.assertTrue(application.blocked)
                    self.assertIn('unbreakable', application.blocked_by_rule_id)
                self.assertTrue(conditions.with_condition(Condition.PRONE).has(Condition.PRONE))

    def test_valour_allows_real_willpower_recover_next_to_both_ally_and_enemy(self):
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        scenario = mounted(magic_battle('staff', players=2, count=2, pc_ws=6, npc_ws=1), 'pc')
        target = scenario.enemies[0]
        definition = replace(target.definition.generated_components, reason=4, willpower=5,
            talents=tuple(paid_talent(talent) for talent in (TalentId.RESOLUTE, TalentId.VALOUR_OF_AGES)),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HIGH_ELF))
        scenario = replace(scenario, enemies=(definition.participant(target.state.actor_id), scenario.enemies[1]))
        result = run_native(self, scenario)
        recover, = (step for step in result.steps if type(step.proof) is PcConditionRecoverProof)
        self.assertEqual(recover.proof.actor_id, target.state.actor_id)
        self.assertTrue(recover.proof.request.actor_has_enemy_in_zone)
        self.assertEqual(recover.proof.request.valour.ally_ids, (scenario.enemies[1].state.actor_id,))
        self.assertTrue(recover.proof.request.actor_conditions.has(Condition.BROKEN))
        self.assertTrue(recover.proof.result.resolution.removed)
        self.assertFalse(recover.state.enemy(target.state.actor_id).state.injury.conditions.has(Condition.BROKEN))
        self.assertIsNone(recover.proof.fate_decline)
        self.assertIsNone(recover.proof.glorious)
        from copy import deepcopy
        copied_state, copied_proof = deepcopy((recover.source, recover.proof))
        cold = PcMeleeStep(copied_state, copied_proof).state
        self.assertEqual(cold.round_state, recover.state.round_state)
        self.assertEqual(cold.enemies, recover.state.enemies)
        recorded = []

        def observe(before, proof, after):
            if type(proof) is PcConditionRecoverProof:
                recorded.append((proof, after.enemies))

        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(scenario), Threes(), on_transition=observe)
        try:
            self.assertEqual(prepared.outcome, result.outcome)
            self.assertEqual(recorded, [(recover.proof, recover.state.enemies)])
        finally:
            prepared.close()
        from tests.helpers import SequenceRandom
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        failed = resolve_reserved_pc_step(recover.source, SequenceRandom((10,) * 4), _Decisions())
        failed_state = PcMeleeStep(recover.source, failed).state
        self.assertFalse(failed.result.resolution.removed)
        self.assertTrue(failed_state.enemy(target.state.actor_id).state.injury.conditions.has(Condition.BROKEN))
        self.assertTrue(failed_state.round_state.active_turn.action_slots[-1].executed)
        from tests.unit.test_pc_broken_battlefield import QueryContext
        from towr.domain.pc_battlefield_models import with_actor_placement
        ally, = recover.proof.request.valour.ally_ids
        before = recover.source
        spatial = before.battlefield.spatial
        origin = spatial.placement_for(ally).zone_id
        destination = spatial.graph.adjacent_zone_ids(origin)[0]
        moved = QueryContext(before, battlefield=with_actor_placement(before.battlefield, ally, destination))
        self.assertIsNone(valour_recover_source(moved, recover.proof.actor_id))
        with self.assertRaises((ValueError, TypeError)):
            PcMeleeStep(before, replace(recover.proof, request=replace(recover.proof.request, valour=None)))
        with self.assertRaises((ValueError, TypeError)):
            PcMeleeStep(recover.state, recover.proof)

    def test_allied_npc_uses_real_retreat_and_valour_recover_without_fate(self):
        from tests.integration.test_pc_frightening_native import source
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.turn_models import CombatSide

        scenario = source(role='enemy')
        ally = replace(npc(), weapon_skill=1, melee=2, strength=1, toughness=20,
            agility=1, athletics=2, defence=2, reason=4, willpower=5,
            talents=tuple(paid_talent(talent) for talent in (TalentId.RESOLUTE, TalentId.VALOUR_OF_AGES)),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HIGH_ELF)).participant('ally',
                side=CombatSide.PLAYERS_AND_ALLIES)
        scenario = replace(scenario, npc_allies=(ally,), enemy_target_priority=('ally', 'pc1'), max_rounds=2,
            npc_defeat_decisions=(MinionDefeatDecision('ally', 'minion1', NpcDefeatDisposition.KILLED, True),
                MinionDefeatDecision('minion1', 'ally', NpcDefeatDisposition.KILLED, True)))
        result = run_native(self, scenario)
        retreat = next(step for step in result.steps if type(step.proof) is PcGiveGroundProof
            and step.proof.actor_id == 'ally')
        self.assertTrue(retreat.proof.request.within_zone)
        recover = next(step for step in result.steps if type(step.proof) is PcConditionRecoverProof
            and step.proof.actor_id == 'ally')
        self.assertEqual(recover.proof.request.valour.ally_ids, ('pc1',))
        self.assertTrue(recover.proof.result.resolution.removed)
        self.assertIsNone(recover.proof.fate_decline)
        self.assertIsNone(recover.proof.glorious)

    def test_pc_valour_recover_updates_actual_morr_patient(self):
        from tests.integration.test_pc_morr_combat import patient_scene, paid_patient, finish_turn, start_attack, strike
        from tests.integration.test_pc_miracle_revival import advance, start
        from tests.integration.test_pc_world_prayers import miss_turn
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.faith_morr_vow_models import MorrConditionRecovery
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_melee_result_models import PcAttackerStaggerProof
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_action_preparation import prepare_pc_action
        from towr.engine.pc_melee_runner import _Decisions, complete_pc_melee_step
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step

        scenario = patient_scene(enemy_count=1)
        patient = scenario.party[1]
        patient = replace(patient, pc=replace(patient.pc, weapon_skill=1, melee=2, strength=1,
            toughness=20, agility=1, athletics=2, defence=2, reason=4, willpower=5),
            policy=PcMeleePolicy.AUTOMATIC_COMBAT,
            talents=tuple(paid_talent(talent) for talent in (TalentId.RESOLUTE, TalentId.VALOUR_OF_AGES)),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HIGH_ELF))
        enemy = replace(npc(), weapon_skill=6, melee=6, strength=1, toughness=20,
            agility=6, athletics=6, defence=6,
            talents=(paid_talent(TalentId.FRIGHTENING),)).participant('minion1')
        scenario = replace(scenario, party=(scenario.party[0], patient), enemies=(enemy,),
            facts=replace(scenario.facts, can_leave_zone=True),
            battlefield=replace(scenario.battlefield, initial_range=RangedWeaponRange.CLOSE))

        state = miss_turn(finish_turn(paid_patient(scenario)))
        state = strike(start_attack(state))
        while state.pending:
            state = complete_pc_melee_step(state, resolve_pc_reaction_step(state, Threes(), _Decisions())).state
        self.assertTrue(state.participant('patient').injury.conditions.has(Condition.BROKEN))
        state = start(advance(state), 'pc')
        while not state.round_state.active_turn.action_slots:
            state = complete_pc_melee_step(state, prepare_pc_action(state)).state
        state = strike(state, attacker_value=10)
        for request in state.pending:
            state = complete_pc_melee_step(state, PcAttackerStaggerProof(request)).state
        state = start_attack(finish_turn(state))
        proof = resolve_reserved_pc_step(state, Threes(), _Decisions())
        self.assertIs(type(proof), PcConditionRecoverProof)
        step = complete_pc_melee_step(state, proof)
        ledger = next(row for row in step.state.morr_protections if row.target_id == 'patient')
        self.assertIs(type(ledger.entries[-1]), MorrConditionRecovery)
        self.assertFalse(ledger.state.conditions.has(Condition.BROKEN))
        self.assertEqual(ledger.state, step.state.participant('patient').injury)

    def test_paid_miracle_arrival_has_actual_acquisitions_and_shared_immunity(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import authored
        from towr.domain.faith_miracle_models import MiracleCost
        from towr.domain.pc_give_ground_models import pc_give_ground_context, give_ground_request
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.resolution_models import GiveGroundRequest
        from towr.domain.talent_actor_models import actor_acquired_talents

        scenario = reinforcement_source()
        context = scenario.battlefield.faith_context
        offer, = context.miracle_offers
        full = authored()
        talents = tuple(paid_talent(talent) for talent in (TalentId.RESOLUTE, TalentId.UNBREAKABLE,
            TalentId.VALOUR_OF_AGES))
        full = replace(full, characteristics=replace(full.characteristics, reason=4),
            definition=replace(full.definition, talents=talents,
                talent_facts=TalentOwnerFacts(reason=4, origin=TalentOrigin.HIGH_ELF)))
        arrival = replace(offer.reinforcements[1], npc=full,
            arrival=replace(offer.reinforcements[1].arrival, close_actor_ids=('pc', 'minion1')))
        offer = replace(offer, cost=MiracleCost.ACTION, reinforcements=(arrival,))
        scenario = replace(scenario, battlefield=replace(scenario.battlefield,
            faith_context=replace(context, miracle_offers=(offer,))))
        before = prepare_pc_melee_state(scenario)
        after = PcMeleeStep(before, build_pc_miracle(before, 'pc', offer.id)).state
        row, = after.reinforcements
        actor = row.source.actor_id
        self.assertEqual(actor_acquired_talents(after, actor), talents)
        self.assertEqual(valour_recover_source(after, actor).ally_ids, ('pc',))
        choice = pc_give_ground_context(after, actor, 'minion1')
        request = give_ground_request(after, GiveGroundRequest('test:arrival-retreat'), actor,
            'minion1', choice.destination_zone_id)
        self.assertTrue(resolve_give_ground(request).source_request.within_zone)
        application = resolve_condition_application(ConditionApplicationRequest('test:arrival-broken',
            row.snapshot.state.injury.conditions, Condition.BROKEN, 'test:cause'))
        self.assertTrue(application.blocked)
        self.assertFalse(hasattr(row.snapshot.state, 'fate'))

    def test_current_json_replays_same_talent_trial_in_sequential_and_spawn(self):
        import json
        from tests.support.magic_weapon_battles import native_document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.simulation.pc_melee_process import PcMeleeProcessSession
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        scenario, _ = defence_source(npc=True, unbreakable=True)
        document = native_document(scenario)
        request = parse_pc_melee_simulation_request(json.dumps(document)).request
        self.assertEqual(request.scenario, scenario)
        sequential = run_pc_melee_simulation(request, rng_factory=threes_for_seed)
        with PcMeleeProcessSession(workers=2, batch_size=1) as session:
            self.assertEqual(session.run(request, rng_factory=threes_for_seed), sequential)

    def test_generator_requires_reason_prerequisite_and_high_elf_origin(self):
        talent_ids = (TalentId.UNBREAKABLE, TalentId.VALOUR_OF_AGES, TalentId.RESOLUTE)
        for origin, reason in ((TalentOrigin.HIGH_ELF, 4), (TalentOrigin.HUMAN, 4), (TalentOrigin.HIGH_ELF, 3)):
            space = NpcSearchSpace(allowed_talents=talent_ids, allowed_origins=(origin,), reason=(reason,))
            seen = set()
            for seed in range(25):
                npc = space.sample(Random(seed))
                self.assertTrue(space.contains(npc))
                owned = {entry.id for entry in npc.talents}
                if TalentId.UNBREAKABLE in owned:
                    self.assertIn(TalentId.RESOLUTE, owned)
                if TalentId.VALOUR_OF_AGES in owned:
                    self.assertIs(npc.talent_facts.origin, TalentOrigin.HIGH_ELF)
                    self.assertIsNotNone(npc.willpower)
                seen.update(owned)
            expected = ({TalentId.RESOLUTE, TalentId.UNBREAKABLE} if reason >= 4 else set())
            if origin is TalentOrigin.HIGH_ELF:
                expected.add(TalentId.VALOUR_OF_AGES)
            self.assertEqual(seen, expected)
