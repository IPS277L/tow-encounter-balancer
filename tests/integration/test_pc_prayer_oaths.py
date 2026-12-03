"""Real paid Prayer/Oath Tests and complete native resource admission."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_world_prayers import initial
from tests.support.oath_sources import with_native_outcome_owner
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_world_models import BeastOrderFacts
from towr.domain.faith_world_prayer_models import LordOfTheWildResult
from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_oath_models import actor_oath
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_prayer_test_fate_models import pc_prayer_post_payment_view
from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect,pc_world_prayer_test_request
from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
from towr.rules.test_resolution import KeepAllFailures


def prepared(*,reason,willpower):
    template,actor=initial(PrayerId.LORD_OF_THE_WILD)
    description=with_native_outcome_owner(template.source,actor=actor)
    member=description.participant(actor)
    member=replace(member,pc=replace(member.pc,reason=reason,willpower=willpower))
    before=prepare_pc_melee_state(replace(description,party=tuple(member if row.actor_id==actor else row
        for row in description.party)))
    offer=before.source.battlefield.faith_context.world.beast_orders[0]
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.LORD_OF_THE_WILD,
        (offer.beast_id,)))
    return before,actor,offer,action


def completed(before,offer,action,values):
    request=pc_world_prayer_test_request(before,action)
    receipt=resolve_pc_prayer_test(pc_prayer_post_payment_view(action),request,
        SequenceRandom(values),KeepAllFailures())
    result=LordOfTheWildResult(PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield),
        BeastOrderFacts(offer.gm_confirmation_id,offer.beast_id,offer.intended_order_id,
            offer.intended_order_id,offer.within_understanding,offer.great_danger,
            offer.far_from_hunting_grounds,False),receipt.result)
    proof=PcPrayerEffectProof(action,PcWorldPrayerEffect(result),test_fates=(receipt,))
    return proof,receipt


class PcPrayerOathIntegrationTests(TestCase):
    def test_paid_world_prayer_consumes_glorious_once_and_keeps_cold_full_source(self):
        before,actor,offer,action=prepared(reason=4,willpower=6)
        proof,receipt=completed(before,offer,action,(1,)*12)
        self.assertTrue(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID
            for row in receipt.base.test.quality_modifiers))
        after=PcMeleeStep(before,proof).state
        self.assertFalse(actor_oath(after,actor).honour.available)
        self.assertEqual(len(actor_oath(after,actor).honour_uses),1)
        self.assertEqual(after.participant(actor).fate,before.participant(actor).fate)
        self.assertTrue(after.round_state.active_turn.action_slots[-1].executed)
        self.assertEqual(proof.effect.effect.accepted_order_id,offer.intended_order_id)
        self.assertEqual(replace(after),after)
        with self.assertRaises(ValueError):PcMeleeStep(after,proof)
        forged=copy(actor_oath(after,actor))
        object.__setattr__(forged,'honour_uses',())
        with self.assertRaises(ValueError):replace(after,oaths=(forged,))

    def test_paid_world_prayer_uses_c20_raw_failure_and_actual_fate_without_burn(self):
        before,actor,offer,action=prepared(reason=2,willpower=2)
        proof,receipt=completed(before,offer,action,(10,10))
        self.assertEqual(receipt.result.test.successes,0)
        self.assertEqual(receipt.result.test.trace.initial_values,(10,10))
        self.assertEqual(receipt.result.test.effective_successes,2)
        after=PcMeleeStep(before,proof).state
        self.assertFalse(actor_oath(after,actor).honour.available)
        self.assertEqual(len(actor_oath(after,actor).honour_uses),1)
        self.assertEqual(after.participant(actor).fate.remaining_spends,
            before.participant(actor).fate.remaining_spends-1)
        self.assertEqual(after.participant(actor).fate.rating,before.participant(actor).fate.rating)
        self.assertEqual(after.participant(actor).fate.burns,before.participant(actor).fate.burns)
        self.assertEqual(proof.effect.effect.accepted_order_id,offer.intended_order_id)
        self.assertEqual(replace(after),after)
        with self.assertRaises(ValueError):PcMeleeStep(after,proof)
