"""Lady resources from real Prayer impacts and a Martyr recipient's Wound."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_drowned_prayer import initial,drowned,Price
from tests.integration.test_pc_morr_combat import commit,finish_turn
from tests.integration.test_pc_martyr_native import scene as martyr_scene,incoming
from tests.support.oath_sources import lady
from towr.domain.condition_models import Condition,StaggerChoice
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.oath_context_models import OathBattleContext
from towr.domain.pc_martyr_models import (
    execute_pc_martyr_wound,PcMartyrNegationAck,PcMartyrReturnProof,
)
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcWoundCompletionProof,PcFateDecline,build_pc_wound_completion,
    prepare_pc_melee_state,
)
from towr.domain.pc_oath_models import (
    LadyWoundDecisions,PcOathNegationAckProof,actor_oath,expected_oath_negation_ack,
    lady_wound_rule,
)
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def prebattle_blessing():
    return OathBattleContext('gm:lady-vows',True,lady_prayer_before_battle_confirmed=True)


class PcFaithLadyContinuationTests(TestCase):
    def test_second_actual_drowned_prayer_consumes_npc_blessing_from_its_negated_profile_wound(self):
        description=initial().source
        first=description.party[0]
        second=replace(first,actor_id='second',pc=replace(first.pc,id='second-profile'),
            fate=replace(first.fate,actor_id='second'),defeat_decisions=tuple(
                replace(row,attacker_id='second') for row in first.defeat_decisions))
        creature=replace(description.enemies[0].definition.generated_components,
            talents=(lady(free=True),),oath_context=prebattle_blessing())
        context=description.battlefield.faith_context
        context=replace(context,consciousness=(*context.consciousness,
            FaithConsciousnessFact('gm:second-awake','second',True)))
        description=replace(description,party=(first,second),pc_activation_order=('pc','second'),
            enemy_target_priority=('pc','second'),enemies=(creature.participant('minion1'),),
            battlefield=replace(description.battlefield,faith_context=context))
        state=prepare_pc_melee_state(description)
        original_oaths=state.oaths
        first_proof=drowned(state,'pc','minion1')
        state=PcMeleeStep(state,first_proof).state
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(actor_oath(state,'minion1').lady_uses,())
        state=finish_turn(state)
        second_proof=drowned(state,'second','minion1',
            decisions=LadyWoundDecisions(Price(StaggerChoice.SUFFER_WOUND)))
        wound=second_proof.effect.impact.profile_wound
        self.assertIsNotNone(wound)
        self.assertEqual(wound.wounds_inflicted,0)
        self.assertEqual(wound.negated_by_rule_id,lady_wound_rule('minion1'))
        state=PcMeleeStep(state,second_proof).state
        acknowledgement=expected_oath_negation_ack(state)
        self.assertIsInstance(acknowledgement,PcOathNegationAckProof)
        self.assertEqual(actor_oath(state,'minion1').lady_uses,(wound,))
        self.assertFalse(actor_oath(state,'minion1').lady.available)
        state=commit(state,acknowledgement)
        self.assertEqual(state.enemy('minion1').state.injury.wounds,0)
        self.assertFalse(state.enemy('minion1').state.injury.defeated)
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertIsNone(expected_oath_negation_ack(state))
        self.assertFalse(hasattr(state.enemy('minion1').state,'fate'))
        self.assertEqual(replace(state),state)
        with self.assertRaises((TypeError,ValueError)):commit(state,acknowledgement)
        forged=copy(state)
        object.__setattr__(forged,'oaths',original_oaths)
        with self.assertRaises((TypeError,ValueError)):replace(forged)

    def test_martyr_recipient_lady_ack_preserves_the_original_patient_and_resource_prefix(self):
        description=martyr_scene()
        priest=description.party[0]
        priest=replace(priest,talents=(*priest.talents,lady(free=True)),
            oath_context=prebattle_blessing())
        description=replace(description,party=(priest,*description.party[1:]))
        state=incoming(description)
        original=state.participant('patient')
        original_oaths=state.oaths
        original_fate=state.participant('pc').fate
        transfer=execute_pc_martyr_wound(state,SequenceRandom((1,)),_Decisions())
        self.assertEqual(transfer.target_id,'pc')
        self.assertEqual(transfer.result.wound_result.negated_by_rule_id,lady_wound_rule('pc'))
        state=PcMeleeStep(state,transfer).state
        acknowledgement=PcMartyrNegationAck(state,transfer.id)
        state=PcMeleeStep(state,acknowledgement).state
        self.assertIsNone(expected_oath_negation_ack(state))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline=PcFateDecline('pc',state.pending_wound.request_id,'wound',priest.fate_policy)
        self.assertIs(completion.outcome,CharacterWoundLifecycleOutcome.NEGATED)
        state=commit(state,PcWoundCompletionProof(completion,decline))
        returning=PcMartyrReturnProof(state,transfer.id)
        state=PcMeleeStep(state,returning).state
        self.assertEqual(state.participant('patient'),original)
        self.assertEqual(state.participant('pc').injury.wounds,())
        self.assertEqual(state.participant('pc').fate,original_fate)
        owner=actor_oath(state,'pc')
        self.assertEqual(len(owner.lady_uses),1)
        self.assertFalse(owner.lady.available)
        self.assertFalse(state.pending)
        self.assertIsNone(state.pending_wound)
        self.assertEqual(replace(state),state)
        with self.assertRaises((TypeError,ValueError)):PcMartyrNegationAck(state,transfer.id)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,returning)
        forged=copy(state)
        object.__setattr__(forged,'oaths',original_oaths)
        with self.assertRaises((TypeError,ValueError)):replace(forged)
