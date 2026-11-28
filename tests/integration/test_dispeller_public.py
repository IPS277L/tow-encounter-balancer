"""Public admission executes actual Dispeller consumers without admission mocks."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_countercasting_native import counter_scene,free_dispeller
from tests.integration.test_c26_npc_magic_native import scene as npc_casting_scene
from tests.integration.test_casting_window_native import PrefixDice
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_countercasting_models import PcCountercastingProof
from towr.domain.pc_magic_actor_models import actor_magic_state,actor_wizard
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def public_source(source):
    raw=dict(schema_version='1',kind='pc_melee_simulation',request_id='public:dispeller',
        ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(source),
        simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))
    return parse_pc_melee_simulation_request(json.dumps(raw)).request.scenario


class PublicDispellerTests(TestCase):
    def test_public_paid_ongoing_dispel_uses_real_gm_source_and_action(self):
        from tests.integration.test_ongoing_dispelling_native import scene
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof,ongoing_armour_sources
        source=public_source(scene())
        result=run_pc_melee_scenario(source,PrefixDice((1,)*5+(10,)*3))
        self.assertIsNone(result.unsupported)
        commits=[step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof]
        self.assertEqual(len(commits),1)
        commit=commits[0]
        self.assertTrue(commit.proof.result.ended)
        self.assertTrue(commit.state.round_state.active_turn.action_slots[0].executed)
        self.assertFalse(ongoing_armour_sources(commit.state,'minion1'))
        self.assertEqual(commit.proof.result.source.instance,source.ongoing_spells[0].instance)

    def test_public_free_nonwizard_npc_countercasts_without_fate_or_fake_wizard(self):
        source=public_source(counter_scene(enemies=1))
        result=run_pc_melee_scenario(source,PrefixDice((1,1,1,1,10,10)))
        self.assertIsNone(result.unsupported)
        reactions=[step for step in result.steps if type(step.proof) is PcCountercastingProof]
        self.assertEqual(len(reactions),1)
        reaction=reactions[0]
        self.assertEqual(reaction.proof.actor_id,'minion1')
        self.assertIsNone(actor_wizard(reaction.source,'minion1'))
        self.assertEqual(reaction.proof.request.wizard_level,0)
        self.assertEqual(reaction.source.round_state,reaction.state.round_state)
        self.assertIsNone(reaction.proof.glorious)
        self.assertFalse(hasattr(result.state.enemy('minion1').state,'fate'))
        self.assertEqual(actor_magic_state(result.state,'minion1').miscast_dice,0)

    def test_public_free_nonwizard_pc_opposes_actual_npc_casting(self):
        source=npc_casting_scene(toughness=3)
        member=source.party[0]
        source=replace(source,party=(replace(member,wizard=None,talents=(free_dispeller(),),
            pc=replace(member.pc,reason=5,willpower=9)),))
        source=public_source(source)
        result=run_pc_melee_scenario(source,PrefixDice((10,10)+((1,)*40)))
        self.assertIsNone(result.unsupported)
        reactions=[step for step in result.steps if type(step.proof) is PcCountercastingProof]
        self.assertEqual(len(reactions),1)
        reaction=reactions[0]
        self.assertEqual(reaction.proof.actor_id,'pc1')
        self.assertIsNone(actor_wizard(reaction.source,'pc1'))
        self.assertEqual(reaction.proof.request.wizard_level,0)
        self.assertEqual(reaction.source.round_state,reaction.state.round_state)
