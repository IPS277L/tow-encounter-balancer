"""Real fall/Wound/acknowledgement, then the deferred Hazard Condition price."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_portal_forced import falling_prefix
from tests.integration.test_pc_morr_combat import Constant,commit
from towr.domain.condition_models import Condition
from towr.domain.faith_portal_forced_models import PortalForcedHazardFact,PortalForcedHazardKind
from towr.domain.pc_falling_models import (
    expected_pc_falling_request,falling_hazard_request,PcFallingProof,build_pc_falling_acknowledgement,
)
from towr.domain.pc_hazard_stagger_models import (
    pc_hazard_stagger_request,resolve_pc_hazard_stagger,expected_pc_hazard_conditions,
)
from towr.domain.pc_melee_result_models import PcMeleeStep,PcFateDecline,PcWoundCompletionProof,build_pc_wound_completion
from towr.domain.pc_portal_forced_movement_models import expected_pc_portal_forced_movement,execute_pc_portal_forced_movement
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


class HazardStaggerNativeTests(TestCase):
    def test_completed_hazard_wound_then_real_stagger_then_remaining_conditions(self):
        fact=PortalForcedHazardFact('actual:landing-collision','gm:collision',
            PortalForcedHazardKind.ENVIRONMENTAL,1,True,
            (Condition.BLINDED,Condition.STAGGERED,Condition.DEAFENED))
        state=falling_prefix(undead=True,forced_hazard=fact)
        forced=execute_pc_portal_forced_movement(expected_pc_portal_forced_movement(state),
            SequenceRandom((10,10,10,1,1,1)))
        landed=PcMeleeStep(state,forced).state
        request=expected_pc_falling_request(landed)
        test=resolve_test(request.avoidance_test,Constant(10))
        result=resolve_hazard(falling_hazard_request(request,test),Constant(1))
        decline=PcFateDecline('pc',request.avoidance_test.id,'test',landed.source.participant('pc').fate_policy)
        wounded=commit(landed,PcFallingProof(request,test,result,decline))
        self.assertIsNotNone(wounded.pending_wound)
        self.assertIsNone(pc_hazard_stagger_request(wounded))
        self.assertFalse(wounded.participant('pc').injury.conditions.has(Condition.BLINDED))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
        decline=PcFateDecline('pc',wounded.pending_wound.request_id,'wound',wounded.source.participant('pc').fate_policy)
        completed=commit(wounded,PcWoundCompletionProof(completion,decline))
        acknowledged=commit(completed,build_pc_falling_acknowledgement(completed))
        injury=acknowledged.participant('pc').injury
        self.assertTrue(injury.conditions.has(Condition.BLINDED))
        self.assertFalse(injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(injury.conditions.has(Condition.DEAFENED))
        paid=resolve_pc_hazard_stagger(acknowledged,SequenceRandom(()),_Decisions())
        self.assertEqual(paid.request.target_state,injury)
        with self.assertRaises((TypeError,ValueError)):replace(paid,hazard_id='foreign-hazard')
        priced=PcMeleeStep(acknowledged,paid).state
        self.assertTrue(priced.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(priced.participant('pc').injury.conditions.has(Condition.DEAFENED))
        self.assertEqual(priced.participant('pc').injury.wounds,injury.wounds)
        self.assertEqual(priced.participant('pc').daily_wounds,acknowledged.participant('pc').daily_wounds)
        self.assertEqual(priced.round_state,acknowledged.round_state)
        tail=expected_pc_hazard_conditions(priced)
        final=PcMeleeStep(priced,tail).state
        self.assertTrue(final.participant('pc').injury.conditions.has(Condition.DEAFENED))
        self.assertIsNone(pc_hazard_stagger_request(final))
        self.assertIsNone(expected_pc_hazard_conditions(final))
        self.assertEqual(final.participant('pc').fate,acknowledged.participant('pc').fate)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(final,paid)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(final,tail)
