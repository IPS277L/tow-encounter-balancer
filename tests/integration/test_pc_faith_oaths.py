"""Faith and Oath resources in genuine native combat histories.

Every clock, attack and Wound acknowledgement is actually executed. These
tests do not extend the scenario roster, manufacture frames or open the
general Faith runner gate.
"""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike
from tests.integration.test_pc_miracle_revival import settle
from tests.support.oath_sources import context,honour,lady
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithConsciousnessFact
from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
from towr.domain.oath_context_models import OathBattleContext
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcWoundCompletionProof,prepare_pc_melee_state,_pc_test,
)
from towr.domain.pc_oath_models import (
    PcLadyPrayerProof,PcOathNegationAckProof,actor_oath,build_pc_lady_prayer,
    expected_oath_negation_ack,lady_prayer_selected,
)
from towr.domain.talent_lady_prayer_models import execute_lady_prayer
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
from towr.engine.pc_melee_runner import _Decisions


def honour_priest_source():
    description=priest_source(held=True,deity=DeityId.TAAL)
    member=description.party[0]
    return replace(description,party=(replace(member,talents=(*member.talents,honour()),
        oath_context=context()),))


class PcFaithOathNativeTests(TestCase):
    def test_explicit_unconscious_faith_owner_cannot_execute_the_lady_action(self):
        description=priest_source(held=True,deity=DeityId.TAAL)
        member=description.party[0]
        scene=description.battlefield.faith_context
        scene=replace(scene,consciousness=tuple(replace(row,conscious=False)
            if row.actor_id==member.actor_id else row for row in scene.consciousness))
        description=replace(description,party=(replace(member,talents=(*member.talents,lady(free=True)),
            oath_context=OathBattleContext('gm:lady-vows',True)),),
            battlefield=replace(description.battlefield,faith_context=scene))
        before=start_attack(prepare_pc_melee_state(description))
        proof=PcLadyPrayerProof(execute_lady_prayer(build_pc_lady_prayer(before)))
        with self.assertRaisesRegex(ValueError,'unconsciousness'):commit(before,proof)
        self.assertFalse(before.round_state.active_turn.action_slots[0].closed)
        self.assertFalse(actor_oath(before,'pc').lady.available)

    def test_pc_attack_consumes_glorious_once_and_cold_admission_rejects_restored_oath(self):
        initial=prepare_pc_melee_state(honour_priest_source())
        original_fate=initial.participant('pc').fate
        state=settle(strike(start_attack(initial),attacker_value=10,
            test_decisions=_Decisions()))
        owner=actor_oath(state,'pc')
        self.assertEqual(len(owner.honour_uses),1)
        self.assertFalse(owner.honour.available)
        self.assertEqual(state.participant('pc').fate,original_fate)
        prepared=_pc_test(state,'pc','actual:after-spent-oath',Skill.MELEE)
        self.assertFalse(any(row.rule_id==HONOUR_BOUND_GLORIOUS_RULE_ID
            for row in prepared.quality_modifiers))
        self.assertEqual(replace(state),state)
        forged=copy(state)
        object.__setattr__(forged,'oaths',initial.oaths)
        with self.assertRaises((TypeError,ValueError)):replace(forged)

    def test_npc_priest_consumes_its_actual_glorious_without_a_fate_owner(self):
        description=priest_source(held=True,deity=DeityId.TAAL)
        creature=replace(npc(),talents=(*faith_talents(2,deity=DeityId.TAAL),honour()),
            faith=FaithBattleSource('gm:npc-priest',True,0),
            talent_facts=description.party[0].talent_facts,oath_context=context())
        scene=description.battlefield.faith_context
        scene=replace(scene,consciousness=(*scene.consciousness,
            FaithConsciousnessFact('gm:npc-awake','minion1',True)))
        description=replace(description,enemies=(creature.participant('minion1'),),
            battlefield=replace(description.battlefield,faith_context=scene))
        initial=prepare_pc_melee_state(description)
        state=finish_turn(settle(strike(start_attack(initial),attacker_value=10,
            test_decisions=_Decisions())))
        state=settle(strike(start_attack(state),attacker_value=10,
            test_decisions=_Decisions()))
        owner=actor_oath(state,'minion1')
        self.assertEqual(len(owner.honour_uses),1)
        self.assertFalse(owner.honour.available)
        self.assertFalse(hasattr(state.enemy('minion1').state,'fate'))
        self.assertEqual(state.participant('pc').fate,initial.participant('pc').fate)
        self.assertEqual(replace(state),state)

    def test_first_own_turn_lady_prayer_and_actual_wound_ack_preserve_faith_and_resources(self):
        description=priest_source(held=True,deity=DeityId.TAAL)
        member=description.party[0]
        description=replace(description,party=(replace(member,talents=(*member.talents,lady(free=True)),
            oath_context=OathBattleContext('gm:lady-vows',True)),))
        initial=prepare_pc_melee_state(description)
        state=start_attack(initial)
        self.assertTrue(lady_prayer_selected(state))
        prayer=PcLadyPrayerProof(execute_lady_prayer(build_pc_lady_prayer(state)))
        state=commit(state,prayer)
        self.assertTrue(actor_oath(state,'pc').lady.available)
        self.assertTrue(state.round_state.active_turn.action_slots[0].closed)
        self.assertEqual(state.faith_actors,initial.faith_actors)
        state=finish_turn(state)
        state=strike(start_attack(state),(1,))
        # The real kernel has already selected Lady's negation. Its resource
        # ACK has ordinary reaction priority over the remaining table/Fate
        # completion; preserve both actual receipts in that order.
        acknowledgement=expected_oath_negation_ack(state)
        self.assertIsInstance(acknowledgement,PcOathNegationAckProof)
        state=commit(state,acknowledgement)
        state=settle(state)
        completions=tuple(proof for proof in state.history if type(proof) is PcWoundCompletionProof)
        self.assertEqual(len(completions),1)
        completion=completions[0].completion
        self.assertIs(completion.outcome,CharacterWoundLifecycleOutcome.NEGATED)
        self.assertIsNone(completion.fate_burn)
        self.assertIsNone(completion.daily_registration)
        self.assertEqual(state.participant('pc').injury.wounds,())
        self.assertEqual(state.participant('pc').fate,initial.participant('pc').fate)
        self.assertEqual(state.faith_actors,initial.faith_actors)
        owner=actor_oath(state,'pc')
        self.assertEqual(len(owner.lady_uses),1)
        self.assertFalse(owner.lady.available)
        self.assertIsNone(expected_oath_negation_ack(state))
        self.assertEqual(replace(state),state)
        with self.assertRaises((TypeError,ValueError)):commit(state,acknowledgement)
        forged=copy(state)
        object.__setattr__(forged,'oaths',initial.oaths)
        with self.assertRaises((TypeError,ValueError)):replace(forged)
