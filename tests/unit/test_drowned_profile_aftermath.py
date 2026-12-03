"""Literal printed Drowned Minion causes at the pure mortality boundary."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_prayer_conditions import drowned
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_morr_prayer_conditions_models import (
    MorrDrownedConditions,MorrDrownedPhase,MorrDrownedMinionDefeat,MorrDrownedProfileAftermath,
)
from towr.domain.injury_models import ProfileInjuryState,MinionStaggerDefeatSpec,MinionStaggerDefeatOutcome
from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
from towr.domain.pc_npc_distraction_models import PcNpcDrownedDistractionSource
from towr.domain.pc_bestigor_models import PcBestigorDrownedGloriousSource
from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


def printed_defeat(outcome):
    conditions=ConditionState(frozenset((Condition.STAGGERED,)))
    result=drowned(conditions=conditions)
    request=StaggerImpactRequest(result.source.source.activation.instance_id+':drowned','npc',
        TargetInjuryPolicy.MINION,ProfileInjuryState(0,1,conditions),False,False,
        minion_stagger_defeat=MinionStaggerDefeatSpec('gm:actual-printed-rule',outcome=outcome))
    impact=resolve_stagger_impact(request,SequenceRandom(()))
    return PcDrownedPrayerEffect(result,request,impact)


class DrownedProfileAftermathTests(TestCase):
    def test_brewguard_actual_first_profile_wound_keeps_health_and_adds_distracted(self):
        from tests.integration.test_pc_drowned_prayer import Price
        from towr.domain.condition_models import StaggerChoice
        from towr.domain.pc_npc_catalog import PcBookNpcProfile,create_pc_book_npc
        conditions=ConditionState(frozenset((Condition.STAGGERED,)))
        result=drowned(conditions=conditions)
        request=StaggerImpactRequest(result.source.source.activation.instance_id+':drowned','npc',
            TargetInjuryPolicy.BRUTE,ProfileInjuryState(0,2,conditions),False,False)
        impact=resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.SUFFER_WOUND))
        effect=PcDrownedPrayerEffect(result,request,impact)
        applied=impact.profile_wound.state
        if effect.owns_staggered:
            applied=replace(applied,conditions=applied.conditions.with_condition(Condition.STAGGERED))
        definition=create_pc_book_npc(PcBookNpcProfile.DWARF_BREWGUARD_WARHAMMER,'npc').definition
        receipt=MorrDrownedProfileAftermath(effect,definition,applied)
        self.assertEqual(receipt.state.wounds,1)
        self.assertFalse(receipt.state.defeated)
        self.assertTrue(receipt.state.conditions.has(Condition.DISTRACTED))
        self.assertEqual(replace(receipt.state,conditions=applied.conditions),applied)
        with self.assertRaises((TypeError,ValueError)):
            MorrDrownedProfileAftermath(effect,definition,replace(applied,wounds=0))

    def test_book_endurance_expands_only_exact_printed_complete_sources(self):
        from towr.domain.pc_book_npc_test_sources import book_prayer_endurance_profile
        from towr.domain.pc_npc_catalog import PcBookNpcProfile,create_pc_book_npc
        from towr.domain.test_models import TestProfile
        for profile,expected in (
                (PcBookNpcProfile.DWARF_BREWGUARD_WARHAMMER,TestProfile(4,3)),
                (PcBookNpcProfile.BESTIGOR_MASSIVE_AXE,TestProfile(4,3)),
                (PcBookNpcProfile.GOBLIN_WARRIOR_SPEAR,TestProfile(3,2))):
            with self.subTest(profile=profile):
                definition=create_pc_book_npc(profile,'npc').definition
                self.assertEqual(book_prayer_endurance_profile(definition),expected)
                changed=replace(definition,resilience=replace(definition.resilience,bonus=0))
                with self.assertRaises((TypeError,ValueError)):book_prayer_endurance_profile(changed)
                forged=copy(definition)
                object.__setattr__(forged,'wound_limit',True)
                with self.assertRaises((TypeError,ValueError)):book_prayer_endurance_profile(forged)
        unknown=create_pc_book_npc(PcBookNpcProfile.HORSE,'unknown').definition
        self.assertIsNone(book_prayer_endurance_profile(unknown))
        with self.assertRaises(TypeError):book_prayer_endurance_profile(object())

    def test_printed_flight_and_destruction_keep_actual_non_wound_cause(self):
        for outcome in MinionStaggerDefeatOutcome:
            with self.subTest(outcome=outcome):
                effect=printed_defeat(outcome)
                before=effect.impact_request.target_state
                conditions=MorrDrownedConditions(effect,before,MorrDrownedPhase.BEFORE_DEFEAT)
                receipt=MorrDrownedMinionDefeat(effect,conditions.state)
                self.assertEqual(conditions.state,before)
                self.assertEqual(receipt.state.wounds,0)
                self.assertTrue(receipt.state.defeated)
                self.assertEqual(receipt.state.defeat_cause,effect.impact.minion_stagger_defeat.cause)
                self.assertIs(receipt.fatal,outcome is MinionStaggerDefeatOutcome.DESTROYED)
                self.assertEqual(replace(receipt),receipt)
                from tests.unit.test_faith_morr_death import protection
                from towr.domain.faith_morr_death_models import append_morr_mortality
                from towr.domain.faith_morr_contact_models import observe_morr_contact
                ward=protection(before,battle_id=receipt.battle_id,target_id='npc')
                with self.assertRaises((TypeError,ValueError)):append_morr_mortality(ward,receipt)
                admitted=append_morr_mortality(ward,conditions)
                protected=append_morr_mortality(admitted,receipt)
                self.assertFalse(protected.dead)
                self.assertEqual(protected.state.wounds,0)
                self.assertEqual(protected.pending_causes,(receipt,) if receipt.fatal else ())
                with self.assertRaises((TypeError,ValueError)):append_morr_mortality(protected,receipt)
                released=observe_morr_contact(protected.current_contact,replace(protected.current_contact.latest,
                    observation_id='actual:release',touching_confirmed=False,contact_source_id='actual:release'))
                ended=append_morr_mortality(protected,released)
                self.assertEqual(ended.dead,receipt.fatal)
                self.assertEqual(ended.state.wounds,0)
                with self.assertRaises((TypeError,ValueError)):
                    MorrDrownedMinionDefeat(effect,replace(before,wounds=1,defeated=True))
                forged=copy(effect);object.__setattr__(forged,'impact',replace(effect.impact,follow_ups=()))
                with self.assertRaises((TypeError,ValueError)):
                    MorrDrownedMinionDefeat(forged,before)

    def test_w1_sources_require_actual_typed_paid_prayer_and_native_ack(self):
        for source in (PcNpcDrownedDistractionSource,PcBestigorDrownedGloriousSource):
            with self.subTest(source=source),self.assertRaises(TypeError):source(object(),object())
