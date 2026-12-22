"""Actual initial sources, real paid arrivals and explicit proposed geometry.

Prepared MorrPhysicalViews below are environmental owner fixtures, never
fabricated native frames or evidence that a combat transition occurred.
"""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.helpers import SequenceRandom
from tests.unit.test_faith_miracle_reinforcements import authored
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_miracle_reinforcement_models import (
    MiracleArrival,MiraclePortalSide,MiracleReinforcementArrival,
)
from towr.domain.faith_portal_scene_models import (
    FaithPortalScene,PortalActorSideFact,PortalBoundaryOffer,PortalRouteFact,PortalRouteRelation,
)
from towr.domain.faith_undead_prayer_models import PortalShapeKind,PortalSide,PortalThresholdShape
from towr.domain.pc_battlefield_models import PcAirspaceSpec
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,pc_melee_action_id
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.pc_portal_prayer_models import (
    PcPortalLocalMoveIntent,build_pc_portal_movement,execute_pc_portal_movement,pc_portal_sides,
)
from towr.domain.pc_reinforcement_arrival_models import (
    _actors,reinforcement_arrival_sides,validate_pc_reinforcement_arrivals,
)
from towr.domain.pc_summon_models import summon_expired_battlefield
from towr.domain.spatial_models import SpatialEntityPlacement
from towr.domain.turn_models import CombatSide


def planned(state,specs,*,invocation='prepared:invocation'):
    field=state.battlefield;arrivals=[]
    for spec in specs:
        arrival=MiracleReinforcementArrival(spec,invocation,state.source.id,'pc',
            CombatSide.PLAYERS_AND_ALLIES,field,state.round_state.round_number)
        arrivals.append(arrival);field=arrival.battlefield_after
    return tuple(arrivals)


def portal_description():
    source=reinforcement_source()
    initial=prepare_pc_melee_state(source)
    zone=initial.battlefield.spatial.placement_for('pc').zone_id
    context=source.battlefield.faith_context
    shape=PortalThresholdShape('arrival:line','gm:arrival:line',PortalShapeKind.LINE,(zone,))
    sides=(PortalActorSideFact('gm:pc:side',context.gm_confirmation_id,
        shape.boundary_id,'pc',zone,PortalSide.FIRST),)
    route=PortalRouteFact('arrival:cross','gm:arrival:cross',zone,zone,
        PortalRouteRelation.CROSSING,zone,PortalSide.FIRST,PortalSide.SECOND,1)
    scene=FaithPortalScene(context.gm_confirmation_id,
        (PortalBoundaryOffer(shape,('pc',),(route,)),),(),sides)
    offer=context.miracle_offers[0]
    specs=tuple(replace(spec,undead=False,arrival=replace(spec.arrival,
        portal_sides=(MiraclePortalSide(shape.boundary_id,PortalSide.SECOND),)))
        for spec in offer.reinforcements)
    return replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
        portal_scene=scene,miracle_offers=(replace(offer,reinforcements=specs),))))


class ReinforcementArrivalContextTests(TestCase):
    @classmethod
    def setUpClass(cls):
        source=reinforcement_source()
        priest=replace(source.party[0],mount=CombatMount.HORSE)
        source=replace(source,party=(priest,),facts=replace(source.facts,unmounted=False),
            battlefield=replace(source.battlefield,airspace=PcAirspaceSpec()))
        cls.before=prepare_pc_melee_state(source)
        cls.payment=build_pc_miracle(cls.before,'pc','gm:reinforcements')
        cls.actual=PcMeleeStep(cls.before,cls.payment).state
        cls.portal_before=prepare_pc_melee_state(portal_description())
        cls.portal_payment=build_pc_miracle(cls.portal_before,'pc','gm:reinforcements')
        cls.portal_actual=PcMeleeStep(cls.portal_before,cls.portal_payment).state

    def test_real_paid_arrivals_validate_without_changing_original_source_or_resources(self):
        before=self.before
        values=(before.source,before.battlefield,before.history,before.faith_actors,before.round_state)
        self.assertIsNone(validate_pc_reinforcement_arrivals(before,self.payment.reinforcements))
        self.assertEqual((before.source,before.battlefield,before.history,before.faith_actors,before.round_state),values)
        self.assertEqual(self.actual.source,before.source)

    def test_incomplete_held_weapon_profile_is_rejected_before_miracle_payment(self):
        from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation,WeaponGrip
        from towr.domain.weapon_catalog import WeaponKind
        creature=authored()
        creature=replace(creature,weapons=(WeaponItemSource('unbound:sword',WeaponKind.SWORD,
            WeaponItemLocation.HELD,WeaponGrip.LEFT),),usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        spec=replace(self.payment.reinforcements[0].spec,npc=creature)
        before=self.before
        planned_arrivals=planned(before,(spec,))
        old=(before.history,before.faith_actors,before.reinforcements,before.battlefield)
        with self.assertRaisesRegex(ValueError,'canonical primary mechanics'):
            validate_pc_reinforcement_arrivals(before,planned_arrivals)
        self.assertEqual((before.history,before.faith_actors,before.reinforcements,before.battlefield),old)

    def test_portal_scene_needs_actual_creature_nature_before_payment(self):
        before=self.portal_before
        first,generated=self.portal_payment.reinforcements
        for selected in (replace(generated.spec,undead=None),replace(generated.spec,undead=True)):
            planned_arrivals=planned(before,(selected,))
            with self.subTest(undead=selected.undead),self.assertRaisesRegex(ValueError,'applicable mind'):
                validate_pc_reinforcement_arrivals(before,planned_arrivals)
        from towr.domain.faith_undead_prayer_models import UndeadMind
        valid=planned(before,(replace(generated.spec,undead=True,undead_mind=UndeadMind.SENTIENT),))
        self.assertIsNone(validate_pc_reinforcement_arrivals(before,valid))
        self.assertEqual(self.actual.round_state.participants,before.round_state.participants)
        self.assertIsNone(validate_pc_reinforcement_arrivals(before,()))

    def test_namespace_retains_originals_inactive_mount_and_actual_paid_body_ids(self):
        self.assertEqual(_actors(self.actual),{'pc','pc:mount','minion1',
            *(row.source.actor_id for row in self.actual.reinforcements)})
        ids=tuple(row.source.actor_id for row in self.actual.reinforcements)
        proposed=MorrPhysicalView(self.actual,{'battlefield':summon_expired_battlefield(self.actual.battlefield,ids)})
        self.assertEqual(_actors(proposed),_actors(self.actual))
        # Removing placements in a proposed owner view cannot release the
        # historical body identities. No departure/death is fabricated here.
        arrival=planned(proposed,(self.payment.reinforcements[0].spec,),invocation=self.payment.id)
        with self.assertRaisesRegex(ValueError,'aliases'):
            validate_pc_reinforcement_arrivals(proposed,arrival)

    def test_entire_batch_reserves_the_real_riders_inactive_mount_identity(self):
        template=self.payment.reinforcements[1].spec
        rider=replace(template,id='rider',npc=replace(npc(),mount=CombatMount.HORSE))
        alias=replace(template,id='rider:mount')
        for specs in ((rider,alias),(alias,rider)):
            with self.subTest(order=tuple(spec.id for spec in specs)),self.assertRaisesRegex(ValueError,'aliases'):
                validate_pc_reinforcement_arrivals(self.before,planned(self.before,specs))

    def test_ground_marker_cannot_be_replaced_by_a_new_mount_body(self):
        template=self.payment.reinforcements[1].spec
        rider=replace(template,id='rider',npc=replace(npc(),mount=CombatMount.HORSE))
        marker='prepared:invocation:reinforcement:rider:mount'
        field=self.before.battlefield
        field=replace(field,spatial=replace(field.spatial,placements=(*field.spatial.placements,
            SpatialEntityPlacement(marker,'objects',template.arrival.zone_id))))
        proposed=MorrPhysicalView(self.before,{'battlefield':field})
        with self.assertRaisesRegex(ValueError,'ground marker'):
            validate_pc_reinforcement_arrivals(proposed,planned(proposed,(rider,)))

    def test_air_arrival_needs_actual_flight_and_scene_airspace(self):
        template=self.payment.reinforcements[1].spec
        ground=self.before.battlefield.spatial.placement_for('pc').zone_id
        air=next(zone for zone,below in self.before.battlefield.air_to_ground if below==ground)
        arrival=MiracleArrival(air,(),())
        flyer=replace(authored(),gm_confirmation_id=self.before.source.battlefield.faith_context.gm_confirmation_id,
            can_fly=True)
        pegasus=replace(npc(),mount=CombatMount.PEGASUS,rider_kind=RiderKind.HUMAN)
        from towr.domain.brute_wound_models import BruteWoundSource
        from towr.domain.resolution_models import TargetInjuryPolicy
        brute=replace(npc(),injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3,
            brute_wounds=BruteWoundSource('gm:fly',fly=True,flight_lost_from_wounds=1))
        for creature in (flyer,pegasus,brute):
            selected=replace(template,npc=creature,arrival=arrival)
            self.assertIsNone(validate_pc_reinforcement_arrivals(self.before,planned(self.before,(selected,))))
        for creature in (authored(),npc(),replace(npc(),mount=CombatMount.HORSE)):
            selected=replace(template,npc=creature,arrival=arrival)
            with self.subTest(creature=type(creature)),self.assertRaisesRegex(ValueError,'flight or Pegasus'):
                validate_pc_reinforcement_arrivals(self.before,planned(self.before,(selected,)))
        no_air=MorrPhysicalView(self.before,{'source':replace(self.before.source,
            battlefield=replace(self.before.source.battlefield,airspace=None))})
        selected=replace(template,npc=flyer,arrival=arrival)
        with self.assertRaisesRegex(ValueError,'scene airspace'):
            validate_pc_reinforcement_arrivals(no_air,planned(no_air,(selected,)))

    def test_new_portal_facts_are_explicit_and_do_not_inherit_owner_side_or_howl_permission(self):
        context=self.portal_before.source.battlefield.faith_context
        self.assertFalse(context.summon_arrival_same_portal_side_confirmed)
        original=self.portal_payment.reinforcements[0]
        for side in PortalSide:
            spec=replace(original.spec,arrival=replace(original.spec.arrival,
                portal_sides=(MiraclePortalSide('arrival:line',side),)))
            arrival=replace(original,spec=spec)
            fact,=reinforcement_arrival_sides(context,arrival)
            self.assertIs(fact.side,side)
            self.assertEqual((fact.actor_id,fact.zone_id,fact.gm_confirmation_id),
                (arrival.actor_id,arrival.initial_placement.zone_id,context.gm_confirmation_id))
        facts=pc_portal_sides(self.portal_actual)
        self.assertIs(next(row.side for row in facts if row.actor_id=='pc'),PortalSide.FIRST)
        for arrival in self.portal_payment.reinforcements:
            self.assertIs(next(row.side for row in facts if row.actor_id==arrival.actor_id),PortalSide.SECOND)
        self.assertEqual(pc_portal_sides(replace(self.portal_actual)),facts)

    def test_missing_unknown_and_wrong_zone_portal_facts_reject(self):
        original=self.portal_payment.reinforcements[0]
        context=self.portal_before.source.battlefield.faith_context
        other=next(zone for zone in original.battlefield.spatial.graph.zone_ids
            if zone!=original.initial_placement.zone_id)
        shape=PortalThresholdShape('elsewhere','gm:elsewhere',PortalShapeKind.LINE,(other,))
        context=replace(context,portal_scene=replace(context.portal_scene,
            boundaries=(*context.portal_scene.boundaries,PortalBoundaryOffer(shape,('pc',),()))))
        for facts in ((),(MiraclePortalSide('unknown',PortalSide.FIRST),),
                (MiraclePortalSide('arrival:line',PortalSide.FIRST),MiraclePortalSide('elsewhere',PortalSide.FIRST))):
            arrival=replace(original,spec=replace(original.spec,arrival=replace(original.spec.arrival,portal_sides=facts)))
            with self.subTest(facts=facts),self.assertRaisesRegex(ValueError,'relevant Portal'):
                reinforcement_arrival_sides(context,arrival)

    def test_later_real_portal_movement_keeps_arrival_facts_in_actual_history_order(self):
        before=self.portal_actual
        zone=before.battlefield.spatial.placement_for('pc').zone_id
        identifier=pc_melee_action_id(before,'pc')+':portal-move:'+str(len(before.history))
        intent=PcPortalLocalMoveIntent(identifier+':local','pc','arrival:line',zone,
            PortalSide.FIRST,PortalSide.SECOND)
        proof=execute_pc_portal_movement(build_pc_portal_movement(before,intent),SequenceRandom(()))
        after=PcMeleeStep(before,proof).state
        facts=pc_portal_sides(after)
        self.assertEqual(facts,proof.result.sides)
        self.assertIs(next(row.side for row in facts if row.actor_id=='pc'),PortalSide.SECOND)
        for arrival in self.portal_payment.reinforcements:
            self.assertIs(next(row.side for row in facts if row.actor_id==arrival.actor_id),PortalSide.SECOND)
        self.assertEqual(after.source,before.source)
        self.assertEqual(after.reinforcements,before.reinforcements)

    def test_preceding_geometry_and_immutable_canonical_arrival_are_required(self):
        arrivals=self.payment.reinforcements
        with self.assertRaises(TypeError):validate_pc_reinforcement_arrivals(self.before,list(arrivals))
        with self.assertRaises(ValueError):validate_pc_reinforcement_arrivals(self.before,tuple(reversed(arrivals)))
        bad=copy(arrivals[0]);object.__setattr__(bad,'first_turn_round',True)
        with self.assertRaises(ValueError):validate_pc_reinforcement_arrivals(self.before,(bad,))

