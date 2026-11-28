"""Executable Dispeller retains actual ratings and creation-free provenance."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import free_talent,paid_talent
from tests.unit.test_talent_actor_source import npc
from tests.integration.test_c26_npc_magic_native import mage
from towr.domain.magic_willpower_models import MagicWillpowerPurpose
from towr.domain.pc_magic_actor_models import actor_magic_state,actor_wizard
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_ongoing_spell_models import _willpower_request
from towr.domain.talent_actor_models import (
    PC_EXECUTABLE_TALENTS,NPC_EXECUTABLE_TALENTS,GENERATED_TALENT_POOL,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts


class DispellerAdmissionTests(TestCase):
    def test_public_execution_sets_and_generated_pool_include_dispeller(self):
        self.assertIn(TalentId.DISPELLER,PC_EXECUTABLE_TALENTS)
        self.assertIn(TalentId.DISPELLER,NPC_EXECUTABLE_TALENTS)
        self.assertIn(TalentId.DISPELLER,GENERATED_TALENT_POOL)

    def test_free_non_wizard_pc_has_real_reason_willpower_and_zero_safe_capacity(self):
        source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
        member=source.party[0]
        member=replace(member,pc=replace(member.pc,reason=3,willpower=5),
            talents=(free_talent(TalentId.DISPELLER),))
        source=replace(source,party=(member,))
        state=initial_pc_melee_state(source)
        request=_willpower_request(state,'pc1','actual:willpower',MagicWillpowerPurpose.DISPELLING)
        self.assertEqual(request.test.profile,member.pc.willpower_profile)
        self.assertEqual(request.wizard_level,0)
        self.assertIsNone(actor_wizard(state,'pc1'))
        self.assertEqual(request.state,actor_magic_state(state,'pc1'))
        self.assertEqual(member.talents,(free_talent(TalentId.DISPELLER),))
        self.assertIsNone(member.wizard)

    def test_free_non_wizard_generated_npc_has_own_magic_bank_without_fate(self):
        creature=replace(npc(),reason=3,willpower=5,talents=(free_talent(TalentId.DISPELLER),))
        source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
        source=replace(source,enemies=(creature.participant('minion1'),))
        state=initial_pc_melee_state(source)
        request=_willpower_request(state,'minion1','actual:willpower',MagicWillpowerPurpose.COUNTERCASTING)
        self.assertEqual(request.test.profile,creature.willpower_profile)
        self.assertEqual(request.wizard_level,0)
        self.assertIsNone(actor_wizard(state,'minion1'))
        self.assertEqual(request.state,actor_magic_state(state,'minion1'))
        self.assertFalse(hasattr(state.enemy('minion1').state,'fate'))

    def test_free_requirement_waiver_does_not_invent_reason_or_willpower(self):
        member=automatic_source(pc_count=1,enemy_count=1,rounds=1).party[0]
        creature=npc()
        for reason,willpower in ((None,None),(3,None),(None,5)):
            with self.subTest(role='pc',reason=reason,willpower=willpower),self.assertRaises((TypeError,ValueError)):
                replace(member,pc=replace(member.pc,reason=reason,willpower=willpower),
                    talents=(free_talent(TalentId.DISPELLER),))
            with self.subTest(role='npc',reason=reason,willpower=willpower),self.assertRaises((TypeError,ValueError)):
                replace(creature,reason=reason,willpower=willpower,talents=(free_talent(TalentId.DISPELLER),))
        with self.assertRaises((TypeError,ValueError)):
            replace(member,talents=(free_talent(TalentId.DISPELLER),),talent_facts=TalentOwnerFacts(reason=3))

    def test_paid_dispeller_still_requires_real_wizard_acquisition_and_source(self):
        member=automatic_source(pc_count=1,enemy_count=1,rounds=1).party[0]
        with self.assertRaisesRegex(ValueError,'Requirements'):
            replace(member,pc=replace(member.pc,reason=3,willpower=5),talents=(paid_talent(TalentId.DISPELLER),))
        with self.assertRaisesRegex(ValueError,'Requirements'):
            replace(npc(),reason=3,willpower=5,talents=(paid_talent(TalentId.DISPELLER),))
        member=magic_scenario(reason=3,willpower=5,spells=()).party[0]
        admitted=replace(member,talents=(*member.talents,paid_talent(TalentId.DISPELLER)))
        self.assertEqual(admitted.wizard,member.wizard)
        creature=mage()
        admitted=replace(creature,talents=(*creature.talents,paid_talent(TalentId.DISPELLER)))
        self.assertEqual(admitted.wizard,creature.wizard)
