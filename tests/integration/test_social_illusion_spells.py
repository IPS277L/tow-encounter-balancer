"""Social Illusions through actual Casting, action and inspection owners."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_distraction_models import PcDistractProof
from towr.domain.pc_magic_source_models import pc_spell_definition
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_social_expectation_models import ExpectationResponse, PcSocialEncounter
from towr.domain.pc_social_illusion_models import (
    FACE, GLAMOUR, GOLD, PcSocialIllusionCheck, PcSocialIllusionInspectionProof,
    fools_gold_appearance, live_social_illusions,
)
from towr.domain.distraction_models import DistractOpportunity
from towr.domain.talent_catalog import TalentStatusTier
from towr.domain.test_models import DiceModifier, QualityModifier, Skill, TestQuality
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


ENEMY = 'generated-npc:1'
FACE_DECLARATION = dict(caster_id='pc',target_id=ENEMY,plausible_acquaintance='a prior market visit',
    gm_confirmation_id='gm:handshake')
GOLD_DECLARATION = dict(caster_id='pc',object_id='coins',zone=0,original_appearance='brass',
    apparent_appearance='gold',gm_confirmation_id='gm:touch')
GLAMOUR_DECLARATION = dict(caster_id='pc',target_id='pc',more_attractive=True,gm_confirmation_id='gm:observation',
    status_shift=1,wardrobe_confirmation_id='gm:coat')


def checks(battle,proof_type):
    return [step for step in battle.steps if type(pc_melee_proof_event(step.proof)) is proof_type]


def speech_source(spell,*,modifier=0,accepted=True):
    declaration = {'friendly_faces':[FACE_DECLARATION]} if spell is FACE else {'glamours':[GLAMOUR_DECLARATION]}
    source = scenario_for(command_for(spell,count=1,initial_range='close',**declaration))
    player, = source.party
    player = replace(player,pc=replace(player.pc,fellowship=3,charm=5),
        talent_facts=replace(player.talent_facts,status=TalentStatusTier.BRASS))
    npc = replace(source.enemies[0].definition.generated_components,reason=3,willpower=2,talent_facts=None,talents=())
    offer = DistractOpportunity('plea','pc',ENEMY,Skill.CHARM,2)
    modifier_facts = (PcSocialIllusionCheck(spell,'pc','pc',ENEMY,'plea',2,'gm:plausible',modifier),) if accepted else ()
    standing = PcSocialEncounter('meeting','pc',ENEMY,'plea',2,TalentStatusTier.SILVER,ExpectationResponse.CONFORMS)
    scene = replace(source.battlefield,distract_opportunities=(offer,),social_encounters=(standing,),
        social_illusion_checks=modifier_facts)
    return replace(source,party=(player,),enemies=(npc.participant(ENEMY),),max_rounds=2,battlefield=scene)


class SocialIllusionTests(PcPreparedAssertions, TestCase):
    def test_face_adds_live_potency_only_to_declared_fellowship_check(self):
        for accepted in (False,True):
            with self.subTest(accepted=accepted):
                source = speech_source(FACE,accepted=accepted)
                battle = run_pc_melee_scenario(source,Constant(1))
                step, = checks(battle,PcDistractProof)
                proof = pc_melee_proof_event(step.proof)
                _,effect = live_social_illusions(step.source,FACE)[0]
                test = proof.execution.source_request.test.initiator
                modifier = DiceModifier(pc_spell_definition(FACE).rule_id,effect.potency)
                self.assertEqual(modifier in test.dice_modifiers,accepted)
                self.assertTrue(live_social_illusions(battle.state,FACE))

    def test_glamour_caps_declared_difficulty_and_uses_the_wardrobe_tier(self):
        source = speech_source(GLAMOUR,modifier=-7)
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        battle = run_pc_melee_scenario(source,Constant(1))
        step, = checks(battle,PcDistractProof)
        proof = pc_melee_proof_event(step.proof)
        _,effect = live_social_illusions(step.source,GLAMOUR)[0]
        self.assertIs(proof.social_standing.effective_status,TalentStatusTier.SILVER)
        self.assertIs(proof.social_standing.glamour_status,TalentStatusTier.SILVER)
        self.assertEqual(proof.social_standing.modifier.amount,1)
        test = proof.execution.source_request.test.initiator
        self.assertIn(DiceModifier(pc_spell_definition(GLAMOUR).rule_id,-effect.potency),test.dice_modifiers)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_glamour_does_not_stack_with_quick_change_and_preserves_voucher(self):
        from tests.integration.test_social_talents_native import identity_request, public_scenario
        from towr.domain.pc_social_identity_models import PcQuickChangeProof

        for voucher,expected in ((False,TalentStatusTier.SILVER),(True,TalentStatusTier.GOLD)):
            with self.subTest(voucher=voucher):
                raw = identity_request(voucher=voucher)
                template = native_document(speech_source(GLAMOUR))['scenario']['party'][0]
                actor = raw['party'][0]
                actor['talents'] += template['talents']
                actor['magic'] = template['wizard']
                actor['characteristics']['reason'] = 3
                actor['skills']['willpower'] = 10
                raw['scene']['range'] = 'close'
                raw['max_rounds'] = 2
                raw['targets']['started_rounds'] = dict(numerator=2,denominator=1)
                raw['scene']['distract_opportunities'][0]['round_number'] = 2
                raw['scene']['social_encounters'][0]['round_number'] = 2
                raw['scene']['glamours'] = [GLAMOUR_DECLARATION]
                raw['scene']['social_illusion_checks'] = [dict(spell=GLAMOUR.value,caster_id='pc',actor_id='pc',
                    target_id=ENEMY,opportunity_id='plea',round_number=2,gm_confirmation_id='gm:outfit')]
                battle = run_pc_melee_scenario(public_scenario(raw),Constant(1))
                disguise, = checks(battle,PcQuickChangeProof)
                self.assertTrue(pc_melee_proof_event(disguise.proof).result.succeeded)
                step, = checks(battle,PcDistractProof)
                standing = pc_melee_proof_event(step.proof).social_standing
                self.assertIs(standing.glamour_status,TalentStatusTier.SILVER)
                self.assertIs(standing.effective_status,expected)
                self.assertIsNone(standing.disguise_id)

    def test_gold_projects_each_observers_appearance_and_rejects_altered_inspection(self):
        offers = [dict(spell=GOLD.value,caster_id='pc',observer_id=ENEMY,round_number=1,gm_confirmation_id='gm:inspect')]
        command = command_for(GOLD,count=1,initial_range='close',fools_gold=[GOLD_DECLARATION],
            social_illusion_inspections=offers)
        for dice,recognized in ((Constant(1),True),(PrefixDice((1,1,1)),False)):
            with self.subTest(recognized=recognized):
                source = scenario_for(command)
                npc = mage(champion=True)
                npc = replace(npc,initiative=4,awareness=5,wizard=replace(npc.wizard,memorised_spells=()))
                source = replace(source,enemies=(npc.participant(ENEMY),))
                battle = run_pc_melee_scenario(source,dice)
                step, = checks(battle,PcSocialIllusionInspectionProof)
                proof = step.proof
                self.assertEqual(proof.recognized,recognized)
                self.assertIn(QualityModifier(pc_spell_definition(GOLD).rule_id,TestQuality.GLORIOUS),proof.test.quality_modifiers)
                self.assertEqual(fools_gold_appearance(step.source,'coins',ENEMY),'gold')
                self.assertEqual(fools_gold_appearance(step.state,'coins',ENEMY),'brass' if recognized else 'gold')
                self.assertEqual(fools_gold_appearance(step.state,'coins','pc'),'brass')
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(step.source,replace(proof,potency=proof.potency+1))

    def test_gold_is_tied_to_its_object_and_ends_on_actual_victory(self):
        source = scenario_for(command_for(GOLD,count=1,allies=1,initial_range='close',fools_gold=[GOLD_DECLARATION]))
        caster,ally = source.party
        ally = replace(ally,pc=replace(ally.pc,strength=8,weapon_skill=8,melee=9),talent_facts=None)
        npc = replace(source.enemies[0].definition.generated_components,toughness=1,agility=1,defence=2,
            talents=(),talent_facts=None)
        battle = run_pc_melee_scenario(replace(source,party=(caster,ally),enemies=(npc.participant(ENEMY),)),Constant(1))
        last = battle.steps[-1]
        self.assertEqual(fools_gold_appearance(last.source,'coins',ENEMY),'gold')
        self.assertEqual(fools_gold_appearance(last.state,'coins',ENEMY),'brass')
        self.assertIsNone(fools_gold_appearance(last.state,'other',ENEMY))

    def test_face_requires_inspection_before_paid_dispelling(self):
        offers = [dict(spell=FACE.value,caster_id='pc',observer_id=ENEMY,round_number=1,gm_confirmation_id='gm:inspect')]
        source = scenario_for(command_for(FACE,count=1,initial_range='close',friendly_faces=[FACE_DECLARATION],
            social_illusion_inspections=offers))
        wizard = mage(champion=True)
        npc = replace(wizard,initiative=3,awareness=5,willpower=8,reason=6,talents=(*wizard.talents,free_dispeller()),
            wizard=replace(wizard.wizard,memorised_spells=()))
        source = replace(source,enemies=(npc.participant(ENEMY),))
        battle = run_pc_melee_scenario(source,PrefixDice((1,)*3+(10,)*80))
        self.assertFalse(checks(battle,PcOngoingDispelCommitProof))
        self.assertFalse(checks(battle,PcSocialIllusionInspectionProof)[0].proof.recognized)
        battle = run_pc_melee_scenario(source,PrefixDice((1,)*3+(10,)*6+(1,)*30))
        discovery, = checks(battle,PcSocialIllusionInspectionProof)
        dispel, = checks(battle,PcOngoingDispelCommitProof)
        self.assertTrue(discovery.proof.recognized)
        self.assertEqual(discovery.proof.instance_id,dispel.proof.result.source.instance.id)
        self.assertTrue(dispel.proof.result.ended)
        self.assertFalse(live_social_illusions(dispel.state,FACE))

    def test_dynamic_search_replay_preserves_declared_inspection(self):
        from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result, execute_dynamic_encounter
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(GOLD,count=1,initial_range='close',fools_gold=[GOLD_DECLARATION],
            social_illusion_inspections=[dict(spell=GOLD.value,caster_id='pc',observer_id=ENEMY,round_number=1,
                gm_confirmation_id='gm:inspect')])
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.social_illusion_inspections,
            command.request.battlefield.social_illusion_inspections)
        self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
