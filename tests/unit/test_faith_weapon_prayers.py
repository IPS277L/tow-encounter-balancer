"""Paid physical blessings; no native Faith admission or first-HIT clock."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_prayer_action import started
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import ConditionState
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId, prayer_definition
from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_observance_models import (
    FaithObservanceEvent, FaithObservanceKind, FaithObservanceLedger,
)
from towr.domain.faith_prayer_action_models import (
    FaithPrayerActionRequest, execute_faith_prayer, faith_prayer_declaration,
)
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.faith_weapon_prayer_models import (
    FaithWeaponPrayerSource, FaithWeaponPrayerEffects, SwordJusticeCriminalJudgement,
    SwordJusticeOutcome, SwordJusticeWoundEffect,
)
from towr.domain.injury_models import (
    CharacterInjuryState, CharacterWoundRequest, ProfileInjuryState,
    ProfileNpcType, ProfileWoundRequest, WoundNegationOption,
)
from towr.domain.infection_models import DailyWoundState
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.ranged_weapon_profiles import RangedWeaponHands
from towr.domain.spatial_models import SpatialBattleState, SpatialEntityPlacement, ZoneGraph
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.turn_models import ActionSlotGrant, CombatActionSlotRequest
from towr.domain.weapon_catalog import WeaponKind, weapon_profile
from towr.domain.weapon_inventory_models import (
    WeaponGrip, WeaponItemLocation, WeaponItemSource, WeaponInventoryState, initial_weapon_inventory,
)
from towr.domain.weapon_use_models import build_weapon_use
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest, CharacterWoundLifecycleCompletionRequest,
)
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.turn_resolution import reserve_combat_action_slot
from towr.rules.wound_lifecycle_resolution import (
    roll_character_wound_lifecycle, complete_character_wound_lifecycle,
)


def use_for(kind, actor='pc'):
    grip = (WeaponGrip.BOTH if weapon_profile(kind).hands is RangedWeaponHands.TWO_HANDED
        else WeaponGrip.LEFT)
    inventory = initial_weapon_inventory(actor, (
        WeaponItemSource('held', kind, WeaponItemLocation.HELD, grip),))
    return build_weapon_use(actor, inventory, inventory.items[0].id)


def blessing(prayer, kind, *, use=None, round_number=1):
    use = use_for(kind) if use is None else use
    actor = use.actor_id
    ledger = FaithObservanceLedger(FaithFavourSource(actor, 'battle',
        faith_talents(3, deity=prayer_definition(prayer).deity),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN), FaithBattleSource('gm', True, 0)))
    start = started(actor, round=round_number)
    clock = reserve_combat_action_slot(CombatActionSlotRequest('reserve', start.state, actor,
        faith_prayer_declaration(prayer), ActionSlotGrant.STANDARD)).state
    action = 'prayer:' + str(round_number)
    invocation = PrayerInstance('invocation:' + str(round_number), actor, 'battle', prayer,
        (use.primary_item_id,), round_number, start.request_id,
        source=ledger.miracles.access, activation_action_id=action, weapon_use=use)
    payment = execute_faith_prayer(FaithPrayerActionRequest(action, ledger, clock, start,
        ConditionState(), 1, invocation, ()))
    battlefield = PcBattlefieldState(SpatialBattleState(ZoneGraph(('near',)), (
        SpatialEntityPlacement(actor, 'allies', 'near'),
        SpatialEntityPlacement('victim', 'enemies', 'near')), round_number=round_number), ())
    return FaithWeaponPrayerSource(PaidPrayerEffectSource(payment, ledger, battlefield), use)


class FaithWeaponPrayerTests(TestCase):
    def test_same_components_support_pc_and_npc_owners(self):
        for actor in ('pc', 'npc'):
            for prayer, kind in ((PrayerId.WINTERS_BITE, WeaponKind.AXE),
                    (PrayerId.HAMMER_OF_SIGMAR, WeaponKind.WARHAMMER),
                    (PrayerId.SWORD_OF_JUSTICE, WeaponKind.SWORD)):
                with self.subTest(actor=actor, prayer=prayer):
                    result = FaithWeaponPrayerEffects((blessing(prayer, kind, use=use_for(kind, actor)),))
                    self.assertEqual(result.sources[0].use.actor_id, actor)

    def test_three_printed_properties_are_distinct(self):
        for prayer, kind, expected in (
            (PrayerId.WINTERS_BITE, WeaponKind.AXE, (1, True, False)),
            (PrayerId.HAMMER_OF_SIGMAR, WeaponKind.WARHAMMER, (0, True, False)),
            (PrayerId.SWORD_OF_JUSTICE, WeaponKind.SWORD, (0, False, True)),
        ):
            with self.subTest(prayer=prayer):
                result = FaithWeaponPrayerEffects((blessing(prayer, kind),))
                self.assertEqual((result.damage_bonus, result.magical, result.ignores_armour), expected)

    def test_all_closed_printed_families(self):
        for prayer, kinds in (
            (PrayerId.WINTERS_BITE, (WeaponKind.AXE, WeaponKind.GREATAXE,
                WeaponKind.THROWING_AXE, WeaponKind.HEADSMANS_AXE)),
            (PrayerId.HAMMER_OF_SIGMAR, (WeaponKind.WARHAMMER, WeaponKind.GREATHAMMER,
                WeaponKind.GROTARGGS_HAMMER)),
            (PrayerId.SWORD_OF_JUSTICE, (WeaponKind.SWORD, WeaponKind.GREATSWORD,
                WeaponKind.DUELLIST_BLADES, WeaponKind.SWORD_OF_JUSTICE)),
        ):
            for kind in kinds:
                with self.subTest(prayer=prayer, kind=kind):
                    self.assertEqual(blessing(prayer, kind).use.kind, kind)

    def test_unrelated_weapon_category_is_rejected(self):
        for prayer in (PrayerId.WINTERS_BITE, PrayerId.HAMMER_OF_SIGMAR, PrayerId.SWORD_OF_JUSTICE):
            for kind in (WeaponKind.STAFF, WeaponKind.PICKAXE, WeaponKind.DAGGER):
                with self.subTest(prayer=prayer, kind=kind), self.assertRaises(ValueError):
                    blessing(prayer, kind)

    def test_different_same_named_unit_cannot_borrow_blessing(self):
        source = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        with self.assertRaises(ValueError):
            replace(source, use=use_for(WeaponKind.AXE, 'npc'))

    def test_real_physical_transfer_keeps_prayer(self):
        source = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        # The transfer owner supplies this actual inventory. Origin remains
        # that of the original item; it is not a current-owner authorization.
        transferred = build_weapon_use('npc', source.use.inventory, source.item_id)
        current = replace(source, use=transferred)
        self.assertEqual(FaithWeaponPrayerEffects((current,)).damage_bonus, 1)

    def test_same_unit_id_cannot_hide_replaced_immutable_source(self):
        source = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        item = source.use.primary
        replaced_item = replace(item, source=replace(item.source, kind=WeaponKind.SWORD))
        forged = build_weapon_use('npc', WeaponInventoryState((replaced_item,)), item.id)
        with self.assertRaises(ValueError):
            replace(source, use=forged)

    def test_dropped_or_unarmed_use_grants_no_blessing(self):
        source = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        with self.assertRaises(ValueError):
            replace(source, use=build_weapon_use('pc', source.use.inventory, None))
        dropped = replace(source.use.primary, location=WeaponItemLocation.DROPPED, grip=None)
        with self.assertRaises(ValueError):
            build_weapon_use('pc', WeaponInventoryState((dropped,)), dropped.id)

    def test_current_observance_suspends_and_amends_restore(self):
        source = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        ledger = source.source.observance
        breach = FaithObservanceEvent('breach', 'pc', 'battle', FaithObservanceKind.BREACH, 'observed:act')
        suspended = replace(ledger, entries=(breach,))
        current = replace(source, source=replace(source.source, observance=suspended))
        self.assertEqual(FaithWeaponPrayerEffects((current,)).damage_bonus, 0)
        amends = FaithObservanceEvent('amends', 'pc', 'battle', FaithObservanceKind.AMENDS,
            'gm:amends', 'gm')
        current = replace(current, source=replace(current.source,
            observance=replace(suspended, entries=(breach, amends))))
        self.assertEqual(FaithWeaponPrayerEffects((current,)).damage_bonus, 1)

    def test_repeated_independent_prayers_retain_sources_but_maximum_bonus(self):
        one = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        two = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE, use=one.use, round_number=2)
        effects = FaithWeaponPrayerEffects((one, two))
        self.assertEqual(len(effects.sources), 2)
        self.assertEqual(effects.damage_bonus, 1)
        with self.assertRaises(ValueError):
            FaithWeaponPrayerEffects((one, deepcopy(one)))

    def test_sources_cannot_mix_stale_and_current_owner_observance(self):
        first = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE)
        second = blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE, use=first.use, round_number=2)
        breach = FaithObservanceEvent('breach', 'pc', 'battle', FaithObservanceKind.BREACH, 'act')
        second = replace(second, source=replace(second.source,
            observance=replace(second.source.observance, entries=(breach,))))
        with self.assertRaises(ValueError):
            FaithWeaponPrayerEffects((first, second))

    def test_copied_tampered_payment_is_rejected(self):
        source = deepcopy(blessing(PrayerId.WINTERS_BITE, WeaponKind.AXE))
        object.__setattr__(source.source.payment, 'prayers', ())
        with self.assertRaises((TypeError, ValueError)):
            FaithWeaponPrayerEffects((source,))

    def test_criminal_effect_retains_real_profile_wound_and_explicit_judgement(self):
        source = blessing(PrayerId.SWORD_OF_JUSTICE, WeaponKind.SWORD)
        request = ProfileWoundRequest('actual:wound', ProfileNpcType.BRUTE,
            ProfileInjuryState(0, 3), target_id='victim')
        wound = resolve_profile_wound(request)
        judgement = SwordJusticeCriminalJudgement('gm:criminal', 'battle', 'victim',
            SwordJusticeOutcome.DEFENCELESS)
        effect = SwordJusticeWoundEffect(source, judgement, wound, request)
        self.assertIs(effect.judgement.outcome, SwordJusticeOutcome.DEFENCELESS)
        self.assertFalse(wound.state.defeated)
        self.assertEqual(wound.state.conditions, ConditionState())
        with self.assertRaises(ValueError):
            replace(effect, judgement=replace(judgement, target_id='other'))
        with self.assertRaises(TypeError):
            replace(effect, wound=True)
        with self.assertRaises(TypeError):
            replace(effect, judgement=True)

    def test_criminal_judgement_rejects_inactive_or_other_prayer(self):
        sword = blessing(PrayerId.SWORD_OF_JUSTICE, WeaponKind.SWORD)
        request = ProfileWoundRequest('wound', ProfileNpcType.BRUTE,
            ProfileInjuryState(0, 3), target_id='victim')
        effect = SwordJusticeWoundEffect(sword, SwordJusticeCriminalJudgement('gm', 'battle',
            'victim', SwordJusticeOutcome.DEFEATED), resolve_profile_wound(request), request)
        breach = FaithObservanceEvent('breach', 'pc', 'battle', FaithObservanceKind.BREACH, 'act')
        inactive = replace(sword, source=replace(sword.source,
            observance=replace(sword.source.observance, entries=(breach,))))
        for source in (inactive, blessing(PrayerId.HAMMER_OF_SIGMAR, WeaponKind.WARHAMMER)):
            with self.subTest(source=source.source.activation.prayer_id), self.assertRaises(ValueError):
                replace(effect, source=source)

    def test_criminal_effect_accepts_character_wound_and_rejects_cancelled_profile_wound(self):
        source = blessing(PrayerId.SWORD_OF_JUSTICE, WeaponKind.SWORD)
        judgement = SwordJusticeCriminalJudgement('gm', 'battle', 'victim', SwordJusticeOutcome.DEFENCELESS)
        roll = roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest('roll', 'victim',
            CharacterWoundRequest('actual:wound', CharacterInjuryState())), SequenceRandom([1]))
        completion = complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest(
            'complete', roll, roll.wound_result.state, DailyWoundState('day', 'victim'), 'register'))
        self.assertEqual(SwordJusticeWoundEffect(source, judgement, completion).wound, completion)

        class Negate:
            def choose_profile_wound_negation(self, **_):
                return 'negate'

        request = ProfileWoundRequest('profile:wound', ProfileNpcType.BRUTE, ProfileInjuryState(0, 3),
            target_id='victim', negation_options=(WoundNegationOption('negate'),))
        cancelled = resolve_profile_wound(request, decisions=Negate())
        with self.assertRaises(ValueError):
            SwordJusticeWoundEffect(source, judgement, cancelled, request)
