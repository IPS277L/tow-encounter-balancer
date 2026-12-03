"""The current native proof boundary is closed over existing ordinary rules."""
from typing import get_args
from unittest import TestCase

from towr.domain.pc_faith_combat_models import faith_combat_proof_types
from towr.domain.pc_faith_journal_models import FAITH_NATIVE_PROOFS
from towr.domain.pc_faith_ordinary_models import faith_ordinary_proof_id
from towr.domain.pc_melee_result_models import PcMeleeProof


class FaithOrdinaryAdmissionTests(TestCase):
    def test_existing_native_continuations_never_fall_through_the_public_faith_gate(self):
        admitted=(*faith_combat_proof_types(),*FAITH_NATIVE_PROOFS)
        missing=tuple(proof.__name__ for proof in get_args(PcMeleeProof) if proof not in admitted)
        self.assertEqual(missing,())
        self.assertEqual(len(faith_combat_proof_types()),len(set(faith_combat_proof_types())))

    def test_unknown_receipts_have_no_generic_identity_fallback(self):
        with self.assertRaises(TypeError):faith_ordinary_proof_id(object(),None)
