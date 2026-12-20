"""Magical fire belongs to the actual physical body of a bilocated caster."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_bilocation import seed
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_pc_bilocation_combat import scenario, steps
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_bilocation_combat import (
    PcBilocationChannelStart, PcBilocationRevealProof, bilocation_body_targets, parked_bilocation_bodies,
)
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.pc_initial_material_models import PcInitialBurningActor, PcInitialCombustion
from towr.domain.pc_magic_models import PcMagicEffectProof, spell_plan
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def fire(body, potency):
    return PcInitialBurningActor('pc1',potency,'gm:past-fire',body)


class BilocationBodyFireTests(PcPreparedAssertions, TestCase):
    def test_confirmed_fire_ratings_follow_bodies_through_focus_and_hazard(self):
        source = with_spells(unmemorised(scenario(RangedWeaponRange.CLOSE,damage=1)),seed())
        wizard = mage()
        enemy = replace(wizard,endurance=2,wizard=replace(wizard.wizard,memorised_spells=())).participant('minion1')
        source = replace(source,enemies=(enemy,))
        field = replace(source.battlefield,initial_burning_actors=(
            fire(BilocationBody.FIRST,2), fire(BilocationBody.SECOND,4)))
        source = replace(source,battlefield=field)
        self.assertEqual(parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario,source)
        battle = run_pc_melee_scenario(source,Constant(10))
        first, second = steps(battle,PcInitialCombustion)
        targets = bilocation_body_targets(second.state,'pc1')
        self.assertEqual(pc_melee_proof_event(first.proof).task.bilocation_target,targets['pc1'])
        self.assertEqual(second.state.party[0].injury.conditions.magical_fire_hazard_rating,2)
        _, parked, conditions = parked_bilocation_bodies(second.state)[0]
        self.assertEqual(conditions.magical_fire_hazard_rating,4)
        self.assertEqual(pc_melee_proof_event(second.proof).task.bilocation_target,targets[parked])
        opening, = steps(battle,PcBilocationChannelStart)
        self.assertEqual(opening.state.party[0].injury.conditions.magical_fire_hazard_rating,4)
        hazards = steps(battle,PcWeaponHazardProof)
        self.assertEqual(hazards[0].proof.request.exposure.rating,2)
        reveal, = steps(battle,PcBilocationRevealProof)
        self.assertEqual(reveal.state.party[0].injury.conditions.magical_fire_hazard_rating,4)
        self.assertFalse(reveal.state.party[0].injury.wounds)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,replace(pc_melee_proof_event(second.proof),
                task=replace(pc_melee_proof_event(second.proof).task,bilocation_target=targets['pc1'])))
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_initial_fire_survives_channel_opening_without_geometry_swap(self):
        from towr.domain.pc_bilocation_models import PcBilocationTurn
        from towr.domain.pc_bilocation_combat import PcBilocationChannelEnd
        source = unmemorised(scenario(RangedWeaponRange.MEDIUM,damage=1))
        wizard = mage()
        enemy = replace(wizard,endurance=2,wizard=replace(wizard.wizard,memorised_spells=())).participant('minion1')
        fact, = source.battlefield.bilocations
        fact = replace(fact,turns=(PcBilocationTurn(1,BilocationBody.SECOND),))
        source = with_spells(replace(source,enemies=(enemy,),
            battlefield=replace(source.battlefield,bilocations=(fact,))),seed())
        source = replace(source,battlefield=replace(source.battlefield,
            initial_burning_actors=(fire(BilocationBody.SECOND,4),)))
        battle = run_pc_melee_scenario(source,Constant(10))
        opening, = steps(battle,PcBilocationChannelStart)
        closing, = steps(battle,PcBilocationChannelEnd)
        self.assertEqual(opening.proof.focus.before,opening.proof.focus.after)
        self.assertEqual(parked_bilocation_bodies(opening.state)[0][2].magical_fire_hazard_rating,4)
        self.assertEqual(closing.state.party[0].injury.conditions.magical_fire_hazard_rating,4)

    def test_runtime_combustion_can_select_other_body_when_first_already_burning(self):
        spell = PcSpellId.SPONTANEOUS_COMBUSTION
        source = unmemorised(scenario(RangedWeaponRange.MEDIUM,damage=1))
        wizard = mage()
        wizard = replace(wizard,reason=6,willpower=10,endurance=4,
            wizard=replace(wizard.wizard,memorised_spells=(spell,)))
        source = with_spells(replace(source,enemies=(wizard.participant('minion1'),)),seed())
        source = replace(source,battlefield=replace(source.battlefield,
            initial_burning_actors=(fire(BilocationBody.FIRST,10),)))
        battle = run_pc_melee_scenario(source,Constant(1))
        opening, = steps(battle,PcInitialCombustion)
        from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        plan = spell_plan(opening.state,'minion1',3,only_spell=spell)
        body, = plan.targets
        self.assertNotEqual(bilocation_targets_by_placement(opening.state)[body].body_id,'pc1')
        effect, = (step for step in steps(battle,PcMagicEffectProof)
            if step.proof.task.kind is PcMagicTaskKind.SPELL_CONDITION and step.proof.task.spell_condition is Condition.ABLAZE)
        self.assertNotEqual(effect.proof.task.bilocation_target.body_id,'pc1')

    def test_dynamic_generated_body_sources_roundtrip_and_replay(self):
        from copy import deepcopy
        from tests.integration.test_dynamic_initial_spells import generated_ward_document
        from tests.integration.test_initial_bilocation import declaration
        from towr.adapters.dynamic_encounter_json import (
            DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
            parse_dynamic_encounter_request,
        )
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = generated_ward_document()
        actor = 'generated-npc:2'
        raw['search_space']['allowed_magic_sources'][1]['magic'].update(lores=['illusion','necromancy'],memorised_spells=[])
        raw['max_rounds'] = 1
        raw['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        raw['scene'].update(range='close',bilocations=[declaration(actor,zone=1)],
            initial_burning_actors=[dict(actor_id=actor,body='second',potency=3,gm_confirmation_id='gm:past-fire')],
            age_facts=[dict(actor_id=actor,age=20,permanent_drained_age=40,gm_confirmation_id='gm:age')],
            initial_ageing=[dict(id='age:prior',caster_id=actor,actor_id=actor,body='second',dice=[4],
                gm_confirmation_id='gm:past-curse')])
        raw['search_space']['allowed_talents'] = ['magic_resistance']
        raw['ongoing_spells'] = [dict(instance_id='start:generated',spell='bilocation',caster_id=actor,
            potency=1,recipient_ids=[actor],gm_confirmation_id='gm:prior',accessible_actor_ids=[])]
        raw['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        raw['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(raw))
        from random import Random
        from towr.domain.talent_catalog import TalentId
        rng = Random(23)
        request = command.request
        npc = request.sample_npc(rng,index=1)
        self.assertNotIn(TalentId.MAGIC_RESISTANCE,{row.id for row in npc.talents})
        for _ in range(2):
            npc = request.space.mutate(npc,rng,required_lores=request._required_magic_lores(1),
                forbidden_talents=request._forbidden_initial_spell_talents(1))
            self.assertNotIn(TalentId.MAGIC_RESISTANCE,{row.id for row in npc.talents})
        for change in ('missing body','no active spell','wrong body'):
            bad = deepcopy(raw)
            if change == 'missing body':
                del bad['scene']['initial_burning_actors'][0]['body']
            elif change == 'no active spell':
                bad['ongoing_spells'] = []
            else:
                bad['scene']['initial_burning_actors'][0]['body'] = 'third'
            with self.subTest(change=change),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        opening, = steps(battle,PcInitialCombustion)
        proof = pc_melee_proof_event(opening.proof)
        self.assertEqual(proof.fact.body,BilocationBody.SECOND)
        self.assertNotEqual(proof.task.bilocation_target.body_id,actor)
        conditions = parked_bilocation_bodies(opening.state)[0][2]
        self.assertEqual(conditions.magical_fire_hazard_rating,3)
        self.assertTrue(conditions.has(Condition.DRAINED))
        from towr.domain.pc_curse_of_years_models import ageing_history
        self.assertEqual(ageing_history(opening.state,actor,body=proof.task.bilocation_target)[-1].age_after,24)
        self.assertEqual(set(replay.scenario.enemy(actor).definition.generated_components.wizard.lores),
            {'illusion','necromancy'})
        self.assertEqual(run_pc_melee_simulation(replay),
            run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
