"""Confirmed Brute wound bands through native and dynamic inputs (GM VII92–93)."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_generated_brutes import brute_request
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition, StaggerChoice
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_bestigor_models import pc_bestigor_glorious_source
from towr.domain.pc_melee_result_models import PcProfileWoundProof, PcAttackProof
from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
from towr.domain.resolution_models import TargetInjuryPolicy


def with_bands(source, bands, limit=3):
    old = source.enemies[0]
    npc = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.BRUTE,
        wound_limit=limit, brute_wounds=bands)
    return replace(source,enemies=(npc.participant(old.state.actor_id),))


class BruteWoundBandTests(PcPreparedAssertions, TestCase):
    def test_multi_wound_crosses_conditions_speed_and_keeps_real_ack(self):
        bands = BruteWoundSource('gm:bands', drained_from_wounds=2,prone_from_wounds=1,
            speed=MovementSpeed.FAST,wounded_speed=MovementSpeed.NORMAL)
        source = with_bands(magic_battle('sword_of_justice',pc_strength=10,npc_toughness=1),bands)
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        ack = next(step for step in result.steps if type(step.proof) is PcProfileWoundProof)
        self.assertEqual(ack.state.enemy(actor).state.injury.wounds,2)
        self.assertTrue(ack.state.enemy(actor).state.injury.conditions.has(Condition.DRAINED))
        self.assertTrue(ack.state.enemy(actor).state.injury.conditions.has(Condition.PRONE))
        self.assertIs(pc_battlefield_actor_speed(ack.source,actor),MovementSpeed.NORMAL)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_glorious_and_distraction_have_actual_attack_ack(self):
        bands = BruteWoundSource('gm:bands',glorious_next_attack=True,distract_attacker=True)
        source = with_bands(magic_battle('sword',pc_strength=10,npc_toughness=1),bands)
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        ack = next(step for step in result.steps if type(step.proof) is PcProfileWoundProof)
        self.assertIsNone(pc_bestigor_glorious_source(ack.source,actor))
        self.assertIsNotNone(pc_bestigor_glorious_source(ack.state,actor))
        self.assertEqual(ack.state.npc_distractions[0].focus_actor_id,'pc')
        attack = next(step for step in result.steps if type(step.proof) is PcAttackProof and step.proof.request.actor_id==actor)
        self.assertIsNotNone(attack.proof.npc_glorious_source)
        self.assertIsNone(pc_bestigor_glorious_source(attack.state,actor))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_magic_crosses_wound_bands_without_an_attack_ack(self):
        from tests.integration.test_improvised_spell_tiers import source_for, spell_for
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_improvised_spell_models import ImprovisedTier
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        spell=spell_for(ImprovisedTier.ADVANCED,extra_wound_die=True)
        source=source_for(spell)
        brute=replace(mage(champion=True),toughness=1,wizard=None,talents=(),injury_policy=TargetInjuryPolicy.BRUTE,
            wound_limit=3,brute_wounds=BruteWoundSource('gm:bands',drained_from_wounds=2,glorious_next_attack=True,distract_attacker=True))
        source=replace(source,enemies=(brute.participant('minion1'),source.enemies[1]))
        result=run_native(self,source,Constant(1))
        hit=next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcMagicEffectProof
            and pc_melee_proof_event(step.proof).task.kind is PcMagicTaskKind.DAMAGE)
        self.assertEqual(hit.state.enemy('minion1').state.injury.wounds,2)
        self.assertTrue(hit.state.enemy('minion1').state.injury.conditions.has(Condition.DRAINED))
        self.assertIsNotNone(pc_bestigor_glorious_source(hit.state,'minion1'))
        self.assertEqual(hit.state.npc_distractions[0].focus_actor_id,'pc1')
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_first_wound_broken_has_actual_recovery_without_healing(self):
        from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        source = with_bands(magic_battle('sword',pc_strength=10,npc_toughness=1),
            BruteWoundSource('gm:official',broken_from_wounds=1),limit=2)
        actor = source.enemy_activation_order[0]
        npc = replace(source.enemies[0].definition.generated_components,reason=3,willpower=5)
        source = replace(source,enemies=(npc.participant(actor),))
        result = run_native(self,source,Constant(1))
        recover = next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcConditionRecoverProof)
        self.assertEqual(recover.source.enemy(actor).state.injury.wounds,1)
        self.assertEqual(recover.state.enemy(actor).state.injury.wounds,1)
        self.assertFalse(recover.state.enemy(actor).state.injury.conditions.has(Condition.BROKEN))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_feel_no_pain_heals_via_paid_recover(self):
        from towr.domain.pc_flagellant_models import PcNpcRecoverProof
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        source=with_bands(magic_battle('sword',pc_strength=10,npc_toughness=1),
            BruteWoundSource('gm:flagellant',feel_no_pain=True),limit=2)
        result=run_native(self,source,Constant(1))
        recover=next(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcNpcRecoverProof)
        self.assertEqual(recover.source.enemy(source.enemy_activation_order[0]).state.injury.wounds,1)
        self.assertEqual(recover.state.enemy(source.enemy_activation_order[0]).state.injury.wounds,0)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_actual_wound_disables_flight_and_named_natural_attack(self):
        from towr.domain.monstrosity_models import MonstrosityNaturalAttack
        from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
        from towr.domain.pc_mount_models import actor_can_fly
        from towr.domain.test_models import Skill
        from towr.domain.pc_battlefield_models import PcAirspaceSpec
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        bands = BruteWoundSource('gm:flyer',fly=True,flight_lost_from_wounds=1,
            natural_attacks=(MonstrosityNaturalAttack('raking_claws',Skill.MELEE,0,disabled_from_wounds=1),))
        source = with_bands(magic_battle('sword',pc_strength=10,npc_toughness=1),bands)
        source = replace(source,battlefield=replace(source.battlefield,airspace=PcAirspaceSpec()))
        actor = source.enemy_activation_order[0]
        initial = prepare_pc_melee_state(source)
        attack = next(row for row in source.enemies[0].definition.attacks if row.id=='raking_claws')
        self.assertTrue(actor_can_fly(initial,actor))
        self.assertTrue(monster_attack_enabled(initial,actor,attack))
        result = run_native(self,source,Constant(1))
        crossing = next(step for step in result.steps if step.state.monster_flight_losses)
        self.assertFalse(actor_can_fly(crossing.state,actor))
        self.assertFalse(monster_attack_enabled(crossing.state,actor,attack))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_aim_is_cancelled_by_actual_first_wound(self):
        from tests.integration.test_dynamic_two_handed_ranged import dynamic_document
        from towr.domain.pc_npc_aim_models import PcNpcAimProof,current_npc_aim
        raw=dynamic_document('hochland_long_rifle')
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        raw['party'][0]['characteristics']['ballistic_skill']=5
        raw['party'][0]['skills']['shooting']=5
        raw['search_space'].update(toughness=[1],agility=[1],athletics=[2])
        command=parse_dynamic_encounter_request(json.dumps(raw))
        npc=replace(command.request.space.sample(Random(1)),brawn=None,injury_policy=TargetInjuryPolicy.BRUTE,
            wound_limit=3,brute_wounds=BruteWoundSource('gm:cancel',cancel_aim=True))
        source=command.request.scenario((npc,),'aim:brute')
        # Both first take Aim; the second round's PC shot removes the NPC's Aim.
        result=run_native(self,source,Constant(1))
        actor=source.enemy_activation_order[0]
        ack=next(step for step in result.steps if type(step.proof) is PcProfileWoundProof)
        self.assertTrue(any(type(row) is PcNpcAimProof for row in ack.source.history))
        self.assertIsNotNone(current_npc_aim(ack.source,actor))
        self.assertIsNone(current_npc_aim(ack.state,actor))

    def test_saved_source_and_dynamic_replay_process_preserve_bands(self):
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter,encode_dynamic_encounter_result
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        raw=brute_request()
        raw['search_space']['allowed_brute_wound_sources']=[dict(gm_confirmation_id='gm:w1',drained_from_wounds=1)]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        npc=next(row for seed in range(24) if (row:=command.request.space.sample(Random(seed))).brute_wounds is not None)
        document=generated_components_document(npc)
        self.assertEqual(parse_character_file(json.dumps(document),'npc'),document)
        raw['npc_allies']=[dict(actor_id='ally',npc=document)]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay=parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.brute_wounds,npc.brute_wounds)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))

    def test_generation_only_uses_compatible_wound_bands(self):
        raw = brute_request()
        raw['search_space']['allowed_brute_wound_sources'] = [dict(gm_confirmation_id='gm:w2',drained_from_wounds=2,broken_from_wounds=1),
            dict(gm_confirmation_id='gm:w1',feel_no_pain=True)]
        search = parse_dynamic_encounter_request(json.dumps(raw)).request.space
        seen = set()
        for seed in range(24):
            npc = search.sample(Random(seed))
            self.assertTrue(search.contains(npc))
            self.assertTrue(search.contains(search.mutate(npc,Random(seed))))
            if npc.brute_wounds is not None:
                npc.brute_wounds.validate_wound_limit(npc.wound_limit)
                if npc.brute_wounds.broken_from_wounds is not None:
                    self.assertIn(npc.reason,search.reason)
                    self.assertIn(npc.willpower,search.willpower)
                seen.add(npc.brute_wounds.gm_confirmation_id)
        self.assertEqual(seen,{'gm:w1','gm:w2'})
