"""Closed native world wrappers preserve full receipts; they confer no admission."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.unit.test_faith_world_prayers import paid,wp,suspended
from tests.unit.test_faith_fate_grant import luck
from towr.domain.condition_models import ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_world_models import BeastOrderFacts,ShipSight,LivingCensus,LivingIndividual
from towr.domain.faith_world_prayer_models import LordOfTheWildResult,RhyaChildrenResult,RhyaChildrenState
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect,PcWorldObservationProof


class PcWorldEffectSourceTests(TestCase):
    def result(self):
        return LordOfTheWildResult(paid(PrayerId.LORD_OF_THE_WILD,('beast',)),
            BeastOrderFacts('gm:beast','beast','guard','guard',True,False,False,False),wp())

    def test_wrapper_preserves_actual_payment_and_recorded_willpower(self):
        result=self.result()
        wrapper=PcWorldPrayerEffect(result)
        self.assertIs(wrapper.source,result.source)
        self.assertIs(wrapper.effect.willpower,result.willpower)
        self.assertEqual(PcWorldPrayerEffect(deepcopy(result)),wrapper)

    def test_changed_cached_order_cannot_claim_a_different_effect(self):
        result=deepcopy(self.result())
        object.__setattr__(result,'accepted_order_id','kill:all')
        with self.assertRaises(TypeError):PcWorldPrayerEffect(result)

    def test_session_luck_and_combat_conditions_are_not_world_action_effects(self):
        for value in (luck(),luck().grant,ConditionState(),True,None):
            with self.subTest(value=type(value)),self.assertRaises(TypeError):
                PcWorldPrayerEffect(value)

    def test_observation_needs_the_actual_native_frame_not_a_free_world_fact(self):
        fact=ShipSight('lost','gm:sight','pc','ship',False)
        with self.assertRaises(TypeError):
            PcWorldObservationProof('lost',SimpleNamespace(history=()),'actual:invocation',fact)


class CurrentRhyaChildrenTests(TestCase):
    def original(self):
        source=paid(PrayerId.RHYAS_CHILDREN)
        census=LivingCensus('gm:initial',source.activation_battlefield.spatial.graph.zone_ids,
            (LivingIndividual('beast','wolf','near','den'),))
        return RhyaChildrenResult(source,census)

    def test_current_geometry_and_actual_census_do_not_rewrite_activation_or_knowledge(self):
        original=self.original();field=original.source.activation_battlefield
        changed=with_actor_placement(field,'pc','adjacent')
        view=RhyaChildrenState(original,original.source,changed,original.census)
        self.assertEqual(view.sensed,())
        self.assertEqual(original.sensed[0].id,'beast')
        self.assertEqual(original.source.activation_battlefield,field)
        self.assertEqual(original.knowledge[0].location_id,'den')

    def test_current_gm_census_can_move_a_real_noncombatant_without_placing_it_in_combat(self):
        original=self.original();field=original.source.activation_battlefield
        census=LivingCensus('gm:now',field.spatial.graph.zone_ids,
            (LivingIndividual('beast','wolf','far','new:den'),))
        view=RhyaChildrenState(original,original.source,field,census)
        self.assertEqual(view.knowledge,())
        self.assertEqual(field,original.source.activation_battlefield)

    def test_current_census_cannot_override_a_real_actor_position_or_skip_coverage(self):
        original=self.original();field=original.source.activation_battlefield
        invalid=LivingCensus('gm:wrong',field.spatial.graph.zone_ids,
            (LivingIndividual('ally','human','far','invented:place'),))
        with self.assertRaises(ValueError):RhyaChildrenState(original,original.source,field,invalid)
        incomplete=LivingCensus('gm:incomplete',('far',),())
        with self.assertRaises(ValueError):RhyaChildrenState(original,original.source,field,incomplete)

    def test_suspension_ends_current_perception_without_erasing_original_learned_snapshot(self):
        original=self.original()
        view=RhyaChildrenState(original,suspended(original.source),original.source.activation_battlefield,original.census)
        self.assertFalse(view.active);self.assertEqual(view.knowledge,())
        self.assertTrue(original.knowledge)
