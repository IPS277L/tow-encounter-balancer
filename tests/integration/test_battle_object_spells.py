"""Finite projectiles and opposed object destruction through native Casting."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import AttackOutcome
from towr.domain.condition_models import Condition
from towr.domain.pc_countercasting_models import PcCastingCommitProof, completed_casting_proofs
from towr.domain.pc_ignite_missiles_models import IGNITE_MISSILES_RULE_ID
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
from towr.domain.pc_smash_models import PcSmashDamage, PcSmashEffect, PcSmashOpposition
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def ammunition_command(*, shots=1, rounds=2, ammunition='arrows'):
    raw = json.loads(Path('docs/examples/dynamic/elemental-mage.request.json').read_text())
    caster = raw['party'][0]
    caster['magic'].update(lores=['battle_magic'],memorised_spells=['ignite_missiles'])
    caster['skills']['willpower'] = 10
    caster['characteristics']['toughness'] = 10
    archer = deepcopy(caster)
    archer.update(actor_id='archer',talents=[])
    del archer['magic']
    archer['equipment']['weapons'] = [dict(id='bow',weapon='shortbow',location='both_hands')]
    archer['characteristics']['ballistic_skill'] = 4
    archer['skills']['shooting'] = 8
    archer['ranged'] = dict(ammunition_supply_confirmed=True,has_blackpowder_lore=None,has_blackpowder_kit=None)
    raw['party'].append(archer)
    raw['max_rounds'] = rounds
    raw['npc_count'] = dict(minimum=1,maximum=1)
    raw['targets']['started_rounds']['numerator'] = 1
    raw['defeat_disposition'] = 'knocked_out'
    raw['scene']['ignite_missiles'] = [dict(id='batch',recipient_id='archer',ammunition=ammunition,
        shot_count=shots,gm_confirmation_id='gm:batch')]
    return parse_dynamic_encounter_request(json.dumps(raw))


def smash_command(*, held=False):
    target = dict(id='object',caster_id='pc',touch_confirmed=True,mundane_confirmed=True,
        size_or_part_confirmed=True,gm_confirmation_id='gm:object',thresholds=[
            dict(minimum_potency=1,damage='disabled'),dict(minimum_potency=3,damage='destroyed')])
    if held:
        target.update(owner_id='generated-npc:1',weapon_source_id='item:1')
    else:
        target['zone'] = 0
    return command_for(PcSpellId.SMASH,initial_range='close',count=1,smash_objects=[target])


def arrows_fired(result):
    return [step.proof for step in result.steps
        if type(step.proof) is PcAttackProof and step.proof.request.actor_id == 'archer']


def enchantment(shot):
    return tuple(modifier.amount for modifier in shot.request.kernel_request.attack.impact_spec.damage_modifiers
        if modifier.rule_id.startswith(IGNITE_MISSILES_RULE_ID+':shot:'))


class BattleObjectSpellTests(PcPreparedAssertions, TestCase):
    def test_arrow_applies_damage_and_fire_once_and_uses_stock_on_a_miss(self):
        source = scenario_for(ammunition_command())
        success = run_pc_melee_scenario(source,Constant(1))
        first, second = arrows_fired(success)
        self.assertEqual((enchantment(first),enchantment(second)),((1,),()))
        target = first.execution.resolution.target_state
        self.assertTrue(target.conditions.has(Condition.STAGGERED))
        self.assertTrue(target.conditions.has(Condition.ABLAZE))
        self.assertEqual(target.conditions.ablaze_rating,2)
        self.assertEqual(first.execution.resolution.attack.damage,7)
        miss = run_pc_melee_scenario(source,PrefixDice((1,1,1,10,10,10,10,1)+(1,)*25))
        failed, normal = arrows_fired(miss)
        self.assertIs(failed.execution.resolution.attack.outcome,AttackOutcome.MISS)
        self.assertEqual((enchantment(failed),enchantment(normal)),((1,),()))
        self.assertFalse(failed.execution.resolution.target_state.conditions.has(Condition.ABLAZE))

    def test_spell_expires_with_ammunition_left_and_bolts_cannot_feed_bow(self):
        source = scenario_for(ammunition_command(shots=9,rounds=4))
        result = run_pc_melee_scenario(source,Constant(1))
        self.assertEqual([enchantment(shot) for shot in arrows_fired(result)],[(1,),(1,),(1,),()])
        lifetime, = pc_cast_spell_lifetimes(result.state)
        self.assertEqual(lifetime.future_turn_ends,3)
        self.assertFalse(lifetime.active)
        wrong = run_pc_melee_scenario(scenario_for(ammunition_command(ammunition='bolts')),Constant(1))
        self.assertFalse(completed_casting_proofs(wrong.state.history))

    def test_dispelling_ends_remaining_ammunition_but_preserves_existing_fire(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_formal_spell_scene_models import PcRuntimeDispelAccess
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        actor = 'generated-npc:1'
        source = scenario_for(ammunition_command(shots=9))
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        access = PcRuntimeDispelAccess('pc',PcSpellId.IGNITE_MISSILES,(actor,),'gm:ammo-known')
        source = replace(source,enemies=(enemy.participant(actor),),
            battlefield=replace(source.battlefield,runtime_dispel_access=(access,)))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*3+(10,)*6+(1,)*11+(10,)*3+(1,)*25))
        dispel, = (step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(dispel.state.enemy(actor).state.injury.conditions.has(Condition.ABLAZE))
        self.assertEqual([enchantment(shot) for shot in arrows_fired(result)],[(1,),()])

    def test_smash_on_actual_held_weapon_uses_net_potency_and_consumes_one_action(self):
        source = scenario_for(smash_command(held=True))
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1,1)+(1,)*15))
        opposed, = (step for step in result.steps if type(step.proof) is PcSmashOpposition)
        commitment, = (step for step in result.steps if type(step.proof) is PcCastingCommitProof)
        cast = commitment.proof.casting
        self.assertEqual(cast.execution.casting.latest_roll_successes,3)
        self.assertEqual(cast.targets.follow_ups[0].potency,2)
        self.assertEqual(commitment.state.round_state,opposed.source.round_state)
        self.assertIsNone(opposed.proof.glorious)
        effect, = (step for step in result.steps if type(step.proof) is PcMagicEffectProof)
        self.assertIs(type(effect.proof.result),PcSmashEffect)
        self.assertIs(effect.proof.result.damage,PcSmashDamage.DISABLED)
        weapon = effect.state.enemy('generated-npc:1').state.weapon_inventory.item(effect.proof.result.target.weapon_id)
        self.assertIs(weapon.location,WeaponItemLocation.SPENT)
        self.assertIsNone(weapon.grip)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(opposed.state,opposed.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(opposed.source,replace(opposed.proof,target=replace(opposed.proof.target,id='fake')))

    def test_smash_tie_and_failed_opposition_preserve_prior_progress(self):
        source = scenario_for(smash_command(held=True))
        caster = source.party[0]
        source = replace(source,party=(replace(caster,pc=replace(caster.pc,willpower=7)),))
        tie = run_pc_melee_scenario(source,PrefixDice((1,10,10,1)+(1,)*15))
        opposition, = [proof for proof in tie.state.history if type(proof) is PcSmashOpposition]
        self.assertEqual(opposition.test.effective_successes,1)
        cast, = completed_casting_proofs(tie.state.history)
        self.assertEqual(cast.targets.follow_ups[0].potency,1)
        lost = run_pc_melee_scenario(source,PrefixDice((10,10,10,1)+(1,)*15))
        cast, = completed_casting_proofs(lost.state.history)
        self.assertIsNone(cast.spell_id)
        self.assertEqual(lost.state.participant('pc').magic.casting_successes,0)
        from towr.domain.magic_models import WizardMagicState
        projected = opposition.project(WizardMagicState(2,5,'battle_magic',1),4)
        self.assertEqual((projected.casting_successes,projected.latest_casting_roll_successes,projected.miscast_dice),(5,1,2))
        projected = opposition.project(WizardMagicState(2,4,'battle_magic',0),4)
        self.assertEqual((projected.casting_successes,projected.latest_casting_roll_successes,projected.miscast_dice),(4,0,2))

    def test_scene_object_and_ammunition_round_trip_and_execute(self):
        for command in (ammunition_command(rounds=1),smash_command(),smash_command(held=True)):
            with self.subTest(scene=command.request.battlefield):
                source = scenario_for(command)
                restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
                self.assertEqual(restored,source)
                self.assert_same(restored,factory=lambda seed: Constant(1))
        source = scenario_for(smash_command())
        result = run_pc_melee_scenario(source,Constant(1))
        effect, = [proof.result for proof in result.state.history if type(proof) is PcMagicEffectProof]
        self.assertIs(effect.damage,PcSmashDamage.DESTROYED)

    def test_search_replay_preserves_declared_object_and_process_equivalence(self):
        command = smash_command(held=True)
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.battlefield.smash_objects,command.request.battlefield.smash_objects)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
