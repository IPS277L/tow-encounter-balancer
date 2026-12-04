"""Actual PC/NPC exposure phases, Tests, source preservation and symptoms."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import free_talent
from tests.unit.test_ingestion_models import exposure
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind
from towr.domain.ingestion_models import ToxinExposurePhase
from towr.domain.iron_gut_models import IngestionKind,IRON_GUT_RULE_ID
from towr.domain.minion_defeat_models import NpcDefeatDisposition,MinionDefeatDecision
from towr.domain.pc_ailment_prayer_models import pc_ailment_state
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_ingestion_models import PcIngestionProof,PcIngestionAilmentProof,PcIngestionCompletionProof
from towr.domain.pc_melee_result_models import PcMeleeStep,initial_pc_melee_state,pc_melee_proof_event
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import TestQuality
from towr.domain.turn_models import CombatSide


def ingestion_battle(*,kind=IngestionKind.ALCOHOL,target='pc1',immune=True,phase=ToxinExposurePhase.BEFORE_TURN,
        acquired=False,wound=False,all_sides=False,champion=False):
    from towr.domain.resolution_models import TargetInjuryPolicy
    source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
    talents=(free_talent(TalentId.IRON_GUT),) if immune else ()
    member=replace(source.party[0],talents=talents)
    creature=replace(npc(),talents=talents,endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION)
    enemy=creature.participant('minion1')
    allies=() if not all_sides else (creature.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),)
    decisions=() if not all_sides or champion else (
        MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
        MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True))
    ailment=None
    if acquired:
        ailment=FaithAilment('actual:dose','gm:dose',FaithAilmentKind.DISEASE
            if kind in (IngestionKind.FOOD_WATER_ILLNESS,IngestionKind.OTHER_ILLNESS) else FaithAilmentKind.POISON,
            frozenset((Condition.BURDENED,)))
    fact=exposure(target=target,kind=kind,phase=phase,acquired_ailment=ailment,
        failure_causes_wound=wound,profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT if wound else None)
    field=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,toxin_exposures=(fact,))
    return replace(source,party=(member,),enemies=(enemy,),npc_allies=allies,npc_defeat_decisions=decisions,
        enemy_target_priority=('pc1','ally') if all_sides else ('pc1',),
        facts=replace(source.facts,can_leave_zone=True),battlefield=field)


def first_exposure(source,rng,*,acquisition=False,before=None,completion=False):
    from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
    class Reached(Exception):pass
    rows=[]
    def consume(state,proof):
        step=complete_pc_melee_step(state,proof);rows.append(step)
        event=pc_melee_proof_event(step.proof)
        if type(event) is (PcIngestionCompletionProof if completion else PcIngestionAilmentProof if acquisition else PcIngestionProof):raise Reached
        return step.state
    def terminal(state,reason):raise AssertionError(('expected actual toxin phase',reason))
    try:_run_pc_melee_loop(initial_pc_melee_state(source) if before is None else before,rng,consume,terminal)
    except Reached:return rows[-1]


class IngestionNativeTests(PcPreparedAssertions,TestCase):
    def test_penalty_only_acquisition_uses_real_test_without_physical_hazard_for_all_roles(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilmentPenalty
        from towr.domain.pc_ailment_prayer_models import pc_ailment_test_modifiers
        from towr.domain.test_models import Skill
        for actor in ('pc1','ally','minion1'):
            with self.subTest(actor=actor):
                source=ingestion_battle(kind=IngestionKind.OTHER_ILLNESS,target=actor,all_sides=True)
                ailment=FaithAilment('actual:penalty-only','gm:penalty',FaithAilmentKind.DISEASE,
                    penalties=(FaithAilmentPenalty(Skill.ENDURANCE,-1),))
                fact=replace(source.battlefield.toxin_exposures[0],failure_conditions=(),acquired_ailment=ailment)
                source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
                step=first_exposure(source,ScriptedD10((10,)*12),acquisition=True)
                exposure_proof=next(row for row in step.state.history if type(row) is PcIngestionProof)
                self.assertIsNone(exposure_proof.request.exposure)
                self.assertIsNone(exposure_proof.result)
                self.assertFalse(exposure_proof.resistance.avoided)
                self.assertEqual(pc_ailment_state(step.state,actor).ailments,(ailment,))
                self.assertEqual(len(pc_ailment_test_modifiers(step.state,actor,Skill.ENDURANCE)),1)
                self.assertEqual(step.source.round_state,step.state.round_state)
                self.assertEqual(step.state.faith_combat_steps,())
                self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_acquisition_only_resistance_avoidance_and_result_are_cold_authenticated(self):
        from towr.domain.pc_ingestion_models import ingestion_ailment_completion
        source=ingestion_battle(kind=IngestionKind.INGESTED_POISON)
        fact=replace(source.battlefield.toxin_exposures[0],failure_conditions=(),acquired_ailment=
            FaithAilment('latent','gm:latent',FaithAilmentKind.POISON))
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        step=first_exposure(source,ScriptedD10((1,)*12))
        self.assertTrue(step.proof.resistance.avoided)
        self.assertTrue(any(row.rule_id==IRON_GUT_RULE_ID for row in step.proof.request.avoidance_test.quality_modifiers))
        self.assertIsNone(step.proof.result)
        self.assertIsNone(ingestion_ailment_completion(step.state))
        self.assertEqual(pc_ailment_state(step.state,'pc1').ailments,())
        bad=deepcopy(step.proof)
        object.__setattr__(bad.resistance,'avoided',False)
        with self.assertRaisesRegex(ValueError,'recorded outcome'):PcMeleeStep(step.source,bad)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_real_morr_pure_resistance_consumes_test_without_inventing_hazard_conditions(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn
        from towr.domain.faith_morr_falling_models import MorrFallingConditions
        source=patient_scene(enemy_count=1)
        fact=exposure(target='patient',anchor_actor_id='patient',kind=IngestionKind.OTHER_ILLNESS,
            failure_conditions=(),acquired_ailment=FaithAilment('latent','gm:latent',FaithAilmentKind.DISEASE))
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        before=finish_turn(paid_patient(source))
        step=first_exposure(source,ScriptedD10((10,)*12),before=before,acquisition=True)
        ledger=next(row for row in step.state.morr_protections if row.target_id=='patient')
        self.assertFalse(any(type(row) is MorrFallingConditions for row in ledger.entries))
        self.assertEqual(ledger.state,step.state.participant('patient').injury)
        self.assertEqual(pc_ailment_state(step.state,'patient').ailments,(fact.acquired_ailment,))
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_due_before_turn_exposure_cannot_be_skipped_by_real_free_positioning(self):
        from towr.domain.pc_battlefield_movement_models import expected_pc_battlefield_move
        source=ingestion_battle(kind=IngestionKind.FOOD_WATER_ILLNESS)
        source=replace(source,facts=replace(source.facts,all_opponents_close=False),
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.LONG))
        step=first_exposure(source,ScriptedD10(()))
        move=expected_pc_battlefield_move(step.source)
        self.assertIsNotNone(move)
        with self.assertRaisesRegex(ValueError,'actual toxin exposure'):
            PcMeleeStep(step.source,move)
        from towr.domain.pc_melee_result_models import PcHandSwapProof
        from towr.domain.pc_melee_models import PcWeaponHand
        with self.assertRaisesRegex(ValueError,'actual toxin exposure'):
            PcMeleeStep(step.source,PcHandSwapProof(PcWeaponHand.LEFT,PcWeaponHand.RIGHT))

    def test_actual_martyr_wound_returns_only_toxin_conditions_to_original_patient(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_martyr_native import scene
        from tests.integration.test_pc_morr_combat import finish_turn,commit
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
        from towr.domain.pc_martyr_models import execute_pc_martyr_wound,PcMartyrReturnProof
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        from towr.engine.pc_melee_runner import _Decisions
        source=scene()
        fact=exposure(target='patient',anchor_actor_id='patient',kind=IngestionKind.OTHER_POISON,failure_causes_wound=True)
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        before=prepare_pc_melee_state(source)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.MARTYR,('patient',)))
        before=finish_turn(PcMeleeStep(before,PcPrayerEffectProof(action,prepare_pc_martyr(before,action))).state)
        step=first_exposure(source,ScriptedD10((10,)*12),before=before)
        self.assertIsNotNone(step.proof.result.deferred_character_wound)
        self.assertEqual(step.state.participant('patient').injury.wounds,())
        transfer=execute_pc_martyr_wound(step.state,SequenceRandom((1,1)),_Decisions())
        pending=PcMeleeStep(step.state,transfer).state
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
        decline=PcFateDecline('pc',pending.pending_wound.request_id,'wound',pending.source.participant('pc').fate_policy)
        completed=commit(pending,PcWoundCompletionProof(completion,decline))
        returned=PcMeleeStep(completed,PcMartyrReturnProof(completed,transfer.id))
        self.assertEqual(returned.state.participant('patient').injury.wounds,())
        self.assertEqual(len(returned.state.participant('pc').injury.wounds),1)
        self.assertTrue(returned.state.participant('patient').injury.conditions.has(Condition.BURDENED))
        self.assertEqual(PcMeleeStep(*deepcopy((returned.source,returned.proof))).state,returned.state)

    def test_actual_poison_wound_sacrifices_combatant_before_table_or_fate(self):
        from tests.integration.test_familiar_combatant_native import combatant_source
        source=combatant_source(ingestion_battle(kind=IngestionKind.OTHER_POISON,immune=False,wound=True),'pc1')
        step=first_exposure(source,ScriptedD10((10,)*12))
        proof=pc_melee_proof_event(step.proof)
        self.assertIsNotNone(proof.result.familiar_destruction)
        self.assertEqual(step.state.participant('pc1').injury.wounds,())
        self.assertIsNone(step.state.pending_wound)
        self.assertEqual(step.state.participant('pc1').fate,step.source.participant('pc1').fate)
        self.assertFalse(step.state.familiars[0].facts.alive)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_actual_prior_drained_suppresses_only_iron_gut_glorious(self):
        source=ingestion_battle()
        facts=(exposure('drain',kind=IngestionKind.OTHER_POISON,failure_conditions=(Condition.DRAINED,)),
            exposure('drink',kind=IngestionKind.ALCOHOL))
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=facts))
        first=first_exposure(source,ScriptedD10((10,)*12))
        self.assertTrue(first.state.participant('pc1').injury.conditions.has(Condition.DRAINED))
        second=first_exposure(source,ScriptedD10((10,)*12),before=first.state)
        self.assertEqual(second.proof.request.fact.id,'drink')
        self.assertFalse(any(row.rule_id==IRON_GUT_RULE_ID
            for row in second.proof.request.avoidance_test.quality_modifiers))
        self.assertEqual(second.state.faith_combat_steps,())
        self.assertEqual(PcMeleeStep(*deepcopy((second.source,second.proof))).state,second.state)

    def test_new_actual_poison_can_be_cured_by_real_predeclared_bitter_treatment(self):
        for independent in (False,True):
            with self.subTest(independent_raw_exposure=independent):
                self._cure_actual_poison(independent=independent)

    def _cure_actual_poison(self,*,independent):
        from tests.integration.test_pc_ailment_prayers import initial,paid
        before,actor,target=initial()
        source=before.source
        ailment=FaithAilment('new:dose','gm:new-dose',FaithAilmentKind.POISON,frozenset((Condition.BURDENED,)))
        context=source.battlefield.faith_context
        treatment=replace(context.ailment_treatments[0],available_ailment_ids=(ailment.id,))
        fact=exposure(target=target,anchor_actor_id=actor,kind=IngestionKind.OTHER_POISON,acquired_ailment=ailment)
        facts=(fact,)
        if independent:
            facts=(*facts,exposure('independent:raw',target=target,anchor_actor_id=actor,kind=IngestionKind.OTHER_POISON))
        enemies=tuple(replace(row.definition.generated_components,endurance=4).participant(
            row.state.actor_id,side=row.state.side) if row.state.actor_id==target else row for row in source.enemies)
        source=replace(source,enemies=enemies,battlefield=replace(source.battlefield,toxin_exposures=facts,
            faith_context=replace(context,ailments=(),ailment_treatments=(treatment,),shallya_merciful_actor_ids=())))
        step=first_exposure(source,ScriptedD10((10,)*12),acquisition=True)
        self.assertEqual(pc_ailment_state(step.state,target).ailments,(ailment,))
        if independent:step=first_exposure(source,ScriptedD10((10,)*12),before=step.state)
        cured,proof=paid(step.state,actor,target)
        self.assertEqual(pc_ailment_state(cured,target).ailments,())
        self.assertIs(cured.enemy(target).state.injury.conditions.has(Condition.BURDENED),independent)

    def test_actual_optional_fate_resistance_is_paid_and_cold_authenticated(self):
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        from towr.domain.test_models import Skill
        source=ingestion_battle(kind=IngestionKind.OTHER_POISON,immune=False)
        member=replace(source.party[0],fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.ENDURANCE,),0,0))
        source=replace(source,party=(member,))
        step=first_exposure(source,ScriptedD10((10,10,10,1,1,1)))
        self.assertIsNotNone(step.proof.glorious)
        self.assertEqual(len(step.state.participant('pc1').fate.spends),1)
        self.assertTrue(step.proof.result.avoided)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_actual_champion_wound_completes_before_failure_symptoms(self):
        source=ingestion_battle(kind=IngestionKind.OTHER_POISON,target='minion1',wound=True,champion=True)
        step=first_exposure(source,ScriptedD10((10,10,10,1,1)),completion=True)
        self.assertIs(type(step.proof),PcIngestionCompletionProof)
        self.assertIsNone(step.state.pending_wound)
        self.assertEqual(step.state.npc_champions[0].actor_id,'minion1')
        self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.BURDENED))
        self.assertEqual(step.source.round_state,step.state.round_state)

    def test_real_paid_morr_receipt_preserves_exposure_conditions_on_patient(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn
        from towr.domain.faith_morr_falling_models import MorrFallingConditions
        source=patient_scene(enemy_count=1)
        fact=exposure(target='patient',anchor_actor_id='patient',kind=IngestionKind.OTHER_POISON)
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,)))
        before=finish_turn(paid_patient(source))
        step=first_exposure(source,ScriptedD10((10,)*12),before=before)
        self.assertIs(type(step.proof),PcIngestionProof)
        ledger=next(row for row in step.state.morr_protections if row.target_id=='patient')
        self.assertIs(type(ledger.entries[-1]),MorrFallingConditions)
        self.assertEqual(ledger.state,step.state.participant('patient').injury)
        self.assertTrue(ledger.state.conditions.has(Condition.BURDENED))

    def test_typed_paid_arrival_reference_resolves_existing_body_without_future_id(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        source=reinforcement_source()
        offer=source.battlefield.faith_context.miracle_offers[0]
        creature=replace(npc(),talents=(free_talent(TalentId.IRON_GUT),),endurance=4)
        spec=replace(offer.reinforcements[1],npc=creature)
        offer=replace(offer,reinforcements=(spec,))
        fact=exposure(target=None,anchor_actor_id='pc',phase=ToxinExposurePhase.AFTER_TURN,
            target_source=MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,True,'pc',offer.id,spec.id))
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fact,),
            faith_context=replace(source.battlefield.faith_context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        arrival=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actual=arrival.reinforcements[0].source.actor_id
        step=first_exposure(source,ScriptedD10((10,)*60),before=arrival)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,actual)
        self.assertEqual(proof.request.fact.target_source,fact.target_source)
        self.assertNotIn(actual,source.npc_activation_order)
        self.assertTrue(any(row.rule_id==IRON_GUT_RULE_ID for row in proof.request.avoidance_test.quality_modifiers))

    def test_same_event_symptom_is_one_stagger_but_independent_exposure_pays_again(self):
        from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        source=ingestion_battle(kind=IngestionKind.OTHER_POISON)
        symptom=FaithAilment('cause:first','gm:first',FaithAilmentKind.POISON,frozenset((Condition.STAGGERED,)))
        facts=(exposure('first',kind=IngestionKind.OTHER_POISON,failure_conditions=(Condition.STAGGERED,),acquired_ailment=symptom),
            exposure('second',kind=IngestionKind.OTHER_POISON,failure_conditions=(Condition.STAGGERED,)))
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=facts))
        result=run_pc_melee_scenario(source,ScriptedD10((10,)*80))
        prices=tuple(pc_melee_proof_event(row.proof) for row in result.steps
            if type(pc_melee_proof_event(row.proof)) is PcHazardStaggerProof)
        self.assertEqual(len(prices),2)
        self.assertEqual(len({row.hazard_id for row in prices}),2)
        self.assertEqual(result.state.faith_combat_steps,())
        self.assertEqual(pc_ailment_state(result.state,'pc1').ailments,(symptom,))

    def test_food_illness_immunity_records_no_test_action_wound_or_faith(self):
        from towr.domain.test_models import Skill
        source=ingestion_battle(kind=IngestionKind.FOOD_WATER_ILLNESS,acquired=True)
        # Immunity must not demand or roll a resistance profile it never uses.
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(
            replace(source.battlefield.toxin_exposures[0],avoidance_skill=Skill.SURVIVAL),)))
        step=first_exposure(source,ScriptedD10(()))
        proof=step.proof
        self.assertIs(type(proof),PcIngestionProof)
        self.assertTrue(proof.request.suppressed)
        self.assertIsNone(proof.test);self.assertIsNone(proof.result)
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertEqual(step.state.faith_combat_steps,())
        self.assertEqual(pc_ailment_state(step.state,'pc1').ailments,())
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,proof))).state,step.state)
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(step.state,proof)

    def test_actual_ingested_poison_and_alcohol_tests_are_glorious_for_each_side(self):
        for target in ('pc1','ally','minion1'):
            with self.subTest(target=target):
                source=ingestion_battle(target=target,all_sides=True)
                step=first_exposure(source,ScriptedD10((10,10,10,10,1,1,1,1)))
                proof=step.proof
                self.assertTrue(any(row.rule_id==IRON_GUT_RULE_ID and row.quality is TestQuality.GLORIOUS
                    for row in proof.request.avoidance_test.quality_modifiers))
                self.assertIsNone(proof.glorious)
                self.assertEqual(step.source.round_state,step.state.round_state)
                self.assertEqual(step.state.faith_combat_steps,())

    def test_actual_other_illness_acquires_once_without_fake_faith_or_source_rewrite(self):
        source=ingestion_battle(kind=IngestionKind.OTHER_ILLNESS,acquired=True)
        step=first_exposure(source,ScriptedD10((10,)*8),acquisition=True)
        self.assertEqual(pc_ailment_state(step.state,'pc1').ailments,(source.battlefield.toxin_exposures[0].acquired_ailment,))
        self.assertTrue(step.state.participant('pc1').injury.conditions.has(Condition.BURDENED))
        self.assertEqual(step.state.faith_combat_steps,())
        self.assertEqual(step.source.participant('pc1').injury,step.state.participant('pc1').injury)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)
        with self.assertRaises((ValueError,TypeError)):PcMeleeStep(step.state,step.proof)

    def test_profile_defeat_keeps_real_gm_outcome_without_an_invented_attacker(self):
        source=ingestion_battle(kind=IngestionKind.OTHER_POISON,target='minion1',wound=True)
        step=first_exposure(source,ScriptedD10((10,)*8))
        self.assertTrue(step.state.enemy('minion1').state.injury.defeated)
        self.assertIs(step.proof.npc_disposition,NpcDefeatDisposition.KNOCKED_OUT)
        self.assertEqual(step.source.round_state.active_turn.actor_id,'pc1')
        self.assertIn('minion1',step.state.round_state.excluded_turn_entity_ids)

    def test_before_and_after_turn_use_real_distinct_clock_boundaries(self):
        source=ingestion_battle(phase=ToxinExposurePhase.AFTER_TURN,immune=False)
        step=first_exposure(source,ScriptedD10((10,)*80))
        self.assertIsNone(step.source.round_state.active_turn)
        self.assertIn('pc1',step.source.round_state.completed_turn_entity_ids)
        self.assertEqual(step.source.round_state,step.state.round_state)

    def test_compiled_path_keeps_identical_proofs_rng_and_observations(self):
        self.assert_same(ingestion_battle(kind=IngestionKind.FOOD_WATER_ILLNESS,acquired=True))
