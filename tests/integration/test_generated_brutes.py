"""Complete generated Brute sources and actual profile wounds (GM1.1 VII92)."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_generated_talents_json import talent_request
from tests.integration.test_improvised_spell_tiers import emitted, source_for, spell_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import magic_battle, native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.unit.test_generated_npc_talent_generation import space
from towr.adapters._pc_melee_scenario_json import generated_components_document
from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import (DynamicEncounterInputError,
    encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request)
from towr.adapters.pc_melee_json import PcMeleeInputError, parse_pc_melee_simulation_request
from towr.domain.injury_models import ProfileNpcType
from towr.domain.pc_improvised_spell_models import ImprovisedTier
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeOutcome, PcProfileWoundProof
from towr.domain.resolution_models import TargetInjuryPolicy as Role
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def brute_space(**changes):
    return space(**dict(dict(injury_policy=(Role.BRUTE,),wound_limit=(2,3),allowed_talents=()),**changes))


def brute_request():
    raw=talent_request()
    raw['search_space'].update(injury_policy=['brute'],wound_limit=[2,3],allowed_talents=[])
    return raw


class GeneratedBruteTests(PcPreparedAssertions, TestCase):
    def test_explicit_limits_sample_mutate_and_retain_fresh_injury(self):
        search=brute_space(injury_policy=(Role.MINION,Role.BRUTE,Role.CHAMPION))
        observed=set()
        for seed in range(24):
            npc=search.sample(Random(seed))
            observed.add((npc.injury_policy,npc.wound_limit))
            self.assertTrue(search.contains(npc))
            for side in CombatSide:
                snapshot=npc.participant('actual',side=side)
                self.assertIs(snapshot.definition.injury_policy,npc.injury_policy)
                self.assertIs(snapshot.state.side,side)
                if npc.injury_policy is Role.BRUTE:
                    self.assertEqual(snapshot.definition.wound_limit,npc.wound_limit)
                    self.assertEqual(snapshot.state.injury.wounds,0)
        self.assertEqual(observed,{(Role.MINION,None),(Role.CHAMPION,None),(Role.BRUTE,2),(Role.BRUTE,3)})
        brute=brute_space().sample(Random(1))
        limits=brute_space()
        self.assertEqual(limits.mutate(brute,Random(2)),replace(brute,wound_limit=5-brute.wound_limit))
        with self.assertRaises(ValueError):
            replace(brute,wound_limit=True)
        with self.assertRaises(ValueError):
            replace(brute,injury_policy=Role.CHAMPION)
        self.assertFalse(limits.contains(replace(brute,wound_limit=4)))

    def test_actual_nonterminal_wound_and_next_turn_then_defeat(self):
        source=magic_battle('sword',pc_strength=10,npc_toughness=1,rounds=2)
        original=source.enemies[0]
        npc=replace(original.definition.generated_components,injury_policy=Role.BRUTE,wound_limit=2)
        source=replace(source,enemies=(npc.participant(original.state.actor_id),))
        source=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        result=run_pc_melee_scenario(source,Constant(1))
        wounds=[step for step in result.steps if type(step.proof) is PcProfileWoundProof]
        self.assertEqual([(step.proof.source.npc_type,step.proof.source.current_wounds,step.proof.source.defeated)
            for step in wounds],[(ProfileNpcType.BRUTE,1,False),(ProfileNpcType.BRUTE,2,True)])
        self.assertIsNone(wounds[0].proof.decision)
        self.assertIsNotNone(wounds[1].proof.decision)
        self.assertTrue(any(step.proof.request.actor_id==original.state.actor_id for step in result.steps
            if type(step.proof) is PcAttackProof))
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_sword_of_justice_two_wounds_then_limit_clamp(self):
        source=magic_battle('sword_of_justice',pc_strength=10,npc_toughness=1,rounds=2)
        original=source.enemies[0]
        brute=replace(original.definition.generated_components,injury_policy=Role.BRUTE,wound_limit=3)
        source=replace(source,enemies=(brute.participant(original.state.actor_id),))
        battle=run_pc_melee_scenario(source,Constant(1))
        wounds=[step.proof.execution.resolution.profile_wound for step in battle.steps
            if type(step.proof) is PcAttackProof and step.proof.execution.resolution.profile_wound is not None]
        self.assertEqual([(row.wounds_requested,row.wounds_inflicted) for row in wounds],[(2,2),(2,1)])
        self.assertFalse(wounds[0].state.defeated)
        self.assertTrue(wounds[1].state.defeated)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_advanced_spell_converts_extra_die_to_extra_profile_wound(self):
        from tests.integration.test_c26_npc_magic_native import mage
        spell=spell_for(ImprovisedTier.ADVANCED,extra_wound_die=True)
        source=source_for(spell)
        brute=replace(mage(champion=True),toughness=1,wizard=None,talents=(),injury_policy=Role.BRUTE,wound_limit=3)
        source=replace(source,enemies=(brute.participant('minion1'),source.enemies[1]))
        result=run_pc_melee_scenario(source,Constant(1))
        wound=emitted(result,PcMagicTaskKind.DAMAGE)[0].result
        self.assertEqual((wound.wounds_requested,wound.wounds_inflicted,wound.state.wounds),(2,2,2))
        self.assertFalse(wound.state.defeated)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_actual_hochland_shot_converts_extra_die_without_table_roll(self):
        source=magic_battle('hochland_long_rifle',npc_toughness=1,distance='medium',rounds=3,fate=1)
        original=source.enemies[0]
        brute=replace(original.definition.generated_components,injury_policy=Role.BRUTE,wound_limit=2)
        source=replace(source,enemies=(brute.participant(original.state.actor_id),))
        result=run_pc_melee_scenario(source,Constant(1))
        shot,=(step.proof for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.ranged_shot is not None)
        wound=shot.execution.resolution.profile_wound
        self.assertEqual((wound.wounds_requested,wound.wounds_inflicted),(2,2))
        self.assertIsNone(shot.execution.resolution.pending_character_wound)
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_allied_npc_hochland_uses_same_additional_wound(self):
        from tests.integration.test_dynamic_two_handed_ranged import dynamic_document
        raw=dynamic_document('hochland_long_rifle')
        raw['search_space'].update(ballistic_skill=[5],shooting=[6],toughness=[20])
        command=parse_dynamic_encounter_request(json.dumps(raw))
        ally=replace(command.request.sample_npc(Random(1),index=0),brawn=None)
        raw['npc_allies']=[dict(actor_id='rifle-ally',npc=generated_components_document(ally))]
        pc=raw['party'][0]
        pc['equipment']=dict(weapons=[dict(id='staff',weapon='staff',location='left_hand')],armour=[])
        pc.pop('ranged')
        pc['characteristics'].update(weapon_skill=1,strength=1,toughness=20)
        pc['skills']['melee']=1
        raw['search_space'].update(injury_policy=['brute'],wound_limit=[2],toughness=[3],
            ballistic_skill=[1],shooting=[2],agility=[1])
        raw['max_rounds']=3
        raw['targets']['started_rounds']=dict(numerator=3,denominator=1)
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        npc=replace(request.sample_npc(Random(1),index=0),brawn=None)
        source=request.scenario((npc,),'ally-shot')
        result=run_pc_melee_scenario(source,Constant(1))
        shot,=(step.proof for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.npc_ranged_shot is not None)
        self.assertEqual(shot.request.actor_id,'rifle-ally')
        self.assertEqual(shot.execution.resolution.profile_wound.wounds_inflicted,2)
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_both_json_families_saved_ally_process_and_foreign_limits(self):
        raw=brute_request()
        command=parse_dynamic_encounter_request(json.dumps(raw))
        npc=command.request.space.sample(Random(1))
        document=generated_components_document(npc)
        self.assertEqual(parse_character_file(json.dumps(document),'npc'),document)
        raw['npc_allies']=[dict(actor_id='ally',npc=document)]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        for candidate in report['explored']+report['validations']:
            request=parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request
            self.assertIn(request.scenario.enemies[0].definition.wound_limit,(2,3))
            self.assertEqual(request.scenario.npc_allies[0].definition.generated_components,npc)
            self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
        for values in ([],[1],[True],[2,2]):
            invalid=deepcopy(raw);invalid['search_space']['wound_limit']=values
            with self.subTest(values=values),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(invalid))
        replay=deepcopy(report['explored'][0]['replay'])
        replay['scenario']['enemies'][0]['definition']['wound_limit']=9
        with self.assertRaises(PcMeleeInputError):
            parse_pc_melee_simulation_request(json.dumps(replay))
        invalid=dict(document,injury_policy='minion')
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(invalid),'npc')
