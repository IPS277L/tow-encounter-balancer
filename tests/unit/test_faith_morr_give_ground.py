"""Prepared current geometry with a genuine paid Bitter/Stagger source.

This isolates the condition receipt. It is not a full native movement history.
"""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_ailment_prayers import initial, paid
from tests.integration.test_pc_drowned_prayer import Price
from towr.domain.condition_models import Condition, StaggerChoice
from towr.domain.faith_morr_give_ground_models import MorrBitterGiveGroundConditions
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_bitter_stagger_models import (
    pc_bitter_stagger_request, PcBitterStaggerProof,
    expected_pc_bitter_give_ground, apply_pc_bitter_give_ground,
)
from towr.domain.pc_melee_result_models import PcMeleeStep, prepare_pc_melee_state
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_scene_feature_models import PcZoneFeatures
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


class BitterGiveGroundConditionTests(TestCase):
    def test_enemy_zone_broken_is_literal_current_body_change_not_a_wound_or_resource_reset(self):
        template, actor, target=initial(complication_counts=(0,),
            symptom_conditions=frozenset((Condition.STAGGERED,)),
            priest_conditions=frozenset((Condition.STAGGERED,)))
        description=replace(template.source,battlefield=replace(template.source.battlefield,
            zone_features=(PcZoneFeatures(1,difficult_terrain=True),)))
        transferred,paid_proof=paid(prepare_pc_melee_state(description),actor,target,die=10)
        request=pc_bitter_stagger_request(transferred)
        pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,
            resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.GIVE_GROUND)))).state
        open_move=expected_pc_bitter_give_ground(pending)
        before=copy(pending)
        object.__setattr__(before,'battlefield',with_actor_placement(pending.battlefield,target,
            open_move.request.destination_zone_id))
        move=expected_pc_bitter_give_ground(before)
        self.assertTrue(move.result.entered_enemy_zone)
        receipt=MorrBitterGiveGroundConditions(before,move)
        self.assertTrue(receipt.state.conditions.has(Condition.BROKEN))
        self.assertEqual(receipt.previous_state,pc_actor_injury(before,actor))
        self.assertEqual(replace(receipt.state,conditions=receipt.previous_state.conditions),receipt.previous_state)
        updates={}
        apply_pc_bitter_give_ground(before,move,updates)
        after=MorrPhysicalView(before,updates)
        self.assertEqual(pc_actor_injury(after,actor),receipt.state)
        self.assertEqual(after.participant(actor).fate,before.participant(actor).fate)
        self.assertEqual(after.participant(actor).daily_wounds,before.participant(actor).daily_wounds)
        self.assertEqual(after.round_state,before.round_state)
        self.assertFalse(after.pending)
        with self.assertRaises(ValueError):replace(receipt,before=pending)
        forged=copy(receipt)
        object.__setattr__(forged,'state',replace(receipt.state,dead=True))
        self.assertNotEqual(forged,replace(forged))
