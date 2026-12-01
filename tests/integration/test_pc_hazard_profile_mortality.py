"""A genuine airborne self-protected NPC and its concrete C50 Hazard death.

A separate priest cannot keep touching a retained Pegasus through an air-to-
ground move. This fixture uses a real original NPC's self-contact instead;
companion source/preflight coverage remains in the addressed unit tests.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import Constant, commit, finish_turn, start_attack, strike
from tests.support.portal_mounts import mounted_portal_scene
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from tests.support.talent_sources import free_talent
from towr.domain.talent_catalog import TalentId
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_hazard_models import HazardNpcDefeatSource, MorrHazardProfileWound
from towr.domain.faith_portal_forced_models import (
    PortalForcedHazardFact, PortalForcedHazardKind, PortalForcedPhase, PortalForcedRouteOutcome,
)
from towr.domain.faith_portal_scene_models import PortalActorSideFact, PortalRouteFact, PortalRouteRelation
from towr.domain.faith_scene_models import FaithConsciousnessFact, FaithCreatureFact
from towr.domain.faith_undead_prayer_models import FaithUndeadCreatureFact, PortalSide, UndeadMind
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_combat_equipment_models import PcItemLocation, PcWeaponItem
from towr.domain.pc_battlefield_models import PcAirspaceSpec, battlefield_is_midair, build_pc_battlefield
from towr.domain.pc_faith_movement_models import PcFaithFreeMoveRequest
from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof
from towr.domain.pc_falling_models import (
    PcFallingProof, expected_pc_falling_request, falling_hazard_request, falling_profile_disposition,
)
from towr.domain.pc_melee_models import PcMeleeWeapon, PcWeaponHand
from towr.domain.pc_melee_result_models import (
    PcAttackProof, PcMeleeStep, pc_melee_action_id, pc_melee_action_declaration,
    pc_melee_round_participants, prepare_pc_melee_state,
)
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer, execute_pc_morr_prayer
from towr.domain.pc_mount_models import CombatMount, RiderKind, expected_pc_dismount
from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
from towr.domain.pc_portal_forced_movement_models import (
    execute_pc_portal_forced_movement, expected_pc_portal_forced_movement,
)
from towr.domain.pc_portal_manoeuvre_models import build_pc_portal_manoeuvre, execute_pc_portal_manoeuvre
from towr.domain.pc_portal_prayer_models import (
    build_pc_portal_movement, execute_pc_portal_movement, prepare_pc_portal_effect,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionSlotRequest, CombatRoundAdvanceRequest, CombatTurnStartRequest, ManoeuvreKind,
)
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.domain.weapon_catalog import WeaponKind
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import advance_combat_round, reserve_combat_action_slot, start_combat_turn


def self_protected_profile_fall_source(*, repeated=False):
    source = mounted_portal_scene(mount=CombatMount.PEGASUS, mind=None)
    member = source.party[0]
    # The rider's actual held Staff is the stronger Attack. The ridden
    # Pegasus confers its real Charge->Prone Ability to that rider attack.
    member = replace(member, pc=replace(member.pc, weapon=PcMeleeWeapon.STAFF,
        weapon_skill=5, melee=6, strength=3, brawn=None),
        initial_weapon_hand=PcWeaponHand.LEFT,
        combat_equipment=(PcWeaponItem('actual:rider-staff', PcMeleeWeapon.STAFF,
            PcItemLocation.HELD, PcWeaponHand.LEFT),),
        talents=(*member.talents,free_talent(TalentId.ACROBATIC)),
        defeat_decisions=tuple(replace(row, disposition=NpcDefeatDisposition.KNOCKED_OUT)
            for row in member.defeat_decisions))
    original = npc()
    creature = replace(original, toughness=8, mount=CombatMount.PEGASUS, rider_kind=RiderKind.HUMAN,
        weapons=tuple(replace(item, initial_location=WeaponItemLocation.CARRIED, initial_grip=None)
            for item in original.weapons), talents=(*faith_talents(2, deity=DeityId.MORR),free_talent(TalentId.ACROBATIC)),
        talent_facts=member.talent_facts, faith=FaithBattleSource('gm:profile-self-morr', True, 0),
        reason=3, willpower=4, endurance=4,brawn=2)
    context = source.battlefield.faith_context
    spec = replace(source.battlefield, initial_range=RangedWeaponRange.MEDIUM, airspace=PcAirspaceSpec(2, True))
    field = build_pc_battlefield(spec, source.pc_activation_order, source.npc_activation_order, source.facts.zone_id)
    caster_ground = field.spatial.placement_for('pc').zone_id
    ground = field.spatial.placement_for('minion1').zone_id
    air = next(zone for zone, below in field.air_to_ground if below == ground)
    offer = context.portal_scene.boundaries[0]
    shape = replace(offer.shape, zone_ids=(caster_ground, ground))
    approach = PortalRouteFact('actual:self-priest-ground-approach', 'gm:ground-approach',
        caster_ground, ground, PortalRouteRelation.CLEAR)
    upward = PortalRouteFact('actual:self-priest-up', 'gm:up', ground, air, PortalRouteRelation.CLEAR)
    downward = PortalRouteFact('actual:self-priest-fall', 'gm:down', air, ground,
        PortalRouteRelation.CROSSING, ground, PortalSide.FIRST, PortalSide.SECOND, 1)
    safe = PortalRouteFact('actual:self-priest-alternate', 'gm:alternate', air, ground, PortalRouteRelation.CLEAR)
    hazard = PortalForcedHazardFact('actual:self-priest-collision', 'gm:collision',
        PortalForcedHazardKind.ENVIRONMENTAL, 1, not repeated,
        (Condition.STAGGERED, Condition.BLINDED) if repeated else (),
        profile_defeat_disposition=NpcDefeatDisposition.KILLED)
    fallback = PortalForcedRouteOutcome('actual:self-priest-fallback', 'gm:fall-outcome',
        offer.shape.boundary_id, downward.id, PortalForcedPhase.FALL, air, (ground,), (safe.id,), hazard)
    portal = replace(context.portal_scene, boundaries=(replace(offer, shape=shape,
        routes=(approach, upward, downward, safe)),),
        undead_minds=(FaithUndeadCreatureFact('gm:self-priest-undead', 'minion1', UndeadMind.SENTIENT),),
        initial_sides=(*context.portal_scene.initial_sides,
            PortalActorSideFact('actual:self-priest-side', 'gm:side', offer.shape.boundary_id,
                'minion1', ground, PortalSide.FIRST)), forced_outcomes=(fallback,))
    context = replace(context, portal_scene=portal,
        consciousness=(*context.consciousness, FaithConsciousnessFact('gm:self-priest-awake', 'minion1', True)),
        creatures=(FaithCreatureFact('pc', False), FaithCreatureFact('minion1', True)))
    return replace(source, party=(member,), enemies=(creature.participant('minion1'),), max_rounds=2,
        facts=replace(source.facts, all_opponents_close=False),
        battlefield=replace(spec, faith_context=context))


def actual_takeoff(state, actor):
    ground = state.battlefield.spatial.placement_for(actor).zone_id
    air = next(zone for zone, below in state.battlefield.air_to_ground if below == ground)
    intent = PcFaithFreeMoveRequest(pc_melee_action_id(state, actor) + ':faith:free-move',
        state, actor, (air,))
    proof = execute_pc_portal_movement(build_pc_portal_movement(state, intent), SequenceRandom(()))
    return PcMeleeStep(state, proof).state


def native_profile_hazard_before(*, repeated=False):
    """Independent genuine two-round prefix; no snapshots or receipt rebasing."""
    checks = TestCase()
    initial = prepare_pc_melee_state(self_protected_profile_fall_source(repeated=repeated))
    paid = execute_pc_prayer_action(build_pc_prayer_action(initial, 'pc', PrayerId.PORTALS_THRESHOLD,
        ('actual:mounted-line',)))
    state = PcMeleeStep(initial, PcPrayerEffectProof(paid, prepare_pc_portal_effect(initial, paid))).state
    state = finish_turn(state)
    prayer = execute_pc_morr_prayer(build_pc_morr_prayer(state, 'minion1', 'minion1'))
    state = PcMeleeStep(state, prayer).state
    state = finish_turn(actual_takeoff(state, 'minion1'))
    state = commit(state, advance_combat_round(CombatRoundAdvanceRequest(state.source.id + ':r1:advance',
        state.round_state, pc_melee_round_participants(state))))
    state = commit(state, start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state, 'pc') + ':start', state.round_state, 'pc')))
    return initial, finish_native_profile_hazard_before(state)


def finish_native_profile_hazard_before(state):
    """Continue the same genuine own turn through its remaining native steps."""
    checks=TestCase()
    target_air = state.battlefield.spatial.placement_for('minion1').zone_id
    target_ground = next(below for zone, below in state.battlefield.air_to_ground if zone == target_air)
    approach = PcFaithFreeMoveRequest(pc_melee_action_id(state, 'pc') + ':faith:free-move',
        state, 'pc', (target_ground,))
    state = PcMeleeStep(state, execute_pc_portal_movement(
        build_pc_portal_movement(state, approach), SequenceRandom(()))).state
    state = commit(state, reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(state, 'pc') + ':reserve', state.round_state, 'pc',
        pc_melee_action_declaration(state), ActionSlotGrant.STANDARD)))
    checks.assertIs(state.round_state.active_turn.action_slots[-1].declaration.manoeuvre, ManoeuvreKind.CHARGE)
    charge = execute_pc_portal_manoeuvre(build_pc_portal_manoeuvre(state), SequenceRandom(()), _Decisions())
    checks.assertIsNotNone(charge.charge_movement)
    state = PcMeleeStep(state, charge).state
    # The real engine builds the complete rider-weapon Attack receipt. Its
    # genuine ridden Pegasus supplies Charge->Prone, not a mount Attack mode.
    attack = resolve_reserved_pc_step(state, Constant(1), _Decisions())
    checks.assertIs(type(attack), PcAttackProof)
    checks.assertIsNone(attack.mount_attack)
    checks.assertFalse(attack.weapon_intent.mount_attack)
    checks.assertIsNotNone(attack.weapon_intent.attack_use)
    checks.assertIs(attack.weapon_intent.attack_use.primary.kind, WeaponKind.STAFF)
    checks.assertEqual(attack.weapon_intent.attack_use.inventory, state.participant('pc').weapon_inventory)
    checks.assertEqual(attack.request.charge_movement, charge.charge_movement)
    state = commit(state, attack)
    checks.assertEqual(pc_actor_injury(state, 'minion1').wounds, 0)
    checks.assertTrue(pc_actor_injury(state, 'minion1').conditions.has(Condition.PRONE))
    dismount = expected_pc_dismount(state)
    checks.assertEqual(dismount.actor_id, 'minion1')
    state = commit(state, dismount)
    checks.assertIsNone(expected_pc_mount_retention(state))
    movement = execute_pc_portal_forced_movement(expected_pc_portal_forced_movement(state), Constant(10))
    state = PcMeleeStep(state, movement).state
    checks.assertTrue(movement.segments[0].blocked)
    checks.assertFalse(battlefield_is_midair(state.battlefield, 'minion1'))
    return state


class HazardProfileMortalityNativeTests(TestCase):
    def test_real_forced_hazard_kills_only_after_self_morr_contact_breaks(self):
        initial, before = native_profile_hazard_before()
        ledger = next(row for row in before.morr_protections if row.target_id == 'minion1')
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)
        self.assertEqual(ledger.pending_causes, ())
        request = expected_pc_falling_request(before)
        movement = request.forced_movement
        test = resolve_test(request.avoidance_test, Constant(10))
        result = resolve_hazard(falling_hazard_request(request, test), SequenceRandom(()))
        disposition = falling_profile_disposition(before, 'minion1', result, request=request)
        self.assertIs(disposition, NpcDefeatDisposition.KILLED)
        proof = PcFallingProof(request, test, result, npc_disposition=disposition)
        after = commit(before, proof)
        ledger = next(row for row in after.morr_protections if row.target_id == 'minion1')
        receipt, = (row for row in ledger.entries if type(row) is MorrHazardProfileWound)
        self.assertIs(receipt.source, before)
        self.assertIs(receipt.proof, proof)
        self.assertEqual(receipt.request.target_id, 'minion1')
        self.assertEqual(receipt.source_id, request.id + ':wound')
        self.assertIs(receipt.hazard, movement.outcome.hazard)
        self.assertTrue(receipt.fatal)
        index = next(index for index, row in enumerate(after.history)
            if type(row) is PcFallingProof and row.request.id == request.id)
        with self.assertRaises(ValueError):
            HazardNpcDefeatSource(after, index, 'minion1')
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes), 1)
        self.assertEqual(ledger.pending_causes[0].cause_key, receipt.cause_key)
        self.assertEqual(pc_actor_injury(after, 'minion1').wounds, 1)
        self.assertEqual(sum(type(row) is PcAttackProof for row in after.history),
            sum(type(row) is PcAttackProof for row in before.history))
        self.assertEqual(after.participant('pc').fate, before.participant('pc').fate)
        with self.assertRaises((TypeError, ValueError)):
            replace(receipt, source=initial)
        with self.assertRaises((TypeError, ValueError)):
            commit(after, proof)
        release = PcFaithGmConsciousnessProof(
            FaithConsciousnessFact('gm:self-priest-now-unconscious','minion1',False),
            after.source.battlefield.faith_context.gm_confirmation_id,len(after.history))
        ended = PcMeleeStep(after, release).state
        final = next(row for row in ended.morr_protections if row.target_id == 'minion1')
        self.assertTrue(final.dead)
        self.assertFalse(final.current_contact.active)
        self.assertEqual(pc_actor_injury(ended, 'minion1').wounds, 1)
        with self.assertRaises((TypeError, ValueError)):
            PcMeleeStep(ended, release)
