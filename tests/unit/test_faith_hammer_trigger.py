"""Every pending physical Hammer source fires on one real HIT, not a Wound."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_weapon_prayers import blessing, use_for
from towr.domain.attack_models import AttackOutcome, AttackRequest, DamageImpactSpec, DamageProfile, ResilienceProfile
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_attack_source_models import FaithWeaponAttackWitness
from towr.domain.faith_hammer_trigger_models import (
    HammerPrayerAttack, HammerPrayerBank,
)
from towr.domain.faith_observance_models import FaithObservanceEvent, FaithObservanceKind
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
from towr.domain.resolution_models import KernelAttackRequest, TargetInjuryPolicy
from towr.domain.test_models import Skill, TestProfile, TestRequest
from towr.domain.weapon_catalog import WeaponKind
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.rules.kernel import resolve_kernel_attack


def hammer(*, use=None, round_number=1):
    return blessing(PrayerId.HAMMER_OF_SIGMAR, WeaponKind.WARHAMMER,
        use=use, round_number=round_number)


def witness(use, label='first', *, hit=True, damage=0, character=False, conditions=None):
    conditions = ConditionState() if conditions is None else conditions
    body = CharacterInjuryState(conditions=conditions) if character else ProfileInjuryState(0, 3, conditions)
    attack = AttackRequest(label + ':attack', TestRequest(label + ':test', TestProfile(1, 5)), None,
        DamageImpactSpec(DamageProfile(damage), ResilienceProfile(3)), True, False)
    request = KernelAttackRequest(label + ':kernel', 'victim', attack,
        TargetInjuryPolicy.PLAYER if character else TargetInjuryPolicy.BRUTE, body, False, False,
        physical_attack=True)
    resolution = resolve_kernel_attack(request, SequenceRandom((1, 2, 3, 4) if hit else (10,)))
    return FaithWeaponAttackWitness('battle', use, use.skill, request, resolution)


class FaithHammerTriggerTests(TestCase):
    def test_all_pending_invocations_consume_on_one_nonwounding_hit_and_one_application(self):
        one = hammer()
        two = hammer(use=one.use, round_number=2)
        attack = HammerPrayerAttack(witness(one.use), (one, two))
        bank = HammerPrayerBank('battle', (one.source, two.source, attack))
        self.assertEqual(bank.pending_ids, ())
        self.assertEqual(bank.consumed_ids, (one.source.activation.instance_id, two.source.activation.instance_id))
        self.assertEqual(len(bank.ignitions), 1)
        self.assertEqual(bank.ignitions[0].invocation_ids, bank.consumed_ids)
        self.assertEqual(attack.attack.resolution.target_state.wounds, 0)
        application = resolve_condition_application(bank.ignitions[0].application)
        self.assertTrue(application.state.has(Condition.ABLAZE))
        self.assertFalse(application.was_already_present)
        self.assertFalse(hasattr(bank.ignitions[0], 'wound'))

    def test_miss_retains_every_pending_source_and_later_hit_consumes(self):
        source = hammer()
        miss = HammerPrayerAttack(witness(source.use, 'miss', hit=False), (source,))
        bank = HammerPrayerBank('battle', (source.source, miss))
        self.assertEqual(bank.pending_ids, (source.source.activation.instance_id,))
        self.assertIsNone(miss.ignition)
        hit = HammerPrayerAttack(witness(source.use, 'hit'), (source,))
        complete = replace(bank, events=(*bank.events, hit))
        self.assertEqual(complete.pending_ids, ())
        self.assertEqual(complete.observed_attack_ids, ('miss:kernel', 'hit:kernel'))

    def test_wounding_hit_and_character_pending_wound_are_not_prerequisites(self):
        for character in (False, True):
            for damage in (0, 10):
                with self.subTest(character=character, damage=damage):
                    source = hammer()
                    attack = HammerPrayerAttack(witness(source.use, damage=damage, character=character), (source,))
                    bank = HammerPrayerBank('battle', (source.source, attack))
                    self.assertEqual(len(bank.ignitions), 1)
                    self.assertEqual(bank.pending_ids, ())
                    if character and damage:
                        self.assertIsNotNone(attack.attack.resolution.pending_character_wound)

    def test_new_prayer_after_first_hit_is_a_new_pending_source(self):
        first = hammer()
        first_hit = HammerPrayerAttack(witness(first.use, 'first'), (first,))
        second = hammer(use=first.use, round_number=2)
        bank = HammerPrayerBank('battle', (first.source, first_hit, second.source))
        self.assertEqual(bank.pending_ids, (second.source.activation.instance_id,))
        next_hit = HammerPrayerAttack(witness(first.use, 'second'), (second,))
        bank = replace(bank, events=(*bank.events, next_hit))
        self.assertEqual(len(bank.ignitions), 2)
        self.assertEqual(bank.pending_ids, ())

    def test_repeat_ablaze_keeps_an_independent_cause_without_an_extra_wound(self):
        source = hammer()
        attack = HammerPrayerAttack(witness(source.use, conditions=ConditionState(frozenset((Condition.ABLAZE,)))),
            (source,))
        bank = HammerPrayerBank('battle', (source.source, attack))
        result = resolve_condition_application(bank.ignitions[0].application)
        self.assertTrue(result.was_already_present)
        self.assertTrue(result.state.has(Condition.ABLAZE))
        self.assertEqual(attack.attack.resolution.target_state.wounds, 0)
        self.assertEqual(bank.ignitions[0].target_id, 'victim')

    def test_real_new_holder_can_trigger_same_blessed_physical_hammer(self):
        source = hammer()
        moved = replace(source, use=replace(source.use, actor_id='npc'))
        attack = HammerPrayerAttack(witness(moved.use), (moved,))
        self.assertEqual(len(HammerPrayerBank('battle', (source.source, attack)).ignitions), 1)

    def test_other_physical_hammer_does_not_consume_and_cannot_borrow_source(self):
        source = hammer()
        other = use_for(WeaponKind.WARHAMMER, 'npc')
        attack = HammerPrayerAttack(witness(other), ())
        bank = HammerPrayerBank('battle', (source.source, attack))
        self.assertEqual(bank.pending_ids, (source.source.activation.instance_id,))
        self.assertEqual(bank.ignitions, ())
        with self.assertRaises(ValueError):
            HammerPrayerAttack(attack.attack, (source,))

    def test_missing_pending_unknown_and_reused_invocations_are_rejected(self):
        one = hammer()
        two = hammer(use=one.use, round_number=2)
        attack = HammerPrayerAttack(witness(one.use), (one,))
        with self.assertRaises(ValueError):
            HammerPrayerBank('battle', (one.source, two.source, attack))
        with self.assertRaises(ValueError):
            HammerPrayerBank('battle', (attack,))
        with self.assertRaises(ValueError):
            HammerPrayerBank('battle', (one.source, attack, deepcopy(one.source)))
        with self.assertRaises(ValueError):
            HammerPrayerAttack(attack.attack, (one, one))
        after = HammerPrayerAttack(witness(one.use, 'after'), (one,))
        with self.assertRaises(ValueError):
            HammerPrayerBank('battle', (one.source, attack, after))

    def test_suspended_source_waits_and_current_amends_can_enable_first_hit(self):
        source = hammer()
        breach = FaithObservanceEvent('breach', 'pc', 'battle', FaithObservanceKind.BREACH, 'act')
        suspended = replace(source, source=replace(source.source,
            observance=replace(source.source.observance, entries=(breach,))))
        hit = HammerPrayerAttack(witness(source.use, 'suspended'), (suspended,))
        bank = HammerPrayerBank('battle', (source.source, hit))
        self.assertEqual(bank.pending_ids, (source.source.activation.instance_id,))
        self.assertIsNone(hit.ignition)
        amends = FaithObservanceEvent('amends', 'pc', 'battle', FaithObservanceKind.AMENDS, 'amends:act', 'gm')
        restored = replace(source, source=replace(source.source,
            observance=replace(source.source.observance, entries=(breach, amends))))
        hit = HammerPrayerAttack(witness(source.use, 'restored'), (restored,))
        self.assertEqual(replace(bank, events=(*bank.events, hit)).pending_ids, ())
        stale = HammerPrayerAttack(witness(source.use, 'stale'), (source,))
        with self.assertRaises(ValueError):
            replace(bank, events=(*bank.events, stale))

    def test_attack_ids_cannot_be_replayed_or_aliased(self):
        source = hammer()
        attack = HammerPrayerAttack(witness(source.use), (source,))
        with self.assertRaises(ValueError):
            HammerPrayerBank('battle', (source.source, attack, deepcopy(attack)))
        # Re-identifying only the Kernel cannot reuse the same actual Attack.
        same_attack = witness(source.use)
        request = replace(same_attack.request, id='alias:kernel')
        resolution = resolve_kernel_attack(request, SequenceRandom((1,)))
        alias = HammerPrayerAttack(replace(same_attack, request=request, resolution=resolution), ())
        with self.assertRaises(ValueError):
            HammerPrayerBank('battle', (source.source, attack, alias))

    def test_other_prayer_wrong_battle_skill_physical_flag_and_target_fail(self):
        source = hammer()
        actual = witness(source.use)
        for changes in ({'skill':Skill.SHOOTING}, {'skill':'melee'},
                {'request':replace(actual.request, physical_attack=False)},
                {'request':replace(actual.request, target_id='pc')},
                {'resolution':replace(actual.resolution, request_id='foreign')}):
            with self.subTest(changes=changes), self.assertRaises((TypeError, ValueError)):
                replace(actual, **changes)
        winter = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        with self.assertRaises(ValueError):
            HammerPrayerBank('battle', (winter.source,))
        with self.assertRaises(ValueError):
            HammerPrayerBank('foreign', (source.source,))

    def test_forged_outcome_arithmetic_test_and_derived_cache_fail_readmission(self):
        source = hammer()
        actual = witness(source.use, hit=False)
        forged = replace(actual.resolution, attack=replace(actual.resolution.attack, outcome=AttackOutcome.HIT))
        with self.assertRaises((TypeError, ValueError)):
            replace(actual, resolution=forged)
        hit = witness(source.use)
        changed = replace(hit.resolution, attack=replace(hit.resolution.attack, damage=100))
        with self.assertRaises((TypeError, ValueError)):
            replace(hit, resolution=changed)
        corrupt = deepcopy(hit)
        object.__setattr__(corrupt.resolution.attack.attacker_test.trace, 'successes', 2)
        with self.assertRaises((TypeError, ValueError)):
            HammerPrayerAttack(corrupt, (source,))
        attack = deepcopy(HammerPrayerAttack(hit, (source,)))
        object.__setattr__(attack, 'ignition', None)
        with self.assertRaises((TypeError, ValueError)):
            HammerPrayerBank('battle', (source.source, attack))
