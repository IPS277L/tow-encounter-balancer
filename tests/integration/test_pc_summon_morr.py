"""A real allied Howl, physical approach, Morr contact and battle-end vanish."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import allied_source
from tests.integration.test_pc_morr_combat import Constant, commit, finish_turn, start_attack, strike
from tests.integration.test_pc_summons import invocation
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_pc_prayer_action import description
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import (
    FaithPortalScene, PortalActorSideFact, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation,
)
from towr.domain.faith_scene_models import FaithConsciousnessFact, FaithCreatureFact
from towr.domain.faith_undead_prayer_models import PortalShapeKind, PortalSide, PortalThresholdShape
from towr.domain.pc_melee_result_models import (
    PcMeleeStep, pc_melee_action_id, pc_melee_round_participants, prepare_pc_melee_state,
)
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer, execute_pc_morr_prayer
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent, build_pc_portal_movement, execute_pc_portal_movement, pc_portal_sides,
)
from towr.domain.pc_summon_models import expected_pc_summon_battle_end
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatRoundAdvanceRequest, CombatSide, CombatTurnStartRequest
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
from towr.engine.pc_wave_execution import resolve_pc_wave_step
from towr.rules.turn_resolution import advance_combat_round, start_combat_turn


def scene():
    base = allied_source()
    pc = description(PrayerId.STAY_MORRS_HAND).party[0]
    ally = replace(npc(), reason=4, willpower=6, talents=faith_talents(2, deity=DeityId.ULRIC),
        faith=FaithBattleSource('gm:ulric-faith', True, 0), talent_facts=base.npc_allies[0].definition.generated_components.talent_facts)
    zone = base.facts.zone_id + ':zone:0'
    boundary = 'actual:room-divider'
    route = PortalRouteFact('actual:approach-wolf', 'gm:approach', zone, zone, PortalRouteRelation.CROSSING,
        zone, PortalSide.FIRST, PortalSide.SECOND, 1)
    # This is an ordinary physical boundary. No Portal Prayer is activated.
    # Its explicit local route witnesses the priest's real Short->Close move.
    portal = FaithPortalScene('gm:ally-scene', (PortalBoundaryOffer(
        PortalThresholdShape(boundary, 'gm:divider', PortalShapeKind.LINE, (zone,)), ('pc',), (route,)),),
        initial_sides=tuple(PortalActorSideFact('initial-side:' + actor, 'gm:initial-side', boundary,
            actor, zone, PortalSide.FIRST if actor == 'pc' else PortalSide.SECOND)
            for actor in ('pc', 'ally', 'minion1')))
    context = replace(base.battlefield.faith_context,
        consciousness=(FaithConsciousnessFact('gm:morr-awake', 'pc', True),
            FaithConsciousnessFact('gm:ulric-awake', 'ally', True)),
        creatures=tuple(FaithCreatureFact(actor, False) for actor in ('pc', 'ally', 'minion1')),
        portal_scene=portal, summon_arrival_same_portal_side_confirmed=True)
    return replace(base, party=(pc,), npc_allies=(ally.participant('ally', side=CombatSide.PLAYERS_AND_ALLIES),),
        battlefield=replace(base.battlefield, faith_context=context), max_rounds=2)


def settle(state):
    """Apply only actual engine reaction/pending/wave proofs, in real priority."""
    for _ in range(8):
        proof = (resolve_pc_reaction_step(state, Constant(10), _Decisions())
            or resolve_pending_pc_step(state, Constant(10), _Decisions())
            or resolve_pc_wave_step(state, Constant(10), _Decisions()))
        if proof is None:
            return state
        state = commit(state, proof)
    raise AssertionError('the finite actual Attack consequence queue did not settle')


class PcSummonMorrTests(TestCase):
    def test_profile_synchronization_writes_the_actual_summoned_body_bank(self):
        from tests.unit.test_summon_defeat_consumer import components, wounded, wolf, prepare_attack, execute
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView, put_morr_body
        row = wounded(wolf())
        view = components(row, outcome=NpcDefeatDisposition.KILLED)
        proof = execute(prepare_attack(view, 'npc', row.source.actor_id))
        injury = proof.execution.resolution.target_state
        self.assertEqual(injury.wounds, 2)
        updates = {}
        put_morr_body(view, updates, row.source.actor_id, injury=injury)
        self.assertEqual(tuple(updates), ('summons',))
        self.assertEqual(pc_actor_injury(MorrPhysicalView(view, updates), row.source.actor_id), injury)
        self.assertIs(updates['summons'][0].source, row.source)
        self.assertEqual(row.snapshot.state.injury.wounds, 1)

    def test_paid_morr_contact_breaks_on_real_summon_disappearance_after_enemy_ack(self):
        state = prepare_pc_melee_state(scene())
        state = PcMeleeStep(state, invocation(state, 'ally')).state
        wolf, = state.summons
        actor = wolf.source.actor_id
        state = finish_turn(state)

        # Enter the newly summoned body's actual physical side and Close
        # position before the hands-free Morr priest pays for contact.
        state = commit(state, start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(state, 'pc') + ':start', state.round_state, 'pc')))
        identifier = pc_melee_action_id(state, 'pc') + ':portal-move:' + str(len(state.history))
        local = PcPortalLocalMoveIntent(identifier + ':local', 'pc', 'actual:room-divider',
            state.battlefield.spatial.placement_for('pc').zone_id, PortalSide.FIRST, PortalSide.SECOND, (actor,))
        approach = execute_pc_portal_movement(build_pc_portal_movement(state, local), Constant(1), _Decisions())
        state = PcMeleeStep(state, approach).state
        self.assertIs(next(row.side for row in pc_portal_sides(state) if row.actor_id == actor), PortalSide.SECOND)
        paid = execute_pc_morr_prayer(build_pc_morr_prayer(state, 'pc', actor))
        state = PcMeleeStep(state, paid).state
        self.assertTrue(state.morr_protections[0].current_contact.active)
        self.assertEqual(state.morr_protections[0].target_id, actor)
        state = finish_turn(state)

        # The real opposition Attack misses, pays its actual Staggered ACK,
        # and closes round one; the wolf received no invocation-round turn.
        state = settle(strike(start_attack(state), attacker_value=10))
        state = finish_turn(state)
        self.assertTrue(state.round_state.round_complete)
        state = commit(state, advance_combat_round(CombatRoundAdvanceRequest(
            state.source.id + ':r1:advance', state.round_state, pc_melee_round_participants(state))))
        state = strike(start_attack(state))
        self.assertTrue(state.pending)
        self.assertIsNone(expected_pc_summon_battle_end(state))
        state = settle(state)
        self.assertFalse(state.live_enemies)
        self.assertTrue(state.morr_protections[0].current_contact.active)

        from towr.domain.pc_faith_battle_end_models import expected_pc_faith_battle_end
        expiry = expected_pc_faith_battle_end(state)
        self.assertIsNotNone(expiry)
        state = PcMeleeStep(state, expiry).state
        self.assertTrue(state.morr_protections[0].current_contact.active)
        ending = expected_pc_summon_battle_end(state)
        self.assertIsNotNone(ending)
        self.assertIs(ending.source, state)
        after = PcMeleeStep(state, ending).state
        vanished, = after.summons
        protection, = after.morr_protections
        self.assertTrue(vanished.vanished)
        self.assertEqual(vanished.source, wolf.source)
        self.assertEqual(vanished.snapshot.state.injury.wounds, 0)
        self.assertNotIn(actor, tuple(row.entity_id for row in after.battlefield.spatial.placements))
        self.assertFalse(protection.current_contact.active)
        self.assertTrue(protection.current_contact.physically_broken)
        self.assertFalse(protection.current_contact.latest.touching_confirmed)
        self.assertEqual(protection.current_contact.latest.contact_source_id, ending.id)
        # The break is witnessed with the final real placement, then the body
        # is removed; no contact snapshot invents an absent spatial actor.
        self.assertIn(actor, tuple(row.entity_id for row in protection.current_contact.latest.battlefield.spatial.placements))
        self.assertIsNone(expected_pc_summon_battle_end(after))
