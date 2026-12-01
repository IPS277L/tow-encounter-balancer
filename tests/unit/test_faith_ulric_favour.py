"""Source-bound next Melee Attack, without queued bonuses or rewritten dice."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_favour_components import favour
from tests.unit.test_faith_weapon_prayers import use_for
from tests.unit.test_k1_wound_lifecycle_resolution import near_miss_request
from towr.domain.attack_models import AttackRequest, DamageImpactSpec, DamageProfile, ResilienceProfile
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_attack_source_models import FaithWeaponAttackWitness
from towr.domain.faith_observance_models import FaithObservanceLedger, FaithObservanceEvent, FaithObservanceKind
from towr.domain.faith_ulric_favour_models import (
    ULRIC_NEXT_MELEE_RULE_ID, UlricWoundEvent, UlricFavourLedger,
    UlricAttackReceipt, prepare_ulric_attack,
)
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundRequest, CharacterWoundType, ProfileInjuryState,
    ProfileNpcType, ProfileWoundRequest, WoundNegationOption, FixedCharacterWoundRequest, WoundEntryId,
)
from towr.domain.resolution_models import KernelAttackRequest, TargetInjuryPolicy
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill, TestRequest, TestProfile, QualityModifier, TestQuality
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest, CharacterWoundLifecycleCompletionRequest,
    FixedCharacterWoundLifecycleRequest, FixedCharacterWoundLifecycleCompletionRequest,
)
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.kernel import resolve_kernel_attack
from towr.rules.test_resolution import RerollAllFailures
from towr.rules.wound_lifecycle_resolution import (
    roll_character_wound_lifecycle, complete_character_wound_lifecycle,
    begin_fixed_character_wound_lifecycle, complete_fixed_character_wound_lifecycle,
)


def observance(actor='pc', *, active=True):
    return FaithObservanceLedger(favour(DeityId.ULRIC, actor=actor, active=active))


def profile_wound(ledger, label='wound', *, negate=False, npc_type=ProfileNpcType.BRUTE):
    class Negate:
        def choose_profile_wound_negation(self, **_):
            return 'negate'

    request = ProfileWoundRequest(label, npc_type, ProfileInjuryState(0, 1 if npc_type is ProfileNpcType.MINION else 3),
        target_id=ledger.source.actor_id, negation_options=(WoundNegationOption('negate'),) if negate else ())
    return UlricWoundEvent(ledger, resolve_profile_wound(request, decisions=Negate() if negate else None), request)


def character_wound(ledger, *, champion=False, near_miss=False):
    actor = ledger.source.actor_id
    request = CharacterWoundRequest('wound', CharacterInjuryState(),
        CharacterWoundType.CHAMPION if champion else CharacterWoundType.PLAYER)
    roll = roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest('roll', actor, request), SequenceRandom((1,)))
    completed = complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest('complete', roll,
        roll.wound_result.state, DailyWoundState('day', actor), None if near_miss else 'register',
        near_miss_request(request.id, actor_id=actor) if near_miss else None))
    return UlricWoundEvent(ledger, completed)


def prepare(ledger, *, kind=WeaponKind.SWORD, label='attack', conditions=None, current=None, qualities=()):
    use = use_for(kind, ledger.source.source.actor_id)
    return prepare_ulric_attack(ledger, ledger.current_observance if current is None else current,
        use, use.skill, TestRequest(label + ':test', TestProfile(1, 5), quality_modifiers=qualities),
        ConditionState() if conditions is None else conditions)


def actual(prepared, label='attack', *, hit=True, use_base=False):
    test = prepared.base_test if use_base else prepared.test
    request = KernelAttackRequest(label + ':kernel', 'victim',
        AttackRequest(label + ':attack', test, None,
            DamageImpactSpec(DamageProfile(0), ResilienceProfile(3)), True, False),
        TargetInjuryPolicy.BRUTE, ProfileInjuryState(0, 3), False, False, physical_attack=True)
    result = resolve_kernel_attack(request, SequenceRandom((1,) if hit else (10,10)), decisions=RerollAllFailures())
    return FaithWeaponAttackWitness(prepared.observance.source.battle_id, prepared.use, prepared.skill, request, result)


class FaithUlricFavourTests(TestCase):
    def test_actual_pc_champion_fixed_and_profile_wounds_grant_same_prepared_quality(self):
        for actor in ('pc', 'npc'):
            ledger = observance(actor)
            fixed = begin_fixed_character_wound_lifecycle(FixedCharacterWoundLifecycleRequest('fixed', actor,
                FixedCharacterWoundRequest('fixed:wound', CharacterInjuryState(), WoundEntryId.EARS_RINGING,
                    11, 'RULE-MISCAST-TABLE:ear_damage')))
            completion = complete_fixed_character_wound_lifecycle(FixedCharacterWoundLifecycleCompletionRequest(
                'complete:fixed', fixed, fixed.wound_result.state, DailyWoundState('day', actor), 'register:fixed'))
            for wound in (character_wound(ledger), character_wound(ledger, champion=True),
                    UlricWoundEvent(ledger, completion), profile_wound(ledger),
                    profile_wound(ledger, npc_type=ProfileNpcType.MINION),
                    profile_wound(ledger, npc_type=ProfileNpcType.MONSTROSITY)):
                with self.subTest(actor=actor, wound=type(wound.wound)):
                    state = UlricFavourLedger(ledger, (wound,))
                    prepared = prepare(state)
                    self.assertEqual(tuple(row.rule_id for row in prepared.test.quality_modifiers), (ULRIC_NEXT_MELEE_RULE_ID,))
                    receipt = UlricAttackReceipt(prepared, actual(prepared))
                    self.assertIs(receipt.attack.resolution.attack.attacker_test.trace.quality, TestQuality.GLORIOUS)
                    self.assertEqual(replace(state, events=(*state.events, receipt)).pending_wounds, ())

    def test_multiple_wounds_make_one_glorious_attack_not_a_future_queue(self):
        source = observance()
        one, two = profile_wound(source, 'first'), profile_wound(source, 'second')
        ledger = UlricFavourLedger(source, (one, two))
        prepared = prepare(ledger)
        self.assertEqual(len(prepared.test.quality_modifiers), 1)
        receipt = UlricAttackReceipt(prepared, actual(prepared, hit=False))
        after = replace(ledger, events=(*ledger.events, receipt))
        self.assertEqual(after.consumed_wound_ids, ('first', 'second'))
        self.assertEqual(after.pending_wounds, ())
        self.assertEqual(prepare(after, label='next').test.quality_modifiers, ())

    def test_new_wound_after_consumption_grants_a_new_next_attack(self):
        source = observance()
        first = profile_wound(source, 'first')
        before = UlricFavourLedger(source, (first,))
        prepared = prepare(before)
        receipt = UlricAttackReceipt(prepared, actual(prepared))
        second = profile_wound(source, 'later')
        after = replace(before, events=(*before.events, receipt, second))
        self.assertEqual(tuple(row.wound_id for row in after.pending_wounds), ('later',))
        self.assertEqual(len(prepare(after, label='later-attack').test.quality_modifiers), 1)

    def test_negated_and_near_miss_wounds_do_not_grant(self):
        source = observance()
        for wound in (profile_wound(source, negate=True), character_wound(source, near_miss=True)):
            with self.subTest(wound=type(wound.wound)):
                self.assertFalse(wound.accepted)
                ledger = UlricFavourLedger(source, (wound,))
                self.assertEqual(ledger.pending_wounds, ())
                self.assertEqual(prepare(ledger).test.quality_modifiers, ())

    def test_drained_melee_consumes_without_a_quality_bonus(self):
        source = observance()
        ledger = UlricFavourLedger(source, (profile_wound(source),))
        prepared = prepare(ledger, conditions=ConditionState(frozenset((Condition.DRAINED,))))
        self.assertEqual(prepared.test.quality_modifiers, ())
        receipt = UlricAttackReceipt(prepared, actual(prepared))
        self.assertEqual(replace(ledger, events=(*ledger.events, receipt)).pending_wounds, ())

    def test_suspended_faith_does_not_grant_and_known_melee_still_consumes_pending(self):
        source = observance()
        ledger = UlricFavourLedger(source, (profile_wound(source),))
        breach = FaithObservanceEvent('breach', 'pc', 'battle', FaithObservanceKind.BREACH, 'actual:act')
        suspended = replace(source, entries=(breach,))
        prepared = prepare(ledger, current=suspended)
        self.assertEqual(prepared.test.quality_modifiers, ())
        receipt = UlricAttackReceipt(prepared, actual(prepared))
        after = replace(ledger, events=(*ledger.events, receipt))
        self.assertEqual(after.pending_wounds, ())
        with self.assertRaises(ValueError):
            prepare(after, current=source, label='stale')
        inactive = observance(active=False)
        self.assertEqual(UlricFavourLedger(inactive, (profile_wound(inactive),)).pending_wounds, ())

    def test_shooting_leaves_pending_and_help_or_brawn_is_not_a_melee_attack(self):
        source = observance()
        ledger = UlricFavourLedger(source, (profile_wound(source),))
        prepared = prepare(ledger, kind=WeaponKind.SLING)
        self.assertEqual(prepared.test.quality_modifiers, ())
        receipt = UlricAttackReceipt(prepared, actual(prepared))
        after = replace(ledger, events=(*ledger.events, receipt))
        self.assertEqual(len(after.pending_wounds), 1)
        with self.assertRaises(ValueError):
            replace(prepared, skill=Skill.BRAWN)
        with self.assertRaises(TypeError):
            UlricAttackReceipt(prepare(ledger), prepared.test)  # a Help Test is no Attack witness

    def test_other_qualities_cancel_normally_without_dice_rewrite(self):
        source = observance()
        ledger = UlricFavourLedger(source, (profile_wound(source),))
        grim = QualityModifier('scene:grim', TestQuality.GRIM)
        prepared = prepare(ledger, qualities=(grim,))
        receipt = UlricAttackReceipt(prepared, actual(prepared))
        self.assertIs(receipt.attack.resolution.attack.attacker_test.trace.quality, TestQuality.NORMAL)
        self.assertEqual(receipt.attack.resolution.attack.attacker_test.trace.final_values, (1,))
        self.assertEqual(prepared.test.profile, prepared.base_test.profile)
        with self.assertRaises(ValueError):
            replace(prepared, base_test=prepared.test)

    def test_query_is_read_only_and_commit_requires_the_actual_prepared_test(self):
        source = observance()
        ledger = UlricFavourLedger(source, (profile_wound(source),))
        prepared = prepare(ledger)
        self.assertEqual(prepare(ledger), prepared)
        self.assertEqual(len(ledger.pending_wounds), 1)
        with self.assertRaises(ValueError):
            UlricAttackReceipt(prepared, actual(prepared, use_base=True))
        wrong = replace(prepared, base_test=replace(prepared.base_test, id='other:test'))
        with self.assertRaises(ValueError):
            UlricAttackReceipt(wrong, actual(prepared))

    def test_missing_duplicate_consumed_or_foreign_wound_sources_fail(self):
        source = observance()
        one = profile_wound(source)
        ledger = UlricFavourLedger(source, (one,))
        prepared = prepare(ledger)
        receipt = UlricAttackReceipt(prepared, actual(prepared))
        for events in ((one, one), (receipt,), (one, receipt, one), (one, receipt, receipt)):
            with self.subTest(events=len(events)), self.assertRaises((TypeError, ValueError)):
                UlricFavourLedger(source, events)
        with self.assertRaises(ValueError):
            replace(one, observance=observance('npc'))
        with self.assertRaises(ValueError):
            UlricFavourLedger(FaithObservanceLedger(favour(DeityId.SIGMAR, actor='pc')))

    def test_cold_readmission_rejects_changed_wound_attack_and_cached_quality(self):
        source = observance()
        wound = profile_wound(source)
        ledger = UlricFavourLedger(source, (wound,))
        corrupt = deepcopy(wound)
        object.__setattr__(corrupt.wound, 'wounds_inflicted', 9)
        with self.assertRaises((TypeError, ValueError)):
            UlricFavourLedger(source, (corrupt,))
        prepared = deepcopy(prepare(ledger))
        object.__setattr__(prepared, 'test', prepared.base_test)
        with self.assertRaises((TypeError, ValueError)):
            UlricAttackReceipt(prepared, actual(prepare(ledger)))
        receipt = deepcopy(UlricAttackReceipt(prepare(ledger), actual(prepare(ledger))))
        object.__setattr__(receipt, 'consumed_wound_ids', ())
        with self.assertRaises((TypeError, ValueError)):
            replace(ledger, events=(*ledger.events, receipt))
