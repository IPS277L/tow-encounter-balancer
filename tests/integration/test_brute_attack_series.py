"""One paid Brute attack option, Raking Claws (GM1.1 VII148)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_monstrosity_attack_series import strikes
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.monstrosity_models import BRUTE_NATURAL_ATTACK_RULE_ID, MonstrosityNaturalAttack
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import complete_pc_melee_step


def brute_series_battle(*, players=1, held=True, multi=True, **changes):
    source = magic_battle('sword',rounds=1,npc_toughness=20,players=players,**changes)
    old = source.enemies[0]
    claws = MonstrosityNaturalAttack('raking_claws',Skill.MELEE,0,
        untargeted_enemies=multi,disabled_from_wounds=2)
    npc = replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.BRUTE,
        wound_limit=4,brute_wounds=BruteWoundSource('gm:brute-claws',natural_attacks=(claws,)),brawn=4)
    if not held:
        npc = replace(npc,weapons=())
    return replace(source,enemies=(npc.participant(old.state.actor_id),))


def primary_attack(result,actor):
    return next(row for row in result.state.history if type(row) is PcAttackProof
        and row.request.actor_id==actor)


class BruteAttackSeriesTests(PcPreparedAssertions, TestCase):
    def test_multi_target_claws_replace_held_weapon_and_attack_each_close_enemy_once(self):
        source = brute_series_battle(players=3,npc_ws=8)
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        primary = primary_attack(result,actor)
        extra = strikes(result)
        self.assertEqual(primary.weapon_intent.natural_attack.id,'raking_claws')
        self.assertIsNone(primary.weapon_intent.attack_use)
        self.assertEqual(tuple(step.proof.request.target_id for step in extra),('ally:1','ally:2'))
        self.assertEqual(tuple(step.proof.weapon_intent.natural_attack.id for step in extra),('raking_claws',)*2)
        for step in extra:
            self.assertEqual(step.proof.request.grant.source_execution,primary.execution.slot.execution)
            self.assertIn(BRUTE_NATURAL_ATTACK_RULE_ID,step.proof.execution.applied_rule_ids)
            self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertEqual(result.executed_actions,4)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(extra[-1].source,extra[0].proof)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_one_target_uses_ordinary_weapon_without_unpaid_claws(self):
        source = brute_series_battle()
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        primary = primary_attack(result,actor)
        self.assertIsNotNone(primary.weapon_intent.attack_use)
        self.assertIsNone(primary.weapon_intent.natural_attack)
        self.assertFalse(strikes(result))

    def test_single_natural_attack_never_grants_a_series(self):
        source = brute_series_battle(players=2,held=False,multi=False)
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        primary = primary_attack(result,actor)
        self.assertEqual(primary.weapon_intent.natural_attack.id,'raking_claws')
        self.assertFalse(strikes(result))

    def test_raking_charge_uses_actual_close_and_melee_bonus(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.turn_models import CombatSide

        source = brute_series_battle(players=2,held=False)
        source = replace(source,battlefield=PcBattlefieldSpec(RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG,
            ambushing_side=CombatSide.OPPOSITION),facts=replace(source.facts,all_opponents_close=False,no_ambush=False))
        result = run_native(self,source,Constant(10))
        primary = primary_attack(result,source.enemy_activation_order[0])
        self.assertIsNotNone(primary.request.charge_movement)
        self.assertEqual(primary.weapon_intent.natural_attack.id,'raking_claws')
        self.assertEqual(sum(mod.amount for mod in primary.request.kernel_request.attack.attacker_test.dice_modifiers
            if mod.rule_id=='RULE-COMBAT-009:charge-melee-bonus'),1)
        self.assertFalse(strikes(result))  # Other foes in the Zone have Short range.
