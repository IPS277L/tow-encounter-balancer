"""A genuine protected Profile defeat keeps its sole priest's paid vigil."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source,allied_source
from tests.integration.test_pc_morr_combat import Constant,commit,finish_turn,start_attack,strike
from tests.integration.test_pc_world_prayers import miss_turn
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.pc_faith_tactics import pc_faith_contact_must_continue
from towr.domain.pc_faith_vigil_models import PcFaithVigilProof
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcProfileWoundProof,prepare_pc_melee_state,pc_melee_action_id,pc_melee_round_participants,
    validate_pc_melee_state_source,
)
from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatTurnStartRequest,CombatActionKind
from towr.engine.pc_faith_actions import resolve_pc_faith_action
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn


class NoDice:
    def randint(self,*args):raise AssertionError('maintaining this real contact requires no new random Test')


def description(*,second=False):
    base=allied_source();priest=priest_source().party[0]
    patient=replace(base.npc_allies[0].definition.generated_components,talents=(),faith=None,talent_facts=None,
        weapons=npc().weapons).participant('ally',side=base.npc_allies[0].state.side)
    party=(priest,)
    facts=(FaithConsciousnessFact('gm:first-awake','pc',True),)
    if second:
        other=replace(priest,actor_id='priest:2',pc=replace(priest.pc,id='actual:second-priest'),
            fate=replace(priest.fate,actor_id='priest:2'),
            faith=replace(priest.faith,gm_confirmation_id='gm:second-priest'),
            defeat_decisions=tuple(replace(row,attacker_id='priest:2') for row in priest.defeat_decisions))
        party=(*party,other)
        facts=(*facts,FaithConsciousnessFact('gm:second-awake','priest:2',True))
    actors=tuple(row.actor_id for row in party)
    context=replace(base.battlefield.faith_context,consciousness=facts,
        creatures=(FaithCreatureFact('ally',False),FaithCreatureFact('minion1',False)))
    return replace(base,party=party,pc_activation_order=actors,npc_allies=(patient,),
        player_side_activation_order=(*actors,'ally'),enemy_target_priority=('ally',*actors),max_rounds=3,
        battlefield=replace(base.battlefield,faith_context=context))


def pending_life(*,second=False):
    state=prepare_pc_melee_state(description(second=second))
    state=PcMeleeStep(state,execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'pc','ally'))).state
    state=finish_turn(state)
    if second:
        state=PcMeleeStep(state,execute_pc_morr_prayer(build_pc_morr_prayer(state,'priest:2','ally'))).state
        state=finish_turn(state)
    state=miss_turn(state)
    hit=strike(start_attack(state))
    attack=hit.history[-1]
    state=commit(hit,PcProfileWoundProof(hit.pending[0],pc_profile_wound_decision(hit,attack)))
    state=finish_turn(state)
    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(state.source.id+':r1:advance',
        state.round_state,pc_melee_round_participants(state))))
    return commit(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'pc')+':start',
        state.round_state,'pc')))


class PcFaithVigilNativeTests(TestCase):
    def test_paid_recover_keeps_actual_fatal_cause_contact_fate_and_items_once(self):
        state=pending_life()
        ward,=state.morr_protections
        self.assertTrue(ward.state.defeated)
        self.assertFalse(ward.dead)
        self.assertEqual(len(ward.pending_causes),1)
        self.assertTrue(pc_faith_contact_must_continue(state,'pc'))
        proof=resolve_pc_faith_action(state,NoDice(),None)
        self.assertIs(type(proof),PcFaithVigilProof)
        self.assertIs(proof.reservation.slot.declaration.kind,CombatActionKind.RECOVER)
        self.assertEqual(proof.body.used_hands,())
        after=PcMeleeStep(state,proof).state
        held,=after.morr_protections
        self.assertEqual(held.pending_causes,ward.pending_causes)
        self.assertEqual(held.state,ward.state)
        self.assertFalse(held.dead)
        self.assertTrue(held.current_contact.active)
        self.assertEqual(after.participant('pc').fate,state.participant('pc').fate)
        self.assertEqual(after.participant('pc').weapon_inventory,state.participant('pc').weapon_inventory)
        self.assertEqual(after.participant('pc').potions,state.participant('pc').potions)
        self.assertEqual(len(after.round_state.active_turn.action_slots),1)
        self.assertTrue(after.round_state.active_turn.action_slots[0].closed)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,proof)
        wrong=deepcopy(proof);object.__setattr__(wrong,'actor_id','ally')
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,wrong)
        cold=pickle.loads(pickle.dumps(after))
        validate_pc_melee_state_source(cold)
        self.assertEqual(cold.morr_protections,after.morr_protections)
        self.assertEqual(cold.round_state,after.round_state)

    def test_other_active_priest_allows_departure_without_fabricated_vigil(self):
        state=pending_life(second=True)
        ward,=state.morr_protections
        self.assertTrue(ward.pending_causes)
        self.assertEqual(tuple(contact.activation.actor_id for contact in ward.current_contacts),('pc','priest:2'))
        self.assertTrue(all(contact.active for contact in ward.current_contacts))
        self.assertFalse(pc_faith_contact_must_continue(state,'pc'))
        self.assertIsNone(resolve_pc_faith_action(state,NoDice(),None))
        with self.assertRaises((TypeError,ValueError)):PcFaithVigilProof(state,'pc')


