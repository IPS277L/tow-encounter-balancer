"""Prepared Pegasus owner boundary before a compound Miracle Turn Start.

Initial native sources, actual Hazard W1 and actual K1 starts are retained.
Airborne geometry and the next round are explicit prepared owner fixtures,
not a fabricated PcMeleeState or a full native healing/landing battle.
"""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.unit.test_companion_attack_wrappers import PreparedAttackView
from tests.unit.test_companion_landing import hazard_w1,append
from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_battlefield_models import PcAirspaceSpec,battlefield_is_midair,with_actor_placement
from towr.domain.pc_companion_landing_models import (
    PcCompanionLandingProof,companion_landing_after_turn_start,
    expected_companion_landing,project_companion_landing,
)
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,pc_melee_action_id,pc_melee_round_participants
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatRoundState,CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn


def description():
    source=priest_source(held=True,rank=3,deity=DeityId.SHALLYA)
    priest=replace(source.party[0],mount=CombatMount.PEGASUS,rider_kind=RiderKind.HUMAN)
    context=source.battlefield.faith_context
    # A concrete actor ID binds the original roster. A C56 patient_source
    # can instead bind the separately retained animal when it is present.
    healing=ShallyaMiracleRecovery('gm:profile-recovery','minion1',(),1,(),True,True)
    offer=FaithMiracleOffer('gm:original-patient',context.gm_confirmation_id,DeityId.SHALLYA,
        MiracleTiming.OWN_TURN,MiracleCost.ACTION,(healing,),('pc',))
    return replace(source,party=(priest,),max_rounds=3,facts=replace(source.facts,unmounted=False),
        battlefield=replace(source.battlefield,airspace=PcAirspaceSpec(),
            faith_context=replace(context,miracle_offers=(offer,))))


def prepared(*,wounded=True):
    base=prepare_pc_melee_state(description())
    view=PreparedAttackView(_base=base,**{name:getattr(base,name) for name in base.__dataclass_fields__})
    ground=view.battlefield.spatial.placement_for('pc').zone_id
    air=next(zone for zone,below in view.battlefield.air_to_ground if below==ground)
    view.battlefield=with_actor_placement(view.battlefield,'pc',air)
    wound=hazard_w1(view,'pc:mount') if wounded else None
    view.round_state=CombatRoundState(2,pc_melee_round_participants(view))
    view.battlefield=replace(view.battlefield,spatial=replace(view.battlefield.spatial,
        round_number=2,free_move_used_entity_ids=(),gave_ground_entity_ids=(),
        difficult_terrain_tested_entity_ids=()))
    start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(view,'pc')+':start',view.round_state,'pc'))
    return view,wound,start


def resources(view):
    return (view.history,view.round_state,view.party,view.enemies,view.companions,
        view.faith_actors,view.battlefield,view.npc_shields,view.briarroot_dropped_weapons)


class PcMiracleLandingOwnerTests(TestCase):
    def test_prospective_miracle_start_exposes_actual_w1_landing_before_any_resource_change(self):
        view,wound,start=prepared()
        before=resources(view)
        owner=actor_faith(view,'pc')
        self.assertEqual(owner.observance.miracles.access.available_miracles,1)
        self.assertEqual(owner.observance.miracles.access.miracles_spent,0)
        self.assertIsNone(expected_companion_landing(view))
        landing=companion_landing_after_turn_start(view,start)
        self.assertIs(type(landing),PcCompanionLandingProof)
        self.assertEqual(landing.wound_receipt,wound)
        self.assertEqual(landing.wound_producer,wound)
        self.assertEqual(landing.turn_start,start)
        self.assertEqual(landing.turn_start_index,len(view.history))
        self.assertEqual(landing.history_index,len(view.history)+1)
        self.assertEqual(landing.source_round,start.state)
        self.assertEqual((landing.actor_id,landing.body_id),('pc','pc:mount'))
        self.assertEqual(pc_actor_injury(view,'pc:mount').wounds,1)
        self.assertEqual(resources(view),before)
        self.assertIsNone(view.round_state.active_turn)
        self.assertEqual(actor_faith(view,'pc').observance.miracles,owner.observance.miracles)
        self.assertEqual(start.turn.action_slots,())

    def test_committed_start_keeps_the_same_landing_and_real_landing_spends_only_free_movement(self):
        view,wound,start=prepared()
        prospective=companion_landing_after_turn_start(view,start)
        append(view,start,round_state=start.state)
        landing=expected_companion_landing(view)
        self.assertEqual(landing,prospective)
        self.assertEqual(landing.wound_receipt,wound)
        before=(view.party,view.enemies,view.companions,view.faith_actors,view.round_state)
        self.assertTrue(battlefield_is_midair(view.battlefield,'pc'))
        updates=project_companion_landing(view,landing)
        self.assertEqual(tuple(updates),('battlefield',))
        append(view,landing,**updates)
        self.assertFalse(battlefield_is_midair(view.battlefield,'pc'))
        self.assertEqual(view.battlefield.spatial.free_move_used_entity_ids,('pc',))
        self.assertEqual((view.party,view.enemies,view.companions,view.faith_actors,view.round_state),before)
        self.assertEqual(view.round_state.active_turn.action_slots,())
        self.assertEqual(pc_actor_injury(view,'pc:mount').wounds,1)
        self.assertIsNone(expected_companion_landing(view))
        self.assertEqual(actor_faith(view,'pc').observance.miracles.access.available_miracles,1)
        # This owner now has no landing obstacle to a subsequent voluntary
        # intervention. Full Miracle admission remains its native owner's job.
        with self.assertRaises(ValueError):project_companion_landing(view,landing)

    def test_prospective_guard_requires_the_exact_preceding_clock_and_a_real_start(self):
        view,_,start=prepared()
        before=resources(view)
        foreign_clock=CombatRoundState(3,pc_melee_round_participants(view))
        foreign=start_combat_turn(CombatTurnStartRequest('other-round:start',foreign_clock,'pc'))
        with self.assertRaises(ValueError):companion_landing_after_turn_start(view,foreign)
        with self.assertRaises(TypeError):companion_landing_after_turn_start(view,object())
        self.assertEqual(resources(view),before)
        append(view,start,round_state=start.state)
        with self.assertRaises(ValueError):companion_landing_after_turn_start(view,start)

    def test_unwounded_pegasus_creates_no_landing_obstacle_or_resource_change(self):
        view,_,start=prepared(wounded=False)
        before=resources(view)
        self.assertIsNone(companion_landing_after_turn_start(view,start))
        self.assertEqual(pc_actor_injury(view,'pc:mount').wounds,0)
        self.assertEqual(resources(view),before)
        self.assertEqual(actor_faith(view,'pc').observance.miracles.access.miracles_spent,0)

    def test_direct_companion_actor_id_requires_a_patient_source_reference(self):
        source=description()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        healing=replace(offer.recoveries[0],target_id='pc:mount')
        with self.assertRaisesRegex(ValueError,'outside the actual encounter'):
            prepare_pc_melee_state(replace(source,battlefield=replace(source.battlefield,
                faith_context=replace(context,miracle_offers=(replace(offer,recoveries=(healing,)),)))))
        from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
        permitted=replace(healing,target_id=None,patient_source=MiraclePatientSource(
            MiraclePatientKind.MOUNT_COMPANION,True,owner_id='pc'))
        frame=prepare_pc_melee_state(replace(source,battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(replace(offer,recoveries=(permitted,)),)))))
        self.assertEqual(pc_actor_injury(frame,'pc:mount').wounds,0)
        self.assertEqual(actor_faith(frame,'pc').observance.miracles.access.miracles_spent,0)
