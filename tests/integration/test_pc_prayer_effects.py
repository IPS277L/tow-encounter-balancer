"""Concrete paid effects enter native history; a payment alone never does."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import generic
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
from towr.domain.pc_melee_result_models import PcMeleeStep,initial_pc_melee_state
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect,pc_active_prayer_sources


def connected(prayer,*,max_rounds=None):
    state,action=generic(prayer)
    if max_rounds is not None:
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_prayer_action_models import execute_pc_prayer_action,build_pc_prayer_action
        state=prepare_pc_melee_state(replace(state.source,max_rounds=max_rounds))
        action=execute_pc_prayer_action(build_pc_prayer_action(state,action.source_request.actor_id,
            prayer,action.source_request.target_ids))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,state.battlefield)
    effect=(FaithWeaponPrayerSource(paid,paid.activation.weapon_use) if paid.activation.weapon_use is not None
        else PcOngoingPrayerEffect(paid))
    return state,PcPrayerEffectProof(action,effect)


class PcPrayerEffectTests(TestCase):
    def test_concrete_healing_cold_readmission_rejects_bool_integer_cache_aliases(self):
        from tests.unit.test_faith_healing_prayers import attempt
        from towr.domain.pc_prayer_effect_models import PcTearsPrayerEffect,pc_prayer_effect_source
        healing=attempt(3)
        for field in ('healed','treated'):
            forged=deepcopy(healing);object.__setattr__(forged.after.wounds[0],field,1)
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):PcTearsPrayerEffect(forged)
        effect=PcTearsPrayerEffect(healing)
        forged=deepcopy(effect);object.__setattr__(forged.healing.after,'dead',0)
        with self.assertRaises((TypeError,ValueError)):pc_prayer_effect_source(forged)

    def test_stags_leap_changes_actual_free_movement_without_an_extra_action(self):
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move,execute_pc_faith_free_move
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.movement_models import MovementSpeed
        before,proof=connected(PrayerId.STAGS_LEAP)
        active=PcMeleeStep(before,proof).state
        self.assertIs(pc_battlefield_actor_speed(active,'pc'),MovementSpeed.FAST)
        graph=active.battlefield.spatial.graph;origin=active.battlefield.spatial.placement_for('pc').zone_id
        first=graph.adjacent_zone_ids(origin)[0]
        second=next(zone for zone in graph.adjacent_zone_ids(first) if zone!=origin)
        moved=execute_pc_faith_free_move(build_pc_faith_free_move(active,'pc',(first,second)))
        after=PcMeleeStep(active,moved).state
        self.assertEqual(after.battlefield.spatial.placement_for('pc').zone_id,second)
        self.assertEqual(after.round_state,active.round_state)
        self.assertEqual(after.party,active.party)
        self.assertEqual(after.battlefield.spatial.free_move_used_entity_ids,('pc',))

    def test_shield_aura_updates_actual_pc_and_npc_allies_then_rechecks_range_after_movement(self):
        from tests.unit.test_pc_prayer_action import description
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move,execute_pc_faith_free_move
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_shield_models import pc_shield_resilience
        from towr.domain.turn_models import CombatSide
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        base=description(PrayerId.SHIELD_OF_MYRMIDIA)
        base=replace(base,npc_allies=(npc().participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=('pc','ally'),enemy_target_priority=('pc','ally'),
            npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),
                MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True)))
        before=prepare_pc_melee_state(base)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.SHIELD_OF_MYRMIDIA,('pc',)))
        effect=PcOngoingPrayerEffect(PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield))
        active=PcMeleeStep(before,PcPrayerEffectProof(action,effect)).state
        self.assertEqual(pc_shield_resilience(active,'pc').total,pc_shield_resilience(before,'pc').total+1)
        self.assertEqual(active.enemy('ally').state.current_resilience.total,before.enemy('ally').state.current_resilience.total+1)
        self.assertEqual(active.enemy('minion1').state.current_resilience,before.enemy('minion1').state.current_resilience)
        self.assertEqual(pc_shield_resilience(active,'pc').is_armoured,pc_shield_resilience(before,'pc').is_armoured)
        origin=active.battlefield.spatial.placement_for('pc').zone_id
        route=(active.battlefield.spatial.graph.adjacent_zone_ids(origin)[0],)
        moved=PcMeleeStep(active,execute_pc_faith_free_move(build_pc_faith_free_move(active,'pc',route))).state
        self.assertEqual(moved.enemy('ally').state.current_resilience,before.enemy('ally').state.current_resilience)
        self.assertEqual(pc_shield_resilience(moved,'pc').total,pc_shield_resilience(active,'pc').total)

    def test_actual_npc_tears_heals_the_same_protected_pc_body_without_fate_or_free_pickup(self):
        from tests.integration.test_pc_initial_morr_prayer import source
        from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike
        from tests.unit.test_talent_actor_source import npc
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
        from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt
        from towr.domain.faith_prayer_test_models import PrayerTestResult
        from towr.domain.faith_favour_models import FaithFavourTestPurpose
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcWoundCompletionProof,PcFateDecline,build_pc_wound_completion
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action,pc_prayer_test_request
        from towr.domain.pc_prayer_effect_models import PcTearsPrayerEffect,pc_prayer_injury_id,_independent_conditions
        from towr.domain.talent_models import DeityId,TalentOwnerFacts
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.test_models import Skill
        from towr.rules.test_resolution import resolve_test,KeepAllFailures
        from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
        from tests.integration.test_pc_morr_combat import Constant
        base=source()
        healer=replace(npc(),talents=faith_talents(2,deity=DeityId.SHALLYA),
            faith=FaithBattleSource('gm:healer',True,0),talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
            reason=4,willpower=5,endurance=4)
        member=replace(base.party[0],target_priority=('minion1','healer'),defeat_decisions=(
            base.party[0].defeat_decisions[0],replace(base.party[0].defeat_decisions[0],target_id='healer')))
        context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:healer-conscious','healer',True)),creatures=(
                FaithCreatureFact('minion1',False),FaithCreatureFact('healer',False)))
        base=replace(base,party=(member,),enemies=(base.enemies[0],healer.participant('healer')),
            enemy_activation_order=('minion1','healer'),battlefield=replace(base.battlefield,faith_context=context))
        initial=prepare_pc_melee_state(base)
        paid=execute_pc_morr_prayer(build_pc_morr_prayer(initial,'pc','pc'))
        protected=PcMeleeStep(initial,paid).state
        wounded=strike(start_attack(finish_turn(protected)),(3,))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(wounded))
        wounded=commit(wounded,PcWoundCompletionProof(completion,
            PcFateDecline('pc',wounded.pending_wound.request_id,'wound',member.fate_policy)))
        before=finish_turn(wounded)
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'healer',PrayerId.SHALLYAS_TEARS,('pc',)))
        source=PaidPrayerEffectSource(action.prayer,action.prayer.observance,before.battlefield)
        prepared=pc_prayer_test_request(before,'healer',action.id+':willpower',Skill.WILLPOWER,
            purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
        test=PrayerTestResult(prepared,resolve_test(prepared.test,Constant(1),decisions=KeepAllFailures()))
        healing=ShallyaTearsAttempt(source,'pc',pc_prayer_injury_id(before,'pc',1),before.source.day_id,
            before.participant('pc').injury,1,test,_independent_conditions(before,'pc'))
        proof=PcPrayerEffectProof(action,PcTearsPrayerEffect(healing))
        after=PcMeleeStep(before,proof).state
        self.assertTrue(after.participant('pc').injury.wounds[0].healed)
        self.assertEqual(after.morr_protections[0].state,after.participant('pc').injury)
        self.assertEqual(after.participant('pc').daily_wounds,before.participant('pc').daily_wounds)
        self.assertEqual(after.participant('pc').weapon_inventory,before.participant('pc').weapon_inventory)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertFalse(hasattr(after.enemy('healer').state,'fate'))
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(replace(deepcopy(after)),after)

    def test_real_paid_weapon_blessings_enter_one_native_slot_with_actual_unit_and_current_observance(self):
        for prayer in (PrayerId.WINTERS_BITE,PrayerId.HAMMER_OF_SIGMAR,PrayerId.SWORD_OF_JUSTICE):
            with self.subTest(prayer=prayer):
                before,proof=connected(prayer)
                after=PcMeleeStep(before,proof).state
                self.assertEqual(after.history,(proof,))
                self.assertEqual(after.round_state,proof.action.prayer.round_state)
                self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
                self.assertEqual(after.party,before.party)
                self.assertEqual(after.enemies,before.enemies)
                self.assertEqual(after.battlefield,before.battlefield)
                self.assertEqual(pc_active_prayer_sources(after),(proof.effect.source,))
                self.assertEqual(replace(deepcopy(after)),after)
                with self.assertRaises(ValueError):PcMeleeStep(after,proof)
                if prayer is PrayerId.SWORD_OF_JUSTICE:
                    self.assertEqual(initial_pc_melee_state(before.source),before)
                else:
                    with self.assertRaises(ValueError):initial_pc_melee_state(before.source)

    def test_current_faith_breach_suspends_effect_without_replacing_or_repaying_its_source(self):
        from tests.integration.test_pc_faith_journal import judgement
        from towr.domain.faith_observance_models import FaithObservanceKind
        before,proof=connected(PrayerId.STAGS_LEAP)
        after=PcMeleeStep(before,proof).state
        broken=PcMeleeStep(after,judgement(after,FaithObservanceKind.BREACH)).state
        actual=pc_active_prayer_sources(broken)[0]
        self.assertFalse(actual.active)
        self.assertEqual(actual.payment,proof.action.prayer)
        self.assertEqual(broken.round_state,after.round_state)
        self.assertEqual(broken.party,after.party)
        self.assertEqual(broken.morr_protections,())

    def test_primitive_payment_or_forged_source_cannot_enter_native_history(self):
        before,proof=connected(PrayerId.SHIELD_OF_MYRMIDIA)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(before,proof.action)
        forged=deepcopy(proof)
        object.__setattr__(forged.effect.source.activation_battlefield.spatial,'round_number',True)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(before,forged)
