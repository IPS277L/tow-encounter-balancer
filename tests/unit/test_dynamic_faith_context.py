"""C58 binds conditional initial GM facts to each actual composition."""
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.integration.test_dynamic_encounter import request
from tests.support.faith_terminal_facts import terminal_facts
from towr.application.generated_faith_sources import (
    validate_dynamic_faith_context, dynamic_faith_context_for_actors,
)
from towr.domain.faith_scene_models import FaithSceneContext, FaithConsciousnessFact, FaithCreatureFact
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


def conditional_context(actor='pc'):
    return FaithSceneContext('gm:conditional', (
        FaithConsciousnessFact('gm:pc-awake', actor, True),
        FaithConsciousnessFact('gm:slot1-awake', 'generated-npc:1', True),
        FaithConsciousnessFact('gm:slot2-awake', 'generated-npc:2', False)),
        terminal_facts('generated-npc:2'), creatures=(
            FaithCreatureFact('generated-npc:1', False), FaithCreatureFact('generated-npc:2', True)))


class DynamicFaithContextTests(TestCase):
    def test_dynamic_vehicle_portal_facts_retain_actual_traction_without_actor_slot(self):
        from tests.integration.test_dynamic_npc_special_sources import document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.adapters._faith_json import faith_scene_context_document
        from towr.domain.faith_portal_scene_models import FaithPortalScene, PortalBoundaryOffer, PortalActorSideFact
        from towr.domain.faith_undead_prayer_models import PortalThresholdShape, PortalShapeKind, PortalSide, FaithUndeadCreatureFact, UndeadMind

        raw = document()
        raw['scene']['range'] = 'close'
        raw['scene']['combat_vehicles'] = [dict(id='cart', driver_id='generated-npc:1',
            kind='trade_cart', gm_confirmation_id='gm:cart', traction_required=1, traction_present=1,
            traction_animals=[dict(id='horse', kind='skeletal_steed')])]
        zone = 'arena:zone:0'
        portal = FaithPortalScene('gm:cart', (PortalBoundaryOffer(
            PortalThresholdShape('line', 'gm:shape', PortalShapeKind.LINE, (zone,)), ('pc',), ()),),
            (FaithUndeadCreatureFact('gm:mind', 'horse', UndeadMind.MINDLESS),),
            (PortalActorSideFact('traction-side', 'gm:side', 'line', 'horse', zone, PortalSide.FIRST),))
        context = FaithSceneContext('gm:cart', (), (), portal_scene=portal)
        raw['scene']['faith_context'] = faith_scene_context_document(context)
        import json
        description = parse_dynamic_encounter_request(json.dumps(raw)).request
        actual = description.scenario((description.sample_npc(Random(7)),), 'cart')
        self.assertEqual(actual.battlefield.faith_context.portal_scene, portal)
        self.assertNotIn('horse', actual.npc_activation_order)
        self.assertNotIn('horse', actual.pc_activation_order)
        with self.assertRaisesRegex(ValueError, 'present in every candidate'):
            validate_dynamic_faith_context(context, actual.pc_activation_order, actual.pc_activation_order)

    def test_only_actual_bodies_receive_their_unchanged_initial_facts(self):
        context = conditional_context()
        guaranteed = ('pc', 'generated-npc:1')
        possible = (*guaranteed, 'generated-npc:2')
        validate_dynamic_faith_context(context, guaranteed, possible)
        one = dynamic_faith_context_for_actors(context, guaranteed)
        two = dynamic_faith_context_for_actors(context, possible)
        self.assertEqual(two, context)
        self.assertEqual(tuple(row.actor_id for row in one.consciousness), guaranteed)
        self.assertEqual(one.creatures, context.creatures[:1])
        self.assertFalse(one.terminal_wounds)
        self.assertEqual(context.consciousness[-1].actor_id, 'generated-npc:2')
        one.validate_actors(guaranteed)
        with self.assertRaises(ValueError):
            validate_dynamic_faith_context(context, guaranteed, guaranteed)
        self.assertEqual(dynamic_faith_context_for_actors(one, guaranteed), one)

    def test_actual_dynamic_scenario_preserves_request_and_filters_by_composition(self):
        base = request()
        actor = base.party[0].actor_id
        context = conditional_context(actor)
        description = replace(base, minimum_npcs=1, maximum_npcs=2,
            facts=replace(base.facts,can_leave_zone=True),
            party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT)
                for member in base.party),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG,
                faith_context=context))
        npc = description.sample_npc(Random(7))
        one = description.scenario((npc,), 'one')
        two = description.scenario((npc, npc), 'two')
        self.assertEqual(description.battlefield.faith_context, context)
        self.assertNotIn('generated-npc:2', tuple(row.actor_id for row in one.battlefield.faith_context.creatures))
        self.assertEqual(two.battlefield.faith_context, context)
        self.assertEqual(len(one.enemies), 1)
        self.assertEqual(len(two.enemies), 2)
        self.assertEqual(replace(description), description)

    def test_c58_does_not_make_an_optional_ailment_patient_guaranteed(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentState, FaithAilmentKind
        from towr.domain.condition_models import Condition
        illness = FaithAilment('fever', 'gm:fever', FaithAilmentKind.DISEASE,
            frozenset((Condition.DRAINED,)), ())
        context = replace(conditional_context(), ailments=(FaithAilmentState('generated-npc:2', (illness,)),))
        with self.assertRaisesRegex(ValueError, 'outside the actual participants'):
            validate_dynamic_faith_context(context, ('pc', 'generated-npc:1'),
                ('pc', 'generated-npc:1', 'generated-npc:2'))

    def test_world_only_order_cannot_alias_a_conditional_combat_slot(self):
        from towr.domain.faith_world_context_models import FaithWorldContext, BeastCommandOffer
        context=replace(conditional_context(),world=FaithWorldContext('gm:conditional',
            ('pc','generated-npc:2'),beast_orders=(BeastCommandOffer(
                'gm:order','generated-npc:2','wait',True,False,False,('pc',)),)))
        with self.assertRaisesRegex(ValueError,'world actors and objects'):
            validate_dynamic_faith_context(context,('pc','generated-npc:1'),
                ('pc','generated-npc:1','generated-npc:2'))

    def test_conditional_mercy_retains_an_explicit_empty_list_when_the_slot_is_absent(self):
        context=replace(conditional_context(),shallya_merciful_actor_ids=('generated-npc:2',))
        guaranteed=('pc','generated-npc:1')
        possible=(*guaranteed,'generated-npc:2')
        validate_dynamic_faith_context(context,guaranteed,possible)
        self.assertEqual(dynamic_faith_context_for_actors(context,guaranteed).shallya_merciful_actor_ids,())
        self.assertEqual(dynamic_faith_context_for_actors(context,possible).shallya_merciful_actor_ids,
            ('generated-npc:2',))

    def test_water_rescue_cannot_borrow_a_conditionally_absent_generated_body(self):
        from towr.domain.water_scene_models import WaterScene, WaterZoneFact, ManannRescueEvent, WaterRescuePhase
        base=request()
        origin=base.facts.zone_id+':zone:0'
        destination=base.facts.zone_id+':zone:1'
        event=ManannRescueEvent('rescue','gm:rescue','generated-npc:2','adrift',1,
            WaterRescuePhase.END_OWN_TURN,origin,(destination,))
        from towr.domain.faith_world_context_models import FaithWorldContext
        from towr.domain.faith_world_favour_models import ManannWaterFacts
        drift=ManannWaterFacts('gm:water','generated-npc:2','adrift',True,True,True,destination,False)
        context=FaithSceneContext('gm:water',(),(),world=FaithWorldContext('gm:water',
            (*tuple(member.actor_id for member in base.party),'generated-npc:2'),manann_water=(drift,)))
        scene=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,faith_context=context,
            water=WaterScene((WaterZoneFact('water','gm:water',origin,True),),rescues=(event,)))
        changes=dict(minimum_npcs=1,maximum_npcs=2,facts=replace(base.facts,can_leave_zone=True),
            party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in base.party))
        with self.assertRaises(ValueError):
            replace(base,**changes,battlefield=scene)
        actor=base.party[0].actor_id
        world=FaithWorldContext('gm:water',tuple(member.actor_id for member in base.party),
            manann_water=(replace(drift,actor_id=actor),))
        actual=replace(scene,faith_context=replace(context,world=world),
            water=replace(scene.water,rescues=(replace(event,actor_id=actor),)))
        admitted=replace(base,**changes,battlefield=actual)
        one=admitted.scenario((admitted.sample_npc(Random(9)),),'one')
        self.assertEqual(one.battlefield.water,actual.water)
        self.assertEqual(admitted.battlefield.water,actual.water)
