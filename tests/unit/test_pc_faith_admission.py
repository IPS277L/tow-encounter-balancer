"""Pure per-operation DAG admission, not a persistent trusted-state flag."""
from dataclasses import dataclass,replace
from unittest import TestCase
import gc
import weakref

from towr.domain._pc_faith_admission import faith_admission_scope,admit_source_once


@dataclass(frozen=True)
class Node:
    value:int
    children:tuple=()


class FaithAdmissionTests(TestCase):
    def test_shared_immutable_ancestor_is_fully_checked_once_per_operation(self):
        leaf=Node(1);root=Node(2,(leaf,leaf));counts={}
        def validate(node):
            counts[id(node)]=counts.get(id(node),0)+1
            for child in node.children:admit_source_once(child,validate)
        for expected in (1,2):
            with faith_admission_scope():
                admit_source_once(root,validate)
                admit_source_once(root,validate)
                self.assertEqual(counts[id(root)],expected)
                self.assertEqual(counts[id(leaf)],expected)

    def test_equal_but_distinct_sources_are_not_an_identity_cache_hit(self):
        first=Node(1);second=replace(first);calls=[]
        with faith_admission_scope():
            admit_source_once(first,lambda node:calls.append(id(node)))
            admit_source_once(second,lambda node:calls.append(id(node)))
        self.assertEqual(calls,[id(first),id(second)])

    def test_failed_checks_are_not_cached_or_left_in_progress(self):
        node=Node(-1);calls=[]
        def reject(value):
            calls.append(value.value)
            raise ValueError('invalid source')
        with faith_admission_scope():
            for _ in range(2):
                with self.assertRaisesRegex(ValueError,'invalid source'):admit_source_once(node,reject)
        self.assertEqual(calls,[-1,-1])

    def test_a_real_cycle_is_rejected_without_recursion_or_a_trusted_flag(self):
        node=Node(1)
        object.__setattr__(node,'children',(node,))
        def validate(value):
            for child in value.children:admit_source_once(child,validate)
        with faith_admission_scope(),self.assertRaisesRegex(ValueError,'cycle'):
            admit_source_once(node,validate)
        with faith_admission_scope():admit_source_once(Node(2),validate)

    def test_nested_scopes_share_only_the_current_operation(self):
        node=Node(1);calls=[]
        with faith_admission_scope():
            admit_source_once(node,lambda row:calls.append(row.value))
            with faith_admission_scope():admit_source_once(node,lambda row:calls.append(row.value))
        admit_source_once(node,lambda row:calls.append(row.value))
        self.assertEqual(calls,[1,1])

    def test_ordinary_nonfaith_context_keeps_unconditional_checks(self):
        @dataclass(frozen=True)
        class OrdinaryContext:
            faith_actors:tuple=()
            morr_protections:tuple=()
            faith_combat_steps:tuple=()
        node=Node(1);calls=[]
        with faith_admission_scope(OrdinaryContext()):
            for _ in range(2):admit_source_once(node,lambda row:calls.append(row.value))
        self.assertEqual(calls,[1,1])

    def test_objects_are_retained_during_the_operation_and_released_afterwards(self):
        node=Node(1);reference=weakref.ref(node)
        with faith_admission_scope():
            admit_source_once(node,lambda row:None)
            del node
            gc.collect()
            self.assertIsNotNone(reference())
        gc.collect()
        self.assertIsNone(reference())

    def test_later_public_admission_detects_mutation_of_the_same_native_object(self):
        from copy import deepcopy
        from tests.unit.test_pc_prayer_action import description
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,validate_pc_melee_state_source
        state=deepcopy(prepare_pc_melee_state(description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE)))
        validate_pc_melee_state_source(state)
        object.__setattr__(state.party[0].injury,'dead',1)
        with self.assertRaises((TypeError,ValueError)):validate_pc_melee_state_source(state)

