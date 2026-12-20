"""Canonical pre-battle social Illusions through both JSON1 families."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_formal_spells import undead
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import (
    ENEMY, FACE_DECLARATION, GOLD_DECLARATION, checks, speech_source,
)
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_distraction_models import PcDistractProof
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_source_models import pc_spell_definition
from towr.domain.pc_melee_result_models import PcMeleeOutcome, initial_pc_melee_state, pc_melee_proof_event
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, PcOngoingDispelCommitProof
from towr.domain.pc_social_illusion_models import (
    FACE, GOLD, PcSocialIllusionInspectionProof, fools_gold_appearance, live_social_illusions,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier, QualityModifier, TestQuality
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def without_memorised_spells(source):
    caster, *allies = source.party
    caster = replace(caster,wizard=replace(caster.wizard,memorised_spells=()))
    return replace(source,party=(caster,*allies))


def inspection(spell):
    return dict(spell=spell.value,caster_id='pc',observer_id=ENEMY,round_number=1,gm_confirmation_id='gm:inspect')


class InitialSocialIllusionTests(PcPreparedAssertions, TestCase):
    def test_face_adds_effective_potency_only_at_the_declared_opportunity(self):
        for declared, resistant in ((False,False),(True,False),(True,True)):
            with self.subTest(declared=declared,resistant=resistant):
                source = without_memorised_spells(speech_source(FACE,accepted=declared))
                if resistant:
                    npc = source.enemies[0].definition.generated_components
                    npc = replace(npc,talents=(paid_talent(TalentId.MAGIC_RESISTANCE),))
                    source = replace(source,enemies=(npc.participant(ENEMY),))
                source = with_spells(source,prior_spell(FACE,(ENEMY,),potency=2))
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                self.assertEqual(restored,source)
                battle = run_pc_melee_scenario(restored,Constant(1))
                step, = checks(battle,PcDistractProof)
                test = pc_melee_proof_event(step.proof).execution.source_request.test.initiator
                self.assertEqual(DiceModifier(pc_spell_definition(FACE).rule_id,2-int(resistant))
                    in test.dice_modifiers,declared)
                self.assertFalse(completed_casting_proofs(battle.state.history))
                self.assertEqual(live_social_illusions(battle.state,FACE)[0][1].target_id,ENEMY)

    def test_face_requires_successful_inspection_for_dispelling(self):
        source = scenario_for(command_for(FACE,count=1,initial_range='close',friendly_faces=[FACE_DECLARATION],
            social_illusion_inspections=[inspection(FACE)]))
        caster, = without_memorised_spells(source).party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        witness = mage(champion=True)
        witness = replace(witness,initiative=4,awareness=5,willpower=8,reason=6,
            talents=(*witness.talents,free_dispeller()),wizard=replace(witness.wizard,memorised_spells=()))
        source = replace(source,party=(caster,),enemies=(witness.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        source = with_spells(source,prior_spell(FACE,(ENEMY,),identifier='start:face'))
        for dice, recognized in ((10,False),(1,True)):
            with self.subTest(recognized=recognized):
                battle = run_pc_melee_scenario(source,Constant(dice))
                discovery, = checks(battle,PcSocialIllusionInspectionProof)
                self.assertEqual(discovery.proof.recognized,recognized)
                dispels = checks(battle,PcOngoingDispelCommitProof)
                self.assertEqual(len(dispels),int(recognized))
                self.assertEqual(bool(live_social_illusions(battle.state,FACE)),not recognized)
                if recognized:
                    dispel, = dispels
                    self.assertEqual(dispel.proof.result.source.instance.id,discovery.proof.instance_id)
                    self.assertTrue(dispel.proof.result.ended)
                    with self.assertRaises(ValueError):
                        complete_pc_melee_step(discovery.source,replace(discovery.proof,instance_id='other:face'))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_gold_is_recognized_by_one_observer_at_a_time(self):
        source = scenario_for(command_for(GOLD,count=1,allies=1,initial_range='close',fools_gold=[GOLD_DECLARATION],
            social_illusion_inspections=[inspection(GOLD)]))
        wizard = mage(champion=True)
        witness = replace(wizard,initiative=4,awareness=5,wizard=replace(wizard.wizard,memorised_spells=()))
        source = replace(without_memorised_spells(source),enemies=(witness.participant(ENEMY),))
        source = with_spells(source,prior_spell(GOLD,(),potency=1))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        step, = checks(battle,PcSocialIllusionInspectionProof)
        self.assertTrue(step.proof.recognized)
        self.assertIn(QualityModifier(pc_spell_definition(GOLD).rule_id,TestQuality.GLORIOUS),
            step.proof.test.quality_modifiers)
        self.assertEqual(fools_gold_appearance(step.source,'coins',ENEMY),'gold')
        self.assertEqual(fools_gold_appearance(step.state,'coins',ENEMY),'brass')
        self.assertEqual(fools_gold_appearance(battle.state,'coins','ally:1'),'gold')
        self.assertFalse(checks(battle,PcOngoingBattleEndProof))

    def test_gold_dispelling_with_declared_access_restores_the_object(self):
        source = scenario_for(command_for(GOLD,count=1,initial_range='close',fools_gold=[GOLD_DECLARATION]))
        caster, = without_memorised_spells(source).party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        witness = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        source = replace(source,party=(caster,),enemies=(witness.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        source = with_spells(source,prior_spell(GOLD,(),access=(ENEMY,)))
        battle = run_pc_melee_scenario(source,Constant(1))
        step, = checks(battle,PcOngoingDispelCommitProof)
        self.assertEqual(fools_gold_appearance(step.source,'coins',ENEMY),'gold')
        self.assertEqual(fools_gold_appearance(step.state,'coins',ENEMY),'brass')

    def test_victory_restores_gold_and_preserves_false_acquaintance(self):
        source = scenario_for(command_for(FACE,count=1,allies=1,initial_range='close',
            friendly_faces=[FACE_DECLARATION],fools_gold=[GOLD_DECLARATION]))
        caster, ally = without_memorised_spells(source).party
        ally = replace(ally,pc=replace(ally.pc,strength=8,weapon_skill=8,melee=9),talent_facts=None)
        npc = replace(source.enemies[0].definition.generated_components,toughness=1,agility=1,defence=2,
            talents=(),talent_facts=None)
        source = replace(source,party=(caster,ally),enemies=(npc.participant(ENEMY),))
        source = with_spells(source,prior_spell(FACE,(ENEMY,),identifier='start:face'),
            prior_spell(GOLD,(),identifier='start:gold'))
        battle = run_pc_melee_scenario(source,Constant(1))
        self.assertIs(battle.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        end, = checks(battle,PcOngoingBattleEndProof)
        proof = pc_melee_proof_event(end.proof)
        self.assertEqual(proof.instance_ids,('start:gold',))
        self.assertEqual(fools_gold_appearance(end.source,'coins','ally:1'),'gold')
        self.assertEqual(fools_gold_appearance(battle.state,'coins','ally:1'),'brass')
        self.assertEqual(live_social_illusions(battle.state,FACE)[0][0].instance.id,'start:face')
        with self.assertRaises(ValueError):
            complete_pc_melee_step(end.source,replace(proof,instance_ids=('start:gold','start:face')))

    def test_initial_admission_requires_the_exact_declaration_and_eligible_recipient(self):
        source = scenario_for(command_for(FACE,count=1,initial_range='close',friendly_faces=[FACE_DECLARATION],
            fools_gold=[GOLD_DECLARATION],undead_creatures=[undead(ENEMY,form='skeleton')]))
        with self.assertRaisesRegex(ValueError,'immune Skeleton'):
            with_spells(source,prior_spell(FACE,(ENEMY,)))
        with self.assertRaisesRegex(ValueError,'matching scene declaration'):
            with_spells(source,prior_spell(FACE,('pc',)))
        with self.assertRaisesRegex(ValueError,'recognition'):
            prior_spell(FACE,(ENEMY,),access=(ENEMY,))
        gold = prior_spell(GOLD,(),identifier='start:gold')
        with self.assertRaisesRegex(ValueError,'one active instance'):
            with_spells(source,gold,replace(gold,instance_id='start:duplicate'))
        bound = gold.bind(source)
        renamed = replace(source.battlefield.fools_gold[0],object_id='other:coins')
        other = replace(source,battlefield=replace(source.battlefield,fools_gold=(renamed,)))
        with self.assertRaisesRegex(ValueError,'declared scene object'):
            replace(other,ongoing_spells=(bound,))

    def test_dynamic_search_pins_the_illusionist_and_replays_both_sources(self):
        document = generated_ward_document()
        document['search_space']['allowed_magic_sources'][1]['magic'].update(lores=['illusion'],memorised_spells=[])
        actor = 'generated-npc:2'
        document['scene']['friendly_faces'] = [dict(FACE_DECLARATION,caster_id=actor,target_id='pc')]
        document['scene']['fools_gold'] = [dict(GOLD_DECLARATION,caster_id=actor)]
        common = dict(caster_id=actor,potency=2,gm_confirmation_id='gm:prior',accessible_actor_ids=[])
        document['ongoing_spells'] = [
            dict(common,instance_id='start:face',spell=FACE.value,recipient_ids=['pc']),
            dict(common,instance_id='start:gold',spell=GOLD.value,recipient_ids=[]),
        ]
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        self.assertEqual(command.request._initial_spell_fixed_prefix(),2)
        for index, change in ((0,{'accessible_actor_ids':['pc']}),(0,{'remaining_turns':1}),
                (0,{'recipient_ids':[ENEMY]}),(1,{'recipient_ids':['pc']})):
            with self.subTest(change=change):
                bad = deepcopy(document)
                bad['ongoing_spells'][index].update(change)
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        state = initial_pc_melee_state(replay.scenario)
        self.assertEqual(replay.scenario.enemy(actor).definition.generated_components.wizard.lores,('illusion',))
        self.assertEqual(live_social_illusions(state,FACE)[0][1].target_id,'pc')
        self.assertEqual(fools_gold_appearance(state,'coins','pc'),'gold')
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in replay.scenario.ongoing_spells),
            command.request.ongoing_spells)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
