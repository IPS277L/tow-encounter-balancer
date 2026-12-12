"""Social expectations and Longbeard use actual typed battle sources."""
import json
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.integration.test_distract_native import first_step
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import paid_talent_document
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_distraction_models import PcDistractProof, PcDistractRecovery
from towr.domain.pc_longbeard_models import LONGBEARD_RECOVERY_RULE_ID
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_social_expectation_models import LONGBEARD_SOCIAL_RULE_ID, STATUS_RULE_ID, pc_social_disgrace
from towr.domain.pc_social_identity_models import PcQuickChangeProof, QUICK_CHANGE_RULE_ID, SECRET_BLOODLINE_RULE_ID
from towr.domain.talent_catalog import TalentId, TalentStatusTier


def social_request(*, longbeard=False, voucher=True):
    raw = request('staff')
    actor = raw['party'][0]
    actor['characteristics']['fellowship'] = 5
    actor['skills']['charm'] = 5
    actor['resources']['fate'] = 0
    actor['talent_facts'] = {'status':'brass'}
    if longbeard:
        actor['talent_facts']['origin'] = 'dwarf'
        actor['talents'] = [paid_talent_document(TalentId.LONGBEARD)]
        actor['talents'][0]['acquisitions'][0]['phase'] = 'creation'
    facts = dict(meeting_id='meeting',actor_id='pc',npc_id='generated-npc:1',opportunity_id='plea',
        round_number=1,status='gold' if voucher else 'brass',status_response='conforms',
        disgrace_confirmed=True)
    if longbeard:
        facts['longbeard_response'] = 'defies'
    if voucher:
        sponsor = deepcopy(actor)
        sponsor.update(actor_id='voucher',talents=[paid_talent_document(TalentId.VOUCH_FOR_THEM)],
            talent_facts={'status':'gold'})
        raw['party'].append(sponsor)
        facts['voucher_id'] = 'voucher'
    raw['scene'].update(range='medium',social_encounters=[facts],distract_opportunities=[
        dict(id='plea',actor_id='pc',target_id='generated-npc:1',skill='charm',round_number=1)])
    raw['npc_count'] = dict(minimum=1,maximum=1)
    raw['search_space'].update(allowed_origins=['dwarf'],allowed_statuses=['silver'],reason=[2],willpower=[3],mount=[None])
    return raw


def public_scenario(raw, *, talent=None):
    command = parse_dynamic_encounter_request(json.dumps(raw))
    rng = Random(21)
    opponent = next(row for row in (command.request.sample_npc(rng) for _ in range(24))
        if talent is None or any(acquisition.id is talent for acquisition in row.talents))
    source = command.request.scenario((opponent,),'social')
    return parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario


class SocialTalentTests(TestCase):
    def test_voucher_status_and_shared_disgrace_are_bound_to_actual_listener(self):
        step = first_step(public_scenario(social_request()),PcDistractProof)
        proof = pc_melee_proof_event(step.proof)
        standing = proof.social_standing
        self.assertIs(standing.effective_status,TalentStatusTier.GOLD)
        self.assertEqual(standing.modifier.rule_id,STATUS_RULE_ID)
        self.assertEqual(standing.modifier.amount,1)
        self.assertIn(standing.modifier,proof.execution.source_request.test.initiator.dice_modifiers)
        self.assertEqual(pc_social_disgrace(step.state,'generated-npc:1'),('pc','voucher'))
        self.assertEqual(pc_social_disgrace(step.state,'unrelated'),())
        with self.assertRaisesRegex(ValueError,'social standing'):
            PcMeleeStep(step.source,replace(proof,social_standing=None))

    def test_dwarf_listener_applies_only_longbeard_expectations(self):
        step = first_step(public_scenario(social_request(longbeard=True)),PcDistractProof)
        proof = pc_melee_proof_event(step.proof)
        modifiers = proof.execution.source_request.test.initiator.dice_modifiers
        self.assertEqual([(row.rule_id,row.amount) for row in modifiers],[(LONGBEARD_SOCIAL_RULE_ID,-1)])

    def test_generated_longbeard_rolls_extra_die_to_refocus(self):
        raw = social_request(voucher=False)
        raw['scene'].pop('social_encounters')
        raw['search_space']['allowed_talents'] = ['longbeard']
        source = public_scenario(raw,talent=TalentId.LONGBEARD)
        dice = ScriptedD10((2,)*5+(8,)*2+(8,2))
        step = first_step(source,PcDistractRecovery,rng=dice)
        dice.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.result.resolution.removed)
        self.assertIsNone(proof.glorious)
        self.assertIn(LONGBEARD_RECOVERY_RULE_ID,proof.result.resolution.test_result.trace.applied_rule_ids)

    def test_conflicting_vouchers_for_one_meeting_fail_at_admission(self):
        raw = social_request()
        facts = raw['scene']['social_encounters'][0]
        raw['scene']['social_encounters'].append(dict(facts,opportunity_id='later',round_number=2,voucher_id='other'))
        with self.assertRaisesRegex(DynamicEncounterInputError,'one confirmed voucher'):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_longbeard_in_command_removes_an_allied_condition(self):
        from tests.integration.test_hold_the_line_native import first_hold,hold_battle
        from tests.support.talent_sources import free_talent
        from towr.domain.talent_catalog import TalentOrigin
        source = hold_battle()
        holder = source.party[0]
        holder = replace(holder,talents=(*holder.talents,free_talent(TalentId.LONGBEARD)),
            talent_facts=replace(holder.talent_facts,origin=TalentOrigin.DWARF))
        source = replace(source,party=(holder,*source.party[1:]))
        step = first_hold(source,ScriptedD10((10,)*200))
        proof = pc_melee_proof_event(step.proof)
        self.assertEqual(proof.result.leadership.trace.rolled_dice,6)
        self.assertIn(LONGBEARD_RECOVERY_RULE_ID,proof.result.leadership.trace.applied_rule_ids)

    def test_generated_voucher_uses_declared_status_and_acquisition(self):
        from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result,execute_dynamic_encounter
        raw = social_request(voucher=False)
        raw['scene'].pop('social_encounters')
        raw['search_space'].update(allowed_statuses=['gold'],fellowship=[4],allowed_talents=['vouch_for_them'])
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        scenario = public_scenario(raw,talent=TalentId.VOUCH_FOR_THEM)
        self.assertIs(scenario.enemies[0].definition.generated_components.talent_facts.status,TalentStatusTier.GOLD)
        raw = social_request()
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = result['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['social_encounters'],raw['scene']['social_encounters'])
        from towr.simulation.pc_melee_process import PcMeleeProcessSession
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        trial = parse_pc_melee_simulation_request(json.dumps(replay)).request
        with PcMeleeProcessSession(workers=2,batch_size=1) as session:
            self.assertEqual(run_pc_melee_simulation(trial),session.run(trial))

    def test_status_applies_to_charm_scrutiny_and_respects_drained(self):
        from tests.integration.test_scrutiny_native import scrutiny_battle
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.condition_models import Condition
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_scrutiny_models import PcScrutinyProof
        from towr.domain.pc_social_expectation_models import ExpectationResponse, PcSocialEncounter
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.talent_models import TalentOwnerFacts
        for drained in (False,True):
            with self.subTest(drained=drained):
                source = scrutiny_battle(charm=True)
                actor = source.party[0]
                actor = replace(actor,talent_facts=TalentOwnerFacts(status=TalentStatusTier.SILVER))
                toxin = exposure(failure_conditions=(Condition.DRAINED,))
                scene = PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,social_encounters=(
                    PcSocialEncounter('meeting','pc1','minion1','study',1,TalentStatusTier.SILVER,
                        ExpectationResponse.CONFORMS),),toxin_exposures=(toxin,) if drained else ())
                rolls = ScriptedD10(((10,)*actor.pc.toughness if drained else ())+(2,)*40)
                battle = replace(source,party=(actor,),battlefield=scene,
                    facts=replace(source.facts,can_leave_zone=True))
                step = first_step(battle,PcScrutinyProof,rng=rolls)
                proof = pc_melee_proof_event(step.proof)
                self.assertEqual(proof.social_standing.modifier is not None,not drained)
                self.assertEqual(STATUS_RULE_ID in proof.result.comparison.actor_test.trace.applied_rule_ids,not drained)

    def test_longbeard_extinguish_bonus_and_ordinary_fire_test(self):
        from tests.support.talent_sources import free_talent
        from tests.unit.test_pc_extinguish import prepared
        from towr.domain.condition_models import Condition
        from towr.domain.pc_extinguish_models import _extinguish_test, build_pc_extinguish
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.talent_models import TalentOwnerFacts
        from towr.domain.test_models import Skill
        for drained in (False,True):
            with self.subTest(drained=drained):
                conditions = (Condition.ABLAZE,Condition.DRAINED) if drained else (Condition.ABLAZE,)
                state, actor = prepared(conditions=conditions)
                holder = replace(state.source.party[0],talents=(free_talent(TalentId.LONGBEARD),),
                    talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))
                state.source = replace(state.source,party=(holder,))
                request = build_pc_extinguish(state)
                self.assertEqual(any(row.rule_id==LONGBEARD_RECOVERY_RULE_ID
                    for row in request.choice.test.dice_modifiers),not drained)
                fire = _extinguish_test(state,actor,'fire-hazard',Skill.ENDURANCE,environmental=True)
                self.assertFalse(any(row.rule_id==LONGBEARD_RECOVERY_RULE_ID for row in fire.dice_modifiers))


def identity_request(*, familiar=False, voucher=False):
    raw = social_request(voucher=voucher)
    actor = raw['party'][0]
    actor['characteristics']['initiative'] = 2
    actor['skills']['dexterity'] = 4
    actor['talents'] = [paid_talent_document(TalentId.QUICK_CHANGE)]
    kit = dict(id='kit',kind='grooming_kit',hands_required=1,location='carried')
    actor['equipment']['tools'] = [kit]
    raw['scene']['quick_changes'] = [dict(id='veil',actor_id='pc',tool_id='kit',seconds_available=60,apparent_status='silver')]
    raw['scene']['social_encounters'][0].update(quick_change_id='veil',knows_actor_well=familiar,
        status='gold' if voucher else 'brass' if familiar else 'silver')
    return raw


class SocialIdentityTests(TestCase):
    def test_quick_change_resolves_once_before_first_turn_and_proves_actual_tool(self):
        for succeeds in (False,True):
            with self.subTest(succeeds=succeeds):
                scenario = public_scenario(identity_request())
                rolls = ScriptedD10(((2 if succeeds else 10),)*2+(2,)*40)
                disguise = first_step(scenario,PcQuickChangeProof,rng=rolls)
                self.assertIsNone(disguise.state.round_state.active_turn)
                self.assertEqual(disguise.state.round_state,disguise.source.round_state)
                self.assertEqual(disguise.proof.result.succeeded,succeeds)
                self.assertEqual(disguise.proof.request.preparation.tool_id,'kit')
                step = first_step(scenario,PcDistractProof,rng=rolls,before=disguise.state)
                standing = pc_melee_proof_event(step.proof).social_standing
                self.assertIs(standing.effective_status,TalentStatusTier.SILVER if succeeds else TalentStatusTier.BRASS)
                self.assertEqual(QUICK_CHANGE_RULE_ID in standing.applied_rule_ids,succeeds)
                with self.assertRaises(ValueError):
                    PcMeleeStep(disguise.state,disguise.proof)

    def test_familiar_listener_and_voucher_keep_their_confirmed_status(self):
        for familiar,voucher,expected in ((True,False,TalentStatusTier.BRASS),(False,True,TalentStatusTier.GOLD)):
            with self.subTest(familiar=familiar,voucher=voucher):
                step = first_step(public_scenario(identity_request(familiar=familiar,voucher=voucher)),PcDistractProof)
                standing = pc_melee_proof_event(step.proof).social_standing
                self.assertIs(standing.effective_status,expected)
                self.assertEqual(standing.disguise_id is None,familiar)
                self.assertEqual(standing.modifier.amount,1)

    def test_short_preparation_time_is_rejected(self):
        raw = identity_request()
        raw['scene']['quick_changes'][0]['seconds_available'] = 59
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_only_the_actual_revealed_bloodline_replaces_the_other_expectations(self):
        for bloodline,rule in (('ancestor',SECRET_BLOODLINE_RULE_ID),('other',LONGBEARD_SOCIAL_RULE_ID)):
            with self.subTest(bloodline=bloodline):
                raw = social_request(longbeard=True)
                talent = paid_talent_document(TalentId.SECRET_BLOODLINE)
                talent['acquisitions'][0].update(phase='creation',choice={'bloodline_id':'ancestor'})
                raw['party'][0]['talents'].append(talent)
                raw['scene']['social_encounters'][0].update(revealed_bloodline_id=bloodline,bloodline_response='conforms')
                step = first_step(public_scenario(raw),PcDistractProof)
                standing = pc_melee_proof_event(step.proof).social_standing
                self.assertEqual(standing.modifier.rule_id,rule)
                self.assertEqual(standing.revealed_bloodline_id,'ancestor' if bloodline=='ancestor' else None)

    def test_generated_sources_keep_lineage_and_kit_and_replay_uses_current_json(self):
        from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result,execute_dynamic_encounter
        raw = social_request(voucher=False)
        raw['search_space'].update(allowed_bloodlines=['ancestor'],allowed_grooming_kits=[
            dict(id='npc-kit',kind='grooming_kit',hands_required=1,location='carried')])
        raw['scene']['quick_changes'] = [dict(id='veil',actor_id='generated-npc:1',tool_id='npc-kit',
            seconds_available=60,apparent_status='gold')]
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(21)
        desired = {TalentId.QUICK_CHANGE,TalentId.SECRET_BLOODLINE}
        opponent = next(row for row in (command.request.sample_npc(rng) for _ in range(24))
            if {acquisition.id for acquisition in row.talents} == desired)
        self.assertTrue(command.request.space.contains(opponent))
        source = command.request.scenario((opponent,),'identity:generated')
        proof = pc_melee_proof_event(first_step(source,PcQuickChangeProof).proof)
        self.assertEqual(proof.actor_id,'generated-npc:1')
        self.assertIsNone(proof.glorious)
        self.assertIsNone(proof.decline)
        result = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        self.assertEqual(result['resolved_search_space']['allowed_grooming_kits'],raw['search_space']['allowed_grooming_kits'])
        replay = result['validations'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['quick_changes'],raw['scene']['quick_changes'])
        from towr.simulation.pc_melee_process import PcMeleeProcessSession
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        trial = parse_pc_melee_simulation_request(json.dumps(replay)).request
        with PcMeleeProcessSession(workers=2,batch_size=1) as session:
            self.assertEqual(run_pc_melee_simulation(trial),session.run(trial))

    def test_acquisition_equipment_fact_does_not_replace_physical_kit(self):
        raw = identity_request()
        actor = raw['party'][0]
        actor['equipment'].pop('tools')
        actor['talent_facts']['equipment'] = ['grooming_kit']
        step = first_step(public_scenario(raw),PcDistractProof)
        self.assertFalse(any(type(row) is PcQuickChangeProof for row in step.state.history))
        self.assertIsNone(pc_melee_proof_event(step.proof).social_standing.disguise_id)

    def test_quick_change_keeps_its_test_in_the_faith_journal(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        source = public_scenario(identity_request())
        sick = FaithAilment('sickness','gm:sickness',FaithAilmentKind.DISEASE)
        scene = replace(source.battlefield,faith_context=FaithSceneContext('gm:scene',(),(),
            ailments=(FaithAilmentState('generated-npc:1',(sick,)),)))
        source = replace(source,battlefield=scene)
        step = first_step(source,PcQuickChangeProof)
        self.assertIs(type(step.proof),PcFaithCombatProof)
        self.assertEqual(step.state.history[-1],pc_melee_proof_event(step.proof))
        social = first_step(source,PcDistractProof,before=step.state)
        self.assertIs(pc_melee_proof_event(social.proof).social_standing.effective_status,TalentStatusTier.SILVER)

    def test_allied_npc_uses_its_own_kit_and_a_forged_test_fails(self):
        from tests.integration.test_scrutiny_native import scrutiny_battle
        from tests.support.talent_sources import paid_talent
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_social_identity_models import PcQuickChangePreparation
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.talent_models import TalentOwnerFacts
        from towr.domain.tool_inventory_models import ToolItemSource, ToolKind
        from towr.domain.turn_models import CombatSide
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        source = scrutiny_battle()
        ally = source.npc_allies[0]
        kit = ToolItemSource('ally-kit',ToolKind.GROOMING_KIT,1,WeaponItemLocation.CARRIED,None)
        profile = replace(ally.definition.generated_components,dexterity=4,tools=(kit,),
            talents=(*ally.definition.talents,paid_talent(TalentId.QUICK_CHANGE)),
            talent_facts=TalentOwnerFacts(status=TalentStatusTier.BRASS))
        ally = profile.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
        scene = PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,quick_changes=(
            PcQuickChangePreparation('ally-veil','ally',kit.id,60,TalentStatusTier.GOLD),))
        battle = replace(source,npc_allies=(ally,),battlefield=scene,
            facts=replace(source.facts,can_leave_zone=True))
        step = first_step(battle,PcQuickChangeProof)
        self.assertTrue(step.proof.result.succeeded)
        self.assertEqual(step.proof.actor_id,'ally')
        self.assertIsNone(step.proof.decline)
        self.assertIsNone(step.proof.glorious)
        with self.assertRaisesRegex(ValueError,'changed its actual unused preparation'):
            PcMeleeStep(step.source,replace(step.proof,request=replace(step.proof.request,item_id='other')))
