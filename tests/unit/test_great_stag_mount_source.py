"""GM1.1 VII176: complete Great Stag body, rider effects and retained HP."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.support.talent_sources import free_talent
from tests.unit.test_armour_mounts import mounted_view
from tests.unit.test_generated_armour import fixed_space
from tests.unit.test_pc_mount_companion_owner import source
from towr.domain.armour_models import ArmourLoadout,BodyArmour,armour_test_modifiers
from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_update
from towr.domain.pc_back_in_saddle_models import expected_back_in_saddle_move
from towr.domain.pc_companion_effect_models import companion_wound_band_injury
from towr.domain.pc_melee_result_models import PcMeleeStep,initial_pc_melee_state,pc_melee_action_id
from towr.domain.pc_mount_companion_owner import initial_npc_mount_companion_for_source
from towr.domain.pc_mount_companion_sources import mount_companion_profile
from towr.domain.pc_mount_models import (
    CombatMount,RiderKind,GREAT_STAG_KNIGHTS_RULE_ID,GREAT_STAG_FEARSOME_RULE_ID,
    expected_pc_dismount,initial_npc_mount_for_source,mount_resilience_bonus,
    mounted_armour_test_exemptions,mounted_can_fly,pc_mounted_attack_effects,validate_mount_rider,
)
from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import InlineProfile,Skill
from towr.domain.turn_models import CombatSide,CombatTurnStartRequest
from towr.rules.turn_resolution import start_combat_turn


class GreatStagSourceTests(TestCase):
    def test_both_real_natural_weapons_use_their_own_characteristics_and_caps(self):
        profile=mount_companion_profile(CombatMount.GREAT_STAG)
        antlers,trample=profile.definition.attacks
        self.assertEqual((antlers.id,antlers.skill,antlers.test_profile,antlers.damage.base),
            ('antlers',Skill.MELEE,InlineProfile(4,3,8),6))
        self.assertEqual((trample.id,trample.skill,trample.test_profile,trample.damage.base),
            ('trample',Skill.BRAWN,InlineProfile(5,3,10),5))
        self.assertEqual(profile.definition.protection[0].test_profile,InlineProfile(5,4))
        self.assertEqual((profile.definition.resilience.total,profile.definition.wound_limit),(5,3))
        self.assertTrue(profile.fearsome)
        self.assertFalse(profile.can_fly)
        self.assertFalse(profile.undead)
        for field in ('skills','definition'):
            forged=deepcopy(getattr(profile,field))
            object.__setattr__(forged,'brawn' if field=='skills' else 'wound_limit',4)
            with self.assertRaises((ValueError,TypeError)):replace(profile,**{field:forged})

    def test_actual_second_wound_alone_adds_drained_and_preserves_independent_conditions(self):
        profile=mount_companion_profile(CombatMount.GREAT_STAG)
        for wounds in range(4):
            before=ProfileInjuryState(wounds,3,defeated=wounds==3)
            before=replace(before,conditions=before.conditions.with_condition(Condition.STAGGERED))
            after=companion_wound_band_injury(profile,before)
            self.assertEqual(after.wounds,wounds)
            self.assertEqual(after.defeated,wounds==3)
            self.assertEqual(after.conditions.has(Condition.DRAINED),wounds==2)
            self.assertTrue(after.conditions.has(Condition.STAGGERED))

    def test_human_and_elf_eligibility_generation_and_no_added_armour_exemptions(self):
        for rider in (RiderKind.HUMAN,RiderKind.ELF):validate_mount_rider(CombatMount.GREAT_STAG,rider)
        for rider in (None,RiderKind.OTHER):
            with self.assertRaises(ValueError):validate_mount_rider(CombatMount.GREAT_STAG,rider)
        space=fixed_space(mount=(CombatMount.GREAT_STAG,),rider_kind=(RiderKind.HUMAN,RiderKind.ELF),
            barding=(False,True))
        samples=tuple(space.sample(Random(seed)) for seed in range(16))
        self.assertEqual({row.rider_kind for row in samples},{RiderKind.HUMAN,RiderKind.ELF})
        self.assertTrue(all(space.contains(row) for row in samples))
        for actor in ('rider','enemy'):
            state=mounted_view(CombatMount.GREAT_STAG,rider_kind=RiderKind.ELF,actor=actor,
                armour=ArmourLoadout((BodyArmour.FULL_PLATE,),BodyArmour.FULL_PLATE,barding=True))
            self.assertEqual(mount_resilience_bonus(state,actor),3)
            self.assertFalse(mounted_can_fly(state,actor))
            for context in ({},{'oppose_attack':True},{'control_mount':True}):
                modifiers=armour_test_modifiers(state.source.participant(actor).armour if actor=='rider'
                    else state.enemy(actor).definition.generated_components.armour,Skill.ATHLETICS,
                    **mounted_armour_test_exemptions(state,actor,Skill.ATHLETICS,**context))
                self.assertEqual(tuple(row.amount for row in modifiers),(-1,-1))

    def test_rider_charge_and_fearsome_retain_their_distinct_book_sources(self):
        from towr.domain.resolution_models import TargetInjuryPolicy
        state=mounted_view(CombatMount.GREAT_STAG,rider_kind=RiderKind.HUMAN,
            target_policy=TargetInjuryPolicy.MONSTROSITY)
        prone,broken=pc_mounted_attack_effects(state,'rider','enemy',is_charge=True)
        self.assertEqual(prone.rule_id,GREAT_STAG_KNIGHTS_RULE_ID)
        self.assertTrue(prone.affects_monstrosities)
        self.assertEqual((broken.condition,broken.rule_id),(Condition.BROKEN,GREAT_STAG_FEARSOME_RULE_ID))
        self.assertEqual(pc_mounted_attack_effects(state,'rider','enemy',is_charge=False),(broken,))

    def test_arrived_rider_initializer_retains_full_stag_source_on_either_actual_side(self):
        for side in CombatSide:
            npc=fixed_space(mount=(CombatMount.GREAT_STAG,),rider_kind=(RiderKind.ELF,),
                barding=(True,)).sample(Random(1))
            snapshot=npc.participant('actual:arrival',side=side)
            row=initial_npc_mount_companion_for_source(snapshot,initial_npc_mount_for_source(snapshot))
            self.assertIs(row.snapshot.state.side,side)
            self.assertEqual(row.snapshot.state.actor_id,'actual:arrival:mount')
            self.assertEqual(row.snapshot.definition,mount_companion_profile(CombatMount.GREAT_STAG,barding=True).definition)
            self.assertEqual(row.snapshot.state.available_attack_ids,('antlers','trample'))
            self.assertEqual(row.snapshot.state.injury,ProfileInjuryState(0,3))

    def test_numeric_healing_recognises_own_second_wound_drained_cause_on_both_sides(self):
        from towr.domain.pc_miracle_patient_models import miracle_profile_wound_conditions
        original=initial_pc_melee_state(source(CombatMount.GREAT_STAG))
        for actor in ('pc1:mount','minion1:mount'):
            for wounds in (1,2):
                before=ProfileInjuryState(wounds,3)
                before=replace(before,conditions=before.conditions.with_condition(Condition.DRAINED))
                prepared=replace(original,**pc_actor_npc_update(original,actor,injury=before))
                self.assertEqual(miracle_profile_wound_conditions(prepared,actor),
                    frozenset((Condition.DRAINED,)) if wounds==2 else frozenset())

    def test_real_dismount_retention_and_remount_receipts_preserve_prepared_own_second_wound(self):
        # A prepared injury prefix, then actual receipts. No fabricated Attack,
        # healing, resampling, free action, or full-native-trial claim.
        for npc in (False,True):
            battle=source(CombatMount.GREAT_STAG)
            actor='minion1' if npc else 'pc1'
            talent=free_talent(TalentId.BACK_IN_THE_SADDLE)
            if npc:
                original=battle.enemies[0].definition.generated_components
                battle=replace(battle,enemies=(replace(original,talents=(talent,)).participant(actor),))
            else:battle=replace(battle,party=(replace(battle.party[0],talents=(talent,)),))
            battle=replace(battle,facts=replace(battle.facts,all_opponents_close=False),
                battlefield=replace(battle.battlefield,initial_range=R.SHORT))
            state=initial_pc_melee_state(battle)
            own=companion_wound_band_injury(mount_companion_profile(CombatMount.GREAT_STAG),ProfileInjuryState(2,3))
            state=replace(state,**pc_actor_npc_update(state,actor+':mount',injury=own))
            injury=pc_actor_injury(state,actor)
            injury=replace(injury,conditions=injury.conditions.with_condition(Condition.PRONE))
            if npc:state=replace(state,**pc_actor_npc_update(state,actor,injury=injury))
            else:state=replace(state,party=(replace(state.party[0],injury=injury),))
            state=PcMeleeStep(state,expected_pc_dismount(state)).state
            retention=expected_pc_mount_retention(state)
            state=PcMeleeStep(state,retention).state
            self.assertEqual(pc_actor_injury(state,actor+':mount'),own)
            if npc:state=replace(state,round_state=replace(state.round_state,completed_turn_entity_ids=('pc1',)))
            state=PcMeleeStep(state,start_combat_turn(CombatTurnStartRequest(
                pc_melee_action_id(state,actor)+':start',state.round_state,actor))).state
            remount=expected_back_in_saddle_move(state)
            self.assertIsNotNone(remount)
            after=PcMeleeStep(state,remount).state
            self.assertEqual(pc_actor_injury(after,actor+':mount'),own)
            self.assertFalse(pc_actor_injury(after,actor).conditions.has(Condition.DRAINED))
            self.assertEqual(mount_resilience_bonus(after,actor),2)
            self.assertFalse(after.round_state.active_turn.action_slots)
