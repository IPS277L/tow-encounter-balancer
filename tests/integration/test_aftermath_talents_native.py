"""Actual terminal battles with immediate respite and a declared end of day."""
import json
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import free_talent, paid_talent_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import encode_pc_melee_simulation_result, parse_pc_melee_simulation_request
from towr.domain.accelerated_recovery_models import AcceleratedRecoveryDowntime, AcceleratedRecoveryState
from towr.domain.condition_models import Condition
from towr.domain.corruption_models import (
    ChaosExposure, ChaosExposureDegree, CorruptionStage, DailyChaosExposure, RESISTANCE_TO_CORRUPTION_RULE_ID,
)
from towr.domain.pc_aftermath_models import PcAftermathOpportunity
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_models import PcFatePolicy, PcGloriousPolicy, PcMeleePolicy
from towr.domain.pc_melee_result_models import PcMeleeOutcome
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill, TestQuality
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee
from towr.simulation.pc_melee_process import PcMeleeProcessSession
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


# The enemy inflicts a real Crushed Rib in round one, then loses in round three.
RIB_BATTLE = (8,10,6,5,3,3,1,6,9,8,10,2,6,9,10,1,7,3,8,7,3,3,4,1,2,3,9)
FAST_BATTLE = (1,1,1,10,10)


def chaos(degree=ChaosExposureDegree.PROFANE, *, condition=Condition.DEAFENED, previous=CorruptionStage.UNAFFECTED):
    return DailyChaosExposure((ChaosExposure('taint', degree),), condition, previous_stage=previous)


def battle(fact, *, resistance=True, fate=False, max_rounds=3):
    source = make_pc_melee_scenario(max_rounds=max_rounds)
    hero = source.party[0]
    talents = (free_talent(TalentId.ACCELERATED_RECOVERY),)
    if resistance:
        talents += (free_talent(TalentId.RESISTANCE_TO_CORRUPTION),)
    hero = replace(hero, pc=replace(hero.pc, reason=3, willpower=4), talents=talents,
        policy=PcMeleePolicy.AUTOMATIC_COMBAT,
        fate_policy=PcFatePolicy.CONFIGURED if fate else hero.fate_policy,
        glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),0,0) if fate else None)
    scene = PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG, aftermath=(fact,))
    return replace(source, party=(hero,), facts=replace(source.facts, can_leave_zone=True), battlefield=scene)


def played(source, rolls):
    rng = ScriptedD10(rolls)
    result = run_pc_melee_scenario(source, rng)
    rng.assert_exhausted()
    return result


class AftermathTalentsTests(TestCase):
    def test_accelerated_healing_and_day_checks_share_real_bodies_and_rng(self):
        fact = PcAftermathOpportunity('respite','gm',target_id='pc',catch_your_breath=True,
            treatment_supplies=True,accelerate_wound='first_eligible',chaos=chaos())
        source = battle(fact)
        rolls = (*RIB_BATTLE,10,2,7)
        native_result = played(source, rolls)
        aftermath, = native_result.aftermath
        self.assertEqual(native_result.outcome, PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertEqual(native_result.executed_actions, 5)
        self.assertFalse(native_result.state.participant('pc').injury.wounds[0].healed)
        self.assertEqual(aftermath.treatment.treated_wound_sequences, (1,))
        self.assertEqual(aftermath.healing.healed_wound_sequences, (1,))
        self.assertTrue(aftermath.injury.wounds[0].healed)
        self.assertFalse(aftermath.injury.conditions.has(Condition.DRAINED))
        self.assertTrue(aftermath.accelerated)
        self.assertEqual(aftermath.corruption_roll.result.trace.initial_values, (10,2))
        self.assertIn(RESISTANCE_TO_CORRUPTION_RULE_ID, aftermath.corruption_roll.result.trace.applied_rule_ids)
        self.assertEqual(aftermath.corruption_stage, CorruptionStage.UNAFFECTED)
        rng = ScriptedD10(rolls)
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source), rng)
        try:
            self.assertEqual(prepared.aftermath, native_result.aftermath)
            rng.assert_exhausted()
        finally:
            prepared.close()
        with self.assertRaisesRegex(ValueError,'settle all'):
            replace(native_result, aftermath=())
        with self.assertRaisesRegex(ValueError,'actual target'):
            replace(native_result, aftermath=(replace(aftermath, corruption_stage=CorruptionStage.DAMNED),))

    def test_drained_suppresses_talent_and_soul_searing_never_rolls(self):
        fact = PcAftermathOpportunity('day','gm',target_id='pc',chaos=chaos())
        row, = played(battle(fact), (*RIB_BATTLE,10,10)).aftermath
        self.assertEqual(row.corruption_roll.result.trace.quality, TestQuality.NORMAL)
        self.assertEqual(row.corruption_stage, CorruptionStage.VULNERABLE)
        self.assertTrue(row.injury.conditions.has(Condition.DEAFENED))

        fact = replace(fact,chaos=chaos(ChaosExposureDegree.SOUL_SEARING,previous=CorruptionStage.TAINTED))
        row, = played(battle(fact,fate=True), FAST_BATTLE).aftermath
        self.assertIsNone(row.corruption_roll)
        self.assertTrue(row.injury.conditions.has(Condition.DEAFENED))
        self.assertEqual(row.corruption_stage, CorruptionStage.TAINTED)
        self.assertFalse(row.fate.spends)

    def test_treatment_preserves_an_independent_illness_in_the_faith_path(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.faith_scene_models import FaithSceneContext
        fact = PcAftermathOpportunity('respite','gm',target_id='pc',catch_your_breath=True,
            treatment_supplies=True,accelerate_wound='first_eligible')
        source = battle(fact)
        illness = FaithAilment('sickness','gm:sickness',FaithAilmentKind.DISEASE,frozenset((Condition.DRAINED,)))
        context = FaithSceneContext('gm:scene',(),(),ailments=(FaithAilmentState('pc',(illness,)),))
        source = replace(source,battlefield=replace(source.battlefield,faith_context=context))
        native_result = run_pc_melee_scenario(source, Random(9))
        row, = native_result.aftermath
        self.assertTrue(row.accelerated)
        self.assertTrue(row.injury.conditions.has(Condition.DRAINED))
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Random(9))
        try:
            self.assertEqual(prepared.aftermath,native_result.aftermath)
        finally:
            prepared.close()

    def test_worst_exposure_uses_one_real_fate_window(self):
        exposures = (ChaosExposure('trinket',ChaosExposureDegree.SUBTLE),
            ChaosExposure('ritual',ChaosExposureDegree.RUINOUS))
        fact = PcAftermathOpportunity('day','gm',target_id='pc',
            chaos=DailyChaosExposure(exposures,Condition.DRAINED,additional_penalty=1))
        row, = played(battle(fact,resistance=False,fate=True), (*FAST_BATTLE,10,1)).aftermath
        self.assertEqual(row.corruption_roll.result.trace.regular_dice_delta, -3)
        self.assertEqual(row.corruption_roll.result.trace.rolled_dice, 1)
        self.assertEqual(row.corruption_stage, CorruptionStage.UNAFFECTED)
        self.assertIsNotNone(row.corruption_roll.glorious)
        self.assertEqual(len(row.fate.spends), 1)

    def test_previous_use_requires_new_downtime_and_round_limit_never_heals(self):
        used = AcceleratedRecoveryState('pc','old-downtime','earlier-respite')
        fact = PcAftermathOpportunity('respite','gm',target_id='pc',catch_your_breath=True,
            treatment_supplies=True,accelerate_wound=1,recovery_state=used,
            downtime=AcceleratedRecoveryDowntime('new-downtime','pc','gm:downtime'))
        row, = played(battle(fact), RIB_BATTLE).aftermath
        self.assertFalse(row.injury.wounds[0].healed)
        self.assertTrue(row.injury.wounds[0].treated)
        self.assertEqual(row.recovery_state, AcceleratedRecoveryState('pc','new-downtime',
            previous_downtime_ids=('old-downtime',)))
        refreshed = replace(fact,recovery_state=row.recovery_state,downtime=None)
        row, = played(battle(refreshed), RIB_BATTLE).aftermath
        self.assertTrue(row.accelerated)
        with self.assertRaisesRegex(ValueError,'earlier Downtime'):
            played(battle(replace(refreshed,downtime=AcceleratedRecoveryDowntime('old-downtime','pc','gm'))),
                RIB_BATTLE)
        capped = played(battle(fact,max_rounds=1),RIB_BATTLE[:11])
        self.assertEqual(capped.outcome, PcMeleeOutcome.ROUND_LIMIT)
        self.assertEqual(capped.aftermath, ())

    def test_dynamic_search_native_replay_summary_and_process(self):
        raw = request('sword')
        raw['party'][0]['characteristics']['reason'] = 4
        raw['party'][0]['skills']['willpower'] = 4
        raw['party'][0]['talents'] = [paid_talent_document(TalentId.RESISTANCE_TO_CORRUPTION)]
        raw['npc_count'] = {'minimum':1,'maximum':1}
        raw['defeat_disposition'] = 'knocked_out'
        raw['scene']['aftermath'] = [
            {'id':'party-taint','gm_confirmation_id':'gm:day','target_id':raw['party'][0]['actor_id'],
             'chaos':{'exposures':[{'id':'rift','degree':'soul_searing'}],'failure_condition':'drained'}},
            {'id':'npc-taint','gm_confirmation_id':'gm:day','target_id':'generated-npc:1',
             'chaos':{'exposures':[{'id':'taint','degree':'profane'}],'failure_condition':'distracted'}},
        ]
        raw['search_space'].update(allowed_talents=['accelerated_recovery','resistance_to_corruption'],
            reason=[4],willpower=[4],toughness=[5])
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(21)
        opponent = next(row for row in (command.request.sample_npc(rng) for _ in range(32))
            if any(t.id is TalentId.RESISTANCE_TO_CORRUPTION for t in row.talents))
        self.assertEqual(opponent.willpower,4)
        source = command.request.scenario((opponent,),'aftermath:npc')
        replay = parse_pc_melee_simulation_request(json.dumps(native(source)))
        self.assertEqual(replay.request.scenario,source)
        self.assertTrue(any(row.actor_id == 'generated-npc:1' and row.fate is None and
            RESISTANCE_TO_CORRUPTION_RULE_ID in row.corruption_roll.result.trace.applied_rule_ids
            for seed in range(4) for row in run_pc_melee_scenario(source,Random(seed)).aftermath))
        encoded = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate = encoded['validations'][0]
        self.assertEqual([row['opportunity_id'] for row in candidate['aftermath_counts']],['party-taint','npc-taint'])
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        sequential = run_pc_melee_simulation(replay.request)
        with PcMeleeProcessSession(workers=2,batch_size=1) as session:
            self.assertEqual(sequential,session.run(replay.request))
        summary = summarize_pc_melee_simulation(sequential)
        native_document = json.loads(encode_pc_melee_simulation_result(replay,summary))
        self.assertEqual(native_document['summary']['aftermath_counts'], candidate['aftermath_counts'])

        del raw['party'][0]['skills']['willpower']
        raw['scene']['aftermath'][0]['chaos']['exposures'][0]['degree'] = 'subtle'
        with self.assertRaisesRegex(DynamicEncounterInputError,'Willpower'):
            parse_dynamic_encounter_request(json.dumps(raw))
