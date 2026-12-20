"""Actual paid Bitter Carthasis and GM symptom lifetimes, no full gate claim."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_world_prayers import initial as world_initial,miss_turn
from tests.integration.test_pc_morr_combat import Constant,finish_turn
from tests.unit.test_faith_ailment_prayers import ailment
from tests.support.faith_prayers import declined_prayer_effect
from towr.domain.condition_models import Condition
from towr.domain.faith_ailment_prayer_models import (
    FaithAilmentState,FaithPrayerComplication,BitterCarthasisResult,FaithAilmentKind,FaithBitterTreatmentFacts,
)
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary,FaithHealingMoment
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.pc_ailment_prayer_models import (
    PcBitterPrayerEffect,pc_ailment_state,pc_ailment_test_modifiers,pc_bitter_test_request,
)
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof,pc_prayer_current_period
from towr.domain.pc_hand_use_models import pc_actor_free_hands
from towr.domain.test_models import Skill
from towr.rules.test_resolution import resolve_test,KeepAllFailures,RerollAllFailures


def initial(*,role='pc',complication_counts=(),symptom_conditions=None,priest_conditions=frozenset(),near_miss=False,
        champion=False,npc_disposition=None):
    template,actor=world_initial(PrayerId.BITTER_CARTHASIS,role=role)
    base=template.source
    if champion:
        from towr.domain.resolution_models import TargetInjuryPolicy
        bank=base.npc_allies if role=='ally' else base.enemies
        replaced=tuple(replace(row.definition.generated_components,injury_policy=TargetInjuryPolicy.CHAMPION).participant(
            row.state.actor_id,side=row.state.side) if row.state.actor_id==actor else row for row in bank)
        base=replace(base,**({'npc_allies':replaced} if role=='ally' else {'enemies':replaced}),
            npc_defeat_decisions=tuple(row for row in base.npc_defeat_decisions if row.target_id!=actor))
    if near_miss:
        from towr.domain.pc_melee_models import PcFatePolicy,PcNearMissPolicy
        member=base.party[0]
        base=replace(base,party=(replace(member,fate_policy=PcFatePolicy.CONFIGURED,near_miss_policy=PcNearMissPolicy(1,0)),))
    target='minion1' if actor!='minion1' else 'pc'
    disease=ailment('actual:disease',FaithAilmentKind.DISEASE)
    poison=ailment('actual:poison')
    if symptom_conditions is not None:disease=replace(disease,conditions=symptom_conditions);poison=replace(poison,conditions=symptom_conditions)
    bodies=(FaithAilmentState(target,(disease,poison)),)
    if priest_conditions:
        bodies=(*bodies,FaithAilmentState(actor,(replace(ailment('actual:priest-illness'),conditions=priest_conditions),)))
    from towr.domain.minion_defeat_models import NpcDefeatDisposition
    context=replace(base.battlefield.faith_context,ailments=bodies,
        ailment_treatments=(FaithBitterTreatmentFacts('actual:treatment','gm:treatment',actor,target,
            (disease.id,poison.id),complication_counts,
            (npc_disposition or NpcDefeatDisposition.KILLED) if role!='pc' else None),))
    base=replace(base,battlefield=replace(base.battlefield,faith_context=context))
    before=prepare_pc_melee_state(base)
    return (miss_turn(before) if role=='enemy' else before),actor,target


def paid(before,actor,target,*,die=1):
    hand=pc_actor_free_hands(before,actor)[0]
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.BITTER_CARTHASIS,
        (target,),touch_hand=hand,ailment_ids=tuple(row.id for row in pc_ailment_state(before,target).ailments),
        bitter_treatment_id='actual:treatment'))
    source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
    prepared=pc_bitter_test_request(before,action)
    test=PrayerTestResult(prepared,resolve_test(prepared.test,Constant(die),decisions=RerollAllFailures()))
    treatment=before.source.battlefield.faith_context.ailment_treatments[0]
    result=BitterCarthasisResult(source,treatment.gm_confirmation_id,pc_ailment_state(before,target),
        pc_ailment_state(before,actor),tuple(row.id for row in pc_ailment_state(before,target).ailments),test,
        treatment.complication_for(test),
        period_id=pc_prayer_current_period(before))
    effect=PcBitterPrayerEffect(result,before.source.battlefield.faith_context.gm_confirmation_id)
    proof=declined_prayer_effect(action,effect)
    return PcMeleeStep(before,proof).state,proof


class PcAilmentPrayerTests(TestCase):
    def test_real_earlier_attack_stagger_is_retired_by_the_self_wound_before_dawn(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_drowned_prayer import Price
        from tests.integration.test_pc_morr_combat import start_attack,strike
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof,expected_pc_bitter_profile_ack
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_drowned_prayer_models import _ordinary_stagger_sources
        from towr.domain.condition_models import StaggerChoice
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        template,actor,target=initial(role='enemy',complication_counts=(0,),symptom_conditions=frozenset((Condition.STAGGERED,)),
            npc_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        scene=template.source;member=scene.party[0]
        target='patient'
        member=replace(member,pc=replace(member.pc,strength=1),target_priority=('minion1',target),
            defeat_decisions=(*member.defeat_decisions,replace(member.defeat_decisions[0],target_id=target)))
        priest=replace(scene.enemies[0].definition.generated_components,toughness=10).participant(actor)
        patient=replace(priest.definition.generated_components,talents=(),faith=None,talent_facts=None,
            weapon_skill=10,defence=6,agility=10,athletics=6).participant(target)
        context=scene.battlefield.faith_context
        context=replace(context,shallya_merciful_actor_ids=(),
            ailments=tuple(replace(row,actor_id=target) for row in context.ailments),
            ailment_treatments=(replace(context.ailment_treatments[0],target_id=target),),
            world=replace(context.world,actor_ids=(*context.world.actor_ids,target)))
        scene=replace(scene,party=(member,),enemies=(priest,patient),enemy_activation_order=(actor,target),
            battlefield=replace(scene.battlefield,faith_context=context))
        attacked=strike(start_attack(prepare_pc_melee_state(scene)))
        self.assertEqual(len(_ordinary_stagger_sources(attacked,actor)),1)
        before=finish_turn(attacked)
        transferred,paid_proof=paid(before,actor,target,die=10)
        request=pc_bitter_stagger_request(transferred)
        pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,
            resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.SUFFER_WOUND)))).state
        self.assertEqual(_ordinary_stagger_sources(pending,actor),())
        acked=PcMeleeStep(pending,expected_pc_bitter_profile_ack(pending)).state
        ended=finish_turn(acked)
        dawn=FaithHealingBoundary('actual:source-dawn','gm:dawn',pc_prayer_current_period(ended),'actual:nextday',FaithHealingMoment.DAWN)
        after=PcMeleeStep(ended,PcFaithHealingBoundaryProof(ended,dawn,
            ended.source.battlefield.faith_context.gm_confirmation_id)).state
        self.assertFalse(after.enemy(actor).state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.enemy(actor).state.injury.wounds,1)
        self.assertTrue(after.enemy(actor).state.injury.defeated)

    def test_actual_hand_preparation_drops_shield_then_paid_recover_retrieves_the_same_item(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_morr_combat import commit
        from tests.integration.test_pc_morr_equipment import next_priest_turn,reserve
        from towr.domain.pc_bitter_hand_models import prepare_pc_bitter_hands
        from towr.domain.pc_melee_models import PcShieldLoadout,PcShieldHandConflictPolicy,PcShieldRecoveryPolicy,PcWeaponHand
        from towr.domain.pc_melee_result_models import pc_melee_action_id,pc_melee_action_declaration,build_pc_melee_recover,PcRecoverProof
        from towr.domain.pc_shield_models import PcShieldLocation,complete_pc_shield_pickup
        from towr.domain.turn_models import CombatTurnStartRequest,CombatActionKind
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.rules.turn_resolution import start_combat_turn
        from towr.rules.recover_resolution import execute_recover_action
        template,actor,target=initial()
        scene=template.source;member=scene.party[0]
        shield=PcShieldLoadout(PcWeaponHand.RIGHT,PcShieldHandConflictPolicy.WEAPON_FIRST,PcShieldRecoveryPolicy.RESTORE_BEFORE_ATTACK)
        before=prepare_pc_melee_state(replace(scene,party=(replace(member,shield=shield),)))
        self.assertEqual(pc_actor_free_hands(before,actor),())
        started=commit(before,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(before,actor)+':start',before.round_state,actor)))
        ids=tuple(row.id for row in pc_ailment_state(started,target).ailments)
        preparation=prepare_pc_bitter_hands(started,actor,target,ids,WeaponGrip.RIGHT,treatment_id='actual:treatment')
        prepared=PcMeleeStep(started,preparation).state
        self.assertIs(prepared.participant(actor).shield.location,PcShieldLocation.DROPPED)
        self.assertIsNotNone(prepared.participant(actor).shield.ground)
        self.assertEqual(prepared.round_state,started.round_state)
        self.assertEqual(prepared.participant(actor).weapon_inventory.active,before.participant(actor).weapon_inventory.active)
        active,_=paid(prepared,actor,target)
        self.assertIs(active.participant(actor).shield.location,PcShieldLocation.DROPPED)
        ended=miss_turn(finish_turn(active))
        recovering=next_priest_turn(ended)
        self.assertIs(pc_melee_action_declaration(recovering).kind,CombatActionKind.RECOVER)
        recovering=reserve(recovering)
        request=build_pc_melee_recover(recovering)
        self.assertEqual(request.choice.object_interaction.object_id,actor+':shield')
        result=execute_recover_action(request,SequenceRandom(()))
        recovered=commit(recovering,PcRecoverProof(result,pc_shield_pickup=complete_pc_shield_pickup(recovering,result)))
        self.assertIs(recovered.participant(actor).shield.location,PcShieldLocation.HELD)
        self.assertEqual(recovered.participant(actor).shield.hand,PcWeaponHand.RIGHT)
        self.assertEqual(recovered.participant(actor).weapon_inventory.items,before.participant(actor).weapon_inventory.items)
        self.assertEqual(recovered.participant(actor).fate,before.participant(actor).fate)
        self.assertTrue(recovered.round_state.active_turn.action_slots[-1].executed)

    def test_actual_late_morr_ward_uses_the_nonlethal_self_defeat_source_without_restoring_hp(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_drowned_prayer import Price
        from tests.integration.test_pc_initial_morr_prayer import source as morr_source
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof,expected_pc_bitter_profile_ack
        from towr.domain.faith_morr_bitter_models import BitterNpcDefeatSource
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.condition_models import StaggerChoice
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        template,actor,target=initial(role='ally',complication_counts=(0,),symptom_conditions=frozenset((Condition.STAGGERED,)),
            priest_conditions=frozenset((Condition.STAGGERED,)),npc_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        scene=template.source;context=scene.battlefield.faith_context
        context=replace(context,consciousness=(*context.consciousness,FaithConsciousnessFact('gm:morr-awake','pc',True)))
        before=prepare_pc_melee_state(replace(scene,party=morr_source().party,
            battlefield=replace(scene.battlefield,faith_context=context)))
        transferred,paid_proof=paid(before,actor,target,die=10)
        request=pc_bitter_stagger_request(transferred)
        pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,
            resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.SUFFER_WOUND)))).state
        ack=expected_pc_bitter_profile_ack(pending)
        knocked=PcMeleeStep(pending,ack).state
        after_turn=finish_turn(knocked)
        ward=execute_pc_morr_prayer(build_pc_morr_prayer(after_turn,'pc',actor))
        protected=PcMeleeStep(after_turn,ward).state
        ledger=protected.morr_protections[0]
        self.assertIs(type(ledger.initial_profile_decision),BitterNpcDefeatSource)
        self.assertEqual(ledger.initial_profile_decision.ack,ack)
        self.assertEqual(ledger.initial_state,after_turn.enemy(actor).state.injury)
        self.assertEqual(ledger.state.wounds,1)
        self.assertTrue(ledger.state.defeated)
        self.assertFalse(ledger.dead)
        self.assertTrue(ledger.current_contact.active)
        self.assertEqual(ledger.pending_causes,())

    def test_real_morr_ward_uses_the_same_npc_self_wound_source_without_losing_health_or_mortal_cause(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_drowned_prayer import Price
        from tests.integration.test_pc_initial_morr_prayer import source as morr_source
        from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof,expected_pc_bitter_profile_ack
        from towr.domain.faith_morr_bitter_models import MorrBitterProfileWound
        from towr.domain.condition_models import StaggerChoice
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        template,actor,target=initial(role='ally',complication_counts=(0,),symptom_conditions=frozenset((Condition.STAGGERED,)),
            priest_conditions=frozenset((Condition.STAGGERED,)))
        scene=template.source
        context=replace(scene.battlefield.faith_context,consciousness=(*scene.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:morr-awake','pc',True)),creatures=(FaithCreatureFact('minion1',False),))
        scene=replace(scene,party=morr_source().party,player_side_activation_order=('pc','ally'),
            battlefield=replace(scene.battlefield,faith_context=context))
        before=prepare_pc_melee_state(scene)
        protected=PcMeleeStep(before,execute_pc_morr_prayer(build_pc_morr_prayer(before,'pc',actor))).state
        protected=finish_turn(protected)
        transferred,paid_proof=paid(protected,actor,target,die=10)
        request=pc_bitter_stagger_request(transferred)
        pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,
            resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.SUFFER_WOUND)))).state
        self.assertEqual(pending.enemy(actor).state.injury.wounds,1)
        self.assertEqual(pending.morr_protections[0].state,pending.enemy(actor).state.injury)
        self.assertFalse(pending.morr_protections[0].dead)
        self.assertEqual(len(pending.morr_protections[0].pending_causes),1)
        self.assertTrue(any(type(row) is MorrBitterProfileWound for row in pending.morr_protections[0].entries))
        after=PcMeleeStep(pending,expected_pc_bitter_profile_ack(pending)).state
        ledger=after.morr_protections[0]
        self.assertEqual(ledger.state,after.enemy(actor).state.injury)
        self.assertEqual(ledger.state.wounds,1)
        self.assertTrue(ledger.state.conditions.has(Condition.STAGGERED))
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertFalse(hasattr(after.enemy(actor).state,'fate'))
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)

    def test_selected_give_ground_pays_one_real_reactive_move_without_an_action_or_free_move(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_drowned_prayer import Price
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof,expected_pc_bitter_give_ground
        from towr.domain.condition_models import StaggerChoice
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        before,actor,target=initial(complication_counts=(0,),symptom_conditions=frozenset((Condition.STAGGERED,)),
            priest_conditions=frozenset((Condition.STAGGERED,)))
        transferred,paid_proof=paid(before,actor,target,die=10)
        request=pc_bitter_stagger_request(transferred)
        self.assertTrue(request.can_target_leave_zone)
        pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,
            resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.GIVE_GROUND)))).state
        move=expected_pc_bitter_give_ground(pending)
        self.assertIsNotNone(move)
        after=PcMeleeStep(pending,move).state
        self.assertNotEqual(after.battlefield.spatial.placement_for(actor).zone_id,
            before.battlefield.spatial.placement_for(actor).zone_id)
        self.assertIn(actor,after.battlefield.spatial.gave_ground_entity_ids)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,before.battlefield.spatial.free_move_used_entity_ids)
        self.assertEqual(after.round_state,pending.round_state)
        self.assertEqual(after.participant(actor).fate,before.participant(actor).fate)
        self.assertEqual(after.pending,())
        self.assertTrue(after.participant(actor).injury.conditions.has(Condition.STAGGERED))

    def test_actual_npc_profile_self_defeat_uses_the_declared_gm_result_without_self_attacker_or_fate(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_drowned_prayer import Price
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof,expected_pc_bitter_profile_ack
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        from towr.domain.pc_morr_observation_models import pc_npc_knockout_source
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.condition_models import StaggerChoice
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        for disposition in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                before,actor,target=initial(role='ally',complication_counts=(0,),symptom_conditions=frozenset((Condition.STAGGERED,)),
                    priest_conditions=frozenset((Condition.STAGGERED,)),npc_disposition=disposition)
                transferred,paid_proof=paid(before,actor,target,die=10)
                request=pc_bitter_stagger_request(transferred)
                pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,
                    resolve_stagger_impact(request,SequenceRandom(()),decisions=Price(StaggerChoice.SUFFER_WOUND)))).state
                self.assertEqual(pending.enemy(actor).state.injury.wounds,1)
                self.assertIsNone(_confirmed_death_source(pending.history,actor))
                ack=expected_pc_bitter_profile_ack(pending)
                after=PcMeleeStep(pending,ack).state
                self.assertTrue(after.enemy(actor).state.injury.defeated)
                self.assertEqual(_confirmed_death_source(after.history,actor) is not None,disposition is NpcDefeatDisposition.KILLED)
                self.assertEqual(pc_npc_knockout_source(after.history,actor) is not None,disposition is NpcDefeatDisposition.KNOCKED_OUT)
                from towr.domain.pc_faith_journal_models import _actual_profile_disposition
                from towr.domain.faith_morr_bitter_models import BitterNpcDefeatSource
                if disposition is NpcDefeatDisposition.KILLED:
                    with self.assertRaisesRegex(ValueError,'cannot resurrect'):_actual_profile_disposition(after,actor)
                else:
                    self.assertIs(type(_actual_profile_disposition(after,actor)),BitterNpcDefeatSource)
                self.assertFalse(hasattr(after.enemy(actor).state,'fate'))
                self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
                self.assertEqual(len(after.round_state.active_turn.action_slots),1)
                with self.assertRaisesRegex(ValueError,'knocked-out|confirmed dead'):
                    build_pc_prayer_action(after,actor,PrayerId.BITTER_CARTHASIS,(target,),touch_hand=pc_actor_free_hands(after,actor)[0],
                        ailment_ids=paid_proof.action.source_request.ailment_ids,bitter_treatment_id='actual:treatment')

    def test_actual_npc_champion_repeated_price_uses_table_wound_daily_registration_and_no_fate(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_drowned_prayer import Price
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof
        from towr.domain.pc_melee_result_models import build_pc_wound_completion,PcWoundCompletionProof
        from towr.domain.pc_npc_champion_models import npc_champion_body
        from towr.domain.condition_models import StaggerChoice
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        before,actor,target=initial(role='ally',champion=True,complication_counts=(0,),
            symptom_conditions=frozenset((Condition.STAGGERED,)),priest_conditions=frozenset((Condition.STAGGERED,)))
        transferred,paid_proof=paid(before,actor,target,die=10)
        request=pc_bitter_stagger_request(transferred)
        pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,
            resolve_stagger_impact(request,SequenceRandom((3,)),decisions=Price(StaggerChoice.SUFFER_WOUND)))).state
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
        after=commit(pending,PcWoundCompletionProof(completion,None))
        body=npc_champion_body(after,actor)
        self.assertEqual(body.injury.wounds[0].table_total,3)
        self.assertEqual(body.daily_wounds.wound_count,1)
        self.assertTrue(body.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(hasattr(body,'fate'))
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)

    def test_repeated_transfer_uses_actual_pc_wound_or_near_miss_and_retains_its_ongoing_cause(self):
        from tests.helpers import SequenceRandom
        from tests.integration.test_pc_drowned_prayer import Price
        from tests.integration.test_pc_morr_combat import commit
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof
        from towr.domain.pc_melee_result_models import build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline
        from towr.domain.condition_models import StaggerChoice
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        for near in (False,True):
            with self.subTest(near_miss=near):
                before,actor,target=initial(complication_counts=(0,),symptom_conditions=frozenset((Condition.STAGGERED,)),
                    priest_conditions=frozenset((Condition.STAGGERED,)),near_miss=near)
                transferred,paid_proof=paid(before,actor,target,die=10)
                request=pc_bitter_stagger_request(transferred)
                price=resolve_stagger_impact(request,SequenceRandom((3,)),decisions=Price(StaggerChoice.SUFFER_WOUND))
                pending=PcMeleeStep(transferred,PcBitterStaggerProof(transferred,paid_proof.id,request,price)).state
                self.assertIsNotNone(pending.pending_wound)
                actual=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
                decline=None if near else PcFateDecline(actor,pending.pending_wound.request_id,'wound',pending.source.participant(actor).fate_policy)
                after=commit(pending,PcWoundCompletionProof(actual,decline))
                self.assertEqual(len(after.participant(actor).injury.wounds),0 if near else 1)
                self.assertEqual(after.participant(actor).daily_wounds.wound_count,0 if near else 1)
                self.assertTrue(after.participant(actor).injury.conditions.has(Condition.STAGGERED))
                self.assertEqual(after.participant(actor).fate.rating,before.participant(actor).fate.rating-int(near))
                self.assertEqual(len(after.round_state.active_turn.action_slots),1)

    def test_two_simultaneous_staggered_symptoms_have_one_actual_application_and_no_extra_action(self):
        from tests.helpers import SequenceRandom
        from towr.domain.pc_bitter_stagger_models import pc_bitter_stagger_request,PcBitterStaggerProof,pc_pending_bitter_stagger
        from towr.domain.condition_models import StaggerOutcome
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        before,actor,target=initial(complication_counts=(0,),symptom_conditions=frozenset((Condition.STAGGERED,)))
        transferred,paid_proof=paid(before,actor,target,die=10)
        self.assertFalse(transferred.participant(actor).injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(len(pc_ailment_state(transferred,actor).transferred),2)
        self.assertIsNotNone(pc_pending_bitter_stagger(transferred))
        with self.assertRaisesRegex(ValueError,'Bitter Staggered application'):
            finish_turn(transferred)
        request=pc_bitter_stagger_request(transferred)
        proof=PcBitterStaggerProof(transferred,paid_proof.id,request,resolve_stagger_impact(request,SequenceRandom(())))
        active=PcMeleeStep(transferred,proof).state
        self.assertIs(proof.result.stagger.outcome,StaggerOutcome.CONDITION_ADDED)
        self.assertTrue(active.participant(actor).injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(active.participant(actor).injury.wounds,())
        self.assertIsNone(pc_pending_bitter_stagger(active))
        self.assertEqual(active.round_state,transferred.round_state)
        self.assertEqual(len(active.round_state.active_turn.action_slots),1)
        self.assertEqual(active.participant(actor).fate,before.participant(actor).fate)
        with self.assertRaises(ValueError):PcMeleeStep(active,proof)

    def test_paid_cure_uses_real_slot_endurance_and_current_symptoms_for_three_roles(self):
        for role in ('pc','ally','enemy'):
            with self.subTest(role=role):
                before,actor,target=initial(role=role)
                from towr.domain.pc_actor_models import pc_actor_injury
                self.assertTrue(pc_actor_injury(before,target).conditions.has(Condition.DRAINED))
                self.assertEqual(sum(row.amount for row in pc_ailment_test_modifiers(before,target,Skill.ENDURANCE)),-2)
                after,proof=paid(before,actor,target)
                self.assertEqual(pc_ailment_state(after,target).ailments,())
                self.assertFalse(pc_actor_injury(after,target).conditions.has(Condition.DRAINED))
                self.assertEqual(pc_ailment_test_modifiers(after,target,Skill.ENDURANCE),())
                self.assertTrue(after.round_state.active_turn.action_slots[-1].executed)
                self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
                self.assertEqual(after.participant('pc').daily_wounds,before.participant('pc').daily_wounds)
                self.assertEqual(after.participant('pc').weapon_inventory,before.participant('pc').weapon_inventory)
                self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))
                with self.assertRaises(ValueError):PcMeleeStep(after,proof)
                with self.assertRaisesRegex(ValueError,'owning GM scene'):
                    PcPrayerEffectProof(proof.action,replace(proof.effect,gm_scene_confirmation_id='gm:foreign'))

    def test_zero_complication_transfers_all_symptoms_until_actual_dawn_not_night(self):
        before,actor,target=initial(complication_counts=(0,))
        active,proof=paid(before,actor,target,die=10)
        self.assertEqual(proof.effect.result.test.test.effective_successes,0)
        self.assertEqual(len(pc_ailment_state(active,actor).transferred),2)
        self.assertEqual(len(pc_ailment_state(active,target).ailments),2)
        self.assertTrue(active.participant(actor).injury.conditions.has(Condition.DRAINED))
        self.assertEqual(sum(row.amount for row in pc_ailment_test_modifiers(active,actor,Skill.ENDURANCE)),-2)
        ended=finish_turn(active)
        night=FaithHealingBoundary('actual:night','gm:night',pc_prayer_current_period(ended),'actual:nightperiod',FaithHealingMoment.NIGHT)
        slept=PcMeleeStep(ended,PcFaithHealingBoundaryProof(ended,night,
            ended.source.battlefield.faith_context.gm_confirmation_id)).state
        self.assertTrue(slept.participant(actor).injury.conditions.has(Condition.DRAINED))
        dawn=FaithHealingBoundary('actual:dawn','gm:dawn',pc_prayer_current_period(slept),'actual:day2',FaithHealingMoment.DAWN)
        dawned=PcMeleeStep(slept,PcFaithHealingBoundaryProof(slept,dawn,
            slept.source.battlefield.faith_context.gm_confirmation_id)).state
        self.assertEqual(pc_ailment_state(dawned,actor).transferred,())
        self.assertFalse(dawned.participant(actor).injury.conditions.has(Condition.DRAINED))
        self.assertTrue(dawned.enemy(target).state.injury.conditions.has(Condition.DRAINED))
        self.assertEqual(dawned.participant(actor).fate,ended.participant(actor).fate)
        self.assertEqual(dawned.participant(actor).daily_wounds,ended.participant(actor).daily_wounds)
        self.assertEqual(dawned.round_state,ended.round_state)
