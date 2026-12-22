"""A real Beastman horn uses its own source and actual Leadership responses."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from towr.domain.condition_models import Condition
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.pc_brayhorn_models import BrayhornUse,BrayhornRecipient,BrayhornChoice,BRAYHORN_RULE_ID
from towr.domain.pc_silver_horn_models import PcSilverHornActionProof,PcSilverHornEffectProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.turn_models import CombatSide


def battle(*,count=3):
    source=magic_battle('staff',count=count,distance='long')
    actor=source.enemy_activation_order[0]
    npcs=tuple(replace(row.definition.generated_components,
        support=NpcSupportSource('gm:beast',beastman=True,brayhorn=index==0),
        fellowship=3,leadership=4).participant(row.state.actor_id)
        for index,row in enumerate(source.enemies))
    recipients=(BrayhornRecipient(actor,BrayhornChoice.GAIN_STAGGERED),
        BrayhornRecipient(source.enemy_activation_order[1],BrayhornChoice.MOVE,'arena:zone:3'),
        BrayhornRecipient(source.enemy_activation_order[2],BrayhornChoice.REMOVE_STAGGERED))
    return replace(source,enemies=npcs,facts=replace(source.facts,no_ambush=False),
        battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,
            brayhorn_uses=(BrayhornUse('warherd',actor,1,recipients),)))


class BrayhornTests(TestCase):
    def test_paid_horn_without_music_lore_and_actual_move_any_adjacent_zone(self):
        source=battle()
        action=first_step(source,PcSilverHornActionProof,rng=Constant(1))
        proof=pc_melee_proof_event(action.proof)
        self.assertEqual(proof.request.rule_id,BRAYHORN_RULE_ID)
        self.assertEqual(len(proof.selected),3)
        self.assertIsNone(proof.glorious)
        self.assertTrue(action.state.round_state.active_turn.action_slots[0].closed)
        first=first_step(source,PcSilverHornEffectProof,before=action.state,rng=Constant(1))
        effect=pc_melee_proof_event(first.proof)
        self.assertTrue(effect.injury.conditions.has(Condition.STAGGERED))
        second=first_step(source,PcSilverHornEffectProof,before=first.state,rng=Constant(1))
        effect=pc_melee_proof_event(second.proof)
        self.assertIsNotNone(effect.segment)
        self.assertEqual(effect.rule_id,BRAYHORN_RULE_ID)
        self.assertEqual(second.state.battlefield.spatial.placement_for(effect.actor_id).zone_id,'arena:zone:3')
        self.assertEqual(second.state.battlefield.spatial.free_move_used_entity_ids,
            second.source.battlefield.spatial.free_move_used_entity_ids)

    def test_failure_retains_the_paid_action_without_responses(self):
        source=battle()
        action=first_step(source,PcSilverHornActionProof,rng=Constant(10))
        proof=pc_melee_proof_event(action.proof)
        self.assertEqual(proof.result.effective_successes,0)
        self.assertFalse(proof.selected)
        self.assertTrue(action.state.round_state.active_turn.action_slots[0].closed)

    def test_native_json_replay_and_prepared(self):
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        source=battle()
        result=run_native(self,source,Constant(1))
        self.assertEqual(sum(type(pc_melee_proof_event(step.proof)) is PcSilverHornActionProof
            for step in result.steps),1)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))

    def test_removal_of_actual_removable_stagger(self):
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
        from towr.domain.pc_actor_models import pc_actor_injury
        source=battle()
        actor=source.enemy_activation_order[0]
        recipient=source.enemy_activation_order[1]
        source=replace(source,battlefield=replace(source.battlefield,
            brayhorn_uses=(BrayhornUse('warherd',actor,1,
                (BrayhornRecipient(recipient,BrayhornChoice.REMOVE_STAGGERED),)),),
            toxin_exposures=(exposure(target=recipient,anchor_actor_id=actor,
                failure_conditions=(Condition.STAGGERED,)),)))
        exposed=first_step(source,PcHazardStaggerProof,rng=Constant(10))
        self.assertTrue(pc_actor_injury(exposed.state,recipient).conditions.has(Condition.STAGGERED))
        effect=first_step(source,PcSilverHornEffectProof,before=exposed.state,rng=Constant(1))
        self.assertEqual(pc_melee_proof_event(effect.proof).rule_id,BRAYHORN_RULE_ID)
        self.assertFalse(pc_actor_injury(effect.state,recipient).conditions.has(Condition.STAGGERED))
