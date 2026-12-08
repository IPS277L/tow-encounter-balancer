"""Aim from the last turn becomes one real shot on a Charge route."""
from dataclasses import replace
import json
import unittest

from tests.integration.test_careful_aim_native import scene
from tests.integration.test_throwing_weapon_execution import Threes
from tests.integration.test_throwing_weapon_json import native_document
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.pc_hochland_scenarios import make_pc_hochland_scenario
from tests.support.talent_sources import paid_talent
from towr.domain.pc_aim_models import current_pc_aim
from towr.domain.aim_models import AIM_FOLLOW_UP_RULE_ID
from towr.domain.pc_battlefield_models import PcBattlefieldSpec, battlefield_range
from towr.domain.pc_npc_aim_models import current_npc_aim
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
from towr.domain.generated_npc_models import GeneratedRangedFacts, GeneratedWeapon
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.simulation.pc_npc_ally_statistics import observe_npc_allies
from towr.simulation.pc_melee_process import PcMeleeProcessSession
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_simulation import _immediate_attack_observations


def threes_for_seed(seed):
    return Threes()


class StandAndShootTests(unittest.TestCase):
    def test_failed_long_charge_still_allows_shot_at_its_reached_prefix(self):
        source = make_pc_hochland_scenario(max_rounds=1, backup=False, initiative=4, awareness=8,
            use_second_action=False, npc_toughness=20)
        player = replace(source.party[0], talents=(paid_talent(TalentId.STAND_AND_SHOOT),),
            policy=PcMeleePolicy.AUTOMATIC_COMBAT)
        base = scene(npc_careful=True, throwing=False).enemies[0].definition.generated_components
        enemy = replace(base, weapons=initial_generated_weapons(GeneratedWeapon.STAFF),
            agility=1, athletics=2, ranged=None, initiative=None, awareness=None, talents=(), talent_facts=None)
        npc_id = source.enemies[0].state.actor_id
        source = replace(source, party=(player,), enemies=(enemy.participant(npc_id),), short_range_opening=None,
            battlefield=PcBattlefieldSpec(RangedWeaponRange.EXTREME, RangedWeaponRange.EXTREME, darkness=True),
            facts=replace(source.facts, can_leave_zone=True))
        result = run_pc_melee_scenario(source, Threes())
        charge, = (row for row in result.state.history if type(row) is PcPortalManoeuvreProof)
        trial, = charge.athletics_fates
        self.assertFalse(trial.result.succeeded)
        self.assertIs(charge.request.intent.target_range, RangedWeaponRange.LONG)
        reaction, = (step for step in result.steps if type(step.proof) is PcFaithCombatProof
            and type(step.proof.proof) is PcImmediateStrikeProof)
        shot = reaction.proof.proof
        self.assertEqual(shot.request.decision.charge, charge.request.intent)
        aim_dice = shot.request.decision.aim.bonus.bonus_dice
        self.assertGreater(aim_dice, 0)
        self.assertEqual(tuple(modifier.amount for modifier in
            shot.request.kernel_request.attack.attacker_test.dice_modifiers
            if modifier.rule_id == AIM_FOLLOW_UP_RULE_ID), (aim_dice,))
        self.assertIs(battlefield_range(reaction.source.battlefield, player.actor_id, npc_id),
            RangedWeaponRange.MEDIUM)
        final_zone = result.state.battlefield.spatial.placement_for(npc_id).zone_id
        self.assertEqual(final_zone, charge.request.intent.intermediate_zone_id)
        self.assertFalse(any(type(row) is PcAttackProof and row.request.actor_id == npc_id
            for row in result.state.history))

    def test_pistol_spends_aim_and_charge_before_the_incoming_attack(self):
        source = scene(npc_careful=True, throwing=False)
        player = source.party[0]
        player = replace(player, pc=replace(player.pc, initiative=4, awareness=8),
            talents=(paid_talent(TalentId.STAND_AND_SHOOT),))
        enemy = source.enemies[0]
        npc = replace(enemy.definition.generated_components, ranged=None, initiative=None, awareness=None,
            talents=(), talent_facts=None, weapons=initial_generated_weapons(GeneratedWeapon.STAFF))
        source = replace(source, party=(player,), enemies=(npc.participant(enemy.state.actor_id),),
            npc_ranged_policies=(), max_rounds=1,
            battlefield=replace(source.battlefield, initial_range=RangedWeaponRange.MEDIUM))
        result = run_pc_melee_scenario(source, Threes())
        step, = (step for step in result.steps if type(step.proof) is PcFaithCombatProof
            and type(step.proof.proof) is PcImmediateStrikeProof
            and type(step.proof.proof.request.decision) is StandAndShootGrant)
        self.assertEqual(step.proof.proof.request.target_id, enemy.state.actor_id)
        route_index = step.proof.proof.request.decision.route_index
        with self.assertRaisesRegex(ValueError, 'reaction shot precedes'):
            PcWaterRouteContinuationProof(step.source, route_index)
        self.assertIsNone(current_pc_aim(step.state, player.actor_id))
        self.assertFalse(step.state.participant(player.actor_id).ranged.loaded)
        self.assertEqual(step.source.round_state, step.state.round_state)
        incoming, = (row for row in result.state.history if type(row) is PcAttackProof
            and row.request.actor_id == enemy.state.actor_id)
        self.assertIsNotNone(incoming.request.charge_movement)
        self.assertEqual(_immediate_attack_observations(result)[0].count, 1)

    def test_generated_ally_reacts_to_enemy_charge_without_fate(self):
        source = scene(npc_careful=True, throwing=False)
        enemy = source.enemies[0]
        base = enemy.definition.generated_components
        ally = replace(base,
            weapons=initial_generated_weapons(GeneratedWeapon.PISTOL, initially_loaded=True),
            ranged=GeneratedRangedFacts(3, 5, True, True, True), dexterity=4,
            talents=(paid_talent(TalentId.STAND_AND_SHOOT),), talent_facts=None)
        attacker = replace(base, weapons=initial_generated_weapons(GeneratedWeapon.STAFF),
            ranged=None, initiative=None, awareness=None, talents=(), talent_facts=None)
        npc_id = enemy.state.actor_id
        ally_id = 'stand-and-shoot:ally'
        source = replace(source, enemies=(attacker.participant(npc_id),),
            npc_allies=(ally.participant(ally_id, side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=(ally_id, source.party[0].actor_id),
            enemy_target_priority=(ally_id, source.party[0].actor_id),
            npc_defeat_decisions=tuple(MinionDefeatDecision(actor, target, NpcDefeatDisposition.KILLED, True)
                for actor, target in ((ally_id, npc_id), (npc_id, ally_id))),
            npc_ranged_policies=(pc_npc_ranged_policy_for_generated(ally, ally_id),), max_rounds=1,
            battlefield=replace(source.battlefield, initial_range=RangedWeaponRange.MEDIUM))
        request = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request
        source = request.scenario
        result = run_pc_melee_scenario(source, Threes())
        proof, = (row for row in result.state.history if type(row) is PcImmediateStrikeProof)
        self.assertEqual(proof.request.actor_id, ally_id)
        self.assertEqual(proof.request.target_id, npc_id)
        self.assertTrue(result.state.enemy(npc_id).state.injury.defeated)
        self.assertFalse(any(type(row) is PcAttackProof and row.request.actor_id == npc_id
            for row in result.state.history))
        self.assertIsNone(proof.glorious)
        self.assertIsNone(current_npc_aim(result.state, ally_id))
        self.assertEqual(observe_npc_allies(result)[0].attacks, 1)
        sequential = run_pc_melee_simulation(request, rng_factory=threes_for_seed)
        with PcMeleeProcessSession(workers=2, batch_size=1) as session:
            self.assertEqual(session.run(request, rng_factory=threes_for_seed), sequential)
