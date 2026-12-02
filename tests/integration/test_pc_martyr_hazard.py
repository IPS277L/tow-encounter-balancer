"""Real ranged takeoff, airborne Brawn drag and a transferred falling Wound."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.brawn_displacement_battles import npc_air_drag_scene
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_faith_sources import faith_talents
from tests.integration.test_pc_morr_combat import Constant, commit, finish_turn, strike
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import FaithPortalScene, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation
from towr.domain.faith_undead_prayer_models import PortalThresholdShape, PortalShapeKind
from towr.domain.faith_scene_models import FaithSceneContext, FaithConsciousnessFact, FaithCreatureFact
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_battlefield_models import battlefield_is_midair, with_actor_placement
from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
from towr.domain.pc_falling_models import (
    PcFallingProof, expected_pc_falling_request, falling_hazard_request, falling_acknowledgement_source,
)
from towr.domain.pc_martyr_models import execute_pc_martyr_wound, pc_martyr_decisions, PcMartyrReturnProof
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_melee_result_models import (
    PcMeleeStep, PcWoundCompletionProof, PcFateDecline, prepare_pc_melee_state,
    pc_melee_action_id, pc_melee_next_actor, pc_melee_selected_action, build_pc_wound_completion,
)
from towr.domain.pc_mount_models import expected_pc_dismount
from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
from towr.domain.pc_portal_prayer_models import build_pc_portal_movement, execute_pc_portal_movement
from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
from towr.domain.pc_portal_forced_movement_models import (
    expected_pc_portal_forced_movement, execute_pc_portal_forced_movement,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.movement_models import FreeMovementRequest
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId, TalentOwnerFacts
from towr.domain.turn_models import CombatSide, CombatActionKind, CombatTurnStartRequest
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.engine.pc_action_preparation import prepare_pc_action, ActionPreparationOutcome
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_melee_runner import _Decisions, complete_pc_equipment_proof
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.free_movement_resolution import resolve_free_movement
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import start_combat_turn
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def hazard_source():
    source = npc_air_drag_scene()
    actor = source.pc_activation_order[0]
    enemy = source.enemy_activation_order[0]
    priest = replace(npc(), reason=4, willpower=6, endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION, talents=faith_talents(2, deity=DeityId.SHALLYA),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
        faith=FaithBattleSource('gm:martyr-ally-observance', True, 0))
    ally = priest.participant('ally', side=CombatSide.PLAYERS_AND_ALLIES)
    context = FaithSceneContext('gm:martyr-fall-scene',
        (FaithConsciousnessFact('gm:martyr-ally-awake', 'ally', True),), (),
        creatures=tuple(FaithCreatureFact(identifier, False) for identifier in (actor, 'ally', enemy)))
    # C43/C50's existing physical owner retains explicit clear flight paths.
    # No Portal Prayer is activated and no crossing or opposed Test is added.
    ground, air = source.facts.zone_id + ':zone:0', source.facts.zone_id + ':air:0'
    shape = PortalThresholdShape('actual:flight-line', 'gm:flight-line', PortalShapeKind.LINE, (ground,))
    routes = tuple(PortalRouteFact('actual:clear-flight:' + str(index), 'gm:clear-flight:' + str(index),
        first, last, PortalRouteRelation.CLEAR) for index, (first, last) in enumerate(((ground, air), (air, ground))))
    context = replace(context, portal_scene=FaithPortalScene(context.gm_confirmation_id,
        (PortalBoundaryOffer(shape, ('ally',), routes),)))
    return replace(source, npc_allies=(ally,), player_side_activation_order=('ally', actor),
        enemy_target_priority=(actor, 'ally'),
        npc_defeat_decisions=(MinionDefeatDecision('ally', enemy,
            source.party[0].defeat_decisions[0].disposition, True),),
        battlefield=replace(source.battlefield, faith_context=context))


def actual_fall_prefix(source):
    """Use the real action/physical owners; stop before the falling Test."""
    state = prepare_pc_melee_state(source)
    target = source.pc_activation_order[0]
    action = execute_pc_prayer_action(build_pc_prayer_action(state, 'ally', PrayerId.MARTYR, (target,)))
    state = PcMeleeStep(state, PcPrayerEffectProof(action, prepare_pc_martyr(state, action))).state
    state = finish_turn(state)
    for _ in range(32):
        physical = expected_pc_dismount(state) or expected_pc_mount_retention(state)
        if physical is not None:
            state = commit(state, physical)
            continue
        forced = expected_pc_portal_forced_movement(state)
        if forced is not None:
            state = PcMeleeStep(state, execute_pc_portal_forced_movement(forced, SequenceRandom(()))).state
            continue
        if expected_pc_falling_request(state) is not None:
            return state
        if state.pending or state.pending_wound is not None:
            state = commit(state, resolve_pending_pc_step(state, Constant(1), _Decisions()))
            continue
        turn = state.round_state.active_turn
        if turn is None:
            actor = pc_melee_next_actor(state)
            state = commit(state, start_combat_turn(CombatTurnStartRequest(
                pc_melee_action_id(state, actor) + ':start', state.round_state, actor)))
        elif not turn.action_slots:
            if (turn.actor_id == source.enemy_activation_order[0]
                    and not battlefield_is_midair(state.battlefield, turn.actor_id)):
                # This legal incidental flight closes the real rider before
                # the ordinary Brawn Attack. It buys no Charge/Prone bonus.
                actor = turn.actor_id
                path = (state.battlefield.spatial.placement_for(target).zone_id,)
                identifier = pc_melee_action_id(state, actor) + ':flight-to-rider'
                conditions = state.enemy(actor).state.injury.conditions
                speed = pc_battlefield_actor_speed(state, actor)
                request = FreeMovementRequest(identifier, state.round_state, state.battlefield.spatial,
                    actor, speed, conditions, path)
                result = resolve_free_movement(request)
                field = replace(with_actor_placement(state.battlefield, actor, path[-1],
                    close_to_ids=(target,)), spatial=result.state)
                intent = PcBattlefieldMoveProof(actor, identifier, target, state.round_state,
                    state.battlefield, conditions, speed, (target,), request, result, field)
                proof = execute_pc_portal_movement(build_pc_portal_movement(state, intent), SequenceRandom(()))
                state = PcMeleeStep(state, proof).state
                continue
            proof = prepare_pc_action(state)
            if proof is ActionPreparationOutcome.END_TURN:
                state = finish_turn(state)
            elif type(proof) is PcBattlefieldMoveProof:
                proof = execute_pc_portal_movement(build_pc_portal_movement(state, proof), SequenceRandom(()))
                state = PcMeleeStep(state, proof).state
            else:
                state = commit(state, complete_pc_equipment_proof(state, proof))
        elif turn.action_slots[-1].closed:
            state = finish_turn(state)
        elif turn.actor_id == source.enemy_activation_order[0] and (pc_melee_selected_action(state) is not CombatActionKind.MANOEUVRE
                or current_pc_charge(state, turn.actor_id) is not None):
            state = strike(state)
        else:
            # The rider's genuine ranged miss and the enemy's real Charge
            # movement have distinct literal dice. The later Brawn Attack
            # above retains its own successful attack/failed defence Tests.
            values = Constant(10 if turn.actor_id == target else 1)
            proof = resolve_reserved_pc_step(state, values, _Decisions())
            state = (PcMeleeStep(state, proof).state if type(proof) is PcPortalManoeuvreProof else
                commit(state, complete_pc_equipment_proof(state, proof)))
    raise AssertionError('the actual airborne drag did not reach its mandatory falling Hazard')


class PcMartyrHazardNativeTests(TestCase):
    def test_actual_fall_defers_to_champion_and_returns_original_failure_conditions(self):
        state = actual_fall_prefix(hazard_source())
        target = state.source.pc_activation_order[0]
        request = expected_pc_falling_request(state)
        self.assertTrue(battlefield_is_midair(request.forced_movement.source.battlefield, target))
        self.assertIsNotNone(request.source_dismount.brawn_drag)
        self.assertEqual(request.actor_id, target)
        test = resolve_test(request.avoidance_test, Constant(10))
        result = resolve_hazard(falling_hazard_request(request, test), SequenceRandom(()),
            decisions=pc_martyr_decisions(state, _Decisions()))
        self.assertIs(type(result.deferred_character_wound), DeferredCharacterWound)
        decline = PcFateDecline(target, request.avoidance_test.id, 'test',
            state.source.participant(target).fate_policy)
        original = state.participant(target)
        self.assertFalse(original.injury.conditions.has(Condition.PRONE))
        state = commit(state, PcFallingProof(request, test, result, decline))
        self.assertFalse(battlefield_is_midair(state.battlefield, target))
        self.assertEqual(state.participant(target), original)
        self.assertIsNone(state.pending_wound)
        transfer = execute_pc_martyr_wound(state, SequenceRandom((1, 1)), _Decisions())
        self.assertEqual(transfer.target_id, 'ally')
        state = PcMeleeStep(state, transfer).state
        completion = complete_character_wound_lifecycle(build_pc_wound_completion(state))
        state = commit(state, PcWoundCompletionProof(completion, None))
        returned = PcMartyrReturnProof(state, transfer.id)
        self.assertIsNotNone(returned.hazard_completion)
        self.assertEqual(returned.hazard_completion.request_id, request.id)
        self.assertEqual(returned.hazard_completion.failure_conditions, (Condition.PRONE,))
        self.assertIsNone(returned.hazard_completion.character_wound_completion)
        self.assertEqual(returned.hazard_completion.condition_applications[0].source_rule_id,
            request.exposure.rule_id)
        state = PcMeleeStep(state, returned).state
        expected = replace(original, injury=replace(original.injury,
            conditions=original.injury.conditions.with_condition(Condition.PRONE)))
        self.assertEqual(state.participant(target), expected)
        self.assertEqual(state.participant(target).injury.wounds, ())
        self.assertTrue(state.participant(target).injury.conditions.has(Condition.PRONE))
        self.assertEqual(state.pending, ())
        self.assertIsNone(state.pending_actor_id)
        self.assertIsNone(falling_acknowledgement_source(state))
        self.assertTrue(state.enemy('ally').state.injury.wounds[0].effect_resolved)
        with self.assertRaises((TypeError, ValueError)):
            PcMeleeStep(state, returned)
