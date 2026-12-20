"""C51 component consumers with paid bodies and real K1 Attack receipts.

Views below expose an actor bank and original decision sources only. They are
not native journal frames and make no claim of full scene or turn admission.
"""
from copy import copy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_summon_actor_queries import prepared, wolf
from towr.domain.action_execution_models import AttackActionExecutionRequest
from towr.domain.attack_models import AttackRequest, DamageImpactSpec
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.faith_summon_models import SummonedNpcWound
from towr.domain.injury_models import (
    AdditionalProfileWound, ProfileNpcType, ProfileWoundRequest, WoundNegationOption,
)
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_actor_side
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.pc_companion_attack_models import companion_attack_pending_owner
from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
from towr.domain.pc_melee_result_models import PcAttackProof, PcProfileWoundProof
from towr.domain.pc_npc_catalog import PcBookNpcProfile, create_pc_book_npc
from towr.domain.pc_summon_defeat_models import (
    pc_summon_profile_defeat_decision, validate_pc_summon_defeat_source,
)
from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
from towr.domain.protection_models import ProtectionPreparationRequest
from towr.domain.resolution_models import KernelAttackRequest
from towr.domain.test_models import Skill, TestRequest
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest,
    CombatRoundState, CombatTurnParticipant, CombatTurnStartRequest,
)
from towr.rules.attack_action_execution import execute_attack_action
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.kernel import profile_wound_request_for_kernel
from towr.rules.protection_preparation import prepare_protection
from towr.rules.turn_resolution import reserve_combat_action_slot, start_combat_turn


class SourceView(SimpleNamespace):
    def participant(self, actor):
        return next(row for row in self.party if row.actor_id == actor)


class OriginalPcDecisions(SimpleNamespace):
    def defeat_decision(self, target):
        return next(row for row in self.defeat_decisions if row.target_id == target)


def components(*rows, outcome=None):
    view = prepared(*rows, round_number=2)
    # A canonical strong original NPC makes the incoming Attack a real Wound
    # against printed Resilience5, without altering either attack's numbers.
    enemy = create_pc_book_npc(PcBookNpcProfile.ORC_BOY_CHOPPAS, 'npc')
    view.enemies = (enemy, view.enemies[1])
    original = NpcDefeatDisposition.KILLED if outcome is not NpcDefeatDisposition.KILLED else NpcDefeatDisposition.KNOCKED_OUT
    pc = OriginalPcDecisions(actor_id='pc', defeat_decisions=(MinionDefeatDecision('pc', 'npc', original, True),))
    # This is an explicit component input, constructed before its K1 request.
    # The paid SummonedNpcSource and its Prayer source remain unchanged.
    view.source = SourceView(**dict(vars(view.source), npc_sources=view.enemies,
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            faith_context=FaithSceneContext('gm:scene', (), (), summon_defeat_disposition=outcome)),
        party=(pc,), npc_defeat_decisions=(MinionDefeatDecision('npc', 'ally', original, True),)))
    return view


def wounded(row):
    request = ProfileWoundRequest('actual:earlier-wound', ProfileNpcType.BRUTE,
        row.snapshot.state.injury, target_id=row.source.actor_id)
    return SummonedNpcWound(row, request, resolve_profile_wound(request)).after


def prepare_attack(view, actor, target, *, negation=False, extra=()):
    source = pc_actor_npc_snapshot(view, actor)
    victim = pc_actor_npc_snapshot(view, target)
    profile = source.definition.attacks[0]
    side, other = pc_actor_side(view, actor), pc_actor_side(view, target)
    clock = CombatRoundState(2, (CombatTurnParticipant(actor, side), CombatTurnParticipant(target, other)),
        side_order=(side, other))
    start = start_combat_turn(CombatTurnStartRequest('actual:attack-turn', clock, actor))
    reserved = reserve_combat_action_slot(CombatActionSlotRequest('actual:attack-slot', start.state,
        actor, CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.STANDARD))
    attack = AttackRequest('actual:attack', TestRequest('actual:attack-test', profile.test_profile), None,
        DamageImpactSpec(profile.damage, victim.state.current_resilience), True, False)
    protection = prepare_protection(ProtectionPreparationRequest('actual:protection', target, attack,
        profile.skill, False, False, victim.state.wields_weapon, victim.state.holds_shield, None, ()))
    kernel = KernelAttackRequest('actual:kernel', target, protection.attack, victim.definition.injury_policy,
        victim.state.injury, False, False, additional_profile_wounds=extra,
        wound_negation_options=(WoundNegationOption('actual:one-negation'),) if negation else (), physical_attack=True)
    request = AttackActionExecutionRequest('actual:execute', reserved.state, actor, target, 1, kernel)
    intent = PcAttackWeaponIntent(request.id, actor, target, profile.skill, None, None, None)
    return request, protection, intent


class NegateOneWound:
    def choose_profile_wound_negation(self, *, request, options):
        return options[0].rule_id


def execute(prepared_attack, *, negate=False, rng=None):
    request, protection, intent = prepared_attack
    count = request.kernel_request.attack.attacker_test.profile.base_dice
    result = execute_attack_action(request, SequenceRandom((1,) * count) if rng is None else rng,
        decisions=NegateOneWound() if negate else None)
    return PcAttackProof(request, protection, result, None, weapon_intent=intent)


class NoRoll:
    called = False
    def randint(self, low, high):
        self.called = True
        raise AssertionError('missing defeat outcome must fail before Attack dice')


class SummonDefeatConsumerTests(TestCase):
    def test_actual_net_on_wounded_wolf_does_not_require_a_death_outcome(self):
        from tests.unit.test_summon_restraints import prepared
        from tests.unit.test_companion_weighted_net import throw
        from towr.domain.condition_models import Condition
        view,actor=prepared(wounded=True)
        after,proof=throw(view,'minion1',actor)
        validate_pc_summon_defeat_source(view,'minion1',proof.request.kernel_request)
        self.assertIsNone(proof.execution.resolution.profile_wound)
        self.assertEqual(after.enemy(actor).state.injury.wounds,1)
        self.assertTrue(after.enemy(actor).state.injury.conditions.has(Condition.BURDENED))

    def test_mandatory_headsman_death_does_not_require_a_competing_scene_outcome(self):
        from tests.unit.test_headsman_wound_lifecycle import HEADSMAN
        from towr.domain.condition_models import Condition
        target=wolf()
        target=replace(target,snapshot=replace(target.snapshot,state=replace(target.snapshot.state,
            injury=replace(target.snapshot.state.injury,
                conditions=target.snapshot.state.injury.conditions.with_condition(Condition.PRONE)))))
        view=components(target)
        request,protection,intent=prepare_attack(view,'npc',target.source.actor_id)
        from towr.domain.test_models import QualityModifier,TestQuality
        attack=replace(protection.source_request.attack,attacker_test=replace(
            protection.source_request.attack.attacker_test,
            quality_modifiers=(QualityModifier(HEADSMAN.rule_id,TestQuality.GRIM),)))
        protection=prepare_protection(replace(protection.source_request,attack=attack))
        request=replace(request,kernel_request=replace(request.kernel_request,
            attack=protection.attack,fixed_character_wound=HEADSMAN))
        validate_pc_summon_defeat_source(view,'npc',request.kernel_request)
        proof=execute((request,protection,intent),rng=SequenceRandom((1,)*12))
        self.assertIs(pc_profile_wound_decision(view,proof).disposition,NpcDefeatDisposition.KILLED)

    def test_summon_against_summon_decision_keeps_the_two_actual_body_ids(self):
        actor, target = wolf(), wounded(wolf('npc'))
        view = components(actor, target, outcome=NpcDefeatDisposition.KNOCKED_OUT)
        attack = prepare_attack(view, actor.source.actor_id, target.source.actor_id)
        validate_pc_summon_defeat_source(view, actor.source.actor_id, attack[0].kernel_request)
        proof = execute(attack)
        self.assertTrue(proof.execution.resolution.target_state.defeated)
        decision = pc_profile_wound_decision(view, proof)
        self.assertEqual(decision, MinionDefeatDecision(actor.source.actor_id, target.source.actor_id,
            NpcDefeatDisposition.KNOCKED_OUT, True))
        self.assertNotEqual(decision.attacker_id, actor.source.summoner_id)
        self.assertNotEqual(decision.target_id, target.source.summoner_id)

    def test_real_defeating_wound_uses_scene_kill_or_knockout_for_both_summon_roles(self):
        for outcome in (NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
            for incoming in (False, True):
                row = wounded(wolf()) if incoming else wolf()
                view = components(row, outcome=outcome)
                actor, target = ('npc', row.source.actor_id) if incoming else (row.source.actor_id, 'npc')
                attack = prepare_attack(view, actor, target)
                validate_pc_summon_defeat_source(view, actor, attack[0].kernel_request)
                proof = execute(attack)
                result = proof.execution.resolution.profile_wound
                with self.subTest(outcome=outcome, incoming=incoming):
                    self.assertTrue(result.state.defeated)
                    self.assertEqual(result.wounds_inflicted, 1)
                    expected = MinionDefeatDecision(actor, target, outcome, True)
                    self.assertEqual(pc_profile_wound_decision(view, proof), expected)
                    self.assertEqual(pc_summon_profile_defeat_decision(view, proof), expected)
                    self.assertIsNot(view.source.party[0].defeat_decision('npc').disposition, outcome)
                    self.assertIsNot(view.source.npc_defeat_decisions[0].disposition, outcome)

    def test_original_pair_preserves_original_decision_and_cannot_use_summon_consumer(self):
        view = components(wolf(), outcome=NpcDefeatDisposition.KNOCKED_OUT)
        proof = execute(prepare_attack(view, 'npc', 'ally'))
        self.assertEqual(pc_profile_wound_decision(view, proof), view.source.npc_defeat_decisions[0])
        with self.assertRaises(ValueError):
            pc_summon_profile_defeat_decision(view, proof)
        # A nearby summon does not require C51 for an unrelated original pair.
        unknown = components(wolf())
        validate_pc_summon_defeat_source(unknown, 'npc', prepare_attack(unknown, 'npc', 'ally')[0].kernel_request)

    def test_missing_scene_outcome_blocks_possibly_defeating_pair_before_rng(self):
        for incoming in (False, True):
            row = wounded(wolf()) if incoming else wolf()
            view = components(row)
            actor, target = ('npc', row.source.actor_id) if incoming else (row.source.actor_id, 'npc')
            attack = prepare_attack(view, actor, target)
            rng = NoRoll()
            with self.subTest(incoming=incoming), self.assertRaisesRegex(ValueError, 'before RNG'):
                validate_pc_summon_defeat_source(view, actor, attack[0].kernel_request)
                execute(attack, rng=rng)
            self.assertFalse(rng.called)

    def test_nondefeating_and_actually_negated_wounds_create_no_new_disposition(self):
        row = wolf()
        view = components(row)
        attack = prepare_attack(view, 'npc', row.source.actor_id)
        validate_pc_summon_defeat_source(view, 'npc', attack[0].kernel_request)
        proof = execute(attack)
        self.assertEqual(proof.execution.resolution.target_state.wounds, 1)
        self.assertFalse(proof.execution.resolution.target_state.defeated)
        self.assertIsNone(pc_profile_wound_decision(view, proof))
        missed = execute(attack, rng=SequenceRandom((10,) * attack[0].kernel_request.attack.attacker_test.profile.base_dice))
        self.assertIsNone(missed.execution.resolution.profile_wound)
        self.assertIsNone(pc_profile_wound_decision(view, missed))
        row = wounded(wolf())
        for outcome in (None, NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
            view = components(row, outcome=outcome)
            # The consumer sees a real negation receipt. This does not claim
            # that an unknown scene could bypass preparation's preflight.
            proof = execute(prepare_attack(view, 'npc', row.source.actor_id, negation=True), negate=True)
            result = proof.execution.resolution.profile_wound
            with self.subTest(outcome=outcome):
                self.assertEqual(result.wounds_inflicted, 0)
                self.assertEqual(result.negated_by_rule_id, 'actual:one-negation')
                self.assertFalse(result.state.defeated)
                self.assertIsNone(pc_profile_wound_decision(view, proof))

    def test_actual_target_acknowledgement_is_pending_only_once_and_keeps_paid_source(self):
        row = wounded(wolf())
        view = components(row, outcome=NpcDefeatDisposition.KNOCKED_OUT)
        proof = execute(prepare_attack(view, 'npc', row.source.actor_id))
        result = proof.execution.resolution
        request = profile_wound_request_for_kernel(proof.request.kernel_request, result)
        current = SummonedNpcWound(row, request, result.profile_wound).after
        after = copy(view)
        after.summons = (current,)
        after.history = (proof,)
        after.pending = result.follow_ups
        after.pending_wound = None
        after.pending_actor_id = row.source.actor_id
        self.assertIs(current.source, row.source)
        self.assertEqual(companion_attack_pending_owner(after), row.source.actor_id)
        change, = result.follow_ups
        ack = PcProfileWoundProof(change, pc_profile_wound_decision(after, proof))
        consumed = copy(after)
        consumed.history = (*after.history, ack)
        consumed.pending = ()
        self.assertIsNone(companion_attack_pending_owner(consumed))
        wrong = copy(after)
        wrong.history = (*after.history, PcProfileWoundProof(replace(change, current_wounds=1), ack.decision))
        self.assertIsNone(companion_attack_pending_owner(wrong))
        duplicate = copy(after)
        duplicate.history = (*after.history, ack, ack)
        self.assertIsNone(companion_attack_pending_owner(duplicate))

    def test_additional_profile_wound_requires_outcome_before_rng(self):
        row = wolf()
        view = components(row)
        attack = prepare_attack(view, 'npc', row.source.actor_id,
            extra=(AdditionalProfileWound('actual:extra-wound', 1),))
        proof = execute(attack)
        self.assertEqual(proof.execution.resolution.profile_wound.wounds_inflicted, 2)
        self.assertTrue(proof.execution.resolution.target_state.defeated)
        with self.assertRaisesRegex(ValueError, 'before RNG'):
            validate_pc_summon_defeat_source(view, 'npc', attack[0].kernel_request)
