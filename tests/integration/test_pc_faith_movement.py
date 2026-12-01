"""Real native movement, paid Prayer and post-move contact observations."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_faith_journal import paid_step,judgement
from tests.integration.test_pc_initial_morr_prayer import source,allied_source
from towr.domain.faith_morr_contact_models import MorrContactBreakReason
from towr.domain.faith_observance_models import FaithObservanceKind
from towr.domain.pc_faith_models import fold_pc_faith_actors
from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.pc_faith_movement_models import build_pc_faith_free_move,execute_pc_faith_free_move
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_morr_observation_models import observe_pc_morr_context
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.pc_scene_feature_models import PcZoneFeatures


def route(state,actor):
    origin=state.battlefield.spatial.placement_for(actor).zone_id
    return (state.battlefield.spatial.graph.adjacent_zone_ids(origin)[0],)


def move(state,actor='pc'):
    return execute_pc_faith_free_move(build_pc_faith_free_move(state,actor,route(state,actor)))


class PcFaithMovementTests(TestCase):
    def test_actual_loss_of_consciousness_blocks_voluntary_movement_without_a_condition_proxy(self):
        state=paid_step().state
        observation=PcFaithGmConsciousnessProof(FaithConsciousnessFact('gm:unconscious','pc',False),
            state.source.battlefield.faith_context.gm_confirmation_id,len(state.history))
        unconscious=PcMeleeStep(state,observation).state
        from towr.domain.condition_models import Condition
        self.assertTrue(unconscious.participant('pc').injury.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(replace(unconscious.participant('pc'),injury=state.participant('pc').injury),
            state.participant('pc'))
        with self.assertRaisesRegex(ValueError,'explicit current consciousness'):
            move(unconscious)

    def test_paid_prayer_then_zone_move_spends_movement_and_breaks_real_contact(self):
        state=paid_step().state;before=deepcopy(state)
        proof=move(state);after=PcMeleeStep(state,proof).state
        self.assertEqual(state,before)
        self.assertEqual(after.history,(*state.history,proof))
        self.assertEqual(after.round_state,state.round_state)
        self.assertEqual(after.party,state.party)
        self.assertEqual(after.enemies,state.enemies)
        self.assertEqual(after.battlefield,proof.battlefield)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertEqual(battlefield_range(after.battlefield,'pc','minion1'),RangedWeaponRange.MEDIUM)
        contact=after.morr_protections[0].current_contact
        self.assertTrue(contact.physically_broken)
        self.assertFalse(contact.active)
        self.assertIn(MorrContactBreakReason.OUT_OF_CLOSE,contact.latest.break_reasons)
        self.assertEqual(contact.latest.battlefield,after.battlefield)
        self.assertEqual(contact.latest.contact_source_id,proof.id)
        expected=observe_pc_morr_context(state,proof,fold_pc_faith_actors(state.source,after.history))
        self.assertEqual(after.morr_protections,expected)

    def test_later_gm_observations_retain_actual_new_position_and_cannot_restore_contact(self):
        state=paid_step().state;moved=PcMeleeStep(state,move(state)).state
        suspended=PcMeleeStep(moved,judgement(moved,FaithObservanceKind.BREACH)).state
        restored=PcMeleeStep(suspended,judgement(suspended,FaithObservanceKind.AMENDS,'gm:amends')).state
        self.assertTrue(restored.faith_actors[0].observance.benefits_active)
        self.assertFalse(restored.morr_protections[0].current_contact.active)
        self.assertEqual(restored.morr_protections[0].current_contact.latest.battlefield,moved.battlefield)
        self.assertEqual(restored.battlefield,moved.battlefield)
        self.assertEqual(restored.round_state,state.round_state)

    def test_moving_self_protected_caster_does_not_invent_a_contact_break(self):
        initial=prepare_pc_melee_state(source())
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','pc'))
        state=PcMeleeStep(initial,paid).state
        after=PcMeleeStep(state,move(state)).state
        self.assertTrue(after.morr_protections[0].current_contact.active)
        self.assertEqual(after.morr_protections[0].current_contact.latest.battlefield,after.battlefield)

    def test_generated_profile_and_champion_allies_move_using_the_same_resource_and_contact_owner(self):
        for champion in (False,True):
            with self.subTest(champion=champion):
                initial=prepare_pc_melee_state(allied_source(champion=champion))
                paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'ally','pc'))
                state=PcMeleeStep(initial,paid).state
                after=PcMeleeStep(state,move(state,'ally')).state
                self.assertFalse(after.morr_protections[0].current_contact.active)
                self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('ally',))
                self.assertEqual(after.party,initial.party)
                self.assertEqual(after.enemies,initial.enemies)
                self.assertEqual(after.round_state,state.round_state)

    def test_second_move_stale_source_foreign_actor_and_arbitrary_identity_are_rejected(self):
        state=paid_step().state;proof=move(state);moved=PcMeleeStep(state,proof).state
        for operation in (lambda:move(moved),lambda:PcMeleeStep(moved,proof),
                lambda:build_pc_faith_free_move(state,'minion1',route(state,'minion1')),
                lambda:replace(proof.request,id='alias')):
            with self.assertRaises((ValueError,TypeError)):operation()

    def test_geometry_usage_and_condition_source_cannot_be_rewritten(self):
        state=paid_step().state;proof=move(state)
        forged=deepcopy(proof)
        object.__setattr__(forged.movement_result,'actor_id','minion1')
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,forged)
        with self.assertRaises((TypeError,ValueError)):
            replace(proof,battlefield=state.battlefield)
        with self.assertRaises((TypeError,ValueError)):
            replace(state,battlefield=proof.battlefield)
        with self.assertRaises((TypeError,ValueError)):
            execute_pc_faith_free_move(replace(proof.request,traversed_zone_ids=('foreign-zone',)))

    def test_actual_enemy_path_blockers_are_not_discarded_by_the_faith_component(self):
        description=source()
        description=replace(description,battlefield=replace(description.battlefield,enemy_zone_blocking=True))
        initial=prepare_pc_melee_state(description)
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','pc'))
        state=PcMeleeStep(initial,paid).state
        with self.assertRaisesRegex(ValueError,'path, airspace or binding restrictions'):
            move(state)

    def test_difficult_terrain_cannot_be_crossed_without_its_actual_test(self):
        description=source()
        description=replace(description,battlefield=replace(description.battlefield,
            zone_features=(PcZoneFeatures(-1,difficult_terrain=True),PcZoneFeatures(1,difficult_terrain=True))))
        initial=prepare_pc_melee_state(description)
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','pc'))
        state=PcMeleeStep(initial,paid).state
        moved=PcMeleeStep(state,move(state)).state
        from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
        self.assertIsNotNone(expected_pc_terrain_traversal(moved))
        with self.assertRaisesRegex(ValueError,'Difficult Terrain crossing'):
            PcMeleeStep(moved,judgement(moved,FaithObservanceKind.BREACH))

    def test_movement_retains_the_entire_actual_preceding_gm_prefix(self):
        state=paid_step().state
        suspended=PcMeleeStep(state,judgement(state,FaithObservanceKind.BREACH)).state
        proof=move(suspended)
        after=PcMeleeStep(suspended,proof).state
        self.assertEqual(proof.request.source.history,suspended.history)
        self.assertEqual(after.faith_actors,suspended.faith_actors)
        with self.assertRaises((TypeError,ValueError)):
            PcMeleeStep(state,proof)
