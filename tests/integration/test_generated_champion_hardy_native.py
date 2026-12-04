"""Generated Hardy Champions receive real Wounds in the common battle loop."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_melee_scripted import ScriptedD10
from tests.unit.test_generated_champion_hardy import champion_source, HARDY, MODIFIERS
from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_result_models import (
    PcAttackProof, PcMeleeStep, PcWoundCompletionProof, initial_pc_melee_state,
)
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_npc_champion_models import npc_champion_body
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import run_pc_melee_scenario, apply_pc_melee_step


class Ones:
    def randint(self, low, high):
        if (low, high) != (1, 10):
            raise AssertionError('only actual d10 Tests expected')
        return 1


def raw(step):
    return step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof


class GeneratedChampionHardyNativeTests(TestCase):
    def execute(self, source, rng=None):
        result = run_pc_melee_scenario(source, Ones() if rng is None else rng)
        self.assertIsNone(result.unsupported)
        current = initial_pc_melee_state(source)
        for step in result.steps:
            current = apply_pc_melee_step(current, step)
        self.assertEqual(current, result.state)
        return result

    def assert_owned_wound(self, step, actor):
        proof = raw(step)
        self.assertIs(type(proof), PcAttackProof)
        wound = proof.execution.resolution.pending_character_wound
        self.assertIsNotNone(wound)
        self.assertEqual(proof.request.target_id, actor)
        self.assertEqual(wound.source_request.wound.dice_modifiers, MODIFIERS)
        self.assertEqual(sum(m.rule_id == MODIFIERS[0].rule_id
            for m in proof.request.kernel_request.wound_dice_modifiers), 1)
        self.assertEqual(wound.wound_result.table_roll.values, (1,))
        self.assertEqual(PcMeleeStep(*deepcopy((step.source, step.proof))).state, step.state)
        for modifiers in ((), MODIFIERS * 2):
            forged = deepcopy(step.proof)
            actual = forged.proof if type(forged) is PcFaithCombatProof else forged
            object.__setattr__(actual.request.kernel_request, 'wound_dice_modifiers', modifiers)
            with self.assertRaises((ValueError, TypeError)):
                PcMeleeStep(deepcopy(step.source), forged)
        self.assertFalse(hasattr(step.state.enemy(actor).state, 'fate'))

    def test_pc_attacks_preserve_later_wound_dice_and_complete_daily_once(self):
        result = self.execute(champion_source())
        attacks = tuple(step for step in result.steps if type(raw(step)) is PcAttackProof
            and raw(step).request.target_id == 'minion1')
        self.assertEqual(len(attacks), 2)
        for step in attacks:
            self.assert_owned_wound(step, 'minion1')
        second = raw(attacks[1]).execution.resolution.pending_character_wound
        self.assertEqual(second.source_request.wound.base_dice, 1)
        self.assertEqual(len(second.source_request.wound.state.wounds), 1)
        body = npc_champion_body(result.state, 'minion1')
        self.assertEqual(tuple(w.table_total for w in body.injury.wounds), (1, 1))
        self.assertEqual(body.daily_wounds.wound_count, 2)
        self.assertEqual(len(body.daily_wounds.receipts), 2)
        completions = tuple(step for step in result.steps if type(raw(step)) is PcWoundCompletionProof)
        self.assertEqual(len(completions), 2)
        with self.assertRaises((ValueError, TypeError)):
            PcMeleeStep(completions[0].state, completions[0].proof)
        plain = self.execute(champion_source(hardy=False))
        plain_attacks = tuple(raw(step) for step in plain.steps if type(raw(step)) is PcAttackProof
            and raw(step).request.target_id == 'minion1')
        self.assertEqual(plain_attacks[1].execution.resolution.pending_character_wound.wound_result.table_roll.values, (1, 1))

    def test_enemy_attack_uses_allied_champions_own_table_and_no_fate(self):
        source = champion_source(rounds=1)
        member = source.party[0]
        member = replace(member, pc=replace(member.pc, weapon_skill=1, melee=2, strength=1))
        enemy = replace(npc(), weapon_skill=6, melee=6, strength=9, toughness=20,
            agility=6, defence=6).participant('minion1')
        ally = source.enemies[0].definition.generated_components.participant('ally',
            side=CombatSide.PLAYERS_AND_ALLIES)
        source = replace(source, party=(member,), enemies=(enemy,), npc_allies=(ally,),
            enemy_target_priority=('ally', 'pc1'), npc_defeat_decisions=(
                MinionDefeatDecision('ally', 'minion1', NpcDefeatDisposition.KNOCKED_OUT, True),))
        result = self.execute(source)
        step, = tuple(step for step in result.steps if type(raw(step)) is PcAttackProof
            and raw(step).request.target_id == 'ally')
        self.assert_owned_wound(step, 'ally')
        self.assertEqual(npc_champion_body(result.state, 'ally').daily_wounds.wound_count, 1)

    def test_actual_mounted_natural_attack_keeps_target_hardy(self):
        source = champion_source(rounds=1)
        member = source.party[0]
        member = replace(member, pc=replace(member.pc, weapon_skill=1, melee=2, strength=1),
            mount=CombatMount.HORSE)
        source = replace(source, party=(member,), facts=replace(source.facts, unmounted=False, can_leave_zone=True),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG))
        result = self.execute(source)
        step, = tuple(step for step in result.steps if type(raw(step)) is PcAttackProof
            and raw(step).request.target_id == 'minion1')
        self.assertIsNotNone(raw(step).mount_attack)
        self.assert_owned_wound(step, 'minion1')

    def test_actual_casting_miscasts_keep_random_hardy_and_fixed_ears_unchanged(self):
        from tests.integration.test_c26_npc_magic_native import scene
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        source = scene(champion=True)
        creature = source.enemies[0].definition.generated_components
        creature = replace(creature, reason=4, talents=(*creature.talents, *HARDY))
        source = replace(source, enemies=(creature.participant('minion1'),))
        cases = ((PcMagicTaskKind.RANDOM_WOUND, (7, 8, 8, 8), (1,)),
            (PcMagicTaskKind.FIXED_EARS, (8, 9, 9, 9), (1,) * 20))
        for kind, table, remaining in cases:
            with self.subTest(kind=kind):
                rng = ScriptedD10((1, 1, 9, 9, 9, 9, *table, *remaining))
                result = self.execute(source, rng)
                rng.assert_exhausted()
                step, = tuple(step for step in result.steps if type(raw(step)) is PcMagicEffectProof
                    and raw(step).task.target_id == 'minion1' and raw(step).task.kind is kind)
                proof = raw(step)
                if kind is PcMagicTaskKind.RANDOM_WOUND:
                    self.assertEqual(proof.result.source_request.wound.dice_modifiers, MODIFIERS)
                    self.assertEqual(proof.result.wound_result.table_roll.values, (1,))
                else:
                    self.assertEqual(proof.result.wound_result.entry.id.value, 'ears_ringing')
                self.assertEqual(npc_champion_body(result.state, 'minion1').daily_wounds.wound_count, 1)
                self.assertEqual(PcMeleeStep(*deepcopy((step.source, step.proof))).state, step.state)
                self.assertFalse(hasattr(step.state.enemy('minion1').state, 'fate'))

