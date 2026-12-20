from __future__ import annotations

from towr.domain.talent_acrobatic_models import (
    AcrobaticSource, validate_acrobatic_source, validate_acrobatic_trace,
)

from dataclasses import dataclass, field, replace
from enum import Enum

from towr.domain.condition_models import (
    Condition,
    ConditionApplicationResult,
    ConditionState,
)
from towr.domain.movement_models import (
    DifficultTerrainTraversalRequest,
    DifficultTerrainTraversalResult,
    MovementSpeed,
)
from towr.domain.resolution_models import KernelAttackRequest, ResolutionResult
from towr.domain.spatial_models import (
    SpatialBattleState,
    SpatialEntityPlacement,
)
from towr.domain.test_models import (
    DiceModifier,
    Skill,
    TestRequest,
    TestResult,
)
from towr.domain.turn_models import (
    ActionExecutionReceipt,
    CombatActionKind,
    CombatActionSlot,
    CombatRoundState,
    ManoeuvreKind,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


CHARGE_MOVEMENT_RULE_ID = 'RULE-COMBAT-014:charge-movement'


@dataclass(frozen=True, slots=True)
class ChargeMovementRequest:
    """The real Manoeuvre movement phase, before its one ordinary attack pipeline."""
    id: str
    round_state: CombatRoundState
    spatial_state: SpatialBattleState
    actor_id: str
    target_id: str
    slot_index: int
    speed: MovementSpeed
    actor_conditions: ConditionState
    target_range: RangedWeaponRange
    actor_began_turn_in_enemy_close_range: bool
    athletics_test: TestRequest | None = None
    intermediate_zone_id: str | None = None
    path_entity_ids: tuple[str, ...] = ()
    crosses_obstacle: bool = False
    crosses_difficult_terrain: bool = False
    rule_id: str = CHARGE_MOVEMENT_RULE_ID
    terrain_resolution_deferred: bool = field(default=False,kw_only=True)
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)

    def __post_init__(self):
        validate_acrobatic_source(self.acrobatic,self.actor_id)
        for value,name in ((self.id,'Charge movement id'),(self.actor_id,'actor_id'),
                (self.target_id,'target_id')):
            _validate_non_empty_string(value,name)
        if (type(self.round_state) is not CombatRoundState
                or type(self.spatial_state) is not SpatialBattleState
                or type(self.speed) is not MovementSpeed
                or type(self.actor_conditions) is not ConditionState
                or type(self.target_range) is not RangedWeaponRange):
            raise TypeError('Charge movement requires exact round, spatial, Speed, Conditions and Range')
        replace(self.round_state); replace(self.spatial_state)
        _validate_slot_index(self.slot_index)
        for value,name in ((self.actor_began_turn_in_enemy_close_range,'began Close'),
                (self.crosses_obstacle,'crosses_obstacle'),
                (self.crosses_difficult_terrain,'crosses_difficult_terrain'),
                (self.terrain_resolution_deferred,'terrain_resolution_deferred')):
            if type(value) is not bool:
                raise TypeError(f'Charge movement {name} must be an exact boolean')
        if self.rule_id not in (CHARGE_MOVEMENT_RULE_ID,
                'RULE-COMBAT-014:charge-action-execution',
                'RULE-COMBAT-014:long-charge-action-execution'):
            raise ValueError('Charge movement requires its actual source rule')
        if self.actor_id == self.target_id:
            raise ValueError('Charge cannot target its own actor')
        turn = self.round_state.active_turn
        if (turn is None or turn.actor_id != self.actor_id
                or self.round_state.round_number != self.spatial_state.round_number
                or self.slot_index > len(turn.action_slots)):
            raise ValueError('Charge movement requires its actual reserved turn and spatial round')
        slot = turn.action_slots[self.slot_index-1]
        if (slot.closed or slot.declaration.kind is not CombatActionKind.MANOEUVRE
                or slot.declaration.manoeuvre is not ManoeuvreKind.CHARGE
                or any(not earlier.closed for earlier in turn.action_slots[:self.slot_index-1])):
            raise ValueError('Charge movement requires the unused reserved Charge slot')
        if (self.speed is MovementSpeed.SLOW or self.actor_began_turn_in_enemy_close_range
                or any(self.actor_conditions.has(condition) for condition in (
                    Condition.BURDENED,Condition.PRONE,Condition.DEFENCELESS))):
            raise ValueError('Charge is unavailable for this Speed, Conditions or beginning-of-turn Close fact')
        if self.terrain_resolution_deferred and not self.crosses_difficult_terrain:
            raise ValueError('deferred Charge terrain requires an actual crossing')
        if self.terrain_resolution_deferred and self.target_range is RangedWeaponRange.LONG:
            raise ValueError('Long Charge Athletics cannot accompany a terrain Test')
        if self.crosses_obstacle or self.crosses_difficult_terrain and not self.terrain_resolution_deferred:
            raise ValueError('Charge movement requires a clear route or a separate proven terrain crossing')
        actor = self.spatial_state.placement_for(self.actor_id)
        target = self.spatial_state.placement_for(self.target_id)
        if target.side_id == actor.side_id:
            raise ValueError('Charge must target an actual enemy')
        graph = self.spatial_state.graph
        if self.target_range is RangedWeaponRange.SHORT:
            valid = actor.zone_id == target.zone_id
        elif self.target_range is RangedWeaponRange.MEDIUM:
            valid = graph.are_adjacent(actor.zone_id,target.zone_id)
        elif self.target_range is RangedWeaponRange.LONG:
            valid = (self.intermediate_zone_id is not None and actor.zone_id != target.zone_id
                and not graph.are_adjacent(actor.zone_id,target.zone_id)
                and graph.are_adjacent(actor.zone_id,self.intermediate_zone_id)
                and graph.are_adjacent(self.intermediate_zone_id,target.zone_id))
        else:
            valid = False
        if not valid:
            raise ValueError('Charge Range and route must match the actual spatial source')
        long = self.target_range is RangedWeaponRange.LONG
        if long:
            if type(self.athletics_test) is not TestRequest:
                raise TypeError('Long Charge requires its actual Athletics Test')
            replace(self.athletics_test)
            if self.actor_id in self.spatial_state.difficult_terrain_tested_entity_ids:
                raise ValueError('Long Charge Athletics cannot follow a Difficult Terrain Test')
        elif self.athletics_test is not None or self.intermediate_zone_id is not None:
            raise ValueError('Short and Medium Charge have no Athletics Test or intermediate Zone')
        if (self.rule_id == 'RULE-COMBAT-014:charge-action-execution' and long
                or self.rule_id == 'RULE-COMBAT-014:long-charge-action-execution' and not long):
            raise ValueError('Charge movement disagrees with its specialised source executor')
        if type(self.path_entity_ids) is not tuple or len(set(self.path_entity_ids)) != len(self.path_entity_ids):
            raise TypeError('Charge path must retain its exact unique entity tuple')
        for entity_id in self.path_entity_ids:
            _validate_non_empty_string(entity_id,'Charge path entity')
            if entity_id in (self.actor_id,self.target_id):
                raise ValueError('Charge actor and destination are not crossed path entities')
            if (self.spatial_state.placement_for(entity_id).side_id != actor.side_id
                    and not validate_acrobatic_source(self.acrobatic,self.actor_id)):
                raise ValueError('Charge cannot pass through an enemy')


def _charge_movement_parts(request: ChargeMovementRequest, result: TestResult | None):
    """Canonical deterministic projection after the externally owned Test."""
    if type(request) is not ChargeMovementRequest:
        raise TypeError('Charge phase requires its exact movement request')
    replace(request)
    if request.athletics_test is None:
        if result is not None:
            raise ValueError('Short and Medium Charge cannot invent an Athletics roll')
        succeeded = True
    else:
        if type(result) is not TestResult or result.trace.request_id != request.athletics_test.id:
            raise ValueError('Long Charge must retain the result of its exact Athletics Test')
        replace(result)
        succeeded = result.succeeded
    conditions, application = request.actor_conditions, None
    turn = request.round_state.active_turn
    if succeeded:
        destination = request.spatial_state.placement_for(request.target_id).zone_id
        combat = request.round_state
    else:
        destination = request.intermediate_zone_id
        conditions = request.actor_conditions.with_condition(Condition.STAGGERED)
        application = ConditionApplicationResult(
            request_id=request.id+':staggered',
            state=conditions,
            condition=Condition.STAGGERED,
            was_already_present=request.actor_conditions.has(Condition.STAGGERED),
            blocked=False,
            source_rule_id=request.rule_id,
            blocked_by_rule_id=None,
            applied_rule_ids=(request.rule_id,),
        )
        slot = turn.action_slots[request.slot_index-1]
        receipt = ActionExecutionReceipt(request.id,request.rule_id,request.id,request.id,
            request.actor_id,request.round_state.round_number,request.slot_index,slot.declaration)
        completed = replace(slot,execution=receipt)
        combat = replace(request.round_state,active_turn=replace(turn,
            action_slots=tuple(completed if item.index == request.slot_index else item
                for item in turn.action_slots)))
    spatial = replace(request.spatial_state,placements=tuple(
        replace(placement,zone_id=destination) if placement.entity_id == request.actor_id else placement
        for placement in request.spatial_state.placements))
    return succeeded,conditions,application,spatial,combat


@dataclass(frozen=True, slots=True)
class ChargeMovementResult:
    source_request: ChargeMovementRequest
    athletics_test_result: TestResult | None
    previous_conditions: ConditionState
    conditions: ConditionState
    stagger_application: ConditionApplicationResult | None
    spatial_state: SpatialBattleState
    round_state: CombatRoundState
    attack_allowed: bool
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.source_request) is not ChargeMovementRequest:
            raise TypeError('Charge result requires its exact movement source request')
        validate_acrobatic_source(self.acrobatic,self.source_request.actor_id)
        if self.acrobatic!=self.source_request.acrobatic:
            raise ValueError('Charge movement lost its actual Acrobatic source')
        succeeded,conditions,application,spatial,combat = _charge_movement_parts(
            self.source_request,self.athletics_test_result)
        if (type(self.attack_allowed) is not bool or self.attack_allowed is not succeeded
                or type(self.previous_conditions) is not ConditionState
                or type(self.conditions) is not ConditionState
                or type(self.spatial_state) is not SpatialBattleState
                or type(self.round_state) is not CombatRoundState):
            raise TypeError('Charge result must retain exact phase outcome and state types')
        if (self.previous_conditions,self.conditions,self.stagger_application,self.spatial_state,self.round_state) != (
                self.source_request.actor_conditions,conditions,application,spatial,combat):
            raise ValueError('Charge movement changed its canonical route, Conditions, Test outcome or action receipt')

    @property
    def actor_id(self):
        return self.source_request.actor_id

    @property
    def target_id(self):
        return self.source_request.target_id

    @property
    def slot_index(self):
        return self.source_request.slot_index


def charge_movement_clock_matches(phase: ChargeMovementResult, current: CombatRoundState) -> bool:
    """Independent casualties may exclude turns without changing this paid action.

    The native owner authenticates those casualties. This comparison keeps the
    original movement proof and requires the complete action/round clock;
    it never authorises another slot, retargeting or restoring an excluded turn.
    """
    if type(phase) is not ChargeMovementResult or type(current) is not CombatRoundState:
        return False
    original=phase.round_state
    added=set(current.excluded_turn_entity_ids)-set(original.excluded_turn_entity_ids)
    return (original.round_number == current.round_number
        and not added.intersection(original.completed_turn_entity_ids)
        and set(original.excluded_turn_entity_ids)<=set(current.excluded_turn_entity_ids)
        and phase.actor_id not in added and phase.target_id not in added
        and replace(original,excluded_turn_entity_ids=current.excluded_turn_entity_ids)==current)


_ATTACK_SKILLS = (
    Skill.MELEE,
    Skill.SHOOTING,
    Skill.THROWING,
    Skill.BRAWN,
)


class LongChargeOutcome(str, Enum):
    REACHED_TARGET_AND_ATTACKED = "reached_target_and_attacked"
    STOPPED_SHORT_STAGGERED = "stopped_short_staggered"
    STOPPED_SHORT_ALREADY_STAGGERED = (
        "stopped_short_already_staggered"
    )


@dataclass(frozen=True, slots=True)
class ChargeActionExecutionRequest:
    id: str
    round_state: CombatRoundState
    spatial_state: SpatialBattleState
    actor_id: str
    target_id: str
    slot_index: int
    speed: MovementSpeed
    actor_conditions: ConditionState
    attack_skill: Skill
    kernel_request: KernelAttackRequest
    actor_began_turn_in_enemy_close_range: bool
    reaches_target_close_range: bool
    path_entity_ids: tuple[str, ...] = ()
    crosses_obstacle: bool = False
    crosses_difficult_terrain: bool = False
    rule_id: str = "RULE-COMBAT-014:charge-action-execution"
    melee_bonus_rule_id: str = "RULE-COMBAT-009:charge-melee-bonus"
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        validate_acrobatic_source(self.acrobatic,self.actor_id)
        _validate_non_empty_string(self.id, "Charge execution request id")
        if not isinstance(self.round_state, CombatRoundState):
            raise TypeError("round_state must be a CombatRoundState")
        if not isinstance(self.spatial_state, SpatialBattleState):
            raise TypeError("spatial_state must be a SpatialBattleState")
        _validate_non_empty_string(self.actor_id, "actor_id")
        _validate_non_empty_string(self.target_id, "target_id")
        if self.actor_id == self.target_id:
            raise ValueError("Charge cannot target the actor")
        _validate_slot_index(self.slot_index)
        if not isinstance(self.speed, MovementSpeed):
            raise TypeError("speed must be a MovementSpeed")
        if not isinstance(self.actor_conditions, ConditionState):
            raise TypeError("actor_conditions must be a ConditionState")
        if not isinstance(self.attack_skill, Skill):
            raise TypeError("attack_skill must be a Skill")
        if self.attack_skill not in _ATTACK_SKILLS:
            raise ValueError("Charge requires an Attack Skill")
        if not isinstance(self.kernel_request, KernelAttackRequest):
            raise TypeError("kernel_request must be a KernelAttackRequest")
        if self.kernel_request.target_id != self.target_id:
            raise ValueError("Charge kernel request belongs to another target")
        _validate_bool(
            self.actor_began_turn_in_enemy_close_range,
            "actor_began_turn_in_enemy_close_range",
        )
        _validate_bool(
            self.reaches_target_close_range,
            "reaches_target_close_range",
        )
        _validate_bool(self.crosses_obstacle, "crosses_obstacle")
        _validate_bool(
            self.crosses_difficult_terrain,
            "crosses_difficult_terrain",
        )
        _validate_non_empty_string(self.rule_id, "rule_id")
        _validate_non_empty_string(
            self.melee_bonus_rule_id,
            "melee_bonus_rule_id",
        )

        if self.round_state.round_number != self.spatial_state.round_number:
            raise ValueError("turn and spatial state must use the same round")
        active_turn = self.round_state.active_turn
        if active_turn is None:
            raise ValueError("Charge execution requires an active turn")
        if active_turn.actor_id != self.actor_id:
            raise ValueError("Charge execution belongs to another turn actor")
        actor = self.spatial_state.placement_for(self.actor_id)
        target = self.spatial_state.placement_for(self.target_id)
        if target.side_id == actor.side_id:
            raise ValueError("Charge target must be an enemy")

        path_entity_ids = tuple(self.path_entity_ids)
        for entity_id in path_entity_ids:
            _validate_non_empty_string(entity_id, "path entity_id")
            self.spatial_state.placement_for(entity_id)
        if len(set(path_entity_ids)) != len(path_entity_ids):
            raise ValueError("Charge path entity IDs must be unique")
        if self.actor_id in path_entity_ids:
            raise ValueError("Charge path cannot cross the actor")
        if self.target_id in path_entity_ids:
            raise ValueError("Charge target is a destination, not a path entity")
        object.__setattr__(self, "path_entity_ids", path_entity_ids)


@dataclass(frozen=True, slots=True)
class ChargeActionExecutionResult:
    request_id: str
    rule_id: str
    actor_id: str
    target_id: str
    slot_index: int
    speed: MovementSpeed
    attack_skill: Skill
    origin_zone_id: str
    destination_zone_id: str
    target_in_close_range: bool
    previous_round_state: CombatRoundState
    round_state: CombatRoundState
    previous_spatial_state: SpatialBattleState
    spatial_state: SpatialBattleState
    slot: CombatActionSlot
    source_kernel_request: KernelAttackRequest
    kernel_request: KernelAttackRequest
    resolution: ResolutionResult
    melee_bonus: DiceModifier | None
    applied_rule_ids: tuple[str, ...]
    path_entity_ids: tuple[str,...] = field(default=(),kw_only=True)
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        validate_acrobatic_trace(self.acrobatic,self.actor_id,self.applied_rule_ids)
        from towr.domain.movement_models import _validate_movement_path_source
        _validate_movement_path_source(self.previous_spatial_state,self.actor_id,self.path_entity_ids,self.acrobatic)
        _validate_non_empty_string(self.request_id, "Charge request_id")
        _validate_non_empty_string(self.rule_id, "rule_id")
        _validate_non_empty_string(self.actor_id, "actor_id")
        _validate_non_empty_string(self.target_id, "target_id")
        _validate_slot_index(self.slot_index)
        if not isinstance(self.speed, MovementSpeed):
            raise TypeError("speed must be a MovementSpeed")
        if self.speed is MovementSpeed.SLOW:
            raise ValueError("a successful Charge cannot use Slow Speed")
        if not isinstance(self.attack_skill, Skill):
            raise TypeError("attack_skill must be a Skill")
        if self.attack_skill not in _ATTACK_SKILLS:
            raise ValueError("Charge result requires an Attack Skill")
        _validate_non_empty_string(self.origin_zone_id, "origin_zone_id")
        _validate_non_empty_string(
            self.destination_zone_id,
            "destination_zone_id",
        )
        if self.target_in_close_range is not True:
            raise ValueError("Charge must finish in Close Range of its target")
        if not isinstance(self.previous_round_state, CombatRoundState):
            raise TypeError("previous_round_state must be a CombatRoundState")
        if not isinstance(self.round_state, CombatRoundState):
            raise TypeError("round_state must be a CombatRoundState")
        if not isinstance(self.previous_spatial_state, SpatialBattleState):
            raise TypeError(
                "previous_spatial_state must be a SpatialBattleState"
            )
        if not isinstance(self.spatial_state, SpatialBattleState):
            raise TypeError("spatial_state must be a SpatialBattleState")
        if not isinstance(self.slot, CombatActionSlot):
            raise TypeError("slot must be a CombatActionSlot")
        if not isinstance(self.source_kernel_request, KernelAttackRequest):
            raise TypeError("source_kernel_request must be a KernelAttackRequest")
        if not isinstance(self.kernel_request, KernelAttackRequest):
            raise TypeError("kernel_request must be a KernelAttackRequest")
        if self.kernel_request.target_id != self.target_id:
            raise ValueError("Charge kernel request belongs to another target")
        if not isinstance(self.resolution, ResolutionResult):
            raise TypeError("resolution must be a ResolutionResult")

        self._validate_round_transition()
        self._validate_spatial_transition()
        self._validate_attack_transition()
        rule_ids = _validate_rule_ids(self.applied_rule_ids)
        receipt = self.slot.execution
        assert isinstance(receipt, ActionExecutionReceipt)
        if receipt.executor_rule_id not in rule_ids:
            raise ValueError("Charge executor Rule ID is missing from trace")
        if self.rule_id not in rule_ids:
            raise ValueError("Charge source Rule ID is missing from trace")
        if self.melee_bonus is not None:
            if self.melee_bonus.rule_id not in rule_ids:
                raise ValueError("Charge bonus Rule ID is missing from trace")
        object.__setattr__(self, "applied_rule_ids", rule_ids)

    def _validate_round_transition(self) -> None:
        round_number = self.previous_round_state.round_number
        if (
            self.round_state.round_number != round_number
            or self.previous_spatial_state.round_number != round_number
            or self.spatial_state.round_number != round_number
        ):
            raise ValueError("Charge result must remain in one round")
        previous_turn = self.previous_round_state.active_turn
        current_turn = self.round_state.active_turn
        if previous_turn is None or current_turn is None:
            raise ValueError("Charge result requires an active turn")
        if (
            previous_turn.actor_id != self.actor_id
            or current_turn.actor_id != self.actor_id
        ):
            raise ValueError("Charge actor must own both turn states")
        if self.slot_index > len(previous_turn.action_slots):
            raise ValueError("previous state does not contain the Charge slot")
        if any(
            not item.closed
            for item in previous_turn.action_slots[: self.slot_index - 1]
        ):
            raise ValueError("Charge result requires executed earlier slots")
        previous_slot = previous_turn.action_slots[self.slot_index - 1]
        if (
            previous_slot.declaration.kind is not CombatActionKind.MANOEUVRE
            or previous_slot.declaration.manoeuvre is not ManoeuvreKind.CHARGE
        ):
            raise ValueError("Charge result requires a reserved Charge slot")
        if previous_slot.closed:
            raise ValueError("previous Charge slot must be unexecuted")
        if not self.slot.executed:
            raise ValueError("result Charge slot must be executed")
        receipt = self.slot.execution
        assert isinstance(receipt, ActionExecutionReceipt)
        if receipt.id != self.request_id:
            raise ValueError("Charge receipt does not match request")
        if receipt.source_request_id != self.request_id:
            raise ValueError("Charge receipt does not match source request")
        if receipt.result_request_id != self.resolution.request_id:
            raise ValueError("Charge receipt does not match attack result")
        if self.slot != replace(previous_slot, execution=receipt):
            raise ValueError("Charge execution may only add its receipt")
        expected_slots = tuple(
            self.slot if item.index == self.slot_index else item
            for item in previous_turn.action_slots
        )
        if current_turn != replace(previous_turn, action_slots=expected_slots):
            raise ValueError("Charge changed unrelated turn state")
        if self.round_state != replace(
            self.previous_round_state,
            active_turn=current_turn,
        ):
            raise ValueError("Charge changed unrelated round state")

    def _validate_spatial_transition(self) -> None:
        previous_actor = self.previous_spatial_state.placement_for(
            self.actor_id
        )
        target = self.previous_spatial_state.placement_for(self.target_id)
        if target.side_id == previous_actor.side_id:
            raise ValueError("Charge target must be an enemy")
        if previous_actor.zone_id != self.origin_zone_id:
            raise ValueError("previous state does not match Charge origin")
        if target.zone_id != self.destination_zone_id:
            raise ValueError("Charge must enter its target's Zone")
        if self.origin_zone_id != self.destination_zone_id and not self.previous_spatial_state.graph.are_adjacent(
            self.origin_zone_id,
            self.destination_zone_id,
        ):
            raise ValueError("base Charge target must be within Medium Range")
        expected_placements = tuple(
            SpatialEntityPlacement(
                entity_id=placement.entity_id,
                side_id=placement.side_id,
                zone_id=self.destination_zone_id,
            )
            if placement.entity_id == self.actor_id
            else placement
            for placement in self.previous_spatial_state.placements
        )
        expected_spatial_state = replace(
            self.previous_spatial_state,
            placements=expected_placements,
        )
        if self.spatial_state != expected_spatial_state:
            raise ValueError("Charge changed unrelated spatial state")

    def _validate_attack_transition(self) -> None:
        if self.resolution.request_id != self.kernel_request.id:
            raise ValueError("Charge resolution belongs to another attack")
        if self.resolution.attack.request_id != self.kernel_request.attack.id:
            raise ValueError("Charge resolution contains another Attack Test")
        if (
            self.resolution.attack.attacker_test.trace.request_id
            != self.kernel_request.attack.attacker_test.id
        ):
            raise ValueError("Charge resolution contains another attacker Test")
        if not self.kernel_request.attack.is_close_range:
            raise ValueError("Charge attack must resolve at Close Range")
        source_test = self.source_kernel_request.attack.attacker_test
        if self.attack_skill is Skill.MELEE:
            if not isinstance(self.melee_bonus, DiceModifier):
                raise TypeError("Melee Charge requires a DiceModifier")
            if self.melee_bonus.amount != 1:
                raise ValueError("Melee Charge bonus must be +1d")
            expected_test = replace(
                source_test,
                dice_modifiers=(
                    *source_test.dice_modifiers,
                    self.melee_bonus,
                ),
            )
            expected_kernel = replace(
                self.source_kernel_request,
                attack=replace(
                    self.source_kernel_request.attack,
                    attacker_test=expected_test,
                ),
            )
            if self.kernel_request != expected_kernel:
                raise ValueError("Melee Charge prepared the wrong attack")
        else:
            if self.melee_bonus is not None:
                raise ValueError("only Melee Charge receives +1d")
            if self.kernel_request != self.source_kernel_request:
                raise ValueError("non-Melee Charge changed its attack")


@dataclass(frozen=True, slots=True)
class DifficultTerrainChargeActionExecutionRequest:
    id: str
    charge_action: ChargeActionExecutionRequest
    terrain_traversal: DifficultTerrainTraversalResult
    round_state: CombatRoundState
    spatial_state: SpatialBattleState
    rule_id: str = (
        "RULE-COMBAT-014:difficult-terrain-charge-action-execution"
    )

    def __post_init__(self) -> None:
        _validate_non_empty_string(
            self.id,
            "Difficult Terrain Charge execution request id",
        )
        if not isinstance(self.charge_action, ChargeActionExecutionRequest):
            raise TypeError(
                "charge_action must be a ChargeActionExecutionRequest"
            )
        if not isinstance(
            self.terrain_traversal,
            DifficultTerrainTraversalResult,
        ):
            raise TypeError(
                "terrain_traversal must be a DifficultTerrainTraversalResult"
            )
        if not isinstance(self.round_state, CombatRoundState):
            raise TypeError("round_state must be a CombatRoundState")
        if not isinstance(self.spatial_state, SpatialBattleState):
            raise TypeError("spatial_state must be a SpatialBattleState")
        _validate_non_empty_string(self.rule_id, "rule_id")
        _validate_difficult_terrain_charge_pair(
            self.charge_action,
            self.terrain_traversal,
        )
        if self.round_state != self.charge_action.round_state:
            raise ValueError(
                "current round state must contain the unexecuted Charge slot"
            )
        if self.spatial_state != self.terrain_traversal.state:
            raise ValueError(
                "current spatial state must be the unconsumed terrain result"
            )


@dataclass(frozen=True, slots=True)
class DifficultTerrainChargeActionExecutionResult:
    request_id: str
    rule_id: str
    charge_action_request: ChargeActionExecutionRequest
    terrain_traversal: DifficultTerrainTraversalResult
    actor_id: str
    target_id: str
    slot_index: int
    speed: MovementSpeed
    attack_skill: Skill
    origin_zone_id: str
    destination_zone_id: str
    target_in_close_range: bool
    previous_conditions: ConditionState
    conditions: ConditionState
    previous_round_state: CombatRoundState
    round_state: CombatRoundState
    previous_spatial_state: SpatialBattleState
    spatial_state: SpatialBattleState
    slot: CombatActionSlot
    source_kernel_request: KernelAttackRequest
    kernel_request: KernelAttackRequest
    resolution: ResolutionResult
    melee_bonus: DiceModifier | None
    applied_rule_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_non_empty_string(
            self.request_id,
            "Difficult Terrain Charge request_id",
        )
        _validate_non_empty_string(self.rule_id, "rule_id")
        if not isinstance(
            self.charge_action_request,
            ChargeActionExecutionRequest,
        ):
            raise TypeError(
                "charge_action_request must be a ChargeActionExecutionRequest"
            )
        if not isinstance(
            self.terrain_traversal,
            DifficultTerrainTraversalResult,
        ):
            raise TypeError(
                "terrain_traversal must be a DifficultTerrainTraversalResult"
            )
        _validate_non_empty_string(self.actor_id, "actor_id")
        _validate_non_empty_string(self.target_id, "target_id")
        _validate_slot_index(self.slot_index)
        if not isinstance(self.speed, MovementSpeed):
            raise TypeError("speed must be a MovementSpeed")
        if self.speed is MovementSpeed.SLOW:
            raise ValueError("a successful Charge cannot use Slow Speed")
        if not isinstance(self.attack_skill, Skill):
            raise TypeError("attack_skill must be a Skill")
        if self.attack_skill not in _ATTACK_SKILLS:
            raise ValueError("Charge result requires an Attack Skill")
        _validate_non_empty_string(self.origin_zone_id, "origin_zone_id")
        _validate_non_empty_string(
            self.destination_zone_id,
            "destination_zone_id",
        )
        if self.target_in_close_range is not True:
            raise ValueError("Charge must finish in Close Range of its target")
        if not isinstance(self.previous_conditions, ConditionState):
            raise TypeError("previous_conditions must be a ConditionState")
        if not isinstance(self.conditions, ConditionState):
            raise TypeError("conditions must be a ConditionState")
        if not isinstance(self.previous_round_state, CombatRoundState):
            raise TypeError("previous_round_state must be a CombatRoundState")
        if not isinstance(self.round_state, CombatRoundState):
            raise TypeError("round_state must be a CombatRoundState")
        if not isinstance(self.previous_spatial_state, SpatialBattleState):
            raise TypeError(
                "previous_spatial_state must be a SpatialBattleState"
            )
        if not isinstance(self.spatial_state, SpatialBattleState):
            raise TypeError("spatial_state must be a SpatialBattleState")
        if not isinstance(self.slot, CombatActionSlot):
            raise TypeError("slot must be a CombatActionSlot")
        if not isinstance(self.source_kernel_request, KernelAttackRequest):
            raise TypeError("source_kernel_request must be a KernelAttackRequest")
        if not isinstance(self.kernel_request, KernelAttackRequest):
            raise TypeError("kernel_request must be a KernelAttackRequest")
        if not isinstance(self.resolution, ResolutionResult):
            raise TypeError("resolution must be a ResolutionResult")

        source = self.charge_action_request
        traversal = self.terrain_traversal
        _validate_difficult_terrain_charge_pair(source, traversal)
        if (
            self.actor_id != source.actor_id
            or self.target_id != source.target_id
            or self.slot_index != source.slot_index
            or self.speed is not source.speed
            or self.attack_skill is not source.attack_skill
            or self.origin_zone_id != traversal.origin_zone_id
            or self.destination_zone_id != traversal.destination_zone_id
            or self.previous_conditions != source.actor_conditions
            or self.conditions != traversal.conditions
            or self.previous_round_state != source.round_state
            or self.previous_spatial_state != traversal.state
            or self.spatial_state != traversal.state
            or self.source_kernel_request != source.kernel_request
        ):
            raise ValueError(
                "Difficult Terrain Charge result has stale provenance"
            )
        if source.actor_conditions.has(Condition.BURDENED):
            raise ValueError("Burdened creatures cannot complete a Charge")
        if source.actor_began_turn_in_enemy_close_range:
            raise ValueError("Charge cannot begin in Close Range of an enemy")
        if not source.reaches_target_close_range:
            raise ValueError("Charge must reach Close Range of its target")
        if (
            source.melee_bonus_rule_id
            != "RULE-COMBAT-009:charge-melee-bonus"
        ):
            raise ValueError("Charge result uses an unknown Melee bonus rule")
        self._validate_round_transition()
        self._validate_attack_transition()

        rule_ids = _validate_rule_ids(self.applied_rule_ids)
        required_rule_ids = {
            self.rule_id,
            source.rule_id,
            *traversal.applied_rule_ids,
        }
        if not required_rule_ids <= set(rule_ids):
            raise ValueError("Difficult Terrain Charge trace is incomplete")
        if self.melee_bonus is not None:
            if self.melee_bonus.rule_id not in rule_ids:
                raise ValueError("Charge bonus Rule ID is missing from trace")
        object.__setattr__(self, "applied_rule_ids", rule_ids)

    def _validate_round_transition(self) -> None:
        previous_turn = self.previous_round_state.active_turn
        current_turn = self.round_state.active_turn
        if previous_turn is None or current_turn is None:
            raise ValueError("Difficult Terrain Charge requires an active turn")
        if (
            previous_turn.actor_id != self.actor_id
            or current_turn.actor_id != self.actor_id
        ):
            raise ValueError("Charge actor must own both turn states")
        if self.slot_index > len(previous_turn.action_slots):
            raise ValueError("previous state does not contain the Charge slot")
        if any(
            not item.closed
            for item in previous_turn.action_slots[: self.slot_index - 1]
        ):
            raise ValueError("Charge result requires executed earlier slots")
        previous_slot = previous_turn.action_slots[self.slot_index - 1]
        if (
            previous_slot.declaration.kind is not CombatActionKind.MANOEUVRE
            or previous_slot.declaration.manoeuvre is not ManoeuvreKind.CHARGE
        ):
            raise ValueError("Charge result requires a reserved Charge slot")
        if previous_slot.closed:
            raise ValueError("previous Charge slot must be unexecuted")
        if not self.slot.executed:
            raise ValueError("result Charge slot must be executed")
        receipt = self.slot.execution
        assert isinstance(receipt, ActionExecutionReceipt)
        if (
            receipt.id != self.request_id
            or receipt.source_request_id != self.request_id
            or receipt.result_request_id != self.resolution.request_id
            or receipt.executor_rule_id != self.rule_id
        ):
            raise ValueError("terrain Charge receipt does not match provenance")
        if self.slot != replace(previous_slot, execution=receipt):
            raise ValueError("terrain Charge may only add its receipt")
        expected_slots = tuple(
            self.slot if item.index == self.slot_index else item
            for item in previous_turn.action_slots
        )
        if current_turn != replace(previous_turn, action_slots=expected_slots):
            raise ValueError("terrain Charge changed unrelated turn state")
        if self.round_state != replace(
            self.previous_round_state,
            active_turn=current_turn,
        ):
            raise ValueError("terrain Charge changed unrelated round state")

    def _validate_attack_transition(self) -> None:
        if self.resolution.request_id != self.kernel_request.id:
            raise ValueError("Charge resolution belongs to another attack")
        if self.resolution.attack.request_id != self.kernel_request.attack.id:
            raise ValueError("Charge resolution contains another Attack Test")
        if (
            self.resolution.attack.attacker_test.trace.request_id
            != self.kernel_request.attack.attacker_test.id
        ):
            raise ValueError("Charge resolution contains another attacker Test")
        if not self.kernel_request.attack.is_close_range:
            raise ValueError("Charge attack must resolve at Close Range")
        expected_staggered = self.conditions.has(Condition.STAGGERED)
        if (
            self.kernel_request.attack.attacker_is_staggered
            is not expected_staggered
        ):
            raise ValueError(
                "Charge attack has stale post-terrain Staggered state"
            )
        source_test = self.source_kernel_request.attack.attacker_test
        if self.attack_skill is Skill.MELEE:
            if not isinstance(self.melee_bonus, DiceModifier):
                raise TypeError("Melee Charge requires a DiceModifier")
            if self.melee_bonus.amount != 1:
                raise ValueError("Melee Charge bonus must be +1d")
            expected_test = replace(
                source_test,
                dice_modifiers=(
                    *source_test.dice_modifiers,
                    self.melee_bonus,
                ),
            )
            expected_kernel = replace(
                self.source_kernel_request,
                attack=replace(
                    self.source_kernel_request.attack,
                    attacker_test=expected_test,
                ),
            )
            if self.kernel_request != expected_kernel:
                raise ValueError("Melee Charge prepared the wrong attack")
        else:
            if self.melee_bonus is not None:
                raise ValueError("only Melee Charge receives +1d")
            if self.kernel_request != self.source_kernel_request:
                raise ValueError("non-Melee Charge changed its attack")


@dataclass(frozen=True, slots=True)
class LongChargeActionExecutionRequest:
    id: str
    round_state: CombatRoundState
    spatial_state: SpatialBattleState
    actor_id: str
    target_id: str
    slot_index: int
    speed: MovementSpeed
    actor_conditions: ConditionState
    attack_skill: Skill
    athletics_test: TestRequest
    kernel_request: KernelAttackRequest
    intermediate_zone_id: str
    actor_began_turn_in_enemy_close_range: bool
    reaches_target_close_range: bool
    path_entity_ids: tuple[str, ...] = ()
    crosses_obstacle: bool = False
    crosses_difficult_terrain: bool = False
    skill: Skill = Skill.ATHLETICS
    rule_id: str = "RULE-COMBAT-014:long-charge-action-execution"
    melee_bonus_rule_id: str = "RULE-COMBAT-009:charge-melee-bonus"
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        validate_acrobatic_source(self.acrobatic,self.actor_id)
        _validate_non_empty_string(self.id, "Long Charge request id")
        if not isinstance(self.round_state, CombatRoundState):
            raise TypeError("round_state must be a CombatRoundState")
        if not isinstance(self.spatial_state, SpatialBattleState):
            raise TypeError("spatial_state must be a SpatialBattleState")
        _validate_non_empty_string(self.actor_id, "actor_id")
        _validate_non_empty_string(self.target_id, "target_id")
        if self.actor_id == self.target_id:
            raise ValueError("Long Charge cannot target the actor")
        _validate_slot_index(self.slot_index)
        if not isinstance(self.speed, MovementSpeed):
            raise TypeError("speed must be a MovementSpeed")
        if not isinstance(self.actor_conditions, ConditionState):
            raise TypeError("actor_conditions must be a ConditionState")
        if not isinstance(self.attack_skill, Skill):
            raise TypeError("attack_skill must be a Skill")
        if self.attack_skill not in _ATTACK_SKILLS:
            raise ValueError("Long Charge requires an Attack Skill")
        if not isinstance(self.athletics_test, TestRequest):
            raise TypeError("athletics_test must be a TestRequest")
        if not isinstance(self.kernel_request, KernelAttackRequest):
            raise TypeError("kernel_request must be a KernelAttackRequest")
        if self.kernel_request.target_id != self.target_id:
            raise ValueError(
                "Long Charge kernel request belongs to another target"
            )
        _validate_non_empty_string(
            self.intermediate_zone_id,
            "intermediate_zone_id",
        )
        if not self.spatial_state.graph.contains(self.intermediate_zone_id):
            raise ValueError("Long Charge intermediate Zone is unknown")
        if not isinstance(self.skill, Skill):
            raise TypeError("skill must be a Skill")
        if self.skill is not Skill.ATHLETICS:
            raise ValueError("Long Charge Test must use Athletics")
        _validate_bool(
            self.actor_began_turn_in_enemy_close_range,
            "actor_began_turn_in_enemy_close_range",
        )
        _validate_bool(
            self.reaches_target_close_range,
            "reaches_target_close_range",
        )
        _validate_bool(self.crosses_obstacle, "crosses_obstacle")
        _validate_bool(
            self.crosses_difficult_terrain,
            "crosses_difficult_terrain",
        )
        _validate_non_empty_string(self.rule_id, "rule_id")
        _validate_non_empty_string(
            self.melee_bonus_rule_id,
            "melee_bonus_rule_id",
        )

        if self.round_state.round_number != self.spatial_state.round_number:
            raise ValueError("turn and spatial state must use the same round")
        active_turn = self.round_state.active_turn
        if active_turn is None:
            raise ValueError("Long Charge requires an active turn")
        if active_turn.actor_id != self.actor_id:
            raise ValueError("Long Charge belongs to another turn actor")
        actor = self.spatial_state.placement_for(self.actor_id)
        target = self.spatial_state.placement_for(self.target_id)
        if target.side_id == actor.side_id:
            raise ValueError("Long Charge target must be an enemy")

        path_entity_ids = tuple(self.path_entity_ids)
        for entity_id in path_entity_ids:
            _validate_non_empty_string(entity_id, "path entity_id")
            self.spatial_state.placement_for(entity_id)
        if len(set(path_entity_ids)) != len(path_entity_ids):
            raise ValueError("Long Charge path entity IDs must be unique")
        if self.actor_id in path_entity_ids:
            raise ValueError("Long Charge path cannot cross the actor")
        if self.target_id in path_entity_ids:
            raise ValueError(
                "Long Charge target is a destination, not a path entity"
            )
        object.__setattr__(self, "path_entity_ids", path_entity_ids)


@dataclass(frozen=True, slots=True)
class LongChargeActionExecutionResult:
    request_id: str
    rule_id: str
    actor_id: str
    target_id: str
    slot_index: int
    speed: MovementSpeed
    athletics_skill: Skill
    attack_skill: Skill
    athletics_test_request: TestRequest
    athletics_test_result: TestResult
    outcome: LongChargeOutcome
    origin_zone_id: str
    intermediate_zone_id: str
    target_zone_id: str
    target_in_close_range: bool
    previous_conditions: ConditionState
    conditions: ConditionState
    stagger_application: ConditionApplicationResult | None
    previous_round_state: CombatRoundState
    round_state: CombatRoundState
    previous_spatial_state: SpatialBattleState
    spatial_state: SpatialBattleState
    slot: CombatActionSlot
    source_kernel_request: KernelAttackRequest
    kernel_request: KernelAttackRequest
    resolution: ResolutionResult | None
    melee_bonus: DiceModifier | None
    applied_rule_ids: tuple[str, ...]
    path_entity_ids: tuple[str,...] = field(default=(),kw_only=True)
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        validate_acrobatic_trace(self.acrobatic,self.actor_id,self.applied_rule_ids)
        from towr.domain.movement_models import _validate_movement_path_source
        _validate_movement_path_source(self.previous_spatial_state,self.actor_id,self.path_entity_ids,self.acrobatic)
        _validate_non_empty_string(self.request_id, "Long Charge request_id")
        _validate_non_empty_string(self.rule_id, "rule_id")
        _validate_non_empty_string(self.actor_id, "actor_id")
        _validate_non_empty_string(self.target_id, "target_id")
        _validate_slot_index(self.slot_index)
        if not isinstance(self.speed, MovementSpeed):
            raise TypeError("speed must be a MovementSpeed")
        if self.speed is MovementSpeed.SLOW:
            raise ValueError("Long Charge cannot use Slow Speed")
        if self.athletics_skill is not Skill.ATHLETICS:
            raise ValueError("Long Charge result must use Athletics")
        if not isinstance(self.attack_skill, Skill):
            raise TypeError("attack_skill must be a Skill")
        if self.attack_skill not in _ATTACK_SKILLS:
            raise ValueError("Long Charge result requires an Attack Skill")
        if not isinstance(self.athletics_test_request, TestRequest):
            raise TypeError("athletics_test_request must be a TestRequest")
        if not isinstance(self.athletics_test_result, TestResult):
            raise TypeError("athletics_test_result must be a TestResult")
        if (
            self.athletics_test_result.trace.request_id
            != self.athletics_test_request.id
        ):
            raise ValueError("Athletics result belongs to another Test")
        if not isinstance(self.outcome, LongChargeOutcome):
            raise TypeError("outcome must be a LongChargeOutcome")
        for value, name in (
            (self.origin_zone_id, "origin_zone_id"),
            (self.intermediate_zone_id, "intermediate_zone_id"),
            (self.target_zone_id, "target_zone_id"),
        ):
            _validate_non_empty_string(value, name)
        _validate_bool(self.target_in_close_range, "target_in_close_range")
        if not isinstance(self.previous_conditions, ConditionState):
            raise TypeError("previous_conditions must be a ConditionState")
        if not isinstance(self.conditions, ConditionState):
            raise TypeError("conditions must be a ConditionState")
        if not isinstance(self.previous_round_state, CombatRoundState):
            raise TypeError("previous_round_state must be a CombatRoundState")
        if not isinstance(self.round_state, CombatRoundState):
            raise TypeError("round_state must be a CombatRoundState")
        if not isinstance(self.previous_spatial_state, SpatialBattleState):
            raise TypeError(
                "previous_spatial_state must be a SpatialBattleState"
            )
        if not isinstance(self.spatial_state, SpatialBattleState):
            raise TypeError("spatial_state must be a SpatialBattleState")
        if not isinstance(self.slot, CombatActionSlot):
            raise TypeError("slot must be a CombatActionSlot")
        if not isinstance(self.source_kernel_request, KernelAttackRequest):
            raise TypeError("source_kernel_request must be a KernelAttackRequest")
        if not isinstance(self.kernel_request, KernelAttackRequest):
            raise TypeError("kernel_request must be a KernelAttackRequest")
        if self.resolution is not None and not isinstance(
            self.resolution,
            ResolutionResult,
        ):
            raise TypeError("resolution must be a ResolutionResult or None")

        self._validate_round_transition()
        self._validate_spatial_transition()
        self._validate_outcome_transition()
        rule_ids = _validate_rule_ids(self.applied_rule_ids)
        if self.rule_id not in rule_ids:
            raise ValueError("Long Charge Rule ID is missing from trace")
        if not set(self.athletics_test_result.trace.applied_rule_ids) <= set(
            rule_ids
        ):
            raise ValueError("Athletics modifier Rule ID is missing from trace")
        if self.stagger_application is not None and not set(
            self.stagger_application.applied_rule_ids
        ) <= set(rule_ids):
            raise ValueError("Staggered Rule ID is missing from trace")
        if self.melee_bonus is not None and self.melee_bonus.rule_id not in rule_ids:
            raise ValueError("Charge bonus Rule ID is missing from trace")
        object.__setattr__(self, "applied_rule_ids", rule_ids)

    @property
    def succeeded(self) -> bool:
        return self.outcome is LongChargeOutcome.REACHED_TARGET_AND_ATTACKED

    def _validate_round_transition(self) -> None:
        round_number = self.previous_round_state.round_number
        if (
            self.round_state.round_number != round_number
            or self.previous_spatial_state.round_number != round_number
            or self.spatial_state.round_number != round_number
        ):
            raise ValueError("Long Charge result must remain in one round")
        previous_turn = self.previous_round_state.active_turn
        current_turn = self.round_state.active_turn
        if previous_turn is None or current_turn is None:
            raise ValueError("Long Charge result requires an active turn")
        if (
            previous_turn.actor_id != self.actor_id
            or current_turn.actor_id != self.actor_id
        ):
            raise ValueError("Long Charge actor must own both turn states")
        if self.slot_index > len(previous_turn.action_slots):
            raise ValueError("previous state lacks the Long Charge slot")
        if any(
            not item.closed
            for item in previous_turn.action_slots[: self.slot_index - 1]
        ):
            raise ValueError("Long Charge requires executed earlier slots")
        previous_slot = previous_turn.action_slots[self.slot_index - 1]
        if (
            previous_slot.declaration.kind is not CombatActionKind.MANOEUVRE
            or previous_slot.declaration.manoeuvre is not ManoeuvreKind.CHARGE
        ):
            raise ValueError("Long Charge requires a reserved Charge slot")
        if previous_slot.closed:
            raise ValueError("previous Long Charge slot must be unexecuted")
        if not self.slot.executed:
            raise ValueError("result Long Charge slot must be executed")
        receipt = self.slot.execution
        assert isinstance(receipt, ActionExecutionReceipt)
        expected_result_id = (
            self.resolution.request_id
            if self.resolution is not None
            else self.request_id
        )
        if (
            receipt.id != self.request_id
            or receipt.source_request_id != self.request_id
            or receipt.result_request_id != expected_result_id
            or receipt.executor_rule_id != self.rule_id
        ):
            raise ValueError("Long Charge receipt is inconsistent")
        if self.slot != replace(previous_slot, execution=receipt):
            raise ValueError("Long Charge execution may only add its receipt")
        expected_slots = tuple(
            self.slot if item.index == self.slot_index else item
            for item in previous_turn.action_slots
        )
        if current_turn != replace(previous_turn, action_slots=expected_slots):
            raise ValueError("Long Charge changed unrelated turn state")
        if self.round_state != replace(
            self.previous_round_state,
            active_turn=current_turn,
        ):
            raise ValueError("Long Charge changed unrelated round state")

    def _validate_spatial_transition(self) -> None:
        previous_actor = self.previous_spatial_state.placement_for(
            self.actor_id
        )
        target = self.previous_spatial_state.placement_for(self.target_id)
        if target.side_id == previous_actor.side_id:
            raise ValueError("Long Charge target must be an enemy")
        if previous_actor.zone_id != self.origin_zone_id:
            raise ValueError("previous state does not match Long Charge origin")
        if target.zone_id != self.target_zone_id:
            raise ValueError("target Zone changed during Long Charge")
        graph = self.previous_spatial_state.graph
        if graph.are_adjacent(self.origin_zone_id, self.target_zone_id):
            raise ValueError("Long Charge target must not be at Medium Range")
        if not graph.are_adjacent(
            self.origin_zone_id,
            self.intermediate_zone_id,
        ) or not graph.are_adjacent(
            self.intermediate_zone_id,
            self.target_zone_id,
        ):
            raise ValueError("Long Charge route must cross exactly two links")
        final_zone_id = (
            self.target_zone_id if self.succeeded else self.intermediate_zone_id
        )
        expected_placements = tuple(
            SpatialEntityPlacement(
                entity_id=placement.entity_id,
                side_id=placement.side_id,
                zone_id=final_zone_id,
            )
            if placement.entity_id == self.actor_id
            else placement
            for placement in self.previous_spatial_state.placements
        )
        expected_state = replace(
            self.previous_spatial_state,
            placements=expected_placements,
        )
        if self.spatial_state != expected_state:
            raise ValueError("Long Charge changed unrelated spatial state")

    def _validate_outcome_transition(self) -> None:
        if self.athletics_test_result.succeeded != self.succeeded:
            raise ValueError("Long Charge outcome contradicts Athletics")
        if self.succeeded:
            self._validate_success_transition()
        else:
            self._validate_failure_transition()

    def _validate_success_transition(self) -> None:
        if not self.target_in_close_range:
            raise ValueError("successful Long Charge must reach Close Range")
        if self.conditions != self.previous_conditions:
            raise ValueError("successful Long Charge changed Conditions")
        if self.stagger_application is not None:
            raise ValueError("successful Long Charge cannot apply Staggered")
        if not isinstance(self.resolution, ResolutionResult):
            raise TypeError("successful Long Charge requires an attack result")
        if self.resolution.request_id != self.kernel_request.id:
            raise ValueError("Long Charge resolved another kernel request")
        if self.resolution.attack.request_id != self.kernel_request.attack.id:
            raise ValueError("Long Charge resolution contains another attack")
        if (
            self.resolution.attack.attacker_test.trace.request_id
            != self.kernel_request.attack.attacker_test.id
        ):
            raise ValueError("Long Charge resolution contains another Test")
        if not self.kernel_request.attack.is_close_range:
            raise ValueError("Long Charge attack must resolve at Close Range")
        source_test = self.source_kernel_request.attack.attacker_test
        if self.attack_skill is Skill.MELEE:
            if not isinstance(self.melee_bonus, DiceModifier):
                raise TypeError("Melee Long Charge requires a DiceModifier")
            if self.melee_bonus.amount != 1:
                raise ValueError("Melee Long Charge bonus must be +1d")
            expected_test = replace(
                source_test,
                dice_modifiers=(*source_test.dice_modifiers, self.melee_bonus),
            )
            expected_kernel = replace(
                self.source_kernel_request,
                attack=replace(
                    self.source_kernel_request.attack,
                    attacker_test=expected_test,
                ),
            )
            if self.kernel_request != expected_kernel:
                raise ValueError("Melee Long Charge prepared the wrong attack")
        else:
            if self.melee_bonus is not None:
                raise ValueError("only Melee Long Charge receives +1d")
            if self.kernel_request != self.source_kernel_request:
                raise ValueError("non-Melee Long Charge changed its attack")

    def _validate_failure_transition(self) -> None:
        if self.target_in_close_range:
            raise ValueError("failed Long Charge cannot reach Close Range")
        if self.resolution is not None:
            raise ValueError("failed Long Charge cannot resolve an attack")
        if self.melee_bonus is not None:
            raise ValueError("failed Long Charge cannot apply an attack bonus")
        if self.kernel_request != self.source_kernel_request:
            raise ValueError("failed Long Charge cannot prepare an attack")
        application = self.stagger_application
        if not isinstance(application, ConditionApplicationResult):
            raise TypeError("failed Long Charge requires Staggered application")
        if application.condition is not Condition.STAGGERED:
            raise ValueError("failed Long Charge must apply only Staggered")
        if application.request_id != f"{self.request_id}:staggered":
            raise ValueError("Staggered application belongs to another Charge")
        if application.source_rule_id != self.rule_id:
            raise ValueError("Staggered application has another source")
        if application.blocked or application.blocked_by_rule_id is not None:
            raise ValueError("Long Charge Staggered cannot be blocked")
        was_staggered = self.previous_conditions.has(Condition.STAGGERED)
        expected_outcome = (
            LongChargeOutcome.STOPPED_SHORT_ALREADY_STAGGERED
            if was_staggered
            else LongChargeOutcome.STOPPED_SHORT_STAGGERED
        )
        if self.outcome is not expected_outcome:
            raise ValueError("failed Long Charge outcome is inconsistent")
        if application.was_already_present is not was_staggered:
            raise ValueError("Staggered application has inconsistent state")
        expected_conditions = self.previous_conditions.with_condition(
            Condition.STAGGERED
        )
        if application.state != expected_conditions:
            raise ValueError("Staggered application changed unrelated Conditions")
        if self.conditions != expected_conditions:
            raise ValueError("failed Long Charge changed unrelated Conditions")


def _validate_difficult_terrain_charge_pair(
    charge: ChargeActionExecutionRequest,
    traversal: DifficultTerrainTraversalRequest | DifficultTerrainTraversalResult,
) -> None:
    replace(charge)
    replace(traversal)
    terrain_request = traversal.source_request if isinstance(traversal, DifficultTerrainTraversalResult) else traversal
    target = charge.spatial_state.placement_for(charge.target_id)
    if charge.rule_id != "RULE-COMBAT-014:charge-action-execution":
        raise ValueError("Charge uses an unknown source rule")
    if not charge.crosses_difficult_terrain:
        raise ValueError("Charge must declare Difficult Terrain")
    if (
        charge.round_state != terrain_request.round_state
        or charge.spatial_state != terrain_request.state
        or charge.actor_id != terrain_request.actor_id
        or charge.actor_conditions != terrain_request.actor_conditions
        or target.zone_id != terrain_request.destination_zone_id
        or charge.path_entity_ids != terrain_request.path_entity_ids
        or charge.acrobatic != terrain_request.acrobatic
        or charge.crosses_obstacle is not terrain_request.crosses_obstacle
    ):
        raise ValueError(
            "Charge and terrain traversal have different provenance"
        )


def _validate_rule_ids(values: tuple[str, ...]) -> tuple[str, ...]:
    rule_ids = tuple(values)
    if not rule_ids:
        raise ValueError("applied_rule_ids must not be empty")
    for rule_id in rule_ids:
        _validate_non_empty_string(rule_id, "applied Rule ID")
    if len(set(rule_ids)) != len(rule_ids):
        raise ValueError("applied_rule_ids must be unique")
    return rule_ids


def _validate_slot_index(value: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError("slot_index must be an integer")
    if value not in (1, 2):
        raise ValueError("slot_index must be 1 or 2")


def _validate_non_empty_string(value: str, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")


def _validate_bool(value: bool, name: str) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean")
