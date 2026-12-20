"""Paid native Martyr redirects one real fatal Wound into a Morr-protected body."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_initial_morr_prayer import allied_source
from tests.integration.test_pc_morr_combat import finish_turn,start_attack,strike
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.faith_morr_martyr_models import (
    MorrMartyrProfileWound,apply_pc_martyr_profile_mortality,
)
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_martyr_models import execute_pc_martyr_wound
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_models import DeityId
from towr.engine.pc_melee_runner import _Decisions


def profile_transfer(*,disposition=NpcDefeatDisposition.KILLED):
    base=allied_source()
    ally=base.npc_allies[0]
    shallyan=replace(ally.definition.generated_components,talents=faith_talents(2,deity=DeityId.SHALLYA))
    priest=description(PrayerId.STAY_MORRS_HAND).party[0]
    context=replace(base.battlefield.faith_context,martyr_defeat_disposition=disposition,shallya_merciful_actor_ids=(),
        consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:morr-awake','pc',True)),creatures=(FaithCreatureFact('minion1',False),))
    source=replace(base,party=(priest,),npc_allies=(shallyan.participant('ally',side=ally.state.side),),
        enemy_target_priority=('pc','ally'),battlefield=replace(base.battlefield,faith_context=context),max_rounds=2)
    state=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'ally',PrayerId.MARTYR,('pc',)))
    state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
    state=finish_turn(state)
    morr=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','ally'))
    state=PcMeleeStep(state,morr).state
    state=strike(start_attack(finish_turn(state)))
    proof=execute_pc_martyr_wound(state,SequenceRandom(()),_Decisions())
    return state,proof


class MartyrMorrIntegrationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before,cls.proof=profile_transfer()

    def test_actual_profile_recipient_owns_one_fatal_cause_and_full_original_source(self):
        receipt=MorrMartyrProfileWound(self.proof)
        ledger=self.before.morr_protections[0]
        following=append_morr_mortality(ledger,receipt)
        self.assertEqual(receipt.target_id,'ally')
        self.assertEqual(receipt.request,self.proof.route.preparation.wound)
        self.assertEqual(receipt.result.wounds_inflicted,1)
        self.assertEqual(receipt.previous_state,ledger.state)
        self.assertEqual(receipt.state.wounds,1)
        self.assertTrue(receipt.fatal)
        self.assertEqual(receipt.disposition,NpcDefeatDisposition.KILLED)
        self.assertEqual(receipt.cause_key,('profile',receipt.request.id))
        self.assertIs(receipt.proof.obligation,self.proof.obligation)
        self.assertEqual(receipt.proof.obligation.target_id,'pc')
        self.assertFalse(hasattr(receipt,'decision'))
        self.assertFalse(following.dead)
        self.assertTrue(following.protected)
        self.assertEqual(following.pending_causes,(receipt,))
        self.assertIsNone(following.daily_wounds)
        self.assertEqual(self.before.participant('pc').injury.wounds,())

    def test_handler_updates_only_actual_profile_ledger_and_rejects_replay(self):
        updates={}
        apply_pc_martyr_profile_mortality(self.before,self.proof,updates)
        actual=updates['morr_protections'][0]
        self.assertEqual(actual,append_morr_mortality(self.before.morr_protections[0],MorrMartyrProfileWound(self.proof)))
        self.assertEqual(self.before.morr_protections[0].entries,())
        with self.assertRaises((TypeError,ValueError)):
            append_morr_mortality(actual,MorrMartyrProfileWound(self.proof))
        self.assertEqual(replace(deepcopy(actual)),actual)

    def test_native_ack_return_and_own_turn_release_execute_only_the_same_real_cause(self):
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.pc_martyr_models import PcMartyrProfileAck,PcMartyrReturnProof
        from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_round_participants,pc_melee_next_actor
        from towr.domain.pc_faith_observation_models import PcMorrReleaseProof
        from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatTurnStartRequest
        from towr.rules.turn_resolution import advance_combat_round,start_combat_turn
        before=self.before;victim=before.participant('pc')
        state=PcMeleeStep(before,self.proof).state
        ledger=state.morr_protections[0]
        self.assertFalse(ledger.dead)
        self.assertTrue(ledger.state.defeated)
        self.assertEqual(len(ledger.pending_causes),1)
        cause=ledger.pending_causes[0]
        self.assertIs(type(cause),MorrMartyrProfileWound)
        self.assertEqual(cause.proof,self.proof)
        self.assertEqual(state.participant('pc'),victim)
        state=PcMeleeStep(state,PcMartyrProfileAck(state,self.proof.id)).state
        state=PcMeleeStep(state,PcMartyrReturnProof(state,self.proof.id)).state
        self.assertEqual(state.pending,())
        self.assertIsNone(state.pending_actor_id)
        self.assertFalse(state.morr_protections[0].dead)
        self.assertEqual(state.morr_protections[0].pending_causes,(cause,))
        ended=finish_turn(state)
        advanced=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
            state.source.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
        self.assertEqual(pc_melee_next_actor(advanced),'pc')
        state=commit(advanced,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(advanced,'pc')+':start',advanced.round_state,'pc')))
        protected=state.morr_protections[0]
        release=PcMorrReleaseProof('actual:martyr:release','pc',
            protected.contact.activation.instance_id,len(state.history))
        released=PcMeleeStep(state,release).state
        self.assertTrue(released.morr_protections[0].dead)
        self.assertEqual(released.morr_protections[0].pending_causes,(cause,))
        self.assertEqual(released.enemy('ally').state.injury.wounds,1)
        self.assertEqual(released.participant('pc'),victim)

    def test_foreign_mortality_prefix_or_changed_profile_result_is_rejected(self):
        receipt=MorrMartyrProfileWound(self.proof)
        ledger=self.before.morr_protections[0]
        with self.assertRaises(ValueError):
            append_morr_mortality(replace(ledger,battle_id='foreign'),receipt)
        forged=deepcopy(self.proof)
        object.__setattr__(forged.result,'wounds_inflicted',2)
        with self.assertRaises((TypeError,ValueError)):MorrMartyrProfileWound(forged)
        with self.assertRaises((TypeError,ValueError)):MorrMartyrProfileWound(object())
