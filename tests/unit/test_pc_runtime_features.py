"""Only owner-issued runtime frames prune full-source-inactive mechanisms."""
from copy import copy
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.pc_melee_scripted import run_player_victory, run_first_wound
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_tactics_fixtures import automatic_source, tactical_snapshot
from tests.support.talent_sources import free_talent
from towr.domain.armour_models import ArmourLoadout, ShieldKind
from towr.domain.generated_npc_models import GeneratedNpc, GeneratedWeapon
from towr.domain.medical_preparation_models import MedicalPreparationFacts
from towr.domain.pc_magic_source_models import PcWizardProfile, PcSpellId
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_mount_models import CombatMount
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_runtime_features import PcMechanism as M, PcRuntimeFeatures, pc_mechanism_active
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatSide
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponItemSource, WeaponItemLocation


def source_npc(*, weapons=None, armour=None, **changes):
    return GeneratedNpc(3, 3, 3, 3, 4, 4,
        initial_generated_weapons(GeneratedWeapon.STAFF) if weapons is None else weapons,
        ArmourLoadout() if armour is None else armour, defence=4, **changes)


def runtime(source=None):
    from towr.domain._pc_runtime_frame import _PcRuntimeOwner
    template=initial_pc_melee_state(automatic_source() if source is None else source)
    return _PcRuntimeOwner(template, PcRuntimeFeatures.from_initial(template))


class PcRuntimeFeatureTests(TestCase):
    def test_declared_miracle_arrivals_keep_future_mechanism_checks_without_future_actors(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        state=prepare_pc_melee_state(reinforcement_source())
        self.assertFalse(state.reinforcements)
        self.assertEqual(PcRuntimeFeatures.from_initial(state).enabled,frozenset(M))
        self.assertFalse(state.reinforcements)

    def test_small_melee_source_has_no_optional_mechanisms(self):
        state=initial_pc_melee_state(automatic_source())
        features=PcRuntimeFeatures.from_initial(state)
        self.assertEqual(features.enabled, frozenset())
        with self.assertRaises(FrozenInstanceError):
            features.enabled=frozenset(M)

    def test_feature_collection_and_queries_require_exact_types(self):
        for invalid in (set(), (), frozenset({'magic'}), frozenset({True})):
            with self.subTest(invalid=invalid), self.assertRaises(TypeError):
                PcRuntimeFeatures(invalid)
        for invalid in ('magic', True, None):
            with self.subTest(invalid=invalid), self.assertRaises(TypeError):
                PcRuntimeFeatures(frozenset()).active(invalid)
            with self.assertRaises(TypeError):
                pc_mechanism_active(SimpleNamespace(), invalid)

    def test_only_a_fresh_exact_initial_owner_compiles_features(self):
        for invalid in (True, SimpleNamespace(), tactical_snapshot(automatic_source())):
            with self.subTest(kind=type(invalid)), self.assertRaises((TypeError, ValueError)):
                PcRuntimeFeatures.from_initial(invalid)

    def test_reference_frames_and_ordinary_wrappers_never_prune(self):
        state=initial_pc_melee_state(automatic_source())
        foreign=SimpleNamespace(_runtime_features=PcRuntimeFeatures(frozenset()), _owner=Mock())
        wrapper=SimpleNamespace(base=state, _runtime_features=PcRuntimeFeatures(frozenset()))
        for view in (state, foreign, wrapper):
            for mechanism in M:
                self.assertTrue(pc_mechanism_active(view, mechanism))
        foreign._owner.require_frame.assert_not_called()

    def test_runtime_queries_require_actual_live_issuance(self):
        owner=runtime()
        self.addCleanup(owner.close)
        frame=owner.current
        with patch.object(owner, 'require_frame', wraps=owner.require_frame) as check:
            self.assertFalse(pc_mechanism_active(frame, M.MAGIC))
            check.assert_called_once_with(frame)
        forged=copy(frame)
        self.assertIsNot(forged, frame)
        with self.assertRaises(ValueError):
            pc_mechanism_active(forged, M.MUSIC)
        owner.close()
        with self.assertRaises(ValueError):
            pc_mechanism_active(frame, M.MUSIC)

    def test_magic_source_includes_miscast_area_dependencies(self):
        state=initial_pc_melee_state(magic_scenario())
        features=PcRuntimeFeatures.from_initial(state)
        self.assertTrue(features.active(M.MAGIC))
        self.assertTrue(features.active(M.AREA))
        self.assertFalse(features.active(M.MUSIC))

    def test_allied_npc_is_in_magic_music_and_medical_union(self):
        from tests.unit.test_c25_allied_npc_native import allied_source
        npc=source_npc(reason=3, willpower=4, recall=4,
            talents=(free_talent(TalentId.WIZARD),free_talent(TalentId.BATTLEFIELD_MUSICIAN)),
            wizard=PcWizardProfile('human',1,('elementalism',),(PcSpellId.LIGHTNING_BLAST,),True),
            medical=MedicalPreparationFacts(True,True,False))
        state=initial_pc_melee_state(allied_source(ally=npc))
        self.assertTrue(state.source.npc_allies)
        features=PcRuntimeFeatures.from_initial(state)
        self.assertTrue(features.active(M.MAGIC))
        self.assertTrue(features.active(M.MUSIC))
        self.assertTrue(features.active(M.MEDICAL))

    def test_carried_throwing_items_and_briarroot_shield_enable_dependencies(self):
        weapons=(*initial_generated_weapons(GeneratedWeapon.STAFF),
            WeaponItemSource('oil',WeaponKind.OIL_FLASK,WeaponItemLocation.CARRIED,None),
            WeaponItemSource('net',WeaponKind.WEIGHTED_NET,WeaponItemLocation.CARRIED,None))
        npc=source_npc(weapons=weapons,throwing=4,ballistic_skill=3,endurance=4,
            armour=ArmourLoadout(shield=ShieldKind.BRIARROOT))
        source=automatic_source(pc_count=1,enemy_count=1)
        ally=npc.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        enemy=source_npc(endurance=4).participant('minion1')
        source=replace(source,enemies=(enemy,),npc_allies=(ally,),enemy_target_priority=('pc1','ally'),
            npc_defeat_decisions=(MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True)))
        state=initial_pc_melee_state(source)
        features=PcRuntimeFeatures.from_initial(state)
        self.assertFalse(features.active(M.MAGIC))
        self.assertTrue(features.active(M.AREA))
        self.assertTrue(features.active(M.AIM))
        self.assertTrue(features.active(M.NETS))
        self.assertTrue(features.active(M.BRIARROOT))
        self.assertEqual(state.briarroot_bindings, ())

    def test_mount_and_companion_sources_enable_physical_continuations(self):
        source=automatic_source()
        rider=replace(source.party[0],mount=CombatMount.HORSE)
        source=replace(source,party=(rider,*source.party[1:]),facts=replace(source.facts,unmounted=False,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG))
        state=initial_pc_melee_state(source)
        self.assertTrue(state.companions)
        self.assertTrue(PcRuntimeFeatures.from_initial(state).active(M.MOUNTS))

    def test_oath_owner_is_independent_of_casting(self):
        from tests.support.oath_sources import with_native_outcome_owner
        source=with_native_outcome_owner(automatic_source())
        features=PcRuntimeFeatures.from_initial(initial_pc_melee_state(source))
        self.assertTrue(features.active(M.OATHS))
        self.assertFalse(features.active(M.MAGIC))

    def test_initial_ongoing_spell_remains_a_magic_dependency(self):
        from tests.integration.test_ongoing_dispelling_native import scene
        source=scene(include_dispeller=False)
        self.assertTrue(source.ongoing_spells)
        features=PcRuntimeFeatures.from_initial(initial_pc_melee_state(source))
        self.assertTrue(features.active(M.MAGIC))
        self.assertTrue(features.active(M.AREA))

    def test_inactive_music_skips_advice_scans_but_keeps_generic_tool_cleanup(self):
        from towr.domain.pc_musician_tactics import (
            best_music_option, committed_musician_intent, current_music_choice,
            expected_musician_intent, npc_music_choice, music_cleanup_view,
        )
        owner=runtime()
        self.addCleanup(owner.close)
        frame=owner.current
        with patch('towr.domain.pc_musician_tactics.actor_acquired_talents',
                side_effect=AssertionError('inactive music scanned acquisitions')):
            self.assertIsNone(committed_musician_intent(frame))
            self.assertIsNone(best_music_option(frame,'pc1'))
            self.assertIsNone(npc_music_choice(frame,'minion1'))
            self.assertIsNone(current_music_choice(frame))
            self.assertIsNone(expected_musician_intent(frame))
        self.assertIs(music_cleanup_view(frame,'pc1'),frame)

    def test_inactive_magic_group_still_checks_independent_grudge(self):
        from towr.engine.pc_priority_reactions import _resolve_magic_reaction
        owner=runtime()
        self.addCleanup(owner.close)
        sentinel=object()
        with patch('towr.engine.pc_priority_reactions.pc_magic_unsupported',
                side_effect=AssertionError('inactive magic was evaluated')), \
                patch('towr.engine.pc_priority_reactions.expected_pc_npc_grudge_encounter',
                    return_value=sentinel) as grudge:
            self.assertIs(_resolve_magic_reaction(owner.current,None,None),sentinel)
        grudge.assert_called_once_with(owner.current)

    def test_no_mount_or_briarroot_cannot_skip_real_wound_weapon_loss(self):
        from towr.engine.pc_priority_reactions import _resolve_physical_reaction
        owner=runtime()
        self.addCleanup(owner.close)
        sentinel=object()
        with patch('towr.engine.pc_priority_reactions.expected_briarroot_weapon_loss',return_value=sentinel):
            self.assertIs(_resolve_physical_reaction(owner.current,None,None),sentinel)

    def test_no_area_or_briarroot_cannot_skip_npc_shield_drop(self):
        from towr.engine.pc_priority_reactions import _resolve_area_reaction
        owner=runtime()
        self.addCleanup(owner.close)
        sentinel=object()
        with patch('towr.domain.pc_weapon_area_models.expected_weapon_area_step',
                side_effect=AssertionError('inactive area was evaluated')), \
                patch('towr.engine.pc_priority_reactions.expected_npc_shield_drop',return_value=sentinel):
            self.assertIs(_resolve_area_reaction(owner.current,None,None),sentinel)

    def test_inactive_pruning_preserves_real_trace_and_fixed_rng(self):
        empty=PcRuntimeFeatures(frozenset())
        reference=run_player_victory()
        wounded=run_first_wound(8)
        with patch('towr.engine.pc_priority_reactions.pc_mechanism_active',
                side_effect=lambda state,mechanism:empty.active(mechanism)), \
                patch('towr.domain.pc_musician_tactics.pc_mechanism_active',
                    side_effect=lambda state,mechanism:empty.active(mechanism)):
            self.assertEqual(run_player_victory(),reference)
            self.assertEqual(run_first_wound(8),wounded)
