"""Clues, paid Insight rolls and Lore choices through the native encounter."""
import json
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import paid_talent_document
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_investigation_models import LORE_DICE_RULE_ID, POLYMATH_RULE_ID, PcInvestigationProof
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event, pc_proof_executes_action
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import TestQuality


def lore_request(*,kind='insight',exchange=False,thirst=True):
    raw = request('staff')
    actor = raw['party'][0]
    actor['characteristics']['reason'] = 4
    actor['skills']['recall'] = 4
    actor['resources']['fate'] = 0
    actor['talents'] = [paid_talent_document(TalentId.POLYMATH)]
    if thirst:
        actor['talents'].append(paid_talent_document(TalentId.THIRST_FOR_KNOWLEDGE))
    actor['talent_facts'] = {'lores':[{'id':'anatomy'},{'id':'local_history'}]}
    observation = dict(id='trace',actor_id='pc',round_number=1,kind=kind,zone=0)
    if kind!='clue':
        observation.update(skill='recall',applicable_lore_ids=['anatomy','local_history','unknown'],exchange_lore_dice=exchange)
    raw['scene'].update(range='medium',investigation_opportunities=[observation])
    raw['npc_count'] = dict(minimum=1,maximum=1)
    raw['search_space']['mount'] = [None]
    return raw


def compile_lore(raw):
    command = parse_dynamic_encounter_request(json.dumps(raw))
    opponent = command.request.sample_npc(Random(7))
    source = command.request.scenario((opponent,),'investigate')
    return parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario


def with_conditions(source,conditions):
    from tests.unit.test_ingestion_models import exposure
    fact = exposure(target='pc',anchor_actor_id='pc',failure_conditions=conditions)
    return replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))


class InvestigationTalentsTests(TestCase):
    def test_confirmed_gambling_uses_lucky_only_when_not_drained(self):
        from towr.domain.lucky_models import LUCKY_RULE_ID
        raw = lore_request(kind='gambling',thirst=False)
        raw['party'][0]['talents'] = [paid_talent_document(TalentId.LUCKY)]
        raw['scene']['investigation_opportunities'][0].update(applicable_lore_ids=[],gm_confirmation_id='gm:dice')
        source = compile_lore(raw)
        for drained in (False,True):
            trial = with_conditions(source,(Condition.DRAINED,)) if drained else source
            prefix = (10,)*(2*source.party[0].pc.toughness) if drained else ()
            rng = ScriptedD10((*prefix,10,2,2,2,*(() if drained else (2,))))
            step = first_step(trial,PcInvestigationProof,rng=rng)
            rng.assert_exhausted()
            self.assertEqual(LUCKY_RULE_ID in step.proof.result.trace.applied_rule_ids,not drained)
            self.assertEqual(step.proof.result.effective_successes,3 if drained else 4)
            self.assertEqual(step.state.participant('pc').fate.lucky_free_spend_available,not drained)
            self.assertFalse(step.proof.discovered)

    def test_generated_lucky_gambles_without_fate(self):
        from towr.domain.lucky_models import LUCKY_RULE_ID
        raw = lore_request(kind='gambling',thirst=False)
        raw['search_space'].update(allowed_talents=['lucky'],reason=[4],recall=[4])
        raw['scene']['ambush'] = 'opposition'
        raw['scene']['investigation_opportunities'][0].update(
            actor_id='generated-npc:1',zone=1,applicable_lore_ids=[],gm_confirmation_id='gm:dice')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(21)
        opponent = next(row for row in (command.request.sample_npc(rng) for _ in range(24))
            if any(t.id is TalentId.LUCKY for t in row.talents))
        source = command.request.scenario((opponent,),'npc:gambling')
        step = first_step(source,PcInvestigationProof,rng=ScriptedD10((10,2,2,2,2)))
        self.assertIn(LUCKY_RULE_ID,step.proof.result.trace.applied_rule_ids)
        self.assertIsNone(step.proof.decline)
        self.assertIsNone(step.proof.glorious)

    def test_paid_insight_uses_only_owned_lore_or_exchanges_every_lore_die(self):
        for exchange in (False,True):
            with self.subTest(exchange=exchange):
                source = compile_lore(lore_request(exchange=exchange))
                rng = ScriptedD10((2,)*(4 if exchange else 6))
                step = first_step(source,PcInvestigationProof,rng=rng)
                rng.assert_exhausted()
                proof = pc_melee_proof_event(step.proof)
                self.assertTrue(proof.discovered)
                self.assertTrue(pc_proof_executes_action(proof))
                self.assertEqual(step.state.round_state.active_turn.action_slots[0].closed,True)
                self.assertEqual(bool(proof.test.quality_modifiers),exchange)
                self.assertEqual(tuple(row.rule_id for row in proof.test.dice_modifiers),() if exchange else (
                    LORE_DICE_RULE_ID+':anatomy',LORE_DICE_RULE_ID+':local_history'))
                with self.assertRaises(ValueError):
                    PcMeleeStep(step.state,step.proof)

    def test_drained_can_trade_dice_only_for_insight_with_thirst(self):
        for kind,thirst,dice,glorious in (('insight',True,4,True),('lore_test',True,5,False),('insight',False,3,False)):
            with self.subTest(kind=kind,thirst=thirst):
                source = with_conditions(compile_lore(lore_request(kind=kind,exchange=True,thirst=thirst)),
                    (Condition.DRAINED,Condition.DISTRACTED))
                rng = ScriptedD10((10,)*source.party[0].pc.toughness+(2,)*dice)
                step = first_step(source,PcInvestigationProof,rng=rng)
                rng.assert_exhausted()
                proof = pc_melee_proof_event(step.proof)
                self.assertEqual(proof.result.trace.rolled_dice,dice)
                self.assertEqual(any(row.rule_id==POLYMATH_RULE_ID and row.quality is TestQuality.GLORIOUS
                    for row in proof.test.quality_modifiers),glorious)

    def test_clue_uses_no_roll_and_recovers_only_the_removable_cause(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.faith_scene_models import FaithSceneContext
        source = with_conditions(compile_lore(lore_request(kind='clue')),(Condition.DISTRACTED,))
        condition = FaithAilment('sickness','gm:sickness',FaithAilmentKind.DISEASE,frozenset((Condition.DRAINED,)))
        context = FaithSceneContext('gm:scene',(),(),ailments=(FaithAilmentState('pc',(condition,)),))
        source = replace(source,battlefield=replace(source.battlefield,faith_context=context))
        rng = ScriptedD10((10,)*source.party[0].pc.toughness)
        step = first_step(source,PcInvestigationProof,rng=rng)
        rng.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.discovered)
        self.assertFalse(pc_proof_executes_action(proof))
        self.assertIsNone(proof.test)
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertEqual(step.state.participant('pc').injury.conditions.conditions,frozenset((Condition.DRAINED,)))

    def test_clue_cannot_hide_behind_a_skill_roll(self):
        raw = lore_request(kind='clue')
        raw['scene']['investigation_opportunities'][0]['skill'] = 'recall'
        with self.assertRaisesRegex(DynamicEncounterInputError,'Clue cannot require a Test'):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_failed_or_unrolled_insight_does_not_count_as_a_clue(self):
        for rolled in (False,True):
            with self.subTest(rolled=rolled):
                raw = lore_request(exchange=False)
                if not rolled:
                    raw['scene']['investigation_opportunities'][0].pop('skill')
                    raw['scene']['investigation_opportunities'][0].pop('applicable_lore_ids')
                source = with_conditions(compile_lore(raw),(Condition.DRAINED,Condition.DISTRACTED))
                rng = ScriptedD10((10,)*(source.party[0].pc.toughness+(6 if rolled else 0)))
                step = first_step(source,PcInvestigationProof,rng=rng)
                rng.assert_exhausted()
                proof = pc_melee_proof_event(step.proof)
                self.assertEqual(proof.discovered,not rolled)
                self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.DRAINED))
                self.assertTrue(step.state.participant('pc').injury.conditions.has(Condition.DISTRACTED))

    def test_generated_lore_uses_owned_sources_and_search_replay_is_reproducible(self):
        from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result,execute_dynamic_encounter
        from towr.simulation.pc_melee_process import PcMeleeProcessSession
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        raw = lore_request(exchange=True)
        raw['scene']['investigation_opportunities'][0].update(actor_id='generated-npc:1',zone=1)
        raw['scene']['ambush'] = 'opposition'
        raw['search_space'].update(allowed_lore_sets=[[{'id':'anatomy'},{'id':'local_history'}]],
           allowed_talents=['polymath','thirst_for_knowledge'],reason=[4],recall=[4])
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(21)
        opponent = next(row for row in (command.request.sample_npc(rng) for _ in range(32))
            if any(t.id is TalentId.POLYMATH for t in row.talents) and row.talent_facts.lores)
        source = command.request.scenario((opponent,),'npc:investigation')
        step = first_step(source,PcInvestigationProof,rng=ScriptedD10((2,)*4))
        self.assertIn(POLYMATH_RULE_ID,step.proof.result.trace.applied_rule_ids)
        self.assertIsNone(step.proof.decline)
        self.assertIsNone(step.proof.glorious)
        encoded = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = encoded['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['investigation_opportunities'][0]['id'],'trace')
        trial = parse_pc_melee_simulation_request(json.dumps(replay)).request
        with PcMeleeProcessSession(workers=2,batch_size=1) as session:
            self.assertEqual(run_pc_melee_simulation(trial),session.run(trial))

    def test_allied_npc_discovers_a_clue_and_ends_the_actual_distract_source(self):
        from tests.integration.test_scrutiny_native import scrutiny_battle
        from tests.support.talent_sources import paid_talent
        from towr.domain.distraction_models import DistractOpportunity
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_distraction_models import active_distract_source
        from towr.domain.pc_investigation_models import InvestigationKind, PcInvestigationOpportunity
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.test_models import Skill
        from towr.domain.turn_models import CombatSide
        source = scrutiny_battle(charm=True)
        ally = source.npc_allies[0]
        ally_profile = replace(ally.definition.generated_components,scrutiny=None,talents=(paid_talent(TalentId.THIRST_FOR_KNOWLEDGE),),
            reason=4,willpower=2)
        enemy_profile = replace(source.enemies[0].definition.generated_components,scrutiny=None)
        pc = replace(source.party[0],scrutiny=None)
        scene = PcBattlefieldSpec(RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG,
            ambushing_side=CombatSide.OPPOSITION,
            distract_opportunities=(DistractOpportunity('shout','minion1','ally',Skill.CHARM,1),),
            investigation_opportunities=(PcInvestigationOpportunity('clue','ally',1,InvestigationKind.CLUE,0),))
        battle = replace(source,party=(pc,),npc_allies=(ally_profile.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            enemies=(enemy_profile.participant('minion1'),),battlefield=scene,player_side_activation_order=('ally','pc1'),
            facts=replace(source.facts,can_leave_zone=True,all_opponents_close=False,no_ambush=False))
        rng = ScriptedD10((2,)*enemy_profile.fellowship+(10,)*ally_profile.reason)
        step = first_step(battle,PcInvestigationProof,rng=rng)
        rng.assert_exhausted()
        self.assertIsNotNone(active_distract_source(step.source,'ally'))
        self.assertIsNone(active_distract_source(step.state,'ally'))
        self.assertFalse(pc_actor_injury(step.state,'ally').conditions.has(Condition.DISTRACTED))
