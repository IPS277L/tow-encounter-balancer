"""Source-bound White Wolf attacks and Pin and Tear, GM1.1 VII136.

The native owner authenticates the current body, pending consequences and the
same target before reserving slot two. This module certifies the real first
Charge attack; a grant by itself neither reserves nor executes an action.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.action_execution_models import (
    AttackActionExecutionRequest, AttackActionExecutionResult,
)
from towr.domain.attack_models import AttackOutcome, ConditionAfterGiveGroundSpec, DamageImpactSpec
from towr.domain.condition_models import Condition, EffectClassification
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_summon_models import SummonedNpcSource,validate_white_wolf_combat_source
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionKind, CombatActionDeclaration, CombatActionSlotRequest, ManoeuvreKind,
)
from towr.domain.wound_expiry_models import _readmit_children

if TYPE_CHECKING:
    from towr.domain.pc_reinforcement_models import PcReinforcementSource


def _validate_source(source: SummonedNpcSource|PcReinforcementSource) -> None:
    validate_white_wolf_combat_source(source)


def pc_wolf_combat_source(state,actor):
    """Resolve only the actual canonical GM136 intrinsic component."""
    from towr.domain.pc_summon_registry_models import pc_summon
    summoned=pc_summon(state,actor)
    if summoned is not None:
        _validate_source(summoned.source)
        return summoned.source
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.faith_creature_source_models import FullCreatureSource
    from towr.domain.faith_summon_models import WhiteWolfAbilities
    arrived=pc_reinforcement(state,actor)
    if (arrived is None or type(arrived.source.npc) is not FullCreatureSource
            or type(arrived.source.npc.white_wolf_abilities) is not WhiteWolfAbilities):return None
    _validate_source(arrived.source)
    return arrived.source


def pc_wolf_current_body(state,actor):
    """Physical lifetime is owned by its actual Prayer or Miracle bank."""
    source=pc_wolf_combat_source(state,actor)
    if source is None:return None
    if type(source) is SummonedNpcSource:
        from towr.domain.pc_summon_registry_models import pc_summon
        row=pc_summon(state,actor)
        return None if row.vanished else row
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    row=pc_reinforcement(state,actor)
    return None if row.departed else row


def pc_wolf_turn_eligible(state,actor):
    from towr.domain.injury_models import injury_is_defeated
    row=pc_wolf_current_body(state,actor)
    current=state.round_state.round_number
    if type(current) is not int:raise TypeError('White Wolf turn needs its exact actual round number')
    if current<1:raise ValueError('White Wolf turn needs its actual positive round number')
    return (row is not None and not injury_is_defeated(row.snapshot.state.injury)
        and current>=row.source.first_turn_round)


def summoned_wolf_attack_profile(source: SummonedNpcSource|PcReinforcementSource, attack_id: str) -> NpcAttackProfile:
    """Return one of this full creature's two actual natural attacks."""
    _validate_source(source)
    if type(attack_id) is not str:
        raise TypeError('summoned attack requires its exact printed attack ID')
    for profile in source.definition.attacks:
        if profile.id == attack_id:
            return profile
    raise ValueError('White Wolf can select only Clamping Jaws or Rending Claws')


def summoned_wolf_allows_give_ground(source: SummonedNpcSource|PcReinforcementSource, attack_id: str) -> bool:
    profile = summoned_wolf_attack_profile(source, attack_id)
    return profile.id != source.abilities.jaws_attack_id


def summoned_wolf_secondary_effects(
    source: SummonedNpcSource|PcReinforcementSource, attack_id: str,
) -> tuple[ConditionAfterGiveGroundSpec, ...]:
    summoned_wolf_attack_profile(source, attack_id)
    return (ConditionAfterGiveGroundSpec(Condition.BROKEN, source.abilities.fearsome_rule_id,
        EffectClassification.PSYCHOLOGICAL),)


@dataclass(frozen=True, slots=True)
class SummonedPinAndTearGrant:
    """One actual successful Jaws Charge permits Claws against the same target.

    Liveness and Close Range after all consequences are checked by the native
    owner at use time, with its current authoritative injury and placement.
    """
    source: SummonedNpcSource|PcReinforcementSource
    request: AttackActionExecutionRequest
    execution: AttackActionExecutionResult

    def __post_init__(self) -> None:
        _validate_source(self.source)
        if (type(self.request) is not AttackActionExecutionRequest
                or type(self.execution) is not AttackActionExecutionResult):
            raise TypeError('Pin and Tear requires the exact real Attack request and result')
        _readmit_children(self.request)
        _readmit_children(self.execution)
        request, execution = self.request, self.execution
        turn = request.state.active_turn
        if (request.actor_id != self.source.actor_id or request.mount_attacker is not None
                or request.slot_index != 1 or turn is None or turn.actor_id != self.actor_id
                or len(turn.action_slots) != 1 or request.charge_movement is None
                or request.state.round_number < self.source.first_turn_round
                or turn.side is not self.source.initial_snapshot.state.side):
            raise ValueError('Pin and Tear requires this independent wolf first own Charge slot')
        slot = turn.action_slots[0]
        if (slot.grant is not ActionSlotGrant.STANDARD
                or slot.declaration.kind is not CombatActionKind.MANOEUVRE
                or slot.declaration.manoeuvre is not ManoeuvreKind.CHARGE):
            raise ValueError('Pin and Tear requires an actual first standard Charge action')
        spatial = request.charge_movement.source_request.spatial_state
        if spatial.placement_for(request.target_id).side_id == spatial.placement_for(self.actor_id).side_id:
            raise ValueError('Pin and Tear cannot attack an ally')
        kernel = request.kernel_request
        attack = kernel.attack
        jaws = summoned_wolf_attack_profile(self.source, self.source.abilities.jaws_attack_id)
        if (not _same(attack.attacker_test.profile, jaws.test_profile)
                or type(attack.impact_spec) is not DamageImpactSpec
                or not _same(attack.impact_spec.damage, jaws.damage)
                or kernel.can_target_leave_zone
                or execution.resolution.attack.outcome is not AttackOutcome.HIT):
            raise ValueError('Pin and Tear requires a successful actual Clamping Jaws attack')
        expected_fear = summoned_wolf_secondary_effects(self.source, jaws.id)
        if not all(effect in attack.secondary_effects for effect in expected_fear):
            raise ValueError('White Wolf attack must retain its actual Fearsome source')
        from towr.domain._pc_attack_evidence import _canonical_attack
        from towr.rules.attack_action_execution import _complete_attack_action, _validate_attack_action_slot
        _validate_attack_action_slot(request)
        _canonical_attack(attack, execution.resolution.attack)
        if not _same(execution, _complete_attack_action(request, execution.resolution)):
            raise ValueError('Pin and Tear result is detached from its actual first Charge action')

    @property
    def id(self) -> str:
        return self.execution.request_id + ':pin-and-tear'

    @property
    def actor_id(self) -> str:
        return self.source.actor_id

    @property
    def target_id(self) -> str:
        return self.request.target_id

    @property
    def attack_profile(self) -> NpcAttackProfile:
        return summoned_wolf_attack_profile(self.source, self.source.abilities.claws_attack_id)

    @property
    def rule_id(self) -> str:
        return self.source.abilities.pin_and_tear_rule_id

    @property
    def round_number(self) -> int:
        return self.request.state.round_number

    @property
    def first_execution(self):
        return self.execution.slot.execution

    @property
    def slot_request_id(self) -> str:
        return f'{self.source.battle_id}:r{self.round_number}:{self.actor_id}:attack2:reserve'


def validate_summoned_pin_and_tear_attack(
    grant: SummonedPinAndTearGrant, request: AttackActionExecutionRequest,
) -> None:
    """The paid second action is Claws, without the first Charge's bonus."""
    from towr.domain.pc_natural_combat_models import NaturalPinAndTearGrant
    if type(grant) not in (SummonedPinAndTearGrant,NaturalPinAndTearGrant):
        raise TypeError('Pin and Tear Attack requires its exact source-bound grant')
    replace(grant)
    attack = request.kernel_request.attack
    profile = grant.attack_profile
    from towr.rules.charge_action_execution import CHARGE_MELEE_BONUS_RULE_ID
    if (request.actor_id != grant.actor_id or request.target_id != grant.target_id
            or request.slot_index != 2 or request.state.round_number != grant.round_number
            or request.charge_movement is not None or request.mount_attacker is not None
            or not attack.is_close_range or not _same(attack.attacker_test.profile, profile.test_profile)
            or type(attack.impact_spec) is not DamageImpactSpec
            or not _same(attack.impact_spec.damage, profile.damage)
            or any(mod.rule_id == CHARGE_MELEE_BONUS_RULE_ID for mod in attack.attacker_test.dice_modifiers)):
        raise ValueError('Pin and Tear permits only its actual same-target Rending Claws Attack without Charge')


def build_pc_summon_extra_attack_slot(state) -> CombatActionSlotRequest | None:
    """Offer one same-target Claws action after the actual first Charge settles."""
    turn = state.round_state.active_turn
    if (turn is None or len(turn.action_slots) != 1 or not turn.action_slots[0].executed
            or turn.action_slots[0].declaration.kind is not CombatActionKind.MANOEUVRE
            or turn.action_slots[0].declaration.manoeuvre is not ManoeuvreKind.CHARGE):
        return None
    summoned = pc_wolf_current_body(state, turn.actor_id)
    if (summoned is None or not pc_wolf_turn_eligible(state, turn.actor_id)
            or turn.actor_id in state.exited_npc_ids):
        return None
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        return None
    from towr.domain.pc_melee_result_models import (
        PcAttackProof, pc_melee_action_id, pending_medical_work, expected_ongoing_miscast,
        expected_countercasting_miscast, expected_magic_interruption, expected_pc_aim_consumption,
        pc_melee_unsupported, current_warped_form, expected_pc_warped_form_activation,
    )
    if (pending_medical_work(state) is not None or expected_ongoing_miscast(state) is not None
            or expected_countercasting_miscast(state) is not None or expected_magic_interruption(state) is not None
            or expected_pc_aim_consumption(state) is not None or pc_melee_unsupported(state) is not None
            or current_warped_form(state) is not None or expected_pc_warped_form_activation(state) is not None):
        return None
    if summoned.snapshot.state.injury.conditions.has(Condition.DEFENCELESS):
        return None
    receipt = turn.action_slots[0].execution
    first = next((proof for proof in reversed(state.history)
        if type(proof) is PcAttackProof and proof.execution.slot.execution == receipt), None)
    if first is None:
        raise ValueError('Pin and Tear lacks the actual first Charge Attack in its journal')
    if (first.request.actor_id != summoned.source.actor_id or first.execution.slot_index != 1
            or receipt.round_number != state.round_state.round_number):
        raise ValueError('Pin and Tear first Attack belongs to another actor, slot or round')
    if first.request.charge_movement is None or first.execution.resolution.attack.outcome is not AttackOutcome.HIT:
        return None
    jaws = summoned_wolf_attack_profile(summoned.source, summoned.source.abilities.jaws_attack_id)
    impact = first.request.kernel_request.attack.impact_spec
    if type(impact) is not DamageImpactSpec or impact.damage != jaws.damage:
        return None  # An ordinary Claws Charge has no Pin and Tear continuation.
    target = first.request.target_id
    from towr.domain.pc_actor_models import pc_actor_side, pc_opponent_ids
    if (target in state.exited_npc_ids or pc_actor_side(state, target) is pc_actor_side(state, turn.actor_id)
            or target not in pc_opponent_ids(state, turn.actor_id)):
        return None
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if state.battlefield is None or battlefield_range(state.battlefield, turn.actor_id, target) is not RangedWeaponRange.CLOSE:
        return None
    grant = SummonedPinAndTearGrant(summoned.source, first.request, first.execution)
    identifier = pc_melee_action_id(state, turn.actor_id) + ':attack2:reserve'
    return CombatActionSlotRequest(identifier, state.round_state, turn.actor_id,
        CombatActionDeclaration(CombatActionKind.ATTACK), ActionSlotGrant.ABILITY,
        grant.rule_id, pin_and_tear=grant)
