"""Ordinary Help funds the post-Recover Leadership Test once."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_hold_the_line_native import hold_battle
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.talent_sources import free_talent
from tests.unit.test_ingestion_models import exposure
from towr.adapters._ingestion_json import toxin_exposures_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_hold_line_help_models import PcHoldLineHelp, hold_line_test_id, selected_hold_line_help
from towr.domain.pc_hold_line_models import PcHoldLineProof
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def staggered_before_helper(helper, actors):
    return tuple(exposure(identifier=f'stagger:{actor}',target=actor,anchor_actor_id=helper,
        failure_conditions=(Condition.STAGGERED,)) for actor in actors)


def assisted_command(*, staggered_helper=True):
    base = hold_battle()
    commander, helper, recipient = base.party
    helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5),
        talents=(free_talent(TalentId.ALLIES_IN_ARMS),))
    announcement = PcHoldLineHelp('pc2','pc1',1,Skill.RECALL,'gm:repeat-command')
    staggered = ('pc1','pc2','pc3') if staggered_helper else ('pc1','pc3')
    scene = PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
        hold_line_help=(announcement,), toxin_exposures=staggered_before_helper('pc2',staggered))
    return replace(base,party=(commander,helper,recipient),max_rounds=1,battlefield=scene,
        facts=replace(base.facts,can_leave_zone=True),player_side_activation_order=('pc2','pc1','pc3'))


class HoldLineHelpTests(PcPreparedAssertions, TestCase):
    def test_paid_help_then_standard_recover_then_one_real_command(self):
        source = assisted_command()
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        prefix = (10,)*sum(source.participant(actor).pc.toughness for actor in ('pc1','pc2','pc3'))
        rng = ScriptedD10(prefix+(1,)*3+(10,)*5+(1,)*3)
        step = first_step(source,PcHoldLineProof,rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        helped, = (event for entry in step.source.history if type(event := pc_melee_proof_event(entry)) is PcHelpProof)
        self.assertTrue(helped.execution.slot.executed)
        self.assertEqual(helped.allies_in_arms.target_id,'pc1')
        self.assertFalse(proof.intent.source.participant('pc1').injury.conditions.has(Condition.STAGGERED))
        recovered, = proof.request.standard_recover.resolution.condition_changes
        self.assertEqual(recovered.entity_id,'pc2')
        self.assertEqual(proof.result.affected_actor_ids,('pc3',))
        self.assertEqual(proof.request.leadership_test.id,helped.request.beneficiary_test_id)
        self.assertEqual(proof.result.leadership.trace.rolled_dice,8)
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
        other = replace(proof.request.leadership_test,id=hold_line_test_id(step.source,'pc1',2),dice_modifiers=())
        self.assertEqual(apply_skill_help(step.source,'pc1',Skill.LEADERSHIP,other,drained=False),other)
        drained = apply_skill_help(step.source,'pc1',Skill.LEADERSHIP,
            replace(proof.request.leadership_test,dice_modifiers=()),drained=True)
        self.assertEqual(drained.dice_modifiers,())

    def test_a_completed_help_has_no_test_when_base_recover_clears_the_last_target(self):
        source = assisted_command(staggered_helper=False)
        prefix = (10,)*sum(source.participant(actor).pc.toughness for actor in ('pc1','pc3'))
        rng = ScriptedD10(prefix+(1,)*3)
        step = first_step(source,PcHoldLineProof,rng=rng)
        rng.assert_exhausted()
        self.assertIsNone(step.proof.result)
        self.assertFalse(step.state.participant('pc3').injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(any(type(pc_melee_proof_event(entry)) is PcHelpProof for entry in step.source.history))

    def test_help_requires_a_fixed_commander_and_an_available_recipient(self):
        source = assisted_command()
        commander, helper, recipient = source.party
        with self.assertRaisesRegex(ValueError,'fixed commander'):
            replace(source,party=(replace(commander,talents=()),helper,recipient))
        clean = replace(source,battlefield=replace(source.battlefield,toxin_exposures=()))
        self.assertIsNone(selected_hold_line_help(tactical_snapshot(clean,actor='pc2')))

    def test_generated_helper_and_commander_keep_json_and_process_parity(self):
        raw = request('sword')
        raw['npc_count'] = {'minimum':3,'maximum':3}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        raw['scene'].update(range='close',ambush='opposition',hold_line_help=[dict(helper_id='generated-npc:1',
            commander_id='generated-npc:2',round_number=1,skill='recall',gm_confirmation_id='gm:relay')],
            toxin_exposures=toxin_exposures_document(staggered_before_helper(
                'generated-npc:1',('generated-npc:2','generated-npc:3'))))
        raw['search_space'].update(allowed_talents=['hold_the_line'], fellowship=[5],leadership=[5],
            reason=[3],recall=[5],toughness=[3],weapon_skill=[1],melee=[2],strength=[1])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(64):
            rng = Random(_seed(seed,'proposals',0))
            rng.randint(3,3)
            helper, commander, _ = (command.request.sample_npc(rng) for _ in range(3))
            if (not any(row.id is TalentId.HOLD_THE_LINE for row in helper.talents)
                    and any(row.id is TalentId.HOLD_THE_LINE for row in commander.talents)):
                raw['search']['master_seed'] = str(seed)
                break
        else:
            self.fail('expected a proposal with a commander in the second slot')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario
        self.assertEqual(source.battlefield.hold_line_help,command.request.battlefield.hold_line_help)
        step = first_step(source,PcHoldLineProof,rng=ScriptedD10((10,)*6+(1,)*11))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'generated-npc:2')
        self.assertTrue(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in proof.request.leadership_test.dice_modifiers))
        self.assertEqual(proof.result.affected_actor_ids,('generated-npc:3',))
        self.assertIsNone(proof.glorious)
        self.assert_same(source)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        row, = raw['scene']['hold_line_help']
        for changes in ({'helper_id':'pc'},{'commander_id':'generated-npc:4'},{'round_number':2},
                {'helper_id':'generated-npc:2'}):
            raw['scene']['hold_line_help'] = [dict(row,**changes)]
            with self.subTest(changes=changes), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['hold_line_help'] = [row,row]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
