"""Both actual prices of an interrupted Casting survive Willpower overflow."""
from dataclasses import replace
from unittest import TestCase
from tests.unit.test_ongoing_spell_resolution import request,magic
from tests.helpers import SequenceRandom
from towr.domain.magic_models import WizardMagicState,MiscastPoolIncreaseRequest,MiscastPoolIncreaseSourceKind,MiscastPoolResolutionRequest
from towr.domain.magic_willpower_models import MagicWillpowerPurpose
from towr.domain.ongoing_spell_models import OngoingDispelResult
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelTestProof,_dispel_action_pool
from towr.rules.miscast_resolution import prepare_miscast,resolve_miscast_roll
from towr.domain.magic_models import MiscastPreparationRequest


class OngoingDispelInterruptionTests(TestCase):
    def execution(self,values,*,level=1):
        original=WizardMagicState(casting_lore_id='elementalism',casting_successes=1,latest_casting_roll_successes=1)
        source=request()
        own=magic('first','interrupted',MagicWillpowerPurpose.DISPELLING,values,level=level,state=original)
        result=OngoingDispelResult(replace(source,dispelling=own))
        start=PcOngoingDispelTestProof(source.instance.id,source.round_state,source.slot_index,own.source,own)
        return start,result

    def test_overflow_registers_both_sources_and_one_final_pool(self):
        start,result=self.execution((9,9))
        skipped,pool=_dispel_action_pool(start,result)
        self.assertEqual(start.result.state.miscast_dice,2)
        self.assertEqual(skipped.source.amount,1)
        self.assertIs(skipped.source.source_kind,MiscastPoolIncreaseSourceKind.ACTION)
        self.assertEqual(skipped.source.source_id,result.action.id)
        self.assertEqual(pool.state.miscast_dice,3)
        prepared=prepare_miscast(MiscastPreparationRequest('actual:prepare',pool.roll_request,pool.state))
        roll=resolve_miscast_roll(prepared.follow_ups[-1],prepared.state,SequenceRandom((1,1,1)))
        self.assertEqual(roll.roll_values,(1,1,1))
        self.assertEqual(prepared.follow_ups[-1].bonus_dice,0)
        with self.assertRaises(ValueError):
            MiscastPoolResolutionRequest('illegal-replay',MiscastPoolIncreaseRequest('extra','first',1,
                MiscastPoolIncreaseSourceKind.ACTION,result.action.id,'RULE-MAGIC-004:skipped-casting-test'),
                start.result.state,1)

    def test_safe_pool_preserves_progress_and_rejects_repeated_action_price(self):
        start,result=self.execution((9,),level=4)
        skipped,pool=_dispel_action_pool(start,result)
        self.assertEqual(pool.state.miscast_dice,2)
        self.assertEqual(pool.state.casting_successes,1)
        self.assertIsNone(pool.roll_request)
        self.assertIn(result.action.id,skipped.consumed_action_execution_ids)
        with self.assertRaises(ValueError):_dispel_action_pool(start,result,(result.action.id,))
