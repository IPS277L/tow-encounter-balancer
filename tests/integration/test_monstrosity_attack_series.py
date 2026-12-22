"""One paid Monstrosity action, independently resolved attacks (GM1.1 VII92)."""
from dataclasses import replace
from random import Random
import json
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_monster_regeneration_native import regenerative
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.monstrosity_models import MonstrosityNaturalAttack as NaturalAttack
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_monstrosity_attack_models import MonstrosityStrikeGrant
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import complete_pc_melee_step


def series_battle(*attacks, players=1, **changes):
    source = regenerative(magic_battle('sword',rounds=1,npc_toughness=20,players=players,**changes))
    old = source.enemies[0]
    npc = old.definition.generated_components
    npc = replace(npc,brawn=4,monstrosity=replace(npc.monstrosity,natural_attacks=attacks))
    return replace(source,enemies=(npc.participant(old.state.actor_id),))


def strikes(result):
    return tuple(step for step in result.steps
        if type(proof := pc_melee_proof_event(step.proof)) is PcImmediateStrikeProof
        and type(proof.request.decision) is MonstrosityStrikeGrant)


class MonstrosityAttackSeriesTests(PcPreparedAssertions, TestCase):
    def test_paid_weapon_and_ordered_natural_attacks_prefer_fresh_targets(self):
        source = series_battle(NaturalAttack('bite',Skill.MELEE,1),NaturalAttack('stomp',Skill.BRAWN,0),players=2)
        result = run_native(self,source,Constant(1))
        first,second = strikes(result)
        actor = source.enemies[0].state.actor_id
        primary, = (row for row in result.state.history if type(row) is PcAttackProof and row.request.actor_id==actor)
        self.assertEqual((primary.request.target_id,first.proof.request.target_id,second.proof.request.target_id),('pc','ally:1','pc'))
        self.assertEqual(tuple(step.proof.weapon_intent.natural_attack.id for step in (first,second)),('bite','stomp'))
        for step in (first,second):
            self.assertEqual(step.source.round_state,step.state.round_state)
            self.assertEqual(step.proof.request.grant.source_execution,primary.execution.slot.execution)
        self.assertEqual(result.executed_actions,3)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,first.proof)
        following = result.steps[result.steps.index(second)+1]
        with self.assertRaises(ValueError):
            complete_pc_melee_step(second.source,following.proof)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_prone_requirement_and_stomp_targets_only_untargeted_enemies(self):
        source = series_battle(NaturalAttack('claws',Skill.MELEE,1,prone_on_hit=True),
            NaturalAttack('maw',Skill.MELEE,1,prone_only=True),
            NaturalAttack('stomp',Skill.BRAWN,-1,untargeted_enemies=True),players=4)
        old = source.enemies[0]
        npc = replace(old.definition.generated_components,weapon_skill=8,melee=6)
        source = replace(source,enemies=(npc.participant(old.state.actor_id),))
        result = run_native(self,source,Constant(1))
        actual = tuple((step.proof.weapon_intent.natural_attack.id,step.proof.request.target_id) for step in strikes(result))
        self.assertEqual(actual,(('claws','ally:1'),('maw','ally:1'),('stomp','ally:2'),('stomp','ally:3')))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_natural_primary_without_a_weapon_does_not_repeat_attack(self):
        source = series_battle(NaturalAttack('claws',Skill.MELEE,1),NaturalAttack('tail',Skill.MELEE,0,drained_on_hit=True))
        old = source.enemies[0]
        npc = replace(old.definition.generated_components,weapons=(),brawn=4)
        source = replace(source,enemies=(npc.participant(old.state.actor_id),))
        result = run_native(self,source,Constant(1))
        primary, = (row for row in result.state.history if type(row) is PcAttackProof and row.request.actor_id==old.state.actor_id)
        self.assertEqual(primary.weapon_intent.natural_attack.id,'claws')
        second, = strikes(result)
        self.assertEqual(second.proof.weapon_intent.natural_attack.id,'tail')
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_generated_sources_saved_and_search_replay(self):
        from tests.integration.test_generated_brutes import brute_request
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        raw = brute_request()
        raw['search_space'].update(injury_policy=['monstrosity'],allowed_monstrosity_sources=[dict(
            size=2,reaction='monstrous_regeneration',gm_confirmation_id='gm:monster',natural_attacks=[
                dict(id='claws',skill='melee',damage_modifier=1),dict(id='stomp',skill='brawn',damage_modifier=0)])])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        npc = command.request.sample_npc(Random(1))
        self.assertEqual(len(npc.monstrosity.natural_attacks),2)
        self.assertTrue(command.request.space.contains(command.request.space.mutate(npc,Random(2))))
        document = generated_components_document(npc)
        self.assertEqual(parse_character_file(json.dumps(document),'npc'),document)
        raw['npc_allies'] = [dict(actor_id='ally',npc=document)]
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.monstrosity,npc.monstrosity)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

    def test_charge_melee_bonus_applies_to_every_melee_strike(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.turn_models import CombatSide
        source = series_battle(NaturalAttack('claws',Skill.MELEE,1),NaturalAttack('stomp',Skill.BRAWN,0),pc_toughness=20)
        source = replace(source,battlefield=PcBattlefieldSpec(RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG,
            ambushing_side=CombatSide.OPPOSITION),facts=replace(source.facts,all_opponents_close=False,no_ambush=False))
        result = run_native(self,source,Constant(10))
        actor = source.enemies[0].state.actor_id
        primary, = (row for row in result.state.history if type(row) is PcAttackProof and row.request.actor_id==actor)
        self.assertIsNotNone(primary.request.charge_movement)
        first,second = strikes(result)
        for proof,count in ((primary,1),(first.proof,1),(second.proof,0)):
            self.assertEqual(sum(mod.amount for mod in proof.request.kernel_request.attack.attacker_test.dice_modifiers
                if mod.rule_id=='RULE-COMBAT-009:charge-melee-bonus'),count)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_missed_melee_series_and_glamourweave_preserve_actual_strikes(self):
        from towr.domain.talisman_models import TalismanSource,TalismanKind
        from towr.domain.pc_glamourweave_models import PcGlamourweaveProof,GlamourAttackKind
        from towr.domain.attack_models import AttackOutcome,MissConsequence
        source=series_battle(NaturalAttack('claws',Skill.MELEE,1),NaturalAttack('bite',Skill.MELEE,0),players=2)
        pc,ally = source.party
        source=replace(source,party=(pc,replace(ally,talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))))
        result=run_native(self,source,Constant(10))
        first,second=strikes(result)
        self.assertEqual(first.proof.request.target_id,ally.actor_id)
        glare, = (row for row in result.state.history if type(row) is PcGlamourweaveProof)
        self.assertIs(glare.kind,GlamourAttackKind.MONSTROSITY)
        self.assertEqual(glare.intent,first.proof.weapon_intent)
        for step in (first,second):
            self.assertIs(step.proof.resolution.attack.outcome,AttackOutcome.MISS)
            self.assertIs(step.proof.resolution.attack.miss_consequence,MissConsequence.NONE)
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_actual_arrival_uses_complete_natural_series(self):
        from tests.integration.test_daemon_rift_native import daemon_scene,creature,DAEMON_ROLL,BattleDice,DAEMON,effects
        from towr.domain.monstrosity_models import MonstrositySource,MonstrosityReactionKind
        from towr.domain.resolution_models import TargetInjuryPolicy
        monster = MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:daemon',(
            NaturalAttack('claws',Skill.MELEE,0),NaturalAttack('stomp',Skill.BRAWN,0)))
        source = daemon_scene(npc=creature(injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=5,monstrosity=monster,brawn=4))
        result = run_native(self,source,BattleDice(DAEMON_ROLL))
        arrival, = effects(result,DAEMON)
        actual = tuple(step.proof if type(step.proof) is PcImmediateStrikeProof else step.proof.proof for step in strikes(result))
        self.assertEqual(tuple(row.request.actor_id for row in actual),(arrival.proof.result.actor_id,)*2)
        self.assert_same(source,factory=lambda _:BattleDice(DAEMON_ROLL))
