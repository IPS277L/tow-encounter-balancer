"""Paid births, real incoming wounds and selector-bound Shallya recoveries."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike
from tests.integration.test_pc_miracle_revival import settle
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.faith_creature_source_models import white_wolf_creature_source
from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.faith_miracle_patient_models import MiraclePatientKind,MiraclePatientSource
from towr.domain.faith_miracle_reinforcement_models import (
    CreatureNature,MiracleArrival,MiracleReinforcementDisposition,MiracleReinforcementSpec,
)
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,prepare_pc_melee_state,pc_melee_next_actor,pc_melee_round_participants,
)
from towr.domain.pc_miracle_models import build_pc_miracle,MiracleUnavailable
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.turn_resolution import advance_combat_round


def new_patient_source(*,champion):
    source=priest_source(held=True,rank=4,deity=DeityId.SHALLYA)
    source=replace(source,max_rounds=3,enemies=(replace(npc(),strength=6).participant('minion1'),),
        facts=replace(source.facts,all_opponents_close=False),
        battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.SHORT))
    initial=prepare_pc_melee_state(source)
    arrival_zone=initial.battlefield.spatial.placement_for('minion1').zone_id
    context=source.battlefield.faith_context
    if champion:
        dagger=replace(initial_generated_weapons(GeneratedWeapon.DAGGER,item_id='carried-dagger')[0],
            initial_location=WeaponItemLocation.CARRIED,initial_grip=None)
        creature=replace(npc(),strength=1,injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4,
            weapons=(*initial_generated_weapons(GeneratedWeapon.STAFF),dagger))
    else:creature=white_wolf_creature_source(context.gm_confirmation_id)
    template=MiracleReinforcementSpec('patient',creature,
        MiracleArrival(arrival_zone,('minion1',),()),
        MiracleReinforcementDisposition.REMAIN,nature=CreatureNature.CORPOREAL)
    birth=FaithMiracleOffer('gm:birth',context.gm_confirmation_id,DeityId.SHALLYA,
        MiracleTiming.OWN_TURN,MiracleCost.ACTION,(),('pc',),reinforcements=(template,))
    selector=MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,True,
        owner_id='pc',offer_id=birth.id,reinforcement_id=template.id)
    permission=ShallyaMiracleRecovery('gm:new-patient-healing',None,(1,) if champion else (),
        0 if champion else 1,(),True,True,patient_source=selector)
    heal=FaithMiracleOffer('gm:heal-new-patient',context.gm_confirmation_id,DeityId.SHALLYA,
        MiracleTiming.OWN_TURN,MiracleCost.ACTION,(permission,),('pc',))
    return replace(source,battlefield=replace(source.battlefield,
        faith_context=replace(context,miracle_offers=(birth,heal),
            summon_defeat_disposition=NpcDefeatDisposition.KILLED)))


def wounded_new_patient(*,champion):
    initial=prepare_pc_melee_state(new_patient_source(champion=champion))
    # The selector cannot borrow a not-yet-born or pristine patient.
    try:build_pc_miracle(initial,'pc','gm:heal-new-patient')
    except MiracleUnavailable:pass
    else:raise AssertionError('a source selector fabricated a future patient')
    birth=build_pc_miracle(initial,'pc','gm:birth')
    state=PcMeleeStep(initial,birth).state
    actor=state.reinforcements[0].source.actor_id
    if actor in {row.state.actor_id for row in state.source.enemies}:
        raise AssertionError('a runtime birth was inserted into the initial enemy roster')
    try:build_pc_miracle(state,'pc','gm:heal-new-patient')
    except MiracleUnavailable:pass
    else:raise AssertionError('a pristine runtime patient fabricated matching wounds')
    state=start_attack(finish_turn(state))
    # This is the ordinary target selection: the new body is explicitly Close,
    # while the original PC remains Short from this Close-only Staff attacker.
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    if build_pc_attack_weapon_intent(state).target_id!=actor:
        raise AssertionError('the real enemy selected another lawful target')
    state=settle(strike(state,values=(10,) if champion else ()))
    state=finish_turn(state)
    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
    return initial,birth,state,actor


class PcMiracleNewPatientTests(TestCase):
    def assert_paid_actual_recovery(self,champion):
        initial,birth,before,actor=wounded_new_patient(champion=champion)
        old=before.enemy(actor)
        injury=old.state.injury
        self.assertTrue(injury.conditions.has(Condition.DRAINED))
        if champion:
            self.assertEqual(tuple(w.table_total for w in injury.wounds),(10,))
            self.assertTrue(injury.conditions.has(Condition.BURDENED))
            self.assertEqual(old.definition.generated_components.strength,1)
        else:self.assertEqual(injury.wounds,1)
        self.assertFalse(hasattr(old.state,'fate'))
        proof=build_pc_miracle(before,'pc','gm:heal-new-patient')
        self.assertEqual(proof.recoveries[0].spec.target_id,actor)
        self.assertIsNone(proof.recoveries[0].spec.patient_source)
        self.assertIsNotNone(proof.offer.recoveries[0].patient_source)
        self.assertEqual(actor_faith(before,'pc').observance.miracles.uses,(birth.payment,))
        self.assertTrue(proof.round_state.active_turn.action_slots[-1].executed)
        state=PcMeleeStep(before,proof).state
        healed=state.enemy(actor)
        self.assertEqual(healed.state.weapon_inventory,old.state.weapon_inventory)
        self.assertEqual(state.source,initial.source)
        self.assertEqual(state.enemies,before.enemies)
        self.assertFalse(healed.state.injury.conditions.has(Condition.DRAINED))
        if champion:
            self.assertTrue(healed.state.injury.wounds[0].healed)
            self.assertEqual(healed.state.injury.wounds[0].roll_values,(10,))
            self.assertTrue(healed.state.injury.conditions.has(Condition.BURDENED))
            from towr.domain.pc_npc_champion_models import npc_champion_body
            self.assertEqual(npc_champion_body(state,actor).daily_wounds,npc_champion_body(before,actor).daily_wounds)
        else:
            self.assertEqual(healed.state.injury.wounds,0)
            self.assertEqual(healed.state.injury.wound_limit,2)
            self.assertEqual(proof.recoveries[0].profile_wound_conditions,frozenset((Condition.DRAINED,)))
        self.assertFalse(hasattr(healed.state,'fate'))
        self.assertEqual(state.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(actor_faith(state,'pc').observance.miracles.uses,(birth.payment,proof.payment))
        # The healed runtime body takes its genuine already-owed first turn;
        # recovery grants neither a fresh actor nor an immediate extra action.
        continued=finish_turn(state)
        self.assertEqual(pc_melee_next_actor(continued),actor)
        continued=settle(strike(start_attack(continued),attacker_value=10,test_decisions=_Decisions()))
        self.assertEqual(continued.round_state.active_turn.actor_id,actor)
        self.assertEqual(len(continued.round_state.active_turn.action_slots),1)
        self.assertTrue(continued.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(replace(continued),continued)
        self.assertEqual(replace(deepcopy(state)),state)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,proof)
        forged=deepcopy(proof)
        object.__setattr__(forged.recoveries[0],'after',forged.recoveries[0].before)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(before,forged)
        return state

    def test_paid_healing_repairs_the_actual_c55_champion_and_preserves_carrying(self):
        self.assert_paid_actual_recovery(True)

    def test_paid_healing_repairs_the_actual_c55_white_wolf_and_ends_only_wound_drained(self):
        self.assert_paid_actual_recovery(False)
