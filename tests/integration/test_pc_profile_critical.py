"""Genuine ailment transfer and numeric-body Critical end phases."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import Constant,commit,start_attack,strike
from tests.integration.test_pc_world_prayers import initial as world_initial
from tests.unit.test_faith_ailment_prayers import ailment
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import FaithAilmentState,FaithBitterTreatmentFacts
from towr.domain.faith_catalog import PrayerId
from towr.domain.injury_models import ProfileInjuryState,ProfileCriticalDeathCause
from towr.domain.pc_melee_result_models import (
    prepare_pc_melee_state,PcMeleeStep,PcAttackerStaggerProof,pc_melee_action_id,
    pc_melee_round_participants,validate_pc_melee_state_source,
)
from towr.domain.pc_prayer_intent_models import PcFaithPrayerChoice
from towr.domain.turn_models import CombatTurnStartRequest,CombatRoundAdvanceRequest
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.engine.pc_melee_runner import _Decisions,complete_pc_melee_step
from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
from towr.engine.pc_turn_completion import resolve_pc_turn_end
from towr.rules.test_resolution import KeepAllFailures
from towr.rules.turn_resolution import start_combat_turn,advance_combat_round


def missed_turn(state):
    attacked=strike(start_attack(state),attacker_value=10)
    for pending in attacked.pending:attacked=commit(attacked,PcAttackerStaggerProof(pending))
    return complete_pc_melee_step(attacked,resolve_pc_turn_end(attacked,Constant(1),_Decisions())).state


class PcProfileCriticalTests(TestCase):
    def test_actual_water_critical_on_mounted_body_uses_its_own_test_once_before_rider_end(self):
        from tests.unit.test_pc_mount_companion_owner import source as mounted_source
        from towr.domain.water_scene_models import (
            WaterScene,WaterZoneFact,WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency,
        )
        from towr.domain.test_models import Skill
        from towr.domain.pc_profile_critical_models import expected_mounted_profile_critical
        from towr.engine.pc_priority_reactions import _resolve_mounted_critical_reaction
        from towr.engine.pc_water_execution import resolve_pc_water_hazard
        source=mounted_source()
        source=replace(source,party=tuple(replace(member,pc=replace(member.pc,toughness=1,endurance=6))
            for member in source.party),enemies=(replace(source.enemies[0].definition.generated_components,
                endurance=4).participant('minion1'),))
        water=WaterScene((WaterZoneFact('flood','gm:flood','arena:zone:0',True),),hazards=(
            WaterHazardFact('critical:water','gm:critical:water','arena:zone:0',WaterHazardKind.OTHER_WATER,
                WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.END_OWN_TURN,
                Skill.ENDURANCE,1,False,(Condition.CRITICALLY_INJURED,)),))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        attacked=strike(start_attack(prepare_pc_melee_state(source)),attacker_value=10)
        for pending in attacked.pending:attacked=commit(attacked,PcAttackerStaggerProof(pending))
        state=attacked
        for _ in range(2):
            hazard=resolve_pc_water_hazard(state,Constant(10),_Decisions())
            self.assertIsNotNone(hazard)
            state=complete_pc_melee_step(state,hazard).state
        self.assertIsNone(resolve_pc_water_hazard(state,Constant(10),_Decisions()))
        request=expected_mounted_profile_critical(state)
        self.assertIsNotNone(request)
        mount_id=request.actor_id
        original=state.companions[0].snapshot.state.injury
        self.assertEqual(original.wounds,0)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(state,resolve_pc_turn_end(state,Constant(1),_Decisions()))
        proof=_resolve_mounted_critical_reaction(state,Constant(10),_Decisions())
        actual=complete_pc_melee_step(state,proof).state
        self.assertIsNone(expected_mounted_profile_critical(actual))
        self.assertTrue(actual.companions[0].snapshot.state.injury.conditions.has(Condition.DEFENCELESS))
        self.assertEqual(actual.companions[0].snapshot.state.injury.wounds,0)
        self.assertEqual(actual.round_state,state.round_state)
        from towr.domain.pc_companion_effect_models import companion_profile
        profile=companion_profile(actual,mount_id)
        self.assertEqual(proof.request.endurance_test.profile.base_dice,profile.characteristic_for_skill(Skill.ENDURANCE))
        self.assertEqual(proof.request.endurance_test.profile.threshold,profile.skill_rating(Skill.ENDURANCE))
        self.assertNotEqual(proof.request.endurance_test.profile.base_dice,actual.source.participant('pc1').pc.toughness)
        self.assertFalse(hasattr(actual.companions[0],'fate'))
        from towr.domain.pc_mount_models import expected_pc_dismount
        dismount=expected_pc_dismount(actual)
        self.assertIsNotNone(dismount)
        on_foot=complete_pc_melee_step(actual,dismount).state
        self.assertFalse(on_foot.mounts[0].mounted)
        ended=complete_pc_melee_step(on_foot,resolve_pc_turn_end(on_foot,Constant(1),_Decisions())).state
        self.assertIsNone(ended.round_state.active_turn)
        validate_pc_melee_state_source(ended)
        self.assertEqual(replace(ended),ended)
        with self.assertRaises((TypeError,ValueError)):complete_pc_melee_step(actual,proof)

    def test_paid_bitter_transfers_critical_then_two_actual_endurance_failures_kill_without_wound(self):
        template,actor=world_initial(PrayerId.BITTER_CARTHASIS,role='enemy')
        source=template.source
        symptom=replace(ailment('actual:critical'),conditions=frozenset((Condition.CRITICALLY_INJURED,)),penalties=())
        context=replace(source.battlefield.faith_context,ailments=(FaithAilmentState('pc',(symptom,)),),
            ailment_treatments=(FaithBitterTreatmentFacts('critical:treatment','gm:critical:treatment',actor,'pc',
                (symptom.id,),(0,)),),shallya_merciful_actor_ids=())
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context))
        before=missed_turn(prepare_pc_melee_state(source))
        proof=execute_pc_prayer_choice(before,PcFaithPrayerChoice(actor,PrayerId.BITTER_CARTHASIS,('pc',),
            touch_hand=WeaponGrip.RIGHT,ailment_ids=(symptom.id,),bitter_treatment_id='critical:treatment'),
            Constant(10),KeepAllFailures())
        transferred=PcMeleeStep(before,proof).state
        from towr.domain.pc_profile_critical_models import pc_critical_end_required
        self.assertTrue(pc_critical_end_required(transferred))
        self.assertIs(type(transferred.enemy(actor).state.injury),ProfileInjuryState)
        self.assertTrue(transferred.enemy(actor).state.injury.conditions.has(Condition.CRITICALLY_INJURED))
        # A failed cure with the declared GM Complication transfers symptoms;
        # it does not invent a successful removal from the original patient.
        self.assertTrue(transferred.participant('pc').injury.conditions.has(Condition.CRITICALLY_INJURED))
        first=resolve_pc_turn_end(transferred,Constant(10),_Decisions())
        self.assertIsNone(first.critical.fate_decline)
        impaired=complete_pc_melee_step(transferred,first).state
        self.assertFalse(pc_critical_end_required(impaired))
        self.assertTrue(impaired.enemy(actor).state.injury.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(impaired.enemy(actor).state.injury.defeated)
        advanced=commit(impaired,advance_combat_round(CombatRoundAdvanceRequest(
            source.id+':r1:advance',impaired.round_state,pc_melee_round_participants(impaired))))
        ready=missed_turn(advanced)
        active=commit(ready,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(ready,actor)+':start',ready.round_state,actor)))
        death=resolve_pc_turn_end(active,Constant(10),_Decisions())
        after=complete_pc_melee_step(active,death).state
        injury=after.enemy(actor).state.injury
        self.assertTrue(injury.defeated)
        self.assertEqual(injury.wounds,0)
        self.assertIs(type(injury.defeat_cause),ProfileCriticalDeathCause)
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        self.assertEqual(_confirmed_death_source(after.history,actor),injury.defeat_cause.source_id)
        self.assertIsNone(death.critical.fate_decline)
        validate_pc_melee_state_source(after)
        self.assertEqual(replace(after),after)
        with self.assertRaises((TypeError,ValueError)):complete_pc_melee_step(after,death)
        forged=deepcopy(death);object.__setattr__(forged.critical.result,'state',active.enemy(actor).state.injury)
        with self.assertRaises((TypeError,ValueError)):complete_pc_melee_step(active,forged)

    def test_initial_generated_endurance_then_paid_morr_defers_actual_direct_death_until_contact_loss(self):
        from tests.integration.test_pc_initial_morr_prayer import source as morr_source
        from tests.integration.test_pc_faith_journal import judgement
        from towr.domain.faith_observance_models import FaithObservanceKind
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.faith_scene_models import FaithCreatureFact
        source=morr_source()
        creature=replace(source.enemies[0].definition.generated_components,endurance=4)
        npc=creature.participant('minion1')
        symptom=replace(ailment('initial:critical'),conditions=frozenset((Condition.CRITICALLY_INJURED,
            Condition.DEFENCELESS)),penalties=())
        context=replace(source.battlefield.faith_context,ailments=(FaithAilmentState('minion1',(symptom,)),),
            creatures=(FaithCreatureFact('minion1',False),FaithCreatureFact('minion2',False)))
        member=source.party[0]
        member=replace(member,target_priority=('minion1','minion2'),defeat_decisions=(
            *member.defeat_decisions,replace(member.defeat_decisions[0],target_id='minion2')))
        source=replace(source,party=(member,),enemies=(npc,creature.participant('minion2')),
            enemy_activation_order=('minion1','minion2'),max_rounds=2,
            battlefield=replace(source.battlefield,faith_context=context))
        initial=prepare_pc_melee_state(source)
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','minion1'))
        protected=PcMeleeStep(initial,paid).state
        ended=complete_pc_melee_step(protected,resolve_pc_turn_end(protected,Constant(1),_Decisions())).state
        active=commit(ended,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(ended,'minion1')+':start',ended.round_state,'minion1')))
        proof=resolve_pc_turn_end(active,Constant(10),_Decisions())
        kept=complete_pc_melee_step(active,proof).state
        self.assertTrue(kept.enemy('minion1').state.injury.defeated)
        self.assertEqual(kept.enemy('minion1').state.injury.wounds,0)
        ledger=kept.morr_protections[0]
        self.assertFalse(ledger.dead)
        self.assertFalse(ledger.body_destroyed)
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertEqual(replace(kept),kept)
        from towr.domain.pc_actor_models import pc_active_actor_ids,pc_combatant_actor_ids
        self.assertIn('minion1',pc_active_actor_ids(kept))
        self.assertNotIn('minion1',pc_combatant_actor_ids(kept))
        self.assertEqual(tuple(row.state.actor_id for row in kept.live_enemies),('minion2',))
        other_ended=missed_turn(kept)
        advanced=commit(other_ended,advance_combat_round(CombatRoundAdvanceRequest(
            source.id+':r1:advance',other_ended.round_state,pc_melee_round_participants(other_ended))))
        self.assertIn('minion1',tuple(row.entity_id for row in advanced.round_state.participants))
        priest=commit(advanced,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(advanced,'pc')+':start',advanced.round_state,'pc')))
        from towr.engine.pc_faith_actions import resolve_pc_faith_action
        from towr.domain.pc_faith_vigil_models import PcFaithVigilProof
        vigil=resolve_pc_faith_action(priest,Constant(1),None)
        self.assertIs(type(vigil),PcFaithVigilProof)
        priest=PcMeleeStep(priest,vigil).state
        ended=complete_pc_melee_step(priest,resolve_pc_turn_end(priest,Constant(1),_Decisions())).state
        active=commit(ended,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(ended,'minion1')+':start',ended.round_state,'minion1')))
        repeated=resolve_pc_turn_end(active,Constant(1),_Decisions())
        continued=complete_pc_melee_step(active,repeated).state
        self.assertEqual(repeated.result.completed_turn.action_slots,())
        self.assertIsNotNone(repeated.critical)
        self.assertTrue(repeated.critical.result.test.succeeded)
        self.assertFalse(continued.morr_protections[0].dead)
        self.assertEqual(len(continued.morr_protections[0].pending_causes),1)
        self.assertEqual(continued.enemy('minion1').state.injury.wounds,0)
        released=PcMeleeStep(continued,judgement(continued,FaithObservanceKind.BREACH)).state
        self.assertTrue(released.morr_protections[0].dead)
        self.assertEqual(released.enemy('minion1').state.injury,continued.enemy('minion1').state.injury)
        self.assertNotIn('minion1',pc_active_actor_ids(released))
        validate_pc_melee_state_source(released)
