"""Real paid arrival sources and honest component body views, without fake frames."""
from copy import copy,deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.integration.test_pc_miracle_roles import priest_source as npc_priest_source,settle
from tests.integration.test_pc_morr_combat import finish_turn,start_attack,strike
from tests.unit.test_pc_summon_actor_queries import wolf,prepared as prepared_wolf
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.faith_miracle_reinforcement_models import (
    CreatureNature,MiracleArrival,MiracleReinforcementDisposition,MiracleReinforcementSpec,
)
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_actor_models import (
    pc_active_actor_ids,pc_actor_injury,pc_actor_inventory,pc_actor_is_pc,
    pc_actor_npc_snapshot,pc_actor_npc_update,pc_actor_side,pc_opponent_ids,
)
from towr.domain.pc_companion_models import PcMountCompanionState,mount_companion_actor_id
from towr.domain.pc_melee_result_models import PcMeleeState,PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_mount_models import CombatMount,PcMountedState
from towr.domain.pc_mount_companion_sources import initial_mount_companion_snapshot
from towr.domain.pc_npc_source_registry import (
    pc_npc_source_snapshots,pc_npc_source,pc_npc_actor_ids,pc_npc_creature_source,
)
from towr.domain.pc_reinforcement_models import PcReinforcementSource,PcReinforcementState
from towr.domain.pc_summon_registry_models import pc_summon
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.turn_models import CombatSide


class BodyView(SimpleNamespace):
    participant=PcMeleeState.participant
    enemy=PcMeleeState.enemy


def view(frame,**changes):
    values={name:getattr(frame,name) for name in frame.__dataclass_fields__}
    values['exited_npc_ids']=frame.exited_npc_ids
    values.update(changes)
    return BodyView(**values)


class PcReinforcementRegistryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=prepare_pc_melee_state(reinforcement_source())
        cls.proof=build_pc_miracle(cls.before,'pc','gm:reinforcements')
        cls.actual=PcMeleeStep(cls.before,cls.proof).state

    def test_only_actual_paid_arrivals_extend_descriptive_sources_without_changing_originals(self):
        before,after=self.before,self.actual
        initial=before.source.npc_sources
        self.assertEqual(pc_npc_source_snapshots(before),initial)
        self.assertEqual(pc_npc_source_snapshots(after),
            (*initial,*(row.source.initial_snapshot for row in after.reinforcements)))
        self.assertEqual(pc_npc_actor_ids(after),tuple(row.state.actor_id for row in pc_npc_source_snapshots(after)))
        self.assertIs(after.source,before.source)
        self.assertEqual(after.source.npc_sources,initial)
        self.assertEqual(after.enemies,before.enemies)
        for row in after.reinforcements:
            actor=row.source.actor_id
            with self.assertRaises(ValueError):pc_npc_source(before,actor)
            self.assertIs(pc_npc_source(after,actor),row.source.initial_snapshot)
            self.assertIs(pc_npc_creature_source(after,actor),row.source.npc)

    def test_pure_query_reuse_does_not_survive_the_operation_or_cover_a_new_body(self):
        from towr.domain.pc_actor_models import _actor_query_operation
        row=copy(self.actual.reinforcements[0]);actor=row.source.actor_id
        component=view(self.actual,reinforcements=(row,*self.actual.reinforcements[1:]))
        @_actor_query_operation
        def query():
            self.assertEqual(pc_actor_injury(component,actor),row.snapshot.state.injury)
            return pc_actor_npc_snapshot(component,actor)
        self.assertIs(query(),row.snapshot)
        wrong=replace(row.snapshot,state=replace(row.snapshot.state,actor_id='foreign:body'))
        object.__setattr__(row,'snapshot',wrong)
        with self.assertRaises((TypeError,ValueError)):query()

    def test_cold_body_admission_stays_unconditional_inside_a_pure_query_scope(self):
        from towr.domain.pc_actor_models import _actor_query_operation
        from towr.domain.pc_reinforcement_models import validate_pc_reinforcements
        row=copy(self.actual.reinforcements[0]);actor=row.source.actor_id
        component=view(self.actual,reinforcements=(row,*self.actual.reinforcements[1:]))
        @_actor_query_operation
        def cold_check():
            pc_actor_npc_snapshot(component,actor)
            wrong=replace(row.snapshot,state=replace(row.snapshot.state,actor_id='foreign:body'))
            object.__setattr__(row,'snapshot',wrong)
            with self.assertRaises((TypeError,ValueError)):validate_pc_reinforcements(component)
        cold_check()

    def test_real_arrived_bodies_keep_own_side_inventory_role_and_no_wolf_or_pc_defaults(self):
        for row in self.actual.reinforcements:
            actor=row.source.actor_id
            self.assertIs(pc_actor_npc_snapshot(self.actual,actor),row.snapshot)
            self.assertIs(pc_actor_injury(self.actual,actor),row.snapshot.state.injury)
            self.assertIs(pc_actor_side(self.actual,actor),CombatSide.PLAYERS_AND_ALLIES)
            self.assertIs(pc_actor_inventory(self.actual,actor),row.snapshot.state.weapon_inventory)
            self.assertFalse(pc_actor_is_pc(self.actual,actor))
            self.assertIsNone(pc_summon(self.actual,actor))
            self.assertFalse(hasattr(row.snapshot.state,'fate'))
        self.assertIsNotNone(self.actual.reinforcements[1].snapshot.state.weapon_inventory)

    def test_physical_order_is_after_invoker_immediately_without_new_turn_or_action(self):
        actors=tuple(row.source.actor_id for row in self.actual.reinforcements)
        self.assertEqual(pc_active_actor_ids(self.actual),('pc',*actors,'minion1'))
        self.assertEqual(pc_opponent_ids(self.actual,'minion1'),('pc',*actors))
        self.assertEqual(self.actual.round_state.participants,self.before.round_state.participants)
        self.assertFalse(self.actual.round_state.active_turn.action_slots)
        self.assertTrue(all(row.source.first_turn_round==2 for row in self.actual.reinforcements))
        dead=replace(self.actual.participant('pc'),injury=CharacterInjuryState(dead=True))
        component=view(self.actual,party=(dead,),exited_npc_ids=('pc',))
        self.assertEqual(pc_active_actor_ids(component),(*actors,'minion1'))

    def test_current_injury_update_changes_only_the_actual_reinforcement_bank(self):
        row,other=self.actual.reinforcements
        injury=replace(row.snapshot.state.injury,
            conditions=row.snapshot.state.injury.conditions.with_condition(Condition.STAGGERED))
        updates=pc_actor_npc_update(self.actual,row.source.actor_id,injury=injury)
        self.assertEqual(tuple(updates),('reinforcements',))
        self.assertIs(updates['reinforcements'][0].source,row.source)
        self.assertIs(updates['reinforcements'][1],other)
        changed=view(self.actual,**updates)
        self.assertEqual(pc_actor_injury(changed,row.source.actor_id),injury)
        self.assertIs(pc_npc_source(changed,row.source.actor_id),row.source.initial_snapshot)
        self.assertEqual(self.actual.reinforcements[0].snapshot,row.snapshot)
        with self.assertRaises((TypeError,ValueError)):
            pc_actor_npc_update(self.actual,row.source.actor_id,injury=CharacterInjuryState())

    def test_defeated_body_retains_its_source_and_does_not_remove_other_arrivals(self):
        row,other=self.actual.reinforcements
        injury=replace(row.snapshot.state.injury,wounds=row.snapshot.state.injury.wound_limit,defeated=True)
        changed=view(self.actual,**pc_actor_npc_update(self.actual,row.source.actor_id,injury=injury))
        self.assertIs(pc_npc_source(changed,row.source.actor_id),row.source.initial_snapshot)
        self.assertIn(row.source.actor_id,pc_npc_actor_ids(changed))
        self.assertNotIn(row.source.actor_id,pc_active_actor_ids(changed))
        self.assertIn(other.source.actor_id,pc_active_actor_ids(changed))

    def test_legacy_sources_without_arrival_bank_remain_exact_and_howl_is_not_an_ordinary_npc(self):
        legacy=view(self.before)
        del legacy.reinforcements
        self.assertEqual(pc_npc_source_snapshots(legacy),self.before.source.npc_sources)
        original=self.before.source.npc_sources[0]
        self.assertIs(pc_npc_creature_source(legacy,original.state.actor_id),original.definition.generated_components)
        summoned=wolf()
        howl=prepared_wolf(summoned)
        self.assertNotIn(summoned.source.actor_id,pc_npc_actor_ids(howl))
        with self.assertRaises(ValueError):pc_npc_source(howl,summoned.source.actor_id)
        self.assertIs(pc_actor_npc_snapshot(howl,summoned.source.actor_id),summoned.snapshot)

    def test_unknown_aliases_and_malformed_bank_or_source_binding_reject(self):
        for actor in (True,1,None,''):
            with self.subTest(actor=actor),self.assertRaises(TypeError):pc_npc_source(self.actual,actor)
        for actor in ('pc','foreign'):
            with self.subTest(actor=actor),self.assertRaises(ValueError):pc_npc_source(self.actual,actor)
        for rows in ([self.actual.reinforcements[0]],(True,),self.actual.reinforcements*2):
            with self.subTest(bank=type(rows)),self.assertRaises((TypeError,ValueError)):
                pc_npc_actor_ids(view(self.actual,reinforcements=rows))
        forged=deepcopy(self.actual.reinforcements[0])
        object.__setattr__(forged.snapshot.state,'side',CombatSide.PLAYERS_AND_ALLIES.value)
        with self.assertRaises((TypeError,ValueError)):
            pc_actor_side(view(self.actual,reinforcements=(forged,self.actual.reinforcements[1])),forged.source.actor_id)

    def test_arriving_rider_can_anchor_its_real_independent_companion_in_component_order(self):
        # A real paid mounted source with a canonical Horse body. The view
        # checks actor membership/order, without claiming native dismount receipts.
        description=reinforcement_source()
        context=description.battlefield.faith_context
        offer=context.miracle_offers[0]
        mounted=replace(npc(),mount=CombatMount.HORSE)
        spec=replace(offer.reinforcements[1],npc=mounted)
        description=replace(description,battlefield=replace(description.battlefield,
            faith_context=replace(context,miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        before=prepare_pc_melee_state(description)
        proof=build_pc_miracle(before,'pc',offer.id)
        source=PcReinforcementSource(proof,0)
        row=PcReinforcementState(source,source.initial_snapshot,source.initial_placement)
        body_id=mount_companion_actor_id(source.actor_id)
        snapshot=initial_mount_companion_snapshot(body_id,CombatSide.PLAYERS_AND_ALLIES,CombatMount.HORSE)
        companion=PcMountCompanionState(source.actor_id,snapshot,1)
        component=view(before,reinforcements=(row,),companions=(companion,),
            mounts=(PcMountedState(source.actor_id,CombatMount.HORSE,False),),history=(*before.history,proof))
        self.assertEqual(pc_active_actor_ids(component),('pc',source.actor_id,body_id,'minion1'))

    def test_actual_enemy_npc_invocation_keeps_its_side_and_after_invoker_position(self):
        description=npc_priest_source(opposing=True)
        initial=prepare_pc_melee_state(description)
        zone=initial.battlefield.spatial.placement_for('ally').zone_id
        context=description.battlefield.faith_context
        spec=MiracleReinforcementSpec('opposing-help',npc(),MiracleArrival(zone,('ally',),()),
            MiracleReinforcementDisposition.REMAIN,nature=CreatureNature.CORPOREAL)
        offer=FaithMiracleOffer('gm:opposing-help',context.gm_confirmation_id,
            context.miracle_offers[0].deity,MiracleTiming.OWN_TURN,MiracleCost.FREE,(),
            ('ally',),reinforcements=(spec,))
        description=replace(description,battlefield=replace(description.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(description)
        before=finish_turn(settle(strike(start_attack(before),attacker_value=10)))
        proof=build_pc_miracle(before,'ally',offer.id)
        actual=PcMeleeStep(before,proof).state
        row=actual.reinforcements[0]
        actor=row.source.actor_id
        self.assertIs(pc_actor_side(actual,actor),CombatSide.OPPOSITION)
        self.assertEqual(pc_active_actor_ids(actual),('pc','ally',actor,'minion1'))
        self.assertEqual(pc_opponent_ids(actual,actor),('pc',))
        self.assertNotIn(actor,tuple(participant.entity_id for participant in actual.round_state.participants))

    def test_actual_paid_champion_source_keeps_character_injury_without_becoming_a_pc(self):
        description=reinforcement_source()
        context=description.battlefield.faith_context
        offer=context.miracle_offers[0]
        champion=replace(npc(),injury_policy=TargetInjuryPolicy.CHAMPION,endurance=3)
        spec=replace(offer.reinforcements[1],npc=champion)
        description=replace(description,battlefield=replace(description.battlefield,
            faith_context=replace(context,miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        before=prepare_pc_melee_state(description)
        proof=build_pc_miracle(before,'pc',offer.id)
        source=PcReinforcementSource(proof,0)
        row=PcReinforcementState(source,source.initial_snapshot,source.initial_placement)
        component=view(before,reinforcements=(row,),history=(*before.history,proof))
        self.assertIs(type(pc_actor_injury(component,source.actor_id)),CharacterInjuryState)
        self.assertFalse(pc_actor_is_pc(component,source.actor_id))
        self.assertFalse(hasattr(row.snapshot.state,'fate'))
