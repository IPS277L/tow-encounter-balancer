"""Pure advice may reuse an audit; construction and the next call never do."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_tactics_fixtures import automatic_source, tactical_snapshot
from towr.domain import pc_actor_models as actors
from towr.domain.pc_companion_models import _readmit_npc_snapshot
from towr.domain.pc_tactical_models import select_pc_tactic
from towr.domain.talent_actor_models import npc_definition_acquired_talents
from towr.domain.turn_models import CombatSide


class PcActorQueryAdmissionTests(TestCase):
    def setUp(self):
        self.state = tactical_snapshot(automatic_source())
        self.actor = self.state.source.npc_activation_order[0]

    def query(self):
        actors.pc_actor_side(self.state, self.actor)
        return actors.pc_actor_injury(self.state, self.actor)

    def test_default_queries_readmit_every_time(self):
        with patch.object(actors, '_readmit_npc_snapshot', wraps=_readmit_npc_snapshot) as audit:
            self.query()
        self.assertEqual(audit.call_count, 4)

    def test_turn_order_reuses_each_snapshot_only_during_one_walk(self):
        with patch.object(actors, '_readmit_npc_snapshot', wraps=_readmit_npc_snapshot) as audit:
            self.assertIn(self.actor, actors.pc_active_actor_ids(self.state))
            seen = [id(call.args[0]) for call in audit.call_args_list]
            self.assertTrue(seen)
            self.assertEqual(len(seen), len(set(seen)))
        object.__setattr__(self.state.enemy(self.actor).state, 'side', True)
        with self.assertRaises(TypeError):
            actors.pc_active_actor_ids(self.state)

    def test_one_pure_calculation_audits_actual_snapshot_once(self):
        operation = actors._actor_query_operation(self.query)
        with patch.object(actors, '_readmit_npc_snapshot', wraps=_readmit_npc_snapshot) as audit:
            operation()
            self.assertEqual(audit.call_count, 2)
            operation()
        self.assertEqual(audit.call_count, 4)

    def test_next_calculation_rejects_poisoned_nested_source(self):
        operation = actors._actor_query_operation(self.query)
        operation()
        snapshot = self.state.enemy(self.actor)
        object.__setattr__(snapshot.state, 'side', True)
        with self.assertRaises(TypeError):
            operation()

    def test_new_snapshot_identity_requires_new_admission(self):
        snapshot = self.state.enemy(self.actor)
        changed = replace(snapshot, state=replace(snapshot.state))
        @actors._actor_query_operation
        def operation():
            actors._readmit_actor_snapshot(snapshot)
            actors._readmit_actor_snapshot(changed)
            actors._readmit_actor_snapshot(snapshot)
        with patch.object(actors, '_readmit_npc_snapshot', wraps=_readmit_npc_snapshot) as audit:
            operation()
        self.assertEqual(audit.call_count, 2)

    def test_source_side_binding_remains_outside_reused_snapshot_audit(self):
        state = deepcopy(self.state)
        snapshot = state.enemy(self.actor)
        # A separate, valid source record can never change the actual side.
        source = replace(snapshot, state=replace(snapshot.state, side=CombatSide.PLAYERS_AND_ALLIES))
        @actors._actor_query_operation
        def operation():
            actors._readmit_actor_snapshot(source)
            with patch.object(type(state), 'enemy', return_value=source):
                actors.pc_actor_side(state, self.actor)
        with self.assertRaisesRegex(ValueError, 'source side'):
            operation()

    def test_exception_does_not_leave_an_admitted_context(self):
        @actors._actor_query_operation
        def operation():
            self.query()
            raise RuntimeError('stop pure calculation')
        with self.assertRaises(RuntimeError):
            operation()
        self.assertIsNone(actors._actor_query_admissions.get())
        with patch.object(actors, '_readmit_npc_snapshot', wraps=_readmit_npc_snapshot) as audit:
            self.query()
        self.assertEqual(audit.call_count, 4)

    def test_failed_admission_is_not_remembered(self):
        @actors._actor_query_operation
        def operation():
            for _ in range(2):
                with self.assertRaises(ValueError):
                    self.query()
        with patch.object(actors, '_readmit_npc_snapshot', side_effect=ValueError('invalid')) as audit:
            operation()
        self.assertEqual(audit.call_count, 2)

    def test_nested_pure_queries_share_only_the_current_calculation(self):
        inner = actors._actor_query_operation(self.query)
        @actors._actor_query_operation
        def outer():
            self.query()
            inner()
            self.query()
        with patch.object(actors, '_readmit_npc_snapshot', wraps=_readmit_npc_snapshot) as audit:
            outer()
        self.assertEqual(audit.call_count, 2)
        self.assertIsNone(actors._actor_query_admissions.get())

    def test_constructor_and_full_snapshot_admission_remain_cold(self):
        snapshot = self.state.enemy(self.actor)
        @actors._actor_query_operation
        def operation():
            self.query()
            # Full validators must reject even a source poisoned in this scope.
            object.__setattr__(snapshot.definition.resilience, 'toughness', True)
            with self.assertRaises((TypeError, ValueError)):
                _readmit_npc_snapshot(snapshot)
        operation()

    def test_talent_query_reuses_successful_audit_only_within_operation(self):
        definition = self.state.enemy(self.actor).definition
        @actors._actor_query_operation
        def operation():
            self.query()
            return npc_definition_acquired_talents(definition)
        with patch.object(actors, 'replace', wraps=replace) as readmit:
            self.assertEqual(operation(), definition.talents)
            self.assertEqual(readmit.call_count, 0)
            npc_definition_acquired_talents(definition)
        self.assertEqual(readmit.call_count, 1)

    def test_threads_do_not_inherit_active_admissions(self):
        @actors._actor_query_operation
        def operation():
            self.query()
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertIsNone(pool.submit(actors._actor_query_admissions.get).result())
        operation()

    def test_retained_companion_queries_reuse_audit_and_check_next_call(self):
        from tests.unit.test_pc_companion_actor_queries import prepared
        state = prepared()
        @actors._actor_query_operation
        def operation():
            actors.pc_actor_side(state, 'pc1:mount')
            return actors.pc_actor_injury(state, 'pc1:mount')
        with patch.object(actors, 'replace', wraps=replace) as readmit:
            operation()
        # Both rows of the full bank are admitted once, even for one actor.
        self.assertEqual(readmit.call_count, len(state.companions))
        object.__setattr__(state.companions[0].snapshot.state, 'side', True)
        with self.assertRaises(TypeError):
            operation()

    def test_companion_constructor_remains_unconditional_inside_query_scope(self):
        from tests.unit.test_pc_companion_actor_queries import companion
        row = companion('pc1', CombatSide.PLAYERS_AND_ALLIES)
        @actors._actor_query_operation
        def operation():
            actors._readmit_actor_companion(row)
            object.__setattr__(row.snapshot.state, 'side', True)
            with self.assertRaises(TypeError):
                replace(row)
        operation()

    def test_real_tactic_preserves_choice_without_operation_reuse(self):
        actual = select_pc_tactic(self.state)
        expected = select_pc_tactic.__wrapped__(self.state)
        self.assertEqual(actual, expected)
        self.assertIsNone(actors._actor_query_admissions.get())

    def test_repeated_choice_within_one_pure_transition_is_calculated_once(self):
        from towr.domain.pc_tactical_models import _calculate_pc_tactic
        @actors._actor_query_operation
        def operation():
            first = select_pc_tactic(self.state)
            self.assertIs(select_pc_tactic(self.state), first)
            return first
        with patch('towr.domain.pc_tactical_models._calculate_pc_tactic',
                wraps=_calculate_pc_tactic) as calculate:
            first = operation()
            self.assertEqual(calculate.call_count, 1)
            self.assertEqual(operation(), first)
        self.assertEqual(calculate.call_count, 2)
        self.assertIsNone(actors._actor_query_tactics.get())
