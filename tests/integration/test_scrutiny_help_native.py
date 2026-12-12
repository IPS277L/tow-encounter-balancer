"""A paid Help action benefits the selected Scrutinise Test."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_scrutiny_native import first_scrutiny, scrutiny_battle, scrutiny_source
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import free_talent
from tests.unit.test_allies_in_arms_npc_execution import npc_source
from towr.adapters._scrutiny_json import generated_scrutiny_sources_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.application.generated_scrutiny_sources import GeneratedScrutinySource
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_scrutiny_models import PcScrutinyProof
from towr.domain.pc_scrutiny_help_models import PcScrutinyHelp, scrutiny_test_id
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.scrutiny_models import ScrutinyQuestion as Q
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def allied_help(*, opportunity_id='study'):
    source = scrutiny_battle()
    components = source.npc_allies[0].definition.generated_components
    helper = replace(components,scrutiny=None,talents=()).participant('ally',
        side=CombatSide.PLAYERS_AND_ALLIES)
    declared = PcScrutinyHelp('ally','pc1',opportunity_id,1,Skill.AWARENESS,'gm:identify-details')
    return replace(source,npc_allies=(helper,),facts=replace(source.facts,can_leave_zone=True),
        player_side_activation_order=('ally','pc1'),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            scrutiny_help=(declared,)))


class ScrutinyHelpTests(PcPreparedAssertions, TestCase):
    def test_paid_help_changes_initiators_successes_and_question_budget(self):
        source = allied_help()
        parsed = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        self.assertEqual(parsed,source)
        rng = ScriptedD10((1,1,1, 8,8,8,1,1,1, 1,1,8))
        step = first_scrutiny(parsed,rng)
        rng.assert_exhausted()
        help_proof, = (event for entry in step.source.history
            if type(event := pc_melee_proof_event(entry)) is PcHelpProof)
        proof = pc_melee_proof_event(step.proof)
        test = proof.request.actor_test
        self.assertEqual(help_proof.request.beneficiary_test_id,test.id)
        self.assertEqual(help_proof.execution.bonus.bonus_dice,3)
        self.assertTrue(help_proof.execution.slot.executed)
        self.assertTrue(proof.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(proof.result.comparison.actor_test.effective_successes,3)
        self.assertEqual(proof.result.comparison.opposition_test.effective_successes,2)
        self.assertEqual(tuple(row.question for row in proof.result.revealed_answers),
            (Q.TRUTHFUL,Q.EMOTION,Q.DESIRE))
        self.assertIs(proof.result.revealed_answers[0].value,False)
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID
            for mod in proof.request.opposition_test.dice_modifiers))
        self.assertFalse(hasattr(step.state.enemy('ally').state,'fate'))
        self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)

        rebound = replace(proof.request.opportunity,target_id='ally')
        other = replace(test,id=scrutiny_test_id(step.source,'pc1',rebound),dice_modifiers=())
        self.assertEqual(apply_skill_help(step.source,'pc1',Skill.AWARENESS,other,drained=False),other)
        drained = apply_skill_help(step.source,'pc1',Skill.AWARENESS,
            replace(test,dice_modifiers=()),drained=True)
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in drained.dice_modifiers))

    def test_unselected_opportunity_does_not_spend_help(self):
        base = allied_help(opportunity_id='other')
        member, = base.party
        study, = member.scrutiny.opportunities
        scrutiny = replace(member.scrutiny,opportunities=(study,replace(study,id='other')))
        source = replace(base,party=(replace(member,scrutiny=scrutiny),))
        step = first_scrutiny(source,ScriptedD10((8,) * 20))
        self.assertFalse(any(type(pc_melee_proof_event(entry)) is PcHelpProof
            for entry in step.source.history))
        self.assertEqual(pc_melee_proof_event(step.proof).request.opportunity.id,'study')

    def test_pc_help_to_an_allied_npc_counts_as_the_pcs_action(self):
        base = scrutiny_battle()
        member, = base.party
        announcement = PcScrutinyHelp('pc1','ally','study',1,Skill.AWARENESS,'gm:spot')
        source = replace(base,party=(replace(member,scrutiny=None,talents=()),),
            facts=replace(base.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
                scrutiny_help=(announcement,)))
        simulation = run_pc_melee_simulation(PcMeleeSimulationRequest(source,42,1))
        record, = simulation.records
        help_count, = record.help_action_counts
        self.assertEqual((help_count.actor_id,help_count.count),('pc1',1))

    def test_zero_success_help_still_applies_allies_in_arms(self):
        base = npc_source()
        helper, scrutiniser = (row.definition.generated_components for row in base.enemies)
        helper = replace(helper,fellowship=4,leadership=4)
        scrutiniser = replace(scrutiniser,fellowship=4,charm=5,
            talents=(free_talent(TalentId.INTENSE_SCRUTINY),),
            scrutiny=scrutiny_source('pc',skill=Skill.CHARM,opposed=False))
        announcement = PcScrutinyHelp('minion1','minion2','study',1,Skill.LEADERSHIP,'gm:prompt')
        source = replace(base,party=(replace(base.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT),),
            enemies=(helper.participant('minion1'),scrutiniser.participant('minion2')),
            facts=replace(base.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
                scrutiny_help=(announcement,)))
        result = run_pc_melee_scenario(source,PrefixDice((1,) * 6))
        helped, = (step for step in result.steps if type(step.proof) is PcHelpProof)
        studied, = (step.proof for step in result.steps if type(step.proof) is PcScrutinyProof)
        self.assertEqual(helped.proof.execution.bonus.bonus_dice,0)
        self.assertEqual(helped.proof.allies_in_arms.target_id,'minion1')
        self.assertTrue(helped.source.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(helped.state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID
            for mod in studied.request.actor_test.dice_modifiers))

    def test_generated_helper_and_scrutiniser_in_json_replay_and_process(self):
        raw = request('sword')
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,
            max_total_trials=4)
        raw['scene'].update(range='close',ambush='opposition',scrutiny_help=[{
            'helper_id':'generated-npc:1','scrutiniser_id':'generated-npc:2',
            'opportunity_id':'study','round_number':1,'skill':'recall','gm_confirmation_id':'gm:prompt'}])
        scrutiny = GeneratedScrutinySource((free_talent(TalentId.INTENSE_SCRUTINY),),
            scrutiny_source('pc',skill=Skill.CHARM,opposed=False))
        raw['search_space'].update(fellowship=[5],charm=[5],recall=[5],
            allowed_scrutiny_sources=generated_scrutiny_sources_document((scrutiny,)))
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(64):
            generator = Random(_seed(seed,'proposals',0))
            generator.randint(2,2)
            helper, scrutiniser = (command.request.sample_npc(generator) for _ in range(2))
            if helper.scrutiny is None and scrutiniser.scrutiny is not None:
                raw['search']['master_seed'] = str(seed)
                break
        else:
            self.fail('expected a proposal with Scrutinise on the second opponent')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario
        self.assertEqual(source.battlefield.scrutiny_help,command.request.battlefield.scrutiny_help)
        step = first_scrutiny(source,ScriptedD10((1,) * 20))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'generated-npc:2')
        self.assertIs(proof.request.opportunity.skill,Skill.CHARM)
        self.assertIsNone(proof.request.opposition_test)
        self.assertTrue(any(mod.rule_id == HELP_BONUS_RULE_ID
            for mod in proof.request.actor_test.dice_modifiers))
        self.assert_same(source)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(all(any(row.actor_id == 'generated-npc:1' and row.count == 1
            for row in trial.npc_help_action_counts) for trial in sequential.records))

        row, = raw['scene']['scrutiny_help']
        for changes in ({'helper_id':'pc'},{'scrutiniser_id':'generated-npc:3'},
                {'opportunity_id':'unavailable'},{'round_number':2}):
            raw['scene']['scrutiny_help'] = [dict(row,**changes)]
            with self.subTest(changes=changes), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['scrutiny_help'] = [row,row]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
