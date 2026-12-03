"""Canonical non-Wound magical Minion defeat and genuine paid Morr contact."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_death import protection,released
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.faith_morr_magic_models import MorrMagicMinionDefeat
from towr.domain.injury_models import ProfileInjuryState,MinionStaggerDefeatSpec,MinionStaggerDefeatOutcome
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_minion_models import PcMagicMinionDefeatAck
from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind
from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
from towr.domain.undead_minion_models import UndeadMinionSource,undead_minion_stagger_defeat_spec
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


def repeated_effect(*,fled=False):
    empty=ProfileInjuryState(0,1)
    first=StaggerImpactRequest('first:impact','hero',TargetInjuryPolicy.MINION,empty,False,False)
    actual=resolve_stagger_impact(first,SequenceRandom(()))
    spec=(MinionStaggerDefeatSpec('RULE-PROFILE-GREENSKIN-001:dirty-coward') if fled else
        undead_minion_stagger_defeat_spec(UndeadMinionSource('hero'),'hero'))
    request=StaggerImpactRequest('actual:effect','hero',TargetInjuryPolicy.MINION,
        actual.state,False,False,minion_stagger_defeat=spec)
    impact=resolve_stagger_impact(request,SequenceRandom(()))
    task=PcMagicTask(request.id,PcMagicTaskKind.STAGGER,'hero')
    return request,PcMagicEffectProof(task,impact,previous_injury=actual.state)


class MagicMinionSourceTests(TestCase):
    def test_destroyed_minion_retains_zero_wounds_and_waits_for_real_contact_loss(self):
        request,proof=repeated_effect()
        receipt=MorrMagicMinionDefeat('battle',request,proof)
        self.assertTrue(receipt.fatal)
        initial=protection(request.target_state)
        protected=append_morr_mortality(initial,receipt)
        self.assertEqual(protected.state.wounds,0)
        self.assertFalse(protected.dead)
        self.assertTrue(protected.state.defeated)
        self.assertEqual(protected.pending_causes,(receipt,))
        self.assertTrue(protected.state.conditions.has(Condition.STAGGERED))
        ended=append_morr_mortality(protected,released(protected.current_contact))
        self.assertTrue(ended.dead)
        self.assertEqual(ended.state,proof.result.state)
        self.assertEqual(ended.state.wounds,0)
        self.assertEqual(replace(ended),ended)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(protected,receipt)

    def test_dirty_coward_is_actual_nonlethal_defeat_even_with_a_protecting_contact(self):
        request,proof=repeated_effect(fled=True)
        receipt=MorrMagicMinionDefeat('battle',request,proof)
        self.assertFalse(receipt.fatal)
        after=append_morr_mortality(protection(request.target_state),receipt)
        self.assertTrue(after.state.defeated)
        self.assertFalse(after.dead)
        self.assertEqual(after.pending_causes,())
        self.assertIs(after.state.defeat_cause.outcome,MinionStaggerDefeatOutcome.FLED)
        self.assertFalse(append_morr_mortality(after,released(after.current_contact)).dead)

    def test_full_effect_source_and_immutable_ack_reject_cached_result_tampering(self):
        request,proof=repeated_effect()
        forged=deepcopy(proof)
        object.__setattr__(forged.result,'state',request.target_state)
        with self.assertRaises((ValueError,TypeError)):MorrMagicMinionDefeat('battle',request,forged)
        with self.assertRaises((ValueError,TypeError)):replace(PcMagicMinionDefeatAck(proof),weighted_net_drops=[])
        with self.assertRaises((ValueError,TypeError)):MorrMagicMinionDefeat('battle',replace(request,target_id='other'),proof)
