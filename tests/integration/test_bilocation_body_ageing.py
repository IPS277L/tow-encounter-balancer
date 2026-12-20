"""Curse of Years tracks the actual body and the survivor's accumulated age."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_bilocation import declaration, seed
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_pc_bilocation_combat import hostile_spell_scenario, steps
from tests.integration.test_bilocation_pit import initial_pit
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_bilocation_combat import PcBilocationEnd, PcBilocationRevealProof, bilocation_body_targets, parked_bilocation_bodies
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.pc_curse_of_years_models import (
    CURSE, PcAgeFact, PcAgeing, PcInitialAgeing, PcInitialAgeingFact, ageing_conditions, ageing_history,
)
from towr.domain.pc_magic_models import PcMagicEffectProof, spell_plan
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def age_facts(source, *rows, threshold=29, caster='pc1'):
    facts = tuple(PcInitialAgeingFact(f'age:{index}',caster,'pc1',dice,'gm:past-age',body)
        for index,(body,dice) in enumerate(rows))
    return replace(source,battlefield=replace(source.battlefield,
        age_facts=(PcAgeFact('pc1',20,threshold,'gm:age'),),initial_ageing=facts))


class BilocationBodyAgeingTests(PcPreparedAssertions, TestCase):
    def test_age_accumulates_per_body_survivor_keeps_only_its_history(self):
        for lost in (BilocationBody.FIRST,BilocationBody.SECOND):
            with self.subTest(lost=lost):
                source = initial_pit((lost,1))
                caster, = source.party
                caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','battle_magic','necromancy')))
                source = age_facts(replace(source,party=(caster,)),
                    (BilocationBody.SECOND,(2,)),(BilocationBody.FIRST,(10,)),(BilocationBody.SECOND,(3,)))
                source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                battle = run_pc_melee_scenario(source,Constant(1))
                first, second, third = steps(battle,PcInitialAgeing)
                targets = bilocation_body_targets(third.state,'pc1')
                other = next(target for placement,target in targets.items() if placement != 'pc1')
                self.assertEqual([x.age_after for x in ageing_history(third.state,'pc1')],[30])
                self.assertEqual([x.age_after for x in ageing_history(third.state,'pc1',body=other)],[22,25])
                self.assertTrue(third.state.party[0].injury.conditions.has(Condition.DRAINED))
                self.assertTrue(parked_bilocation_bodies(third.state)[0][2].has(Condition.DRAINED))
                reveal, = steps(battle,PcBilocationRevealProof)
                expected = [22,25] if lost is BilocationBody.FIRST else [30]
                self.assertEqual([x.age_after for x in ageing_history(reveal.state,'pc1')],expected)
                self.assertEqual(ageing_history(reveal.state,'pc1')[-1].permanent,lost is BilocationBody.SECOND)
                self.assertEqual(ageing_conditions(reveal.state,'pc1'),frozenset((Condition.DRAINED,)))
                self.assertFalse(reveal.state.party[0].injury.wounds)
                proof = pc_melee_proof_event(third.proof)
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(third.source,replace(proof,task=replace(proof.task,bilocation_target=targets['pc1'])))
                if lost is BilocationBody.FIRST:
                    self.assert_same(source,factory=lambda _:Constant(1))

    def test_runtime_curse_uses_selected_actual_body_prior_age(self):
        source = with_spells(unmemorised(hostile_spell_scenario(CURSE,'necromancy',second_zone=1)),seed())
        source = age_facts(source,(BilocationBody.FIRST,(2,)),(BilocationBody.SECOND,(5,)),caster='minion1')
        battle = run_pc_melee_scenario(source,Constant(1))
        first, second = steps(battle,PcInitialAgeing)
        copy = pc_melee_proof_event(second.proof).task.bilocation_target
        targets = bilocation_body_targets(second.state,'pc1')
        placement = next(key for key,target in targets.items() if target == copy)
        self.assertEqual(spell_plan(second.state,'minion1',3,only_spell=CURSE,target_priority=(placement,)).targets,(placement,))
        effect, = (step for step in steps(battle,PcMagicEffectProof) if type(step.proof.result) is PcAgeing)
        self.assertEqual(effect.proof.result.age_before,25 if effect.proof.task.bilocation_target == copy else 22)
        self.assertGreater(effect.proof.result.age_after,effect.proof.result.age_before)


    def test_dispel_keeps_declared_body_and_combined_initial_effects(self):
        from towr.domain.pc_initial_material_models import PcInitialBurningActor
        from towr.domain.turn_models import CombatSide
        from towr.domain.pc_pit_of_despair_models import PcInitialPitFact, pit_burial
        from towr.domain.faith_scene_models import FaithSceneContext

        source = unmemorised(scenario_for(command_for(CURSE,count=1,allies=1,initial_range='close',
            bilocations=[declaration(zone=1,body='second')])))
        caster,ally = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1),
            wizard=replace(caster.wizard,lores=('illusion','necromancy','battle_magic')))
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        source = replace(source,party=(caster,ally),enemies=(enemy.participant('generated-npc:1'),),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION,
                faith_context=FaithSceneContext('gm:scene',(),())))
        source = with_spells(source,seed('pc',access=('generated-npc:1',)))
        field = replace(source.battlefield,
            age_facts=(PcAgeFact('pc',20,29,'gm:age'),),
            initial_ageing=(PcInitialAgeingFact('age:first','pc','pc',(10,),'gm:age',BilocationBody.FIRST),
                PcInitialAgeingFact('age:second','pc','pc',(3,),'gm:age',BilocationBody.SECOND)),
            initial_burning_actors=(PcInitialBurningActor('pc',3,'gm:fire',BilocationBody.SECOND),),
            initial_pit_burials=(PcInitialPitFact('pit:first','pc','pc','gm:pit',body=BilocationBody.FIRST),))
        source = replace(source,battlefield=field)
        battle = run_pc_melee_scenario(source,Constant(1))
        ending, = steps(battle,PcBilocationEnd)
        self.assertEqual([x.age_after for x in ageing_history(ending.state,'pc')],[23])
        self.assertIsNone(pit_burial(ending.state,'pc'))
        self.assertTrue(ending.state.party[0].injury.conditions.has(Condition.DRAINED))
        self.assertEqual(ending.state.party[0].injury.conditions.magical_fire_hazard_rating,3)
        self.assertEqual(ending.state.battlefield.spatial.placement_for('pc').zone_id,'arena:zone:1')
