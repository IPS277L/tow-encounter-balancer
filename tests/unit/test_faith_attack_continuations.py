"""Faith follows actual unarmed Attacks and non-Attack accepted Wound sources."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_ulric_favour import observance,profile_wound,character_wound,prepare
from tests.unit.test_k1_hazard_resolution import exposure,avoidance_test
from towr.domain.attack_models import AttackRequest,ConditionImpactSpec,DamageImpactSpec,DamageProfile,ResilienceProfile
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_attack_source_models import FaithMeleeAttackWitness,FaithWeaponAttackWitness
from towr.domain.faith_ulric_favour_models import (UlricFavourLedger,UlricAttackReceipt,
    UlricWoundEvent,ULRIC_NEXT_MELEE_RULE_ID,prepare_ulric_attack)
from towr.domain.injury_models import ProfileInjuryState,CharacterInjuryState
from towr.domain.pc_ulric_favour_models import _ulric_wounds
from towr.domain.pc_weapon_area_models import (PcWeaponHazardRequest,PcWeaponHazardProof,
    PcWeaponHazardCompletionProof,weapon_hazard_resolution_request)
from towr.domain.resolution_models import KernelAttackRequest,TargetInjuryPolicy
from towr.domain.test_models import Skill,TestRequest,TestProfile,TestQuality
from towr.domain.weapon_impact_preparation import UNARMED_IMPACT_RULE_ID
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.kernel import resolve_kernel_attack
from towr.rules.test_resolution import RerollAllFailures


def unarmed(*,drained=False,hit=True):
    owner=observance()
    wound=profile_wound(owner)
    ledger=UlricFavourLedger(owner,(wound,))
    prepared=prepare_ulric_attack(ledger,owner,None,Skill.MELEE,
        TestRequest('actual:unarmed:test',TestProfile(1,5)),
        ConditionState((Condition.DRAINED,)) if drained else ConditionState())
    request=KernelAttackRequest('actual:unarmed:kernel','foe',
        AttackRequest('actual:unarmed:attack',prepared.test,None,
            ConditionImpactSpec(Condition.STAGGERED,UNARMED_IMPACT_RULE_ID),True,False),
        TargetInjuryPolicy.BRUTE,ProfileInjuryState(0,3),False,False,physical_attack=True)
    result=resolve_kernel_attack(request,SequenceRandom((1,) if hit else (10,10)),decisions=RerollAllFailures())
    return ledger,prepared,FaithMeleeAttackWitness(owner.source.battle_id,owner.source.actor_id,None,request,result)


class FaithAttackContinuationTests(TestCase):
    def test_actual_deferred_wound_hit_still_consumes_ulric_without_granting_original_target_wound(self):
        class Defer(RerollAllFailures):
            def defer_character_wound(self,*,request):return True
        owner=observance()
        ledger=UlricFavourLedger(owner,(profile_wound(owner),))
        prepared=prepare(ledger)
        request=KernelAttackRequest('deferred:kernel','victim',
            AttackRequest('deferred:attack',prepared.test,None,
                DamageImpactSpec(DamageProfile(10),ResilienceProfile(3)),True,False),
            TargetInjuryPolicy.PLAYER,CharacterInjuryState(),False,False,physical_attack=True)
        result=resolve_kernel_attack(request,SequenceRandom((1,)),decisions=Defer())
        self.assertIsNotNone(result.deferred_character_wound)
        self.assertIsNone(result.character_wound)
        witness=FaithMeleeAttackWitness(owner.source.battle_id,owner.source.actor_id,prepared.use,request,result)
        weapon_witness=FaithWeaponAttackWitness(witness.battle_id,witness.use,Skill.MELEE,request,result)
        self.assertEqual(weapon_witness.resolution,witness.resolution)
        receipt=UlricAttackReceipt(prepared,witness)
        self.assertEqual(replace(ledger,events=(*ledger.events,receipt)).pending_wounds,())

    def test_paid_hammer_first_hit_consumes_on_actual_immediate_bash_strike(self):
        from tests.support.pc_bash_scenarios import npc_source
        from tests.unit.test_pc_prayer_action import description
        from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike,Constant
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.faith_hammer_trigger_models import HAMMER_FIRST_HIT_RULE_ID
        from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
        from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_melee_result_models import (prepare_pc_melee_state,PcMeleeStep,
            pc_melee_round_participants,build_pc_melee_recover,PcRecoverProof)
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_hammer_prayer_models import pc_hammer_prayer_bank
        from towr.domain.pc_bash_attack_models import expected_bash_decision,build_pc_bash_strike
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.domain.weapon_catalog import WeaponKind
        from towr.rules.turn_resolution import advance_combat_round
        from towr.engine.pc_free_strike_execution import execute_immediate_strike
        from towr.engine.pc_melee_runner import _Decisions
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.rules.recover_resolution import execute_recover_action
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        base=npc_source()
        faith_source=description(PrayerId.HAMMER_OF_SIGMAR)
        priest=faith_source.party[0]
        member=replace(base.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT)
        creature=base.enemies[0].definition.generated_components
        creature=replace(creature,talents=(*creature.talents,*priest.talents),faith=priest.faith,
            talent_facts=priest.talent_facts,endurance=4,
            weapons=(creature.weapons[0],replace(creature.weapons[1],kind=WeaponKind.WARHAMMER)))
        context=replace(faith_source.battlefield.faith_context,consciousness=(
            FaithConsciousnessFact('gm:npc-awake','minion1',True),))
        source=replace(base,party=(member,),enemies=(creature.participant('minion1'),),max_rounds=2,
            battlefield=replace(faith_source.battlefield,faith_context=context),
            facts=replace(base.facts,can_leave_zone=True))
        before=prepare_pc_melee_state(source)
        before=strike(start_attack(before),attacker_value=10)
        while before.pending:before=commit(before,resolve_pending_pc_step(before,Constant(1),_Decisions()))
        before=finish_turn(before)
        hammer=next(item.id for item in before.enemy('minion1').state.weapon_inventory.items
            if item.kind is WeaponKind.WARHAMMER)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'minion1',PrayerId.HAMMER_OF_SIGMAR,(hammer,)))
        paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        state=PcMeleeStep(before,PcPrayerEffectProof(action,FaithWeaponPrayerSource(paid,paid.activation.weapon_use))).state
        state=finish_turn(state)
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(state.source.id+':r1:advance',state.round_state,
            pc_melee_round_participants(state))))
        state=start_attack(state)
        state=commit(state,PcRecoverProof(execute_recover_action(build_pc_melee_recover(state),Constant(1))))
        state=strike(start_attack(finish_turn(state)))
        self.assertEqual(pc_hammer_prayer_bank(state).pending_ids,(paid.activation.instance_id,))
        decision=expected_bash_decision(state)
        self.assertIsNotNone(decision)
        state=commit(state,decision)
        request,protection=build_pc_bash_strike(state)
        effects=request.kernel_request.attack.secondary_effects
        self.assertEqual(sum(row.rule_id==HAMMER_FIRST_HIT_RULE_ID for row in effects),1)
        proof=execute_immediate_strike(state,request,protection,Constant(1),_Decisions())
        after=commit(state,proof)
        self.assertEqual(pc_hammer_prayer_bank(after).pending_ids,())
        self.assertEqual(pc_hammer_prayer_bank(after).consumed_ids,(paid.activation.instance_id,))
        self.assertEqual(after.round_state,state.round_state)
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.ABLAZE))

    def test_unarmed_melee_gets_actual_glorious_and_consumes_pending_without_damage(self):
        ledger,prepared,witness=unarmed()
        self.assertIs(witness.resolution.attack.attacker_test.trace.quality,TestQuality.GLORIOUS)
        self.assertIsNotNone(witness.resolution.stagger)
        self.assertIsNone(witness.resolution.profile_wound)
        receipt=UlricAttackReceipt(prepared,witness)
        after=replace(ledger,events=(*ledger.events,receipt))
        self.assertEqual(after.consumed_wound_ids,('wound',))
        self.assertEqual(after.pending_wounds,())
        with self.assertRaises((TypeError,ValueError)):
            FaithWeaponAttackWitness(witness.battle_id,None,Skill.MELEE,witness.request,witness.resolution)

    def test_unarmed_miss_and_drained_each_consume_the_actual_next_melee_once(self):
        for drained,hit in ((False,False),(True,True)):
            with self.subTest(drained=drained,hit=hit):
                ledger,prepared,witness=unarmed(drained=drained,hit=hit)
                self.assertEqual(bool(prepared.test.quality_modifiers),not drained)
                receipt=UlricAttackReceipt(prepared,witness)
                after=replace(ledger,events=(*ledger.events,receipt))
                self.assertEqual(after.pending_wounds,())
                with self.assertRaises((TypeError,ValueError)):
                    replace(after,events=(*after.events,receipt))

    def test_unarmed_cannot_borrow_actor_result_physical_flag_or_nonmelee_preparation(self):
        _,prepared,witness=unarmed()
        with self.assertRaisesRegex(ValueError,'another actor'):
            UlricAttackReceipt(prepared,replace(witness,actor_id='other'))
        with self.assertRaises((TypeError,ValueError)):
            replace(witness,request=replace(witness.request,physical_attack=False))
        for skill in (Skill.BRAWN,Skill.SHOOTING):
            with self.subTest(skill=skill),self.assertRaises((TypeError,ValueError)):
                replace(prepared,skill=skill)
        forged=deepcopy(witness)
        object.__setattr__(forged.resolution.attack.attacker_test.trace,'successes',99)
        with self.assertRaises((TypeError,ValueError)):replace(forged)

    def test_actual_nonattack_hazard_profile_wound_retains_complete_request_and_target(self):
        owner=observance('npc')
        source=exposure(rating=2)
        test=avoidance_test(source,[10])
        body=ProfileInjuryState(0,4)
        request=PcWeaponHazardRequest('actual:hazard','actual:fire','npc',source,
            TestRequest(source.test_id,TestProfile(1,5)),body,body,TargetInjuryPolicy.BRUTE)
        result=resolve_hazard(weapon_hazard_resolution_request(request,test),SequenceRandom(()))
        wound,original=_ulric_wounds(None,PcWeaponHazardProof(request,test,result))[0]
        event=UlricWoundEvent(owner,wound,original)
        self.assertEqual(event.profile_request.base_wounds,2)
        self.assertTrue(event.grants_pending)
        self.assertEqual(event.profile_request.target_id,'npc')
        self.assertEqual(len(UlricFavourLedger(owner,(event,)).pending_wounds),1)
        with self.assertRaises((TypeError,ValueError)):
            UlricWoundEvent(owner,replace(wound,wounds_inflicted=3),original)

    def test_secondary_nonattack_stagger_wounds_use_original_full_impact(self):
        from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
        from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
        from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof
        from towr.domain.resolution_models import StaggerImpactRequest
        from towr.rules.stagger_impact_resolution import resolve_stagger_impact
        owner=observance('npc')
        body=ProfileInjuryState(0,4,conditions=ConditionState((Condition.STAGGERED,Condition.PRONE)))
        request=StaggerImpactRequest('actual:secondary','npc',TargetInjuryPolicy.BRUTE,body,False,False)
        result=resolve_stagger_impact(request,SequenceRandom(()))
        for kind in (PcWarpedFormTargetProof,PcBlunderbussTargetProof,PcCleavingTargetProof):
            with self.subTest(kind=kind.__name__):
                wound,source=_ulric_wounds(None,kind('actual:producer',request,result))[0]
                event=UlricWoundEvent(owner,wound,source)
                self.assertEqual(event.wound_id,'actual:secondary:wound')
                self.assertTrue(event.grants_pending)
                self.assertEqual(source.state.conditions,result.stagger.state)

    def test_character_hazard_ack_exposes_same_accepted_wound_not_another_roll(self):
        from towr.domain.resolution_models import HazardResolutionRequest
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleCompletionRequest
        from towr.domain.infection_models import DailyWoundState
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        from towr.rules.hazard_resolution import apply_hazard_character_wound_completion
        owner=observance()
        exposure_source=exposure(rating=1)
        test=avoidance_test(exposure_source,[10])
        result=resolve_hazard(HazardResolutionRequest('hazard','pc',exposure_source,test,
            TargetInjuryPolicy.PLAYER,CharacterInjuryState()),SequenceRandom((1,)))
        completion=complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest(
            'complete',result.pending_character_wound,result.state,DailyWoundState('day','pc'),'register'))
        # Completion is shared by the generic Wound and Hazard ACK owners;
        # the bridge retains that exact semantic Wound identity.
        ack=PcWeaponHazardCompletionProof('hazard',completion,apply_hazard_character_wound_completion(result,completion))
        wound,request=_ulric_wounds(None,ack)[0]
        self.assertIs(wound,completion)
        self.assertIsNone(request)
        self.assertEqual(UlricWoundEvent(owner,wound).wound_id,'hazard:wound')
