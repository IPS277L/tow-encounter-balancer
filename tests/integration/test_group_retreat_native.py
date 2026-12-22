"""PG1.4 V120 group Retreat and actual GM1.1 VII97 Watch pursuit."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_whistleblower_native import watch_battle
from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.fate_models import FateSpendKind
from towr.domain.pc_group_retreat_models import (
    PcGroupRetreatDeclaration,PcRetreatEscapeChoice,PcRetreatCoverProof,PcGroupRetreatProof,
    retreat_departed_pc_ids,
)
from towr.domain.pc_melee_result_models import PcMeleeOutcome,PcWoundCompletionProof,pc_melee_proof_event
from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
from towr.domain.pc_whistleblower_models import PcWhistleblowerArrivalProof,WHISTLEBLOWER_RETREAT_RULE_ID
from towr.domain.retreat_models import RetreatAlternativePrice,RetreatEscapeMethod,RunForYourLivesOutcome
from towr.domain.test_models import TestQuality
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import complete_pc_melee_step


def declared(source,**kwargs):
    fact=PcGroupRetreatDeclaration('retreat','gm:retreat',1,source.pc_activation_order[0],source.pc_activation_order,**kwargs)
    return replace(source,battlefield=replace(source.battlefield,group_retreat=fact))


def steps(result,kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class GroupRetreatNativeTests(PcPreparedAssertions,TestCase):
    def test_initial_group_quits_with_one_actual_fate_no_turn_or_invented_death(self):
        source=declared(magic_battle('staff',fate=1))
        result=run_native(self,source,Constant(10))
        self.assertIs(result.outcome,PcMeleeOutcome.PARTY_DEFEATED)
        self.assertEqual(result.executed_actions,0)
        self.assertEqual(retreat_departed_pc_ids(result.state),('pc',))
        self.assertEqual(result.defeated_pc_ids,())
        cover,=steps(result,PcRetreatCoverProof)
        self.assertIs(cover.proof.funding.state.spends[0].kind,FateSpendKind.TACTICAL_RETREAT)
        pursuit,=steps(result,PcGroupRetreatProof)
        self.assertFalse(pursuit.proof.pursuit.was_pursued)
        self.assertEqual(pursuit.proof.table.rolls,())
        with self.assertRaises(ValueError):complete_pc_melee_step(pursuit.state,pursuit.proof)
        self.assert_same(source,factory=lambda _:Constant(10))
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        simulation=run_pc_melee_simulation(PcMeleeSimulationRequest(source,42,1),rng_factory=lambda _:Constant(10))
        self.assertEqual(simulation.records[0].retreated_pc_ids,('pc',))
        self.assertEqual(simulation.records[0].executed_actions,0)
        from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation
        self.assertEqual(summarize_pc_melee_simulation(simulation).party_retreated_count,1)

    def test_watch_arrival_before_player_side_is_actual_grim_pursuer(self):
        source=declared(watch_battle(count=1,ambush=True,fate=1),watch_call_ids=('call',))
        result=run_native(self,source,Constant(10))
        arrival,=steps(result,PcWhistleblowerArrivalProof)
        body,=pc_melee_proof_event(arrival.proof).arrivals
        final,=steps(result,PcGroupRetreatProof)
        proof=pc_melee_proof_event(final.proof)
        self.assertEqual(proof.pursuit.source_request.pursuing_enemy_ids,(body.actor_id,))
        self.assertEqual(proof.pursuit.failed_actor_ids,('pc',))
        escape,=proof.pursuit.escape_results
        self.assertIs(escape.attempt.method,RetreatEscapeMethod.ATHLETICS_TEST)
        self.assertTrue(any(row.rule_id==WHISTLEBLOWER_RETREAT_RULE_ID and row.quality is TestQuality.GRIM
            for row in escape.attempt.test.quality_modifiers))
        self.assertEqual(proof.table.table_total,10)
        self.assertIs(proof.table.outcome,RunForYourLivesOutcome.MARKED)
        self.assertEqual(result.executed_actions,1)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_watch_arrival_can_be_explicit_actual_opponent(self):
        source=declared(watch_battle(count=1,ambush=True,fate=1),watch_call_ids=('call',),
            escape_choices=(PcRetreatEscapeChoice('pc',opponent_watch_call_id='call',opponent_watch_reinforcement_id='new'),))
        result=run_native(self,source,Constant(10))
        body,=steps(result,PcWhistleblowerArrivalProof)[0].proof.arrivals
        escape,=steps(result,PcGroupRetreatProof)[0].proof.pursuit.escape_results
        self.assertIs(escape.attempt.method,RetreatEscapeMethod.OPPOSED_ATHLETICS_TEST)
        self.assertEqual(escape.attempt.opposing_enemy_id,body.actor_id)
        self.assertTrue(any(row.rule_id==WHISTLEBLOWER_RETREAT_RULE_ID for row in escape.attempt.test.initiator.quality_modifiers))

    def test_blood_is_actual_pending_wound_before_pursuit(self):
        source=declared(magic_battle('staff'),alternative_price=RetreatAlternativePrice.BLOOD,price_actor_id='pc')
        result=run_native(self,source,Constant(3))
        cover,=steps(result,PcRetreatCoverProof)
        wound,=steps(result,PcWoundCompletionProof)
        final,=steps(result,PcGroupRetreatProof)
        self.assertEqual(wound.source.pending_wound,cover.proof.blood.pending_character_wound)
        self.assertEqual(len(result.state.participant('pc').injury.wounds),1)
        self.assertEqual(final.source.pending_wound,None)
        self.assertEqual(retreat_departed_pc_ids(result.state),('pc',))
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_materiel_drops_exact_valuable_weapon_without_spending_an_action(self):
        source=magic_battle('staff')
        weapon=initial_pc_weapon_inventory(source.party[0]).active
        source=declared(source,alternative_price=RetreatAlternativePrice.MATERIEL,price_actor_id='pc',valuable_weapon_id=weapon.id)
        result=run_native(self,source,Constant(3))
        cover,=steps(result,PcRetreatCoverProof)
        drop=cover.proof.weapon_drop
        self.assertEqual(drop.weapon_id,weapon.id)
        self.assertEqual(result.state.battlefield.spatial.placement_for(drop.marker_id).zone_id,
            result.state.battlefield.spatial.placement_for('pc').zone_id)
        self.assertIs(result.state.participant('pc').weapon_inventory.item(weapon.id).location,WeaponItemLocation.DROPPED)
        self.assertEqual(result.executed_actions,0)
        self.assert_same(source,factory=lambda _:Constant(3))

    def test_misfortune_is_explicit_gm_consequence_not_invented_damage(self):
        source=declared(magic_battle('staff'),alternative_price=RetreatAlternativePrice.MISFORTUNE,misfortune_id='gm:opportunity')
        result=run_native(self,source,Constant(3))
        cover,=steps(result,PcRetreatCoverProof)
        self.assertEqual(cover.proof.misfortune_id,'gm:opportunity')
        self.assertEqual(result.state.participant('pc').injury.wounds,())
        self.assertEqual(result.executed_actions,0)

    def test_opposed_escape_and_explicit_lore_automatic_success(self):
        from towr.domain.talent_models import TalentOwnerFacts,TalentLoreFact
        source=magic_battle('staff',players=2,fate=1)
        member=replace(source.party[1],talent_facts=TalentOwnerFacts(lores=(TalentLoreFact('woodcraft'),)))
        source=replace(source,party=(source.party[0],member))
        enemy,=source.enemy_activation_order
        source=declared(source,pursuer_ids=(enemy,),escape_choices=(PcRetreatEscapeChoice('pc',opponent_id=enemy),
            PcRetreatEscapeChoice(member.actor_id,lore_id='woodcraft',lore_approval_id='gm:woodcraft-route')))
        result=run_native(self,source,Constant(3))
        proof=steps(result,PcGroupRetreatProof)[0].proof
        opposed,lore=proof.pursuit.escape_results
        self.assertIs(opposed.attempt.method,RetreatEscapeMethod.OPPOSED_ATHLETICS_TEST)
        self.assertEqual(opposed.attempt.opposing_enemy_id,enemy)
        self.assertIs(lore.attempt.method,RetreatEscapeMethod.LORE_AUTOMATIC_SUCCESS)
        self.assertTrue(lore.succeeded)
        self.assertIsNone(lore.test_result)
        self.assertEqual(tuple(actor for actor,_,_ in proof.tests),('pc',enemy))
