"""Actual PC, allied and opposing Golden Voice uses in the common clock."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_golden_voice_source import voice_source, GOLDEN, MUSIC
from towr.domain.pc_golden_voice_models import PcGoldenVoiceProof
from towr.domain.pc_melee_result_models import PcMeleeStep, initial_pc_melee_state
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.turn_models import CombatSide, CombatActionKind, ImproviseKind
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.engine.pc_melee_runner import run_pc_melee_scenario, apply_pc_melee_step


def voice_battle(*, music=False, champion=False):
    base = automatic_source(pc_count=1, enemy_count=1, rounds=2 if music else 1)
    member = base.party[0]
    member = replace(member, pc=replace(member.pc, fellowship=4), talents=GOLDEN,
        talent_facts=MUSIC if music else None, voice=voice_source(music=music))
    creature = replace(npc(), fellowship=4, talents=GOLDEN, talent_facts=MUSIC if music else None,
        voice=voice_source(music=music), endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION)
    return replace(base, party=(member,), enemies=(creature.participant('minion1'),),
        npc_allies=(creature.participant('ally', side=CombatSide.PLAYERS_AND_ALLIES),),
        enemy_target_priority=('pc1', 'ally'), npc_defeat_decisions=() if champion else (
            MinionDefeatDecision('ally', 'minion1', NpcDefeatDisposition.KNOCKED_OUT, True),
            MinionDefeatDecision('minion1', 'ally', NpcDefeatDisposition.KNOCKED_OUT, True)))


class GoldenVoiceNativeTests(PcPreparedAssertions, TestCase):
    def test_actual_all_sides_keep_paid_slots_incidental_clock_no_rng_and_cold_replay(self):
        rng = ScriptedD10(())
        result = run_pc_melee_scenario(voice_battle(), rng)
        rng.assert_exhausted()
        self.assertIsNone(result.unsupported)
        voices = tuple(step for step in result.steps if type(step.proof) is PcGoldenVoiceProof)
        self.assertEqual(tuple(step.proof.actor_id for step in voices),
            ('pc1', 'pc1', 'ally', 'ally', 'minion1', 'minion1'))
        self.assertEqual(result.executed_actions, 3)
        state = initial_pc_melee_state(result.source)
        for step in result.steps:
            state = apply_pc_melee_step(state, step)
        self.assertEqual(state, result.state)
        self.assertEqual(result.state.faith_actors, ())
        self.assertEqual(result.state.faith_combat_steps, ())
        for step in voices:
            proof = step.proof
            if proof.receipt is None:
                self.assertEqual(proof.previous_round, proof.round_state)
            else:
                self.assertIs(proof.receipt.declaration.kind, CombatActionKind.IMPROVISE)
                self.assertIs(proof.receipt.declaration.improvise_kind, ImproviseKind.ABILITY)
                self.assertTrue(proof.round_state.active_turn.action_slots[0].closed)
            self.assertEqual(PcMeleeStep(*deepcopy((step.source, proof))).state, step.state)
            with self.assertRaises((TypeError, ValueError)):
                PcMeleeStep(step.state, proof)
        self.assertFalse(hasattr(result.state.enemy('ally').state, 'fate'))
        self.assertEqual(result.state.party[0].tool_inventory, initial_pc_melee_state(result.source).party[0].tool_inventory)

    def test_current_compiled_execution_matches_native_sources_proofs_and_counts(self):
        self.assert_same(voice_battle(champion=True), lambda seed: ScriptedD10(()))

    def test_music_without_gear_uses_new_actual_opportunity_on_next_turn(self):
        result = run_pc_melee_scenario(voice_battle(music=True), ScriptedD10(()))
        voices = tuple(step.proof for step in result.steps if type(step.proof) is PcGoldenVoiceProof)
        music = tuple(proof for proof in voices if proof.result.music_lore_practised)
        self.assertEqual(tuple(proof.actor_id for proof in music), ('pc1', 'ally', 'minion1'))
        self.assertTrue(all(proof.previous_round.round_number == 2 for proof in music))
        self.assertEqual(result.executed_actions, 6)
        self.assertEqual(result.state.faith_combat_steps, ())

    def test_cold_proof_cannot_change_sample_owner_cost_or_sound(self):
        result = run_pc_melee_scenario(voice_battle(), ScriptedD10(()))
        step = next(step for step in result.steps if type(step.proof) is PcGoldenVoiceProof)
        for change in (dict(actor_id='ally'), dict(source=replace(step.proof.source,
                gm_confirmation_id='gm:foreign')), dict(result=replace(step.proof.result,
                    reproduced_sound=replace(step.proof.result.reproduced_sound, description='different sound')))):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                PcMeleeStep(deepcopy(step.source), replace(step.proof, **change))

    def test_voice_with_actual_faith_keeps_real_journal_and_no_invented_prayer(self):
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.talent_models import TalentOwnerFacts, DeityId
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        source = voice_battle()
        member = source.party[0]
        member = replace(member, talents=(*member.talents, *faith_talents(1, deity=DeityId.RHYA)),
            faith=FaithBattleSource('gm:voice-priest', True, 0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        source = replace(source, party=(member,))
        result = run_pc_melee_scenario(source, ScriptedD10(()))
        voices = tuple(step for step in result.steps if type(step.proof) is PcFaithCombatProof
            and type(step.proof.proof) is PcGoldenVoiceProof)
        self.assertEqual(len(voices), 6)
        self.assertEqual(tuple(row.actor_id for row in result.state.faith_actors), ('pc1',))
        self.assertEqual(result.executed_actions, 3)
        self.assertFalse(any(type(row) is PcPrayerEffectProof for row in result.state.history))
        self.assertEqual(result.state.party[0].fate, initial_pc_melee_state(source).party[0].fate)
        for step in voices:
            self.assertEqual(PcMeleeStep(*deepcopy((step.source, step.proof))).state, step.state)

