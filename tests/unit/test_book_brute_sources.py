"""Complete book examples, GM1.1 VII148/169/182, using ordinary arrival admission."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.unit.test_faith_reinforcement_json import parse, spec, validator
from towr.adapters._faith_reinforcement_json import reinforcements_document
from towr.domain.book_brute_sources import (
    TrollVariant, WightGuardArmament, dragon_ogre_creature_source,
    troll_creature_source, wight_guard_creature_source,
)
from towr.domain.brute_wound_models import BruteRegenerationKind
from towr.domain.faith_creature_source_models import CreatureCharacteristics, CreatureSkills
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_reinforcement_arrival_models import validate_reinforcement_creature_execution_source
from towr.domain.ranged_weapon_profiles import RangedWeaponHands, RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip


def cards():
    return (*tuple(troll_creature_source('gm:book', variant=variant) for variant in TrollVariant),
        dragon_ogre_creature_source('gm:book'), *tuple(wight_guard_creature_source('gm:book',
            armament=armament) for armament in WightGuardArmament))


class BookBruteSourceTests(TestCase):
    def test_troll_cards_preserve_182_and_distinct_variant_bands(self):
        for variant in TrollVariant:
            with self.subTest(variant=variant):
                card = troll_creature_source('gm:troll', variant=variant)
                self.assertEqual(card.characteristics, CreatureCharacteristics(3, 1, 5, 4, 2, 3, 1, 1))
                self.assertEqual(card.skills, CreatureSkills(4, 1, 1, 1, 4, 1, 1, 4, 2, 1, 3, 1, 2, 1, 1, 1))
                self.assertIs(card.speed, MovementSpeed.NORMAL)
                self.assertEqual(card.definition.wound_limit, 3)
                self.assertEqual(card.definition.resilience.total, 6 if variant is TrollVariant.STONE else 5)
                self.assertEqual(card.definition.resilience.without_armour, 4)
                bands = card.definition.brute_wounds
                self.assertTrue(bands.stupidity and bands.fearsome and bands.vomit)
                self.assertIs(bands.regeneration, BruteRegenerationKind.TROLL)
                self.assertIs(bands.stone_troll, variant is TrollVariant.STONE)
                self.assertIs(bands.river_troll, variant is TrollVariant.RIVER)
                self.assertEqual(card.weapons[0].kind, WeaponKind.LARGE_CLUB)
                self.assertEqual(card.weapons[0].initial_grip, WeaponGrip.RIGHT)
                attack, = card.definition.attacks
                self.assertEqual((attack.test_profile.base_dice, attack.test_profile.threshold, attack.damage.base), (3, 4, 6))
                self.assertIn(':VII:182:', attack.source_rule_id)
                protection, = card.definition.protection
                self.assertEqual((protection.skill, protection.test_profile.base_dice, protection.test_profile.threshold),
                    (Skill.ATHLETICS, 3, 3))

    def test_dragon_ogre_148_keeps_two_distinct_real_attack_modes(self):
        card = dragon_ogre_creature_source('gm:dragon-ogre')
        self.assertEqual(card.characteristics, CreatureCharacteristics(4, 2, 5, 5, 2, 4, 3, 3))
        self.assertEqual(card.skills, CreatureSkills(5, 2, 2, 2, 4, 2, 2, 4, 2, 2, 5, 2, 5, 2, 4, 2))
        self.assertIs(card.speed, MovementSpeed.FAST)
        self.assertEqual(card.definition.wound_limit, 4)
        self.assertEqual(card.definition.resilience.total, 8)
        self.assertIsNone(card.shield_hand)
        primary, natural = card.definition.attacks
        self.assertEqual((primary.test_profile.base_dice, primary.test_profile.threshold, primary.damage.base), (4, 5, 7))
        self.assertEqual(primary.hands, RangedWeaponHands.TWO_HANDED)
        self.assertIn(':VII:148:', primary.source_rule_id)
        self.assertEqual((natural.test_profile.base_dice, natural.test_profile.threshold, natural.damage.base), (4, 5, 5))
        self.assertIsNone(natural.hands)
        bands = card.definition.brute_wounds
        self.assertTrue(bands.fearsome and bands.quickening_storm)
        claws, = bands.natural_attacks
        self.assertEqual(claws.id, natural.id)
        self.assertTrue(claws.untargeted_enemies)
        self.assertEqual(claws.disabled_from_wounds, 2)

    def test_wight_guard_169_selects_one_weapon_and_shield_or_two_handed(self):
        for armament in WightGuardArmament:
            with self.subTest(armament=armament):
                card = wight_guard_creature_source('gm:wight', armament=armament)
                self.assertEqual(card.characteristics, CreatureCharacteristics(3, 3, 4, 4, 2, 2, 2, 2))
                self.assertEqual(card.skills, CreatureSkills(4, 4, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 1))
                shield = armament is WightGuardArmament.KHOPESH
                self.assertEqual(card.definition.resilience.total, 6 if shield else 5)
                self.assertEqual(card.shield_hand, WeaponGrip.LEFT if shield else None)
                self.assertIs(card.speed, MovementSpeed.SLOW)
                self.assertEqual(card.definition.wound_limit, 2)
                self.assertTrue(card.undead)
                bands = card.definition.brute_wounds
                self.assertTrue(bands.undead_warlord and bands.sundering_blow and bands.fearsome)
                attack, = card.definition.attacks
                self.assertEqual((attack.test_profile.base_dice, attack.test_profile.threshold, attack.damage.base),
                    (3, 4, 5 if shield else 6))
                self.assertIn(':VII:169:', attack.source_rule_id)
                self.assertEqual(tuple((row.skill,row.test_profile.base_dice,row.test_profile.threshold)
                    for row in card.definition.protection), ((Skill.DEFENCE, 3, 4), (Skill.ATHLETICS, 2, 3)))

    def test_all_variants_admit_full_sources_with_bound_physical_equipment_and_json(self):
        sources = tuple(spec(identifier=f'card:{index}', npc=card) for index, card in enumerate(cards()))
        wire = reinforcements_document(sources)
        validator().validate(wire)
        self.assertEqual(parse(json.loads(json.dumps(wire))), sources)
        self.assertEqual(reinforcements_document(parse(wire)), wire)
        for spec_source in sources:
            card = spec_source.npc
            with self.subTest(card=card.definition.id):
                validate_reinforcement_creature_execution_source(card)
                for side in CombatSide:
                    initial = card.initial_snapshot('body', side)
                    self.assertIs(initial.definition.injury_policy, TargetInjuryPolicy.BRUTE)
                    self.assertEqual(initial.state.injury.wounds, 0)
                    self.assertEqual(initial.state.side, side)
                    self.assertEqual(initial.state.weapon_inventory.active.kind, card.weapons[0].kind)
                    self.assertFalse(hasattr(initial.state, 'fate'))
                    self.assertTrue(initial.definition.resilience.is_armoured)
                    self.assertTrue(all(row.range_max is RangedWeaponRange.CLOSE for row in initial.definition.attacks))
                # Canonical weapon binding rejects a forged primary Damage row.
                primary, *others = card.definition.attacks
                changed = replace(card, definition=replace(card.definition, attacks=(replace(primary,
                    damage=replace(primary.damage, base=primary.damage.base+1)), *others)))
                with self.assertRaisesRegex(ValueError, 'canonical primary mechanics'):
                    validate_reinforcement_creature_execution_source(changed)

    def test_paid_arrival_retains_actual_card_attack_and_resilience(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_melee_result_models import PcMeleeStep, prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.pc_npc_weapon_inventory import npc_selected_weapon_profile
        for card in cards():
            with self.subTest(card=card.definition.id):
                description = reinforcement_source()
                field = description.battlefield
                context = field.faith_context
                offer, = context.miracle_offers
                arrival = replace(offer.reinforcements[0], npc=card)
                offer = replace(offer, reinforcements=(arrival,))
                description = replace(description, battlefield=replace(field,
                    faith_context=replace(context, miracle_offers=(offer,))))
                before = prepare_pc_melee_state(description)
                proof = build_pc_miracle(before, 'pc', offer.id)
                state = PcMeleeStep(before, proof).state
                actor = state.reinforcements[0].source.actor_id
                self.assertEqual(pc_npc_creature_source(state, actor), card)
                self.assertEqual(npc_selected_weapon_profile(state, actor), card.definition.attacks[0])
                self.assertEqual(npc_current_resilience(state, actor).total, card.definition.resilience.total)
