"""Actual Demigryph/Fearsome/Give Ground causes Broken turns, without injection."""
from dataclasses import replace
import json
from random import Random
import unittest

from tests.support.magic_weapon_battles import magic_battle,run_native
from towr.domain.condition_models import Condition
from towr.domain.pc_broken_battlefield_models import (
    PcBrokenMoveProof,PcBrokenRunProof,PcBrokenBlockedProof,PcBrokenBlockReason,
)
from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
from towr.domain.pc_give_ground_models import PcGiveGroundProof,PcAfterGiveGroundProof
from towr.domain.pc_melee_result_models import PcAttackProof,PcRecoverProof,PcIncapacitatedTurnEndProof
from towr.domain.pc_battlefield_movement_models import PcBattlefieldRecoverProof,PcBattlefieldMoveProof
from towr.domain.pc_mount_models import CombatMount,RiderKind,DEMIGRYPH_FEARSOME_RULE_ID
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,ABLAZE_HAZARD_RULE_ID
from towr.domain.test_models import Skill


def mounted(source,actor):
    if actor in source.pc_activation_order:
        party=tuple(replace(member,mount=CombatMount.DEMIGRYPH,rider_kind=RiderKind.HUMAN)
            if member.actor_id==actor else member for member in source.party)
        return replace(source,party=party,facts=replace(source.facts,unmounted=False))
    enemies=tuple(replace(enemy.definition.generated_components,mount=CombatMount.DEMIGRYPH,
        rider_kind=RiderKind.HUMAN).participant(actor) if enemy.state.actor_id==actor else enemy
        for enemy in source.enemies)
    return replace(source,enemies=enemies,facts=replace(source.facts,unmounted=False))


def injury(state,actor):
    return state.participant(actor).injury if actor in state.source.pc_activation_order else state.enemy(actor).state.injury


class BrokenBattlefieldNativeTests(unittest.TestCase):
    def test_self_recover_after_ordinary_retreat_uses_the_supplied_willpower(self):
        from tests.integration.test_distract_native import first_step
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.pc_melee_scripted import ScriptedD10
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.pc_broken_battlefield_models import pc_broken_has_enemy_in_zone
        from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
        for npc in (False,True):
            with self.subTest(npc=npc):
                source = magic_battle('staff')
                if npc:
                    actor = source.enemy_activation_order[0]
                    profile = replace(source.enemies[0].definition.generated_components,reason=3,willpower=5)
                    source = replace(source,enemies=(profile.participant(actor),))
                else:
                    member, = source.party
                    actor = member.actor_id
                    source = replace(source,party=(replace(member,pc=replace(member.pc,reason=3,willpower=5)),))
                dose = exposure(target=actor,anchor_actor_id=actor,failure_conditions=(Condition.BROKEN,Condition.STAGGERED))
                source = replace(source,battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
                move = first_step(source,PcBrokenMoveProof,rng=Constant(10))
                self.assertTrue(pc_broken_has_enemy_in_zone(move.source,actor))
                self.assertFalse(pc_broken_has_enemy_in_zone(move.state,actor))
                for die in (1,10):
                    rolls = ScriptedD10((die,)*3)
                    step = first_step(source,PcConditionRecoverProof,before=move.state,rng=rolls)
                    rolls.assert_exhausted()
                    proof = pc_melee_proof_event(step.proof)
                    self.assertIs(proof.request.choice.test_skill,Skill.WILLPOWER)
                    self.assertEqual((proof.actor_id,proof.target_id),(actor,actor))
                    self.assertIsNone(proof.request.valour)
                    self.assertEqual(proof.result.resolution.removed,die == 1)
                    self.assertTrue(injury(step.state,actor).conditions.has(Condition.STAGGERED))
                    self.assertEqual(injury(step.state,actor).conditions.has(Condition.BROKEN),die == 10)
                    self.assertEqual(PcMeleeStep(step.source,step.proof).state.round_state,step.state.round_state)

    def test_ally_leadership_in_enemy_zone_uses_its_own_action_and_profile(self):
        from tests.integration.test_distract_native import first_step
        from tests.support.magic_weapon_fixtures import native
        from tests.support.pc_melee_scripted import ScriptedD10
        from tests.support.talent_sources import free_talent
        from tests.unit.test_ingestion_models import exposure
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_broken_battlefield_models import build_broken_recover, pc_broken_has_enemy_in_zone
        from towr.domain.pc_longbeard_models import LONGBEARD_RECOVERY_RULE_ID
        from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
        from towr.domain.talent_catalog import TalentId,TalentOrigin
        from towr.domain.talent_models import TalentOwnerFacts
        source = magic_battle('staff',players=2)
        commander,target = source.party
        commander = replace(commander,pc=replace(commander.pc,fellowship=3,leadership=5),
            talents=(free_talent(TalentId.LONGBEARD),),talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))
        dose = exposure(target=target.actor_id,anchor_actor_id=commander.actor_id,
            failure_conditions=(Condition.BROKEN,Condition.STAGGERED))
        source = replace(source,party=(commander,target),battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        rolls = ScriptedD10((10,)*target.pc.toughness+(1,)*4)
        step = first_step(source,PcConditionRecoverProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(pc_broken_has_enemy_in_zone(step.source,target.actor_id))
        self.assertEqual((proof.actor_id,proof.target_id),(commander.actor_id,target.actor_id))
        self.assertIs(proof.request.choice.test_skill,Skill.LEADERSHIP)
        self.assertIn(LONGBEARD_RECOVERY_RULE_ID,proof.result.resolution.test_result.trace.applied_rule_ids)
        self.assertFalse(injury(step.state,target.actor_id).conditions.has(Condition.BROKEN))
        self.assertTrue(injury(step.state,target.actor_id).conditions.has(Condition.STAGGERED))
        self.assertTrue(step.state.round_state.active_turn.action_slots[0].executed)
        with self.assertRaises(ValueError):
            PcMeleeStep(step.state,step.proof)
        from towr.domain.pc_battlefield_models import battlefield_range
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        field = step.source.battlefield
        pair = {commander.actor_id,target.actor_id}
        field = replace(field,close_pairs=tuple(row for row in field.close_pairs if set(row)!=pair))
        separated = MorrPhysicalView(step.source,{'battlefield':field})
        self.assertIs(battlefield_range(field,commander.actor_id,target.actor_id),RangedWeaponRange.SHORT)
        self.assertIsNone(build_broken_recover(separated))

    def test_dynamic_rally_gives_npc_profiles_and_preserves_ongoing_causes(self):
        from tests.integration.test_distract_native import first_step
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_fixtures import request
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.adapters.dynamic_encounter_json import (
            encode_dynamic_encounter_result,execute_dynamic_encounter,parse_dynamic_encounter_request,
        )
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_broken_battlefield_models import build_broken_recover
        from towr.domain.pc_ingestion_models import PcIngestionAilmentProof
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        commander,target = 'generated-npc:1','generated-npc:2'
        raw = request('staff')
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['search_space'].update(reason=[3],willpower=[5],fellowship=[4],leadership=[5],endurance=[5],
            allowed_talents=[],mount=[None])
        raw['scene'].update(range='close',ambush='opposition',toxin_exposures=[dict(
            id='fear',gm_confirmation_id='gm:fear',round_number=1,phase='before_turn',
            anchor_actor_id=commander,target_id=target,kind='alcohol',avoidance_skill='endurance',
            rating=2,failure_causes_wound=False,failure_conditions=['broken'])])
        for ongoing in (False,True):
            with self.subTest(ongoing=ongoing):
                dose = raw['scene']['toxin_exposures'][0]
                if ongoing:
                    dose['acquired_ailment'] = dict(id='poison',gm_confirmation_id='gm:poison',
                        kind='poison',conditions=['broken'],penalties=[])
                command = parse_dynamic_encounter_request(json.dumps(raw))
                request_data = command.request
                rng = Random(64)
                composition = tuple(request_data.sample_npc(rng) for _ in range(2))
                self.assertEqual([(row.reason,row.willpower,row.fellowship,row.leadership)
                    for row in composition],[(3,5,4,5)]*2)
                source = request_data.scenario(composition,'npc-rally')
                if ongoing:
                    from towr.domain.pc_broken_battlefield_models import selected_broken_rally
                    step = first_step(source,PcIngestionAilmentProof,rng=Constant(10))
                    self.assertTrue(injury(step.state,target).conditions.has(Condition.BROKEN))
                    self.assertIsNone(selected_broken_rally(step.state))
                    self.assertIsNone(build_broken_recover(step.state))
                    continue
                for die in (1,10):
                    rolls = ScriptedD10((10,)*composition[1].toughness+(die,)*4)
                    step = first_step(source,PcConditionRecoverProof,rng=rolls)
                    rolls.assert_exhausted()
                    proof = pc_melee_proof_event(step.proof)
                    self.assertEqual((proof.actor_id,proof.target_id),(commander,target))
                    self.assertIs(proof.request.choice.test_skill,Skill.LEADERSHIP)
                    self.assertEqual(proof.result.resolution.removed,die==1)
                    self.assertIsNone(proof.fate_decline)
                    self.assertIsNone(proof.glorious)
                result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
                replay = result['validations'][0]['replay']
                self.assertEqual(replay['scenario']['battlefield']['toxin_exposures'][0]['id'],'fear')
                trial = parse_pc_melee_simulation_request(json.dumps(replay)).request
                from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
                from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
                self.assertEqual(run_pc_melee_simulation(trial),
                    run_pc_melee_simulation_parallel(trial,workers=2,batch_size=1))

    def test_leadership_updates_the_protected_ally_morr_ledger(self):
        from tests.integration.test_distract_native import first_step
        from tests.integration.test_pc_morr_combat import Constant, finish_turn, paid_patient, patient_scene
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.faith_morr_vow_models import MorrConditionRecovery
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source = patient_scene(enemy_count=1)
        priest,patient = source.party
        priest = replace(priest,pc=replace(priest.pc,fellowship=3,leadership=5))
        dose = exposure(target=patient.actor_id,anchor_actor_id=priest.actor_id,round_number=2,rating=21,
            failure_conditions=(Condition.BROKEN,))
        source = replace(source,party=(priest,patient),battlefield=replace(source.battlefield,
            initial_range=RangedWeaponRange.CLOSE,toxin_exposures=(dose,)),
            facts=replace(source.facts,all_opponents_close=True))
        initial = finish_turn(paid_patient(source))
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_ingestion_models import PcIngestionProof
        exposed = first_step(source,PcIngestionProof,before=initial,rng=Constant(10))
        rolls = ScriptedD10((1,1,1))
        step = first_step(source,PcConditionRecoverProof,before=exposed.state,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        ledger = next(row for row in step.state.morr_protections if row.target_id==patient.actor_id)
        self.assertIs(proof.request.choice.test_skill,Skill.LEADERSHIP)
        self.assertIs(type(ledger.entries[-1]),MorrConditionRecovery)
        self.assertEqual(ledger.state,step.state.participant(patient.actor_id).injury)
        self.assertFalse(ledger.state.conditions.has(Condition.BROKEN))

    def test_fearsome_give_ground_leads_to_safe_standard_recover_in_both_roles(self):
        for npc_target in (False,True):
            with self.subTest(npc_target=npc_target):
                source=magic_battle('staff',pc_ws=6 if npc_target else 1,
                    npc_ws=1 if npc_target else 6,rounds=2)
                attacker='pc' if npc_target else 'generated-npc:1'
                target='generated-npc:1' if npc_target else 'pc'
                source=mounted(source,attacker)
                result=run_native(self,source)
                applied=[step for step in result.steps if type(step.proof) is PcAfterGiveGroundProof
                    and step.proof.result.state.conditions.has(Condition.BROKEN)]
                self.assertTrue(applied)
                broken=applied[0]
                self.assertEqual(broken.proof.request.rule_id,DEMIGRYPH_FEARSOME_RULE_ID)
                self.assertTrue(injury(broken.state,target).conditions.has(Condition.BROKEN))
                gg=next(step for step in result.steps if type(step.proof) is PcGiveGroundProof
                    and step.proof.actor_id==target)
                self.assertLess(result.steps.index(gg),result.steps.index(broken))
                recoveries=[step for step in result.steps[result.steps.index(broken)+1:]
                    if type(step.proof) in (PcRecoverProof,PcBattlefieldRecoverProof)
                    and (step.proof.result.source_request.actor_id if type(step.proof) is PcRecoverProof
                        else step.proof.request.actor_id)==target]
                self.assertTrue(recoveries)
                first=recoveries[0]
                self.assertEqual(first.proof.result.source_request.mode.value,'standard')
                self.assertTrue(injury(first.state,target).conditions.has(Condition.BROKEN))
                # No follow-up approach or Attack by the frightened target.
                self.assertFalse(any(type(step.proof) is PcAttackProof and step.proof.request.actor_id==target
                    for step in result.steps[result.steps.index(broken)+1:]))
                self.assertFalse(any(type(step.proof) is PcBattlefieldMoveProof and step.proof.actor_id==target
                    for step in result.steps[result.steps.index(broken)+1:]))
                self.assertEqual(result.executed_actions,4)
                # Wicked Claws belongs to its rider's one action, never a third slot.
                if npc_target:
                    self.assertTrue(any(type(step.proof) is PcDemigryphStrikeProof for step in result.steps))

    def test_real_broken_then_prone_in_an_unsafe_zone_blocks_turn_without_fake_action(self):
        for npc_target in (False,True):
            with self.subTest(npc_target=npc_target):
                source=magic_battle('staff',pc_ws=6 if npc_target else 1,
                    npc_ws=1 if npc_target else 6,players=2 if npc_target else 1,
                    count=1 if npc_target else 2,rounds=1 if npc_target else 2)
                attacker='pc' if npc_target else 'generated-npc:1'
                target='generated-npc:1' if npc_target else 'pc'
                source=mounted(source,attacker)
                result=run_native(self,source)
                blocked=next(step for step in result.steps if type(step.proof) is PcBrokenBlockedProof
                    and step.proof.actor_id==target)
                self.assertIs(blocked.proof.reason,PcBrokenBlockReason.PRONE)
                self.assertTrue(injury(blocked.source,target).conditions.has(Condition.BROKEN))
                self.assertTrue(injury(blocked.source,target).conditions.has(Condition.PRONE))
                self.assertEqual(blocked.source.round_state,blocked.state.round_state)
                self.assertEqual(blocked.state.round_state.active_turn.action_slots,())
                self.assertEqual(blocked.source.battlefield,blocked.state.battlefield)
                self.assertFalse(result.state.exited_npc_ids)
                self.assertEqual(result.executed_actions,2 if npc_target else 5)

    def test_blocked_burning_turn_still_resolves_actual_ablaze_hazard_before_turn_end(self):
        from tests.integration.test_distract_native import first_step
        from tests.support.magic_weapon_battles import Threes
        from tests.unit.test_ingestion_models import exposure
        source=magic_battle('staff')
        fire = exposure(target='pc',anchor_actor_id='pc',rating=21,
            failure_conditions=(Condition.BROKEN,Condition.PRONE,Condition.ABLAZE))
        source=replace(source,battlefield=replace(source.battlefield,toxin_exposures=(fire,)))
        blocked=first_step(source,PcBrokenBlockedProof,rng=Threes())
        self.assertTrue(injury(blocked.source,'pc').conditions.has(Condition.ABLAZE))
        self.assertTrue(injury(blocked.source,'pc').conditions.has(Condition.PRONE))
        hazard=first_step(source,PcWeaponHazardProof,before=blocked.state,rng=Threes(),
            matches=lambda proof: proof.request.actor_id=='pc'
                and proof.request.exposure.rule_id==ABLAZE_HAZARD_RULE_ID)
        ended=first_step(source,PcIncapacitatedTurnEndProof,before=hazard.state,rng=Threes())
        self.assertEqual(hazard.source.round_state.active_turn.action_slots,())
        self.assertEqual(hazard.source.round_state,hazard.state.round_state)
        self.assertTrue(injury(hazard.state,'pc').conditions.has(Condition.BROKEN))
        self.assertIsNone(ended.state.round_state.active_turn)


if __name__=='__main__':
    unittest.main()
