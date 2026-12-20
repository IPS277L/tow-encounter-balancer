"""Initial delusions preserve the prior wound and use ordinary checks."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import prior_spell, with_spells
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import checks
from tests.integration.test_voice_and_apparition_spells import APPARITION_FACT, ENEMY
from tests.integration.test_necromancy_formal_spells import undead
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_apparition_models import (
    APPARITION, APPARITION_RULE_ID, PcInitialApparitionAppearance,
    PcApparitionDiscovery, PcApparitionReassurance, REASSURE, active_apparitions,
)
from towr.domain.pc_broken_battlefield_models import PcBrokenMoveProof
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import QualityModifier, TestQuality
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def source_for(fact=APPARITION_FACT, *, allies=0, count=1, **scene):
    return unmemorised(scenario_for(command_for(APPARITION,count=count,allies=allies,
        initial_range='close',apparitions=[fact],**scene)))


def starting(source, target=ENEMY, *, potency=3, access=(), caster='pc'):
    return with_spells(source,prior_spell(APPARITION,(target,),potency=potency,access=access,caster=caster))


class InitialApparitionTests(PcPreparedAssertions, TestCase):
    def test_past_fatal_wound_and_first_turn_glorious_check(self):
        source = source_for(dict(APPARITION_FACT,target_id='pc',imagined_wound_dice=[10,10,10]))
        source = starting(source,'pc',potency=10)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(restored,Constant(10))
        appearance, = checks(battle,PcInitialApparitionAppearance)
        proof = pc_melee_proof_event(appearance.proof)
        self.assertTrue(proof.appearance.imagined_wound.entry.lethal)
        self.assertEqual(proof.appearance.imagined_wound.values,(10,10,10))
        self.assertEqual(appearance.state.party,appearance.source.party)
        recovery, = checks(battle,PcApparitionDiscovery)
        check = pc_melee_proof_event(recovery.proof)
        self.assertEqual(check.round_number,1)
        self.assertIn(QualityModifier(APPARITION_RULE_ID,TestQuality.GLORIOUS), check.test.quality_modifiers)
        self.assertFalse(check.ended)
        self.assertTrue(active_apparitions(battle.state,'pc'))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.source,replace(proof,instance_id='foreign'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.state,proof)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_npc_reacts_and_resists_without_fate(self):
        for reaction in ('fall','flee'):
            with self.subTest(reaction=reaction):
                source = source_for(dict(APPARITION_FACT,reaction=reaction))
                npc = replace(source.enemies[0].definition.generated_components,reason=4,willpower=5,talents=(),talent_facts=None)
                source = starting(replace(source,enemies=(npc.participant(ENEMY),)))
                battle = run_pc_melee_scenario(source,Constant(1))
                appearance, = checks(battle,PcInitialApparitionAppearance)
                self.assertIsNone(pc_melee_proof_event(appearance.proof).appearance.imagined_wound)
                injury = appearance.state.enemy(ENEMY).state.injury
                self.assertEqual(injury.wounds,appearance.source.enemy(ENEMY).state.injury.wounds)
                self.assertEqual(injury.conditions.has(Condition.PRONE),reaction == 'fall')
                self.assertFalse(injury.conditions.has(Condition.BROKEN))
                self.assertEqual(len(checks(battle,PcBrokenMoveProof)),int(reaction == 'flee'))
                check, = checks(battle,PcApparitionDiscovery)
                self.assertTrue(pc_melee_proof_event(check.proof).ended)
                self.assertIsNone(pc_melee_proof_event(check.proof).glorious)
                self.assertFalse(active_apparitions(check.state,ENEMY))

    def test_resistance_and_skeleton_immunity(self):
        source = source_for(dict(APPARITION_FACT,reaction='fall'))
        npc = replace(source.enemies[0].definition.generated_components,reason=4,willpower=5,
            talents=(paid_talent(TalentId.MAGIC_RESISTANCE),),talent_facts=None)
        source = replace(source,enemies=(npc.participant(ENEMY),))
        for potency in (1,2):
            battle = run_pc_melee_scenario(starting(source,potency=potency),Constant(1))
            self.assertEqual(len(checks(battle,PcInitialApparitionAppearance)),potency-1)
            if potency == 2:
                discovery, = checks(battle,PcApparitionDiscovery)
                self.assertEqual(pc_melee_proof_event(discovery.proof).potency,1)
        immune = source_for(undead_creatures=[undead(ENEMY,form='skeleton')])
        with self.assertRaises(ValueError):
            starting(immune)

    def test_ally_reassures_after_failed_discovery(self):
        source = source_for(dict(APPARITION_FACT,target_id='pc',imagined_wound_dice=[8,6,6]),allies=1)
        from towr.domain.pc_apparition_models import PcApparitionHelp
        scene = replace(source.battlefield,apparition_help=(PcApparitionHelp('ally:1','pc',1,'gm:help'),))
        caster,helper = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),talent_facts=None)
        helper = replace(helper,pc=replace(helper.pc,fellowship=4,leadership=5),talent_facts=None)
        source = starting(replace(source,party=(caster,helper),battlefield=scene),'pc',potency=3)
        battle = run_pc_melee_scenario(source,Constant(1))
        reassurance, = checks(battle,PcApparitionReassurance)
        check = pc_melee_proof_event(reassurance.proof)
        self.assertTrue(check.ended)
        self.assertEqual(check.execution.slot.declaration,REASSURE)
        self.assertFalse(active_apparitions(reassurance.state,'pc'))

    def test_dispel_removes_delusion_and_preserves_prone(self):
        victim_id = 'generated-npc:2'
        source = source_for(dict(APPARITION_FACT,reaction='fall',target_id=victim_id),count=2)
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        witness = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        observer = ENEMY
        victim = replace(witness,talents=()).participant(victim_id)
        source = replace(source,party=(caster,),enemies=(witness.participant(observer),victim),
            npc_ranged_policies=(),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        # A separate ally can perform Dispelling while the victim is still prone.
        battle = run_pc_melee_scenario(starting(source,victim_id,access=(observer,)),Constant(1))
        dispel, = checks(battle,PcOngoingDispelCommitProof)
        self.assertTrue(pc_melee_proof_event(dispel.proof).result.ended)
        self.assertFalse(active_apparitions(dispel.state,victim_id))
        self.assertTrue(dispel.state.enemy(victim_id).state.injury.conditions.has(Condition.PRONE))

    def test_opening_and_discovery_are_admitted_by_faith_journal(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof

        source = source_for(dict(APPARITION_FACT,reaction='fall'))
        ailment = FaithAilment('sickness','gm:sickness',FaithAilmentKind.DISEASE)
        context = FaithSceneContext('gm:scene',(),(),ailments=(FaithAilmentState(ENEMY,(ailment,)),))
        source = starting(replace(source,battlefield=replace(source.battlefield,faith_context=context)))
        battle = run_pc_melee_scenario(source,Constant(1))
        for kind in (PcInitialApparitionAppearance,PcApparitionDiscovery):
            step, = checks(battle,kind)
            self.assertIs(type(step.proof),PcFaithCombatProof)
            self.assertIn(pc_melee_proof_event(step.proof),step.state.history)

    def test_generated_illusionist_and_past_pc_wound_replay(self):
        document = generated_ward_document()
        actor = 'generated-npc:2'
        document['search_space']['allowed_magic_sources'][1]['magic'].update(lores=['illusion'],memorised_spells=[])
        document['scene'].update(range='close',apparitions=[dict(APPARITION_FACT,caster_id=actor,target_id='pc',
            imagined_wound_dice=[10,10,10])])
        document['ongoing_spells'] = [dict(instance_id='start:vision',spell=APPARITION.value,caster_id=actor,
            potency=3,recipient_ids=['pc'],gm_confirmation_id='gm:prior',accessible_actor_ids=[])]
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        for changes in ({'recipient_ids':[actor]},{'remaining_turns':1}):
            bad = deepcopy(document)
            bad['ongoing_spells'][0].update(changes)
            with self.subTest(changes=changes),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        for dice in (None,[10,10,11],[True,10,10]):
            bad = deepcopy(document)
            if dice is None:
                del bad['scene']['apparitions'][0]['imagined_wound_dice']
            else:
                bad['scene']['apparitions'][0]['imagined_wound_dice'] = dice
            with self.subTest(dice=dice),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        appearance, = checks(battle,PcInitialApparitionAppearance)
        self.assertEqual(pc_melee_proof_event(appearance.proof).appearance.imagined_wound.values,(10,10,10))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
