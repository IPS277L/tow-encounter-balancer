"""Paid Martyr, real hostile Casting and the recipient's native lifecycle."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_martyr_native import scene as patient_scene
from tests.integration.test_pc_morr_combat import Constant, commit, finish_turn, start_attack, strike
from tests.integration.test_c26_npc_magic_native import mage
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_magic_models import (
    PcMagicCleanupProof, build_pc_casting_request, complete_pc_casting,
    guarded_casting_test, build_magic_effect,
)
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_martyr_models import execute_pc_martyr_wound, PcMartyrReturnProof
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_melee_result_models import (
    PcMeleeStep, PcWoundCompletionProof, PcFateDecline, prepare_pc_melee_state,
    build_pc_wound_completion,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.rules.test_resolution import resolve_test
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def magic_source():
    source = patient_scene()
    hostile = mage()
    hostile = replace(hostile, wizard=replace(hostile.wizard, memorised_spells=(PcSpellId.FIRE_BREATH,)))
    return replace(source, enemies=(hostile.participant('minion1'),))


class PcMartyrMagicNativeTests(TestCase):
    def test_paid_martyr_preserves_real_spell_and_original_patient_through_return(self):
        state = prepare_pc_melee_state(magic_source())
        action = execute_pc_prayer_action(build_pc_prayer_action(state, 'pc', PrayerId.MARTYR, ('patient',)))
        state = PcMeleeStep(state, PcPrayerEffectProof(action, prepare_pc_martyr(state, action))).state
        state = strike(start_attack(finish_turn(state)), attacker_value=10)
        while state.pending:
            state = commit(state, resolve_pending_pc_step(state, Constant(1), _Decisions()))
        state = start_attack(finish_turn(state))
        request = build_pc_casting_request(state)
        test = resolve_test(guarded_casting_test(request.casting_request), Constant(1))
        casting = complete_pc_casting(state, test, None, None)
        state = commit(state, casting)
        self.assertEqual(tuple(row.target_id for row in casting.targets.targets), ('patient', 'pc'))
        task = state.magic_pending.tasks[0]
        remaining = state.magic_pending.tasks[1:]
        self.assertEqual(tuple(row.target_id for row in remaining), ('pc',))
        original = state.participant('patient')
        effect = build_magic_effect(state, SequenceRandom(()))
        self.assertIs(type(effect.result), DeferredCharacterWound)
        self.assertEqual(effect.task.id, casting.targets.follow_ups[0].resolution_id)
        state = commit(state, effect)
        self.assertEqual(state.participant('patient'), original)
        self.assertIsNone(state.pending_wound)
        self.assertEqual(state.pending, (effect.result,))
        self.assertEqual(state.magic_pending.tasks, remaining)
        self.assertEqual(state.pending_actor_id, 'patient')
        transfer = execute_pc_martyr_wound(state, SequenceRandom((1,)), _Decisions())
        self.assertEqual(transfer.target_id, 'pc')
        state = PcMeleeStep(state, transfer).state
        self.assertEqual(state.participant('patient'), original)
        self.assertEqual(state.pending_actor_id, 'pc')
        completion = complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline = PcFateDecline('pc', state.pending_wound.request_id, 'wound',
            state.source.participant('pc').fate_policy)
        state = commit(state, PcWoundCompletionProof(completion, decline))
        returned = PcMartyrReturnProof(state, transfer.id)
        self.assertIsNone(returned.hazard_completion)
        state = PcMeleeStep(state, returned).state
        self.assertEqual(state.participant('patient'), original)
        self.assertEqual(state.participant('patient').injury.wounds, ())
        self.assertEqual(len(state.participant('pc').daily_wounds.receipts), 1)
        self.assertTrue(state.participant('pc').injury.wounds[0].effect_resolved)
        self.assertEqual(state.pending, ())
        self.assertIsNone(state.pending_actor_id)
        self.assertEqual(sum(getattr(row, 'task', None) == task for row in state.history), 1)
        self.assertEqual(state.magic_pending.tasks, remaining)
        second = build_magic_effect(state, SequenceRandom((1, 1)))
        self.assertEqual(second.task, remaining[0])
        state = commit(state, second)
        self.assertEqual(state.participant('patient'), original)
        self.assertEqual(state.pending_actor_id, 'pc')
        completion = complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline = PcFateDecline('pc', state.pending_wound.request_id, 'wound',
            state.source.participant('pc').fate_policy)
        state = commit(state, PcWoundCompletionProof(completion, decline))
        self.assertEqual(len(state.participant('pc').daily_wounds.receipts), 2)
        self.assertEqual(state.magic_pending.tasks, ())
        state = commit(state, PcMagicCleanupProof(state.magic_pending.source_id))
        self.assertIsNone(state.magic_pending)
        with self.assertRaises((TypeError, ValueError)):
            PcMeleeStep(state, returned)
