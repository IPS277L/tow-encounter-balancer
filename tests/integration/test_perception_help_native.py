"""A paid Help action funds the actual observer and leaves Stealth separate."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_perception_native import KEEN, perception_battle
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.perception_sources import perception_source
from towr.adapters._perception_json import generated_perception_sources_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.application.generated_perception_sources import GeneratedPerceptionSource
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_perception_help_models import (
    PcPerceptionHelp, perception_test_id, selected_perception_help,
)
from towr.domain.pc_perception_models import PcPerceptionProof, pc_perception_revealed_target
from towr.domain.pc_scene_feature_models import PcVisibilityFact
from towr.domain.perception_models import PerceptionCost, PerceptionKind
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def assisted_battle():
    base = perception_battle()
    components = base.npc_allies[0].definition.generated_components
    helper = replace(components, perception=None, talents=()).participant('ally',
        side=CombatSide.PLAYERS_AND_ALLIES)
    member = replace(base.party[0], perception=perception_source('minion1', hidden=True, reveal=True))
    announcement = PcPerceptionHelp('ally', 'pc1', 'observe', 1, Skill.AWARENESS, 'gm:point-to-motion')
    return replace(base, party=(member,), npc_allies=(helper,), player_side_activation_order=('ally','pc1'),
        facts=replace(base.facts,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            perception_help=(announcement,)))


class PerceptionHelpTests(PcPreparedAssertions, TestCase):
    def test_paid_help_changes_awareness_while_stealth_and_information_stay_separate(self):
        source = assisted_battle()
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        rng = ScriptedD10((1,1,1, 8,8,8,1,1,1, 1,1,8,8))
        step = first_step(source, PcPerceptionProof, rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        paid, = (event for entry in step.source.history if type(event := pc_melee_proof_event(entry)) is PcHelpProof)
        self.assertTrue(paid.execution.slot.executed)
        self.assertTrue(proof.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(paid.request.beneficiary_test_id, proof.request.actor_test.id)
        self.assertEqual(proof.result.actor_test.effective_successes, 3)
        self.assertEqual(proof.result.opposition_test.effective_successes, 2)
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in proof.request.opposition_test.dice_modifiers))
        self.assertEqual(proof.result.information, source.party[0].perception.opportunities[0].information)
        self.assertTrue(pc_perception_revealed_target(step.state,'pc1','minion1'))
        self.assertFalse(pc_perception_revealed_target(step.state,'ally','minion1'))
        self.assertEqual(PcMeleeStep(step.source,step.proof).state, step.state)
        wrong = replace(proof.request.opportunity,target_id='ally')
        other = replace(proof.request.actor_test, id=perception_test_id(step.source,'pc1',wrong),dice_modifiers=())
        self.assertEqual(apply_skill_help(step.source,'pc1',Skill.AWARENESS,other,drained=False),other)
        drained = apply_skill_help(step.source,'pc1',Skill.AWARENESS,
            replace(proof.request.actor_test,dice_modifiers=()),drained=True)
        self.assertEqual(drained.dice_modifiers, ())

    def test_visibility_and_first_selected_opportunity_control_help(self):
        source = assisted_battle()
        blocked = replace(source,battlefield=replace(source.battlefield,
            visibility=(PcVisibilityFact('pc1','minion1',False),)))
        self.assertIsNone(selected_perception_help(tactical_snapshot(blocked, actor='ally')))
        dark = replace(source,facts=replace(source.facts,all_opponents_close=False),
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.LONG,darkness=True))
        self.assertIsNone(selected_perception_help(tactical_snapshot(dark,actor='ally')))
        state = tactical_snapshot(source, actor='ally')
        member, = state.party
        blinded = replace(member, injury=replace(member.injury,conditions=ConditionState(frozenset((Condition.BLINDED,)))))
        self.assertIsNone(selected_perception_help(replace(state,party=(blinded,))))
        member, = source.party
        declared, = member.perception.opportunities
        observation = replace(member.perception,opportunities=(replace(declared,id='first'), declared))
        unselected = replace(source,party=(replace(member,perception=observation),))
        self.assertIsNone(selected_perception_help(tactical_snapshot(unselected,actor='ally')))

    def test_help_from_a_pc_to_an_allied_npc_counts_as_the_pcs_action(self):
        source = assisted_battle()
        member, = source.party
        ally, = source.npc_allies
        components = replace(ally.definition.generated_components, talents=KEEN,
            perception=perception_source('minion1'))
        row = PcPerceptionHelp('pc1','ally','observe',1,Skill.AWARENESS,'gm:signal')
        source = replace(source,party=(replace(member,perception=None,talents=()),),
            npc_allies=(components.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=('pc1','ally'),
            battlefield=replace(source.battlefield,perception_help=(row,)))
        rng = ScriptedD10((1,)*9+(8,)*4)
        step = first_step(source,PcPerceptionProof,rng=rng)
        rng.assert_exhausted()
        self.assertEqual(step.proof.actor_id,'ally')
        self.assertEqual(step.proof.result.actor_test.trace.rolled_dice,6)
        self.assertIsNone(step.proof.glorious)
        record, = run_pc_melee_simulation(PcMeleeSimulationRequest(source,42,1)).records
        count, = record.help_action_counts
        self.assertEqual((count.actor_id,count.count),('pc1',1))

    def test_incidental_observation_cannot_receive_an_announced_help_action(self):
        source = assisted_battle()
        member, = source.party
        observations = (
            perception_source('minion1', cost=PerceptionCost.INCIDENTAL),
            perception_source('minion1', kind=PerceptionKind.LIP_READING,
                opposed=False, test_required=False),
        )
        for observation in observations:
            with self.subTest(observation=observation), self.assertRaisesRegex(ValueError,'paid observation Test'):
                replace(source,party=(replace(member,perception=observation),))

    def test_generated_helper_and_observer_survive_search_and_parallel_replay(self):
        raw = request('sword')
        pc = raw['party'][0]
        pc['skills']['stealth'] = 4
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search'].update(max_candidates=1, exploration_trials=2, finalist_trials=2,top_k=1,max_total_trials=4)
        raw['scene'].update(range='close',ambush='opposition',perception_help=[{
            'helper_id':'generated-npc:1','observer_id':'generated-npc:2','opportunity_id':'observe',
            'round_number':1,'skill':'recall','gm_confirmation_id':'gm:point-to-motion'}])
        bundle = GeneratedPerceptionSource(KEEN,perception_source(pc['actor_id']))
        raw['search_space'].update(initiative=[3],awareness=[5],reason=[3],recall=[5],
            allowed_perception_sources=generated_perception_sources_document((bundle,)))
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(64):
            rng = Random(_seed(seed,'proposals',0))
            rng.randint(2,2)
            helper, observer = (command.request.sample_npc(rng) for _ in range(2))
            if helper.perception is None and observer.perception is not None:
                raw['search']['master_seed'] = str(seed)
                break
        else:
            self.fail('expected a proposal with Perception on the second opponent')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        without_bundle = command.request.scenario((helper,helper),'no-visual-opportunity')
        self.assertIsNone(selected_perception_help(tactical_snapshot(without_bundle, actor='generated-npc:1')))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario
        self.assertEqual(source.battlefield.perception_help,command.request.battlefield.perception_help)
        step = first_step(source,PcPerceptionProof,rng=ScriptedD10((1,)*18))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'generated-npc:2')
        self.assertTrue(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in proof.request.actor_test.dice_modifiers))
        self.assertIsNone(proof.glorious)
        self.assert_same(source)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(all(any(row.actor_id == 'generated-npc:1' and row.count == 1
            for row in trial.npc_help_action_counts) for trial in sequential.records))

        row, = raw['scene']['perception_help']
        for change in ({'helper_id':pc['actor_id']},{'observer_id':'generated-npc:3'},
                {'opportunity_id':'absent'},{'round_number':2}):
            raw['scene']['perception_help'] = [dict(row,**change)]
            with self.subTest(change=change), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['perception_help'] = [row,row]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
