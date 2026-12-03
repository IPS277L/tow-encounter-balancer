"""Finite execution checks over genuine existing Prayer source builders."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from unittest import TestCase

from tests.integration.test_pc_world_prayers import initial
from tests.integration.test_pc_morr_combat import Constant
from tests.unit.test_faith_healing_prayers import attempt
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_healing_prayer_models import (
    ShallyaHealingHistory, FaithHealingBoundary, FaithHealingMoment,
)
from towr.domain.pc_melee_result_models import PcMeleeStep, validate_pc_melee_state_source
from towr.domain.pc_prayer_intent_models import PcFaithPrayerChoice
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
from towr.rules.test_resolution import KeepAllFailures


class CountedConstant(Constant):
    def __init__(self, value=1):
        super().__init__(value)
        self.calls = 0

    def randint(self, low, high):
        self.calls += 1
        return super().randint(low, high)


class PcPrayerChoiceTests(TestCase):
    def test_choice_is_finite_exact_and_immutable(self):
        choice = PcFaithPrayerChoice('pc', PrayerId.STAGS_LEAP, ('pc',))
        self.assertEqual(replace(deepcopy(choice)), choice)
        with self.assertRaises(FrozenInstanceError): choice.actor_id = 'other'
        for kwargs in ({'target_ids': ['pc']}, {'target_ids': ('pc', 'pc')},
                {'prayer_id': PrayerId.RANALDS_LUCK}, {'optional_test': 1},
                {'touch_hand': WeaponGrip.BOTH}, {'wound_sequence': True},
                {'ailment_ids': ('same', 'same')}):
            with self.subTest(kwargs=kwargs), self.assertRaises((ValueError, TypeError)):
                replace(choice, **kwargs)

    def test_history_eligibility_uses_actual_success_cooldown_and_dawn(self):
        failed = attempt(0)
        history = ShallyaHealingHistory((failed,))
        self.assertFalse(history.may_attempt('pc', 'patient', 'injury:patient:1'))
        self.assertTrue(history.may_attempt('npc', 'patient', 'injury:patient:1'))
        dawn = FaithHealingBoundary('dawn', 'gm:dawn', 'day:1', 'day:2', FaithHealingMoment.DAWN)
        self.assertTrue(ShallyaHealingHistory((failed, dawn)).may_attempt('pc', 'patient', 'injury:patient:1'))
        successful = ShallyaHealingHistory((attempt(1), dawn))
        self.assertFalse(successful.may_attempt('npc', 'patient', 'injury:patient:1'))
        with self.assertRaises(ValueError):
            successful.validate_next_attempt('npc', 'patient', 'injury:patient:1')
        damaged = deepcopy(history)
        object.__setattr__(damaged, '_cooldowns', frozenset())
        with self.assertRaises(ValueError): damaged.may_attempt('pc', 'patient', 'injury:patient:1')


class PcPrayerExecutionTests(TestCase):
    def test_tears_executes_over_actual_accepted_wound_and_protected_body(self):
        from tests.integration.test_pc_deferred_tears import wounded_healer
        from towr.domain.faith_healing_prayer_models import ShallyaTearsOutcome
        before = wounded_healer()
        original = before.participant('pc')
        self.assertFalse(original.injury.wounds[0].healed)
        rng = CountedConstant()
        proof = execute_pc_prayer_choice(before, PcFaithPrayerChoice('healer', PrayerId.SHALLYAS_TEARS,
            ('pc',), wound_sequence=1), rng, KeepAllFailures())
        self.assertIs(proof.effect.healing.outcome, ShallyaTearsOutcome.IMMEDIATE)
        self.assertIsNone(proof.action.actor_fate)
        self.assertEqual(proof.test_fates, ())
        after = PcMeleeStep(before, proof).state
        self.assertTrue(after.participant('pc').injury.wounds[0].healed)
        self.assertEqual(after.participant('pc').fate, original.fate)
        self.assertEqual(after.participant('pc').weapon_inventory, original.weapon_inventory)
        self.assertEqual(after.morr_protections[0].state, after.participant('pc').injury)
        validate_pc_melee_state_source(after)
        with self.assertRaises(ValueError): PcMeleeStep(after, proof)

    def test_summon_portal_morr_martyr_tangle_and_last_rites_reuse_existing_owners(self):
        from tests.unit.test_pc_prayer_action import description
        from tests.integration.test_pc_summons import priest_scene
        from tests.integration.test_pc_portal_prayer import scene as portal_scene
        from tests.unit.test_pc_last_rites_sources import scene as rites_scene
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone
        from towr.domain.pc_morr_prayer_models import PcMorrPrayerResult
        base = description(PrayerId.TANGLEFOOT)
        prepared = prepare_pc_melee_state(base)
        zone = prepared.battlefield.spatial.placement_for('pc').zone_id
        context = base.battlefield.faith_context
        world = FaithWorldContext(context.gm_confirmation_id, ('pc', 'minion1'),
            vegetation=(VegetatedPrayerZone('gm:vegetation', zone, True),))
        tangle = prepare_pc_melee_state(replace(base, battlefield=replace(base.battlefield,
            faith_context=replace(context, world=world))))
        # This is the existing fixture's actual original before frame, not a
        # state with a borrowed history or reconstructed future body.
        portal = portal_scene().history[0].action.source_request.source
        cases = ((PrayerId.TANGLEFOOT, tangle, zone),
            (PrayerId.HOWL_OF_THE_WOLF, prepare_pc_melee_state(priest_scene()), 'pc'),
            (PrayerId.STAY_MORRS_HAND, prepare_pc_melee_state(description(PrayerId.STAY_MORRS_HAND)), 'minion1'),
            (PrayerId.MARTYR, prepare_pc_melee_state(description(PrayerId.MARTYR)), 'minion1'),
            (PrayerId.PORTALS_THRESHOLD, portal, 'actual:circle'),
            (PrayerId.LAST_RITES, prepare_pc_melee_state(rites_scene()), 'minion1'))
        for prayer, before, target in cases:
            with self.subTest(prayer=prayer):
                rng = CountedConstant()
                proof = execute_pc_prayer_choice(before, PcFaithPrayerChoice('pc', prayer, (target,)), rng, KeepAllFailures())
                self.assertIs(proof.source_request.source, before)
                if prayer is PrayerId.STAY_MORRS_HAND:
                    self.assertIs(type(proof), PcMorrPrayerResult)
                else:
                    self.assertIs(proof.effect.source.activation.prayer_id, prayer)
                self.assertEqual(rng.calls, 0)

    def test_existing_world_families_use_their_declared_finite_subjects(self):
        from towr.domain.faith_world_prayer_models import WindsMode
        cases = ((PrayerId.RHYAS_SHELTER, 'refuge', None),
            (PrayerId.RHYAS_HARVEST, 'food:1', None),
            (PrayerId.WINDS_FAIR_AND_FOUL, 'ship:visible', 'ship'),
            (PrayerId.SHACKLES_OF_TRUTH, 'gaze:held', 'minion1'),
            (PrayerId.EAGLES_EYES, 'eagle', None))
        for prayer, subject, target in cases:
            with self.subTest(prayer=prayer):
                before, actor = initial(prayer)
                rng = CountedConstant()
                proof = execute_pc_prayer_choice(before, PcFaithPrayerChoice(actor, prayer,
                    (target or actor,), subject, winds_mode=WindsMode.FOUL
                        if prayer is PrayerId.WINDS_FAIR_AND_FOUL else WindsMode.FAIR), rng, KeepAllFailures())
                self.assertIs(proof.action.source_request.source, before)
                self.assertEqual(proof.effect.source.activation.prayer_id, prayer)
                self.assertEqual(rng.calls, 0)

    def test_existing_ongoing_weapon_and_object_families_use_actual_payment_without_dice(self):
        from tests.unit.test_pc_prayer_action import description
        from tests.integration.test_pc_object_prayers import initial as object_initial
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        prayers = (PrayerId.HOARFROSTS_CHILL, PrayerId.STAGS_LEAP, PrayerId.HEED_NOT_THE_WITCH,
            PrayerId.WATERWALK, PrayerId.SHIELD_OF_MYRMIDIA, PrayerId.WINTERS_BITE,
            PrayerId.HAMMER_OF_SIGMAR, PrayerId.SWORD_OF_JUSTICE,
            PrayerId.AN_INVITATION, PrayerId.TRUTH_WILL_OUT, PrayerId.BLAZING_SUN)
        for prayer in prayers:
            with self.subTest(prayer=prayer):
                before = (object_initial(prayer)[0] if prayer in (PrayerId.AN_INVITATION, PrayerId.TRUTH_WILL_OUT)
                    else prepare_pc_melee_state(description(prayer)))
                target = ('actual:lock' if prayer is PrayerId.AN_INVITATION else
                    before.participant('pc').weapon_inventory.active_item_id if prayer in
                        (PrayerId.WINTERS_BITE, PrayerId.HAMMER_OF_SIGMAR, PrayerId.SWORD_OF_JUSTICE) else 'pc')
                rng = CountedConstant()
                proof = execute_pc_prayer_choice(before, PcFaithPrayerChoice('pc', prayer, (target,)), rng, KeepAllFailures())
                self.assertIs(proof.action.source_request.source, before)
                self.assertEqual(proof.effect.source.activation.prayer_id, prayer)
                self.assertEqual(rng.calls, 0)

    def test_beacon_drowned_and_bitter_keep_actual_preparations_and_test_receipts(self):
        from tests.integration.test_pc_prayer_test_fate import configured
        from tests.unit.test_pc_prayer_action import description
        from tests.integration.test_pc_drowned_prayer import initial as drowned_initial
        from tests.integration.test_pc_ailment_prayers import initial as bitter_initial
        from towr.domain.pc_hand_use_models import pc_actor_free_hands
        from towr.domain.pc_ailment_prayer_models import pc_ailment_state
        before = configured(description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE))
        proof = execute_pc_prayer_choice(before, PcFaithPrayerChoice('pc', PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE,
            ('pc',)), CountedConstant(), KeepAllFailures())
        self.assertEqual(len(proof.test_fates), 1)
        self.assertEqual(proof.effect.result.test.source.actor_id, 'pc')
        before = drowned_initial()
        proof = execute_pc_prayer_choice(before, PcFaithPrayerChoice('pc', PrayerId.DROWNED_MANS_FACE,
            ('minion1',)), CountedConstant(), KeepAllFailures())
        self.assertEqual(len(proof.test_fates), 1)
        self.assertEqual(proof.effect.result.source.endurance.actor_id, 'minion1')
        before, actor, target = bitter_initial()
        proof = execute_pc_prayer_choice(before, PcFaithPrayerChoice(actor, PrayerId.BITTER_CARTHASIS,
            (target,), touch_hand=pc_actor_free_hands(before, actor)[0],
            ailment_ids=tuple(row.id for row in pc_ailment_state(before, target).ailments),
            bitter_treatment_id='actual:treatment'), CountedConstant(), KeepAllFailures())
        self.assertEqual(len(proof.test_fates), 1)
        self.assertEqual(proof.effect.result.cured_ids, ('actual:disease', 'actual:poison'))

    def test_pc_ally_and_enemy_tests_keep_paid_source_rng_fate_and_cold_journal(self):
        cases = ((PrayerId.LORD_OF_THE_WILD, 'pc', 'guard'),
            (PrayerId.RHYAS_CHILDREN, 'ally', None),
            (PrayerId.RICH_MAN_POOR_MAN_BEGGAR_THIEF, 'enemy', 'setting'))
        for prayer, role, subject in cases:
            with self.subTest(prayer=prayer, role=role):
                before, actor = initial(prayer, role=role)
                choice = PcFaithPrayerChoice(actor, prayer, ('beast',) if subject == 'guard' else (actor,),
                    subject, optional_test=prayer is not PrayerId.LORD_OF_THE_WILD)
                rng = CountedConstant()
                proof = execute_pc_prayer_choice(before, choice, rng, KeepAllFailures())
                self.assertIs(proof.action.source_request.source, before)
                self.assertGreater(rng.calls, 0)
                self.assertTrue(proof.action.prayer.slot.executed)
                self.assertEqual(len(proof.test_fates), int(role == 'pc'))
                if role != 'pc': self.assertIsNone(proof.action.actor_fate)
                after = PcMeleeStep(before, proof).state
                self.assertIs(after.history[-1], proof)
                self.assertEqual(replace(deepcopy(proof)), proof)
                validate_pc_melee_state_source(after)
                with self.assertRaises(ValueError): PcMeleeStep(after, proof)

    def test_missing_declared_offer_rejects_before_any_rng_or_payment(self):
        before, actor = initial(PrayerId.LORD_OF_THE_WILD)
        rng = CountedConstant()
        choice = PcFaithPrayerChoice(actor, PrayerId.LORD_OF_THE_WILD, ('beast',), 'missing:order')
        with self.assertRaisesRegex(ValueError, 'declared source'):
            execute_pc_prayer_choice(before, choice, rng, KeepAllFailures())
        self.assertEqual(rng.calls, 0)
        self.assertEqual(before.history, ())

    def test_optional_world_test_can_be_declined_without_dice_or_fate(self):
        before, actor = initial(PrayerId.RHYAS_CHILDREN)
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        # No optional roll means no invented/requisite Willpower profile.
        member = before.source.party[0]
        member = replace(member, pc=replace(member.pc, reason=None, willpower=None))
        before = prepare_pc_melee_state(replace(before.source, party=(member,)))
        rng = CountedConstant()
        proof = execute_pc_prayer_choice(before,
            PcFaithPrayerChoice(actor, PrayerId.RHYAS_CHILDREN, (actor,)), rng, KeepAllFailures())
        self.assertIsNone(proof.effect.effect.willpower)
        self.assertEqual(proof.test_fates, ())
        self.assertEqual(rng.calls, 0)
