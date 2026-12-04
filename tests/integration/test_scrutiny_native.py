"""Real PC, allied and opposing Scrutinise with actual Tests and action slots."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import free_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_scrutiny_models import PcScrutinyProof, selected_pc_scrutiny
from towr.domain.scrutiny_models import (
    ScrutinyAnswer, ScrutinyDisclosure, ScrutinyOpportunity, ScrutinyQuestion as Q, ScrutinySource,
)
from towr.domain.pc_melee_result_models import PcMeleeStep, initial_pc_melee_state
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatSide, CombatActionKind, ImproviseKind
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def scrutiny_source(target, *, skill=Skill.AWARENESS, opposed=True, round_number=1):
    questions = (Q.TRUTHFUL, Q.EMOTION, Q.DESIRE, Q.EXPECT_NEXT)
    answers = tuple(ScrutinyAnswer(question, False if question is Q.TRUTHFUL else 'actual:'+question.value,
        'gm:answer:'+question.value) for question in questions)
    return ScrutinySource('gm:current-truth', (ScrutinyOpportunity('study', 'gm:inspect', target,
        True, skill, opposed, answers, questions, ScrutinyDisclosure.NOTICES_INTEREST,
        round_number=round_number),))


def scrutiny_battle(*, charm=False, champion=False):
    source = automatic_source(pc_count=1, enemy_count=1, rounds=1)
    talent = (free_talent(TalentId.INTENSE_SCRUTINY),)
    member = source.party[0]
    skill = Skill.CHARM if charm else Skill.AWARENESS
    member = replace(member, pc=replace(member.pc, initiative=3, awareness=5,
        fellowship=3, charm=5, reason=3, willpower=4), talents=talent,
        scrutiny=scrutiny_source('minion1', skill=skill))
    creature = replace(npc(), initiative=3, awareness=5, fellowship=3, charm=5,
        reason=3, willpower=4, talents=talent, endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION)
    enemy = replace(creature, scrutiny=scrutiny_source('pc1', skill=skill)).participant('minion1')
    ally = replace(creature, scrutiny=scrutiny_source('minion1', skill=skill)).participant('ally',
        side=CombatSide.PLAYERS_AND_ALLIES)
    return replace(source, party=(member,), enemies=(enemy,), npc_allies=(ally,),
        enemy_target_priority=('pc1', 'ally'), npc_defeat_decisions=() if champion else (
            MinionDefeatDecision('ally', 'minion1', NpcDefeatDisposition.KNOCKED_OUT, True),
            MinionDefeatDecision('minion1', 'ally', NpcDefeatDisposition.KNOCKED_OUT, True)))


def first_scrutiny(source, rng, *, before=None):
    """Stop after a real journal prefix, without executing unrelated later turns."""
    from towr.engine.pc_melee_runner import _run_pc_melee_loop, complete_pc_melee_step
    class Reached(Exception): pass
    rows = []
    def consume(state, proof):
        step = complete_pc_melee_step(state, proof)
        rows.append(step)
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        if type(pc_melee_proof_event(step.proof)) is PcScrutinyProof:
            raise Reached
        return step.state
    def terminal(state, reason):
        raise AssertionError(('expected actual Scrutinise action', reason))
    try:
        _run_pc_melee_loop(initial_pc_melee_state(source) if before is None else before,
            rng, consume, terminal)
    except Reached:
        return rows[-1]


class ScrutinyNativeTests(PcPreparedAssertions, TestCase):
    def test_actual_pc_fate_and_honour_are_paid_for_final_skill_not_raw_guess(self):
        from towr.domain.pc_melee_models import PcFatePolicy, PcGloriousPolicy
        from towr.domain.oath_context_models import OathBattleContext
        from towr.domain.pc_oath_models import actor_oath
        for mode in ('fate', 'honour'):
            with self.subTest(mode=mode):
                source = scrutiny_battle()
                member = source.party[0]
                if mode == 'fate':
                    member = replace(member, fate_policy=PcFatePolicy.CONFIGURED,
                        glorious_policy=PcGloriousPolicy((Skill.AWARENESS,), 0, 0))
                else:
                    member = replace(member, talents=(*member.talents, free_talent(TalentId.QUESTING_VOW)),
                        fate_policy=PcFatePolicy.CONFIGURED,
                        oath_context=OathBattleContext('gm:scrutiny-oath', True,
                            combat_tests_fulfil_oath_confirmed=True,
                            unmitigated_success_scope_confirmed=True))
                source = replace(source, party=(member,))
                values = (8, 8, 8, 1, 1, 1, 8, 8, 8)
                rng = ScriptedD10(values)
                step = first_scrutiny(source, rng)
                rng.assert_exhausted()
                proof = step.proof
                self.assertEqual(len(proof.result.revealed_answers), 3)
                self.assertEqual(proof.result.comparison.actor_test.trace.initial_values, (8, 8, 8))
                if mode == 'fate':
                    self.assertIsNotNone(proof.glorious)
                    self.assertEqual(len(step.state.participant('pc1').fate.spends), 1)
                else:
                    from towr.domain.honour_bound_models import HONOUR_BOUND_GLORIOUS_RULE_ID
                    self.assertIn(HONOUR_BOUND_GLORIOUS_RULE_ID,
                        tuple(row.rule_id for row in proof.request.actor_test.quality_modifiers))
                    self.assertFalse(actor_oath(step.state, 'pc1').honour.available)
                self.assertEqual(PcMeleeStep(*deepcopy((step.source, proof))).state, step.state)

    def test_real_morr_contact_and_actual_faith_journal_keep_scrutiny_body_price(self):
        from tests.integration.test_pc_morr_combat import patient_scene, paid_patient, finish_turn
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        from towr.domain.faith_morr_body_use_models import MorrBodyUse, MorrBodyUseKind
        source = patient_scene(enemy_count=1)
        patient = source.party[1]
        patient = replace(patient, pc=replace(patient.pc, initiative=3, awareness=5),
            talents=(free_talent(TalentId.INTENSE_SCRUTINY),), policy=PcMeleePolicy.AUTOMATIC_COMBAT,
            scrutiny=scrutiny_source('minion1', opposed=False))
        source = replace(source, party=(source.party[0], patient))
        before = finish_turn(paid_patient(source))
        step = first_scrutiny(source, ScriptedD10((1,1,1)), before=before)
        self.assertIs(type(step.proof), PcFaithCombatProof)
        self.assertIs(type(step.proof.proof), PcScrutinyProof)
        ledger = next(row for row in step.state.morr_protections if row.target_id == 'patient')
        self.assertIs(type(ledger.entries[-1]), MorrBodyUse)
        self.assertIs(ledger.entries[-1].kind, MorrBodyUseKind.IMPROVISE)
        self.assertEqual(ledger.state, step.state.participant('patient').injury)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source, step.proof))).state, step.state)

    def test_typed_reinforcement_target_resolves_only_after_real_paid_arrival(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.faith_miracle_patient_models import MiraclePatientSource, MiraclePatientKind
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_melee_models import PcMeleePolicy
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        source = reinforcement_source()
        member = source.party[0]
        declared = scrutiny_source('temporary', opposed=False)
        reference = MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT, True,
            owner_id='pc', offer_id='gm:reinforcements', reinforcement_id='ally')
        declared = replace(declared, opportunities=(replace(declared.opportunities[0],
            target_id=None, target_source=reference),))
        member = replace(member, pc=replace(member.pc, initiative=3, awareness=5),
            talents=(*member.talents,free_talent(TalentId.INTENSE_SCRUTINY)),
            scrutiny=declared, policy=PcMeleePolicy.AUTOMATIC_COMBAT)
        source = replace(source,party=(member,))
        self.assertIsNone(selected_pc_scrutiny(tactical_snapshot(source, actor='pc')))
        before = prepare_pc_melee_state(source)
        paid = PcMeleeStep(before, build_pc_miracle(before, 'pc', 'gm:reinforcements')).state
        step = first_scrutiny(source, ScriptedD10((1,1,1)), before=paid)
        proof = step.proof.proof
        target = next(row.source.actor_id for row in paid.reinforcements if row.source.arrival.spec.id=='ally')
        self.assertEqual(proof.request.opportunity.target_id, target)
        self.assertIsNone(proof.request.opportunity.target_source)
        self.assertEqual(proof.source.opportunities[0].target_source, reference)
        self.assertEqual(step.state.reinforcements, paid.reinforcements)
        self.assertEqual(PcMeleeStep(*deepcopy((step.source, step.proof))).state, step.state)

    def test_all_sides_keep_actual_tests_answers_single_paid_slot_and_cold_source(self):
        rng = ScriptedD10(([1, 1, 1, 8, 8, 8]) * 3)
        result = run_pc_melee_scenario(scrutiny_battle(), rng)
        rng.assert_exhausted()
        self.assertIsNone(result.unsupported)
        proofs = tuple(step for step in result.steps if type(step.proof) is PcScrutinyProof)
        self.assertEqual(tuple(step.proof.actor_id for step in proofs), ('pc1', 'ally', 'minion1'))
        self.assertEqual(result.executed_actions, 3)
        self.assertEqual(result.state.faith_actors, ())
        self.assertEqual(result.state.faith_combat_steps, ())
        for step in proofs:
            proof = step.proof
            self.assertEqual(tuple(row.question for row in proof.result.revealed_answers),
                (Q.TRUTHFUL, Q.EMOTION, Q.DESIRE))
            self.assertIs(proof.receipt.declaration.kind, CombatActionKind.IMPROVISE)
            self.assertIs(proof.receipt.declaration.improvise_kind, ImproviseKind.SKILL)
            self.assertTrue(proof.round_state.active_turn.action_slots[0].closed)
            self.assertEqual(PcMeleeStep(*deepcopy((step.source, proof))).state, step.state)
            with self.assertRaises((ValueError, TypeError)):
                PcMeleeStep(step.state, proof)
        self.assertFalse(hasattr(result.state.enemy('ally').state, 'fate'))

    def test_charm_and_champion_compiled_path_match_full_native_proofs_and_rng(self):
        self.assert_same(scrutiny_battle(charm=True, champion=True),
            lambda seed: ScriptedD10(([1, 1, 1, 8, 8, 8]) * 3))

    def test_actual_body_window_expiry_and_false_inspection_do_not_select_an_action(self):
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        source = scrutiny_battle()
        member = source.party[0]
        for change in (dict(round_number=2), dict(closely_inspect_confirmed=False), dict(target_wounds=1)):
            with self.subTest(change=change):
                scrutiny = replace(member.scrutiny,
                    opportunities=(replace(member.scrutiny.opportunities[0], **change),))
                state = tactical_snapshot(replace(source, party=(replace(member, scrutiny=scrutiny),)))
                self.assertIsNone(selected_pc_scrutiny(state))

    def test_cold_proof_cannot_change_actual_truth_or_prepared_profile(self):
        result = run_pc_melee_scenario(scrutiny_battle(), ScriptedD10(([1, 1, 1, 8, 8, 8]) * 3))
        step = next(step for step in result.steps if type(step.proof) is PcScrutinyProof)
        forged = deepcopy(step.proof)
        object.__setattr__(forged.result.revealed_answers[0], 'value', True)
        with self.assertRaises((ValueError, TypeError)):
            PcMeleeStep(deepcopy(step.source), forged)
