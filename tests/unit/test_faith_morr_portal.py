"""A real dead mortality ledger may retire its own actual Dawn cause.

This composes independently authenticated components in a read-only proposed
view. It does not claim that the combined mortality scene was admitted as a
complete native encounter or grant that view an action.
"""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_portal_prayer import scene,local
from tests.unit.test_faith_morr_death import protection,fixed_wound,released
from towr.domain.condition_models import Condition
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.faith_morr_portal_models import MorrPortalConditionChange
from towr.domain.faith_portal_condition_models import PortalDrainedCleanup
from towr.domain.faith_undead_prayer_models import PortalDawnBoundary
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_portal_prayer_models import PortalPhysicalView


class MorrPortalExpiryTests(TestCase):
    def test_actual_dawn_removes_own_drained_after_confirmed_death_without_health_or_prefix_rewrite(self):
        before=scene()
        crossing=local(before)
        history=crossing.result.histories[0]
        body=crossing.result.updates['party'][0].injury
        self.assertTrue(body.conditions.has(Condition.DRAINED))
        ledger=protection(body,battle_id=before.source.id,target_id='pc')
        actual=fixed_wound(24,ledger.state,'actual:terminal',target_id='pc')
        ledger=append_morr_mortality(ledger,MorrFixedCharacterWound(actual))
        ledger=append_morr_mortality(ledger,released(ledger.current_contact))
        self.assertTrue(ledger.dead)
        self.assertTrue(ledger.state.dead)
        changes={'party':(replace(before.participant('pc'),injury=ledger.state),),
            'morr_protections':(ledger,)}
        view=PortalPhysicalView(MorrPhysicalView(before,changes),(history,),crossing.result.sides)
        dawn=PortalDawnBoundary('actual:dawn','gm:dawn',before.source.id,history.threshold.id)
        after=replace(history,events=(*history.events,dawn))
        cleanup=PortalDrainedCleanup(history,after)
        receipt=MorrPortalConditionChange('actual:dawn:body','pc',view,(after,),cleanups=(cleanup,))
        expired=append_morr_mortality(ledger,receipt)
        self.assertTrue(expired.dead)
        self.assertTrue(expired.state.dead)
        self.assertFalse(expired.state.conditions.has(Condition.DRAINED))
        self.assertEqual(expired.state,replace(ledger.state,conditions=expired.state.conditions))
        self.assertEqual(expired.pending_causes,ledger.pending_causes)
        self.assertEqual(expired.terminal_wounds,ledger.terminal_wounds)
        with self.assertRaises((ValueError,TypeError)):
            append_morr_mortality(expired,receipt)
        stale=PortalPhysicalView(MorrPhysicalView(before,{**changes,'morr_protections':(protection(
            body,battle_id=before.source.id,target_id='pc'),)}),(history,),crossing.result.sides)
        with self.assertRaises((ValueError,TypeError)):
            append_morr_mortality(ledger,replace(receipt,source=stale))
