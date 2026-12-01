"""Actual paid Manoeuvres, achieved Portal prefixes, ordinary Tests and slots."""
from dataclasses import replace
from unittest import TestCase

from tests.support.portal_manoeuvre_scenarios import paid_portal_manoeuvre_scene
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,Constant
from towr.domain.condition_models import Condition
from towr.domain.faith_undead_prayer_models import UndeadMind
from towr.domain.pc_melee_result_models import PcMeleeStep,pc_melee_action_id,pc_melee_action_declaration
from towr.domain.pc_portal_manoeuvre_models import build_pc_portal_manoeuvre,execute_pc_portal_manoeuvre,pc_portal_current_charge
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant,ManoeuvreKind
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
from towr.engine.pc_melee_runner import _Decisions


class NoRoll:
    def randint(self,*args):raise AssertionError('this phase must complete or reject before RNG')


class PortalManoeuvreTests(TestCase):
    def test_mindless_charge_refusal_keeps_position_and_pays_one_real_action_without_stagger(self):
        before=start_attack(finish_turn(paid_portal_manoeuvre_scene(mind=UndeadMind.MINDLESS)))
        request=build_pc_portal_manoeuvre(before)
        self.assertIs(request.intent.round_state.active_turn.action_slots[0].declaration.manoeuvre,ManoeuvreKind.CHARGE)
        proof=execute_pc_portal_manoeuvre(request,NoRoll(),_Decisions())
        after=PcMeleeStep(before,proof).state
        self.assertTrue(proof.segments[0].blocked)
        self.assertEqual(proof.traversed_zone_ids,())
        self.assertEqual(after.battlefield.spatial.placement_for('minion1'),before.battlefield.spatial.placement_for('minion1'))
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)
        self.assertIsNone(proof.charge_movement)
        self.assertFalse(after.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(proof.fate_spends,())
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(after,proof)
        with self.assertRaises(ValueError):build_pc_portal_manoeuvre(after)

    def test_pc_full_charge_uses_actual_opposition_and_keeps_the_ordinary_attack_slot(self):
        from tests.helpers import SequenceRandom
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.pc_portal_prayer_models import PcPortalLocalMoveIntent,build_pc_portal_movement,execute_pc_portal_movement
        from towr.domain.faith_undead_prayer_models import PortalSide
        before=finish_turn(paid_portal_manoeuvre_scene(mover='pc',distance=RangedWeaponRange.LONG))
        before=commit(before,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(before,'pc')+':start',before.round_state,'pc')))
        origin=before.battlefield.spatial.placement_for('pc').zone_id
        local=PcPortalLocalMoveIntent(pc_melee_action_id(before,'pc')+':portal-move:'+str(len(before.history))+':local',
            'pc','actual:manoeuvre-line',origin,PortalSide.FIRST,PortalSide.SECOND)
        crossed=execute_pc_portal_movement(build_pc_portal_movement(before,local),SequenceRandom([1]*3+[10]*3),_Decisions())
        before=PcMeleeStep(before,crossed).state
        self.assertTrue(before.participant('pc').injury.conditions.has(Condition.DRAINED))
        before=commit(before,reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(before,'pc')+':reserve',
            before.round_state,'pc',pc_melee_action_declaration(before),ActionSlotGrant.STANDARD)))
        request=build_pc_portal_manoeuvre(before)
        proof=execute_pc_portal_manoeuvre(request,SequenceRandom([1]*6+[10]*3),_Decisions())
        after=PcMeleeStep(before,proof).state
        self.assertFalse(proof.segments[0].blocked)
        self.assertIsNotNone(pc_portal_current_charge(after,'pc'))
        self.assertEqual(len(proof.athletics_fates),1)
        self.assertTrue(proof.request.intent.actor_conditions.has(Condition.DRAINED))
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertFalse(after.round_state.active_turn.action_slots[0].closed)
        strike=resolve_reserved_pc_step(after,Constant(10),_Decisions())
        self.assertIs(type(strike),PcAttackProof)
        ended=commit(after,strike)
        self.assertTrue(ended.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(strike.request.charge_movement,proof.charge_movement)
        self.assertEqual(len(ended.round_state.active_turn.action_slots),1)

    def test_ranged_run_clear_base_then_actual_extension_ward_keeps_ordered_caster_fate(self):
        from towr.domain.pc_battlefield_movement_models import expected_pc_action_positioning
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move
        from towr.domain.pc_portal_prayer_models import build_pc_portal_movement,execute_pc_portal_movement
        before=paid_portal_manoeuvre_scene(distance=RangedWeaponRange.EXTREME,shooting=True,configured=True)
        origin=before.battlefield.spatial.placement_for('pc').zone_id
        away=next(zone for zone in before.battlefield.spatial.graph.adjacent_zone_ids(origin) if zone.endswith(':-1'))
        step=build_pc_faith_free_move(before,'pc',(away,))
        clear=execute_pc_portal_movement(build_pc_portal_movement(before,step),NoRoll(),_Decisions())
        before=finish_turn(PcMeleeStep(before,clear).state)
        actor='minion1'
        before=commit(before,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(before,actor)+':start',before.round_state,actor)))
        positioning=expected_pc_action_positioning(before)
        self.assertIsNotNone(positioning)
        before=commit(before,positioning)
        before=commit(before,reserve_combat_action_slot(CombatActionSlotRequest(pc_melee_action_id(before,actor)+':reserve',
            before.round_state,actor,pc_melee_action_declaration(before),ActionSlotGrant.STANDARD)))
        request=build_pc_portal_manoeuvre(before)
        self.assertIs(request.intent.round_state.active_turn.action_slots[0].declaration.manoeuvre,ManoeuvreKind.RUN)
        # Constant successful Athletics and creature WP; the caster's failures
        # and Glorious choice are supplied by the actual shared Test owner.
        class Dice:
            def __init__(self):self.count=0
            def randint(self,low,high):
                self.count+=1
                return 1 if self.count<=4 else 10
        proof=execute_pc_portal_manoeuvre(request,Dice(),_Decisions())
        self.assertEqual(len(proof.segments),2)
        self.assertEqual(proof.segments[0].crossings,())
        self.assertEqual(len(proof.athletics_fates),1)
        self.assertTrue(proof.athletics_fates[0].result.succeeded)
        self.assertGreater(len(proof.segments[1].crossings),0)
        after=PcMeleeStep(before,proof).state
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)
        self.assertEqual(len(proof.fate_spends),1)
        self.assertEqual(after.participant('pc').fate,proof.fate_spends[0].state)
        self.assertEqual(proof.fate_spends[0].previous_state,before.participant('pc').fate)
        self.assertTrue(after.enemy(actor).state.injury.conditions.has(Condition.DRAINED))
        for segment in proof.segments:
            self.assertEqual(segment.request.plan.actor_id,actor)
        # A separate deterministic branch shares the genuine prefix. Failed
        # Athletics retains its base move and own Staggered, with no ward WP
        # Test or imaginary second movement.
        failed=execute_pc_portal_manoeuvre(request,Constant(10),_Decisions())
        failed_after=PcMeleeStep(before,failed).state
        self.assertEqual(len(failed.segments),1)
        self.assertFalse(failed.athletics_fates[0].result.succeeded)
        self.assertTrue(failed_after.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(failed.fate_spends,())
        from copy import deepcopy
        bad=deepcopy(proof.segments[0])
        bad.updates.clear()
        with self.assertRaises((ValueError,TypeError)):
            replace(proof,segments=(bad,*proof.segments[1:]))

    def test_careful_crossing_keeps_its_paid_action_and_free_movement_without_a_terrain_roll(self):
        from tests.helpers import SequenceRandom
        from towr.domain.pc_terrain_models import expected_pc_terrain_traversal
        before=start_attack(finish_turn(paid_portal_manoeuvre_scene(mover='pc',careful=True)))
        request=build_pc_portal_manoeuvre(before)
        self.assertIs(request.intent.round_state.active_turn.action_slots[0].declaration.manoeuvre,ManoeuvreKind.MOVE_CAREFULLY)
        proof=execute_pc_portal_manoeuvre(request,SequenceRandom([1]*3+[10]*3),_Decisions())
        after=PcMeleeStep(before,proof).state
        self.assertTrue(proof.terrain_is_careful)
        self.assertIn('pc',after.battlefield.spatial.free_move_used_entity_ids)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertIsNone(expected_pc_terrain_traversal(after))

    def test_actual_self_broken_refusal_cannot_retry_or_recover_in_the_enemy_zone(self):
        from tests.support.portal_manoeuvre_scenarios import actual_self_broken_portal_phase
        from towr.domain.pc_broken_battlefield_models import pc_broken_turn_blocked,pc_broken_standard_recover_selected
        from towr.domain.pc_portal_manoeuvre_models import pc_portal_manoeuvre_pending
        before=actual_self_broken_portal_phase()
        self.assertTrue(before.participant('pc').injury.conditions.has(Condition.BROKEN))
        request=build_pc_portal_manoeuvre(before)
        proof=execute_pc_portal_manoeuvre(request,Constant(10),_Decisions())
        after=PcMeleeStep(before,proof).state
        self.assertTrue(proof.segments[0].blocked)
        self.assertTrue(pc_broken_turn_blocked(after))
        self.assertFalse(pc_broken_standard_recover_selected(after))
        self.assertFalse(pc_portal_manoeuvre_pending(after))
        self.assertEqual(after.battlefield.spatial.placement_for('pc'),before.battlefield.spatial.placement_for('pc'))
        self.assertEqual(after.round_state,before.round_state)
