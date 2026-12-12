"""One group Test, separate running causes, and actual talent effects."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import free_talent
from tests.unit.test_talent_actor_source import npc
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.distraction_models import DistractAudienceMember, DistractOpportunity, GroupDistractOpportunity
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_distraction_models import PcDistractProof, PcDistractRecovery, active_distract_source
from towr.domain.pc_distraction_talent_models import snake_charmer_permission, taunter_attack_test
from towr.domain.pc_group_distraction_models import PcGroupDistractProof
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill, TestProfile, TestQuality, TestRequest


def battle(*, targets=(1,3), extra=(), initial_range=Range.CLOSE):
    source = automatic_source(pc_count=2,enemy_count=2,rounds=1)
    speaker, ally = source.party
    speaker = replace(speaker,pc=replace(speaker.pc,fellowship=4,leadership=5),
        talents=(free_talent(TalentId.SNAKE_CHARMER),free_talent(TalentId.TAUNTER)))
    ally = replace(ally,pc=replace(ally.pc,fellowship=4,charm=5))
    listener = replace(npc(),reason=2,willpower=1)
    listeners = tuple(listener.participant(identifier) for identifier in source.enemy_activation_order)
    group = GroupDistractOpportunity('shout','pc1',Skill.LEADERSHIP,1,'gm:shout',tuple(
        DistractAudienceMember(identifier,threshold) for identifier,threshold in zip(source.enemy_activation_order,targets)),
        difficulty=-1)
    battlefield = PcBattlefieldSpec(initial_range,Range.LONG,distract_opportunities=(group,*extra),
        beasts_and_monsters=('minion1',))
    return replace(source,party=(speaker,ally),enemies=listeners,battlefield=battlefield,
        facts=replace(source.facts,can_leave_zone=True,all_opponents_close=initial_range is Range.CLOSE))


class GroupDistractTests(TestCase):
    def test_one_roll_uses_gm_difficulty_and_individual_thresholds(self):
        source = parse_pc_melee_simulation_request(json.dumps(native(battle()))).request.scenario
        rng = ScriptedD10((2,2,8))
        step = first_step(source,PcGroupDistractProof,rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.execution.slot.executed)
        self.assertEqual(len(proof.tests),1)
        self.assertEqual(proof.execution.test_result.effective_successes,2)
        self.assertEqual(proof.execution.test_result.trace.regular_dice_delta,-1)
        self.assertEqual(tuple(effect.target_id for effect in proof.effects),('minion1',))
        self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.DISTRACTED))
        self.assertIsNone(active_distract_source(step.state,'minion2'))
        self.assertEqual(PcMeleeStep(step.source,proof).state,step.state)
        with self.assertRaisesRegex(ValueError,'actual outcomes'):
            PcMeleeStep(step.source,replace(proof,effects=()))
        with self.assertRaises(ValueError):
            PcMeleeStep(step.state,proof)

    def test_each_listener_uses_the_same_speakers_actual_talents_and_can_be_replaced(self):
        source = battle(targets=(1,1),extra=(DistractOpportunity('call','pc2','minion1',Skill.CHARM,1),))
        step = first_step(source,PcGroupDistractProof)
        for target in source.enemy_activation_order:
            permission = snake_charmer_permission(step.state,target,'pc1')
            self.assertIs(permission.opportunity.skill,Skill.LEADERSHIP)
            test = TestRequest('attack',TestProfile(2,4))
            self.assertIs(taunter_attack_test(step.state,target,'pc2',test).quality_modifiers[-1].quality,TestQuality.GRIM)
            self.assertEqual(taunter_attack_test(step.state,target,'pc1',test),test)
        later = first_step(source,PcDistractProof,before=step.state)
        self.assertEqual(active_distract_source(later.state,'minion1').actor_id,'pc2')
        self.assertEqual(active_distract_source(later.state,'minion2').actor_id,'pc1')

    def test_zero_successes_still_pay_one_action_without_assigning_focus(self):
        source = battle()
        rng = ScriptedD10((10,10,10))
        step = first_step(source,PcGroupDistractProof,rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.execution.slot.executed)
        self.assertEqual(proof.execution.test_result.effective_successes,0)
        self.assertEqual(proof.effects,())
        self.assertTrue(all(active_distract_source(step.state,target) is None for target in source.enemy_activation_order))

    def test_deafened_listener_is_skipped_and_other_can_recover(self):
        source = battle(targets=(1,3),initial_range=Range.MEDIUM,
            extra=(DistractOpportunity('delay','pc2','minion2',Skill.CHARM,1),))
        first, second = source.enemies
        listener = replace(first.definition.generated_components,willpower=3)
        source = replace(source,enemies=(listener.participant('minion1'),second))
        # A local capacity check supplies a genuine deafness condition without
        # claiming that this replaced body forms a fresh generated scenario.
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_group_distraction_models import heard_distract_audience
        state = tactical_snapshot(source)
        first, second = state.enemies
        first = replace(first,state=replace(first.state,injury=replace(first.state.injury,
            conditions=first.state.injury.conditions.with_condition(Condition.DEAFENED))))
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        view = MorrPhysicalView(state,{'enemies':(first,second)})
        group = source.battlefield.distract_opportunities[0]
        self.assertEqual(tuple(member.target_id for member in heard_distract_audience(view,group,
            source.enemy_activation_order)),('minion2',))
        step = first_step(source,PcGroupDistractProof,rng=ScriptedD10((2,2,8)))
        self.assertIsNotNone(active_distract_source(step.state,'minion1'))
        # The second PC spends its turn on the other listener.
        from tests.integration.test_casting_window_native import PrefixDice
        after = first_step(source,PcDistractRecovery,before=step.state,rng=PrefixDice((2,)*30))
        self.assertIsNone(active_distract_source(after.state,'minion1'))

    def test_dynamic_search_keeps_a_generated_speakers_group_and_replay(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = request('sword')
        helper = json.loads(json.dumps(raw['party'][0]))
        helper['actor_id'] = 'ally'
        raw['party'].append(helper)
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['npc_count'] = {'minimum':1,'maximum':1}
        group = {'id':'shout','actor_id':'generated-npc:1','skill':'charm','round_number':1,
            'gm_confirmation_id':'gm:shout','difficulty':-1,
            'audience':[{'target_id':'pc','minimum_successes':1},{'target_id':'ally','minimum_successes':2}]}
        raw['scene'].update(range='close',ambush='opposition',distract_opportunities=[group])
        raw['search_space'].update(fellowship=[5],charm=[5])
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = result['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        self.assertEqual(replay.request.scenario.battlefield.distract_opportunities,
            command.request.battlefield.distract_opportunities)
        proof = pc_melee_proof_event(first_step(replay.request.scenario,PcGroupDistractProof).proof)
        self.assertIsNone(proof.glorious)
        self.assertIsNone(proof.decline)
        self.assertEqual(run_pc_melee_simulation(replay.request),
            run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        group['skill'] = 'athletics'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_group_distraction_uses_the_actual_morr_body_and_faith_journal(self):
        from tests.integration.test_pc_morr_combat import finish_turn, paid_patient, patient_scene
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.faith_morr_distraction_models import MorrDistraction
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof

        source = patient_scene(enemy_count=1)
        priest, patient = source.party
        enemy = replace(npc(),fellowship=5,charm=5).participant('minion1')
        group = GroupDistractOpportunity('at-the-ward','minion1',Skill.CHARM,1,'gm:shout',(
            DistractAudienceMember(priest.actor_id,1),DistractAudienceMember(patient.actor_id,2)))
        source = replace(source,enemies=(enemy,),
            battlefield=replace(source.battlefield,distract_opportunities=(group,)))
        step = first_step(source,PcGroupDistractProof,before=finish_turn(paid_patient(source)),
            rng=PrefixDice((2,)*60))
        self.assertIs(type(step.proof),PcFaithCombatProof)
        ledger = next(row for row in step.state.morr_protections if row.target_id == patient.actor_id)
        self.assertIs(type(ledger.entries[-1]),MorrDistraction)
        self.assertEqual(ledger.state,step.state.participant(patient.actor_id).injury)
        self.assertTrue(ledger.state.conditions.has(Condition.DISTRACTED))
