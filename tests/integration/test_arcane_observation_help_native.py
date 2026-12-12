"""Ordinary Help funds paid Awareness about an actual spirit or spell."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_ongoing_dispelling_native import scene as ward_scene
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.unit.test_talent_actor_source import npc
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.application.dynamic_encounter import _seed
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_arcane_observation_help_models import (
    PcArcaneObservationHelp, arcane_observation_test_id, selected_arcane_observation_help,
)
from towr.domain.pc_arcane_observation_models import (
    ArcaneObservationKind as Kind, PcArcaneObservation, PcSpite, arcane_observation_skill,
)
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_help_models import apply_skill_help
from towr.domain.pc_investigation_models import PcInvestigationProof
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import Skill
from towr.domain.touched_by_winds_models import generated_touched_talent
from towr.domain.turn_models import CombatSide
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def assisted_ward():
    source = ward_scene(pc_count=2,include_dispeller=False)
    observer, helper = source.party
    observer = replace(observer,talents=(*observer.talents,generated_touched_talent('illusion')),
        pc=replace(observer.pc,initiative=4,awareness=5))
    helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
    notice = PcArcaneObservation('notice-ward',observer.actor_id,1,Kind.SPELL,'minion1','gm:ward')
    help_row = PcArcaneObservationHelp(helper.actor_id,notice.id,Skill.RECALL,'gm:identify-the-sign')
    return replace(source,party=(observer,helper),facts=replace(source.facts,can_leave_zone=True),
        player_side_activation_order=(helper.actor_id,observer.actor_id),
        battlefield=PcBattlefieldSpec(Range.CLOSE,Range.LONG,arcane_observations=(notice,),
            arcane_observation_help=(help_row,)))


def hidden_spite_request():
    raw = request('sword')
    raw['npc_count'] = {'minimum':2,'maximum':2}
    raw['max_rounds'] = 1
    raw['targets']['started_rounds']['numerator'] = 1
    raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
    raw['scene'].update(range='close',ambush='opposition',
        spites=[{'id':'trail-spirit','zone':0,'illusory_concealment':True}],
        arcane_observations=[{'id':'notice','actor_id':'generated-npc:2','round_number':1,
            'kind':'spite','target_id':'trail-spirit','gm_confirmation_id':'gm:illusion'}],
        arcane_observation_help=[{'helper_id':'generated-npc:1','opportunity_id':'notice',
            'skill':'recall','gm_confirmation_id':'gm:follow-the-tracks'}])
    raw['search_space'].update(allowed_origins=['wood_elf'],allowed_talents=['spiteseer'],
        initiative=[3],awareness=[5],reason=[3],recall=[5])
    return raw


class ArcaneObservationHelpTests(PcPreparedAssertions, TestCase):
    def test_paid_help_changes_detection_of_a_real_ward_and_binds_the_exact_test(self):
        source = assisted_ward()
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        observer, helper = source.party
        rng = ScriptedD10((1,1,1, 8,8,8,8,1,1,1))
        step = first_step(source,PcInvestigationProof,rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        paid, = (event for entry in step.source.history if type(event := pc_melee_proof_event(entry)) is PcHelpProof)
        self.assertTrue(paid.execution.slot.executed)
        self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(paid.request.beneficiary_test_id,proof.test.id)
        self.assertEqual(proof.result.effective_successes,3)
        self.assertTrue(proof.discovered)
        self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
        for change in (dict(target_id=helper.actor_id), dict(round_number=2), dict(kind=Kind.SPITE)):
            other = replace(proof.opportunity,**change)
            test = replace(proof.test,id=arcane_observation_test_id(step.source,other),dice_modifiers=())
            self.assertEqual(apply_skill_help(step.source,observer.actor_id,Skill.AWARENESS,test,drained=False),test)
        drained = apply_skill_help(step.source,observer.actor_id,Skill.AWARENESS,
            replace(proof.test,dice_modifiers=()),drained=True)
        self.assertEqual(drained.dice_modifiers,())
        with self.assertRaises(ValueError):
            PcMeleeStep(step.source,replace(proof,test=replace(proof.test,dice_modifiers=())))
        no_ward = replace(source,ongoing_spells=())
        self.assertIsNone(selected_arcane_observation_help(tactical_snapshot(no_ward,actor=helper.actor_id)))

    def test_incidental_touch_and_off_turn_casting_are_outside_paid_help(self):
        source = assisted_ward()
        field = source.battlefield
        observation, = field.arcane_observations
        for change in (dict(observe_casting=True),dict(kind=Kind.ITEM),
                dict(kind=Kind.SPITE,target_id='open-spirit')):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError,'paid Awareness'):
                replace(field,spites=(PcSpite('open-spirit',0),),
                    arcane_observations=(replace(observation,**change),))

    def test_paid_help_also_funds_an_allied_npc_observing_a_spell(self):
        source = assisted_ward()
        observer, helper = source.party
        ally = replace(npc(), initiative=3, awareness=5, talents=(generated_touched_talent('illusion'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN)).participant(
                'ally',side=CombatSide.PLAYERS_AND_ALLIES)
        observation, = source.battlefield.arcane_observations
        defeated = NpcDefeatDisposition.KNOCKED_OUT
        source = replace(source,party=(observer,helper),npc_allies=(ally,),
            player_side_activation_order=(helper.actor_id,'ally',observer.actor_id),
            enemy_target_priority=(*source.enemy_target_priority,'ally'),
            npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',defeated,True),
                MinionDefeatDecision('minion1','ally',defeated,True)),
            battlefield=replace(source.battlefield,
                arcane_observations=(replace(observation,actor_id='ally'),)))
        rng = ScriptedD10((1,1,1, 8,8,8,1,1,1))
        step = first_step(source,PcInvestigationProof,rng=rng)
        rng.assert_exhausted()
        self.assertEqual(step.proof.actor_id,'ally')
        self.assertEqual(step.proof.result.effective_successes,3)
        self.assertIsNone(step.proof.glorious)

    def test_dynamic_search_generates_the_helper_profile_and_replays_hidden_spirit(self):
        raw = hidden_spite_request()
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(64):
            rng = Random(_seed(seed,'proposals',0))
            rng.randint(2,2)
            helper, observer = (command.request.sample_npc(rng) for _ in range(2))
            if any(row.id is TalentId.SPITESEER for row in observer.talents):
                raw['search']['master_seed'] = str(seed)
                break
        else:
            self.fail('expected a proposal with Spiteseer in the second slot')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        source = replay.request.scenario
        self.assertEqual(source.battlefield.arcane_observation_help,command.request.battlefield.arcane_observation_help)
        rolls = ScriptedD10((1,1,1, 8,8,8,1,1,1))
        step = first_step(source,PcInvestigationProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,'generated-npc:2')
        self.assertTrue(proof.discovered)
        self.assertIsNone(proof.glorious)
        self.assertEqual(proof.result.trace.rolled_dice,6)
        self.assertIn(HELP_BONUS_RULE_ID,proof.result.trace.applied_rule_ids)
        self.assertIs(arcane_observation_skill(step.source,proof.opportunity),Skill.AWARENESS)
        self.assert_same(source)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(all(any(row.actor_id == 'generated-npc:1' and row.count == 1
            for row in trial.npc_help_action_counts) for trial in sequential.records))

        # An admissible opportunity can become unavailable from the actual position.
        raw['scene']['spites'][0]['zone'] = -3
        far = parse_dynamic_encounter_request(json.dumps(raw)).request.scenario((helper,observer),'far')
        self.assertIsNone(selected_arcane_observation_help(tactical_snapshot(far,actor='generated-npc:1')))

    def test_bad_announcements_fail_before_search(self):
        for changes in ({'helper_id':'pc'},{'helper_id':'generated-npc:2'},
                {'helper_id':'generated-npc:3'},{'opportunity_id':'missing'}):
            raw = hidden_spite_request()
            raw['scene']['arcane_observation_help'][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(raw))
        raw = hidden_spite_request()
        row, = raw['scene']['arcane_observation_help']
        raw['scene']['arcane_observation_help'].append(row)
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
