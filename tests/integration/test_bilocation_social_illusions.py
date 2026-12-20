"""Physical ownership of social Illusions through copy, inspection and revelation."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_bilocation_pit import initial_pit
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_initial_bilocation import seed
from tests.integration.test_initial_bilocation_buffs import generated_document
from tests.integration.test_initial_social_illusions import without_memorised_spells, inspection
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import scenario, steps
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import ENEMY, FACE_DECLARATION, speech_source
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_bilocation_combat import (
    PcBilocationAppearance, PcBilocationRevealProof, bilocation_body_targets,
)
from towr.domain.pc_bilocation_models import BilocationBody, InitialSpellBody, PcBilocation, PcBilocationTurn
from towr.domain.pc_countercasting_models import PcCastingCommitProof
from towr.domain.pc_distraction_models import PcDistractProof
from towr.domain.pc_magic_source_models import pc_spell_definition
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_social_illusion_models import (
    FACE, GLAMOUR, PcGlamour, PcSocialIllusionInspectionProof, live_social_illusions,
    social_illusion_placements,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentStatusTier
from towr.domain.test_models import DiceModifier
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def copy_fact(actor, zone, rounds=1):
    return PcBilocation(actor,f'arena:zone:{zone}','gm:copy',tuple(
        PcBilocationTurn(number,BilocationBody.SECOND) for number in range(1,rounds+1)))


def affected_placements(state, spell):
    return tuple(placement for row,effect in live_social_illusions(state,spell)
        for placement in social_illusion_placements(state,row,effect))


def glamour_source(body):
    source = without_memorised_spells(speech_source(GLAMOUR,modifier=-7))
    fact, = source.battlefield.glamours
    scene = replace(source.battlefield,bilocations=(copy_fact('pc',0,2),),
        glamours=(replace(fact,body=body),))
    return replace(source,battlefield=scene)


class BilocationSocialIllusionTests(PcPreparedAssertions, TestCase):
    def test_initial_glamour_roundtrip_and_fellowship_check_follow_selected_body(self):
        for body in InitialSpellBody:
            with self.subTest(body=body):
                source = with_spells(glamour_source(body),seed('pc'),prior_spell(GLAMOUR,('pc',),potency=2))
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                self.assertEqual(restored,source)
                battle = run_pc_melee_scenario(restored,Constant(1))
                appearance, = steps(battle,PcBilocationAppearance)
                physical = bilocation_body_targets(appearance.state,'pc')
                affected = affected_placements(appearance.state,GLAMOUR)
                self.assertEqual({physical[placement].body_id == 'pc' for placement in affected},
                    {True,False} if body is InitialSpellBody.BOTH else {body is InitialSpellBody.FIRST})
                action, = steps(battle,PcDistractProof)
                self.assertIs(bilocation_body_targets(action.source,'pc')['pc'].body_id == 'pc',False)
                proof = pc_melee_proof_event(action.proof)
                test = proof.execution.source_request.test.initiator
                applicable = body is not InitialSpellBody.FIRST
                self.assertEqual(DiceModifier(pc_spell_definition(GLAMOUR).rule_id,-2) in test.dice_modifiers,applicable)
                self.assertIs(proof.social_standing.effective_status,
                    TalentStatusTier.SILVER if applicable else TalentStatusTier.BRASS)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_explicit_social_recipient_is_required_and_both_is_initial_only(self):
        with self.assertRaisesRegex(ValueError,'physical recipient'):
            with_spells(glamour_source(None),seed('pc'),prior_spell(GLAMOUR,('pc',)))
        with self.assertRaisesRegex(ValueError,'confirmed initial'):
            with_spells(glamour_source(InitialSpellBody.BOTH),seed('pc'))
        with self.assertRaisesRegex(ValueError,'physical recipient'):
            with_spells(glamour_source(InitialSpellBody.SECOND),prior_spell(GLAMOUR,('pc',)))

    def test_actual_face_cast_on_the_second_body_at_close_range(self):
        source = scenario_for(command_for(FACE,count=1,initial_range='close',friendly_faces=[FACE_DECLARATION]))
        enemy = mage(champion=True)
        enemy = replace(enemy,wizard=replace(enemy.wizard,lores=('illusion',),memorised_spells=()))
        fact, = source.battlefield.friendly_faces
        source = replace(source,enemies=(enemy.participant(ENEMY),),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,bilocations=(copy_fact(ENEMY,0),),friendly_faces=(replace(fact,body=InitialSpellBody.SECOND),)))
        source = with_spells(source,seed(ENEMY))
        battle = run_pc_melee_scenario(source,Constant(1))
        cast, = tuple(step for step in steps(battle,PcCastingCommitProof) if step.proof.casting.spell_id is FACE)
        effect, = cast.proof.casting.targets.follow_ups
        target = bilocation_body_targets(cast.source,ENEMY)[effect.target_id]
        self.assertNotEqual(target.body_id,ENEMY)
        self.assertEqual(affected_placements(cast.state,FACE),(effect.target_id,))

    def test_face_inspection_and_dispelling_end_the_inherited_instance_on_both(self):
        source = scenario_for(command_for(FACE,count=1,initial_range='close',friendly_faces=[FACE_DECLARATION],
            social_illusion_inspections=[inspection(FACE)]))
        caster, = without_memorised_spells(source).party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        witness = mage(champion=True)
        witness = replace(witness,initiative=4,awareness=5,willpower=8,reason=6,
            talents=(*witness.talents,free_dispeller()),wizard=replace(witness.wizard,lores=('illusion',),memorised_spells=()))
        fact, = source.battlefield.friendly_faces
        source = replace(source,party=(caster,),enemies=(witness.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),battlefield=replace(source.battlefield,
                ambushing_side=CombatSide.OPPOSITION,bilocations=(copy_fact(ENEMY,1),),
                friendly_faces=(replace(fact,body=InitialSpellBody.BOTH),)))
        source = with_spells(source,seed(ENEMY),prior_spell(FACE,(ENEMY,),identifier='start:face'))
        battle = run_pc_melee_scenario(source,Constant(1))
        discovery, = steps(battle,PcSocialIllusionInspectionProof)
        self.assertEqual(len(affected_placements(discovery.source,FACE)),2)
        self.assertTrue(discovery.proof.recognized)
        self.assertEqual(discovery.proof.body,bilocation_body_targets(discovery.source,ENEMY)[ENEMY])
        with self.assertRaises(ValueError):
            complete_pc_melee_step(discovery.source,replace(discovery.proof,body=None))
        dispel, = steps(battle,PcOngoingDispelCommitProof)
        self.assertEqual(dispel.proof.result.source.instance.id,discovery.proof.instance_id)
        self.assertTrue(dispel.proof.result.ended)
        self.assertFalse(affected_placements(dispel.state,FACE))

    def test_prior_glamour_is_inherited_by_both_bodies_when_copied_during_battle(self):
        source = scenario(RangedWeaponRange.MEDIUM,damage=1)
        source = replace(source,battlefield=replace(source.battlefield,
            glamours=(PcGlamour('pc1','pc1',True,'gm:coat'),)))
        source = with_spells(source,prior_spell(GLAMOUR,('pc1',),caster='pc1'))
        battle = run_pc_melee_scenario(source,Constant(1))
        appearance, = steps(battle,PcBilocationAppearance)
        self.assertEqual(affected_placements(appearance.source,GLAMOUR),('pc1',))
        self.assertEqual(set(affected_placements(appearance.state,GLAMOUR)),
            set(bilocation_body_targets(appearance.state,'pc1')))

    def test_revelation_preserves_only_the_survivors_social_illusion(self):
        for buried in BilocationBody:
            with self.subTest(buried=buried):
                source = initial_pit((buried,1))
                scene = replace(source.battlefield,glamours=(PcGlamour('pc1','pc1',True,'gm:coat',
                    body=InitialSpellBody.SECOND),))
                # Bind both sources before constructing the final scenario.
                source = replace(source,battlefield=scene)
                glamour = prior_spell(GLAMOUR,('pc1',),caster='pc1').bind(source)
                source = replace(source,ongoing_spells=(*source.ongoing_spells,glamour))
                battle = run_pc_melee_scenario(source,Constant(1))
                reveal, = steps(battle,PcBilocationRevealProof)
                self.assertEqual(affected_placements(reveal.state,GLAMOUR),('pc1',) if buried is BilocationBody.FIRST else ())

    def test_dynamic_generated_social_illusion_replay_retains_both_physical_recipients(self):
        raw = generated_document()
        actor = 'generated-npc:2'
        raw['scene']['glamours'] = [dict(caster_id=actor,target_id=actor,more_attractive=True,
            gm_confirmation_id='gm:prior-coat',body='both')]
        ward = raw['ongoing_spells'][0]
        ward.update(spell='glamour',accessible_actor_ids=[],recipient_ids=[actor])
        ward.pop('recipient_bodies')
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['glamours'][0].pop('body')
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertIs(replay.scenario.battlefield.glamours[0].body,InitialSpellBody.BOTH)
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        appearance, = steps(battle,PcBilocationAppearance)
        self.assertEqual(set(affected_placements(appearance.state,GLAMOUR)),
            set(bilocation_body_targets(appearance.state,actor)))
