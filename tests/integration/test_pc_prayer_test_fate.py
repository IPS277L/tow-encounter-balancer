"""Actual Prayer payments, Glorious Tests, world/body effects and PC banks."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_ailment_prayers import initial as bitter_initial,paid as bitter_paid
from tests.integration.test_pc_morr_combat import Constant,finish_turn,start_attack,strike,commit
from tests.integration.test_pc_world_prayers import initial as world_initial,miss_turn
from tests.unit.test_pc_prayer_action import description
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_prayer_test_fate_models import pc_prayer_post_payment_view
from towr.domain.test_models import Skill
from towr.engine.pc_prayer_test_execution import resolve_pc_prayer_test
from towr.rules.test_resolution import KeepAllFailures,resolve_test


def configured(scene,skills=(Skill.WILLPOWER,)):
    member=scene.party[0]
    member=replace(member,pc=replace(member.pc,reason=3,willpower=5),
        fate_policy=PcFatePolicy.CONFIGURED,glorious_policy=PcGloriousPolicy(skills,0,0))
    return prepare_pc_melee_state(replace(scene,party=(member,)))


def glorious(action,prepared):
    return resolve_pc_prayer_test(pc_prayer_post_payment_view(action),prepared,
        SequenceRandom((10,10,10,1,1,1)),KeepAllFailures())


class PcPrayerTestFateIntegrationTests(TestCase):
    def assert_paid_once(self,before,after,proof,actor='pc'):
        self.assertEqual(after.participant(actor).fate.remaining_spends,
            before.participant(actor).fate.remaining_spends-1)
        self.assertEqual(after.participant(actor).fate.rating,before.participant(actor).fate.rating)
        self.assertEqual(len(after.participant(actor).fate.spends),len(before.participant(actor).fate.spends)+1)
        self.assertTrue(after.round_state.active_turn.action_slots[-1].executed)
        self.assertEqual(after.history[-1],proof)
        with self.assertRaises(ValueError):PcMeleeStep(after,proof)

    def test_paid_beacon_retains_raw_effective_test_and_rejects_missing_foreign_duplicate_receipts(self):
        from towr.domain.pc_prayer_rally_models import prepare_pc_beacon,pc_beacon_test_request,PcBeaconPrayerEffect
        from towr.domain.faith_rally_prayer_models import BeaconWillpowerSource,BeaconRallyResult
        before=configured(description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE,('pc',)))
        preparation=prepare_pc_beacon(before,action)
        receipt=glorious(action,pc_beacon_test_request(before,action,preparation))
        result=BeaconRallyResult(BeaconWillpowerSource(preparation,receipt.result.source,
            preparation.owner_conditions_after_broken),receipt.result,())
        effect=PcBeaconPrayerEffect(result)
        proof=PcPrayerEffectProof(action,effect,test_fates=(receipt,))
        after=PcMeleeStep(before,proof).state
        self.assert_paid_once(before,after,proof)
        self.assertEqual(after.participant('pc').injury,before.participant('pc').injury)
        with self.assertRaises(ValueError):PcPrayerEffectProof(action,effect)
        with self.assertRaises(ValueError):PcPrayerEffectProof(action,effect,test_fates=(receipt,receipt))
        with self.assertRaises(ValueError):
            PcPrayerEffectProof(action,effect,test_fates=(replace(receipt,
                base=replace(receipt.base,test=replace(receipt.base.test,id='foreign:test'))),))

    def test_drained_shallyan_bitter_uses_actual_endurance_glorious_and_cures_the_selected_sources(self):
        from towr.domain.pc_ailment_prayer_models import pc_ailment_state,pc_bitter_test_request,PcBitterPrayerEffect
        from towr.domain.faith_ailment_prayer_models import BitterCarthasisResult
        from towr.domain.pc_prayer_healing_lifecycle_models import pc_prayer_current_period
        from towr.domain.pc_hand_use_models import pc_actor_free_hands
        template,actor,target=bitter_initial(priest_conditions=frozenset((Condition.DRAINED,)))
        scene=template.source;context=scene.battlefield.faith_context
        bodies=tuple(replace(row,ailments=tuple(replace(ailment,penalties=()) for ailment in row.ailments))
            if row.actor_id==actor else row for row in context.ailments)
        before=configured(replace(scene,battlefield=replace(scene.battlefield,faith_context=replace(context,ailments=bodies))),
            (Skill.ENDURANCE,))
        selected=tuple(row.id for row in pc_ailment_state(before,target).ailments)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.BITTER_CARTHASIS,(target,),
            touch_hand=pc_actor_free_hands(before,actor)[0],ailment_ids=selected,bitter_treatment_id='actual:treatment'))
        receipt=glorious(action,pc_bitter_test_request(before,action))
        treatment=context.ailment_treatments[0]
        result=BitterCarthasisResult(PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield),
            treatment.gm_confirmation_id,pc_ailment_state(before,target),pc_ailment_state(before,actor),selected,
            receipt.result,treatment.complication_for(receipt.result),period_id=pc_prayer_current_period(before))
        proof=PcPrayerEffectProof(action,PcBitterPrayerEffect(result,context.gm_confirmation_id),test_fates=(receipt,))
        after=PcMeleeStep(before,proof).state
        self.assert_paid_once(before,after,proof)
        self.assertEqual(pc_ailment_state(after,target).ailments,())
        self.assertTrue(after.participant(actor).injury.conditions.has(Condition.DRAINED))

    def test_real_world_prayer_retains_the_fate_test_and_the_actual_beast_order(self):
        from towr.domain.pc_prayer_world_models import pc_world_prayer_test_request,PcWorldPrayerEffect
        from towr.domain.faith_world_models import BeastOrderFacts
        from towr.domain.faith_world_prayer_models import LordOfTheWildResult
        template,actor=world_initial(PrayerId.LORD_OF_THE_WILD)
        before=configured(template.source)
        offer=before.source.battlefield.faith_context.world.beast_orders[0]
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.LORD_OF_THE_WILD,(offer.beast_id,)))
        receipt=glorious(action,pc_world_prayer_test_request(before,action))
        effect=PcWorldPrayerEffect(LordOfTheWildResult(
            PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield),
            BeastOrderFacts(offer.gm_confirmation_id,offer.beast_id,offer.intended_order_id,
                offer.intended_order_id,True,False,False,False),receipt.result))
        proof=PcPrayerEffectProof(action,effect,test_fates=(receipt,))
        after=PcMeleeStep(before,proof).state
        self.assert_paid_once(before,after,proof)
        self.assertEqual(effect.effect.accepted_order_id,offer.intended_order_id)

    def test_npc_drowned_opponent_pc_pays_only_its_own_endurance_glorious(self):
        from tests.integration.test_pc_drowned_prayer import opposed_pc_scene
        from towr.domain.pc_drowned_prayer_models import prepare_pc_drowned,PcDrownedPrayerEffect
        from towr.domain.faith_prayer_condition_models import DrownedManPrayerResult
        from towr.rules.opposed_test import complete_opposed_test
        before=miss_turn(configured(opposed_pc_scene(),(Skill.ENDURANCE,)))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'minion1',PrayerId.DROWNED_MANS_FACE,('pc',)))
        prepared=prepare_pc_drowned(before,action)
        receipt=glorious(action,prepared.endurance)
        effective=replace(prepared,endurance=receipt.result.source,
            opposed=replace(prepared.opposed,opponent=receipt.result.source.test))
        initiator=resolve_test(effective.willpower.test,Constant(10),decisions=KeepAllFailures())
        result=DrownedManPrayerResult(effective,complete_opposed_test(effective.opposed,initiator,receipt.result.test))
        self.assertFalse(result.successful)
        proof=PcPrayerEffectProof(action,PcDrownedPrayerEffect(result),test_fates=(receipt,))
        after=PcMeleeStep(before,proof).state
        self.assert_paid_once(before,after,proof)
        self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))
        self.assertEqual(after.participant('pc').injury,before.participant('pc').injury)

    def test_second_action_is_paid_before_its_test_and_the_glorious_spend_cannot_restore_the_old_bank(self):
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        from towr.domain.pc_prayer_action_models import pc_prayer_action_id
        from towr.domain.pc_prayer_rally_models import prepare_pc_beacon,pc_beacon_test_request,PcBeaconPrayerEffect
        from towr.domain.faith_rally_prayer_models import BeaconWillpowerSource,BeaconRallyResult
        from towr.domain.faith_prayer_action_models import faith_prayer_declaration
        from towr.domain.fate_models import FateSecondActionSpendRequest
        from towr.domain.turn_models import CombatActionSlotRequest,ActionSlotGrant
        from towr.rules.fate_resolution import spend_fate_for_second_action
        scene=description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE)
        member=scene.party[0]
        member=replace(member,pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF),combat_equipment=None,
            initial_weapon_hand=PcWeaponHand.LEFT)
        enemy=replace(scene.enemies[0].definition.generated_components,toughness=10).participant('minion1')
        initial=configured(replace(scene,party=(member,),enemies=(enemy,)))
        before=strike(start_attack(initial))
        slot=CombatActionSlotRequest(pc_prayer_action_id(before,'pc')+':reserve',before.round_state,'pc',
            faith_prayer_declaration(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE),ActionSlotGrant.FATE)
        second=spend_fate_for_second_action(FateSecondActionSpendRequest('actual:prayer-second',before.participant('pc').fate,slot))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE,
            ('pc',),second_action=second))
        preparation=prepare_pc_beacon(before,action)
        request=pc_beacon_test_request(before,action,preparation)
        receipt=glorious(action,request)
        effect=PcBeaconPrayerEffect(BeaconRallyResult(BeaconWillpowerSource(preparation,receipt.result.source,
            preparation.owner_conditions_after_broken),receipt.result,()))
        proof=PcPrayerEffectProof(action,effect,test_fates=(receipt,))
        after=PcMeleeStep(before,proof).state
        self.assertEqual(after.participant('pc').fate.remaining_spends,initial.participant('pc').fate.remaining_spends-2)
        self.assertEqual(len(after.participant('pc').fate.spends),2)
        self.assertEqual(len(after.round_state.active_turn.action_slots),2)
        stale=resolve_pc_prayer_test(before,request,SequenceRandom((10,10,10,1,1,1)),KeepAllFailures())
        with self.assertRaises(ValueError):PcPrayerEffectProof(action,effect,test_fates=(stale,))

    def test_actual_self_tears_heal_the_real_accepted_wound_and_pay_only_the_test_fate(self):
        from towr.domain.pc_melee_result_models import build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline,pc_melee_round_participants
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.rules.turn_resolution import advance_combat_round
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt
        from towr.domain.faith_favour_models import FaithFavourTestPurpose
        from towr.domain.pc_prayer_action_models import pc_prayer_test_request
        from towr.domain.pc_prayer_effect_models import PcTearsPrayerEffect,pc_prayer_injury_id,_independent_conditions
        from towr.domain.pc_prayer_healing_lifecycle_models import pc_prayer_current_period
        template,actor,target=bitter_initial(priest_conditions=frozenset((Condition.DRAINED,)))
        initial=configured(template.source)
        active,_=bitter_paid(initial,actor,target)
        wounded=strike(start_attack(finish_turn(active)),(3,))
        completed=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
        accepted=commit(wounded,PcWoundCompletionProof(completed,
            PcFateDecline(actor,wounded.pending_wound.request_id,'wound',wounded.source.participant(actor).fate_policy)))
        ended=finish_turn(accepted)
        before=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(ended.source.id+':r1:advance',ended.round_state,
            pc_melee_round_participants(ended))))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.SHALLYAS_TEARS,(actor,)))
        base=pc_prayer_test_request(before,actor,action.id+':willpower',Skill.WILLPOWER,
            purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
        receipt=glorious(action,base)
        attempt=ShallyaTearsAttempt(PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield),actor,
            pc_prayer_injury_id(before,actor,1),pc_prayer_current_period(before),action.actor_injury,1,
            receipt.result,_independent_conditions(before,actor))
        proof=PcPrayerEffectProof(action,PcTearsPrayerEffect(attempt),test_fates=(receipt,))
        after=PcMeleeStep(before,proof).state
        self.assert_paid_once(before,after,proof)
        self.assertTrue(after.participant(actor).injury.wounds[0].healed)
        self.assertTrue(after.participant(actor).injury.conditions.has(Condition.DRAINED))
        self.assertEqual(after.participant(actor).daily_wounds,before.participant(actor).daily_wounds)
        self.assertEqual(after.participant(actor).weapon_inventory,before.participant(actor).weapon_inventory)
