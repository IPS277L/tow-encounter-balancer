"""Confirmed observations, actual body/position windows and native clocks."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.support.perception_sources import perception_source
from tests.support.pc_tactics_fixtures import automatic_source,tactical_snapshot
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import free_talent,paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.perception_models import PerceptionKind,PerceptionCost
from towr.domain.pc_perception_models import (
    PcPerceptionProof,selected_pc_perception,pc_perception_target_hidden,pc_perception_revealed_target,
)
from towr.domain.pc_melee_result_models import PcMeleeStep,initial_pc_melee_state,pc_melee_proof_event
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide,CombatActionKind
from towr.engine.pc_melee_runner import run_pc_melee_scenario


KEEN=(free_talent(TalentId.KEEN_EYED),)


def perception_battle(*,champion=False):
    source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
    member=source.party[0]
    member=replace(member,pc=replace(member.pc,initiative=3,awareness=5,agility=4,stealth=4),
        talents=KEEN,perception=perception_source('minion1'))
    creature=replace(npc(),initiative=3,awareness=5,agility=4,stealth=4,talents=KEEN,endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION)
    enemy=replace(creature,perception=perception_source('pc1')).participant('minion1')
    ally=replace(creature,perception=perception_source('minion1')).participant('ally',
        side=CombatSide.PLAYERS_AND_ALLIES)
    return replace(source,party=(member,),enemies=(enemy,),npc_allies=(ally,),
        enemy_target_priority=('pc1','ally'),npc_defeat_decisions=() if champion else (
            MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
            MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True)))


def first_perception(source,rng,*,before=None):
    from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
    class Reached(Exception): pass
    rows=[]
    def consume(state,proof):
        step=complete_pc_melee_step(state,proof)
        rows.append(step)
        if type(pc_melee_proof_event(step.proof)) is PcPerceptionProof:
            raise Reached
        return step.state
    def terminal(state,reason):
        raise AssertionError(('expected actual visual observation',reason))
    try:
        _run_pc_melee_loop(initial_pc_melee_state(source) if before is None else before,rng,consume,terminal)
    except Reached:
        return rows[-1]


class PerceptionNativeTests(PcPreparedAssertions,TestCase):
    def test_selected_agilulf_grants_bretonnian_to_actual_lip_reading_on_both_sides(self):
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_battles import native_document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.armour_models import ArmourLoadout,BodyArmour,body_resilience_bonus
        from towr.domain.perception_models import KnownLanguage
        from towr.domain.pc_perception_models import attainable_perception
        base = perception_battle()
        languages = (KnownLanguage('reikspiel','gm:known-reikspiel'),)
        def observer(target):
            source = perception_source(target,kind=PerceptionKind.LIP_READING,
                cost=PerceptionCost.IMPROVISE,opposed=False,test_required=False)
            return replace(source,known_languages=languages,
                opportunities=(replace(source.opportunities[0],language_id='bretonnian'),))
        for selected in (BodyArmour.AGILULF,BodyArmour.LIGHT):
            with self.subTest(selected=selected):
                armour = ArmourLoadout((BodyArmour.LIGHT,BodyArmour.AGILULF),selected)
                member = replace(base.party[0],pc=replace(base.party[0].pc,
                    armour_bonus=body_resilience_bonus(armour)),armour=armour,
                    armour_worn=True,agilulf_code_confirmed=True,perception=observer('minion1'))
                npc_rows=[]
                for row in (*base.npc_allies,*base.enemies):
                    actor = row.state.actor_id
                    target = 'minion1' if actor == 'ally' else 'pc1'
                    creature = replace(row.definition.generated_components,armour=armour,
                        agilulf_code_confirmed=True,perception=observer(target))
                    npc_rows.append(creature.participant(actor,side=row.state.side))
                source = replace(base,party=(member,),npc_allies=(npc_rows[0],),enemies=(npc_rows[1],))
                source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                initial = initial_pc_melee_state(source)
                for actor in ('pc1','ally','minion1'):
                    opportunity = attainable_perception(initial,actor,cost=PerceptionCost.IMPROVISE)
                    self.assertEqual(opportunity is not None,selected is BodyArmour.AGILULF)
                if selected is BodyArmour.AGILULF:
                    result = run_pc_melee_scenario(source,Constant(1))
                    proofs = tuple(pc_melee_proof_event(step.proof) for step in result.steps
                        if type(pc_melee_proof_event(step.proof)) is PcPerceptionProof)
                    self.assertEqual(tuple(proof.actor_id for proof in proofs),('pc1','ally','minion1'))
                    for proof in proofs:
                        self.assertTrue(proof.result.success)
                        self.assertEqual(proof.request.agilulf_armour,armour)
                        self.assertEqual(proof.request.known_languages,languages)
                        self.assertEqual(proof.source.known_languages,languages)
                        with self.assertRaises(ValueError):
                            replace(proof.request,agilulf_armour=None)
                    self.assert_same(source,lambda _:Constant(1))

    def test_all_sides_keep_actual_awareness_stealth_truth_paid_slots_once_and_cold(self):
        rng=ScriptedD10((1,1,1,8,8,8,8)*3)
        result=run_pc_melee_scenario(perception_battle(),rng)
        rng.assert_exhausted()
        self.assertIsNone(result.unsupported)
        observations=tuple(step for step in result.steps if type(step.proof) is PcPerceptionProof)
        self.assertEqual(tuple(step.proof.actor_id for step in observations),('pc1','ally','minion1'))
        self.assertEqual(result.executed_actions,3)
        self.assertEqual(result.state.faith_actors,())
        self.assertEqual(result.state.faith_combat_steps,())
        for step in observations:
            proof=step.proof
            self.assertEqual(proof.request.actor_test.profile.base_dice,3)
            self.assertEqual(proof.request.opposition_test.profile.base_dice,4)
            self.assertEqual(proof.result.information,proof.request.opportunity.information)
            self.assertIs(proof.receipt.declaration.kind,CombatActionKind.IMPROVISE)
            self.assertTrue(proof.round_state.active_turn.action_slots[0].closed)
            self.assertEqual(PcMeleeStep(*deepcopy((step.source,proof))).state,step.state)
            with self.assertRaises((ValueError,TypeError)):
                PcMeleeStep(step.state,proof)
        self.assertFalse(hasattr(result.state.enemy('ally').state,'fate'))

    def test_champion_compiled_execution_matches_full_sources_proofs_rng_and_observations(self):
        self.assert_same(perception_battle(champion=True),lambda seed:ScriptedD10((1,1,1,8,8,8,8)*3))

    def test_test_free_incidental_lip_reading_keeps_clock_and_never_uses_rng(self):
        source=perception_battle()
        member=replace(source.party[0],perception=perception_source('minion1',
            kind=PerceptionKind.LIP_READING,cost=PerceptionCost.INCIDENTAL,opposed=False,test_required=False))
        source=replace(source,party=(member,))
        rng=ScriptedD10(())
        step=first_perception(source,rng)
        rng.assert_exhausted()
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertIsNone(step.proof.receipt)
        self.assertIsNone(step.proof.result.actor_test)
        self.assertEqual(step.proof.result.information,member.perception.opportunities[0].information)
        self.assertEqual(step.state.round_state.active_turn.action_slots,())
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)
        with self.assertRaises((ValueError,TypeError)):
            PcMeleeStep(step.state,step.proof)

    def test_real_fate_is_paid_for_final_awareness_without_editing_raw_roll(self):
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        source=perception_battle()
        member=replace(source.party[0],fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.AWARENESS,),0,0))
        source=replace(source,party=(member,))
        rng=ScriptedD10((8,8,8,1,1,1,8,8,8,8))
        step=first_perception(source,rng)
        rng.assert_exhausted()
        self.assertIsNotNone(step.proof.glorious)
        self.assertEqual(step.proof.result.actor_test.trace.initial_values,(8,8,8))
        self.assertEqual(step.proof.result.actor_test.effective_successes,3)
        self.assertEqual(len(step.state.participant('pc1').fate.spends),1)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_self_inspection_is_one_real_awareness_test_and_keeps_its_paid_fate(self):
        from towr.domain.pc_melee_models import PcFatePolicy,PcGloriousPolicy
        source=perception_battle()
        member=replace(source.party[0],perception=perception_source('pc1',kind=PerceptionKind.FORGERY,opposed=False),
            fate_policy=PcFatePolicy.CONFIGURED,glorious_policy=PcGloriousPolicy((Skill.AWARENESS,),0,0))
        source=replace(source,party=(member,))
        rng=ScriptedD10((8,8,8,1,1,1))
        step=first_perception(source,rng)
        rng.assert_exhausted()
        self.assertEqual(step.proof.actor_id,step.proof.request.opportunity.target_id)
        self.assertIsNone(step.proof.result.opposition_test)
        self.assertTrue(step.proof.result.success)
        self.assertEqual(len(step.state.participant('pc1').fate.spends),1)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_honour_consumes_actual_visual_test_but_not_test_free_lip_reading(self):
        from towr.domain.pc_melee_models import PcFatePolicy
        from towr.domain.oath_context_models import OathBattleContext
        from towr.domain.pc_oath_models import actor_oath
        for test_required in (True,False):
            with self.subTest(test_required=test_required):
                source=perception_battle()
                member=source.party[0]
                observation=(member.perception if test_required else perception_source('minion1',
                    kind=PerceptionKind.LIP_READING,cost=PerceptionCost.INCIDENTAL,
                    opposed=False,test_required=False))
                member=replace(member,talents=(*member.talents,free_talent(TalentId.QUESTING_VOW)),
                    perception=observation,fate_policy=PcFatePolicy.CONFIGURED,
                    oath_context=OathBattleContext('gm:visual-oath',True,combat_tests_fulfil_oath_confirmed=True))
                source=replace(source,party=(member,))
                rng=ScriptedD10((8,8,8,1,1,1,8,8,8,8) if test_required else ())
                step=first_perception(source,rng)
                rng.assert_exhausted()
                self.assertEqual(actor_oath(step.state,'pc1').honour.available,not test_required)
                self.assertEqual(step.proof.result.actor_test is not None,test_required)
                self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_windows_sight_and_language_are_real_without_silently_granting_a_test(self):
        source=perception_battle()
        member=source.party[0]
        for change in (dict(round_number=2),dict(target_wounds=1),
                dict(observer_zone_id='not-this-zone'),dict(target_zone_id='not-this-zone'),
                dict(observation_available_confirmed=False)):
            offer=replace(member.perception,opportunities=(replace(member.perception.opportunities[0],**change),))
            with self.subTest(change=change):
                self.assertIsNone(selected_pc_perception(tactical_snapshot(
                    replace(source,party=(replace(member,perception=offer),)))))
        for condition,available in ((Condition.BLINDED,False),(Condition.DEAFENED,True)):
            state=tactical_snapshot(source)
            body=state.party[0]
            state=replace(state,party=(replace(body,injury=replace(body.injury,
                conditions=ConditionState(frozenset((condition,))))),))
            self.assertEqual(selected_pc_perception(state) is not None,available)

    def test_success_only_reveals_own_hidden_cause_and_retains_independent_wall(self):
        from towr.domain.pc_scene_feature_models import scene_attack_visibility,PcVisibilityFact
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source=perception_battle()
        member=replace(source.party[0],perception=perception_source('minion1',hidden=True,reveal=True))
        source=replace(source,party=(member,))
        self.assertTrue(pc_perception_target_hidden(initial_pc_melee_state(source),'pc1','minion1'))
        step=first_perception(source,ScriptedD10((1,1,1,8,8,8,8)))
        self.assertTrue(pc_perception_revealed_target(step.state,'pc1','minion1'))
        self.assertFalse(pc_perception_target_hidden(step.state,'pc1','minion1'))
        self.assertTrue(scene_attack_visibility(step.state,'pc1','minion1',Skill.SHOOTING).visible)
        blocked=replace(source,facts=replace(source.facts,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            visibility=(PcVisibilityFact('pc1','minion1',False),)))
        self.assertIsNone(selected_pc_perception(tactical_snapshot(blocked)))
        failed=first_perception(source,ScriptedD10((8,8,8,8,8,8,8)))
        self.assertFalse(failed.proof.result.success)
        self.assertTrue(pc_perception_target_hidden(failed.state,'pc1','minion1'))
        with self.assertRaises((ValueError,TypeError)):
            forged=deepcopy(step.proof)
            object.__setattr__(forged.result,'information','invented information')
            PcMeleeStep(deepcopy(step.source),forged)

    def test_actual_morr_patient_retains_real_improvise_body_price_and_faith_journal(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        source=patient_scene(enemy_count=1)
        patient=replace(source.party[1],pc=replace(source.party[1].pc,initiative=3,awareness=5),
            talents=KEEN,policy=PcMeleePolicy.AUTOMATIC_COMBAT,perception=perception_source('minion1',opposed=False))
        source=replace(source,party=(source.party[0],patient))
        step=first_perception(source,ScriptedD10((1,1,1)),before=finish_turn(paid_patient(source)))
        self.assertIs(type(step.proof),PcFaithCombatProof)
        self.assertIs(type(step.proof.proof),PcPerceptionProof)
        ledger=next(row for row in step.state.morr_protections if row.target_id=='patient')
        self.assertIs(type(ledger.entries[-1]),MorrBodyUse)
        self.assertIs(ledger.entries[-1].kind,MorrBodyUseKind.IMPROVISE)
        self.assertEqual(ledger.state,step.state.participant('patient').injury)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_typed_arrival_reference_requires_real_body_and_uses_its_own_stealth(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_melee_models import PcMeleePolicy
        source=reinforcement_source()
        reference=MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,True,
            owner_id='pc',offer_id='gm:reinforcements',reinforcement_id='beast')
        observation=perception_source('temporary')
        observation=replace(observation,opportunities=(replace(observation.opportunities[0],
            target_id=None,target_source=reference),))
        member=replace(source.party[0],pc=replace(source.party[0].pc,initiative=3,awareness=5),
            talents=(*source.party[0].talents,*KEEN),policy=PcMeleePolicy.AUTOMATIC_COMBAT,perception=observation)
        source=replace(source,party=(member,))
        self.assertIsNone(selected_pc_perception(tactical_snapshot(source,actor='pc')))
        before=prepare_pc_melee_state(source)
        paid=PcMeleeStep(before,build_pc_miracle(before,'pc','gm:reinforcements')).state
        target=next(row for row in paid.reinforcements if row.source.arrival.spec.id=='beast')
        full=target.source.arrival.spec.npc
        rng=ScriptedD10((1,1,1)+tuple(8 for _ in range(full.characteristics.agility)))
        step=first_perception(source,rng,before=paid)
        rng.assert_exhausted()
        proof=step.proof.proof
        self.assertEqual(proof.request.opportunity.target_id,target.source.actor_id)
        self.assertIsNone(proof.request.opportunity.target_source)
        self.assertEqual(proof.source.opportunities[0].target_source,reference)
        self.assertEqual(proof.request.opposition_test.profile.base_dice,full.characteristics.agility)
        self.assertEqual(proof.request.opposition_test.profile.threshold,full.skills.stealth)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_arrived_full_creature_uses_its_own_keen_eyed_action_on_real_next_round_turn(self):
        self._assert_arrived_creature_observation(PerceptionKind.DISTANT_THREAT,TalentId.KEEN_EYED)

    def test_arrived_full_creature_uses_its_own_exceptional_hearing(self):
        self._assert_arrived_creature_observation(PerceptionKind.FAINT_SOUND,TalentId.EXCEPTIONAL_HEARING)

    def _assert_arrived_creature_observation(self,kind,talent):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.integration.test_pc_morr_combat import Constant
        from towr.domain.faith_creature_source_models import FullCreatureSource,CreatureCharacteristics,CreatureSkills
        from towr.domain.movement_models import MovementSpeed
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.talent_models import TalentOwnerFacts
        from towr.domain.weapon_inventory_models import WeaponGrip
        source=reinforcement_source()
        context=source.battlefield.faith_context
        generated=npc()
        definition=generated.participant('complete').definition
        audible=kind is PerceptionKind.FAINT_SOUND
        initiative=4 if audible else 3
        observation=perception_source('minion1',opposed=False,kind=kind)
        observation=replace(observation,known_languages=() if audible else observation.known_languages,
            opportunities=(replace(observation.opportunities[0],round_number=2),))
        definition=replace(definition,id='authored:observer',source_rule_id='authored:observer',
            generated_components=None,attacks=definition.attacks[:1],
            talents=(paid_talent(talent),) if audible else KEEN,
            talent_facts=TalentOwnerFacts(initiative=initiative),perception=observation)
        creature=FullCreatureSource(context.gm_confirmation_id,
            CreatureCharacteristics(3,3,4,3,initiative,3,3,3),
            CreatureSkills(4,4,3,3,3,3,3,3,5,3,4,3,3,3,3,3),MovementSpeed.NORMAL,
            definition,generated.weapons,generated.armour,(),None,False,False,
            usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        if audible:
            with self.assertRaisesRegex(ValueError,'actual creature initiative'):
                replace(creature,characteristics=replace(creature.characteristics,initiative=3))
            with self.assertRaisesRegex(ValueError,'usable Initiative'):
                replace(creature,characteristics=replace(creature.characteristics,initiative=0),
                    definition=replace(definition,talents=(free_talent(talent),),talent_facts=None))
        offer=context.miracle_offers[0]
        offer=replace(offer,reinforcements=(replace(offer.reinforcements[1],npc=creature),))
        source=replace(source,battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        paid=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=paid.reinforcements[0].source.actor_id
        step=first_perception(source,Constant(10),before=paid)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.actor_id,actor)
        self.assertEqual(proof.previous_round.round_number,2)
        self.assertIs(proof.request.opportunity.kind,kind)
        self.assertEqual(proof.request.actor_test.profile.base_dice,initiative)
        self.assertEqual(proof.request.actor_test.profile.threshold,5)
        self.assertFalse(proof.result.success)
        self.assertIsNone(proof.decline)
        self.assertFalse(hasattr(step.source.enemy(actor).state,'fate'))
        self.assertEqual(PcMeleeStep(*deepcopy((step.source,step.proof))).state,step.state)

    def test_confirmed_faint_sound_uses_auditory_awareness_and_its_own_paid_help(self):
        from tests.integration.test_pc_morr_combat import Constant
        from tests.support.magic_weapon_battles import magic_battle
        from tests.support.magic_weapon_fixtures import native
        from tests.unit.test_ingestion_models import exposure
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.exceptional_hearing_models import EXCEPTIONAL_HEARING_RULE_ID
        from towr.domain.help_models import HELP_BONUS_RULE_ID
        from towr.domain.pc_perception_help_models import PcPerceptionHelp
        from towr.domain.test_models import TestQuality

        source = magic_battle('staff',players=2,pc_toughness=3)
        helper, listener = source.party
        helper = replace(helper,pc=replace(helper.pc,reason=3,recall=5))
        subject = source.enemy_activation_order[0]
        build = perception_source(subject,kind=PerceptionKind.FAINT_SOUND,opposed=False)
        observation = replace(build,known_languages=())
        listener = replace(listener,pc=replace(listener.pc,initiative=3,awareness=5),perception=observation,
            talents=(free_talent(TalentId.EXCEPTIONAL_HEARING),))
        help_row = PcPerceptionHelp(helper.actor_id,listener.actor_id,observation.opportunities[0].id,
            1,Skill.RECALL,'gm:identify-the-noise')
        for condition in (Condition.BLINDED,Condition.DEAFENED):
            with self.subTest(condition=condition):
                dose = exposure(target=listener.actor_id,anchor_actor_id=helper.actor_id,rating=8,
                    failure_conditions=(condition,))
                scene = replace(source.battlefield,darkness=True,toxin_exposures=(dose,),perception_help=(help_row,))
                battle = replace(source,party=(helper,listener),battlefield=scene)
                battle = parse_pc_melee_simulation_request(json.dumps(native(battle))).request.scenario
                if condition is Condition.DEAFENED:
                    from tests.integration.test_distract_native import first_step
                    from towr.domain.pc_ingestion_models import PcIngestionProof
                    from towr.domain.pc_perception_help_models import selected_perception_help
                    applied = first_step(battle,PcIngestionProof,rng=Constant(1))
                    self.assertIsNone(selected_perception_help(applied.state))
                    continue
                step = first_perception(battle,Constant(1))
                proof = pc_melee_proof_event(step.proof)
                self.assertEqual(proof.request.talent.id,TalentId.EXCEPTIONAL_HEARING)
                self.assertEqual(proof.receipt.executor_rule_id,EXCEPTIONAL_HEARING_RULE_ID)
                self.assertIs(proof.result.actor_test.trace.quality,TestQuality.NORMAL)
                self.assertEqual(proof.result.actor_test.trace.rolled_dice,6)
                self.assertIn(HELP_BONUS_RULE_ID,proof.result.actor_test.trace.applied_rule_ids)
                self.assertEqual(proof.result.information,observation.opportunities[0].information)
                self.assertFalse(proof.result.revealed_target)
                with self.assertRaises(ValueError):
                    PcMeleeStep(step.state,step.proof)

    def test_faint_sound_requires_its_acquisition_and_cannot_reveal_or_oppose(self):
        from towr.domain.perception_models import validate_perception_source

        sound = replace(perception_source('minion1',kind=PerceptionKind.FAINT_SOUND,opposed=False),
            known_languages=())
        with self.assertRaises(ValueError):
            validate_perception_source(KEEN,None,sound)
        for changes in (dict(opposed=True),dict(reveal_target_on_success=True),
                dict(initially_hidden_from_observer_confirmed=True),dict(test_required=False)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(sound.opportunities[0],**changes)
