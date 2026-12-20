"""Actual source-bound Recover for transient sensory Conditions and Drained."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import magic_battle, native_document, run_native
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import free_talent
from tests.unit.test_ingestion_models import exposure
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
from towr.domain.pc_ingestion_models import PcIngestionProof
from towr.domain.pc_longbeard_models import LONGBEARD_RECOVERY_RULE_ID
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import Skill, TestQuality


def with_longbeard(member):
    return replace(member,pc=replace(member.pc,initiative=3,awareness=5,toughness=3),
        talents=(free_talent(TalentId.LONGBEARD),),talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))


class TransientRecoverTests(TestCase):
    def test_self_recover_rolls_awareness_without_sight_and_endurance_while_drained(self):
        for condition, skill in ((Condition.BLINDED,Skill.AWARENESS),
                (Condition.DEAFENED,Skill.AWARENESS),(Condition.DRAINED,Skill.ENDURANCE)):
            with self.subTest(condition=condition):
                source = magic_battle('staff')
                member = with_longbeard(source.party[0])
                actor = member.actor_id
                dose = exposure(target=actor,anchor_actor_id=actor,failure_conditions=(condition,Condition.STAGGERED))
                source = replace(source,party=(member,),battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
                applied = first_step(source,PcIngestionProof,rng=Constant(10))
                dice = 3 if condition is Condition.DRAINED else 4
                for die in (1,10):
                    rolls = ScriptedD10((die,)*dice)
                    step = first_step(source,PcConditionRecoverProof,before=applied.state,rng=rolls)
                    rolls.assert_exhausted()
                    proof = pc_melee_proof_event(step.proof)
                    trace = proof.result.resolution.test_result.trace
                    self.assertIs(proof.request.choice.test_skill,skill)
                    self.assertEqual((proof.actor_id,proof.target_id),(actor,actor))
                    self.assertIs(trace.quality,TestQuality.NORMAL)
                    self.assertEqual(LONGBEARD_RECOVERY_RULE_ID in trace.applied_rule_ids,
                        condition is not Condition.DRAINED)
                    self.assertEqual(pc_actor_injury(step.state,actor).conditions.has(condition),die == 10)
                    self.assertTrue(pc_actor_injury(step.state,actor).conditions.has(Condition.STAGGERED))
                    self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
                    self.assertEqual(PcMeleeStep(step.source,step.proof).state.round_state,step.state.round_state)

    def test_close_ally_can_use_longbeard_even_when_the_target_is_drained(self):
        source = magic_battle('staff',players=2)
        helper, target = source.party
        helper = with_longbeard(helper)
        dose = exposure(target=target.actor_id,anchor_actor_id=helper.actor_id,
            failure_conditions=(Condition.DRAINED,))
        source = replace(source,party=(helper,target),battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        rolls = ScriptedD10((10,)*target.pc.toughness+(1,)*4)
        step = first_step(source,PcConditionRecoverProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual((proof.actor_id,proof.target_id),(helper.actor_id,target.actor_id))
        self.assertIs(proof.request.choice.test_skill,Skill.ENDURANCE)
        self.assertIn(LONGBEARD_RECOVERY_RULE_ID,proof.result.resolution.test_result.trace.applied_rule_ids)
        self.assertFalse(pc_actor_injury(step.state,target.actor_id).conditions.has(Condition.DRAINED))
        with self.assertRaises(ValueError):
            PcMeleeStep(step.state,step.proof)

    def test_active_ailment_blocks_the_same_condition_from_a_separate_transient_source(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind
        from towr.domain.pc_ingestion_models import PcIngestionAilmentProof
        from towr.domain.pc_condition_recover_models import selected_transient_recover

        source = magic_battle('staff')
        member = with_longbeard(source.party[0])
        actor = member.actor_id
        dose = exposure(target=actor,anchor_actor_id=actor,failure_conditions=(Condition.DRAINED,))
        ailment = FaithAilment('ongoing','gm:ongoing',FaithAilmentKind.POISON,frozenset({Condition.DRAINED}))
        second = replace(dose,id='infection',failure_conditions=(),acquired_ailment=ailment)
        source = replace(source,party=(member,),battlefield=replace(source.battlefield,toxin_exposures=(dose,second)))
        step = first_step(source,PcIngestionAilmentProof,rng=Constant(10))
        self.assertTrue(pc_actor_injury(step.state,actor).conditions.has(Condition.DRAINED))
        self.assertIsNone(selected_transient_recover(step.state))

    def test_success_retires_a_real_scarab_hit_in_either_role(self):
        from towr.domain.pc_hit_condition_models import active_hit_condition_sources

        for npc in (False,True):
            with self.subTest(npc_attacker=npc):
                source = magic_battle('scarab_knife',npc_magic=npc,rounds=2,pc_ws=6,npc_ws=3 if npc else 1)
                if npc:
                    member = source.party[0]
                    source = replace(source,party=(replace(member,pc=replace(member.pc,defence=1,athletics=1)),))
                attacker = 'generated-npc:1' if npc else 'pc'
                target = 'pc' if npc else 'generated-npc:1'
                result = run_native(self,source)
                hit = next(step for step in result.steps
                    if type(step.proof) is PcAttackProof and step.proof.request.actor_id == attacker
                    and pc_actor_injury(step.state,target).conditions.has(Condition.DRAINED))
                self.assertTrue(active_hit_condition_sources(hit.state,{target}))
                step = next(step for step in result.steps
                    if type(proof := pc_melee_proof_event(step.proof)) is PcConditionRecoverProof and proof.target_id == target)
                proof = pc_melee_proof_event(step.proof)
                self.assertEqual((proof.actor_id,proof.target_id),(target,target))
                self.assertIsNone(proof.glorious)
                self.assertFalse(pc_actor_injury(step.state,target).conditions.has(Condition.DRAINED))
                self.assertFalse(active_hit_condition_sources(step.state,{target}))
                if npc:
                    self.assertEqual(step.state.participant(target).hit_condition_sources,())

    def test_timed_wound_keeps_its_own_deadline_and_retains_a_second_source_at_expiry(self):
        from tests.integration.test_pc_morr_combat import complete_wound, finish_turn, incoming_attack, paid_patient, patient_scene
        from towr.domain.pc_condition_recover_models import selected_transient_recover

        source = patient_scene(enemy_count=1)
        priest, patient = source.party
        actor = patient.actor_id
        dose = exposure(target=actor,anchor_actor_id=actor,round_number=2,rating=21,
            failure_conditions=(Condition.DRAINED,))
        source = replace(source,battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
        wounded = complete_wound(incoming_attack(paid_patient(source),(6,)))
        self.assertEqual(wounded.participant(actor).injury.wounds[0].table_total,6)
        exposed = first_step(source,PcIngestionProof,before=finish_turn(wounded),rng=Constant(10))
        self.assertTrue(exposed.state.participant(actor).timed_wounds)
        self.assertTrue(pc_actor_injury(exposed.state,actor).conditions.has(Condition.DRAINED))
        self.assertIsNone(selected_transient_recover(exposed.state))

        from towr.domain.pc_melee_result_models import PcTurnEndProof
        closing = first_step(source,PcTurnEndProof,before=exposed.state,rng=Constant(10),
            matches=lambda proof: proof.result.completed_turn.actor_id == actor)
        self.assertFalse(closing.state.participant(actor).timed_wounds)
        self.assertTrue(pc_actor_injury(closing.state,actor).conditions.has(Condition.DRAINED))

    def test_recover_preserves_an_independent_grim_modifier(self):
        from towr.domain.injury_models import (
            WoundEffectDuration, WoundEntryId, WoundRecord, WoundRestriction, WoundRestrictionEffect,
        )
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_condition_recover_models import build_condition_recover
        from towr.rules.test_resolution import resolve_test

        source = magic_battle('staff')
        member = with_longbeard(source.party[0])
        dose = exposure(target=member.actor_id,anchor_actor_id=member.actor_id,
            failure_conditions=(Condition.BLINDED,))
        source = replace(source,party=(member,),battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
        exposed = first_step(source,PcIngestionProof,rng=Constant(10))
        step = first_step(source,PcConditionRecoverProof,before=exposed.state,rng=Constant(1))
        prior = step.source
        body = prior.participant(member.actor_id)
        wound = WoundRecord(1,WoundEntryId.CRUSHED_RIB,10,(5,5),effect_resolved=True)
        effect = WoundRestrictionEffect(1,WoundRestriction.NEXT_TEST_IS_GRIM,WoundEffectDuration.NEXT_TEST)
        body = replace(body,injury=replace(body.injury,wounds=(wound,),active_wound_effects=(effect,)))
        view = MorrPhysicalView(prior,{'party':(body,)})
        test = build_condition_recover(view).choice.test
        self.assertNotIn('RULE-HEALTH-008:blinded',{row.rule_id for row in test.quality_modifiers})
        self.assertIn(TestQuality.GRIM,{row.quality for row in test.quality_modifiers})
        self.assertIs(resolve_test(test,Constant(10)).trace.quality,TestQuality.GRIM)

    def test_dynamic_generation_and_replay_use_the_rolled_npc_awareness(self):
        from random import Random
        from tests.support.magic_weapon_fixtures import request
        from towr.adapters.dynamic_encounter_json import (
            encode_dynamic_encounter_result,execute_dynamic_encounter,parse_dynamic_encounter_request,
        )
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        actor = 'generated-npc:1'
        raw = request('staff')
        raw['npc_count'] = {'minimum':1,'maximum':1}
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['search_space'].update(initiative=[3],awareness=[5],allowed_talents=[],mount=[None])
        raw['scene'].update(range='close',ambush='opposition',toxin_exposures=[dict(
            id='noise',gm_confirmation_id='gm:noise',round_number=1,phase='before_turn',
            anchor_actor_id=actor,target_id=actor,kind='alcohol',avoidance_skill='endurance',
            rating=21,failure_causes_wound=False,failure_conditions=['deafened'])])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        npc = command.request.sample_npc(Random(64))
        self.assertEqual((npc.initiative,npc.awareness),(3,5))
        source = command.request.scenario((npc,),'npc-hearing-recover')
        step = first_step(source,PcConditionRecoverProof,rng=Constant(1))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual((proof.actor_id,proof.target_id),(actor,actor))
        self.assertTrue(proof.result.resolution.removed)
        self.assertIsNone(proof.fate_decline)
        self.assertIsNone(proof.glorious)

        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(source),Constant(1))
        try:
            actual = next(row for row in prepared.state.history if type(row) is PcConditionRecoverProof)
            self.assertEqual(actual,proof)
        finally:
            prepared.close()
        result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        trial = parse_pc_melee_simulation_request(json.dumps(result['validations'][0]['replay'])).request
        self.assertEqual(run_pc_melee_simulation(trial),run_pc_melee_simulation_parallel(trial,workers=2,batch_size=1))

    def test_timed_spell_blocks_recover_until_its_own_expiry(self):
        from tests.integration.test_winds_talents_native import battle, stone
        from towr.domain.pc_improvised_spell_models import PettyDuration, PettyEffect
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_melee_result_models import PcTurnEndProof
        from towr.domain.pc_condition_recover_models import selected_transient_recover

        for timed in (False,True):
            with self.subTest(timed=timed):
                spell = replace(stone(),effect=PettyEffect.CONDITION,condition=Condition.BLINDED,
                    duration=PettyDuration(additional_cv=0) if timed else None)
                source = battle(improvised_spells=(spell,))
                enemy = replace(magic_battle('staff').enemies[0].definition.generated_components,
                    initiative=3,awareness=5).participant('minion1')
                source = replace(source,enemies=(enemy,))
                applied = first_step(source,PcMagicEffectProof,rng=Constant(1),
                    matches=lambda proof: proof.task.kind is PcMagicTaskKind.SPELL_CONDITION)
                self.assertTrue(pc_actor_injury(applied.state,'minion1').conditions.has(Condition.BLINDED))
                if timed:
                    ending = first_step(source,PcTurnEndProof,before=applied.state,rng=Constant(10),
                        matches=lambda proof: proof.result.completed_turn.actor_id == 'minion1')
                    self.assertIsNone(selected_transient_recover(ending.source))
                    self.assertTrue(pc_actor_injury(ending.state,'minion1').conditions.has(Condition.BLINDED))
                else:
                    recovery = first_step(source,PcConditionRecoverProof,before=applied.state,rng=Constant(1))
                    self.assertFalse(pc_actor_injury(recovery.state,'minion1').conditions.has(Condition.BLINDED))

    def test_arrived_creature_uses_its_own_awareness_without_receiving_fate(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.ingestion_models import ToxinExposurePhase
        from towr.domain.faith_miracle_patient_models import MiraclePatientKind, MiraclePatientSource
        from towr.domain.pc_miracle_models import PcMiracleProof
        from towr.domain.turn_models import CombatTurnStartResult

        source = reinforcement_source()
        offer, = source.battlefield.faith_context.miracle_offers
        beast = offer.reinforcements[0]
        target_source = MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,True,
            'pc',offer.id,beast.id)
        dose = exposure(target=None,target_source=target_source,anchor_actor_id='pc',
            phase=ToxinExposurePhase.AFTER_TURN,rating=21,failure_conditions=(Condition.DEAFENED,))
        source = replace(source,battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
        arrived = first_step(source,PcMiracleProof,rng=Constant(10))
        actor = arrived.state.reinforcements[0].source.actor_id
        applied = first_step(source,PcIngestionProof,before=arrived.state,rng=Constant(10))
        self.assertTrue(pc_actor_injury(applied.state,actor).conditions.has(Condition.DEAFENED))
        own_turn = first_step(source,CombatTurnStartResult,before=applied.state,rng=Constant(10),
            matches=lambda proof: proof.turn.actor_id == actor)
        step = first_step(source,PcConditionRecoverProof,before=own_turn.state,rng=Constant(1),
            matches=lambda proof: proof.actor_id == actor)
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual((proof.actor_id,proof.target_id),(actor,actor))
        self.assertIs(proof.request.choice.test_skill,Skill.AWARENESS)
        self.assertIsNone(proof.fate_decline)
        self.assertIsNone(proof.glorious)
        self.assertFalse(pc_actor_injury(step.state,actor).conditions.has(Condition.DEAFENED))

    def test_explicit_water_hazard_leaves_a_recoverable_short_term_condition(self):
        from tests.integration.test_pc_water_profile_hazard import profile_water_source
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        from towr.domain.pc_condition_recover_models import active_transient_conditions

        source = profile_water_source()
        water = source.battlefield.water
        hazard, = water.hazards
        hazard = replace(hazard,failure_causes_wound=False,
            failure_conditions=(Condition.DEAFENED,),profile_defeat_disposition=None)
        enemy = replace(source.enemies[0].definition.generated_components,initiative=3,awareness=5)
        source = replace(source,enemies=(enemy.participant('minion1'),),max_rounds=2,
            battlefield=replace(source.battlefield,water=replace(water,hazards=(hazard,))))
        applied = first_step(source,PcWaterHazardProof,rng=Constant(10))
        self.assertIn(Condition.DEAFENED,active_transient_conditions(applied.state,'minion1'))
        self.assertTrue(pc_actor_injury(applied.state,'minion1').conditions.has(Condition.DEAFENED))

    def test_retained_passive_mount_can_spend_its_own_action_on_recover(self):
        from tests.integration.test_companion_attack_native import airborne_companion_source
        from tests.integration.test_pc_two_handed_recover import LiteralPrefixThenMisses
        from towr.domain.faith_miracle_patient_models import MiraclePatientKind, MiraclePatientSource
        from towr.domain.ingestion_models import ToxinExposurePhase
        from towr.domain.turn_models import CombatTurnStartResult

        source = airborne_companion_source()
        actor = 'pc1:mount'
        dose = exposure(target=None,target_source=MiraclePatientSource(MiraclePatientKind.MOUNT_COMPANION,True,'pc1'),
            anchor_actor_id='pc1',round_number=2,phase=ToxinExposurePhase.BEFORE_TURN,
            rating=21,failure_conditions=(Condition.DEAFENED,))
        source = replace(source,max_rounds=3,battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation, run_pc_melee_trial

        prefix = [10]*4+[1]*6+[10]*3+[9,10]+[1]*6+[10]*4
        rolls = LiteralPrefixThenMisses(prefix)
        own_turn = first_step(source,CombatTurnStartResult,rng=rolls,matches=lambda proof: proof.turn.actor_id == actor)
        self.assertTrue(pc_actor_injury(own_turn.state,actor).conditions.has(Condition.DEAFENED))
        step = first_step(source,PcConditionRecoverProof,before=own_turn.state,rng=Constant(1),
            matches=lambda proof: proof.actor_id == actor)
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual((proof.actor_id,proof.target_id),(actor,actor))
        self.assertIsNone(proof.fate_decline)
        self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
        self.assertFalse(pc_actor_injury(step.state,actor).conditions.has(Condition.DEAFENED))
        request = PcMeleeSimulationRequest(source,37,1)

        def rng_factory(seed):
            return PrefixDice(prefix)

        native = run_pc_melee_trial(request,0,rng_factory=rng_factory)
        prepared, = run_pc_melee_simulation(request,rng_factory=rng_factory).records
        count = next(row for row in native.companion_counts if row.actor_id == actor)
        self.assertEqual(count.recover_actions,1)
        self.assertEqual(native,prepared)
