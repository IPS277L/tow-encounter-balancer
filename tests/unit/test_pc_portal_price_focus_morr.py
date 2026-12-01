"""Literal wave death receipts and actual Morr deferral, no native gate claim."""
from unittest import TestCase
from dataclasses import replace

from tests.unit.test_m48_pc_wave_focus_glorious import activation, receipt, state
from tests.support.pc_book_npc_scenarios import book_pc_scenario
from tests.unit.test_faith_morr_death import protection, released
from towr.domain.faith_morr_death_models import MorrProfileWound, append_morr_mortality
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_npc_distraction_models import (
    PcNpcDistractionExpiredProof, wave_distraction_from_profile_wound,
    expected_pc_npc_distraction_expiry, validate_pc_npc_distractions,
)
from towr.domain.pc_warped_form_models import PcWarpedFormEndProof
from towr.rules.stagger_impact_resolution import profile_wound_request_for_impact


class ProtectedFocusTests(TestCase):
    def test_raw_killed_source_waits_for_real_morr_death_in_query_and_history_bank(self):
        source=book_pc_scenario(skin_wolves=2,brewguards=1,footpads=0,townsfolk=0,pc_count=1,max_rounds=1)
        first=activation()
        hit,ack=receipt(first,'brewguard1')
        cause=wave_distraction_from_profile_wound(source,first,ack)
        second=activation('skin_wolf2',('pc1','skin_wolf1'),'wave2')
        fatal,death_ack=receipt(second,'skin_wolf1',wounds=2,limit=3,disposition=NpcDefeatDisposition.KILLED)
        history=(first,hit,ack,PcWarpedFormEndProof('wave1'),second,fatal,death_ack)
        current=state(source,history,causes=(cause,),wounded=('brewguard1',),defeated=('skin_wolf1',))
        raw_expiry=expected_pc_npc_distraction_expiry(current)
        self.assertIs(type(raw_expiry),PcNpcDistractionExpiredProof)
        request=profile_wound_request_for_impact(fatal.request,
            replace(fatal.request.target_state,conditions=fatal.result.stagger.state))
        ledger=protection(request.state,battle_id=source.id,target_id='skin_wolf1')
        ledger=append_morr_mortality(ledger,MorrProfileWound('skin_wolf1',request,
            fatal.result.profile_wound,death_ack.decision))
        self.assertTrue(ledger.state.defeated)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes),1)
        current.morr_protections=(ledger,)
        self.assertIsNone(expected_pc_npc_distraction_expiry(current))
        validate_pc_npc_distractions(current)
        premature=state(source,(*history,raw_expiry),wounded=('brewguard1',),defeated=('skin_wolf1',))
        premature.morr_protections=(ledger,)
        with self.assertRaisesRegex(ValueError,'living Morr-protected focus'):
            validate_pc_npc_distractions(premature)
        dead=append_morr_mortality(ledger,released(ledger.current_contact))
        self.assertTrue(dead.dead)
        current.morr_protections=(dead,)
        self.assertEqual(expected_pc_npc_distraction_expiry(current),raw_expiry)
        after=state(source,(*history,raw_expiry),wounded=('brewguard1',),defeated=('skin_wolf1',))
        after.morr_protections=(dead,)
        validate_pc_npc_distractions(after)
