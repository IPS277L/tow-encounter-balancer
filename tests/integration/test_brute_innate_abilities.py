"""Actual innate Brute abilities, GM1.1 VII148,169,182."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_brute_wound_bands import with_bands
from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.condition_models import Condition
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof, active_stupidity
from towr.domain.npc_effect_models import TrollStupidityOutcome


class BruteInnateTests(PcPreparedAssertions, TestCase):
    def test_stupidity_applies_to_real_attack_until_actual_wound(self):
        source = with_bands(magic_battle('sword', npc_toughness=20),
            BruteWoundSource('gm:troll',stupidity=True))
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        start = next(step for step in result.steps if type(step.proof) is PcTrollStupidityProof)
        self.assertTrue(start.state.enemy(actor).state.injury.conditions.has(Condition.DISTRACTED))
        attack = next(step.proof for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id == actor)
        self.assertIn(-1,[mod.amount for mod in attack.request.kernel_request.attack.attacker_test.dice_modifiers
            if mod.rule_id.endswith(':troll-stupidity')])
        self.assertTrue(active_stupidity(result.state,actor))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_wound_suppresses_stupidity_for_remaining_battle(self):
        source = with_bands(magic_battle('sword',pc_strength=10,npc_toughness=1),
            BruteWoundSource('gm:troll',stupidity=True))
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        ended = next(step for step in result.steps if type(step.proof) is PcTrollStupidityProof
            and step.proof.result.outcome is TrollStupidityOutcome.REMOVED_BY_WOUND)
        self.assertEqual(ended.state.enemy(actor).state.injury.wounds,1)
        self.assertFalse(ended.state.enemy(actor).state.injury.conditions.has(Condition.DISTRACTED))
        self.assertFalse(active_stupidity(ended.state,actor))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_stone_troll_has_armoured_hide_resilience_point(self):
        from towr.domain.pc_brute_ability_models import brute_spell_potency_modifiers
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        source = with_bands(magic_battle('sword',npc_toughness=4),
            BruteWoundSource('gm:stone',stone_troll=True))
        actor = source.enemy_activation_order[0]
        state = initial_pc_melee_state(source)
        resilience = npc_current_resilience(state,actor)
        self.assertEqual(resilience.total,5)
        self.assertEqual(resilience.without_armour,4)
        self.assertTrue(resilience.is_armoured)
        self.assertEqual(len(brute_spell_potency_modifiers(state.enemy(actor).definition)),1)

    def test_river_troll_applies_stench_on_actual_charge(self):
        from tests.unit.test_wyvern_stench_native import wyvern_source, actual_charge
        from towr.domain.pc_wyvern_stench_models import expected_wyvern_stench
        from towr.domain.pc_melee_result_models import PcMeleeStep
        from towr.domain.npc_effect_models import FoulStenchOutcome
        source = wyvern_source(occupied=True)
        npc = replace(source.enemies[0].definition.generated_components,mount=None,rider_kind=None,
            injury_policy=TargetInjuryPolicy.BRUTE,
            wound_limit=3,brute_wounds=BruteWoundSource('gm:river',river_troll=True))
        source = replace(source,enemies=(npc.participant('minion1'),),facts=replace(source.facts,unmounted=True))
        state = actual_charge(source)
        proof = expected_wyvern_stench(state)
        self.assertEqual(proof.actor_id,'minion1')
        self.assertIs(proof.result.outcome,FoulStenchOutcome.SUFFERED_DISTRACTED)
        after = PcMeleeStep(state,proof).state
        self.assertTrue(after.party[0].injury.conditions.has(Condition.DISTRACTED))

    def test_stone_troll_reduces_actual_spell_potency(self):
        from tests.unit.test_generated_npc_magic_resistance import scenario,npc,execute,proofs
        from towr.domain.pc_magic_models import PcCastingProof,spell_effect_potency
        from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        target=replace(npc(resistant=True),injury_policy=TargetInjuryPolicy.BRUTE,wound_limit=3,
            brute_wounds=BruteWoundSource('gm:stone',stone_troll=True))
        source=scenario((target,),reason=3)
        state=initial_pc_melee_state(source)
        self.assertEqual(spell_effect_potency(state,'minion1',pc_spell_definition(PcSpellId.LIGHTNING_BLAST),2),0)
        result=execute(source,[1,1,1,10,10])
        cast,=proofs(result,PcCastingProof)
        self.assertEqual(cast.targets.targets[0].potency.effective_potency,1)

    def test_undead_warlord_accepts_actual_repeated_stagger_wound(self):
        from towr.domain.pc_undead_minion_models import undead_physiological_immunity,pc_undead_psychological_immunities
        from towr.domain.pc_npc_wound_models import brute_must_choose_wound
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        source=with_bands(magic_battle('staff',npc_toughness=20,pc_ws=6,npc_ws=1,rounds=2),
            BruteWoundSource('gm:wight',undead_warlord=True),limit=2)
        actor=source.enemy_activation_order[0]
        state=initial_pc_melee_state(source)
        self.assertTrue(undead_physiological_immunity(state,actor))
        self.assertTrue(brute_must_choose_wound(state,actor))
        self.assertEqual(len(pc_undead_psychological_immunities(state,actor)),1)
        result=run_native(self,source,Constant(1))
        self.assertFalse(any(step.state.enemy(actor).state.injury.conditions.has(Condition.PRONE) for step in result.steps))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_fearsome_only_after_actual_give_ground(self):
        from towr.domain.pc_give_ground_models import PcAfterGiveGroundProof, PcGiveGroundProof
        from towr.domain.pc_brute_ability_models import BRUTE_FEARSOME_RULE_ID
        from tests.integration.test_pc_broken_battlefield_native import injury
        source=with_bands(magic_battle('staff',npc_toughness=20,pc_ws=1,npc_ws=6,rounds=2),
            BruteWoundSource('gm:troll',fearsome=True))
        result=run_native(self,source,Constant(1))
        hit=next(step for step in result.steps if type(step.proof) is PcAfterGiveGroundProof)
        self.assertEqual(hit.proof.request.rule_id,BRUTE_FEARSOME_RULE_ID)
        self.assertTrue(injury(hit.state,'pc').conditions.has(Condition.BROKEN))
        self.assertTrue(any(type(step.proof) is PcGiveGroundProof and step.proof.actor_id=='pc'
            for step in result.steps[:result.steps.index(hit)]))
