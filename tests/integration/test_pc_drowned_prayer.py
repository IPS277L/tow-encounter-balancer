"""Real paid Drowned Man's Face, opposed Tests and existing health owners."""
from dataclasses import replace
from unittest import TestCase
from tests.support.faith_prayers import declined_prayer_effect

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import Constant,finish_turn,start_attack,strike,commit
from tests.integration.test_pc_beacon_prayer import unarmed_npc
from tests.unit.test_pc_prayer_action import description
from towr.domain.condition_models import Condition,StaggerChoice
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_condition_models import DrownedManPrayerResult
from towr.domain.pc_drowned_prayer_models import (
    PcDrownedPrayerEffect,prepare_pc_drowned,pc_drowned_impact_request,
    pc_drowned_deadlines,pc_drowned_give_ground_prohibited,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.rules.opposed_test import complete_opposed_test
from towr.rules.stagger_impact_resolution import resolve_stagger_impact
from towr.rules.test_resolution import resolve_test,KeepAllFailures


class Price:
    def __init__(self,choice):self.choice=choice
    def choose_repeated_stagger(self,*,request,allowed_choices):return self.choice
    def choose_wound_negation(self,*,request,table_roll,options):return None
    def choose_profile_wound_negation(self,*,request,options):return None


def initial():
    base=description(PrayerId.DROWNED_MANS_FACE);member=base.party[0]
    member=replace(member,pc=replace(member.pc,reason=3,willpower=5),combat_equipment=())
    return prepare_pc_melee_state(replace(base,party=(member,),max_rounds=3,
        enemies=(replace(unarmed_npc(),endurance=5).participant('minion1'),)))


def drowned(state,actor,target,*,will=1,end=10,choice=StaggerChoice.SUFFER_WOUND,dice=(),decisions=None):
    action=execute_pc_prayer_action(build_pc_prayer_action(state,actor,PrayerId.DROWNED_MANS_FACE,(target,)))
    prepared=prepare_pc_drowned(state,action)
    left=resolve_test(prepared.willpower.test,Constant(will),decisions=KeepAllFailures())
    right=resolve_test(prepared.endurance.test,Constant(end),decisions=KeepAllFailures())
    result=DrownedManPrayerResult(prepared,complete_opposed_test(prepared.opposed,left,right))
    request=pc_drowned_impact_request(state,action,result)
    impact=None if request is None else resolve_stagger_impact(request,SequenceRandom(dice),
        decisions=Price(choice) if decisions is None else decisions)
    return declined_prayer_effect(action,PcDrownedPrayerEffect(result,request,impact))


def manann_priest():
    from tests.unit.test_faith_sources import faith_talents
    from towr.domain.faith_battle_source_models import FaithBattleSource
    from towr.domain.talent_models import DeityId,TalentOwnerFacts
    from towr.domain.talent_catalog import TalentOrigin
    return replace(unarmed_npc(),talents=faith_talents(2,deity=DeityId.MANANN),
        faith=FaithBattleSource('gm:manann-priest',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),reason=3,willpower=5,endurance=5)


def opposed_pc_scene(*,near_miss=False):
    from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand,PcFatePolicy,PcNearMissPolicy
    from towr.domain.faith_scene_models import FaithConsciousnessFact
    base=initial().source;member=base.party[0]
    member=replace(member,talents=(),faith=None,talent_facts=None,
        pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF),combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT,
        fate_policy=PcFatePolicy.CONFIGURED if near_miss else PcFatePolicy.DECLINE_OPTIONAL_FATE,
        near_miss_policy=PcNearMissPolicy(1,0) if near_miss else None)
    context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
        FaithConsciousnessFact('gm:manann-awake','minion1',True)))
    return replace(base,party=(member,),enemies=(manann_priest().participant('minion1'),),
        battlefield=replace(base.battlefield,faith_context=context))


def profile_morr_scene():
    from tests.unit.test_faith_sources import faith_talents
    from towr.domain.faith_battle_source_models import FaithBattleSource
    from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    from towr.domain.talent_models import DeityId,TalentOwnerFacts
    from towr.domain.talent_catalog import TalentOrigin
    from towr.domain.turn_models import CombatSide
    base=initial().source;caster=base.party[0];ids=('minion1','spare')
    caster=replace(caster,target_priority=ids,defeat_decisions=tuple(
        replace(caster.defeat_decisions[0],target_id=target,disposition=NpcDefeatDisposition.KILLED) for target in ids))
    striker=replace(caster,actor_id='striker',pc=replace(caster.pc,id='striker-profile'),
        fate=replace(caster.fate,actor_id='striker'),talents=(),faith=None,talent_facts=None,
        defeat_decisions=tuple(replace(row,attacker_id='striker') for row in caster.defeat_decisions))
    second=replace(caster,actor_id='second',pc=replace(caster.pc,id='second-profile'),
        fate=replace(caster.fate,actor_id='second'),defeat_decisions=tuple(
            replace(row,attacker_id='second') for row in caster.defeat_decisions))
    priest=replace(unarmed_npc(),talents=faith_talents(2,deity=DeityId.MORR),
        faith=FaithBattleSource('gm:morr-ally',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
    context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
        FaithConsciousnessFact('gm:morr-ally-awake','morr',True),FaithConsciousnessFact('gm:second-awake','second',True)),
        creatures=tuple(FaithCreatureFact(actor,False) for actor in (*ids,'morr')))
    decisions=tuple(MinionDefeatDecision(actor,target,NpcDefeatDisposition.KILLED,True)
        for actor,target in (('morr','minion1'),('morr','spare'),('minion1','morr'),('spare','morr')))
    return replace(base,party=(striker,caster,second),pc_activation_order=('striker','pc','second'),
        npc_allies=(priest.participant('morr',side=CombatSide.PLAYERS_AND_ALLIES),),
        player_side_activation_order=('morr','striker','pc','second'),
        enemy_target_priority=('striker','pc','second','morr'),enemy_activation_order=ids,
        enemies=(replace(unarmed_npc(),endurance=5).participant('minion1'),replace(unarmed_npc(),endurance=5).participant('spare')),
        npc_defeat_decisions=decisions,battlefield=replace(base.battlefield,faith_context=context))


def striker_and_priest_scene(policy,disposition):
    base=initial().source;caster=base.party[0]
    caster=replace(caster,defeat_decisions=tuple(replace(row,disposition=disposition) for row in caster.defeat_decisions))
    striker=replace(caster,actor_id='striker',pc=replace(caster.pc,id='striker-profile'),
        fate=replace(caster.fate,actor_id='striker'),talents=(),faith=None,talent_facts=None,
        defeat_decisions=tuple(replace(row,attacker_id='striker') for row in caster.defeat_decisions))
    target=replace(unarmed_npc(),endurance=5,injury_policy=policy)
    return replace(base,party=(striker,caster),pc_activation_order=('striker','pc'),
        player_side_activation_order=('striker','pc'),enemy_target_priority=('striker','pc'),
        enemies=(target.participant('minion1'),))


class PcDrownedPrayerTests(TestCase):
    def test_generated_minion_actual_killed_vs_knocked_out_and_detached_death_source(self):
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_drowned_prayer_models import expected_pc_drowned_ack
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        for disposition in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                source=striker_and_priest_scene(TargetInjuryPolicy.MINION,disposition)
                state=finish_turn(strike(start_attack(prepare_pc_melee_state(source))))
                proof=drowned(state,'pc','minion1')
                wounded=PcMeleeStep(state,proof).state
                ack=expected_pc_drowned_ack(wounded)
                after=PcMeleeStep(wounded,ack).state
                dead=disposition is NpcDefeatDisposition.KILLED
                self.assertEqual(_confirmed_dead(after,'minion1',after.enemy('minion1').state.injury),dead)
                self.assertEqual(_confirmed_death_source(after.history,'minion1'),ack.id+':defeat' if dead else None)
                with self.assertRaisesRegex(ValueError,'actual paid target-scoped'):
                    replace(ack,effect_id=ack.effect_id+':detached')
                with self.assertRaisesRegex(ValueError,'actual paid target-scoped'):
                    replace(ack,target_id='absent')
                if dead:
                    with self.assertRaisesRegex(ValueError,'actual paid Wound and prior history'):
                        _confirmed_death_source((ack,),'minion1')

    def test_source_only_views_have_no_prayer_and_native_opposed_profiles_cannot_be_replaced(self):
        from types import SimpleNamespace
        from towr.domain.pc_drowned_prayer_models import pc_drowned_staggered_conditions
        from towr.domain.test_models import TestProfile
        view=SimpleNamespace()
        self.assertEqual(pc_drowned_deadlines(view),())
        self.assertEqual(pc_drowned_staggered_conditions(view,'actor'),frozenset())
        self.assertFalse(pc_drowned_give_ground_prohibited(view,'actor'))
        before=initial()
        paid=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.DROWNED_MANS_FACE,('minion1',)))
        prepared=prepare_pc_drowned(before,paid)
        false_endurance=replace(prepared.endurance,test=replace(prepared.endurance.test,profile=TestProfile(1,1)))
        false_opposed=replace(prepared.opposed,opponent=false_endurance.test)
        source=replace(prepared,endurance=false_endurance,opposed=false_opposed)
        result=DrownedManPrayerResult(source,complete_opposed_test(false_opposed,
            resolve_test(source.willpower.test,Constant(10),decisions=KeepAllFailures()),
            resolve_test(source.endurance.test,Constant(10),decisions=KeepAllFailures())))
        with self.assertRaisesRegex(ValueError,'actual caster/foe Tests'):
            PcMeleeStep(before,PcPrayerEffectProof(paid,PcDrownedPrayerEffect(result)))

    def test_actual_incoming_prayer_wound_keeps_protected_pc_body_and_morr_ledger_equal(self):
        from tests.integration.test_pc_initial_morr_prayer import source as morr_source
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
        from towr.domain.pc_melee_result_models import build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline
        from towr.domain.faith_morr_death_models import MorrCharacterWound
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        base=morr_source();member=base.party[0];ids=('striker','priest')
        member=replace(member,target_priority=ids,defeat_decisions=tuple(
            replace(member.defeat_decisions[0],target_id=actor) for actor in ids))
        context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:manann-awake','priest',True)),
            creatures=tuple(FaithCreatureFact(actor,False) for actor in ids))
        source=replace(base,party=(member,),enemies=(unarmed_npc().participant('striker'),manann_priest().participant('priest')),
            enemy_activation_order=ids,max_rounds=3,battlefield=replace(base.battlefield,faith_context=context))
        before=prepare_pc_melee_state(source)
        paid=execute_pc_morr_prayer(build_pc_morr_prayer(before,'pc','pc'))
        state=PcMeleeStep(before,paid).state
        state=finish_turn(strike(start_attack(finish_turn(state))))
        proof=drowned(state,'priest','pc',dice=(3,))
        wounded=PcMeleeStep(state,proof).state
        actual=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
        decline=PcFateDecline('pc',wounded.pending_wound.request_id,'wound',member.fate_policy)
        after=commit(wounded,PcWoundCompletionProof(actual,decline))
        body=after.participant('pc')
        ledger=after.morr_protections[0]
        self.assertEqual(ledger.state,body.injury)
        self.assertEqual(body.injury.wounds[0].table_total,3)
        self.assertEqual(body.daily_wounds.wound_count,1)
        self.assertEqual(body.fate,before.participant('pc').fate)
        self.assertTrue(any(type(row) is MorrCharacterWound for row in ledger.entries))
        self.assertTrue(body.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(ledger.dead)
        from towr.domain.pc_ally_recover_models import pc_recover_removable
        from towr.domain.pc_prayer_rally_models import _ongoing
        from towr.domain.pc_prayer_effect_models import _independent_conditions
        self.assertFalse(pc_recover_removable(body,Condition.STAGGERED,state=after))
        self.assertIn(Condition.STAGGERED,_ongoing(after,'pc',body.injury))
        self.assertIn(Condition.STAGGERED,_independent_conditions(after,'pc'))

    def test_actual_champion_table_wound_has_its_own_body_and_no_fate_resource(self):
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_npc_champion_models import npc_champion_wound_completion,npc_champion_body
        from towr.domain.pc_melee_result_models import PcWoundCompletionProof
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        source=striker_and_priest_scene(TargetInjuryPolicy.CHAMPION,NpcDefeatDisposition.KILLED)
        state=finish_turn(strike(start_attack(prepare_pc_melee_state(source))))
        proof=drowned(state,'pc','minion1',dice=(3,))
        wounded=PcMeleeStep(state,proof).state
        self.assertEqual(wounded.pending_actor_id,'minion1')
        request=npc_champion_wound_completion(wounded)
        completion=complete_character_wound_lifecycle(request)
        after=commit(wounded,PcWoundCompletionProof(completion,None))
        body=npc_champion_body(after,'minion1')
        self.assertEqual(body.injury.wounds[0].table_total,3)
        self.assertEqual(body.daily_wounds.wound_count,1)
        self.assertTrue(body.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(hasattr(body,'fate'))
        self.assertEqual(after.participant('pc').fate,state.participant('pc').fate)

    def test_repeated_stagger_uses_real_pc_wound_and_near_miss_lifecycle_without_npc_fate(self):
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_melee_result_models import (
            build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline,PcAttackerStaggerProof,
        )
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
        for near in (False,True):
            with self.subTest(near_miss=near):
                state=strike(start_attack(prepare_pc_melee_state(opposed_pc_scene(near_miss=near))),attacker_value=10)
                miss=resolve_pending_pc_step(state,Constant(1),_Decisions())
                self.assertIs(type(miss),PcAttackerStaggerProof)
                state=commit(state,miss)
                before=finish_turn(state)
                proof=drowned(before,'minion1','pc',dice=(3,))
                wounded=PcMeleeStep(before,proof).state
                self.assertIsNotNone(wounded.pending_wound)
                self.assertEqual(wounded.pending_actor_id,'pc')
                self.assertEqual(wounded.pending_wound.source_request.wound.id,proof.effect.impact_request.id+':wound')
                self.assertTrue(wounded.participant('pc').injury.conditions.has(Condition.STAGGERED))
                request=build_pc_wound_completion(wounded)
                actual=complete_character_wound_lifecycle(request)
                decline=None if near else PcFateDecline('pc',wounded.pending_wound.request_id,'wound',
                    wounded.source.participant('pc').fate_policy)
                after=commit(wounded,PcWoundCompletionProof(actual,decline))
                self.assertIsNone(after.pending_wound)
                self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))
                if near:
                    self.assertIs(actual.outcome,CharacterWoundLifecycleOutcome.NEAR_MISS)
                    self.assertEqual(after.participant('pc').injury.wounds,())
                    self.assertEqual(after.participant('pc').daily_wounds,before.participant('pc').daily_wounds)
                    self.assertEqual(after.participant('pc').fate.rating,before.participant('pc').fate.rating-1)
                else:
                    self.assertIs(actual.outcome,CharacterWoundLifecycleOutcome.ACCEPTED)
                    self.assertEqual(after.participant('pc').injury.wounds[0].table_total,3)
                    self.assertEqual(after.participant('pc').daily_wounds.wound_count,1)
                    self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
                self.assertTrue(after.participant('pc').injury.conditions.has(Condition.STAGGERED))

    def test_actual_profile_wound_and_second_living_morr_harm_preserve_hp_and_full_permission_prefix(self):
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        from towr.domain.pc_drowned_prayer_models import expected_pc_drowned_ack,PcDrownedProfileProof
        from towr.domain.faith_morr_prayer_conditions_models import MorrDrownedProfileAftermath
        initial_state=prepare_pc_melee_state(profile_morr_scene())
        state=PcMeleeStep(initial_state,execute_pc_morr_prayer(build_pc_morr_prayer(initial_state,'morr','minion1'))).state
        state=strike(start_attack(finish_turn(state)))
        state=finish_turn(state)
        for index,actor in enumerate(('pc','second'),1):
            if index==2:state=finish_turn(state)
            proof=drowned(state,actor,'minion1')
            if index==2:
                self.assertIsNotNone(proof.effect.impact_request.living_profile_harm)
                self.assertIn('minion1',state.round_state.excluded_turn_entity_ids)
            wounded=PcMeleeStep(state,proof).state
            self.assertEqual(wounded.enemy('minion1').state.injury.wounds,1)
            self.assertEqual(wounded.morr_protections[0].state.wounds,1)
            self.assertFalse(wounded.morr_protections[0].dead)
            ack=expected_pc_drowned_ack(wounded)
            self.assertIs(type(ack),PcDrownedProfileProof)
            state=PcMeleeStep(wounded,ack).state
            ledger=state.morr_protections[0]
            self.assertEqual(ledger.state,state.enemy('minion1').state.injury)
            self.assertEqual(ledger.state.wounds,1)
            self.assertEqual(len(ledger.pending_causes),index)
            self.assertFalse(ledger.dead)
            self.assertIs(type(ledger.entries[-1]),MorrDrownedProfileAftermath)
            self.assertFalse(hasattr(state.enemy('minion1').state,'fate'))
        expired=finish_turn(state)
        self.assertTrue(all(deadline.expired for _,deadline in pc_drowned_deadlines(expired)))
        self.assertFalse(expired.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(expired.morr_protections[0].state.wounds,1)
        self.assertEqual(len(expired.morr_protections[0].pending_causes),2)
        self.assertFalse(expired.morr_protections[0].dead)
    def test_actual_target_next_turn_end_expires_only_its_prayer_stagger_and_ground_ban(self):
        from towr.domain.pc_generated_talents import actor_stagger_removable
        from towr.domain.pc_give_ground_models import pc_give_ground_context
        from towr.domain.pc_steer_clear_models import steer_clear_passenger_available
        before=initial()
        self.assertTrue(pc_give_ground_context(before,'minion1','pc').can_leave)
        state=PcMeleeStep(before,drowned(before,'pc','minion1')).state
        self.assertFalse(pc_give_ground_context(state,'minion1','pc').can_leave)
        state=strike(start_attack(finish_turn(state)))
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(actor_stagger_removable(state,'minion1'))
        self.assertFalse(steer_clear_passenger_available(state,'minion1'))
        self.assertTrue(state.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(actor_stagger_removable(state,'pc'))
        ended=finish_turn(state)
        self.assertTrue(pc_drowned_deadlines(ended)[0][1].expired)
        self.assertFalse(ended.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(ended.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(pc_drowned_give_ground_prohibited(ended,'minion1'))

    def test_two_real_opposed_rolls_consume_their_magic_penalties_but_prepared_sources_do_not(self):
        from towr.domain.pc_magic_models import PcMagicModifier,magic_test_modifiers,consume_magic_modifiers
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        before=initial()
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.DROWNED_MANS_FACE,('minion1',)))
        prepared=prepare_pc_drowned(before,action)
        modifiers=(PcMagicModifier('actual:caster-penalty','pc',PcMagicTaskKind.NEXT_TEST_PENALTY),
            PcMagicModifier('actual:opponent-penalty','minion1',PcMagicTaskKind.NEXT_TEST_PENALTY))
        # This is the pure existing modifier/Test boundary, not an admission
        # of unimplemented Magic into the native Faith runner.
        view=MorrPhysicalView(before,dict(magic_modifiers=modifiers))
        left_dice,left_quality=magic_test_modifiers(view,'pc',prepared.willpower.skill)
        right_dice,right_quality=magic_test_modifiers(view,'minion1',prepared.endurance.skill)
        left=replace(prepared.willpower,test=replace(prepared.willpower.test,
            dice_modifiers=(*prepared.willpower.test.dice_modifiers,*left_dice),
            quality_modifiers=(*prepared.willpower.test.quality_modifiers,*left_quality)))
        right=replace(prepared.endurance,test=replace(prepared.endurance.test,
            dice_modifiers=(*prepared.endurance.test.dice_modifiers,*right_dice),
            quality_modifiers=(*prepared.endurance.test.quality_modifiers,*right_quality)))
        opposed=replace(prepared.opposed,initiator=left.test,opponent=right.test)
        source=replace(prepared,willpower=left,endurance=right,opposed=opposed)
        self.assertEqual(consume_magic_modifiers(modifiers,source),modifiers)
        result=DrownedManPrayerResult(source,complete_opposed_test(opposed,
            resolve_test(left.test,Constant(1),decisions=KeepAllFailures()),
            resolve_test(right.test,Constant(1),decisions=KeepAllFailures())))
        self.assertEqual(consume_magic_modifiers(modifiers,result),())

    def test_actual_paid_successful_tie_applies_stagger_and_no_give_ground_without_an_attack(self):
        before=initial()
        proof=drowned(before,'pc','minion1',will=1,end=1)
        self.assertTrue(proof.effect.result.opposed.tie_break_applied)
        self.assertTrue(proof.effect.result.successful)
        after=PcMeleeStep(before,proof).state
        self.assertTrue(after.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.enemy('minion1').state.injury.wounds,0)
        self.assertTrue(pc_drowned_give_ground_prohibited(after,'minion1'))
        self.assertEqual(len(pc_drowned_deadlines(after)),1)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(after.history,(proof,))
        self.assertEqual(after.pending,())
        self.assertIsNone(after.pending_wound)

    def test_both_actual_tests_fail_and_paid_action_has_no_impact_or_timer(self):
        before=initial()
        proof=drowned(before,'pc','minion1',will=10,end=10)
        self.assertFalse(proof.effect.result.successful)
        self.assertIsNone(proof.effect.impact)
        after=PcMeleeStep(before,proof).state
        self.assertEqual(after.enemies,before.enemies)
        self.assertEqual(after.party,before.party)
        self.assertEqual(pc_drowned_deadlines(after),())
        self.assertFalse(pc_drowned_give_ground_prohibited(after,'minion1'))
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
