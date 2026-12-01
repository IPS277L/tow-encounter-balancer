"""Independent physical sources survive an unrelated ailment/Portal expiry."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.injury_models import ProfileWoundRequest, ProfileNpcType
from towr.domain.pc_ailment_prayer_models import pc_ailment_independent_conditions
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_npc_catalog import create_pc_book_npc, PcBookNpcProfile
from towr.domain.pc_npc_wound_models import profile_wound_condition_sources
from towr.rules.injury_resolution import resolve_profile_wound


class IndependentAilmentSourceTests(TestCase):
    def test_printed_first_wound_has_its_own_condition_source_without_copying_other_flags(self):
        knight = create_pc_book_npc(PcBookNpcProfile.EMPIRE_KNIGHT_LANCE, 'knight')
        result = resolve_profile_wound(ProfileWoundRequest('actual:knight-wound', ProfileNpcType.BRUTE,
            knight.state.injury, target_id='knight'))
        body = replace(result.state, conditions=ConditionState(frozenset((Condition.BLINDED, Condition.BURDENED))))
        self.assertEqual(profile_wound_condition_sources(knight.definition, body, result.state_change),
            frozenset((Condition.DRAINED,)))
        with self.assertRaises((ValueError, TypeError)):
            profile_wound_condition_sources(replace(knight.definition, name='forged knight'), body, result.state_change)
        generated = npc().participant('minion')
        ordinary = resolve_profile_wound(ProfileWoundRequest('actual:minion-wound', ProfileNpcType.MINION,
            generated.state.injury, target_id='minion'))
        self.assertEqual(profile_wound_condition_sources(generated.definition,
            replace(ordinary.state, conditions=ConditionState(frozenset((Condition.DRAINED,)))),
            ordinary.state_change), frozenset())

    def test_real_companion_profile_band_is_an_independent_drained_source(self):
        from towr.domain.pc_mount_models import CombatMount,RiderKind
        scene = description(PrayerId.BITTER_CARTHASIS)
        scene = replace(scene, party=(replace(scene.party[0], mount=CombatMount.DEMIGRYPH,rider_kind=RiderKind.HUMAN),),
            facts=replace(scene.facts, unmounted=False))
        before = prepare_pc_melee_state(scene)
        row = before.companions[0]
        actor = row.snapshot.state.actor_id
        self.assertNotIn(Condition.DRAINED, pc_ailment_independent_conditions(before, actor))
        actual = resolve_profile_wound(ProfileWoundRequest('actual:companion-wound', ProfileNpcType.BRUTE,
            row.snapshot.state.injury, target_id=actor))
        companion = replace(row, snapshot=replace(row.snapshot, state=replace(row.snapshot.state, injury=actual.state)))
        # A query component view retains the actual source definition and a
        # canonical real K1 health result; it is not a native frame admission.
        view = MorrPhysicalView(before, {'companions': (companion,)})
        self.assertIn(Condition.DRAINED, pc_ailment_independent_conditions(view, actor))
        self.assertFalse(actual.state.conditions.has(Condition.DRAINED))
