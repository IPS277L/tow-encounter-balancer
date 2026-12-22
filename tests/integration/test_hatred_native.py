"""Hatred is a real passive source and shared Test context, never a roster switch."""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.unit.test_hatred_source import hatred_source
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition, ConditionState, ConditionImmunity
from towr.domain.hatred_models import GroupMembership, HatredGroupKind, HATRED_MELEE_RULE_ID, HATRED_DISTRACTION_RULE_ID
from towr.domain.pc_hatred_models import (PcHatredProof, expected_pc_hatred,
    pc_hatred_melee_modifiers, pc_hatred_distraction_modifiers)
from towr.domain.pc_melee_result_models import PcMeleeStep, initial_pc_melee_state, _pc_test, pc_melee_proof_event
from towr.domain.test_models import Skill, DiceModifier
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario, apply_pc_melee_step


MEMBERSHIP=(GroupMembership('town-watch', HatredGroupKind.FACTION, 'gm:watch'),)
HATRED=(hatred_source(),)


def hatred_battle(*, all_sides=False, rounds=1):
    source=automatic_source(pc_count=1,enemy_count=1,rounds=rounds)
    member=replace(source.party[0],talents=HATRED,groups=MEMBERSHIP)
    creature=replace(npc(),talents=HATRED if all_sides else (),groups=MEMBERSHIP)
    enemy=creature.participant('minion1')
    allies=() if not all_sides else (creature.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),)
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    decisions=() if not all_sides else (
        MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
        MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True))
    return replace(source,party=(member,),enemies=(enemy,),npc_allies=allies,
        enemy_target_priority=('pc1','ally') if all_sides else ('pc1',),npc_defeat_decisions=decisions)


def settled(source):
    before=initial_pc_melee_state(source)
    proof=expected_pc_hatred(before)
    return before,PcMeleeStep(before,proof)


def grouped_enemy(enemy):
    components=enemy.definition.generated_components
    if components is None:
        return replace(enemy,definition=replace(enemy.definition,groups=MEMBERSHIP))
    return replace(components,groups=MEMBERSHIP).participant(enemy.state.actor_id,side=enemy.state.side)


class HatredNativeTests(PcPreparedAssertions, TestCase):
    def test_passive_all_sides_keep_actual_sources_conditions_no_rng_and_cold_once(self):
        before,step=settled(hatred_battle(all_sides=True))
        self.assertIs(type(step.proof),PcHatredProof)
        self.assertEqual(tuple(row.actor_id for row in step.state.hatred),('pc1','minion1','ally'))
        for row in step.state.hatred:
            self.assertTrue(row.owns_condition)
            self.assertFalse(row.external_condition)
        from towr.domain.pc_actor_models import pc_actor_injury
        for actor in ('pc1','minion1','ally'):
            self.assertTrue(pc_actor_injury(step.state,actor).conditions.has(Condition.DISTRACTED))
        self.assertEqual(before.round_state,step.state.round_state)
        self.assertEqual(step.state.faith_actors,())
        self.assertEqual(step.state.faith_combat_steps,())
        self.assertIsNone(expected_pc_hatred(step.state))
        self.assertEqual(PcMeleeStep(*deepcopy((before,step.proof))).state,step.state)
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(step.state,step.proof)

    def test_real_melee_opponent_and_nonopposed_help_have_distinct_modifiers(self):
        _,step=settled(hatred_battle(all_sides=True))
        state=step.state
        bonus=DiceModifier(HATRED_MELEE_RULE_ID,1)
        penalty=DiceModifier(HATRED_DISTRACTION_RULE_ID,-1)
        for actor,target in (('pc1','minion1'),('ally','minion1'),('minion1','pc1')):
            self.assertEqual(pc_hatred_melee_modifiers(state,actor,target,Skill.MELEE),(bonus,))
            self.assertEqual(pc_hatred_distraction_modifiers(state,actor,(target,)),())
            self.assertEqual(pc_hatred_distraction_modifiers(state,actor),(penalty,))
            self.assertEqual(pc_hatred_melee_modifiers(state,actor,None,Skill.MELEE),())
        attack=_pc_test(state,'pc1','actual:attack',Skill.MELEE,attack=True,focus_actor_id='minion1')
        protection=_pc_test(state,'pc1','actual:opposition',Skill.MELEE,oppose_attack=True,
            incoming_attack_skill=Skill.SHOOTING,focus_actor_id='minion1')
        help_test=_pc_test(state,'pc1','actual:help',Skill.MELEE,focus_actor_id='minion1')
        self.assertIn(bonus,attack.dice_modifiers)
        self.assertIn(bonus,protection.dice_modifiers)
        self.assertNotIn(bonus,help_test.dice_modifiers)
        from towr.domain.pc_generated_equipment import npc_protection_test
        profile,npc_protection=npc_protection_test(state,'minion1','pc1','npc:actual:opposition',
            attack_skill=Skill.SHOOTING)
        self.assertIs(profile.skill,Skill.MELEE)
        self.assertIn(bonus,npc_protection.dice_modifiers)

    def test_noncombat_npc_physical_help_and_champion_tests_keep_one_penalty(self):
        from towr.domain.pc_falling_models import prepare_physical_test
        from towr.domain.pc_extinguish_models import _extinguish_test
        from towr.domain.pc_npc_normal_help_models import npc_help_test
        from towr.domain.pc_npc_champion_models import npc_champion_test
        from towr.domain.pc_prayer_action_models import pc_prayer_test_request
        from towr.domain.resolution_models import TargetInjuryPolicy
        source=hatred_battle(all_sides=True)
        creature=replace(source.enemies[0].definition.generated_components,
            injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)
        source=replace(source,enemies=(creature.participant('minion1'),),
            npc_allies=(creature.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            npc_defeat_decisions=())
        _,step=settled(source)
        state=step.state
        penalty=DiceModifier(HATRED_DISTRACTION_RULE_ID,-1)
        for request in (prepare_physical_test(state,'minion1','hazard:athletics',Skill.ATHLETICS),
                _extinguish_test(state,'minion1','fire:athletics',Skill.ATHLETICS),
                npc_champion_test(state,'minion1','injury:endurance',Skill.ENDURANCE),
                pc_prayer_test_request(state,'minion1','prayer:endurance',Skill.ENDURANCE).test,
                npc_help_test(state,'minion1','help:unknown-focus',Skill.MELEE)):
            self.assertEqual(request.dice_modifiers.count(penalty),1)
            self.assertNotIn(DiceModifier(HATRED_MELEE_RULE_ID,1),request.dice_modifiers)
        focused=npc_help_test(state,'minion1','help:group-focus',Skill.MELEE,focus_actor_id='ally')
        self.assertNotIn(penalty,focused.dice_modifiers)
        self.assertNotIn(DiceModifier(HATRED_MELEE_RULE_ID,1),focused.dice_modifiers)

    def test_full_native_and_prepared_paths_keep_same_rng_proofs_and_outcome(self):
        self.assert_same(hatred_battle(all_sides=True))

    def test_full_native_history_replays_and_keeps_real_attack_bonus(self):
        result=run_pc_melee_scenario(hatred_battle(),Random(42))
        state=initial_pc_melee_state(result.source)
        for step in result.steps:
            state=apply_pc_melee_step(state,step)
        self.assertEqual(state,result.state)
        self.assertTrue(any(type(pc_melee_proof_event(row)) is PcHatredProof for row in state.history))

    def test_blinded_loss_of_sight_removes_only_own_condition(self):
        # These are explicit preparation snapshots; no invented transition is
        # presented as a completed native encounter or as mortality evidence.
        _,step=settled(hatred_battle())
        state=step.state
        member=state.party[0]
        blinded=replace(member,injury=replace(member.injury,conditions=
            member.injury.conditions.with_condition(Condition.BLINDED).with_condition(Condition.STAGGERED)))
        before=replace(state,party=(blinded,))
        refresh=expected_pc_hatred(before)
        after=PcMeleeStep(before,refresh).state
        conditions=after.party[0].injury.conditions
        self.assertFalse(conditions.has(Condition.DISTRACTED))
        self.assertTrue(conditions.has(Condition.BLINDED))
        self.assertTrue(conditions.has(Condition.STAGGERED))
        self.assertEqual(after.hatred[0].visible_enemy_ids,())
        self.assertEqual(pc_hatred_distraction_modifiers(after,'pc1'),())

    def test_real_killed_and_knocked_out_profiles_have_distinct_living_visibility(self):
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_melee_result_models import PcMeleeScenarioResult
        source=hatred_battle()
        pc=source.party[0]
        pc=replace(pc,pc=replace(pc.pc,weapon_skill=6,strength=10,melee=6))
        enemy=replace(npc(),weapon_skill=1,strength=1,toughness=1,agility=1,melee=2,
            defence=2,athletics=2,groups=MEMBERSHIP).participant('minion1')
        for disposition,alive in ((NpcDefeatDisposition.KILLED,False),(NpcDefeatDisposition.KNOCKED_OUT,True)):
            with self.subTest(disposition=disposition):
                member=replace(pc,defeat_decisions=tuple(replace(row,disposition=disposition)
                    for row in pc.defeat_decisions))
                rng=ScriptedD10([1]*7+[10])
                result=run_pc_melee_scenario(replace(source,party=(member,),enemies=(enemy,)),rng)
                rng.assert_exhausted()
                self.assertEqual(result.state.hatred[0].owns_condition,alive)
                self.assertEqual(result.state.party[0].injury.conditions.has(Condition.DISTRACTED),alive)
                if not alive:
                    self.assertIs(type(pc_melee_proof_event(result.steps[-1].proof)),PcHatredProof)
                    with self.assertRaises((ValueError,TypeError)):
                        PcMeleeScenarioResult(result.source,result.steps[:-1],result.outcome)

    def test_actual_visibility_and_darkness_sources_do_not_invent_sight(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_scene_feature_models import PcVisibilityFact
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        source=hatred_battle()
        for battlefield in (PcBattlefieldSpec(R.CLOSE,R.LONG,
                visibility=(PcVisibilityFact('pc1','minion1',False),)),
                PcBattlefieldSpec(R.LONG,R.LONG,darkness=True)):
            with self.subTest(battlefield=battlefield):
                before,step=settled(replace(source,battlefield=battlefield,
                    facts=replace(source.facts,can_leave_zone=True,
                        all_opponents_close=battlefield.initial_range is R.CLOSE)))
                self.assertEqual(step.proof.changes,())
                self.assertEqual(step.state.hatred[0].visible_enemy_ids,())
                self.assertFalse(step.state.party[0].injury.conditions.has(Condition.DISTRACTED))

    def test_drained_suppresses_bonus_and_questing_immunity_does_not(self):
        _,step=settled(hatred_battle())
        member=step.state.party[0]
        drained=replace(step.state,party=(replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.DRAINED))),))
        self.assertEqual(pc_hatred_melee_modifiers(drained,'pc1','minion1',Skill.MELEE),())
        from tests.integration.test_knightly_vows_native import vow_source
        source=vow_source(grail=False)
        source=replace(source,party=(replace(source.party[0],talents=(*source.party[0].talents,*HATRED)),),
            enemies=(grouped_enemy(source.enemies[0]),))
        _,immune=settled(source)
        self.assertFalse(immune.state.party[0].injury.conditions.has(Condition.DISTRACTED))
        self.assertEqual(pc_hatred_distraction_modifiers(immune.state,'pc1'),())
        self.assertEqual(pc_hatred_melee_modifiers(immune.state,'pc1','minion1',Skill.MELEE),
            (DiceModifier(HATRED_MELEE_RULE_ID,1),))

    def test_removal_cannot_cure_the_continuing_visible_source_or_erase_external_condition(self):
        _,step=settled(hatred_battle())
        state=step.state
        member=state.party[0]
        cleared=replace(state,party=(replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.without_condition(Condition.DISTRACTED))),))
        reapplied=PcMeleeStep(cleared,expected_pc_hatred(cleared)).state
        self.assertTrue(reapplied.party[0].injury.conditions.has(Condition.DISTRACTED))
        fresh=initial_pc_melee_state(hatred_battle())
        external=replace(fresh,party=(replace(fresh.party[0],injury=replace(fresh.party[0].injury,
            conditions=fresh.party[0].injury.conditions.with_condition(Condition.DISTRACTED))),))
        retained=PcMeleeStep(external,expected_pc_hatred(external)).state
        self.assertTrue(retained.hatred[0].external_condition)
        self.assertFalse(retained.hatred[0].replaced_by_focus)
        blind=replace(retained,party=(replace(retained.party[0],injury=replace(retained.party[0].injury,
            conditions=retained.party[0].injury.conditions.with_condition(Condition.BLINDED))),))
        removed=PcMeleeStep(blind,expected_pc_hatred(blind)).state
        self.assertTrue(removed.party[0].injury.conditions.has(Condition.DISTRACTED))

    def test_faith_and_actual_morr_body_keep_typed_passive_condition_receipt(self):
        from tests.integration.test_pc_initial_morr_prayer import allied_source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.faith_morr_hatred_models import MorrHatredConditions
        source=allied_source()
        source=replace(source,party=(replace(source.party[0],talents=HATRED),),
            enemies=tuple(grouped_enemy(enemy) for enemy in source.enemies))
        before=prepare_pc_melee_state(source)
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(before,'ally','pc'))
        protected=PcMeleeStep(before,paid).state
        step=complete_pc_melee_step(protected,expected_pc_hatred(protected))
        self.assertIs(type(step.proof),PcFaithCombatProof)
        self.assertIs(type(step.proof.proof),PcHatredProof)
        entry=step.state.morr_protections[0].entries[-1]
        self.assertIs(type(entry),MorrHatredConditions)
        self.assertEqual(entry.state,step.state.participant('pc').injury)
        self.assertEqual(protected.round_state,step.state.round_state)
        self.assertEqual(PcMeleeStep(*deepcopy((protected,step.proof))).state,step.state)

    def test_new_actual_wound_focus_replaces_hatred_then_death_restores_its_group(self):
        from tests.unit.test_m42_pc_brewguard_execution import scene
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_npc_distraction_models import PcNpcDistractionExpiredProof,DISTRACTED_TEST_RULE_ID
        source=scene(pcs=2,rounds=3)
        enemy=source.enemies[0]
        source=replace(source,party=(source.party[0],replace(source.party[1],groups=MEMBERSHIP)),
            enemies=(replace(enemy,definition=replace(enemy.definition,talents=HATRED)),))
        second_pc_miss=[10]*3+[1]*3
        values=([1]*3+[10]*3+second_pc_miss+[1]*4+[10]*3+[1]
            +[10]*3+[1]*4+second_pc_miss+[1]*4+[10]*3+[1,1]
            +[10]*3+[1]*4+second_pc_miss+[1]*4+[10]*3+[10]*3)
        rng=ScriptedD10(values)
        result=run_pc_melee_scenario(source,rng)
        rng.assert_exhausted()
        proofs=tuple(pc_melee_proof_event(step.proof) for step in result.steps)
        refreshes=tuple(proof for proof in proofs if type(proof) is PcHatredProof)
        self.assertTrue(refreshes[0].rows[0].owns_condition)
        replaced=next(proof for proof in refreshes if proof.rows[0].external_condition)
        self.assertFalse(replaced.rows[0].owns_condition)
        self.assertTrue(replaced.rows[0].replaced_by_focus)
        forged=replace(replaced)
        object.__setattr__(forged,'rows',(replace(replaced.rows[0],replaced_by_focus=False),))
        with self.assertRaises(ValueError):
            PcMeleeStep(replaced.source,forged)
        self.assertEqual(pc_hatred_distraction_modifiers(replaced.source,'brewguard1',('pc1',)),())
        from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
        self.assertEqual(pc_npc_distraction_test_modifiers(replaced.source,'brewguard1','pc1'),())
        self.assertEqual(pc_npc_distraction_test_modifiers(replaced.source,'brewguard1','pc2'),
            (DiceModifier(DISTRACTED_TEST_RULE_ID,-1),))
        expiry=next(index for index,proof in enumerate(proofs) if type(proof) is PcNpcDistractionExpiredProof)
        resumed=next(proof for proof in proofs[expiry+1:] if type(proof) is PcHatredProof)
        self.assertTrue(resumed.rows[0].owns_condition)
        self.assertFalse(resumed.rows[0].replaced_by_focus)
        self.assertEqual(resumed.changes, ())
        self.assertEqual(resumed.rows[0].visible_enemy_ids,('pc2',))
        self.assertEqual(pc_hatred_distraction_modifiers(result.state,'brewguard1',('pc2',)),())
        self.assertEqual(pc_hatred_distraction_modifiers(result.state,'brewguard1'),
            (DiceModifier(HATRED_DISTRACTION_RULE_ID,-1),))
        self.assertTrue(result.state.enemy('brewguard1').state.injury.conditions.has(Condition.DISTRACTED))

    def test_paid_arrival_uses_its_own_acquisition_groups_and_actual_present_enemies(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        from towr.domain.pc_hatred_models import actor_group_memberships
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        spec=offer.reinforcements[1]
        spec=replace(spec,npc=replace(spec.npc,talents=HATRED,groups=MEMBERSHIP))
        source=replace(source,enemies=tuple(grouped_enemy(enemy) for enemy in source.enemies),
            battlefield=replace(source.battlefield,faith_context=replace(context,
                miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        before=prepare_pc_melee_state(source)
        self.assertIsNone(expected_pc_hatred(before))
        arrival=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=arrival.reinforcements[0].source.actor_id
        step=complete_pc_melee_step(arrival,expected_pc_hatred(arrival))
        self.assertEqual(step.state.hatred[0].actor_id,actor)
        self.assertEqual(step.state.hatred[0].talent,HATRED[0])
        self.assertEqual(step.state.hatred[0].visible_enemy_ids,('minion1',))
        self.assertEqual(actor_group_memberships(step.state,actor),MEMBERSHIP)
        self.assertNotIn(actor,source.npc_activation_order)
        self.assertEqual(arrival.round_state,step.state.round_state)
        self.assertEqual(PcMeleeStep(*deepcopy((arrival,step.proof))).state,step.state)

    def test_native_bank_and_complete_membership_confirmation_cannot_be_forged(self):
        before,step=settled(hatred_battle())
        with self.assertRaises((ValueError,TypeError)):
            replace(step.state,hatred=())
        forged=deepcopy(step.proof)
        object.__setattr__(forged.rows[0],'owns_condition',1)
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(before,forged)
        alien=deepcopy(step.proof)
        object.__setattr__(alien.source.source.enemies[0].definition.groups[0],
            'gm_confirmation_id','gm:other-full-membership')
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(before,alien)

