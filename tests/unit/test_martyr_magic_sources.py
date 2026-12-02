"""Actual paid Prayer and Magic sources at honest component boundaries.

Boundary is deliberately not a native frame. Casting requests, Tests, spell
effects and payments are real; no forged native history or transfer is used.
"""
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.talent_sources import paid_talent
from tests.unit.test_c26_magic_effects import Boundary, start
from tests.unit.test_faith_morr_shared_protection import body_ledger
from tests.unit.test_pc_prayer_action import description
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_wound_interception import NoRandom
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.injury_models import CharacterWoundRequest, ProfileWoundResult
from towr.domain.magic_models import MiscastTableEntryId
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_faith_casting_models import (
    faith_magic_wound_source, faith_magic_pending_actor, project_faith_casting_mortality,
)
from towr.domain.pc_magic_models import (
    PcMagicPending, PcMagicEffectProof, build_magic_effect, effect_replay_dice,
    project_pc_magic_step, build_pc_casting_request, complete_pc_casting,
    guarded_casting_test,
)
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind, pc_miscast_tasks
from towr.domain.pc_magic_source_models import PcWizardProfile, PcSpellId
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.resolution_models import StaggerImpactResult, TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatTurnEndRequest
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest,
    FixedCharacterWoundLifecycleCompletionResult,
)
from towr.rules.test_resolution import resolve_test
from towr.rules.turn_resolution import end_combat_turn
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle


def paid_boundary(*, target='pc', champion=False, toughness=None):
    source = description(PrayerId.MARTYR)
    wizard = replace(npc(), reason=2, willpower=5,
        wizard=PcWizardProfile('human', 1, ('elementalism',), (PcSpellId.LIGHTNING_BLAST,), True),
        talents=(paid_talent(TalentId.WIZARD),),
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION,
        endurance=4 if champion else None)
    if toughness is not None:
        member = source.party[0]
        source = replace(source, party=(replace(member, pc=replace(member.pc, toughness=toughness)),))
    source = replace(source, enemies=(wizard.participant('minion1'),))
    before = prepare_pc_melee_state(source)
    action = execute_pc_prayer_action(build_pc_prayer_action(before, 'pc', PrayerId.MARTYR, (target,)))
    paid = PcPrayerEffectProof(action, prepare_pc_martyr(before, action))
    clock = end_combat_turn(CombatTurnEndRequest('component:prayer-end', action.prayer.round_state, 'pc')).state
    return Boundary(before, before.party, before.enemies, clock, before.npc_magic,
        before.npc_champions, history=(paid,))


def spell_boundary(*, toughness=None, conditions=()):
    state = paid_boundary(toughness=toughness)
    if conditions:
        state = replace(state, party=tuple(replace(row, injury=replace(row.injury,
            conditions=ConditionState(frozenset(conditions)))) for row in state.party))
    state = start(state, 'minion1')
    request = build_pc_casting_request(state)
    test = resolve_test(guarded_casting_test(request.casting_request), SequenceRandom([1, 1]))
    proof = complete_pc_casting(state, test, None, None)
    return project_pc_magic_step(state, proof), proof


def miscast_boundary(kind, *, champion=False):
    target = 'minion1' if champion else 'pc'
    state = paid_boundary(target=target, champion=champion)
    # The published task planner is the component input here. This does not
    # claim a native Miscast roll or rebase a full native frame.
    tasks = pc_miscast_tasks(kind, 'component:actual-miscast', target,
        state.source.pc_activation_order, state.source.npc_activation_order)
    return replace(state, magic_pending=PcMagicPending(target, 'component:actual-miscast', tasks))


class MartyrMagicSourceTests(TestCase):
    def test_actual_spell_source_defers_before_wound_rng_and_consumes_only_task(self):
        state, casting = spell_boundary()
        task = state.magic_pending.tasks[0]
        before = pc_actor_injury(state, 'pc')
        proof = build_magic_effect(state, NoRandom())
        marker = proof.result
        self.assertIs(type(marker), DeferredCharacterWound)
        self.assertEqual(task.kind, PcMagicTaskKind.DAMAGE)
        self.assertEqual(casting.targets.follow_ups[0].resolution_id, task.id)
        self.assertEqual(marker.source_request.id, task.id)
        self.assertEqual(marker.target_id, task.target_id)
        self.assertEqual(marker.source_request.wound.state, before)
        self.assertFalse(hasattr(marker, 'wound_result'))
        dice = effect_replay_dice(proof)
        dice.exhausted()
        after = project_pc_magic_step(state, proof)
        self.assertEqual(pc_actor_injury(after, 'pc'), before)
        self.assertEqual(after.pending, (marker,))
        self.assertIsNone(after.pending_wound)
        self.assertEqual(after.pending_actor_id, 'pc')
        self.assertEqual(after.magic_pending.tasks, state.magic_pending.tasks[1:])
        self.assertIs(after.history[-2], casting)
        self.assertEqual(after.round_state, state.round_state)
        self.assertEqual(after.npc_magic, state.npc_magic)
        self.assertEqual(after.party[0].daily_wounds, state.party[0].daily_wounds)
        self.assertEqual(after.party[0].fate, state.party[0].fate)
        with self.assertRaises(ValueError):
            project_pc_magic_step(after, proof)

    def test_magic_source_admission_rejects_missing_or_injected_transfer(self):
        state, _ = spell_boundary()
        proof = build_magic_effect(state, NoRandom())
        marker = proof.result
        # A real ordinary roll is not accepted while this actual Prayer bank
        # requires the original obligation to remain unrolled.
        ordinary = roll_character_wound_lifecycle(marker.source_request, SequenceRandom([1]))
        with self.assertRaises(ValueError):
            project_pc_magic_step(state, replace(proof, result=ordinary))
        unpaid = replace(state, history=tuple(row for row in state.history if type(row) is not PcPrayerEffectProof))
        with self.assertRaises(ValueError):
            project_pc_magic_step(unpaid, proof)
        foreign = replace(marker, source_request=replace(marker.source_request, target_id='minion1'))
        with self.assertRaises(ValueError):
            project_pc_magic_step(state, replace(proof, result=foreign))

    def test_actual_stagger_source_retains_choice_and_all_original_conditions(self):
        state, _ = spell_boundary(toughness=10, conditions=(Condition.STAGGERED, Condition.PRONE))
        before = pc_actor_injury(state, 'pc')
        proof = build_magic_effect(state, NoRandom())
        self.assertIs(type(proof.result), StaggerImpactResult)
        marker = proof.result.deferred_character_wound
        self.assertIs(type(marker), DeferredCharacterWound)
        self.assertTrue(proof.result.stagger.wound_requested)
        self.assertIsNone(proof.result.pending_character_wound)
        after = project_pc_magic_step(state, proof)
        self.assertEqual(pc_actor_injury(after, 'pc'), before)
        self.assertEqual(after.pending, (marker,))
        self.assertEqual(after.pending_actor_id, 'pc')
        self.assertEqual(after.magic_pending.tasks, ())

    def test_random_wound_uses_own_character_source_for_pc_and_champion(self):
        for champion in (False, True):
            with self.subTest(champion=champion):
                state = miscast_boundary(MiscastTableEntryId.INTERNAL_DAMAGE, champion=champion)
                target = state.magic_pending.tasks[0].target_id
                proof = build_magic_effect(state, NoRandom())
                self.assertIs(type(proof.result), DeferredCharacterWound)
                self.assertEqual(proof.result.source_request.wound.state, pc_actor_injury(state, target))
                after = project_pc_magic_step(state, proof)
                self.assertEqual(after.pending_actor_id, target)
                self.assertEqual(pc_actor_injury(after, target), pc_actor_injury(state, target))

    def test_fixed_ears_and_direct_death_do_not_create_a_table_obligation(self):
        ears = miscast_boundary(MiscastTableEntryId.EAR_DAMAGE)
        proof = build_magic_effect(ears, NoRandom())
        self.assertIs(type(proof.result), FixedCharacterWoundLifecycleCompletionResult)
        self.assertIsNone(getattr(proof.result, 'deferred_character_wound', None))
        after = project_pc_magic_step(ears, proof)
        self.assertEqual(len(after.participant('pc').injury.wounds), 1)
        death = miscast_boundary(MiscastTableEntryId.CATASTROPHIC_DEATH)
        proof = build_magic_effect(death, NoRandom())
        self.assertIsNone(proof.result)
        after = project_pc_magic_step(death, proof)
        self.assertTrue(after.participant('pc').injury.dead)
        self.assertEqual(after.pending, ())

    def test_paid_protection_does_not_intercept_a_profile_origin_wound(self):
        state = paid_boundary(target='minion1')
        tasks = pc_miscast_tasks(MiscastTableEntryId.INTERNAL_DAMAGE, 'actual:profile-miscast',
            'minion1', state.source.pc_activation_order, state.source.npc_activation_order)
        state = replace(state, magic_pending=PcMagicPending('minion1', 'actual:profile-miscast', tasks))
        proof = build_magic_effect(state, NoRandom())
        self.assertIs(type(proof.result), ProfileWoundResult)
        self.assertEqual(proof.result.wounds_inflicted, 1)
        after = project_pc_magic_step(state, proof)
        self.assertIsNone(after.pending_wound)
        self.assertEqual(after.pending, ())
        self.assertTrue(after.enemy('minion1').state.injury.defeated)

    def test_raw_pending_actor_recognizes_original_marker_but_never_recipient_roll(self):
        state, _ = spell_boundary()
        proof = build_magic_effect(state, NoRandom())
        after = project_pc_magic_step(state, proof)
        self.assertIs(faith_magic_wound_source(after, proof.result), proof)
        self.assertEqual(faith_magic_pending_actor(after), 'pc')
        # This is an independently prepared recipient roll, not a received
        # native Martyr proof. Matching only by actor would misattribute it.
        recipient_source = CharacterWoundLifecycleRollRequest('actual:recipient', 'pc',
            CharacterWoundRequest('actual:recipient:wound', pc_actor_injury(state, 'pc')))
        recipient = roll_character_wound_lifecycle(recipient_source, SequenceRandom([1]))
        self.assertIsNone(faith_magic_wound_source(after, recipient))
        component = SimpleNamespace(history=after.history, pending_actor_id='pc',
            pending_wound=recipient, pending=())
        self.assertIsNone(faith_magic_pending_actor(component))

    def test_original_deferred_spell_adds_no_morr_wound_or_death_cause(self):
        state, _ = spell_boundary()
        proof = build_magic_effect(state, NoRandom())
        ledger = body_ledger(body=pc_actor_injury(state, 'pc'), target='pc')
        projected = project_faith_casting_mortality(state, proof, {}, ledger)
        self.assertIs(projected, ledger)
        self.assertEqual(projected.pending_causes, ())
        self.assertEqual(projected.daily_wounds, ledger.daily_wounds)
        self.assertFalse(projected.dead)

    def test_original_deferred_stagger_keeps_morr_conditions_without_a_wound_cause(self):
        state, _ = spell_boundary(toughness=10, conditions=(Condition.STAGGERED, Condition.PRONE))
        proof = build_magic_effect(state, NoRandom())
        ledger = body_ledger(body=pc_actor_injury(state, 'pc'), target='pc')
        projected = project_faith_casting_mortality(state, proof, {}, ledger)
        self.assertIs(projected, ledger)
        self.assertTrue(projected.state.conditions.has(Condition.STAGGERED))
        self.assertTrue(projected.state.conditions.has(Condition.PRONE))
        self.assertEqual(projected.pending_causes, ())
