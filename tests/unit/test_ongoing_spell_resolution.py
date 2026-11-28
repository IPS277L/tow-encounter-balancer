from dataclasses import replace
import unittest

from tests.helpers import SequenceRandom
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.magic_models import (
    FormalSpellDefinition, IdentifiedSpellTarget, SpellCastRequest, SpellDuration,
    SpellPotencyModifier, SpellRange, SpellTargetKind, SpellTargetPreflightRequest,
    WizardMagicState,
)
from towr.domain.magic_willpower_models import MagicWillpowerPurpose, MagicWillpowerTestRequest
from towr.domain.ongoing_spell_models import (
    DISPELLER_RULE_ID, BoundSpellObjectReference, OngoingDispelRequest, OngoingDispelResult,
    OngoingSpellDispelEndRequest, OngoingSpellInstance, OngoingSpellLifetimeSnapshot, OngoingSpellStatus,
)
from towr.domain.test_models import OpposedSide, TestProfile, TestRequest, TieBreak
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest,
    CombatRoundState, CombatSide, CombatTurnParticipant, CombatTurnStartRequest, ImproviseKind,
)
from towr.rules.magic_willpower_resolution import resolve_magic_willpower_test
from towr.rules.ongoing_spell_resolution import resolve_ongoing_dispel
from towr.rules.spell_cast_execution import resolve_spell_cast_targets
from towr.rules.spell_target_preflight import resolve_spell_target_preflight
from towr.rules.turn_resolution import reserve_combat_action_slot, start_combat_turn


def instance(*, cv=4, potency=1, duration=SpellDuration.BATTLE, bound=False):
    definition = FormalSpellDefinition('RULE-SPELL:test-ongoing', 'magic:lore', cv,
        SpellTargetKind.ZONE, SpellRange.LONG, duration)
    cast = SpellCastRequest('spell:cast', 'caster', definition.rule_id, definition.lore_id,
        cv, potency, 'RULE-MAGIC-004:cast-or-wait')
    preflight = SpellTargetPreflightRequest('spell:preflight', cast, definition, 'zone',
        SpellTargetKind.ZONE, True, (IdentifiedSpellTarget('first'),
            IdentifiedSpellTarget('warded', (SpellPotencyModifier('ward', -1),))))
    execution = resolve_spell_cast_targets(resolve_spell_target_preflight(preflight).execution_request)
    return OngoingSpellInstance('instance', 'battle', preflight, execution,
        BoundSpellObjectReference('physical:item', 'inventory:source') if bound else None)


def active_round(actor='first', number=1, *, kind=CombatActionKind.IMPROVISE,
        approach=DISPELLER_RULE_ID, improvise=ImproviseKind.ABILITY):
    state = CombatRoundState(number, (
        CombatTurnParticipant('first', CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('second', CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('caster', CombatSide.OPPOSITION)))
    state = start_combat_turn(CombatTurnStartRequest(f'{actor}:{number}:turn', state, actor)).state
    declaration = (CombatActionDeclaration(kind, improvise_kind=improvise,
        improvise_approach_id=approach) if kind is CombatActionKind.IMPROVISE else CombatActionDeclaration(kind))
    return reserve_combat_action_slot(CombatActionSlotRequest(f'{actor}:{number}:slot', state,
        actor, declaration, ActionSlotGrant.STANDARD)).state


def magic(actor, prefix, purpose, values, *, level=4, state=WizardMagicState()):
    source = MagicWillpowerTestRequest(prefix + ':magic', actor, purpose,
        TestRequest(prefix + ':test', TestProfile(len(values), 5)), state, level)
    return resolve_magic_willpower_test(source, SequenceRandom(values))


def request(*, spell=None, actor='first', values=(1,), maintain=None, prefix='attempt',
        previous=(), number=1, level=4, winner=OpposedSide.INITIATOR):
    spell = spell or instance()
    dispel = magic(actor, prefix + ':dispel', MagicWillpowerPurpose.DISPELLING, values, level=level)
    maintenance = (magic('caster', prefix + ':maintain', MagicWillpowerPurpose.MAINTAINING, maintain)
        if maintain is not None else None)
    return OngoingDispelRequest(prefix, spell,
        OngoingSpellLifetimeSnapshot(prefix + ':lifetime', spell.id, spell.battle_id, OngoingSpellStatus.ACTIVE),
        active_round(actor, number), 1, ConditionState(), dispel, True,
        TieBreak('RULE-TEST-003:initiator', winner), maintenance, previous)


class OngoingSpellResolutionTests(unittest.TestCase):
    def test_c28_completed_dispel_precedes_both_miscasts_in_initiator_order(self):
        source=request(spell=instance(cv=1),values=(1,1,9,9),level=1)
        maintenance=magic('caster','maintaining',MagicWillpowerPurpose.MAINTAINING,(1,9,9),level=1)
        result=resolve_ongoing_dispel(replace(source,maintaining=maintenance))
        self.assertTrue(result.progress.completed)
        self.assertTrue(result.ended)
        self.assertEqual(result.end_request.effect_ids,source.instance.effect_ids)
        self.assertEqual(tuple(roll.target_id for roll in result.pending_miscasts),('first','caster'))
        self.assertEqual(tuple(roll.pool_dice_count for roll in result.pending_miscasts),(2,2))
        # Dispel is an Ability, not a desperate spell before a Casting Miscast.
        self.assertEqual(tuple(roll.bonus_dice for roll in result.pending_miscasts),(0,0))
        self.assertTrue(result.round_state.active_turn.action_slots[0].executed)

    def test_instance_preserves_full_spell_source_and_effect_provenance(self):
        spell = instance(cv=4, potency=1)
        self.assertEqual(spell.casting_value, 4)
        self.assertEqual(spell.caster_id, 'caster')
        self.assertEqual(spell.lore_id, 'magic:lore')
        self.assertEqual(spell.duration, SpellDuration.BATTLE)
        self.assertEqual(tuple(target.target_id for target in spell.execution.targets), ('first', 'warded'))
        self.assertEqual(len(spell.effect_ids), 1)
        self.assertEqual(spell.effect_ids[0], spell.execution.follow_ups[0].resolution_id)

    def test_actual_action_is_paid_and_exacting_uses_cv_not_potency(self):
        source = request(values=(1, 2))
        result = resolve_ongoing_dispel(source)
        self.assertEqual(result.progress.required_successes, 4)
        self.assertEqual(result.progress.accumulated_successes, 2)
        self.assertFalse(result.ended)
        self.assertEqual(result.action.actor_id, 'first')
        self.assertEqual(result.round_state.active_turn.action_slots[0].execution, result.action)
        self.assertIsNone(source.round_state.active_turn.action_slots[0].execution)

    def test_contributors_share_stable_progress_and_failure_does_not_reduce_it(self):
        first = resolve_ongoing_dispel(request(values=(1, 2), prefix='first'))
        failed = resolve_ongoing_dispel(request(values=(10,), actor='second', prefix='failed', previous=(first,)))
        final = resolve_ongoing_dispel(request(values=(1, 2), number=2, prefix='final', previous=(first, failed)))
        self.assertEqual(failed.progress.accumulated_successes, 2)
        self.assertEqual(final.progress.accumulated_successes, 4)
        self.assertEqual(tuple(item.contributor_id for item in final.progress.contributions), ('first', 'second', 'first'))
        self.assertTrue(final.ended)
        self.assertEqual(final.end_request.effect_ids, final.source.instance.effect_ids)
        self.assertEqual(final.end_request.reason, 'dispelled')

    def test_maintenance_opposes_each_attempt_without_round_cap(self):
        first = resolve_ongoing_dispel(request(values=(1, 2, 3), maintain=(1,), prefix='first'))
        second = resolve_ongoing_dispel(request(values=(1, 2, 3), maintain=(1,), prefix='second',
            actor='second', previous=(first,)))
        self.assertEqual(first.exacting.contribution.successes, 2)
        self.assertEqual(second.exacting.contribution.successes, 2)
        self.assertTrue(second.ended)
        self.assertEqual(second.source.maintaining.source.actor_id, first.source.maintaining.source.actor_id)

    def test_won_positive_tie_adds_one_and_zero_zero_adds_none(self):
        won = resolve_ongoing_dispel(request(values=(4, 4), maintain=(1, 1)))
        lost = resolve_ongoing_dispel(request(values=(4, 4), maintain=(1, 1), winner=OpposedSide.OPPONENT))
        zero = resolve_ongoing_dispel(request(values=(10,), maintain=(10,)))
        self.assertEqual(won.exacting.contribution.successes, 1)
        self.assertEqual(lost.exacting.contribution.successes, 0)
        self.assertEqual(zero.exacting.contribution.successes, 0)

    def test_rejected_opposed_contribution_preserves_accumulated_progress(self):
        first = resolve_ongoing_dispel(request(values=(1, 2), prefix='first'))
        second = resolve_ongoing_dispel(request(values=(1,), maintain=(1, 2), actor='second',
            prefix='second', previous=(first,)))
        self.assertEqual(second.progress.accumulated_successes, 2)

    def test_both_participants_keep_own_nines_and_miscast_receipts(self):
        source = request(values=(9,), maintain=(9,), level=0)
        maintain = magic('caster', 'caster-level-zero', MagicWillpowerPurpose.MAINTAINING, (9,), level=0)
        result = resolve_ongoing_dispel(replace(source, maintaining=maintain))
        self.assertEqual(tuple(item.target_id for item in result.pending_miscasts), ('first', 'caster'))
        self.assertEqual(tuple(item.state.miscast_dice for item in result.magical_receipts), (1, 1))
        self.assertEqual(result.progress.accumulated_successes, 0)

    def test_bound_spell_never_ends_without_actual_physical_destruction(self):
        source = request(spell=instance(cv=1, bound=True))
        result = resolve_ongoing_dispel(source)
        self.assertTrue(result.progress.completed)
        self.assertTrue(result.awaiting_object_destruction)
        self.assertFalse(result.ended)
        with self.assertRaises(ValueError):
            OngoingSpellDispelEndRequest('fake-end', source.instance, source.id, source.instance.effect_ids)
        with self.assertRaises(TypeError):
            replace(source.instance, bound_object=True)

    def test_completed_unbound_or_bound_progress_cannot_be_applied_again(self):
        for bound in (False, True):
            first = resolve_ongoing_dispel(request(spell=instance(cv=1, bound=bound)))
            with self.subTest(bound=bound), self.assertRaises(ValueError):
                request(spell=first.source.instance, prefix='again', number=2, previous=(first,))

    def test_no_implicit_duration_policy_is_chosen(self):
        for duration in (SpellDuration.POTENCY_TURNS, SpellDuration.BATTLE, SpellDuration.PERMANENT, SpellDuration.OTHER):
            with self.subTest(duration=duration):
                result = resolve_ongoing_dispel(request(spell=instance(duration=duration)))
                self.assertEqual(result.source.instance.duration, duration)
                self.assertFalse(result.ended)

    def test_expired_ended_or_foreign_lifetime_rejects_new_action(self):
        base = request()
        for snapshot in (
            replace(base.lifetime, status=OngoingSpellStatus.EXPIRED, ended_reason_id='clock:expiry'),
            replace(base.lifetime, status=OngoingSpellStatus.ENDED, ended_reason_id='other:reason'),
            replace(base.lifetime, instance_id='another'),
            replace(base.lifetime, battle_id='another'),
        ):
            with self.subTest(snapshot=snapshot), self.assertRaises(ValueError):
                replace(base, lifetime=snapshot)

    def test_instant_or_unavailable_spells_cannot_create_instances(self):
        with self.assertRaises(ValueError):
            instance(duration=SpellDuration.INSTANT)
        base = instance()
        for preflight in (
            replace(base.preflight, target_within_range=False),
            replace(base.preflight, selected_target_kind=SpellTargetKind.CREATURE),
        ):
            with self.assertRaises(ValueError):
                replace(base, preflight=preflight)

    def test_spell_execution_targets_cv_lore_and_effects_are_source_bound(self):
        base = instance()
        for change in (
            dict(execution=replace(base.execution, caster_id='other')),
            dict(execution=replace(base.execution, follow_ups=())),
            dict(execution=replace(base.execution, targets=tuple(reversed(base.execution.targets)))),
            dict(preflight=replace(base.preflight, source=replace(base.preflight.source, casting_value=7))),
            dict(preflight=replace(base.preflight, source=replace(base.preflight.source, lore_id='another'))),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(base, **change)

    def test_foreign_maintainer_or_out_of_range_completed_maintenance_is_rejected(self):
        base = request(maintain=(1,))
        other = magic('other', 'other', MagicWillpowerPurpose.MAINTAINING, (1,))
        for change in (dict(maintaining=other), dict(caster_in_long_range=False), dict(caster_in_long_range=1)):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(base, **change)

    def test_wrong_magic_purposes_are_rejected(self):
        base = request(maintain=(1,))
        wrong = magic('first', 'wrong', MagicWillpowerPurpose.COUNTERCASTING, (1,))
        with self.assertRaises(ValueError):
            replace(base, dispelling=wrong)
        with self.assertRaises(ValueError):
            replace(base, maintaining=base.dispelling)

    def test_action_requires_correct_reserved_ability_slot_and_actor(self):
        base = request()
        for change in (
            dict(slot_index=2), dict(slot_index=True),
            dict(round_state=active_round('second')),
            dict(round_state=active_round(kind=CombatActionKind.RECOVER)),
            dict(round_state=active_round(approach='another')),
            dict(round_state=active_round(improvise=ImproviseKind.SKILL)),
        ):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(base, **change)
        executed = resolve_ongoing_dispel(base)
        with self.assertRaises(ValueError):
            replace(base, round_state=executed.round_state)

    def test_action_and_test_replay_are_rejected_even_with_renamed_request(self):
        first = resolve_ongoing_dispel(request())
        with self.assertRaises(ValueError):
            replace(first.source, id='renamed', previous_attempts=(first,))
        with self.assertRaises(ValueError):
            request(prefix='new-test-same-slot', previous=(first,))

    def test_history_prefix_foreign_instance_and_forged_progress_are_rejected(self):
        first = resolve_ongoing_dispel(request(prefix='first'))
        second = resolve_ongoing_dispel(request(prefix='second', actor='second', previous=(first,)))
        with self.assertRaises(ValueError):
            request(prefix='third', number=2, previous=(second,))
        with self.assertRaises(ValueError):
            request(prefix='foreign', number=2, previous=(first,), spell=replace(first.source.instance, id='other'))
        object.__setattr__(first, 'awaiting_object_destruction', 0)
        with self.assertRaises(ValueError):
            request(prefix='forged', number=2, previous=(first,))

    def test_forged_magical_receipt_and_list_history_are_rejected(self):
        base = request()
        forged = replace(base.dispelling)
        object.__setattr__(forged, 'miscast_dice_added', 2)
        with self.assertRaises(ValueError):
            replace(base, dispelling=forged)
        with self.assertRaises(TypeError):
            replace(base, previous_attempts=[])
        with self.assertRaises(TypeError):
            OngoingDispelResult(base, awaiting_object_destruction=False)

    def test_defenceless_actor_cannot_spend_a_dispel_action(self):
        with self.assertRaises(ValueError):
            replace(request(), actor_conditions=ConditionState({Condition.DEFENCELESS}))

    def test_forged_history_cannot_move_backwards_between_past_actions(self):
        first = resolve_ongoing_dispel(request(prefix='first', number=2))
        second = resolve_ongoing_dispel(request(prefix='second', actor='second', number=1))
        object.__setattr__(second.source, 'previous_attempts', (first,))
        # Preserve the genuine source Tests and regenerate arithmetic caches;
        # chronology must still reject this impossible complete history.
        from towr.domain.ongoing_spell_models import _derive
        for name, value in _derive(second.source).items():
            object.__setattr__(second, name, value)
        with self.assertRaises(ValueError):
            request(prefix='third', number=3, previous=(first, second))


if __name__ == '__main__':
    unittest.main()
