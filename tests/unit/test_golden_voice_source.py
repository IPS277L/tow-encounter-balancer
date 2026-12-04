"""Heard samples, real Lore and paid/free Golden Voice acquisition sources."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.support.talent_sources import paid_talent, free_talent
from tests.unit.test_talent_actor_source import player, npc
from towr.domain.golden_voice_models import (
    HeardSound, GoldenVoiceSource, GoldenVoiceOpportunity, GoldenVoiceKind as K,
    GoldenVoiceCost as C, validate_golden_voice_source, use_golden_voice,
)
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_actor_models import generated_talent_owner_facts
from towr.domain.talent_models import TalentOwnerFacts, TalentLoreFact
from towr.application.generated_voice_sources import GeneratedVoiceSource
from tests.unit.test_generated_npc_talent_generation import space


GOLDEN = (paid_talent(TalentId.GOLDEN_VOICE),)
MUSIC = TalentOwnerFacts(lores=(TalentLoreFact('music'),))


def voice_source(*, music=False, available=True):
    sample = HeardSound('heard:bell', 'gm:heard', 'A bell heard at the gate')
    offers = (GoldenVoiceOpportunity('imitate:incidental', 'gm:free', K.IMITATE, C.INCIDENTAL, sample.id),
        GoldenVoiceOpportunity('imitate:paid', 'gm:action', K.IMITATE, C.IMPROVISE, sample.id))
    if music:
        offers = (*offers, GoldenVoiceOpportunity('music:paid', 'gm:music', K.PRACTISE_MUSIC, C.IMPROVISE))
    return GoldenVoiceSource('gm:voice', available, (sample,), offers)


class GoldenVoiceSourceTests(TestCase):
    def test_paid_voice_with_allies_pool_samples_only_eligible_fellowship(self):
        bundle = GeneratedVoiceSource(GOLDEN, voice_source())
        search = space(allowed_talents=(TalentId.ALLIES_IN_ARMS,), fellowship=(2, 3, 4),
            allowed_voice_sources=(bundle,))
        selected_allies = set()
        for seed in range(32):
            with self.subTest(seed=seed):
                selected = search.sample(Random(seed), required_voice=bundle)
                self.assertEqual(generated_talent_owner_facts(selected).fellowship, 4)
                self.assertEqual(selected.voice, bundle.voice)
                self.assertIn(GOLDEN[0], selected.talents)
                self.assertTrue(search.contains(selected))
                selected_allies.add(any(row.id is TalentId.ALLIES_IN_ARMS for row in selected.talents))
        self.assertEqual(selected_allies, {False, True})

    def test_other_sources_declared_fellowship_filters_paid_but_allows_free_voice(self):
        from tests.support.oath_sources import source as oath_source
        from tests.unit.test_generated_faith_sources import faith_source
        from towr.application.generated_component_compatibility import compatible_preparation_sources
        paid = GeneratedVoiceSource(GOLDEN, voice_source())
        free = GeneratedVoiceSource((free_talent(TalentId.GOLDEN_VOICE),), voice_source())
        oath = oath_source(full=False)
        oath = replace(oath, talent_facts=replace(oath.talent_facts, fellowship=3))
        faith = faith_source()
        faith = replace(faith, talent_facts=replace(faith.talent_facts, fellowship=3))
        original = deepcopy((oath, faith, paid, free))
        for kind, external in (('oath', oath), ('faith', faith)):
            with self.subTest(kind=kind):
                kwargs = {kind: external}
                self.assertFalse(compatible_preparation_sources(None, None,
                    kwargs.get('oath'), kwargs.get('faith'), voice=paid))
                self.assertTrue(compatible_preparation_sources(None, None,
                    kwargs.get('oath'), kwargs.get('faith'), voice=free))
                self.assertEqual(external.talent_facts.fellowship, 3)
        self.assertEqual((oath, faith, paid, free), original)

    def test_sampling_preserves_fixed_gm_fellowship_instead_of_upgrading_it(self):
        from tests.support.oath_sources import source as oath_source
        from tests.unit.test_generated_faith_sources import faith_source
        paid = GeneratedVoiceSource(GOLDEN, voice_source())
        free = GeneratedVoiceSource((free_talent(TalentId.GOLDEN_VOICE),), voice_source())
        oath = oath_source(full=False)
        oath = replace(oath, talent_facts=replace(oath.talent_facts, fellowship=3))
        faith = faith_source()
        faith = replace(faith, talent_facts=replace(faith.talent_facts, fellowship=3))
        for kind, external in (('oath', oath), ('faith', faith)):
            for bundle in (paid, free):
                with self.subTest(kind=kind, funding=bundle.talents[0].acquisitions[0].funding):
                    search = space(allowed_talents=(TalentId.ALLIES_IN_ARMS,), fellowship=(2, 3, 4),
                        allowed_voice_sources=(bundle,), **{'allowed_' + kind + '_sources': (external,)})
                    seen = False
                    for seed in range(16):
                        selected = search.sample(Random(seed), required_voice=bundle)
                        actual = selected.oath_context if kind == 'oath' else selected.faith
                        self.assertTrue(search.contains(selected))
                        if bundle is paid:
                            self.assertIsNone(actual)
                            self.assertEqual(generated_talent_owner_facts(selected).fellowship, 4)
                        elif actual is not None:
                            seen = True
                            self.assertEqual(generated_talent_owner_facts(selected).fellowship, 3)
                            self.assertEqual(selected.talent_facts.fellowship, external.talent_facts.fellowship)
                    if bundle is free:
                        self.assertTrue(seen)
                    self.assertEqual(external.talent_facts.fellowship, 3)

    def test_generator_requires_complete_bundle_and_keeps_paid_or_free_fellowship(self):
        with self.assertRaises(ValueError):
            space(allowed_talents=(TalentId.GOLDEN_VOICE,))
        for talent, fellowship in ((GOLDEN[0], 4), (free_talent(TalentId.GOLDEN_VOICE), 1)):
            with self.subTest(fellowship=fellowship):
                bundle = GeneratedVoiceSource((talent,), voice_source())
                search = space(allowed_talents=(), fellowship=(fellowship,), allowed_voice_sources=(bundle,))
                selected = search.sample(Random(42), required_voice=bundle)
                self.assertEqual(generated_talent_owner_facts(selected).fellowship, fellowship)
                self.assertEqual(selected.talents, (talent,))
                self.assertEqual(selected.voice, bundle.voice)
                self.assertTrue(search.contains(selected))
                self.assertTrue(search.contains(search.mutate(selected, Random(1))))
                for seed in range(3):
                    resampled = search.sample(Random(seed), required_voice=bundle)
                    self.assertTrue(search.contains(resampled))
                    self.assertEqual(resampled.voice, bundle.voice)

    def test_allowed_bundle_membership_poisoning_and_origin_use_full_source(self):
        from towr.domain.pc_mount_models import CombatMount
        bundle = GeneratedVoiceSource(GOLDEN, voice_source())
        search = space(allowed_talents=(), fellowship=(4,), allowed_voice_sources=(bundle,))
        selected = search.sample(Random(42), required_voice=bundle)
        foreign = replace(selected, voice=replace(selected.voice, gm_confirmation_id='gm:foreign'))
        self.assertFalse(search.contains(foreign))
        with self.assertRaises(ValueError):
            search.mutate(foreign, Random(1))
        with self.assertRaises(ValueError):
            search.sample(Random(1), required_voice=replace(bundle,
                voice=replace(bundle.voice, gm_confirmation_id='gm:foreign')))
        forged = deepcopy(bundle)
        object.__setattr__(forged.voice, 'voice_available_confirmed', 1)
        with self.assertRaises((ValueError, TypeError)):
            space(allowed_talents=(), allowed_voice_sources=(forged,))
        dwarf = replace(bundle, talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))
        with self.assertRaises(ValueError):
            space(allowed_talents=(), allowed_voice_sources=(dwarf,), mount=(CombatMount.GREAT_STAG,))

    def test_paid_fellowship_threshold_and_free_creation_waiver_use_real_owners(self):
        for owner in (player(), npc()):
            for rating in (3, 4):
                with self.subTest(owner=type(owner).__name__, rating=rating):
                    def acquire(talent):
                        if hasattr(owner, 'pc'):
                            return replace(owner, pc=replace(owner.pc, fellowship=rating), talents=(talent,), voice=voice_source())
                        return replace(owner, fellowship=rating, talents=(talent,), voice=voice_source())
                    if rating == 3:
                        with self.assertRaises(ValueError):
                            acquire(GOLDEN[0])
                    else:
                        self.assertEqual(acquire(GOLDEN[0]).voice, voice_source())
                    self.assertEqual(acquire(free_talent(TalentId.GOLDEN_VOICE)).voice, voice_source())

    def test_imitation_requires_complete_heard_sample_and_retains_exact_sound(self):
        source = voice_source()
        validate_golden_voice_source(GOLDEN, TalentOwnerFacts(), source)
        result = use_golden_voice(source, source.opportunities[0])
        self.assertEqual(result.reproduced_sound, source.heard_sounds[0])
        self.assertFalse(result.music_lore_practised)
        for change in (dict(heard_sounds=()), dict(opportunities=(source.opportunities[0],) * 2),
                dict(voice_available_confirmed=1)):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(source, **change)
        with self.assertRaises(ValueError):
            validate_golden_voice_source((), TalentOwnerFacts(), source)

    def test_music_waives_gear_but_requires_actual_music_lore(self):
        source = voice_source(music=True)
        with self.assertRaises(ValueError):
            validate_golden_voice_source(GOLDEN, TalentOwnerFacts(), source)
        validate_golden_voice_source(GOLDEN, MUSIC, source)
        result = use_golden_voice(source, source.opportunities[-1])
        self.assertTrue(result.music_lore_practised)
        self.assertIsNone(result.reproduced_sound)
        self.assertEqual(MUSIC.equipment, ())
        with self.assertRaises(ValueError):
            validate_golden_voice_source(GOLDEN, TalentOwnerFacts(lores=(TalentLoreFact('music', True),)), source)

    def test_golden_voice_does_not_supply_battlefield_musicians_physical_instrument(self):
        from tests.integration.test_golden_voice_native import voice_battle
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_battlefield_musician_models import held_musician_source
        source = voice_battle(music=True)
        member = source.party[0]
        member = replace(member, pc=replace(member.pc, leadership=4),
            talents=(*member.talents, free_talent(TalentId.BATTLEFIELD_MUSICIAN)))
        state = initial_pc_melee_state(replace(source, party=(member,)))
        self.assertIsNone(held_musician_source(state, 'pc1'))
        self.assertEqual(state.party[0].tool_inventory.items, ())

    def test_negative_voice_fact_and_cold_malformed_source_do_not_gain_uses(self):
        source = voice_source(available=False)
        with self.assertRaises(ValueError):
            use_golden_voice(source, source.opportunities[0])
        forged = deepcopy(source)
        object.__setattr__(forged, 'heard_sounds', ())
        with self.assertRaises(ValueError):
            validate_golden_voice_source(GOLDEN, MUSIC, forged)
        with self.assertRaises(TypeError):
            GeneratedVoiceSource(GOLDEN, None)

    def test_membership_preserves_origin_when_a_foreign_mount_is_substituted(self):
        from towr.domain.pc_mount_models import CombatMount, RiderKind
        bundle = GeneratedVoiceSource((free_talent(TalentId.GOLDEN_VOICE),), voice_source(),
            TalentOwnerFacts(origin=TalentOrigin.DWARF))
        search = space(allowed_talents=(), allowed_voice_sources=(bundle,),
            mount=(None, CombatMount.GREAT_STAG))
        selected = search.sample(Random(0), required_voice=bundle)
        self.assertIsNone(selected.mount)
        self.assertTrue(search.contains(selected))
        foreign = replace(selected, mount=CombatMount.GREAT_STAG, rider_kind=RiderKind.HUMAN)
        self.assertFalse(search.contains(foreign))

