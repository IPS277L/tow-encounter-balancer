"""Real K1 attacks for the full paid GM136 White Wolf, without native frames."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_prayer_conditions import source
from towr.domain.action_execution_models import AttackActionExecutionRequest
from towr.domain.attack_models import AttackOutcome, AttackRequest, DamageImpactSpec, ResilienceProfile
from towr.domain.charge_models import ChargeMovementRequest
from towr.domain.condition_models import (
    Condition, ConditionState, EffectClassification, EffectImmunity, StaggerChoice,
)
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_action_models import FaithPrayerActionRequest, execute_faith_prayer, faith_prayer_declaration
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_summon_models import SummonedNpcSource
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.pc_summoned_attack_models import (
    SummonedPinAndTearGrant, summoned_wolf_attack_profile,
    summoned_wolf_allows_give_ground, summoned_wolf_secondary_effects,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import (
    ConditionAfterGiveGroundRequest, GiveGroundRequest, KernelAttackRequest, TargetInjuryPolicy,
)
from towr.domain.spatial_models import SpatialBattleState, SpatialEntityPlacement, ZoneConnection, ZoneGraph
from towr.domain.test_models import DiceModifier, TestRequest
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlot, CombatActionSlotRequest,
    CombatRoundState, CombatSide, CombatTurnParticipant, CombatTurnStartRequest, ManoeuvreKind,
)
from towr.rules.attack_action_execution import execute_attack_action
from towr.rules.charge_action_execution import execute_charge_movement
from towr.rules.condition_effect_resolution import resolve_condition_after_give_ground
from towr.rules.kernel import resolve_kernel_attack
from towr.rules.turn_resolution import reserve_combat_action_slot, start_combat_turn


class GiveGround:
    def choose_repeated_stagger(self, **kwargs):
        return StaggerChoice.GIVE_GROUND


def wolf(summoner='pc'):
    if summoner == 'ally':
        # A fresh paid allied action, sharing only acquisition definitions with
        # the PC fixture; its actor, clock, activation and receipt are its own.
        template = source(PrayerId.HOWL_OF_THE_WOLF)
        ledger = replace(template.observance, source=replace(template.observance.source, actor_id='ally'))
        participants = template.payment.round_state.participants
        start = start_combat_turn(CombatTurnStartRequest('ally:turn',
            CombatRoundState(1, participants, completed_turn_entity_ids=('pc',)), 'ally'))
        clock = reserve_combat_action_slot(CombatActionSlotRequest('ally:reserve', start.state, 'ally',
            faith_prayer_declaration(PrayerId.HOWL_OF_THE_WOLF), ActionSlotGrant.STANDARD)).state
        activation = replace(template.activation, actor_id='ally', target_ids=('ally',),
            instance_id='instance:ally', activation_turn_id=start.request_id, activation_action_id='ally:prayer',
            source=ledger.miracles.access)
        payment = execute_faith_prayer(FaithPrayerActionRequest('ally:prayer', ledger, clock, start,
            ConditionState(), 1, activation, ()))
        return SummonedNpcSource(PaidPrayerEffectSource(payment, ledger, template.activation_battlefield))
    completed = ('pc', 'ally') if summoner == 'npc' else ()
    return SummonedNpcSource(source(PrayerId.HOWL_OF_THE_WOLF, actor=summoner, completed=completed))


def attack_kernel(creature, attack_id='clamping_jaws', *, target_id='target',
        staggered=False, immunities=(), charge=False):
    profile = summoned_wolf_attack_profile(creature, attack_id)
    conditions = ConditionState(frozenset((Condition.STAGGERED,))) if staggered else ConditionState()
    attack = AttackRequest('wolf:attack', TestRequest('wolf:test', profile.test_profile,
        dice_modifiers=(DiceModifier('RULE-COMBAT-009:charge-melee-bonus', 1),) if charge else ()),
        None, DamageImpactSpec(profile.damage, ResilienceProfile(20)), True, False,
        secondary_effects=summoned_wolf_secondary_effects(creature, attack_id))
    return KernelAttackRequest('wolf:kernel', target_id, attack, TargetInjuryPolicy.BRUTE,
        ProfileInjuryState(0, 2, conditions), summoned_wolf_allows_give_ground(creature, attack_id),
        False, target_effect_immunities=immunities, physical_attack=True)


def first_attack(creature=None, *, attack_id='clamping_jaws', is_charge=True,
        rolls=(1, 10, 10, 10), target_in_clock=True):
    creature = wolf() if creature is None else creature
    side = creature.initial_snapshot.state.side
    target_side = CombatSide.OPPOSITION if side is CombatSide.PLAYERS_AND_ALLIES else CombatSide.PLAYERS_AND_ALLIES
    clock_enemy = 'target' if target_in_clock else 'other:scheduled-enemy'
    participants = (CombatTurnParticipant(creature.actor_id, side), CombatTurnParticipant(clock_enemy, target_side))
    if side is CombatSide.OPPOSITION:
        participants = tuple(reversed(participants))
    initial = CombatRoundState(2, participants,
        completed_turn_entity_ids=(clock_enemy,) if side is CombatSide.OPPOSITION else ())
    active = start_combat_turn(CombatTurnStartRequest('wolf:turn', initial, creature.actor_id)).state
    declaration = (CombatActionDeclaration(CombatActionKind.MANOEUVRE, manoeuvre=ManoeuvreKind.CHARGE)
        if is_charge else CombatActionDeclaration(CombatActionKind.ATTACK))
    reserved = reserve_combat_action_slot(CombatActionSlotRequest('wolf:reserve', active,
        creature.actor_id, declaration, ActionSlotGrant.STANDARD)).state
    phase = None
    if is_charge:
        spatial = SpatialBattleState(ZoneGraph(('a', 'b'), (ZoneConnection('a', 'b'),)),
            (SpatialEntityPlacement(creature.actor_id, side.value, 'a'),
             SpatialEntityPlacement('target', target_side.value, 'b')), round_number=2)
        phase = execute_charge_movement(ChargeMovementRequest('wolf:charge', reserved, spatial,
            creature.actor_id, 'target', 1, creature.profile.speed, ConditionState(),
            RangedWeaponRange.MEDIUM, False), SequenceRandom(()))
    request = AttackActionExecutionRequest('wolf:execute', reserved, creature.actor_id, 'target', 1,
        attack_kernel(creature, attack_id, charge=is_charge), charge_movement=phase)
    execution = execute_attack_action(request, SequenceRandom(rolls))
    return creature, request, execution


class SummonedAttackMechanicsTests(TestCase):
    def test_new_target_body_does_not_need_a_turn_in_the_current_clock(self):
        for summoner in ('pc', 'npc'):
            creature, request, execution = first_attack(wolf(summoner), target_in_clock=False)
            self.assertNotIn('target', tuple(row.entity_id for row in request.state.participants))
            grant = SummonedPinAndTearGrant(creature, request, execution)
            reserved = reserve_combat_action_slot(CombatActionSlotRequest(grant.slot_request_id,
                execution.state, grant.actor_id, CombatActionDeclaration(CombatActionKind.ATTACK),
                ActionSlotGrant.ABILITY, grant.rule_id, pin_and_tear=grant))
            self.assertEqual(reserved.slot.pin_and_tear.target_id, 'target')
            self.assertNotIn('target', tuple(row.entity_id for row in reserved.state.participants))

    def test_typed_grant_reserves_and_executes_exactly_one_same_target_claws_action(self):
        creature, first, execution = first_attack()
        grant = SummonedPinAndTearGrant(creature, first, execution)
        request = CombatActionSlotRequest(grant.slot_request_id, execution.state, grant.actor_id,
            CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.ABILITY,
            grant.rule_id, pin_and_tear=grant)
        reserved = reserve_combat_action_slot(request)
        self.assertEqual(reserved.slot.index, 2)
        self.assertIs(reserved.slot.pin_and_tear, grant)
        kernel = replace(attack_kernel(creature, 'rending_claws'), target_state=execution.resolution.target_state)
        second = AttackActionExecutionRequest('wolf:execute:claws', reserved.state, grant.actor_id,
            grant.target_id, 2, kernel)
        after = execute_attack_action(second, SequenceRandom((1, 10, 10)), decisions=GiveGround())
        self.assertEqual(after.target_id, execution.target_id)
        self.assertEqual(after.resolution.attack.attacker_test.trace.rolled_dice, 3)
        self.assertEqual(execution.resolution.attack.attacker_test.trace.rolled_dice, 4)
        self.assertEqual(len(after.state.active_turn.action_slots), 2)
        self.assertEqual(after.slot.pin_and_tear, grant)
        with self.assertRaises(ValueError):
            replace(request, state=after.state)
        with self.assertRaises(ValueError):
            execute_attack_action(replace(second, state=after.state), SequenceRandom(()))
        with self.assertRaises(ValueError):
            replace(after, target_id='other')

    def test_typed_reservation_rejects_bare_rule_conflicting_grants_and_foreign_reservation(self):
        creature, first, execution = first_attack()
        grant = SummonedPinAndTearGrant(creature, first, execution)
        request = CombatActionSlotRequest(grant.slot_request_id, execution.state, grant.actor_id,
            CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.ABILITY,
            grant.rule_id, pin_and_tear=grant)
        for fields in ({'id': 'foreign'}, {'actor_id': 'target'}, {'pin_and_tear': None},
                {'grant': ActionSlotGrant.FATE}, {'rapid_reload': True},
                {'declaration': CombatActionDeclaration(CombatActionKind.RECOVER)}):
            with self.subTest(fields=fields), self.assertRaises((TypeError, ValueError)):
                replace(request, **fields)
        with self.assertRaises(ValueError):
            CombatActionSlot(2, request.declaration, request.grant, request.grant_rule_id)
        with self.assertRaises(ValueError):
            CombatActionSlot(1, request.declaration, request.grant, request.grant_rule_id, pin_and_tear=grant)

    def test_second_attack_cannot_change_target_natural_attack_or_inherit_charge(self):
        creature, first, execution = first_attack()
        grant = SummonedPinAndTearGrant(creature, first, execution)
        reserved = reserve_combat_action_slot(CombatActionSlotRequest(grant.slot_request_id, execution.state,
            grant.actor_id, CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.ABILITY,
            grant.rule_id, pin_and_tear=grant))
        request = AttackActionExecutionRequest('wolf:claws', reserved.state, grant.actor_id, grant.target_id, 2,
            attack_kernel(creature, 'rending_claws'))
        for kernel in (attack_kernel(creature), attack_kernel(creature, 'rending_claws', charge=True),
                attack_kernel(creature, 'rending_claws', target_id='other')):
            with self.subTest(kernel=kernel), self.assertRaises(ValueError):
                replace(request, target_id=kernel.target_id, kernel_request=kernel)
        with self.assertRaises(ValueError):
            replace(request, charge_movement=first.charge_movement)

    def test_jaws_ban_and_claws_fearsome_use_real_separate_k1_attacks(self):
        creature = wolf()
        for attack_id, damage, can_give_ground in (('clamping_jaws', 5, False), ('rending_claws', 6, True)):
            with self.subTest(attack_id=attack_id):
                profile = summoned_wolf_attack_profile(creature, attack_id)
                self.assertEqual((profile.test_profile.dice, profile.test_profile.threshold, profile.damage.base),
                    (3, 4, damage))
                self.assertIsNone(profile.hands)
                self.assertEqual(summoned_wolf_allows_give_ground(creature, attack_id), can_give_ground)
                request = attack_kernel(creature, attack_id, staggered=can_give_ground)
                result = resolve_kernel_attack(request, SequenceRandom((1, 10, 10)),
                    decisions=GiveGround() if can_give_ground else None)
                self.assertIs(result.attack.outcome, AttackOutcome.HIT)
                self.assertFalse(result.target_state.conditions.has(Condition.BROKEN))
                if can_give_ground:
                    self.assertIs(type(result.follow_ups[0]), GiveGroundRequest)
                    self.assertIs(type(result.follow_ups[1]), ConditionAfterGiveGroundRequest)
                    application = resolve_condition_after_give_ground(result.follow_ups[1], result.target_state)
                    self.assertTrue(application.state.conditions.has(Condition.BROKEN))
                    self.assertEqual(application.application.source_rule_id, creature.abilities.fearsome_rule_id)
                else:
                    self.assertEqual(result.follow_ups, ())

    def test_fearsome_keeps_actual_psychological_immunity_and_is_not_on_hit(self):
        creature = wolf()
        immunity = EffectImmunity(EffectClassification.PSYCHOLOGICAL, 'actual:undead-immunity')
        for staggered in (False, True):
            request = attack_kernel(creature, 'rending_claws', staggered=staggered, immunities=(immunity,))
            result = resolve_kernel_attack(request, SequenceRandom((1, 10, 10)),
                decisions=GiveGround() if staggered else None)
            if staggered:
                effect = result.follow_ups[1]
                application = resolve_condition_after_give_ground(effect, result.target_state)
                self.assertTrue(application.application.blocked)
                self.assertFalse(application.state.conditions.has(Condition.BROKEN))
                self.assertEqual(application.application.blocked_by_rule_id, immunity.rule_id)
            else:
                self.assertEqual(result.follow_ups, ())
                self.assertFalse(result.target_state.conditions.has(Condition.BROKEN))

    def test_jaws_cannot_give_ground_on_actual_repeated_stagger_and_wound_is_not_fearsome(self):
        creature = wolf()
        class FallProne:
            allowed = ()
            def choose_repeated_stagger(self, *, request, allowed_choices):
                self.allowed = allowed_choices
                return StaggerChoice.FALL_PRONE
        decisions = FallProne()
        repeated = attack_kernel(creature, staggered=True)
        result = resolve_kernel_attack(repeated, SequenceRandom((1, 10, 10)), decisions=decisions)
        self.assertNotIn(StaggerChoice.GIVE_GROUND, decisions.allowed)
        self.assertTrue(result.target_state.conditions.has(Condition.PRONE))
        self.assertFalse(result.target_state.conditions.has(Condition.BROKEN))
        self.assertFalse(any(type(row) is GiveGroundRequest for row in result.follow_ups))
        claws = attack_kernel(creature, 'rending_claws')
        wound = resolve_kernel_attack(replace(claws, attack=replace(claws.attack,
            impact_spec=replace(claws.attack.impact_spec, resilience=ResilienceProfile(1)))),
            SequenceRandom((1, 10, 10)))
        self.assertEqual(wound.target_state.wounds, 1)
        self.assertFalse(wound.target_state.conditions.has(Condition.BROKEN))
        self.assertFalse(any(type(row) is ConditionAfterGiveGroundRequest for row in wound.follow_ups))

    def test_real_first_charge_grants_same_target_claws_on_both_sides_without_free_action(self):
        for summoner in ('pc', 'ally', 'npc'):
            with self.subTest(summoner=summoner):
                creature, request, execution = first_attack(wolf(summoner))
                grant = SummonedPinAndTearGrant(creature, request, execution)
                self.assertEqual(grant.actor_id, creature.actor_id)
                self.assertEqual(grant.target_id, 'target')
                self.assertEqual(grant.attack_profile.id, 'rending_claws')
                self.assertEqual(grant.rule_id, creature.abilities.pin_and_tear_rule_id)
                self.assertEqual(grant.id, 'wolf:execute:pin-and-tear')
                self.assertEqual(grant.round_number, 2)
                self.assertEqual(grant.first_execution, execution.slot.execution)
                self.assertEqual(len(execution.state.active_turn.action_slots), 1)
                self.assertIs(execution.state.active_turn.action_slots[0].grant, ActionSlotGrant.STANDARD)

    def test_plain_attack_miss_and_claws_charge_do_not_grant_pin_and_tear(self):
        for options in ({'is_charge': False}, {'rolls': (10, 10, 10, 10)}, {'attack_id': 'rending_claws'}):
            with self.subTest(options=options):
                creature, request, execution = first_attack(**options)
                with self.assertRaises(ValueError):
                    SummonedPinAndTearGrant(creature, request, execution)

    def test_grant_rejects_foreign_action_target_source_and_forged_hit_witness(self):
        creature, request, execution = first_attack()
        for field in ('request_id', 'target_id'):
            with self.assertRaises(ValueError):
                SummonedPinAndTearGrant(creature, request, replace(execution, **{field: 'foreign'}))
        with self.assertRaises(ValueError):
            SummonedPinAndTearGrant(wolf('npc'), request, execution)
        forged = deepcopy(execution)
        object.__setattr__(forged.resolution.attack, 'success_margin', 99)
        with self.assertRaises(ValueError):
            SummonedPinAndTearGrant(creature, request, forged)
        forged = deepcopy(creature)
        object.__setattr__(forged.profile, 'strength', 99)
        with self.assertRaises((TypeError, ValueError)):
            summoned_wolf_attack_profile(forged, 'clamping_jaws')
        for bad in ('wolf_hammer', None):
            with self.assertRaises((TypeError, ValueError)):
                summoned_wolf_attack_profile(creature, bad)
