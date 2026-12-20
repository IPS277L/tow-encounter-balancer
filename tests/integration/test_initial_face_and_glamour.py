"""Confirmed pre-battle fear and social appearance in the shared battle."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_pc_frightening_native import source as melee_source
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import ENEMY, GLAMOUR_DECLARATION, checks, speech_source
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_distraction_models import PcDistractProof
from towr.domain.pc_give_ground_models import PcAfterGiveGroundProof, PcGiveGroundProof
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_magic_source_models import PcWizardProfile, pc_spell_definition
from towr.domain.pc_melee_result_models import PcMeleeOutcome, initial_pc_melee_state, pc_melee_proof_event
from towr.domain.pc_necromancy_battlefield_models import FACE, FACE_OF_DEATH_RULE_ID, face_potency
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof, PcOngoingDispelCommitProof
from towr.domain.pc_social_illusion_models import GLAMOUR, live_social_illusions
from towr.domain.talent_catalog import TalentId, TalentStatusTier
from towr.domain.test_models import DiceModifier
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def face_source():
    source = melee_source()
    caster, fighter = source.party
    caster = replace(caster,wizard=PcWizardProfile('human',1,('necromancy',),(),True),
        talents=(paid_talent(TalentId.WIZARD),),pc=replace(caster.pc,reason=6,willpower=8,weapon_skill=2))
    fighter = replace(fighter,talents=(),pc=replace(fighter.pc,weapon_skill=1,melee=2))
    return replace(source,party=(caster,fighter),max_rounds=2,facts=replace(source.facts,daylight_confirmed=True))


def glamour_source():
    source = speech_source(GLAMOUR,modifier=-7)
    caster, = source.party
    return replace(source,party=(replace(caster,wizard=replace(caster.wizard,memorised_spells=())),))


class InitialFaceAndGlamourTests(PcPreparedAssertions, TestCase):
    def test_face_of_death_uses_best_live_potency_after_a_real_retreat(self):
        source = with_spells(face_source(),
            prior_spell(FACE,('pc1',),caster='pc1',potency=2,identifier='fear:weak'),
            prior_spell(FACE,('pc1',),caster='pc1',potency=4,identifier='fear:strong'))
        battle = run_pc_melee_scenario(source,Constant(1))
        step, = checks(battle,PcAfterGiveGroundProof)
        proof = pc_melee_proof_event(step.proof)
        self.assertIs(type(step.source.history[-1]),PcGiveGroundProof)
        self.assertEqual(proof.request.rule_id,FACE_OF_DEATH_RULE_ID)
        self.assertFalse(proof.previous.conditions.has(Condition.BROKEN))
        self.assertEqual(proof.result.state.conditions.broken_recovery_threshold,4)
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assertEqual(face_potency(battle.state,'pc1'),4)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_glamour_modifies_a_confirmed_social_check_with_real_wardrobe(self):
        source = with_spells(glamour_source(),prior_spell(GLAMOUR,('pc',),potency=2))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        step, = checks(battle,PcDistractProof)
        proof = pc_melee_proof_event(step.proof)
        self.assertIs(proof.social_standing.effective_status,TalentStatusTier.SILVER)
        self.assertIs(proof.social_standing.glamour_status,TalentStatusTier.SILVER)
        self.assertIs(restored.party[0].talent_facts.status,TalentStatusTier.BRASS)
        test = proof.execution.source_request.test.initiator
        self.assertIn(DiceModifier(pc_spell_definition(GLAMOUR).rule_id,-2),test.dice_modifiers)
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assertTrue(live_social_illusions(battle.state,GLAMOUR))

    def test_actual_victory_expires_both_spells_with_a_canonical_receipt(self):
        source = glamour_source()
        caster, = source.party
        enemy, = source.enemies
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','necromancy')),
            pc=replace(caster.pc,strength=10,weapon_skill=8,melee=8))
        weakened = replace(enemy.definition.generated_components,toughness=1,defence=2,agility=1,talents=(),talent_facts=None)
        source = replace(source,party=(caster,),enemies=(weakened.participant(ENEMY),))
        source = with_spells(source,prior_spell(FACE,('pc',),identifier='start:fear'),
            prior_spell(GLAMOUR,('pc',),identifier='start:glamour'))
        battle = run_pc_melee_scenario(source,Constant(1))
        self.assertIs(battle.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        end, = checks(battle,PcOngoingBattleEndProof)
        proof = pc_melee_proof_event(end.proof)
        self.assertEqual(proof.instance_ids,('start:fear','start:glamour'))
        self.assertTrue(face_potency(end.source,'pc'))
        self.assertTrue(live_social_illusions(end.source,GLAMOUR))
        self.assertFalse(face_potency(battle.state,'pc'))
        self.assertFalse(live_social_illusions(battle.state,GLAMOUR))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(end.source,replace(proof,instance_ids=('start:fear',)))

    def test_enemy_dispeller_removes_only_the_selected_initial_instance(self):
        source = glamour_source()
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','necromancy')),
            pc=replace(caster.pc,reason=1,willpower=1),talent_facts=replace(caster.talent_facts,reason=1))
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        source = replace(source,party=(caster,),enemies=(enemy.participant(ENEMY),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        for spell in (FACE,GLAMOUR):
            with self.subTest(spell=spell):
                prepared = with_spells(source,prior_spell(FACE,('pc',),identifier='start:fear',access=(ENEMY,) if spell is FACE else ()),
                    prior_spell(GLAMOUR,('pc',),identifier='start:glamour',access=(ENEMY,) if spell is GLAMOUR else ()))
                battle = run_pc_melee_scenario(prepared,Constant(1))
                step, = checks(battle,PcOngoingDispelCommitProof)
                self.assertTrue(pc_melee_proof_event(step.proof).result.ended)
                self.assertTrue(face_potency(step.source,'pc'))
                self.assertTrue(live_social_illusions(step.source,GLAMOUR))
                self.assertEqual(bool(face_potency(step.state,'pc')),spell is GLAMOUR)
                self.assertEqual(bool(live_social_illusions(step.state,GLAMOUR)),spell is FACE)

    def test_generated_sources_retain_the_required_lore_and_physical_recipient(self):
        document = generated_ward_document()
        document['search_space']['allowed_magic_sources'][1]['magic'].update(
            lores=['illusion','necromancy'],memorised_spells=[])
        actor = 'generated-npc:2'
        document['scene']['glamours'] = [dict(GLAMOUR_DECLARATION,caster_id=actor,target_id=ENEMY)]
        common = dict(caster_id=actor,potency=3,gm_confirmation_id='gm:prior',accessible_actor_ids=[])
        document['ongoing_spells'] = [
            dict(common,instance_id='start:fear',spell=FACE.value,recipient_ids=[actor]),
            dict(common,instance_id='start:glamour',spell=GLAMOUR.value,recipient_ids=[ENEMY]),
        ]
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        request = command.request
        self.assertEqual(request._initial_spell_fixed_prefix(),2)
        rng = Random(31)
        self.assertIsNotNone(request.sample_npc(rng,index=0).willpower)
        self.assertEqual(set(request.sample_npc(rng,index=1).wizard.lores),{'illusion','necromancy'})
        bad = deepcopy(document)
        bad['ongoing_spells'][0]['recipient_ids'] = [ENEMY]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['ongoing_spells'][1]['recipient_ids'] = [actor]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        state = initial_pc_melee_state(replay.scenario)
        self.assertEqual(face_potency(state,actor),3)
        self.assertEqual(live_social_illusions(state,GLAMOUR)[0][1].target_id,ENEMY)
        self.assertEqual(tuple(PcInitialSpellSeed.from_initial(row) for row in replay.scenario.ongoing_spells),
            request.ongoing_spells)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
