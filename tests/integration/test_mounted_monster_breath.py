"""Dragon breath is one native paid action, with actual physical Zone victims."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_mounted_monster_attack_series import mounted_attacker_battle
from tests.support.magic_weapon_battles import run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.pc_monster_breath_models import (
    DESICCATION_BREATH_RULE_ID, MonsterBreathDeclaration, PcMonsterBreathProof,
    SOPORIFIC_BREATH_RULE_ID,
)
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.pc_necropolis_curse_models import NECROPOLIS_CURSE_RULE_ID
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, PcWeaponAreaEndProof, PcWeaponHazardCompletionProof
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind
from towr.engine.pc_melee_runner import complete_pc_melee_step


def forest_breath(*, rounds=1, zone=0):
    source = mounted_attacker_battle(pc=True,kind=CombatMount.FOREST_DRAGON)
    battle = replace(source.battlefield,monster_breaths=tuple(
        MonsterBreathDeclaration('pc',number,zone,'gm:breath') for number in range(1,rounds+1)))
    return replace(source,battlefield=battle,max_rounds=rounds)


def breath_steps(result,kind):
    return tuple(step for step in result.steps if type(proof := pc_melee_proof_event(step.proof)) is kind)


class MonsterBreathTests(PcPreparedAssertions, TestCase):
    def test_paid_forest_breath_freezes_all_bodies_in_zone(self):
        source = forest_breath()
        result = run_native(self,source,Constant(1))
        step, = breath_steps(result,PcMonsterBreathProof)
        breath = step.proof
        self.assertEqual(breath.rule_id,SOPORIFIC_BREATH_RULE_ID)
        self.assertEqual(breath.receipt.declaration.kind,CombatActionKind.IMPROVISE)
        self.assertEqual(tuple(row[0] for row in breath.targets),('pc','pc:mount',source.enemy_activation_order[0]))
        hazards = breath_steps(result,PcWeaponHazardProof)
        self.assertEqual(tuple(row.proof.request.actor_id for row in hazards),tuple(row[0] for row in breath.targets))
        for row in hazards:
            self.assertEqual(row.proof.request.event_id,breath.id)
            self.assertIs(row.proof.request.exposure.avoidance_skill,Skill.ENDURANCE)
            self.assertEqual(row.proof.request.exposure.rating,2)
            self.assertTrue(row.proof.result.avoided)
        end, = breath_steps(result,PcWeaponAreaEndProof)
        self.assertEqual(end.proof.action_id,breath.id)
        self.assertEqual(step.state.round_state.active_turn.action_slots[0].execution,breath.receipt)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source,replace(breath,targets=breath.targets[:-1]))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.state,breath)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_soporific_failure_applies_condition_after_profile_wound(self):
        source = forest_breath(zone=1)
        # Put a high-Wound opponent in the adjacent target Zone; caster and animal stay outside.
        from towr.domain.monstrosity_models import MonstrositySource,MonstrosityReactionKind
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        old = source.enemies[0]
        npc = replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=8,monstrosity=MonstrositySource(1,MonstrosityReactionKind.UNDEAD,'gm:monster'))
        source = replace(source,battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM),
            facts=replace(source.facts,all_opponents_close=False),enemies=(npc.participant(old.state.actor_id),))
        result = run_native(self,source,Constant(10))
        hazard, = breath_steps(result,PcWeaponHazardProof)
        self.assertEqual(hazard.proof.result.shortfall,2)
        self.assertEqual(hazard.proof.result.failure_conditions,(Condition.DRAINED,))
        self.assertTrue(hazard.proof.result.state.conditions.has(Condition.DRAINED))
        self.assertEqual(hazard.proof.result.profile_wound.wounds_inflicted,2)

    def test_bone_dragon_breath_is_willpower_hazard_and_empty_zone_costs_action(self):
        source = forest_breath(zone=-1)
        member = source.party[0]
        member = replace(member,mount=CombatMount.BONE_DRAGON,rider_kind=RiderKind.LICHE,
            pc=replace(member.pc,reason=3,willpower=3))
        enemy = source.enemies[0]
        npc = replace(enemy.definition.generated_components,reason=3,willpower=3)
        source = replace(source,party=(member,),enemies=(npc.participant(enemy.state.actor_id),))
        result = run_native(self,source,Constant(1))
        step, = breath_steps(result,PcMonsterBreathProof)
        self.assertEqual(step.proof.rule_id,DESICCATION_BREATH_RULE_ID)
        self.assertEqual(step.proof.targets,())
        self.assertEqual(breath_steps(result,PcWeaponHazardProof),())
        self.assertEqual(len(breath_steps(result,PcWeaponAreaEndProof)),1)

    def test_soporific_real_wound_completion_and_repeated_drained(self):
        from towr.domain.monstrosity_models import MonstrositySource,MonstrosityReactionKind
        from towr.domain.resolution_models import TargetInjuryPolicy
        source = forest_breath(rounds=2)
        old = source.enemies[0]
        npc = replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=8,monstrosity=MonstrositySource(1,MonstrosityReactionKind.UNDEAD,'gm:monster'))
        source = replace(source,enemies=(npc.participant(old.state.actor_id),))
        result = run_native(self,source,Constant(6))
        first,second = breath_steps(result,PcWeaponHazardCompletionProof)
        self.assertEqual(first.proof.result.failure_conditions,(Condition.DRAINED,))
        self.assertEqual(second.proof.result.failure_conditions,(Condition.DEFENCELESS,))
        self.assertTrue(first.state.participant('pc').injury.conditions.has(Condition.DRAINED))
        from towr.domain.pc_condition_recover_models import active_transient_conditions
        self.assertIn(Condition.DRAINED,active_transient_conditions(first.state,'pc'))
        self.assertTrue(second.state.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertTrue(second.state.participant('pc').injury.conditions.has(Condition.DEFENCELESS))
        for actor in ('pc:mount',old.state.actor_id):
            hazards = tuple(row.proof for row in breath_steps(result,PcWeaponHazardProof)
                if row.proof.request.actor_id == actor)
            self.assertEqual(tuple(row.result.failure_conditions for row in hazards),
                ((Condition.DRAINED,),(Condition.DEFENCELESS,)))
        self.assert_same(source,factory=lambda _:Constant(6))

    def test_detached_bone_dragon_can_pay_own_action_next_round(self):
        from tests.integration.test_mounted_monster_native import mounted_target_battle
        from towr.domain.resolution_models import UndeadMonstrosityReactionChoice
        source = mounted_target_battle(rounds=2,kind=CombatMount.BONE_DRAGON,
            choose_target=False,choose_reaction=True)
        actor=source.enemy_activation_order[0]
        member=source.party[0]
        old=source.enemies[0]
        npc=replace(old.definition.generated_components,reason=3,willpower=3)
        source=replace(source,party=(replace(member,pc=replace(member.pc,reason=3,willpower=3)),),
            enemies=(npc.participant(actor),),monstrosity_reactions=(replace(source.monstrosity_reactions[0],
                undead_outcome=UndeadMonstrosityReactionChoice.FALL_PRONE),),
            battlefield=replace(source.battlefield,monster_breaths=(
                MonsterBreathDeclaration(actor+':mount',2,0,'gm:breath'),)))
        result=run_native(self,source,Constant(1))
        step,=breath_steps(result,PcMonsterBreathProof)
        proof=step.proof
        self.assertEqual(proof.actor_id,actor+':mount')
        self.assertEqual(proof.receipt.round_number,2)
        self.assertEqual(proof.rule_id,DESICCATION_BREATH_RULE_ID)
        hazards=breath_steps(result,PcWeaponHazardProof)
        curse, *breath = (row.proof.request for row in hazards)
        self.assertEqual((curse.actor_id, curse.exposure.rule_id), ('pc', NECROPOLIS_CURSE_RULE_ID))
        self.assertNotEqual(curse.event_id, proof.id)
        self.assertEqual(tuple(request.actor_id for request in breath), ('pc',actor+':mount'))
        for request in breath:
            self.assertEqual(request.event_id, proof.id)
            self.assertEqual(request.exposure.rule_id, DESICCATION_BREATH_RULE_ID)
        for row in hazards:
            self.assertEqual(row.proof.request.exposure.rating,3)
            self.assertIs(row.proof.request.exposure.avoidance_skill,Skill.WILLPOWER)
            self.assertIsNone(row.proof.glorious)

    def test_morr_protected_character_retains_actual_breath_conditions(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn,commit,start_attack,strike
        from tests.support.magic_weapon_battles import magic_battle
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.domain.faith_scene_models import FaithCreatureFact
        from towr.domain.faith_morr_falling_models import MorrFallingConditions
        from towr.domain.pc_monster_breath_models import current_monster_breath
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_melee_runner import _Decisions
        source=patient_scene(enemy_count=1)
        actor=source.enemy_activation_order[0]
        npc=replace(magic_battle('sword').enemies[0].definition.generated_components,
            mount=CombatMount.FOREST_DRAGON,rider_kind=RiderKind.WOOD_ELF)
        context=replace(source.battlefield.faith_context,
            creatures=tuple(FaithCreatureFact(i,False) for i in ('patient','pc',actor)),
            terminal_wounds=(*terminal_facts('pc'),*(replace(row,id='patient:'+row.id) for row in terminal_facts('patient'))))
        source=replace(source,enemies=(npc.participant(actor),),facts=replace(source.facts,unmounted=False),
            battlefield=replace(source.battlefield,faith_context=context,
                monster_breaths=(MonsterBreathDeclaration(actor,1,0,'gm:breath'),)))
        state=finish_turn(paid_patient(source))
        state=strike(start_attack(state),attacker_value=10)
        while state.pending or state.pending_wound is not None:
            state=commit(state,resolve_pending_pc_step(state,Constant(6),_Decisions()))
        state=start_attack(finish_turn(state))
        state=commit(state,resolve_reserved_pc_step(state,Constant(6),_Decisions()))
        self.assertIsNotNone(current_monster_breath(state))
        for _ in range(25):
            proof=resolve_pc_reaction_step(state,Constant(6),_Decisions()) or resolve_pending_pc_step(state,Constant(6),_Decisions())
            if proof is None:break
            state=commit(state,proof)
        self.assertIsNone(current_monster_breath(state))
        ward,=state.morr_protections
        self.assertEqual(ward.target_id,'patient')
        self.assertEqual(ward.state,state.participant('patient').injury)
        receipt,=tuple(entry for entry in ward.entries if type(entry) is MorrFallingConditions)
        self.assertIs(type(receipt.proof),PcWeaponHazardCompletionProof)
        self.assertTrue(receipt.state.conditions.has(Condition.DRAINED))

    def test_martyr_transfers_wound_but_preserves_original_breath_condition(self):
        from tests.integration.test_pc_martyr_native import scene
        from tests.integration.test_pc_morr_combat import finish_turn,commit,start_attack,strike
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_martyr_models import PcMartyrReturnProof
        from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_monster_breath_models import current_monster_breath
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_melee_runner import _Decisions
        source=scene()
        actor=source.enemy_activation_order[0]
        npc=replace(magic_battle('sword').enemies[0].definition.generated_components,
            mount=CombatMount.FOREST_DRAGON,rider_kind=RiderKind.WOOD_ELF)
        source=replace(source,enemies=(npc.participant(actor),),facts=replace(source.facts,unmounted=False),
            battlefield=replace(source.battlefield,monster_breaths=(MonsterBreathDeclaration(actor,1,0,'gm:breath'),)))
        state=prepare_pc_melee_state(source)
        action=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.MARTYR,('patient',)))
        state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
        state=strike(start_attack(finish_turn(state)),attacker_value=10)
        while state.pending or state.pending_wound is not None:
            state=commit(state,resolve_pending_pc_step(state,Constant(6),_Decisions()))
        state=start_attack(finish_turn(state))
        state=commit(state,resolve_reserved_pc_step(state,Constant(6),_Decisions()))
        returned=None
        for _ in range(35):
            proof=resolve_pc_reaction_step(state,Constant(6),_Decisions()) or resolve_pending_pc_step(state,Constant(6),_Decisions())
            if proof is None:break
            state=commit(state,proof)
            if type(proof) is PcMartyrReturnProof:
                returned=proof
                self.assertEqual(state.participant('patient').injury.wounds,())
                self.assertTrue(state.participant('patient').injury.conditions.has(Condition.DRAINED))
        self.assertIsNotNone(returned)
        self.assertEqual(returned.hazard_completion.failure_conditions,(Condition.DRAINED,))
        self.assertIsNone(current_monster_breath(state))
