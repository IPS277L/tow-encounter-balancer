"""One paid Help Test affects the exact native Distract initiator."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_group_distract_native import battle
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.distraction_models import DistractOpportunity, TAUNTER_RULE_ID
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_distract_help_models import PcDistractHelp, distract_test_id
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_distraction_models import PcDistractProof, active_distract_source
from towr.domain.pc_distraction_talent_models import snake_charmer_permission, taunter_attack_test
from towr.domain.pc_group_distraction_models import PcGroupDistractProof
from towr.domain.pc_melee_result_models import PcHelpProof, pc_melee_proof_event
from towr.domain.test_models import Skill, TestProfile, TestQuality, TestRequest


class DistractHelpTests(TestCase):
    def test_paid_help_changes_only_initiators_opposed_test(self):
        base = battle()
        offer = DistractOpportunity('distract','pc1','minion1',Skill.ATHLETICS,1)
        declaration = PcDistractHelp('pc2',offer.id,Skill.CHARM,'gm:draw-attention')
        target = replace(base.enemies[0].definition.generated_components,willpower=5).participant('minion1')
        source = replace(base,enemies=(target,base.enemies[1]),pc_activation_order=('pc2','pc1'),
            battlefield=replace(base.battlefield,distract_opportunities=(offer,),distract_help=(declaration,)))
        rng = ScriptedD10((1,1,1,1, 10,10,10,1,1,1, 1,1))
        step = first_step(source,PcDistractProof,rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        help, = (event for entry in step.source.history if type(event:=pc_melee_proof_event(entry)) is PcHelpProof)
        comparison = proof.execution.source_request.test
        self.assertTrue(help.execution.slot.executed)
        self.assertTrue(proof.execution.slot.executed)
        self.assertEqual(help.request.beneficiary_test_id,comparison.initiator.id)
        self.assertEqual(help.execution.bonus.bonus_dice,4)
        self.assertEqual(proof.execution.test_result.initiator.trace.initial_values,(10,10,10,1,1,1))
        self.assertEqual(proof.execution.test_result.initiator.effective_successes,3)
        self.assertEqual(proof.execution.test_result.opponent.effective_successes,2)
        self.assertFalse(any(mod.rule_id==HELP_BONUS_RULE_ID for mod in comparison.opponent.dice_modifiers))
        self.assertEqual(active_distract_source(step.state,'minion1'),proof)
        self.assertIs(snake_charmer_permission(step.state,'minion1','pc1').opportunity.skill,Skill.ATHLETICS)
        other = distract_test_id(step.source,replace(offer,target_id='minion2'))
        unassisted = replace(comparison.initiator,id=other,dice_modifiers=())
        self.assertEqual(apply_skill_help(step.source,'pc1',offer.skill,unassisted,drained=False),unassisted)

    def test_group_help_crosses_the_second_threshold_and_retains_talent_owner(self):
        base = battle()
        declaration = PcDistractHelp('pc2','shout',Skill.CHARM,'gm:amplify')
        source = replace(base,pc_activation_order=('pc2','pc1'),
            battlefield=replace(base.battlefield,distract_help=(declaration,)))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        self.assertEqual(source.battlefield.distract_help,(declaration,))
        rng = ScriptedD10((1,1,10,10, 2,2,8,2,8))
        step = first_step(source,PcGroupDistractProof,rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        help, = (event for entry in step.source.history if type(event:=pc_melee_proof_event(entry)) is PcHelpProof)
        test = proof.execution.source_request.test
        self.assertEqual(help.request.beneficiary_test_id,test.id)
        self.assertEqual(proof.execution.test_result.effective_successes,3)
        self.assertEqual(proof.execution.test_result.trace.regular_dice_delta,1)
        self.assertEqual(tuple(effect.target_id for effect in proof.effects),('minion1','minion2'))
        attack = TestRequest('attack',TestProfile(2,4))
        for target in source.enemy_activation_order:
            permission = snake_charmer_permission(step.state,target,'pc1')
            self.assertIs(permission.opportunity.skill,Skill.LEADERSHIP)
            self.assertEqual(taunter_attack_test(step.state,target,'pc1',attack),attack)
            quality, = taunter_attack_test(step.state,target,'pc2',attack).quality_modifiers
            self.assertEqual((quality.rule_id,quality.quality),(TAUNTER_RULE_ID,TestQuality.GRIM))
        drained = apply_skill_help(step.source,'pc1',Skill.LEADERSHIP,
            replace(test,dice_modifiers=(test.dice_modifiers[-1],)),drained=True)
        self.assertEqual(tuple(mod.amount for mod in drained.dice_modifiers),(-1,))

    def test_unselected_opportunity_does_not_spend_the_helpers_action(self):
        base = battle()
        group, = base.battlefield.distract_opportunities
        other = replace(group,id='other-shout')
        source = replace(base,pc_activation_order=('pc2','pc1'),battlefield=replace(base.battlefield,
            distract_opportunities=(group,other),distract_help=(PcDistractHelp('pc2',other.id,Skill.CHARM,'gm:other'),)))
        step = first_step(source,PcGroupDistractProof)
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.offer,group)
        self.assertFalse(any(mod.rule_id==HELP_BONUS_RULE_ID for mod in proof.execution.source_request.test.dice_modifiers))
        self.assertFalse(any(type(event) is PcHelpProof and event.request.beneficiary_skill is group.skill
            for entry in step.source.history if (event:=pc_melee_proof_event(entry)) is not None))

    def test_generated_helper_and_speaker_survive_dynamic_replay_and_process(self):
        from towr.adapters.dynamic_encounter_json import (DynamicEncounterInputError,
            encode_dynamic_encounter_result,execute_dynamic_encounter,parse_dynamic_encounter_request)
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = request('sword')
        ally = json.loads(json.dumps(raw['party'][0]))
        ally['actor_id'] = 'ally'
        raw['party'].append(ally)
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['scene'].update(range='close',ambush='opposition',distract_opportunities=[{'id':'shout',
            'actor_id':'generated-npc:2','skill':'charm','round_number':1,'gm_confirmation_id':'gm:shout',
            'difficulty':-1,'audience':[{'target_id':'pc','minimum_successes':1},
                {'target_id':'ally','minimum_successes':2}]}],distract_help=[{'helper_id':'generated-npc:1',
                'opportunity_id':'shout','skill':'recall','gm_confirmation_id':'gm:prompt'}])
        raw['search_space'].update(fellowship=[5],charm=[5])
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        self.assertEqual(replay.request.scenario.battlefield.distract_help,command.request.battlefield.distract_help)
        proof = pc_melee_proof_event(first_step(replay.request.scenario,PcGroupDistractProof).proof)
        self.assertIsNone(proof.decline)
        self.assertTrue(any(mod.rule_id==HELP_BONUS_RULE_ID for mod in proof.execution.source_request.test.dice_modifiers))
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(all(any(row.actor_id=='generated-npc:1' and row.count==1
            for row in trial.npc_help_action_counts) for trial in sequential.records))
        row = raw['scene']['distract_help'][0]
        for changes in ({'opportunity_id':'missing'},{'helper_id':'pc'},{'helper_id':'generated-npc:2'}):
            with self.subTest(changes=changes), self.assertRaises(DynamicEncounterInputError):
                raw['scene']['distract_help'] = [dict(row,**changes)]
                parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['distract_help'] = [row,row]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
