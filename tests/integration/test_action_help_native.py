"""Ordinary Help reaches one paid music, dispel or condition removal Test."""
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.integration.test_ongoing_dispelling_native import scene as dispel_scene
from tests.support.magic_weapon_fixtures import native
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from tests.unit.test_ingestion_models import exposure
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_action_help_models import AssistedAction, PcActionHelp
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_musician_effect_models import PcMusicianActionProof, PcMusicianSignalProof
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof, PcOngoingDispelTestProof, PcOngoingMaintenanceProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOrigin, TalentOwnerFacts
from towr.domain.test_models import Skill
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def music_request():
    raw = json.loads(Path('docs/examples/dynamic/battlefield-musician.request.json').read_text(encoding='utf-8'))
    helper = raw['party'][1]
    helper['characteristics']['reason'] = 3
    helper['skills']['recall'] = 5
    helper['resources']['fate'] = raw['party'][0]['resources']['fate'] = 0
    raw['player_side_activation_order'] = [helper['actor_id'], 'musician', *[p['actor_id'] for p in raw['party'][2:]]]
    raw['scene']['action_help'] = [dict(helper_id=helper['actor_id'],recipient_id='musician',
        round_number=1,skill='recall',action='music',gm_confirmation_id='gm:lead-the-chant')]
    return raw


def field():
    return PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG)


def round_trip(source):
    return parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario


def help_for(step, actor):
    helper, = (proof for entry in step.source.history if type(proof := pc_melee_proof_event(entry)) is PcHelpProof
        and proof.request.actor_id == actor)
    return helper


class ActionHelpTests(PcPreparedAssertions, TestCase):
    def assert_paid_help(self, step, actor, test, skill, dice):
        helper = help_for(step,actor)
        self.assertEqual(helper.request.beneficiary_test_id,test.id)
        self.assertEqual(helper.request.beneficiary_skill,skill)
        self.assertTrue(helper.execution.slot.executed)
        self.assertEqual(sum(row.amount for row in test.dice_modifiers
            if row.rule_id == HELP_BONUS_RULE_ID),dice)

    def test_paid_music_benefits_actual_listeners_and_round_trips_through_search(self):
        raw = music_request()
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = result['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['action_help'],raw['scene']['action_help'])
        source = parse_pc_melee_simulation_request(json.dumps(replay)).request.scenario
        rolls = ScriptedD10((1,1,1,10,10,10,1,1,10))
        step = first_step(source,PcMusicianActionProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,raw['party'][1]['actor_id'],proof.result.source_request.leadership_test,Skill.LEADERSHIP,3)
        self.assertEqual(len(proof.result.beneficiary_ids),2)
        self.assertTrue(any(type(pc_melee_proof_event(entry)) is PcMusicianSignalProof for entry in step.source.history))
        self.assertEqual(PcMeleeStep(step.source,step.proof).state,step.state)
        trial = PcMeleeSimulationRequest(source,42,2)
        self.assertEqual(run_pc_melee_simulation(trial),run_pc_melee_simulation_parallel(trial,workers=2,batch_size=1))
        self.assert_same(source)

    def test_paid_dispelling_leaves_maintaining_separate_and_counts_nines(self):
        source = dispel_scene(pc_count=2)
        helper, = source.party[1:]
        helper = replace(helper,pc=replace(helper.pc,reason=3,willpower=5))
        row = PcActionHelp(helper.actor_id,'pc1',1,Skill.WILLPOWER,AssistedAction.DISPEL,'gm:follow-the-threads')
        source = round_trip(replace(source,party=(source.party[0],helper),player_side_activation_order=('pc2','pc1'),
            battlefield=replace(field(),action_help=(row,)),facts=replace(source.facts,can_leave_zone=True)))
        rolls = ScriptedD10((1,)*3+(10,)*5+(1,1,9)+(10,)*3)
        start = first_step(source,PcOngoingDispelTestProof,rng=rolls)
        proof = pc_melee_proof_event(start.proof)
        self.assert_paid_help(start,'pc2',proof.request.test,Skill.WILLPOWER,3)
        self.assertEqual(proof.result.miscast_dice_added,1)
        upkeep = first_step(source,PcOngoingMaintenanceProof,before=start.state,rng=rolls)
        upkeep_test = pc_melee_proof_event(upkeep.proof).request.test
        self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID for row in upkeep_test.dice_modifiers))
        commit = first_step(source,PcOngoingDispelCommitProof,before=upkeep.state,rng=rolls)
        rolls.assert_exhausted()
        self.assertTrue(pc_melee_proof_event(commit.proof).result.ended)
        self.assertTrue(commit.state.round_state.active_turn.action_slots[0].closed)

    def test_help_to_a_broken_valour_actor_funds_the_paid_willpower_removal(self):
        from tests.support.pc_tactics_fixtures import automatic_source
        source = automatic_source(pc_count=2)
        recipient,helper = source.party
        recipient = replace(recipient,pc=replace(recipient.pc,reason=3,willpower=5),
            talents=(paid_talent(TalentId.VALOUR_OF_AGES),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HIGH_ELF))
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        row = PcActionHelp(helper.actor_id,recipient.actor_id,1,Skill.RECALL,AssistedAction.BROKEN,'gm:rally')
        dose = exposure(target=recipient.actor_id,anchor_actor_id=helper.actor_id,failure_conditions=(Condition.BROKEN,))
        source = replace(source,party=(recipient,helper),player_side_activation_order=(helper.actor_id,recipient.actor_id),
            battlefield=replace(field(),action_help=(row,),toxin_exposures=(dose,)),
            facts=replace(source.facts,can_leave_zone=True))
        rolls = ScriptedD10((10,)*recipient.pc.toughness+(1,)*3+(10,)*3+(1,10,10))
        step = first_step(source,PcConditionRecoverProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,helper.actor_id,proof.request.choice.test,Skill.WILLPOWER,3)
        self.assertTrue(proof.request.actor_has_enemy_in_zone)
        self.assertTrue(proof.result.resolution.removed)
        self.assertFalse(step.state.participant(recipient.actor_id).injury.conditions.has(Condition.BROKEN))

    def test_help_to_a_broken_actor_in_safety_needs_no_talent(self):
        from tests.support.pc_tactics_fixtures import automatic_source
        source = automatic_source(pc_count=2,rounds=1)
        recipient,helper = source.party
        recipient = replace(recipient,pc=replace(recipient.pc,reason=3,willpower=5))
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        row = PcActionHelp(helper.actor_id,recipient.actor_id,1,Skill.RECALL,AssistedAction.BROKEN,'gm:rally')
        dose = exposure(target=recipient.actor_id,anchor_actor_id=helper.actor_id,failure_conditions=(Condition.BROKEN,))
        source = round_trip(replace(source,party=(recipient,helper),
            player_side_activation_order=(helper.actor_id,recipient.actor_id),
            battlefield=replace(field(),initial_range=RangedWeaponRange.MEDIUM,action_help=(row,),toxin_exposures=(dose,)),
            facts=replace(source.facts,can_leave_zone=True,all_opponents_close=False)))
        rolls = ScriptedD10((10,)*recipient.pc.toughness+(1,)*3+(10,)*3+(1,10,10))
        step = first_step(source,PcConditionRecoverProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,helper.actor_id,proof.request.choice.test,Skill.WILLPOWER,3)
        self.assertFalse(proof.request.actor_has_enemy_in_zone)
        self.assertIsNone(proof.request.valour)
        self.assertTrue(proof.result.resolution.removed)

    def test_invalid_music_announcements_fail_at_admission(self):
        for changes in ({'action':'cast'},{'recipient_id':'missing'},{'helper_id':'generated-npc:1'},
                {'recipient_id':'guard:2'},{'round_number':2}):
            with self.subTest(changes=changes), self.assertRaises(DynamicEncounterInputError):
                raw = music_request()
                raw['scene']['action_help'][0].update(changes)
                parse_dynamic_encounter_request(json.dumps(raw))

    def test_longbeard_and_paid_help_stack_on_extinguishing(self):
        from tests.support.pc_tactics_fixtures import automatic_source
        from tests.support.talent_sources import free_talent
        from towr.domain.pc_extinguish_models import PcExtinguishProof
        from towr.domain.pc_longbeard_models import LONGBEARD_RECOVERY_RULE_ID
        source = automatic_source(pc_count=2)
        actor,helper = source.party
        actor = replace(actor,pc=replace(actor.pc,weapon_skill=1,melee=1,agility=3,athletics=5),
            talents=(free_talent(TalentId.LONGBEARD),),talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,AssistedAction.EXTINGUISH,'gm:coat')
        dose = exposure(target=actor.actor_id,anchor_actor_id=helper.actor_id,failure_conditions=(Condition.ABLAZE,))
        source = replace(source,party=(actor,helper),player_side_activation_order=(helper.actor_id,actor.actor_id),
            battlefield=replace(field(),action_help=(row,),toxin_exposures=(dose,)),
            facts=replace(source.facts,can_leave_zone=True))
        rolls = ScriptedD10((10,)*actor.pc.toughness+(1,)*3+(10,)*3+(1,10,10))
        step = first_step(source,PcExtinguishProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,helper.actor_id,proof.request.choice.test,Skill.ATHLETICS,3)
        self.assertTrue(any(row.rule_id == LONGBEARD_RECOVERY_RULE_ID for row in proof.request.choice.test.dice_modifiers))
        self.assertFalse(step.state.participant(actor.actor_id).injury.conditions.has(Condition.ABLAZE))

    def test_npc_helper_funds_a_generated_opposing_musician(self):
        from tests.integration.test_musician_native import npc_music_scenario
        from tests.integration.test_pc_mounted_battlefield import Ones
        from towr.domain.turn_models import CombatSide
        source = npc_music_scenario()
        musician,helper,*others = source.enemies
        helper_id = helper.state.actor_id
        from tests.unit.test_talent_actor_source import npc
        helper = replace(npc(),reason=3,recall=5).participant(helper_id)
        actor = musician.state.actor_id
        row = PcActionHelp(helper_id,actor,1,Skill.RECALL,AssistedAction.MUSIC,'gm:chorus')
        source = round_trip(replace(source,enemies=(musician,helper,*others),
            enemy_activation_order=(helper_id,actor,*[other.state.actor_id for other in others]),
            battlefield=replace(field(),action_help=(row,),ambushing_side=CombatSide.OPPOSITION),
            facts=replace(source.facts,can_leave_zone=True,no_ambush=False)))
        step = first_step(source,PcMusicianActionProof,rng=Ones())
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,helper_id,proof.result.source_request.leadership_test,Skill.LEADERSHIP,3)
        self.assertIsNone(proof.glorious)

    def test_help_requires_a_real_selected_action_at_the_helpers_turn(self):
        from random import Random
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_action_help_models import selected_action_help
        raw = music_request()
        raw['scene']['action_help'][0]['action'] = 'refocus'
        command = parse_dynamic_encounter_request(json.dumps(raw))
        request = command.request
        rng = Random(4)
        source = request.scenario(tuple(request.sample_npc(rng) for _ in range(request.minimum_npcs)),
            'no-distraction')
        self.assertIsNone(selected_action_help(tactical_snapshot(source,actor=raw['party'][1]['actor_id'])))

    def test_refocus_help_binds_to_the_actual_distraction(self):
        from tests.integration.test_distract_native import distract_battle
        from tests.support.pc_tactics_fixtures import automatic_source
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.pc_distraction_models import PcDistractRecovery
        from towr.domain.turn_models import CombatSide
        base = distract_battle()
        source = automatic_source(pc_count=2,rounds=1)
        actor,helper = source.party
        actor = replace(actor,pc=replace(actor.pc,reason=3,willpower=3))
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        distraction = replace(base.battlefield.distract_opportunities[0],actor_id='minion1',target_id=actor.actor_id)
        row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,AssistedAction.REFOCUS,'gm:focus')
        enemy = replace(npc(),fellowship=3,charm=5).participant('minion1')
        source = replace(source,party=(actor,helper),enemies=(enemy,),
            player_side_activation_order=(helper.actor_id,actor.actor_id),
            battlefield=replace(field(),initial_range=RangedWeaponRange.MEDIUM,
                ambushing_side=CombatSide.OPPOSITION,distract_opportunities=(distraction,),action_help=(row,)),
            facts=replace(source.facts,all_opponents_close=False,no_ambush=False,can_leave_zone=True))
        rolls = ScriptedD10((1,)*3+(10,)*3+(1,)*3+(10,)*3+(1,10))
        step = first_step(source,PcDistractRecovery,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,helper.actor_id,proof.request.choice.test,Skill.WILLPOWER,3)
        self.assertTrue(proof.result.resolution.removed)
        self.assertFalse(step.state.participant(actor.actor_id).injury.conditions.has(Condition.DISTRACTED))

    def test_paid_help_releases_the_actual_weighted_net(self):
        from tests.integration.test_pc_weighted_net_native import Dice, pc_net_scene, PcNetLocation, PcNetReleaseProof
        from tests.unit.test_talent_actor_source import npc
        source = pc_net_scene()
        actor = source.enemies[0].state.actor_id
        helper = replace(npc(),brawn=5,agility=8,athletics=6).participant('helper')
        row = PcActionHelp('helper',actor,1,Skill.BRAWN,AssistedAction.NET_RELEASE,'gm:hold-the-net')
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        member = source.party[0]
        member = replace(member,target_priority=(*member.target_priority,'helper'),
            defeat_decisions=(*member.defeat_decisions,MinionDefeatDecision(member.actor_id,'helper',
                NpcDefeatDisposition.KILLED,True)))
        source = replace(source,party=(member,),enemies=(*source.enemies,helper),enemy_activation_order=('helper',actor),
            battlefield=replace(source.battlefield,action_help=(row,)))
        step = first_step(round_trip(source),PcNetReleaseProof,rng=Dice())
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,'helper',proof.request.choice.test,Skill.BRAWN,4)
        self.assertEqual(proof.request.choice.target.entity_id,actor)
        self.assertIs(proof.item.location,PcNetLocation.FREE)

    def test_briarroot_release_uses_only_help_for_the_bound_item(self):
        from tests.unit.test_pc_briarroot import actual_attack, react, Observation, recover_slot
        from towr.domain.pc_briarroot_models import build_briarroot_release
        from towr.domain.pc_help_models import build_scene_help_action
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.turn_models import (
            CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest, ActionSlotGrant,
            CombatTurnState, CombatSide,
        )
        from towr.rules.turn_resolution import reserve_combat_action_slot
        history, _ = actual_attack(spatial=True)
        bound, _ = react(history)
        recovery = recover_slot(bound,'pc')
        binding, = recovery.briarroot_bindings
        other = replace(binding,id='another-binding')
        recipient = recovery.source.party[0]
        helper = replace(recipient,actor_id='helper',pc=replace(recipient.pc,id='helper',reason=3,recall=5),
            fate=replace(recipient.fate,actor_id='helper'),
            defeat_decisions=tuple(replace(decision,attacker_id='helper') for decision in recipient.defeat_decisions))
        row = PcActionHelp('helper','pc',1,Skill.RECALL,AssistedAction.BRIARROOT_RELEASE,'gm:show-the-root')
        base = replace(recovery.source,party=(recipient,helper),pc_activation_order=('helper','pc'),
            enemy_target_priority=('pc','helper'),
            battlefield=replace(recovery.source.battlefield,action_help=(row,)))
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        helper_view = initial_pc_melee_state(base)
        helper_body = helper_view.participant('helper')
        helper_placement = helper_view.battlefield.spatial.placement_for('helper')
        spatial = replace(recovery.battlefield.spatial,
            placements=(*recovery.battlefield.spatial.placements,helper_placement))
        view = Observation(recovery,source=base,party=(*recovery.party,helper_body),
            battlefield=replace(recovery.battlefield,spatial=spatial))
        request = build_briarroot_release(view,binding.id)
        side = CombatSide.PLAYERS_AND_ALLIES
        clock = replace(helper_view.round_state,active_turn=CombatTurnState('helper',side))
        clock = reserve_combat_action_slot(CombatActionSlotRequest('help',clock,'helper',
            CombatActionDeclaration(CombatActionKind.HELP),ActionSlotGrant.STANDARD)).state
        from towr.rules.help_resolution import execute_help_action
        help_request = build_scene_help_action(MorrPhysicalView(helper_view,{'round_state':clock}),
            'helper','pc',Skill.RECALL,Skill.BRAWN,request.choice.test.id)
        # This is an isolated source application. The native Help path is
        # checked above, including the actual paid receipt and turn order.
        execution = execute_help_action(help_request,ScriptedD10((1,1,1)))
        paid = PcHelpProof(help_request,execution,None,weapon_use=None)
        view = Observation(view,history=(*recovery.history,paid))
        aided = build_briarroot_release(view,binding.id).choice.test
        changed = build_briarroot_release(Observation(view,briarroot_bindings=(other,)),other.id).choice.test
        self.assertEqual(sum(row.amount for row in aided.dice_modifiers
            if row.rule_id == HELP_BONUS_RULE_ID),3)
        self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID for row in changed.dice_modifiers))

    def test_paid_help_to_recover_awareness_and_its_longbeard_die(self):
        from tests.integration.test_pc_morr_combat import Constant
        from tests.integration.test_pc_transient_recover_native import with_longbeard
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_longbeard_models import LONGBEARD_RECOVERY_RULE_ID

        for action, condition in ((AssistedAction.BLINDED,Condition.BLINDED),
                (AssistedAction.DEAFENED,Condition.DEAFENED)):
            with self.subTest(condition=condition):
                source = magic_battle('staff',players=2)
                helper, actor = source.party
                helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
                actor = with_longbeard(actor)
                row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,action,'gm:orientation')
                dose = exposure(target=actor.actor_id,anchor_actor_id=helper.actor_id,rating=8,
                    failure_conditions=(condition,))
                source = round_trip(replace(source,party=(helper,actor),
                    battlefield=replace(source.battlefield,action_help=(row,),toxin_exposures=(dose,))))
                step = first_step(source,PcConditionRecoverProof,rng=Constant(1))
                proof = pc_melee_proof_event(step.proof)
                test = proof.request.choice.test
                self.assert_paid_help(step,helper.actor_id,test,Skill.AWARENESS,3)
                trace = proof.result.resolution.test_result.trace
                self.assertIn(LONGBEARD_RECOVERY_RULE_ID,trace.applied_rule_ids)
                self.assertEqual(trace.rolled_dice,6)
                self.assertTrue(proof.result.resolution.removed)
                self.assertEqual((proof.actor_id,proof.target_id),(actor.actor_id,actor.actor_id))
                self.assertEqual(PcMeleeStep(step.source,step.proof).state.round_state,step.state.round_state)

    def test_drained_roller_loses_help_dice_but_allies_in_arms_still_works(self):
        from tests.support.magic_weapon_battles import magic_battle

        source = magic_battle('staff',players=2,pc_toughness=3)
        helper, actor = source.party
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5,fellowship=4),
            talents=(paid_talent(TalentId.ALLIES_IN_ARMS),))
        row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,AssistedAction.DRAINED,'gm:steady')
        dose = exposure(target=actor.actor_id,anchor_actor_id=helper.actor_id,rating=8,
            failure_conditions=(Condition.DRAINED,Condition.STAGGERED))
        source = replace(source,party=(helper,actor),
            battlefield=replace(source.battlefield,action_help=(row,),toxin_exposures=(dose,)))
        for die in (1,10):
            with self.subTest(helper_die=die):
                rng = ScriptedD10((10,)*3+(die,)*3+(1,)*3)
                step = first_step(source,PcConditionRecoverProof,rng=rng)
                rng.assert_exhausted()
                proof = pc_melee_proof_event(step.proof)
                self.assert_paid_help(step,helper.actor_id,proof.request.choice.test,Skill.ENDURANCE,0)
                self.assertEqual(help_for(step,helper.actor_id).execution.bonus.bonus_dice,3 if die == 1 else 0)
                self.assertFalse(step.source.participant(actor.actor_id).injury.conditions.has(Condition.STAGGERED))
                self.assertTrue(proof.result.resolution.removed)

    def test_paid_endurance_and_leadership_can_recover_a_third_ally(self):
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_battles import magic_battle

        for action, condition, skill in (
                (AssistedAction.DRAINED,Condition.DRAINED,Skill.ENDURANCE),
                (AssistedAction.BROKEN_RALLY,Condition.BROKEN,Skill.LEADERSHIP)):
            with self.subTest(condition=condition):
                source = magic_battle('staff',players=3,pc_toughness=3)
                helper, actor, target = source.party
                helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
                actor = replace(actor,pc=replace(actor.pc,fellowship=3,leadership=5))
                row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,action,'gm:guide')
                dose = exposure(target=target.actor_id,anchor_actor_id=helper.actor_id,rating=8,
                    failure_conditions=(condition,))
                source = round_trip(replace(source,party=(helper,actor,target),
                    battlefield=replace(source.battlefield,action_help=(row,),toxin_exposures=(dose,))))
                step = first_step(source,PcConditionRecoverProof,rng=Constant(1))
                proof = pc_melee_proof_event(step.proof)
                self.assert_paid_help(step,helper.actor_id,proof.request.choice.test,skill,3)
                self.assertEqual((proof.actor_id,proof.target_id),(actor.actor_id,target.actor_id))
                self.assertTrue(proof.result.resolution.removed)

    def test_help_does_not_transfer_from_deafened_to_blinded_after_a_new_exposure(self):
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_battles import magic_battle

        source = magic_battle('staff',players=2)
        helper, actor = source.party
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        actor = replace(actor,pc=replace(actor.pc,initiative=3,awareness=5))
        row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,AssistedAction.DEAFENED,'gm:sound')
        doses = tuple(exposure(condition.value,target=actor.actor_id,anchor_actor_id=anchor,
            rating=25,failure_conditions=(condition,)) for condition,anchor in (
                (Condition.DEAFENED,helper.actor_id),(Condition.BLINDED,actor.actor_id)))
        source = replace(source,party=(helper,actor),
            battlefield=replace(source.battlefield,action_help=(row,),toxin_exposures=doses))
        step = first_step(source,PcConditionRecoverProof,rng=Constant(1))
        proof = pc_melee_proof_event(step.proof)
        self.assertIs(proof.request.choice.condition,Condition.BLINDED)
        paid = help_for(step,helper.actor_id)
        self.assertIs(paid.request.beneficiary_skill,Skill.AWARENESS)
        self.assertNotEqual(paid.request.beneficiary_test_id,proof.request.choice.test.id)
        self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID for row in proof.request.choice.test.dice_modifiers))

    def test_generated_help_and_recovery_profiles_survive_dynamic_replay(self):
        from random import Random
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_fixtures import request

        helper, actor = 'generated-npc:1','generated-npc:2'
        raw = request('staff')
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['search_space'].update(reason=[3],recall=[5],initiative=[3],awareness=[5],allowed_talents=[],mount=[None])
        raw['scene'].update(range='close',ambush='opposition',toxin_exposures=[dict(
            id='noise',gm_confirmation_id='gm:noise',round_number=1,phase='before_turn',
            anchor_actor_id=helper,target_id=actor,kind='alcohol',avoidance_skill='endurance',
            rating=21,failure_causes_wound=False,failure_conditions=['deafened'])],
            action_help=[dict(helper_id=helper,recipient_id=actor,round_number=1,skill='recall',
                action='deafened',gm_confirmation_id='gm:orientation')])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(31)
        first, second = (command.request.sample_npc(rng) for _ in range(2))
        self.assertEqual((first.reason,first.recall,second.initiative,second.awareness),(3,5,3,5))
        source = command.request.scenario((first,second),'npc-recover-help')
        step = first_step(source,PcConditionRecoverProof,rng=Constant(1))
        proof = pc_melee_proof_event(step.proof)
        self.assert_paid_help(step,helper,proof.request.choice.test,Skill.AWARENESS,3)
        self.assertIsNone(proof.glorious)
        self.assertIsNone(proof.fate_decline)
        result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = result['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['action_help'],raw['scene']['action_help'])
        trial = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(run_pc_melee_simulation(trial),run_pc_melee_simulation_parallel(trial,workers=2,batch_size=1))

    def test_paid_help_stays_with_original_patient_after_another_ally_becomes_eligible(self):
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_battles import magic_battle

        source = magic_battle('staff',players=4,pc_toughness=3)
        helper, actor, nearer_in_order, original = source.party
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        actor = replace(actor,pc=replace(actor.pc,initiative=3,awareness=5))
        row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,AssistedAction.DEAFENED,'gm:orientation')
        doses = tuple(exposure(target.actor_id,target=target.actor_id,anchor_actor_id=anchor,
            rating=8,failure_conditions=(Condition.DEAFENED,)) for target,anchor in (
                (original,helper.actor_id),(nearer_in_order,actor.actor_id)))
        source = replace(source,party=(helper,actor,nearer_in_order,original),
            battlefield=replace(source.battlefield,action_help=(row,),toxin_exposures=doses))
        step = first_step(source,PcConditionRecoverProof,rng=Constant(1))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.target_id,nearer_in_order.actor_id)
        self.assertTrue(help_for(step,helper.actor_id).request.beneficiary_test_id.endswith(':'+original.actor_id))
        self.assertFalse(any(row.rule_id == HELP_BONUS_RULE_ID for row in proof.request.choice.test.dice_modifiers))

    def test_active_source_prevents_the_helper_from_paying_for_an_impossible_check(self):
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind
        from towr.domain.pc_action_help_models import selected_action_help
        from towr.domain.pc_ingestion_models import PcIngestionAilmentProof

        source = magic_battle('staff',players=2)
        helper, actor = source.party
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        actor = replace(actor,pc=replace(actor.pc,initiative=3,awareness=5))
        row = PcActionHelp(helper.actor_id,actor.actor_id,1,Skill.RECALL,AssistedAction.BLINDED,'gm:orientation')
        first = exposure(target=actor.actor_id,anchor_actor_id=helper.actor_id,rating=25,
            failure_conditions=(Condition.BLINDED,))
        ongoing = FaithAilment('ongoing','gm:ongoing',FaithAilmentKind.POISON,frozenset({Condition.BLINDED}))
        second = replace(first,id='ongoing-exposure',failure_conditions=(),acquired_ailment=ongoing)
        source = replace(source,party=(helper,actor),
            battlefield=replace(source.battlefield,action_help=(row,),toxin_exposures=(first,second)))
        step = first_step(source,PcIngestionAilmentProof,rng=Constant(1))
        self.assertIsNone(selected_action_help(step.state))
        self.assertFalse(step.state.round_state.active_turn.action_slots)
