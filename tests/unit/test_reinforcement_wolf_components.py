"""Actual Miracle births and pure K1 Wolf components, without native after-frames."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.unit.test_summoned_attack_mechanics import GiveGround, attack_kernel, first_attack, wolf
from towr.domain.action_execution_models import AttackActionExecutionRequest
from towr.domain.attack_models import AttackOutcome
from towr.domain.condition_models import Condition, ConditionState, EffectClassification, EffectImmunity
from towr.domain.faith_summon_models import (
    validate_white_wolf_combat_source, white_wolf_wound_application,
)
from towr.domain.injury_models import ProfileNpcType, ProfileWoundRequest
from towr.domain.pc_melee_result_models import PcMeleeStep, prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_summon_registry_models import pc_summon
from towr.domain.pc_summon_tactics_models import summon_test_request
from towr.domain.pc_summoned_attack_models import (
    SummonedPinAndTearGrant, pc_wolf_combat_source, pc_wolf_current_body,
    pc_wolf_turn_eligible, summoned_wolf_attack_profile, summoned_wolf_allows_give_ground,
)
from towr.domain.resolution_models import ConditionAfterGiveGroundRequest, GiveGroundRequest
from towr.domain.test_models import Skill
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest,
)
from towr.rules.attack_action_execution import execute_attack_action
from towr.rules.condition_effect_resolution import resolve_condition_after_give_ground
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.kernel import resolve_kernel_attack
from towr.rules.turn_resolution import reserve_combat_action_slot


class ReinforcementWolfComponentTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = prepare_pc_melee_state(reinforcement_source())
        cls.birth = build_pc_miracle(cls.before, 'pc', 'gm:reinforcements')
        cls.state = PcMeleeStep(cls.before, cls.birth).state
        cls.row, cls.other = cls.state.reinforcements
        cls.creature = cls.row.source

    def test_actual_miracle_source_exposes_component_without_legacy_prayer_or_early_turn(self):
        actor = self.creature.actor_id
        self.assertIs(pc_wolf_combat_source(self.state, actor), self.creature)
        self.assertIs(pc_wolf_current_body(self.state, actor), self.row)
        self.assertIs(self.creature.proof, self.birth)
        self.assertFalse(hasattr(self.creature, 'prayer'))
        self.assertIsNone(pc_summon(self.state, actor))
        self.assertEqual(self.creature.first_turn_round, 2)
        self.assertFalse(pc_wolf_turn_eligible(self.state, actor))
        self.assertIsNone(pc_wolf_combat_source(self.before, actor))
        self.assertIsNone(pc_wolf_combat_source(self.state, self.other.source.actor_id))
        with self.assertRaises((TypeError, ValueError)):
            summoned_wolf_attack_profile(self.other.source, 'clamping_jaws')

    def test_all_sixteen_skill_sources_match_the_printed_full_wolf(self):
        legacy = wolf().profile
        self.assertEqual(len(tuple(Skill)), 16)
        for skill in Skill:
            with self.subTest(skill=skill):
                self.assertEqual(self.creature.profile.characteristic_for_skill(skill),
                    legacy.characteristic_for_skill(skill))
                self.assertEqual(self.creature.profile.skill_rating(skill), legacy.skill_rating(skill))
                if legacy.characteristic_for_skill(skill) == 0:
                    with self.assertRaises(ValueError):
                        summon_test_request(self.state, self.creature.actor_id, 'actual:' + skill.value, skill)
                    continue
                test = summon_test_request(self.state, self.creature.actor_id, 'actual:' + skill.value, skill)
                self.assertEqual((test.profile.dice, test.profile.threshold),
                    (legacy.characteristic_for_skill(skill), legacy.skill_rating(skill)))

    def test_canonical_source_rejects_mutated_full_body_and_foreign_variant(self):
        forged = deepcopy(self.creature)
        object.__setattr__(forged.npc, 'speed', None)
        with self.assertRaises((TypeError, ValueError)):
            validate_white_wolf_combat_source(forged)
        with self.assertRaises((TypeError, ValueError)):
            validate_white_wolf_combat_source(self.other.source)

    def test_real_jaws_and_claws_retain_give_ground_and_fearsome_sources(self):
        for attack_id, damage, can_give_ground in (('clamping_jaws', 5, False), ('rending_claws', 6, True)):
            with self.subTest(attack_id=attack_id):
                profile = summoned_wolf_attack_profile(self.creature, attack_id)
                self.assertEqual((profile.test_profile.dice, profile.test_profile.threshold, profile.damage.base), (3, 4, damage))
                self.assertIsNone(profile.hands)
                self.assertIs(summoned_wolf_allows_give_ground(self.creature, attack_id), can_give_ground)
                request = attack_kernel(self.creature, attack_id, staggered=can_give_ground)
                result = resolve_kernel_attack(request, SequenceRandom((1, 10, 10)),
                    decisions=GiveGround() if can_give_ground else None)
                self.assertIs(result.attack.outcome, AttackOutcome.HIT)
                self.assertFalse(result.target_state.conditions.has(Condition.BROKEN))
                if can_give_ground:
                    self.assertIs(type(result.follow_ups[0]), GiveGroundRequest)
                    self.assertIs(type(result.follow_ups[1]), ConditionAfterGiveGroundRequest)
                    application = resolve_condition_after_give_ground(result.follow_ups[1], result.target_state)
                    self.assertTrue(application.state.conditions.has(Condition.BROKEN))
                    self.assertEqual(application.application.source_rule_id, self.creature.abilities.fearsome_rule_id)
                else:
                    self.assertEqual(result.follow_ups, ())

    def test_fearsome_respects_actual_psychological_immunity(self):
        immunity = EffectImmunity(EffectClassification.PSYCHOLOGICAL, 'actual:undead-immunity')
        request = attack_kernel(self.creature, 'rending_claws', staggered=True, immunities=(immunity,))
        result = resolve_kernel_attack(request, SequenceRandom((1, 10, 10)), decisions=GiveGround())
        application = resolve_condition_after_give_ground(result.follow_ups[1], result.target_state)
        self.assertTrue(application.application.blocked)
        self.assertEqual(application.application.blocked_by_rule_id, immunity.rule_id)
        self.assertFalse(application.state.conditions.has(Condition.BROKEN))

    def test_real_charge_grants_exactly_one_same_target_claws_without_charge_bonus(self):
        creature, first, execution = first_attack(self.creature)
        grant = SummonedPinAndTearGrant(creature, first, execution)
        self.assertIs(grant.source, self.creature)
        self.assertTrue(grant.slot_request_id.startswith(self.creature.battle_id + ':r2:'))
        request = CombatActionSlotRequest(grant.slot_request_id, execution.state, grant.actor_id,
            CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.ABILITY,
            grant.rule_id, pin_and_tear=grant)
        reserved = reserve_combat_action_slot(request)
        kernel = replace(attack_kernel(creature, 'rending_claws'), target_state=execution.resolution.target_state)
        second = AttackActionExecutionRequest('actual:claws', reserved.state, grant.actor_id, grant.target_id, 2, kernel)
        after = execute_attack_action(second, SequenceRandom((1, 10, 10)), decisions=GiveGround())
        self.assertEqual(after.target_id, execution.target_id)
        self.assertEqual(execution.resolution.attack.attacker_test.trace.rolled_dice, 4)
        self.assertEqual(after.resolution.attack.attacker_test.trace.rolled_dice, 3)
        self.assertEqual(len(after.state.active_turn.action_slots), 2)
        with self.assertRaises(ValueError):
            replace(request, state=after.state)
        for bad_kernel in (attack_kernel(creature), attack_kernel(creature, 'rending_claws', charge=True),
                attack_kernel(creature, 'rending_claws', target_id='other')):
            with self.subTest(kernel=bad_kernel), self.assertRaises(ValueError):
                replace(second, target_id=bad_kernel.target_id, kernel_request=bad_kernel)

    def test_grant_rejects_miss_noncharge_claws_and_foreign_source(self):
        for fields in ({'rolls': (10, 10, 10, 10)}, {'is_charge': False}, {'attack_id': 'rending_claws'}):
            with self.subTest(fields=fields):
                creature, request, execution = first_attack(self.creature, **fields)
                with self.assertRaises(ValueError):
                    SummonedPinAndTearGrant(creature, request, execution)
        creature, request, execution = first_attack(self.creature)
        with self.assertRaises((TypeError, ValueError)):
            SummonedPinAndTearGrant(self.other.source, request, execution)

    def test_actual_w1_adds_drained_only_once_and_preserves_independent_conditions(self):
        injury = replace(self.row.snapshot.state.injury,
            conditions=ConditionState(frozenset((Condition.PRONE,))))
        request = ProfileWoundRequest('actual:w1', ProfileNpcType.BRUTE, injury, target_id=self.creature.actor_id)
        result = resolve_profile_wound(request)
        application = white_wolf_wound_application(self.creature, request, result)
        self.assertEqual(result.state.wounds, 1)
        self.assertEqual(application.state, ConditionState(frozenset((Condition.PRONE, Condition.DRAINED))))
        second_request = ProfileWoundRequest('actual:w2', ProfileNpcType.BRUTE,
            replace(result.state, conditions=application.state), target_id=self.creature.actor_id)
        second = resolve_profile_wound(second_request)
        self.assertTrue(second.state.defeated)
        self.assertIsNone(white_wolf_wound_application(self.creature, second_request, second))
        for bad_request, bad_result in ((replace(request, target_id='foreign'), result),
                (request, replace(result, request_id='foreign'))):
            with self.subTest(request=bad_request), self.assertRaises(ValueError):
                white_wolf_wound_application(self.creature, bad_request, bad_result)
