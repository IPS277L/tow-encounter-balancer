"""C42: one real loss follows both ordinary and Armour-ignoring comparisons."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.unit.test_armour_bane_equipment import application,applications
from tests.unit.test_faith_ongoing_prayers import source,battlefield,breached
from tests.unit.test_k1_attack_resolution import attack_request
from tests.unit.test_pc_npc_shield import view
from towr.adapters._json_common import resilience_document
from towr.domain.attack_models import ResilienceProfile,DamageImpactSpec,DamageProfile
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_armour_bane_models import armour_bane_resilience_from_sources
from towr.domain.pc_npc_resilience_models import npc_base_equipment_resilience,npc_current_resilience
from towr.domain.pc_npc_shield_models import NpcShieldPrayerResilienceWitness,_with_shield
from towr.domain.pc_prayer_effect_models import pc_prayer_resilience
from towr.domain.talent_armour_bane_models import lower_armour_bane_resilience
from towr.rules.attack_resolution import resolve_attack


class ArmourBaneNonArmourTests(TestCase):
    def test_c42_ordinary_and_ignoring_damage_use_the_same_accepted_loss(self):
        raw=ResilienceProfile(3,3,non_armour_bonus=1)
        saved=deepcopy(raw);effect=application(raw)
        self.assertEqual((effect.reduction,effect.after.total,effect.after.without_armour),(1,5,3))
        self.assertEqual(raw,saved)
        for ignore,expected in ((False,5),(True,3)):
            with self.subTest(ignore=ignore):
                impact=DamageImpactSpec(DamageProfile(3),effect.after,ignores_armour=ignore)
                result=resolve_attack(attack_request(defender=False,impact_spec=impact),SequenceRandom((1,10,10)))
                self.assertEqual(result.effective_resilience,expected)

    def test_independent_remainders_clamp_without_destroying_ward_metadata(self):
        for armour in (0,1,4):
            for independent in (0,1,3):
                raw=ResilienceProfile(4,armour+independent,non_armour_bonus=independent,
                    mundane_armour_ward=True)
                lowered=lower_armour_bane_resilience(raw)
                self.assertEqual(lowered.total,4+max(0,armour+independent-1))
                self.assertEqual(lowered.without_armour,4+max(0,independent-1))
                self.assertTrue(lowered.mundane_armour_ward)
                self.assertEqual(ResilienceProfile(**resilience_document(lowered)),lowered)

    def test_loss_is_rebuilt_from_receipts_when_equipment_or_prayer_changes(self):
        past=applications(ResilienceProfile(3,4),2)
        for armour,prayer in ((2,1),(0,1),(5,1),(2,0),(5,3)):
            with self.subTest(armour=armour,prayer=prayer):
                raw=ResilienceProfile(3,armour+prayer,non_armour_bonus=prayer)
                current=armour_bane_resilience_from_sources(raw,past)
                self.assertEqual(current.total,3+max(0,armour+prayer-2))
                self.assertEqual(current.without_armour,3+max(0,prayer-2))
                self.assertEqual(current,armour_bane_resilience_from_sources(raw,past))
        zero=application(ResilienceProfile(3,armoured=True))
        restored=armour_bane_resilience_from_sources(ResilienceProfile(3,1,non_armour_bonus=1),(zero,))
        self.assertEqual((zero.reduction,restored.without_armour),(0,4))

    def test_paid_shield_is_added_before_loss_and_suspension_does_not_reset_loss(self):
        paid=source(PrayerId.SHIELD_OF_MYRMIDIA)
        frame=SimpleNamespace(source=SimpleNamespace(id='battle'),battlefield=battlefield())
        physical=ResilienceProfile(3,2);past=(application(physical),)
        for current,ordinary,ignoring in ((paid,5,3),(breached(paid),4,3)):
            with self.subTest(active=current.active),patch(
                    'towr.domain.pc_prayer_effect_models.pc_active_prayer_sources',return_value=(current,)):
                raw=pc_prayer_resilience(frame,'ally',physical)
                result=armour_bane_resilience_from_sources(raw,past)
                self.assertEqual((result.total,result.without_armour),(ordinary,ignoring))

    def test_npc_current_query_composes_physical_prayer_and_loss_once(self):
        frame=view();physical=npc_base_equipment_resilience(frame,'enemy')
        past=(application(physical,target='enemy'),)
        def prayer(state,actor,raw):
            self.assertEqual(raw,physical)
            return replace(raw,bonus=raw.bonus+1,non_armour_bonus=raw.non_armour_bonus+1,
                armoured=raw.is_armoured)
        with patch('towr.domain.pc_prayer_effect_models.pc_prayer_resilience',side_effect=prayer),patch(
                'towr.domain.pc_armour_bane_models.armour_bane_applications',return_value=past):
            first=npc_current_resilience(frame,'enemy')
            self.assertEqual(first,npc_current_resilience(frame,'enemy'))
        self.assertEqual((first.total,first.without_armour),(physical.total,physical.toughness))

    def test_pc_current_query_composes_actual_paid_prayer_before_saved_loss(self):
        from tests.unit.test_pc_prayer_action import description
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
        from towr.domain.pc_shield_models import pc_shield_resilience
        initial=description(PrayerId.SHIELD_OF_MYRMIDIA)
        member=initial.party[0]
        initial=replace(initial,party=(replace(member,pc=replace(member.pc,armour_bonus=2)),))
        frame=prepare_pc_melee_state(initial)
        action=execute_pc_prayer_action(build_pc_prayer_action(frame,'pc',PrayerId.SHIELD_OF_MYRMIDIA,('pc',)))
        paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,frame.battlefield)
        past=(application(ResilienceProfile(3,3,non_armour_bonus=1),target='pc'),)
        with patch('towr.domain.pc_prayer_effect_models.pc_active_prayer_sources',return_value=(paid,)),patch(
                'towr.domain.pc_armour_bane_models.armour_bane_applications',return_value=past):
            self.assertEqual((pc_shield_resilience(frame,'pc').total,pc_shield_resilience(frame,'pc').without_armour),(5,3))

    def test_ward_keeps_mundane_ignore_cancelled_but_allows_a_separate_magical_source(self):
        raw=ResilienceProfile(3,3,non_armour_bonus=1,mundane_armour_ward=True)
        # The supplied receipt predates this ward; C6 preserves actual losses.
        past=(application(replace(raw,mundane_armour_ward=False)),)
        after=armour_bane_resilience_from_sources(raw,past)
        for magical,expected in ((False,5),(True,3)):
            impact=DamageImpactSpec(DamageProfile(3),after,ignores_armour=True,
                armour_ignoring_magical_source=magical)
            result=resolve_attack(attack_request(defender=False,impact_spec=impact),SequenceRandom((1,10,10)))
            self.assertEqual(result.effective_resilience,expected)
            self.assertFalse(result.impact_spec.magical_source)

    def test_duplicate_foreign_or_corrupted_loss_sources_do_not_pass_composition(self):
        base=ResilienceProfile(3,3,non_armour_bonus=1);past=applications(base,2)
        forged=deepcopy(past[0]);object.__setattr__(forged.before,'non_armour_bonus',True)
        for wrong in (past*2,(past[0],replace(past[1],target_id='another')),(forged,),list(past)):
            with self.subTest(wrong=wrong),self.assertRaises((TypeError,ValueError)):
                armour_bane_resilience_from_sources(base,wrong)

    def test_shield_transition_aura_witness_retains_full_payment_current_sources_and_positions(self):
        paid=source(PrayerId.SHIELD_OF_MYRMIDIA)
        witness=NpcShieldPrayerResilienceWitness('ally','battle',(paid,),battlefield())
        base=ResilienceProfile(3,2)
        raw=witness.apply(base)
        after=armour_bane_resilience_from_sources(raw,(application(base),))
        self.assertEqual((raw.total,after.total,after.without_armour),(6,5,3))
        expired=replace(witness,sources=(breached(paid),))
        self.assertEqual(expired.apply(base),base)
        for changes in (dict(battle_id='foreign'),dict(sources=()),
                dict(sources=(source(PrayerId.STAGS_LEAP),)),dict(sources=[paid]),dict(actor_id='absent')):
            with self.subTest(changes=changes),self.assertRaises((TypeError,ValueError,KeyError)):
                replace(witness,**changes)

    def test_npc_shield_drop_and_pickup_rebuild_paid_aura_before_saved_loss(self):
        from towr.domain.spatial_models import SpatialEntityPlacement
        frame=view(loaded=True);enemy=frame.enemy('enemy')
        zone=frame.battlefield.spatial.placement_for('enemy').zone_id
        field=replace(frame.battlefield,spatial=replace(frame.battlefield.spatial,
            placements=(*frame.battlefield.spatial.placements,SpatialEntityPlacement('npc','opposition',zone))))
        paid=source(PrayerId.SHIELD_OF_MYRMIDIA,actor='npc',field=field)
        witness=NpcShieldPrayerResilienceWitness('enemy','battle',(paid,),field)
        base=npc_base_equipment_resilience(frame,'enemy')
        past=(application(base,target='enemy'),)
        damaged=replace(enemy,state=replace(enemy.state,current_resilience=
            armour_bane_resilience_from_sources(witness.apply(base),past)))
        dropped=_with_shield(damaged,False,mount_source=None,armour_bane_sources=past,prayer_resilience=witness)
        recovered=_with_shield(dropped,True,mount_source=None,armour_bane_sources=past,prayer_resilience=witness)
        self.assertEqual(dropped.state.current_resilience.total,base.toughness)
        self.assertEqual(recovered.state.current_resilience,damaged.state.current_resilience)
        self.assertEqual(recovered.state.current_resilience.without_armour,base.toughness)
        self.assertEqual(recovered.definition,enemy.definition)
        self.assertEqual(recovered.state.weapon_inventory,damaged.state.weapon_inventory)
        with self.assertRaises((TypeError,ValueError)):
            _with_shield(damaged,False,mount_source=None,armour_bane_sources=past)


class ShieldRecoveryConditionSourceTests(TestCase):
    def _ready(self,conditions):
        from tests.unit.test_pc_npc_shield import dropped_view,finish_reload_view,reserve_recover
        from towr.domain.turn_models import CombatActionKind
        with patch('towr.domain.pc_melee_result_models.pc_melee_selected_action',return_value=CombatActionKind.IMPROVISE):
            frame=dropped_view()
        finish_reload_view(frame)
        enemy=frame.enemy('enemy')
        frame.enemies=(replace(enemy,state=replace(enemy.state,injury=replace(enemy.state.injury,conditions=conditions))),)
        reserve_recover(frame)
        return frame

    def test_paid_shield_recover_does_not_remove_an_ongoing_prayer_condition(self):
        from towr.domain.condition_models import Condition,ConditionState
        from towr.domain.pc_npc_shield_models import build_npc_shield_pickup,complete_npc_shield_pickup
        from towr.rules.recover_resolution import execute_recover_action
        from tests.unit.test_pc_npc_shield import NeverRoll
        frame=self._ready(ConditionState(frozenset((Condition.STAGGERED,))))
        with patch('towr.domain.pc_prayer_condition_models.pc_prayer_ongoing_conditions',
                return_value=frozenset((Condition.STAGGERED,))):
            request=build_npc_shield_pickup(frame)
            self.assertIsNone(request.choice.staggered_target)
            proof=complete_npc_shield_pickup(frame,request,execute_recover_action(request,NeverRoll()))
        self.assertTrue(proof.enemy.state.injury.conditions.has(Condition.STAGGERED))
        self.assertTrue(proof.enemy.state.holds_shield)
        self.assertTrue(proof.result.round_state.active_turn.action_slots[0].executed)

    def test_removed_prone_cleans_its_actual_until_removed_wound_effect_only(self):
        from towr.domain.condition_models import Condition
        from towr.domain.injury_models import CharacterInjuryState,CharacterWoundRequest,WoundConditionEffect
        from towr.domain.pc_npc_shield_models import build_npc_shield_pickup,_standard_injury
        from towr.rules.injury_resolution import resolve_character_wound
        from towr.rules.wound_effect_resolution import resolve_wound_effect
        from towr.rules.recover_resolution import execute_recover_action
        from tests.unit.test_pc_npc_shield import NeverRoll
        wound=resolve_character_wound(CharacterWoundRequest('actual:leg-spasm',CharacterInjuryState()),SequenceRandom((9,)))
        before=resolve_wound_effect(wound.effect_request,wound.state).state
        frame=self._ready(before.conditions)
        request=build_npc_shield_pickup(frame)
        result=execute_recover_action(request,NeverRoll())
        after=_standard_injury(before,result)
        self.assertFalse(after.conditions.has(Condition.PRONE))
        self.assertFalse(any(type(row) is WoundConditionEffect and row.condition is Condition.PRONE
            for row in after.active_wound_effects))
        self.assertEqual(after.wounds,before.wounds)
        self.assertEqual(len(after.active_wound_effects),len(before.active_wound_effects)-1)

    def test_actual_npc_shield_recover_morr_receipt_preserves_health_and_rejects_stale_body(self):
        from towr.domain.condition_models import Condition,ConditionState
        from towr.domain.faith_morr_body_use_models import MorrNpcShieldRecovery
        from towr.domain.pc_npc_shield_models import build_npc_shield_pickup,complete_npc_shield_pickup
        from towr.rules.recover_resolution import execute_recover_action
        from tests.unit.test_pc_npc_shield import NeverRoll
        frame=self._ready(ConditionState(frozenset((Condition.STAGGERED,))))
        request=build_npc_shield_pickup(frame)
        proof=complete_npc_shield_pickup(frame,request,execute_recover_action(request,NeverRoll()))
        receipt=MorrNpcShieldRecovery('actual:battle',proof)
        self.assertEqual(receipt.state,proof.injury)
        self.assertEqual(receipt.previous_state,proof.previous_injury)
        self.assertEqual(receipt.state.wounds,receipt.previous_state.wounds)
        self.assertEqual(receipt.state.defeated,receipt.previous_state.defeated)
        self.assertEqual(receipt.source_id,request.id)
        forged=deepcopy(proof)
        object.__setattr__(forged.enemy.state.injury,'wounds',1)
        with self.assertRaises((TypeError,ValueError)):
            MorrNpcShieldRecovery('actual:battle',forged)
        stale=deepcopy(proof)
        object.__setattr__(stale.previous_enemy.state.injury,'conditions',ConditionState())
        with self.assertRaises((TypeError,ValueError)):
            MorrNpcShieldRecovery('actual:battle',stale)
