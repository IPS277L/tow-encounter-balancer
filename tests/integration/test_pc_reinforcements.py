"""Actual multi-NPC Miracle arrivals; no future NPC is placed in the source roster."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_creature_source_models import white_wolf_creature_source
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.faith_miracle_reinforcement_models import (
    CreatureNature,MiracleArrival,MiracleReinforcementDisposition,MiracleReinforcementSpec,
)
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.talent_models import DeityId


def reinforcement_source():
    base=priest_source(held=True,rank=3,deity=DeityId.TAAL)
    initial=prepare_pc_melee_state(base)
    zone=initial.battlefield.spatial.placement_for('pc').zone_id
    context=base.battlefield.faith_context
    specs=tuple(MiracleReinforcementSpec(identifier,creature,MiracleArrival(zone,('pc',),()),
        disposition,nature=CreatureNature.CORPOREAL) for identifier,creature,disposition in (
            ('beast',white_wolf_creature_source(context.gm_confirmation_id),MiracleReinforcementDisposition.LEAVE_AT_BATTLE_END),
            ('ally',npc(),MiracleReinforcementDisposition.REMAIN)))
    offer=FaithMiracleOffer('gm:reinforcements',context.gm_confirmation_id,DeityId.TAAL,
        MiracleTiming.OWN_TURN,MiracleCost.FREE,(),('pc',),reinforcements=specs)
    return replace(base,max_rounds=3,battlefield=replace(base.battlefield,faith_context=replace(context,
        miracle_offers=(offer,),summon_defeat_disposition=NpcDefeatDisposition.KILLED)))


class PcReinforcementNativeTests(TestCase):
    def test_allied_and_opposing_npc_priests_pay_one_use_for_their_own_side(self):
        from tests.integration.test_pc_miracle_roles import priest_source
        from tests.integration.test_pc_morr_combat import start_attack,strike,finish_turn
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.domain.turn_models import CombatSide
        template=reinforcement_source().battlefield.faith_context.miracle_offers[0].reinforcements
        for opposing in (False,True):
            with self.subTest(opposing=opposing):
                description=priest_source(opposing=opposing)
                initial=prepare_pc_melee_state(description)
                context=description.battlefield.faith_context
                zone=initial.battlefield.spatial.placement_for('ally').zone_id
                specs=tuple(replace(spec,arrival=MiracleArrival(zone,('ally',),())) for spec in template)
                offer=FaithMiracleOffer('gm:npc-reinforcements',context.gm_confirmation_id,DeityId.SHALLYA,
                    MiracleTiming.OWN_TURN,MiracleCost.FREE,(),('ally',),reinforcements=specs)
                description=replace(description,battlefield=replace(description.battlefield,
                    faith_context=replace(context,miracle_offers=(offer,),
                        shallya_merciful_actor_ids=())))
                state=prepare_pc_melee_state(description)
                if opposing:state=finish_turn(settle(strike(start_attack(state),attacker_value=10)))
                proof=build_pc_miracle(state,'ally',offer.id)
                after=PcMeleeStep(state,proof).state
                side=CombatSide.OPPOSITION if opposing else CombatSide.PLAYERS_AND_ALLIES
                self.assertEqual(len(after.reinforcements),2)
                self.assertEqual(after.enemies,state.enemies)
                self.assertEqual(actor_faith(after,'ally').observance.miracles.uses,(proof.payment,))
                for row in after.reinforcements:
                    self.assertIs(pc_actor_side(after,row.source.actor_id),side)
                    self.assertEqual(row.source.first_turn_round,2)
                    self.assertFalse(hasattr(row.snapshot.state,'fate'))

    def test_arrivals_wait_through_real_original_turns_and_enter_the_next_round_queue(self):
        from tests.integration.test_pc_morr_combat import commit,finish_turn,strike
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_melee_result_models import (
            pc_melee_next_actor,pc_melee_round_participants,pc_melee_action_id,pc_melee_action_declaration,
        )
        from towr.domain.turn_models import CombatTurnStartRequest,CombatRoundAdvanceRequest,CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.turn_resolution import start_combat_turn,advance_combat_round,reserve_combat_action_slot
        description=reinforcement_source()
        description=replace(description,max_rounds=2)
        context=description.battlefield.faith_context
        offer=context.miracle_offers[0]
        # A separate explicit scene: each arrival is genuinely Close to the
        # original enemy as well as the invoker. Close is never inferred.
        offer=replace(offer,reinforcements=tuple(replace(spec,arrival=replace(spec.arrival,
            close_actor_ids=('pc','minion1'))) for spec in offer.reinforcements))
        description=replace(description,battlefield=replace(description.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(description)
        state=PcMeleeStep(before,build_pc_miracle(before,'pc','gm:reinforcements')).state
        arrivals=tuple(row.source.actor_id for row in state.reinforcements)
        prior=[]
        for _ in range(8):
            if state.round_state.active_turn is None:
                if state.round_state.round_complete:
                    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
                        state.source.id+':r'+str(state.round_state.round_number)+':advance',
                        state.round_state,pc_melee_round_participants(state))))
                actor=pc_melee_next_actor(state)
                state=commit(state,start_combat_turn(CombatTurnStartRequest(
                    pc_melee_action_id(state,actor)+':start',state.round_state,actor)))
            actor=state.round_state.active_turn.actor_id
            if actor in arrivals:
                self.assertEqual(state.round_state.round_number,2)
                self.assertEqual(actor,arrivals[0])
                self.assertTrue(prior)
                break
            prior.append((state.round_state.round_number,actor))
            state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
                pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
                pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
            state=finish_turn(settle(strike(state,attacker_value=10)))
        else:self.fail('actual arrival never entered its next-round activation position')
        self.assertNotIn(actor,state.source.npc_activation_order)
        self.assertEqual(state.source,before.source)
        state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
            pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
        state=settle(strike(state))
        self.assertFalse(state.live_enemies)
        self.assertEqual(state.reinforcements[0].snapshot.state.injury.wounds,0)
        self.assertEqual(state.reinforcements[1].snapshot,state.reinforcements[1].source.initial_snapshot)
        from towr.domain.pc_reinforcement_end_models import expected_pc_reinforcement_battle_end
        ending=expected_pc_reinforcement_battle_end(state)
        state=PcMeleeStep(state,ending).state
        self.assertTrue(state.reinforcements[0].departed)
        self.assertFalse(state.reinforcements[1].departed)

    def test_one_actual_payment_introduces_distinct_physical_bodies_without_current_turns(self):
        before=prepare_pc_melee_state(reinforcement_source())
        proof=build_pc_miracle(before,'pc','gm:reinforcements')
        self.assertEqual(len(proof.reinforcements),2)
        self.assertFalse(before.reinforcements)
        self.assertEqual(actor_faith(before,'pc').observance.miracles.uses,())
        after=PcMeleeStep(before,proof).state
        self.assertEqual(len(after.reinforcements),2)
        self.assertEqual(after.source,before.source)
        self.assertEqual(after.enemies,before.enemies)
        self.assertEqual(after.round_state.participants,before.round_state.participants)
        self.assertEqual(after.round_state.active_turn.action_slots,())
        self.assertEqual(actor_faith(after,'pc').observance.miracles.uses,(proof.payment,))
        self.assertEqual(tuple(row.source.index for row in after.reinforcements),(0,1))
        for row in after.reinforcements:
            self.assertIs(row.source.proof,proof)
            self.assertEqual(row.source.first_turn_round,2)
            self.assertEqual(after.enemy(row.source.actor_id),row.snapshot)
            self.assertFalse(hasattr(row.snapshot.state,'fate'))
            self.assertEqual(after.battlefield.spatial.placement_for(row.source.actor_id),row.placement)
        self.assertIsNotNone(after.reinforcements[1].snapshot.state.weapon_inventory)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)
