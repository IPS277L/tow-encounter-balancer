"""Explicit Faith knowledge sources and independently generated NPC ratings."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.support.oath_sources import source as oath_source
from tests.unit.test_c26_magic_sources import magic_source
from tests.unit.test_faith_sources import faith_talents
from towr.application.dynamic_encounter import NpcSearchSpace
from towr.application.generated_component_compatibility import compatible_preparation_sources
from towr.application.generated_faith_sources import GeneratedFaithSource, matches_faith_source
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.talent_actor_models import validate_generated_talent_execution
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import (
    AcquiredTalent, DeityChoice, DeityId, TalentAcquisition, TalentAcquisitionPhase,
    TalentFunding, TalentOwnerFacts,
)


def faith_source(deity=DeityId.ULRIC, *, origin=TalentOrigin.EMPIRE_HUMAN, free=False):
    talents = ((AcquiredTalent(TalentId.FAITH, (TalentAcquisition(TalentAcquisitionPhase.CREATION,
        TalentFunding.FREE, DeityChoice(deity)),)),) if free else faith_talents(3, deity=deity))
    return GeneratedFaithSource(talents, TalentOwnerFacts(origin=origin), FaithBattleSource('gm:faith', True, 0))


def space(**kwargs):
    return NpcSearchSpace(weapon=(GeneratedWeapon.SWORD,), weapon_count=(1,), armour=(None,), shield=(None,),
        allowed_talents=(), **kwargs)


def with_faith(search_space):
    return next(member for member in (search_space.sample(Random(seed)) for seed in range(24)) if member.faith is not None)


class GeneratedFaithSourceTests(TestCase):
    def test_all_ten_actual_deities_and_acquisitions_are_retained(self):
        for deity in DeityId:
            source = faith_source(deity)
            self.assertEqual(source.talents[0].acquisitions[0].choice, DeityChoice(deity))
            self.assertEqual(len(source.talents[0].acquisitions), 3)
            self.assertTrue(all(row.devotion_confirmed for row in source.talents[0].acquisitions))
            self.assertEqual(replace(source), source)

    def test_missing_origin_spellcasting_or_extra_talent_is_not_repaired(self):
        source = faith_source()
        for facts in (TalentOwnerFacts(), TalentOwnerFacts(origin=TalentOrigin.HUMAN),
                TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN, can_cast_spells=True)):
            with self.subTest(facts=facts), self.assertRaises(ValueError):
                replace(source, talent_facts=facts)
        with self.assertRaises(TypeError):
            replace(source, talents=())
        with self.assertRaises(TypeError):
            replace(source, talents=(*source.talents, magic_source().talent))
        with self.assertRaises(ValueError):
            replace(source, faith=replace(source.faith, miracles_spent=2))
        original = deepcopy(source)
        forged = deepcopy(source)
        object.__setattr__(forged.faith, 'strictures_observed', 1)
        with self.assertRaises((TypeError, ValueError)):
            space(allowed_faith_sources=(forged,))
        self.assertEqual(source, original)

    def test_creation_free_source_keeps_real_origin_instead_of_inventing_empire(self):
        source = faith_source(origin=TalentOrigin.WOOD_ELF, free=True)
        member = with_faith(space(allowed_faith_sources=(source,)))
        self.assertIs(member.talent_facts.origin, TalentOrigin.WOOD_ELF)
        self.assertIs(member.talents[0].acquisitions[0].funding, TalentFunding.FREE)
        self.assertTrue(matches_faith_source(member, source))
        missing = faith_source(origin=None, free=True)
        member = with_faith(space(allowed_faith_sources=(missing,)))
        self.assertIsNone(member.talent_facts.origin)

    def test_source_is_optional_and_does_not_change_empty_source_sampling(self):
        implicit, explicit = space(), space(allowed_faith_sources=())
        left, right = Random(42), Random(42)
        for _ in range(3):
            one, two = implicit.sample(left), explicit.sample(right)
            self.assertEqual(one, two)
            self.assertEqual(left.getstate(), right.getstate())
            self.assertIsNone(one.faith)
        permitted = space(allowed_faith_sources=(faith_source(),))
        members = tuple(permitted.sample(Random(seed)) for seed in range(12))
        self.assertTrue(any(member.faith is None for member in members))
        self.assertTrue(any(member.faith is not None for member in members))
        with self.assertRaisesRegex(ValueError, 'allowed_faith_sources'):
            NpcSearchSpace(allowed_talents=(TalentId.FAITH,))

    def test_real_numeric_skills_and_equipment_stay_dynamic_with_faith(self):
        source = faith_source()
        permitted = NpcSearchSpace(weapon=(GeneratedWeapon.STAFF, GeneratedWeapon.SWORD), weapon_count=(1,),
            armour=(None,), shield=(None,), allowed_talents=(), allowed_faith_sources=(source,))
        members = tuple(member for member in (permitted.sample(Random(seed)) for seed in range(16)) if member.faith is not None)
        self.assertGreater(len({member.weapon_skill for member in members}), 1)
        self.assertGreater(len({member.reason for member in members}), 1)
        self.assertGreater(len({member.willpower for member in members}), 1)
        self.assertGreater(len({member.weapon for member in members}), 1)
        for member in members:
            self.assertTrue(permitted.contains(member))
            self.assertTrue(matches_faith_source(member, source))
            self.assertIn(member.reason, permitted.reason)
            self.assertIn(member.willpower, permitted.willpower)
            self.assertIn(member.endurance, permitted.endurance)
            self.assertFalse(hasattr(member, 'fate'))
            with self.assertRaisesRegex(ValueError, 'execution is not connected'):
                validate_generated_talent_execution(member)

    def test_mutation_and_numeric_resampling_retain_complete_faith_sources(self):
        source = faith_source()
        permitted = space(allowed_faith_sources=(source,))
        member = with_faith(permitted)
        numeric = permitted.resample_numeric((member,), Random(17), bias=.5).composition[0]
        self.assertEqual(numeric.faith, member.faith)
        self.assertEqual(numeric.talents, member.talents)
        self.assertEqual(numeric.weapons, member.weapons)
        self.assertIs(numeric.talent_facts.origin, member.talent_facts.origin)
        self.assertTrue(permitted.contains(numeric))
        for seed in range(4):
            changed = permitted.mutate(member, Random(seed))
            self.assertTrue(permitted.contains(changed))
            if changed.faith is not None:
                self.assertTrue(matches_faith_source(changed, source))

    def test_membership_rejects_missing_required_ratings_and_foreign_gm_sources(self):
        source = faith_source()
        permitted = space(allowed_faith_sources=(source,))
        member = with_faith(permitted)
        for changes in ({'endurance':None}, {'willpower':None},
                {'faith':replace(member.faith, gm_confirmation_id='foreign')}):
            with self.subTest(changes=changes):
                self.assertFalse(permitted.contains(replace(member, **changes)))
        self.assertFalse(space().contains(member))
        with self.assertRaises(ValueError):
            permitted.mutate(replace(member, endurance=None), Random(1))
        with self.assertRaises((TypeError, ValueError)):
            space(allowed_faith_sources=(source, source))

    def test_source_compatibility_preserves_conflicting_origins_and_never_combines_wizard(self):
        source = faith_source()
        self.assertFalse(compatible_preparation_sources(magic_source(), None, None, source))
        self.assertFalse(compatible_preparation_sources(None, None, oath_source(), source))
        self.assertTrue(compatible_preparation_sources(None, None, oath_source(full=False), source))
        permitted = space(allowed_magic_sources=(magic_source(),), allowed_faith_sources=(source,))
        members = tuple(permitted.sample(Random(seed)) for seed in range(12))
        self.assertTrue(all(member.wizard is None or member.faith is None for member in members))

    def test_known_realm_origin_and_declared_numeric_facts_are_not_overwritten(self):
        source = faith_source()
        mounted = space(allowed_faith_sources=(source,), mount=(CombatMount.PEGASUS,),
            rider_kind=(RiderKind.HUMAN, RiderKind.ELF))
        self.assertIs(with_faith(mounted).rider_kind, RiderKind.HUMAN)
        numeric = replace(source, talent_facts=replace(source.talent_facts, weapon_skill=4, reason=5))
        member = with_faith(space(allowed_faith_sources=(numeric,)))
        self.assertEqual((member.weapon_skill, member.reason), (4, 5))
        with self.assertRaises(ValueError):
            space(allowed_faith_sources=(replace(numeric, talent_facts=replace(numeric.talent_facts, reason=99)),))
