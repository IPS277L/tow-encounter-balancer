"""GM1.1 VII169 Sundering Blow, sources from actual admitted Attack receipts."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_brute_wound_bands import with_bands
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from towr.domain.attack_models import AttackOutcome, ImpactOutcome, ResilienceProfile
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_sundering_models import (
    SunderingBlowApplication, sundering_applications, sundering_loss, sundering_resilience,
)
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class SunderingModelsTests(TestCase):
    def test_reduction_is_persistent_below_toughness_and_limited_to_one(self):
        base = ResilienceProfile(4, 2, non_armour_bonus=1)
        depleted = replace(base, sundering_loss=5)
        self.assertEqual((depleted.total, depleted.without_armour), (1, 1))
        self.assertEqual(depleted.toughness, 4)
        self.assertTrue(depleted.is_armoured)
        self.assertEqual(replace(depleted, bonus=4).total, 3)
        source = BruteWoundSource('gm:wight', sundering_blow=True)
        receipt = SunderingBlowApplication('attack', 'wight', 'pc', source, depleted)
        self.assertEqual(receipt.reduction, 0)
        self.assertEqual(replace(receipt, before=replace(depleted, sundering_loss=4)).reduction, 1)
        self.assertEqual(replace(receipt, before=replace(depleted, sundering_loss=4),
            armour_bane_reduction=1).reduction, 0)
        with self.assertRaises((TypeError, ValueError)):
            replace(receipt, source=BruteWoundSource('gm:ordinary'))

    def test_no_wound_hit_applies_after_actual_damage_to_actual_target(self):
        source = with_bands(magic_battle('sword', npc_ws=5, pc_ws=1),
            BruteWoundSource('gm:wight', sundering_blow=True))
        result = run_pc_melee_scenario(source, Constant(1))
        hit = next(step for step in result.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcAttackProof
            and proof.request.actor_id == source.enemy_activation_order[0])
        attack = pc_melee_proof_event(hit.proof).execution.resolution.attack
        self.assertIs(attack.outcome, AttackOutcome.HIT)
        self.assertIs(attack.impact, ImpactOutcome.STAGGERED)
        self.assertEqual(attack.effective_resilience, 20)
        self.assertEqual(sundering_loss(hit.source, 'pc'), 0)
        self.assertEqual(sundering_loss(hit.state, 'pc'), 1)
        from towr.domain.pc_shield_models import pc_shield_resilience
        self.assertEqual(pc_shield_resilience(hit.state, 'pc').total, 19)
        self.assertEqual(sundering_applications(result.state, 'pc')[0].before.total, 20)
        self.assertEqual(sundering_loss(result.state, source.enemy_activation_order[0]), 0)
        base = ResilienceProfile(20, 2, non_armour_bonus=1)
        actual = sundering_resilience(result.state, 'pc', base)
        self.assertEqual((actual.total, actual.without_armour), (21, 20))
        self.assertEqual(sundering_resilience(result.state, 'pc', actual), actual)
        self.assertEqual(sundering_loss(result.state, 'pc', history=hit.source.history), 0)

    def test_actual_npc_receives_atomic_loss_and_recomposition_preserves_it(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.turn_models import CombatSide
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.pc_magic_models import _magic_resilience
        source = with_bands(magic_battle('sword', npc_ws=5, pc_ws=1),
            BruteWoundSource('gm:wight', sundering_blow=True))
        actor = source.enemy_activation_order[0]
        npc = replace(source.enemies[0].definition.generated_components, weapon_skill=1, brute_wounds=None)
        source = replace(source, npc_allies=(npc.participant('ally', side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'), npc_defeat_decisions=(
                MinionDefeatDecision('ally', actor, NpcDefeatDisposition.KNOCKED_OUT, True),
                MinionDefeatDecision(actor, 'ally', NpcDefeatDisposition.KNOCKED_OUT, True)))
        result = run_native(self, source, Constant(1))
        hit = next(step for step in result.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcAttackProof
            and proof.request.actor_id == actor)
        actual = hit.state.enemy('ally').state.current_resilience
        self.assertEqual(actual.total, 19)
        self.assertEqual(actual.sundering_loss, 1)
        self.assertEqual(actual, npc_current_resilience(hit.state, 'ally'))
        self.assertEqual(_magic_resilience(hit.state, 'ally'), actual)
        self.assertEqual(sundering_loss(hit.state, 'pc'), 0)

    def test_temporary_magic_protection_remains_independent_after_sundering(self):
        from tests.integration.test_initial_battle_spells import with_spells, prior_spell
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.turn_models import CombatSide
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources, refresh_ongoing_npc_resilience
        source = with_bands(magic_battle('sword', npc_ws=5, pc_ws=1),
            BruteWoundSource('gm:wight', sundering_blow=True))
        actor = source.enemy_activation_order[0]
        npc = replace(source.enemies[0].definition.generated_components, weapon_skill=1, brute_wounds=None)
        knowledge = mage()
        npc = replace(npc, reason=3, willpower=5, talents=knowledge.talents,
            wizard=replace(knowledge.wizard, lores=('battle_magic',), memorised_spells=(), arcane_paraphernalia=False))
        source = replace(source, npc_allies=(npc.participant('ally', side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'), npc_defeat_decisions=(
                MinionDefeatDecision('ally', actor, NpcDefeatDisposition.KNOCKED_OUT, True),
                MinionDefeatDecision(actor, 'ally', NpcDefeatDisposition.KNOCKED_OUT, True)))
        source = with_spells(source, prior_spell(PcSpellId.OAKEN_SHIELD, ('ally',), caster='ally', potency=2))
        result = run_native(self, source, Constant(1))
        hit = next(step for step in result.steps
            if type(proof := pc_melee_proof_event(step.proof)) is PcAttackProof
            and proof.request.actor_id == actor)
        self.assertEqual(hit.source.enemy('ally').state.current_resilience.total, 22)
        self.assertEqual(hit.state.enemy('ally').state.current_resilience.total, 21)
        self.assertTrue(ongoing_armour_sources(hit.state, 'ally'))
        refreshed = refresh_ongoing_npc_resilience(hit.state, hit.state.history)
        actual = next(row.state.current_resilience for row in refreshed['enemies'] if row.state.actor_id == 'ally')
        self.assertEqual(actual, hit.state.enemy('ally').state.current_resilience)
        self.assertEqual((actual.bonus, actual.sundering_loss), (2,1))

    def test_miss_and_actor_without_source_do_not_supply_loss(self):
        for sundering in (False, True):
            source = with_bands(magic_battle('sword', npc_ws=1, pc_ws=5),
                BruteWoundSource('gm:wight', sundering_blow=sundering))
            result = run_pc_melee_scenario(source, Constant(1))
            self.assertEqual(sundering_loss(result.state, 'pc'), 0)
