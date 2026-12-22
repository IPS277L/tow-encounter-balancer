from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.charge_models import ChargeMovementResult
    from towr.domain.pc_companion_models import PcMountCompanionState
    from towr.domain.dispeller_countercasting_models import DispellerCountercastingResult, DispellerCountercastingProjection
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeExecutionResult
    from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
    from towr.domain.pc_smash_models import PcSmashOpposition

from towr.domain.magic_models import (
    CastingDecisionRequest,
    CastingDecisionResult,
    CastingTestRequest,
    CastingTestResult,
    MiscastPreparationRequest,
    MiscastPreparationResult,
    MiscastPoolIncreaseRequest,
    MiscastPoolIncreaseSourceKind,
    MiscastPoolOutcome,
    MiscastPoolResolutionResult,
    WizardMagicState,
)
from towr.domain.resolution_models import KernelAttackRequest, ResolutionResult
from towr.domain.turn_models import (
    ActionExecutionReceipt,
    CombatActionKind,
    CombatActionSlot,
    CombatRoundState,
    ImproviseKind,
)


@dataclass(frozen=True, slots=True)
class AttackActionExecutionRequest:
    id: str
    state: CombatRoundState
    actor_id: str
    target_id: str
    slot_index: int
    kernel_request: KernelAttackRequest
    charge_movement: ChargeMovementResult | None = field(default=None,kw_only=True)
    # The rider owns movement/action slots; a natural strike uses the animal's
    # own Conditions (ADR-0141 C13), readmitted and bound to that same rider.
    mount_attacker: PcMountCompanionState | None = field(default=None,kw_only=True)
    mount_defender: PcMountCompanionState | None = field(default=None,kw_only=True)
    charge_reaction: PcImmediateStrikeExecutionResult | None = field(default=None, kw_only=True)
    charge_rage: PcNpcBloodRageProof | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "attack action execution id")
        if not isinstance(self.state, CombatRoundState):
            raise TypeError("state must be a CombatRoundState")
        _validate_non_empty_string(self.actor_id, "attack action actor_id")
        _validate_non_empty_string(self.target_id, "attack action target_id")
        if not isinstance(self.slot_index, int) or isinstance(
            self.slot_index,
            bool,
        ):
            raise TypeError("slot_index must be an integer")
        if self.slot_index not in (1,2):
            from towr.domain.talent_fight_as_one_models import FightAsOneThirdActionGrant
            clock=self.state if type(self) is AttackActionExecutionRequest else self.previous_state
            turn=clock.active_turn
            if not (self.slot_index==3 and turn is not None and len(turn.action_slots)==3
                    and type(turn.action_slots[2].fight_as_one) is FightAsOneThirdActionGrant):
                raise ValueError('Attack slot3 requires the actual Fight/Crown permission')
        if not isinstance(self.kernel_request, KernelAttackRequest):
            raise TypeError("kernel_request must be a KernelAttackRequest")
        if self.kernel_request.target_id != self.target_id:
            raise ValueError("kernel request belongs to another target")
        from towr.domain.swarm_models import SwarmExterminationImpactSpec
        if (type(self.kernel_request.attack.impact_spec) is SwarmExterminationImpactSpec
                and self.kernel_request.attack.impact_spec.actor_id != self.actor_id):
            raise ValueError('Swarm extermination belongs to another actual contributor')
        movement_target=self.target_id
        if self.mount_defender is not None:
            from towr.domain.pc_companion_models import PcMountCompanionState
            if type(self.mount_defender) is not PcMountCompanionState:
                raise TypeError('mounted defender requires its exact physical Monstrosity source')
            body=replace(self.mount_defender)
            if (body.retained_since_round is not None or body.snapshot.state.actor_id!=self.target_id
                    or body.snapshot.definition.monstrosity is None or body.snapshot.state.injury.defeated
                    or body.snapshot.state.injury!=self.kernel_request.target_state):
                raise ValueError('mounted defender changed its actual target or body')
            movement_target=body.rider_id
        from towr.domain.brawn_impact_models import BrawnDisplacementImpactSpec
        if (type(self.kernel_request.attack.impact_spec) is BrawnDisplacementImpactSpec
                and self.kernel_request.attack.impact_spec.actor_id!=self.actor_id):
            raise ValueError('Brawn displacement belongs to another actual Attack actor')
        from towr.domain.condition_models import Condition
        if self.mount_attacker is not None:
            from towr.domain.pc_companion_models import PcMountCompanionState
            if type(self.mount_attacker) is not PcMountCompanionState:
                raise TypeError('mounted Attack requires its exact physical animal source')
            body=replace(self.mount_attacker)
            animal=body.snapshot
            attack=self.kernel_request.attack
            turn=self.state.active_turn
            if (body.rider_id!=self.actor_id or body.retained_since_round is not None
                    or turn is None or turn.actor_id!=self.actor_id or animal.state.side is not turn.side
                    or animal.state.injury.defeated or any(animal.state.injury.conditions.has(condition)
                        for condition in (Condition.PRONE,Condition.DEFENCELESS))
                    or not attack.is_close_range
                    or attack.attacker_is_staggered is not animal.state.injury.conditions.has(Condition.STAGGERED)):
                raise ValueError('mounted Attack is detached from its rider, animal or Conditions')
        if self.charge_movement is not None:
            from towr.domain.charge_models import ChargeMovementResult,charge_movement_clock_matches
            if type(self.charge_movement) is not ChargeMovementResult:
                raise TypeError('Charge attack requires its exact completed movement phase')
            phase = replace(self.charge_movement)
            if (not phase.attack_allowed or phase.actor_id != self.actor_id
                    or phase.target_id != movement_target or phase.slot_index != self.slot_index
                    or not charge_movement_clock_matches(phase,self.state) or not self.kernel_request.attack.is_close_range):
                raise ValueError('Charge attack is detached from its actual movement, actor, target or slot')
            staggered = phase.conditions.has(Condition.STAGGERED)
            if self.charge_reaction is not None:
                from towr.domain.pc_immediate_attack_models import PcImmediateStrikeExecutionResult
                from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
                from towr.domain.pc_detachment_models import detachment_is_charge_reaction
                if type(self.charge_reaction) is not PcImmediateStrikeExecutionResult:
                    raise TypeError('Charge reaction requires its actual immediate strike result')
                reaction = replace(self.charge_reaction)
                grant = reaction.source_request.decision
                stand_and_shoot=(type(grant) is StandAndShootGrant and grant.charge.id==phase.source_request.id
                    and grant.target_id==self.actor_id and grant.actor_id==movement_target)
                if not stand_and_shoot and not detachment_is_charge_reaction(reaction,phase):
                    raise ValueError('Charge reaction belongs to another actual route or participant')
                staggered = reaction.resolution.target_state.conditions.has(Condition.STAGGERED)
            if self.charge_rage is not None:
                from towr.domain.pc_bestigor_models import PcNpcBloodRageProof
                if type(self.charge_rage) is not PcNpcBloodRageProof:
                    raise TypeError('Charge Rage retains its actual voluntary Staggered source')
                rage=replace(self.charge_rage)
                if (rage.charge_id!=phase.source_request.id or rage.actor_id!=self.actor_id
                        or rage.action_id+':execute'!=self.id or rage.weapon_intent.target_id!=self.target_id
                        or rage.weapon_intent.mount_attack or self.mount_attacker is not None):
                    raise ValueError('Charge Rage belongs to another actual attack')
                staggered=True
            if self.mount_attacker is None and self.kernel_request.attack.attacker_is_staggered is not staggered:
                raise ValueError('Charge attack must retain current Staggered from its movement or reaction')
        elif self.charge_reaction is not None or self.charge_rage is not None:
            raise ValueError('a Charge reaction requires the original completed movement')
        turn = self.state.active_turn
        if turn is not None and self.slot_index <= len(turn.action_slots):
            quick_throw = turn.action_slots[self.slot_index - 1].quick_throw
            if quick_throw is not None and (self.target_id != quick_throw.target_id
                    or self.mount_attacker is not None or self.charge_movement is not None):
                raise ValueError('Quick Throw action2 requires its granted rider or foot Melee target')
            grant = turn.action_slots[self.slot_index - 1].pin_and_tear
            if grant is not None:
                from towr.domain.pc_summoned_attack_models import validate_summoned_pin_and_tear_attack
                validate_summoned_pin_and_tear_attack(grant, self)


@dataclass(frozen=True, slots=True)
class AttackActionExecutionResult:
    request_id: str
    actor_id: str
    target_id: str
    slot_index: int
    previous_state: CombatRoundState
    state: CombatRoundState
    slot: CombatActionSlot
    resolution: ResolutionResult
    applied_rule_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.request_id, "execution request_id")
        _validate_non_empty_string(self.actor_id, "execution actor_id")
        _validate_non_empty_string(self.target_id, "execution target_id")
        if not isinstance(self.slot_index, int) or isinstance(
            self.slot_index,
            bool,
        ):
            raise TypeError("slot_index must be an integer")
        if self.slot_index not in (1,2):
            from towr.domain.talent_fight_as_one_models import FightAsOneThirdActionGrant
            clock=self.state if type(self) is AttackActionExecutionRequest else self.previous_state
            turn=clock.active_turn
            if not (self.slot_index==3 and turn is not None and len(turn.action_slots)==3
                    and type(turn.action_slots[2].fight_as_one) is FightAsOneThirdActionGrant):
                raise ValueError('Attack slot3 requires the actual Fight/Crown permission')
        if not isinstance(self.previous_state, CombatRoundState):
            raise TypeError("previous_state must be a CombatRoundState")
        if not isinstance(self.state, CombatRoundState):
            raise TypeError("state must be a CombatRoundState")
        if not isinstance(self.slot, CombatActionSlot):
            raise TypeError("slot must be a CombatActionSlot")
        if not isinstance(self.resolution, ResolutionResult):
            raise TypeError("resolution must be a ResolutionResult")
        if (self.slot.enduring_strength is not None
                and self.target_id != self.slot.enduring_strength.target_id):
            raise ValueError("Enduring Strength result requires its granted target")
        if self.slot.furious_charge is not None and self.target_id != self.slot.furious_charge.target_id:
            raise ValueError('Furious Charge result requires its granted different target')
        if self.slot.pin_and_tear is not None:
            replace(self.slot)
            replace(self.previous_state)
            replace(self.state)
            if (self.actor_id != self.slot.pin_and_tear.actor_id
                    or self.target_id != self.slot.pin_and_tear.target_id):
                raise ValueError('Pin and Tear result requires its actual same-target attack')
            from towr.rules.charge_action_execution import CHARGE_MELEE_BONUS_RULE_ID
            if CHARGE_MELEE_BONUS_RULE_ID in self.resolution.attack.attacker_test.trace.applied_rule_ids:
                raise ValueError('Pin and Tear second Attack cannot inherit the Charge bonus')
        if self.slot.quick_throw is not None:
            replace(self.slot)
            if self.target_id != self.slot.quick_throw.target_id or self.actor_id != self.slot.quick_throw.actor_id:
                raise ValueError('Quick Throw result changed its actual actor or target')
        if self.slot.fight_as_one is not None:
            replace(self.slot);replace(self.previous_state);replace(self.state)
            grant=self.slot.fight_as_one
            if self.target_id!=grant.target_id or self.actor_id!=grant.actor_id:
                raise ValueError('Fight As One result changed its actual granted natural Attack target')
        if self.slot.duellist_blades is not None:
            replace(self.slot)
            replace(self.previous_state)
            replace(self.state)
            if type(self.target_id) is not str:
                raise TypeError('Duellist result requires its exact target ID')
            if self.target_id != self.slot.duellist_blades.target_id:
                raise ValueError('Duellist result requires its granted target')
        if self.slot.crown_of_antlers is not None:
            replace(self.slot)
            if self.previous_state.active_turn is not None:
                replace(self.previous_state.active_turn)
            if self.state.active_turn is not None:
                replace(self.state.active_turn)
            replace(self.previous_state)
            replace(self.state)
            if type(self.target_id) is not str:
                raise TypeError('Crown result requires its exact target ID')
            if self.target_id != self.slot.crown_of_antlers.target_id:
                raise ValueError('Crown result requires its granted same target')
        rule_ids = _validate_execution_transition(
            request_id=self.request_id,
            actor_id=self.actor_id,
            slot_index=self.slot_index,
            previous_state=self.previous_state,
            state=self.state,
            slot=self.slot,
            source_request_id=self.resolution.request_id,
            result_request_id=self.resolution.request_id,
            expected_executor_rule_id=(
                "RULE-COMBAT-004:attack-action-execution"
            ),
            applied_rule_ids=self.applied_rule_ids,
        )
        object.__setattr__(self, "applied_rule_ids", rule_ids)


@dataclass(frozen=True, slots=True)
class SkippedCastingTestAfterActionRequest:
    id: str
    caster_id: str
    action: ActionExecutionReceipt
    state: WizardMagicState
    wizard_level: int
    consumed_action_execution_ids: tuple[str, ...] = ()
    rule_id: str = "RULE-MAGIC-004:skipped-casting-test"

    def __post_init__(self) -> None:
        _validate_non_empty_string(
            self.id,
            "skipped Casting Test request id",
        )
        _validate_non_empty_string(self.caster_id, "caster_id")
        if not isinstance(self.action, ActionExecutionReceipt):
            raise TypeError("action must be an ActionExecutionReceipt")
        if self.action.actor_id != self.caster_id:
            raise ValueError("completed action belongs to another actor")
        declaration = self.action.declaration
        if (
            declaration.kind is CombatActionKind.IMPROVISE
            and declaration.improvise_kind is ImproviseKind.SPELL
        ):
            raise ValueError(
                "a completed Casting Test is not a skipped Casting Test"
            )
        if not isinstance(self.state, WizardMagicState):
            raise TypeError("state must be a WizardMagicState")
        if self.state.casting_lore_id is None:
            raise ValueError("skipped Casting Test requires active casting")
        _validate_non_negative_int(self.wizard_level, "wizard_level")
        consumed = _validate_execution_ids(
            self.consumed_action_execution_ids,
        )
        if self.action.id in consumed:
            raise ValueError("completed action was already consumed")
        object.__setattr__(self, "consumed_action_execution_ids", consumed)
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class SkippedCastingTestAfterActionResult:
    request_id: str
    caster_id: str
    action: ActionExecutionReceipt
    source: MiscastPoolIncreaseRequest
    miscast_pool: MiscastPoolResolutionResult
    state: WizardMagicState
    previous_consumed_action_execution_ids: tuple[str, ...]
    consumed_action_execution_ids: tuple[str, ...]
    applied_rule_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.request_id, "skipped request_id")
        _validate_non_empty_string(self.caster_id, "caster_id")
        if not isinstance(self.action, ActionExecutionReceipt):
            raise TypeError("action must be an ActionExecutionReceipt")
        if self.action.actor_id != self.caster_id:
            raise ValueError("completed action belongs to another actor")
        declaration = self.action.declaration
        if (
            declaration.kind is CombatActionKind.IMPROVISE
            and declaration.improvise_kind is ImproviseKind.SPELL
        ):
            raise ValueError(
                "a completed Casting Test is not a skipped Casting Test"
            )
        if not isinstance(self.source, MiscastPoolIncreaseRequest):
            raise TypeError("source must be a MiscastPoolIncreaseRequest")
        if self.source.target_id != self.caster_id:
            raise ValueError("Miscast Pool increase targets another actor")
        if self.source.amount != 1:
            raise ValueError("one skipped Casting Test adds exactly one die")
        if self.source.source_kind is not MiscastPoolIncreaseSourceKind.ACTION:
            raise ValueError("skipped Casting Test must reference an action")
        if self.source.source_id != self.action.id:
            raise ValueError("Miscast Pool increase references another action")
        if not isinstance(
            self.miscast_pool,
            MiscastPoolResolutionResult,
        ):
            raise TypeError(
                "miscast_pool must be a MiscastPoolResolutionResult"
            )
        if self.miscast_pool.target_id != self.caster_id:
            raise ValueError("Miscast Pool result belongs to another actor")
        if self.miscast_pool.dice_added != 1:
            raise ValueError("Miscast Pool result must add exactly one die")
        if not isinstance(self.state, WizardMagicState):
            raise TypeError("state must be a WizardMagicState")
        if self.state != self.miscast_pool.state:
            raise ValueError("state must match the Miscast Pool result")
        previous_consumed = _validate_execution_ids(
            self.previous_consumed_action_execution_ids,
        )
        if self.action.id in previous_consumed:
            raise ValueError("completed action was already consumed")
        consumed = _validate_execution_ids(
            self.consumed_action_execution_ids,
        )
        if consumed != (*previous_consumed, self.action.id):
            raise ValueError(
                "consumed action IDs must append the completed action"
            )
        object.__setattr__(
            self,
            "previous_consumed_action_execution_ids",
            previous_consumed,
        )
        object.__setattr__(self, "consumed_action_execution_ids", consumed)
        rule_ids = _validate_rule_ids(self.applied_rule_ids)
        object.__setattr__(self, "applied_rule_ids", rule_ids)


@dataclass(frozen=True, slots=True)
class CastingAttemptExecutionRequest:
    id: str
    state: CombatRoundState
    actor_id: str
    slot_index: int
    casting_request: CastingTestRequest

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "casting attempt execution id")
        if not isinstance(self.state, CombatRoundState):
            raise TypeError("state must be a CombatRoundState")
        _validate_non_empty_string(self.actor_id, "casting attempt actor_id")
        _validate_slot_index(self.slot_index)
        if not isinstance(self.casting_request, CastingTestRequest):
            raise TypeError("casting_request must be a CastingTestRequest")
        if self.casting_request.caster_id != self.actor_id:
            raise ValueError("casting request caster must match action actor")


@dataclass(frozen=True, slots=True)
class CastingAttemptExecutionResult:
    request_id: str
    actor_id: str
    slot_index: int
    previous_state: CombatRoundState
    state: CombatRoundState
    slot: CombatActionSlot
    casting: CastingTestResult
    applied_rule_ids: tuple[str, ...]
    countercasting: DispellerCountercastingResult | DispellerCountercastingProjection | None = field(default=None, kw_only=True)
    source_request: CastingAttemptExecutionRequest | None = field(default=None, kw_only=True)
    fate_glorious: FateGloriousSpendResult | None = field(default=None, kw_only=True)
    physical_opposition: PcSmashOpposition | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.request_id, "execution request_id")
        _validate_non_empty_string(self.actor_id, "execution actor_id")
        _validate_slot_index(self.slot_index)
        if not isinstance(self.previous_state, CombatRoundState):
            raise TypeError("previous_state must be a CombatRoundState")
        if not isinstance(self.state, CombatRoundState):
            raise TypeError("state must be a CombatRoundState")
        if not isinstance(self.slot, CombatActionSlot):
            raise TypeError("slot must be a CombatActionSlot")
        if not isinstance(self.casting, CastingTestResult):
            raise TypeError("casting must be a CastingTestResult")
        if self.casting.caster_id != self.actor_id:
            raise ValueError("Casting Test result belongs to another actor")
        rule_ids = _validate_execution_transition(
            request_id=self.request_id,
            actor_id=self.actor_id,
            slot_index=self.slot_index,
            previous_state=self.previous_state,
            state=self.state,
            slot=self.slot,
            source_request_id=self.casting.request_id,
            result_request_id=self.casting.request_id,
            expected_executor_rule_id=(
                "RULE-COMBAT-004:casting-improvise-execution"
            ),
            applied_rule_ids=self.applied_rule_ids,
        )
        object.__setattr__(self, "applied_rule_ids", rule_ids)
        if self.countercasting is not None:
            _validate_countered_casting_execution(self)
        elif self.source_request is not None or self.fate_glorious is not None:
            raise ValueError('countercasting action provenance requires an actual opposition receipt')
        if self.physical_opposition is not None:
            from towr.domain.pc_smash_models import PcSmashOpposition
            opposition = self.physical_opposition
            if (type(opposition) is not PcSmashOpposition or opposition.target.caster_id != self.actor_id
                    or opposition.request.id != self.request_id+':smash-athletics'):
                raise ValueError('Casting requires its actual physical opposition receipt')

    def apply_physical_opposition(self, state):
        if self.physical_opposition is None:
            return state
        return self.physical_opposition.project(state,self.casting.previous_casting_successes)


@dataclass(frozen=True, slots=True)
class CastingActionPostTestRequest:
    id: str
    execution: CastingAttemptExecutionResult
    wizard_level: int
    decision: CastingDecisionRequest | None = None
    rule_id: str = "RULE-COMBAT-004:casting-post-test"

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "casting post-Test request id")
        if not isinstance(self.execution, CastingAttemptExecutionResult):
            raise TypeError(
                "execution must be a CastingAttemptExecutionResult"
            )
        _validate_non_negative_int(self.wizard_level, "wizard_level")
        if self.decision is not None and not isinstance(
            self.decision,
            CastingDecisionRequest,
        ):
            raise TypeError("decision must be a CastingDecisionRequest")
        _validate_non_empty_string(self.rule_id, "rule_id")
        if self.execution.countercasting is not None:
            _countered_casting_post_pool(self.execution, self.wizard_level, self.id)


@dataclass(frozen=True, slots=True)
class CastingActionPostTestResult:
    request_id: str
    execution: CastingAttemptExecutionResult
    wizard_level: int
    state: WizardMagicState
    miscast_pool: MiscastPoolResolutionResult | None
    decision: CastingDecisionResult | None
    applied_rule_ids: tuple[str, ...]

    @property
    def reactor_miscast_requests(self):
        """C28 retains reactor obligations while the initiator is prepared first.

        These requests are not executed or cleared by Casting post-Test. The
        native owner must finish them before another reactor/action can run.
        """
        counter = self.execution.countercasting
        return (() if counter is None else tuple(receipt.roll_request
            for receipt in counter.reactor_receipts if receipt.roll_request is not None))

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.request_id, "post-Test request_id")
        if not isinstance(self.execution, CastingAttemptExecutionResult):
            raise TypeError(
                "execution must be a CastingAttemptExecutionResult"
            )
        _validate_non_negative_int(self.wizard_level, "wizard_level")
        if not isinstance(self.state, WizardMagicState):
            raise TypeError("state must be a WizardMagicState")
        if self.miscast_pool is not None and not isinstance(
            self.miscast_pool,
            MiscastPoolResolutionResult,
        ):
            raise TypeError(
                "miscast_pool must be a MiscastPoolResolutionResult"
            )
        if self.decision is not None and not isinstance(
            self.decision,
            CastingDecisionResult,
        ):
            raise TypeError("decision must be a CastingDecisionResult")

        actor_id = self.execution.actor_id
        if (
            self.miscast_pool is not None
            and self.miscast_pool.target_id != actor_id
        ):
            raise ValueError("Miscast Pool result belongs to another actor")
        triggered = (
            self.miscast_pool is not None
            and self.miscast_pool.outcome
            is MiscastPoolOutcome.MISCAST_TRIGGERED
        )
        if triggered:
            if self.decision is not None:
                raise ValueError("triggered Miscast forbids normal decision")
            expected_state = self.miscast_pool.state
        else:
            if self.decision is None:
                raise ValueError("normal post-Test result requires a decision")
            if self.decision.caster_id != actor_id:
                raise ValueError("Casting decision belongs to another actor")
            expected_state = self.decision.state
        if self.state != expected_state:
            raise ValueError("post-Test state does not match nested result")

        rule_ids = _validate_rule_ids(self.applied_rule_ids)
        object.__setattr__(self, "applied_rule_ids", rule_ids)
        if self.execution.countercasting is not None:
            _validate_countered_casting_post_result(self)


@dataclass(frozen=True, slots=True)
class CastingActionMiscastPreparationRequest:
    id: str
    post_test: CastingActionPostTestResult
    preparation: MiscastPreparationRequest
    rule_id: str = "RULE-COMBAT-004:casting-miscast-preparation"

    def __post_init__(self) -> None:
        _validate_non_empty_string(
            self.id,
            "casting Miscast preparation request id",
        )
        if not isinstance(self.post_test, CastingActionPostTestResult):
            raise TypeError(
                "post_test must be a CastingActionPostTestResult"
            )
        if not isinstance(self.preparation, MiscastPreparationRequest):
            raise TypeError(
                "preparation must be a MiscastPreparationRequest"
            )
        if self.post_test.execution.countercasting is not None:
            replace(self.post_test)
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class CastingActionMiscastPreparationResult:
    request_id: str
    post_test: CastingActionPostTestResult
    preparation: MiscastPreparationResult
    state: WizardMagicState
    applied_rule_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_non_empty_string(
            self.request_id,
            "casting Miscast preparation request_id",
        )
        if not isinstance(self.post_test, CastingActionPostTestResult):
            raise TypeError(
                "post_test must be a CastingActionPostTestResult"
            )
        if self.post_test.execution.countercasting is not None:
            replace(self.post_test)
        if not isinstance(self.preparation, MiscastPreparationResult):
            raise TypeError(
                "preparation must be a MiscastPreparationResult"
            )
        if not isinstance(self.state, WizardMagicState):
            raise TypeError("state must be a WizardMagicState")
        actor_id = self.post_test.execution.actor_id
        if self.preparation.target_id != actor_id:
            raise ValueError("Miscast preparation belongs to another actor")
        if self.state != self.preparation.state:
            raise ValueError(
                "action Miscast state must match preparation result"
            )
        rule_ids = _validate_rule_ids(self.applied_rule_ids)
        object.__setattr__(self, "applied_rule_ids", rule_ids)


def _validate_execution_transition(
    *,
    request_id: str,
    actor_id: str,
    slot_index: int,
    previous_state: CombatRoundState,
    state: CombatRoundState,
    slot: CombatActionSlot,
    source_request_id: str,
    result_request_id: str,
    expected_executor_rule_id: str,
    applied_rule_ids: tuple[str, ...],
) -> tuple[str, ...]:
    rule_ids = _validate_rule_ids(applied_rule_ids)
    previous_turn = previous_state.active_turn
    current_turn = state.active_turn
    if previous_turn is None or current_turn is None:
        raise ValueError("execution result requires an active turn")
    if (
        previous_turn.actor_id != actor_id
        or current_turn.actor_id != actor_id
    ):
        raise ValueError("execution actor must own both turn states")
    if slot_index > len(previous_turn.action_slots):
        raise ValueError("previous state does not contain the action slot")
    previous_slot = previous_turn.action_slots[slot_index - 1]
    if previous_slot.closed:
        raise ValueError("previous action slot must be unexecuted")
    if not slot.executed:
        raise ValueError("result action slot must be executed")
    receipt = slot.execution
    assert receipt is not None
    if receipt.id != request_id:
        raise ValueError("execution receipt does not match request_id")
    if receipt.actor_id != actor_id:
        raise ValueError("execution receipt belongs to another actor")
    if receipt.round_number != previous_state.round_number:
        raise ValueError("execution receipt belongs to another round")
    if receipt.slot_index != slot_index:
        raise ValueError("execution receipt belongs to another slot")
    if receipt.declaration != previous_slot.declaration:
        raise ValueError("execution receipt uses another action declaration")
    if receipt.executor_rule_id != expected_executor_rule_id:
        raise ValueError("execution receipt uses another executor")
    if receipt.source_request_id != source_request_id:
        raise ValueError("execution receipt does not match source request")
    if receipt.result_request_id != result_request_id:
        raise ValueError("execution receipt does not match source result")
    if receipt.executor_rule_id not in rule_ids:
        raise ValueError("executor Rule ID is missing from result trace")
    if slot != current_turn.action_slots[slot_index - 1]:
        raise ValueError("result slot is not present in the current turn")
    if slot != replace(previous_slot, execution=receipt):
        raise ValueError("execution may only add a receipt to the slot")
    expected_slots = tuple(
        slot if item.index == slot_index else item
        for item in previous_turn.action_slots
    )
    if current_turn != replace(previous_turn, action_slots=expected_slots):
        raise ValueError("execution may only update the selected action slot")
    if state != replace(previous_state, active_turn=current_turn):
        raise ValueError("execution may not mutate other round state")
    return rule_ids


def _validate_slot_index(value: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError("slot_index must be an integer")
    if value not in (1, 2):
        raise ValueError("slot_index must be 1 or 2")


def _validate_positive_int(value: int, name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an integer")
    if value < 1:
        raise ValueError(f"{name} must be positive")


def _validate_non_negative_int(value: int, name: str) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")
    if value < 0:
        raise ValueError(f"{name} must be nonnegative")


def _validate_rule_ids(values: tuple[str, ...]) -> tuple[str, ...]:
    rule_ids = tuple(values)
    if not rule_ids:
        raise ValueError("applied_rule_ids must not be empty")
    for rule_id in rule_ids:
        _validate_non_empty_string(rule_id, "applied Rule ID")
    if len(set(rule_ids)) != len(rule_ids):
        raise ValueError("applied_rule_ids must be unique")
    return rule_ids


def _validate_execution_ids(values: tuple[str, ...]) -> tuple[str, ...]:
    execution_ids = tuple(values)
    for execution_id in execution_ids:
        _validate_non_empty_string(
            execution_id,
            "consumed action execution id",
        )
    if len(set(execution_ids)) != len(execution_ids):
        raise ValueError("consumed action execution IDs must be unique")
    return execution_ids


def _validate_non_empty_string(value: str, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")


def _validate_countered_casting_execution(execution):
    """Close the counterreceipt over the original action and final funded Test."""
    from towr.domain.dispeller_countercasting_models import (DispellerCountercastingResult,
        DispellerCountercastingProjection, _same)
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.test_models import QualityModifierSource
    from towr.rules.casting_action_execution import _validate_casting_attempt
    from towr.rules.miscast_pool_resolution import rule_of_nine_reroll_lock
    counter = execution.countercasting
    if type(counter) not in (DispellerCountercastingResult, DispellerCountercastingProjection) or not _same(replace(counter), counter):
        raise ValueError('casting action requires its complete canonical countercasting receipt')
    source = execution.source_request
    if type(source) is not CastingAttemptExecutionRequest:
        raise TypeError('countered casting action requires its complete original action source')
    replace(source)
    _validate_casting_attempt(source)
    if (source.id != execution.request_id or source.actor_id != execution.actor_id
            or source.slot_index != execution.slot_index or not _same(source.state, execution.previous_state)):
        raise ValueError('countered casting replaced its actual action source or clock')
    if counter.source.round_number != execution.previous_state.round_number:
        raise ValueError('countercasting belongs to another combat round')
    if not _same(counter.source.casting_result, execution.casting):
        raise ValueError('countercasting replaced the actual raw Casting result')
    caster = execution.previous_state.participant_for(execution.actor_id)
    for reaction in counter.source.reactions:
        reactor = execution.previous_state.participant_for(reaction.willpower.source.actor_id)
        if reactor.side is caster.side:
            raise ValueError('countercasting reactor is not an actual enemy in this action clock')
    base = source.casting_request
    guarded = replace(base.test, reroll_locks=(*base.test.reroll_locks, rule_of_nine_reroll_lock()))
    if any(modifier.source is QualityModifierSource.FATE for modifier in base.test.quality_modifiers):
        raise ValueError('countered action base must precede its explicit Fate funding window')
    expected = base
    fate = execution.fate_glorious
    if fate is not None:
        if type(fate) is not FateGloriousSpendResult:
            raise TypeError('countered casting requires its actual typed Fate spend')
        replace(fate.source_request.state)
        replace(fate.source_request)
        if not _same(replace(fate), fate):
            raise ValueError('countered casting Fate spend is not canonical')
        if fate.source_request.state.actor_id != execution.actor_id or not _same(fate.source_request.test, guarded):
            raise ValueError('countered casting Fate spend belongs to another actor or prepared Test')
        if fate.source_request.initial_roll is not None:
            initial = fate.source_request.initial_roll
            replace(initial)
            if initial.initial_values != execution.casting.test.trace.initial_values:
                raise ValueError('countered casting changed the actual pre-Fate initial roll')
        final_test = replace(fate.test, reroll_locks=base.test.reroll_locks)
        expected = replace(base, test=final_test)
    if not _same(expected, counter.source.casting_source):
        raise ValueError('countercasting requires the exact final funded Casting source; foreign modifiers are forbidden')


def _countered_casting_post_pool(execution, wizard_level, request_id):
    """Project a canonical complete exchange without adding its dice twice.

    C28 allows the first comparison to complete when initial raw9 overflowed.
    That exchange owns its atomic pool receipt: replaying individual increases
    against an already-triggered pool would incorrectly create another event.
    Reactor pools remain separate, retained obligations of the native owner.
    """
    from towr.domain.dispeller_countercasting_models import _same
    _validate_countered_casting_execution(execution)
    counter = execution.countercasting
    if type(wizard_level) is not int or wizard_level != counter.source.caster_wizard_level:
        raise ValueError('countered post-Test uses another Wizard Level')
    pool = next((step.caster_pool_resolution for step in reversed(counter.steps)
                 if step.caster_pool_resolution is not None), counter.casting_pool_resolution)
    state = replace(execution.casting.state if pool is None else pool.state,
                    casting_successes=counter.state.casting_successes)
    if not _same(state, counter.state):
        raise ValueError('countered Casting pool and net progress differ from their complete source')
    state = execution.apply_physical_opposition(state)
    if pool is not None:
        pool = replace(pool, state=state)
    return state, pool


def _validate_countered_casting_post_result(result):
    from towr.domain.dispeller_countercasting_models import _same
    from towr.domain.magic_models import CastingChoice, CastingSpellSelection
    from towr.rules.casting_decision_resolution import resolve_casting_decision
    state, pool = _countered_casting_post_pool(result.execution, result.wizard_level, result.request_id)
    if not _same(result.miscast_pool, pool):
        raise ValueError('countered post-Test replaced its canonical caster-only pool receipt')
    if pool is not None and pool.outcome is MiscastPoolOutcome.MISCAST_TRIGGERED:
        if result.decision is not None or not _same(result.state, state):
            raise ValueError('countered Miscast must retain its net CV and raw Potency before preparation')
        return
    decision = result.decision
    if type(decision) is not CastingDecisionResult or type(decision.applied_rule_ids) is not tuple or len(decision.applied_rule_ids) != 1:
        raise ValueError('countered post-Test requires a canonical normal decision')
    selected = None
    if decision.choice is CastingChoice.CAST:
        if type(decision.follow_ups) is not tuple or len(decision.follow_ups) != 1:
            raise ValueError('countered CAST requires one actual spell follow-up')
        spell = decision.follow_ups[0]
        selected = CastingSpellSelection(spell.spell_rule_id, spell.lore_id, spell.casting_value, potency_bonus=spell.potency_bonus)
    expected = resolve_casting_decision(CastingDecisionRequest(decision.request_id,
        result.execution.actor_id, state, result.wizard_level, decision.choice,
        selected, decision.applied_rule_ids[0]))
    if not _same(expected, decision) or not _same(result.state, expected.state):
        raise ValueError('countered normal decision changed its net CV, raw Potency or complete spell source')
