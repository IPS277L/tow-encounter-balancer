from dataclasses import replace
import unittest

from tests.helpers import SequenceRandom
from towr.domain.action_execution_models import CastingAttemptExecutionRequest, CastingActionPostTestRequest
from towr.domain.condition_models import ConditionState
from towr.domain.magic_models import (
    CastingChoice, CastingDecisionRequest, CastingSpellSelection, CastingTestRequest,
    FormalSpellDefinition, IdentifiedSpellTarget, SpellDuration, SpellRange,
    SpellTargetKind, SpellTargetPreflightRequest, SpellPotencyModifier, WizardMagicState,
)
from towr.domain.ongoing_spell_models import OngoingSpellInstance, OngoingSpellStatus
from towr.domain.ongoing_spell_lifetime_models import (
    OngoingSpellLifetimeOrigin, OngoingSpellLifetimeRequest, OngoingSpellLifetimeResult,
    OngoingSpellTurnEndEvidence, OngoingSpellRoundAdvanceEvidence,
    OngoingSpellFormerSlotEvidence, OngoingSpellBattleEndEvidence,
    OngoingSpellExpirationRequest,
)
from towr.domain.test_models import TestProfile, TestRequest
from towr.domain.recover_models import RecoverActionExecutionRequest, RecoverMode, RecoverStandardChoice
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest,
    CombatRoundState, CombatSide, CombatTurnParticipant, CombatTurnState,
    CombatTurnEndRequest, CombatRoundAdvanceRequest, ImproviseKind,
)
from towr.rules.casting_action_execution import execute_casting_attempt, resolve_casting_action_post_test
from towr.rules.ongoing_spell_lifetime_resolution import resolve_ongoing_spell_lifetime
from towr.rules.spell_target_preflight import resolve_spell_target_preflight
from towr.rules.spell_cast_execution import resolve_spell_cast_targets
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.turn_resolution import reserve_combat_action_slot, end_combat_turn, advance_combat_round


ORDER = ('first', 'caster', 'second', 'enemy')
PARTICIPANTS = tuple(CombatTurnParticipant(actor,
    CombatSide.OPPOSITION if actor == 'enemy' else CombatSide.PLAYERS_AND_ALLIES) for actor in ORDER)


def origin(*, potency=2, duration=SpellDuration.POTENCY_TURNS, order=ORDER, targets=None):
    prefix = order[:order.index('caster')]
    clock = CombatRoundState(1, PARTICIPANTS, completed_turn_entity_ids=prefix,
        active_turn=CombatTurnState('caster', CombatSide.PLAYERS_AND_ALLIES))
    declaration = CombatActionDeclaration(CombatActionKind.IMPROVISE, improvise_kind=ImproviseKind.SPELL,
        improvise_approach_id='magic:lore')
    clock = reserve_combat_action_slot(CombatActionSlotRequest('birth:slot', clock, 'caster', declaration,
        ActionSlotGrant.STANDARD)).state
    initial = WizardMagicState(casting_successes=4, casting_lore_id='magic:lore')
    casting = CastingTestRequest('birth:casting', 'caster', 'magic:lore',
        TestRequest('birth:willpower', TestProfile(max(1, potency), 5)), initial)
    execution = execute_casting_attempt(CastingAttemptExecutionRequest('birth:action', clock, 'caster', 1, casting),
        SequenceRandom((1,) * potency if potency else (10,)))
    decision = CastingDecisionRequest('birth:decision', 'caster', execution.casting.state, 4, CastingChoice.CAST,
        CastingSpellSelection('RULE-SPELL:ongoing', 'magic:lore', 4))
    post = resolve_casting_action_post_test(CastingActionPostTestRequest('birth:post', execution, 4, decision))
    spell = post.decision.follow_ups[0]
    definition = FormalSpellDefinition(spell.spell_rule_id, spell.lore_id, 4,
        SpellTargetKind.CREATURE, SpellRange.LONG, duration)
    preflight = SpellTargetPreflightRequest('spell:preflight', spell, definition, 'second',
        SpellTargetKind.CREATURE, True, targets if targets is not None else (IdentifiedSpellTarget('second'),))
    result = resolve_spell_cast_targets(resolve_spell_target_preflight(preflight).execution_request)
    instance = OngoingSpellInstance('spell:instance', 'battle', preflight, result)
    return OngoingSpellLifetimeOrigin(instance, post, order)


def actual_end(number, *, order=ORDER, actor='caster', excluded=(), prefix=None):
    eligible = tuple(value for value in order if value not in excluded)
    prefix = eligible[:eligible.index(actor)] if prefix is None else prefix
    clock = CombatRoundState(number, PARTICIPANTS, completed_turn_entity_ids=prefix,
        excluded_turn_entity_ids=excluded,
        active_turn=CombatTurnState(actor, CombatSide.OPPOSITION if actor == 'enemy' else CombatSide.PLAYERS_AND_ALLIES))
    clock = reserve_combat_action_slot(CombatActionSlotRequest(f'{actor}:{number}:recover-slot', clock,
        actor, CombatActionDeclaration(CombatActionKind.RECOVER), ActionSlotGrant.STANDARD)).state
    clock = execute_recover_action(RecoverActionExecutionRequest(f'{actor}:{number}:recover', clock, actor,
        ConditionState(), False, 1, RecoverMode.STANDARD, RecoverStandardChoice(WizardMagicState())),
        SequenceRandom(())).round_state
    source = CombatTurnEndRequest(f'end:{actor}:{number}', clock, actor)
    return OngoingSpellTurnEndEvidence(f'event:{actor}:{number}', 'battle', source,
        end_combat_turn(source), order)


def ghost_end(number):
    boundary = actual_end(number, actor='first', excluded=('caster',))
    return OngoingSpellFormerSlotEvidence(f'ghost:{number}', 'battle', boundary)


def ghost_first_slot(number):
    remaining = tuple(participant for participant in PARTICIPANTS if participant.entity_id != 'caster')
    completed = tuple(participant.entity_id for participant in remaining)
    before = CombatRoundState(number - 1, remaining, completed_turn_entity_ids=completed)
    source = CombatRoundAdvanceRequest(f'advance:{number}', before, remaining)
    boundary = OngoingSpellRoundAdvanceEvidence(f'round-boundary:{number}', 'battle', source,
        advance_combat_round(source))
    return OngoingSpellFormerSlotEvidence(f'ghost:{number}', 'battle', boundary)


def resolve(source_origin, *events):
    return resolve_ongoing_spell_lifetime(OngoingSpellLifetimeRequest('lifetime', source_origin, tuple(events)))


class OngoingSpellLifetimeTests(unittest.TestCase):
    def test_creation_turn_does_not_count_and_end_of_nth_future_own_turn_expires(self):
        source_origin = origin(potency=2)
        creation_source = CombatTurnEndRequest('creation:end', source_origin.execution.state, 'caster')
        creation = OngoingSpellTurnEndEvidence('creation:event', 'battle', creation_source,
            end_combat_turn(creation_source), ORDER)
        current = resolve(source_origin, creation)
        first = resolve(source_origin, creation, actual_end(2))
        final = resolve(source_origin, creation, actual_end(2), actual_end(3))
        self.assertEqual(current.future_turn_ends, 0)
        self.assertEqual(first.future_turn_ends, 1)
        self.assertIs(first.snapshot.status, OngoingSpellStatus.ACTIVE)
        self.assertEqual(final.future_turn_ends, 2)
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)
        self.assertEqual(final.last_slot_round, 3)
        self.assertIs(final.expiration.instance, source_origin.instance)
        self.assertEqual(final.expiration.effect_ids, source_origin.instance.effect_ids)

    def test_potency_one_is_still_active_during_creation_turn_and_expires_next_end(self):
        source_origin = origin(potency=1)
        self.assertIs(resolve(source_origin).snapshot.status, OngoingSpellStatus.ACTIVE)
        final = resolve(source_origin, actual_end(2))
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)

    def test_death_excluded_caster_uses_retained_slot_without_real_turn_or_action(self):
        source_origin = origin(potency=2)
        first = ghost_end(2)
        final = resolve(source_origin, first, ghost_end(3))
        self.assertEqual(final.future_turn_ends, 2)
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)
        self.assertIsNone(first.boundary.result.state.active_turn)
        self.assertNotIn('caster', first.boundary.result.state.completed_turn_entity_ids)
        self.assertIn('caster', first.boundary.result.state.excluded_turn_entity_ids)
        self.assertEqual(first.boundary.result.completed_turn.actor_id, 'first')
        self.assertEqual(len(first.boundary.result.completed_turn.action_slots), 1)
        self.assertTrue(first.boundary.result.completed_turn.action_slots[0].executed)

    def test_departed_caster_first_slot_uses_real_round_advance(self):
        order = ('caster', 'first', 'second', 'enemy')
        source_origin = origin(potency=2, order=order)
        first = ghost_first_slot(2)
        final = resolve(source_origin, first, ghost_first_slot(3))
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)
        self.assertEqual(final.retained_activation_order, order)
        self.assertNotIn('caster', tuple(actor.entity_id for actor in first.boundary.result.state.participants))
        self.assertEqual(first.boundary.result.state.completed_turn_entity_ids, ())

    def test_live_actual_future_turn_records_changed_order_before_departure(self):
        source_origin = origin(potency=2)
        order = ('second', 'first', 'caster', 'enemy')
        first = actual_end(2, order=order)
        predecessor = actual_end(3, order=order, actor='first', excluded=('caster',), prefix=('second',))
        ghost = OngoingSpellFormerSlotEvidence('ghost:changed-order', 'battle', predecessor)
        final = resolve(source_origin, first, ghost)
        self.assertEqual(final.retained_activation_order, order)
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)

    def test_battle_duration_requires_explicit_terminal_declaration(self):
        source_origin = origin(duration=SpellDuration.BATTLE)
        after_turn = resolve(source_origin, actual_end(2))
        self.assertIs(after_turn.snapshot.status, OngoingSpellStatus.ACTIVE)
        end = OngoingSpellBattleEndEvidence('battle:end', 'battle', 'native:terminal-result',
            'scenario:resolved', actual_end(2).result.state)
        final = resolve(source_origin, actual_end(2), end)
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)
        self.assertEqual(final.expiration.effect_ids, source_origin.instance.effect_ids)
        self.assertEqual(final.snapshot.ended_reason_id, 'battle:end:battle-ended')

    def test_permanent_other_and_turn_duration_are_not_automatically_ended_by_battle_end(self):
        for duration in (SpellDuration.PERMANENT, SpellDuration.OTHER, SpellDuration.POTENCY_TURNS):
            with self.subTest(duration=duration):
                source_origin = origin(duration=duration)
                end = OngoingSpellBattleEndEvidence('end', 'battle', 'native:terminal', 'scenario:resolved',
                    source_origin.execution.state)
                final = resolve(source_origin, end)
                self.assertIs(final.snapshot.status, OngoingSpellStatus.ACTIVE)
                self.assertIsNone(final.expiration)

    def test_foreign_duplicate_skipped_and_out_of_order_boundaries_are_rejected(self):
        source_origin = origin(potency=4)
        for events in (
            (replace(actual_end(2), battle_id='foreign'),),
            (actual_end(2), actual_end(2)),
            (actual_end(3),),
            (actual_end(2), actual_end(4)),
            (actual_end(2), actual_end(3), replace(actual_end(2), id='renamed',
                source=replace(actual_end(2).source, id='renamed-source'),
                result=replace(actual_end(2).result, request_id='renamed-source'))),
        ):
            with self.subTest(events=events), self.assertRaises(ValueError):
                resolve(source_origin, *events)

    def test_actual_other_actor_end_is_not_a_caster_turn(self):
        with self.assertRaises(ValueError):
            resolve(origin(), actual_end(2, actor='first'))

    def test_available_caster_cannot_claim_a_former_slot(self):
        boundary = actual_end(2, actor='first')
        ghost = OngoingSpellFormerSlotEvidence('ghost', 'battle', boundary)
        with self.assertRaises(ValueError):
            resolve(origin(), ghost)

    def test_former_slot_cannot_advance_early_or_late(self):
        order = ('first', 'second', 'caster', 'enemy')
        with self.assertRaises(ValueError):
            resolve(origin(order=order), ghost_end(2))
        late_boundary = actual_end(2, actor='second', excluded=('caster',))
        late = OngoingSpellFormerSlotEvidence('late', 'battle', late_boundary)
        with self.assertRaises(ValueError):
            resolve(origin(), late)

    def test_round_start_boundary_cannot_skip_surviving_predecessor(self):
        with self.assertRaises(ValueError):
            resolve(origin(), ghost_first_slot(2))

    def test_creation_boundary_must_preserve_actual_spell_action(self):
        with self.assertRaises(ValueError):
            resolve(origin(), actual_end(1))
        with self.assertRaises(ValueError):
            resolve(origin(), ghost_end(1))

    def test_forged_turn_end_round_advance_or_origin_source_are_rejected(self):
        evidence = actual_end(2)
        with self.assertRaises(ValueError):
            replace(evidence, result=replace(evidence.result, round_complete=True))
        boundary = ghost_first_slot(2).boundary
        with self.assertRaises(ValueError):
            replace(boundary, result=replace(boundary.result, state=replace(boundary.result.state, round_number=3)))
        source_origin = origin()
        wrong_cast = replace(source_origin.instance.preflight.source, resolution_id='another:cast')
        from towr.rules.spell_cast_execution import resolve_spell_cast_targets
        wrong_preflight = replace(source_origin.instance.preflight, source=wrong_cast)
        wrong_execution = resolve_spell_cast_targets(resolve_spell_target_preflight(wrong_preflight).execution_request)
        other_instance = replace(source_origin.instance, preflight=wrong_preflight, execution=wrong_execution)
        with self.assertRaises(ValueError):
            replace(source_origin, instance=other_instance)

    def test_activation_order_cannot_change_actual_side_or_completed_prefix(self):
        source_origin = origin()
        for order in (('first', 'caster', 'enemy', 'second'),
                ('caster', 'first', 'second', 'enemy'), ('first', 'caster', 'enemy')):
            with self.subTest(order=order), self.assertRaises(ValueError):
                replace(source_origin, activation_order=order)

    def test_no_boolean_pseudoproof_and_no_events_after_expiry_or_battle_end(self):
        with self.assertRaises(TypeError):
            OngoingSpellLifetimeRequest('clock', origin(), (True,))
        with self.assertRaises(TypeError):
            OngoingSpellLifetimeRequest('clock', origin(), [])
        with self.assertRaises(ValueError):
            resolve(origin(potency=1), actual_end(2), actual_end(3))
        source_origin = origin(duration=SpellDuration.PERMANENT)
        end = OngoingSpellBattleEndEvidence('end', 'battle', 'native:terminal', 'resolved', source_origin.execution.state)
        with self.assertRaises(ValueError):
            resolve(source_origin, end, actual_end(2))
        with self.assertRaises(TypeError):
            OngoingSpellLifetimeResult(OngoingSpellLifetimeRequest('clock', origin()), future_turn_ends=2)

    def test_target_local_effect_potencies_have_independent_deadlines_and_cleanup(self):
        targets = (
            IdentifiedSpellTarget('longer', (SpellPotencyModifier('positive', 1),)),
            IdentifiedSpellTarget('resistant', (SpellPotencyModifier('resistance', -1),)),
            IdentifiedSpellTarget('filtered-zero', (SpellPotencyModifier('zero', -2),)),
            IdentifiedSpellTarget('ordinary'),
            IdentifiedSpellTarget('filtered-negative', (SpellPotencyModifier('negative', -5),)),
        )
        source_origin = origin(potency=2, targets=targets)
        longer, resistant, ordinary = source_origin.instance.execution.follow_ups
        initial = resolve(source_origin)
        first = resolve(source_origin, actual_end(2))
        second = resolve(source_origin, actual_end(2), actual_end(3))
        final = resolve(source_origin, actual_end(2), actual_end(3), actual_end(4))
        self.assertEqual(initial.effect_deadlines, ((longer.resolution_id, 3),
            (resistant.resolution_id, 1), (ordinary.resolution_id, 2)))
        self.assertEqual(first.active_effect_ids, (longer.resolution_id, ordinary.resolution_id))
        self.assertEqual(first.expired_effect_ids, (resistant.resolution_id,))
        self.assertEqual(first.effect_expirations[0].effect_ids, (resistant.resolution_id,))
        self.assertIs(first.snapshot.status, OngoingSpellStatus.ACTIVE)
        self.assertIsNone(first.expiration)
        self.assertEqual(second.active_effect_ids, (longer.resolution_id,))
        self.assertEqual(second.expired_effect_ids, (resistant.resolution_id, ordinary.resolution_id))
        self.assertIs(second.snapshot.status, OngoingSpellStatus.ACTIVE)
        self.assertEqual(final.active_effect_ids, ())
        self.assertEqual(final.expired_effect_ids, source_origin.instance.effect_ids)
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)
        self.assertEqual(tuple(receipt.effect_ids for receipt in final.effect_expirations),
            ((resistant.resolution_id,), (ordinary.resolution_id,), (longer.resolution_id,)))
        self.assertIs(final.expiration, final.effect_expirations[-1])
        all_cleaned = tuple(effect_id for receipt in final.effect_expirations for effect_id in receipt.effect_ids)
        self.assertEqual(len(all_cleaned), len(set(all_cleaned)))
        self.assertEqual(set(all_cleaned), set(source_origin.instance.effect_ids))

    def test_raw_zero_with_positive_target_potency_still_has_one_real_future_turn(self):
        source_origin = origin(potency=0, targets=(IdentifiedSpellTarget('positive',
            (SpellPotencyModifier('positive', 1),)),))
        self.assertEqual(source_origin.instance.preflight.source.base_potency, 0)
        initial = resolve(source_origin)
        final = resolve(source_origin, actual_end(2))
        self.assertIs(initial.snapshot.status, OngoingSpellStatus.ACTIVE)
        self.assertEqual(initial.effect_deadlines[0][1], 1)
        self.assertIs(final.snapshot.status, OngoingSpellStatus.EXPIRED)
        self.assertEqual(final.effect_expirations[0].effect_ids, source_origin.instance.effect_ids)

    def test_all_filtered_timed_targets_create_no_live_deadlines_or_cleanup(self):
        source_origin = origin(potency=2, targets=(
            IdentifiedSpellTarget('zero', (SpellPotencyModifier('zero', -2),)),
            IdentifiedSpellTarget('negative', (SpellPotencyModifier('negative', -4),)),
        ))
        self.assertEqual(len(source_origin.instance.execution.targets), 2)
        self.assertEqual(source_origin.instance.execution.follow_ups, ())
        result = resolve(source_origin)
        self.assertEqual(result.effect_deadlines, ())
        self.assertEqual(result.active_effect_ids, ())
        self.assertEqual(result.expired_effect_ids, ())
        self.assertEqual(result.effect_expirations, ())
        self.assertIsNone(result.expiration)
        self.assertIs(result.snapshot.status, OngoingSpellStatus.EXPIRED)

    def test_cleanup_receipts_cannot_choose_foreign_effect_ids_or_manual_deadlines(self):
        final = resolve(origin(potency=1), actual_end(2))
        receipt = final.effect_expirations[0]
        self.assertEqual(replace(receipt).effect_ids, final.source.origin.instance.effect_ids)
        with self.assertRaises(ValueError):
            replace(receipt, effect_ids=('foreign',))
        with self.assertRaises(ValueError):
            replace(final, effect_deadlines=(('foreign', 99),))

    def test_direct_cleanup_rejects_ghost_slot_for_living_available_caster(self):
        boundary = actual_end(2, actor='first')
        ghost = OngoingSpellFormerSlotEvidence('forged:ghost', 'battle', boundary)
        source = OngoingSpellLifetimeRequest('forged:clock', origin(potency=1), (ghost,))
        with self.assertRaisesRegex(ValueError, 'living available caster'):
            OngoingSpellExpirationRequest(source, 0)

    def test_direct_cleanup_replays_changed_retained_order_and_prior_target_expiry(self):
        source_origin = origin(potency=2, targets=(
            IdentifiedSpellTarget('early', (SpellPotencyModifier('resistance', -1),)),
            IdentifiedSpellTarget('later'),
        ))
        order = ('second', 'first', 'caster', 'enemy')
        first = actual_end(2, order=order)
        wrong_slot = ghost_end(3)
        forged = OngoingSpellLifetimeRequest('forged:slot', source_origin, (first, wrong_slot))
        with self.assertRaisesRegex(ValueError, 'retained caster slot'):
            OngoingSpellExpirationRequest(forged, 1)
        actual_predecessor = actual_end(3, order=order, actor='first', excluded=('caster',), prefix=('second',))
        actual_slot = OngoingSpellFormerSlotEvidence('actual:slot', 'battle', actual_predecessor)
        source = OngoingSpellLifetimeRequest('actual:clock', source_origin, (first, actual_slot))
        earlier = OngoingSpellExpirationRequest(source, 0)
        later = OngoingSpellExpirationRequest(source, 1)
        self.assertIs(later.source, source)
        self.assertIs(later.boundary, actual_slot)
        self.assertEqual(earlier.effect_ids, (source_origin.instance.execution.follow_ups[0].resolution_id,))
        self.assertEqual(later.effect_ids, (source_origin.instance.execution.follow_ups[1].resolution_id,))
        self.assertTrue(set(earlier.effect_ids).isdisjoint(later.effect_ids))
        self.assertEqual(later.id, OngoingSpellExpirationRequest(replace(source, id='renamed:clock'), 1).id)

    def test_direct_cleanup_cannot_select_a_non_expiring_or_repeated_boundary(self):
        source_origin = origin(potency=2)
        source = OngoingSpellLifetimeRequest('clock', source_origin, (actual_end(2),))
        with self.assertRaisesRegex(ValueError, 'does not newly expire'):
            OngoingSpellExpirationRequest(source, 0)
        with self.assertRaises(ValueError):
            OngoingSpellExpirationRequest(source, True)
        with self.assertRaises(ValueError):
            repeated = OngoingSpellLifetimeRequest('repeated', source_origin, (actual_end(2), actual_end(2)))
            OngoingSpellExpirationRequest(repeated, 1)


if __name__ == '__main__':
    unittest.main()
