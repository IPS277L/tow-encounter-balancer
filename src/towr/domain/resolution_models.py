from __future__ import annotations

from towr.domain.talisman_protection_models import TalismanProtectionRoll

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING, Any
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.talent_acrobatic_models import (
    AcrobaticSource, AcrobaticFallReduction, validate_acrobatic_source, validate_acrobatic_trace,
)

from towr.domain.attack_models import (
    AttackRequest,
    AttackResult,
    AttackOutcome,
    ConditionAfterGiveGroundSpec,
    ConditionOnGiveGroundOrWoundSpec,
    HazardImpactSpec,
    DamageImpactSpec,
    ImpactOutcome,
)
from towr.domain.brawn_impact_models import (
    BrawnDisplacementImpactSpec, BrawnDisplacementImpactResult, BrawnDisplacementRequest,
)
from towr.domain.condition_models import (
    Condition,
    ConditionApplicationResult,
    ConditionState,
    EffectApplicationResult,
    EffectClassification,
    EffectImmunity,
    RepeatedConditionReplacement,
    StaggerResult,
)
from towr.domain.injury_models import (
    AdditionalProfileWound,
    CharacterInjuryState,
    CharacterWoundResult,
    FixedWoundSelection,
    MonstrosityImpactResult,
    MinionStaggerDefeatCause,
    MinionStaggerDefeatResult,
    MinionStaggerDefeatSpec,
    ProfileInjuryState,
    ProfileStateChangeRequest,
    ProfileWoundResult,
    WoundChoiceRequest,
    WoundConsequenceRequest,
    WoundDiceModifier,
    WoundEntryId,
    WoundEffectResult,
    WoundEnduranceTestRequest,
    WoundNegationOption,
    WoundRestriction,
    WoundRestrictionEffect,
)
from towr.domain.magic_models import (
    SpellCastExecutionResult,
    SpellEffectApplicationRequest,
)
from towr.domain.npc_effect_models import DropHeldHandItemRequest
from towr.domain.bilocation_impact_models import BilocationImpactTarget, BilocationImpactReveal
from towr.domain.spatial_models import SpatialBattleState, SpatialEntityPlacement
from towr.domain.test_models import Skill, TestQuality, TestRequest, TestResult
from towr.domain.wound_interception_models import DeferredCharacterWound

if TYPE_CHECKING:
    from towr.domain.exacting_test_models import ExactingTestContributionResult
    from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
    from towr.domain.faith_ranald_fall_models import RanaldFallReduction
    from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
    from towr.domain.wound_lifecycle_models import (
        CharacterWoundLifecycleCompletionResult,
        CharacterWoundLifecycleRollResult,
    )
else:
    CharacterWoundLifecycleCompletionResult = Any
    CharacterWoundLifecycleRollResult = Any


class TargetInjuryPolicy(str, Enum):
    PLAYER = "player"
    CHAMPION = "champion"
    MINION = "minion"
    BRUTE = "brute"
    MONSTROSITY = "monstrosity"


class ZoneHazardPersistence(str, Enum):
    TRANSIENT = "transient"
    UNTIL_BATTLE_END = "until_battle_end"


class GiveGroundDestinationPreference(str, Enum):
    ANY_VALID_ADJACENT = "any_valid_adjacent"
    VERTICAL_MIDAIR_IF_ABLE = "vertical_midair_if_able"


class MonstrosityReactionOutcome(str, Enum):
    GIVE_GROUND = "give_ground"
    SUFFER_WOUND = "suffer_wound"
    FALL_PRONE = "fall_prone"
    ALREADY_PRONE = "already_prone"
    REGENERATION_SUPPRESSED = "regeneration_suppressed"


class MonstrousRegenerationChoice(str, Enum):
    REGENERATE = "regenerate"
    SKIP = "skip"


class MonstrousRegenerationOutcome(str, Enum):
    HEALED = "healed"
    DECLINED = "declined"
    SUPPRESSED_AND_CONSUMED = "suppressed_and_consumed"
    UNAVAILABLE_UNWOUNDED = "unavailable_unwounded"
    UNAVAILABLE_FIRE_WOUNDS = "unavailable_fire_wounds"


class BoneDragonRider(str, Enum):
    LICHE = "liche"
    TOMB_KING = "tomb_king"


class UndeadMonstrosityReactionChoice(str, Enum):
    SUFFER_WOUND = "suffer_wound"
    GIVE_GROUND = "give_ground"
    FALL_PRONE = "fall_prone"


@dataclass(frozen=True, slots=True)
class AttackerStaggerRequest:
    attack_id: str
    rule_id: str = "RULE-COMBAT-007:close-miss"


@dataclass(frozen=True, slots=True)
class GiveGroundRequest:
    resolution_id: str
    rule_id: str = "RULE-HEALTH-003:give-ground"
    destination_preference: GiveGroundDestinationPreference = (
        GiveGroundDestinationPreference.ANY_VALID_ADJACENT
    )

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.resolution_id, "resolution_id")
        _validate_non_empty_string(self.rule_id, "rule_id")
        if not isinstance(
            self.destination_preference,
            GiveGroundDestinationPreference,
        ):
            raise TypeError(
                "destination_preference must be a "
                "GiveGroundDestinationPreference"
            )


@dataclass(frozen=True, slots=True)
class GiveGroundResolutionRequest:
    source: GiveGroundRequest
    state: SpatialBattleState
    mover_id: str
    destination_zone_id: str
    mover_conditions: ConditionState
    away_from_entity_id: str | None = None
    path_entity_ids: tuple[str, ...] = field(default_factory=tuple)
    crosses_obstacle: bool = False
    crosses_difficult_terrain: bool = False
    enemy_entity_ids: tuple[str,...] | None = field(default=None,kw_only=True)
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)
    resolute: AcquiredTalent | None = field(default=None, kw_only=True)
    valour: AcquiredTalent | None = field(default=None, kw_only=True)
    close_before: tuple[str, ...] = field(default=(), kw_only=True)
    close_after: tuple[str, ...] = field(default=(), kw_only=True)
    ally_entity_ids: tuple[str, ...] = field(default=(), kw_only=True)
    away_from_zone_id: str | None = field(default=None, kw_only=True)
    monstrosity_enemy_ids: tuple[str, ...] | None = field(default=None, kw_only=True)
    has_given_ground_this_turn: bool | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        validate_acrobatic_source(self.acrobatic,self.mover_id)
        if not isinstance(self.source, GiveGroundRequest):
            raise TypeError("source must be a GiveGroundRequest")
        if self.source.destination_preference is GiveGroundDestinationPreference.VERTICAL_MIDAIR_IF_ABLE:
            _validate_bool(self.has_given_ground_this_turn, "Monstrous Flight turn usage")
        elif self.has_given_ground_this_turn is not None:
            raise ValueError("turn-scoped retreat usage requires Monstrous Flight")
        if not isinstance(self.state, SpatialBattleState):
            raise TypeError("state must be a SpatialBattleState")
        _validate_non_empty_string(self.mover_id, "mover_id")
        _validate_non_empty_string(
            self.destination_zone_id,
            "destination_zone_id",
        )
        if not isinstance(self.mover_conditions, ConditionState):
            raise TypeError("mover_conditions must be a ConditionState")
        if self.away_from_entity_id is not None:
            _validate_non_empty_string(
                self.away_from_entity_id,
                "away_from_entity_id",
            )
            if self.away_from_entity_id == self.mover_id:
                raise ValueError("mover cannot Give Ground away from itself")
        if self.away_from_zone_id is not None:
            _validate_non_empty_string(self.away_from_zone_id, "away_from_zone_id")
            if (self.away_from_entity_id is not None or not self.state.graph.contains(self.away_from_zone_id)
                    or self.within_zone):
                raise ValueError("Give Ground from a fixed point requires an actual Zone and outward movement")
        path_entity_ids = tuple(self.path_entity_ids)
        for entity_id in path_entity_ids:
            _validate_non_empty_string(entity_id, "path entity_id")
        if len(set(path_entity_ids)) != len(path_entity_ids):
            raise ValueError("path entity IDs must be unique")
        if self.mover_id in path_entity_ids:
            raise ValueError("Give Ground path cannot cross the mover")
        object.__setattr__(self, "path_entity_ids", path_entity_ids)
        _validate_bool(self.crosses_obstacle, "crosses_obstacle")
        _validate_bool(
            self.crosses_difficult_terrain,
            "crosses_difficult_terrain",
        )
        if self.enemy_entity_ids is not None:
            if type(self.enemy_entity_ids) is not tuple:
                raise TypeError('Give Ground enemies require an exact source-owned tuple')
            if len(set(self.enemy_entity_ids))!=len(self.enemy_entity_ids):
                raise ValueError('Give Ground enemy entities must be distinct')
            mover=self.state.placement_for(self.mover_id)
            for entity_id in self.enemy_entity_ids:
                if type(entity_id) is not str or not entity_id.strip():
                    raise TypeError('Give Ground enemy entities require exact nonempty IDs')
                placement=self.state.placement_for(entity_id)
                if entity_id==self.mover_id or placement.side_id==mover.side_id:
                    raise ValueError('Give Ground enemy entities must belong to an opposing side')
        if self.monstrosity_enemy_ids is not None:
            if (type(self.monstrosity_enemy_ids) is not tuple
                    or len(set(self.monstrosity_enemy_ids)) != len(self.monstrosity_enemy_ids)
                    or any(type(actor) is not str or not self.is_enemy_entity(actor) for actor in self.monstrosity_enemy_ids)):
                raise ValueError('Monstrosity retreat requires its actual opposing Monstrosities')
        for talent, identifier in ((self.resolute, TalentId.RESOLUTE), (self.valour, TalentId.VALOUR_OF_AGES)):
            if talent is not None:
                if type(talent) is not AcquiredTalent or talent.id is not identifier:
                    raise TypeError('Give Ground requires its exact acquired Talent')
                replace(talent)
        mover = self.state.placement_for(self.mover_id)
        for ids, zone in ((self.close_before, mover.zone_id), (self.close_after, self.destination_zone_id),
                          (self.ally_entity_ids, self.destination_zone_id)):
            if type(ids) is not tuple or len(set(ids)) != len(ids):
                raise ValueError('Give Ground position witnesses must be distinct ordered IDs')
            for actor in ids:
                _validate_non_empty_string(actor, 'Give Ground position witness')
                if actor == self.mover_id or self.state.placement_for(actor).zone_id != zone:
                    raise ValueError('Give Ground position witness must belong to its actual Zone')
        if any(self.state.placement_for(actor).side_id != mover.side_id for actor in self.ally_entity_ids):
            raise ValueError('Give Ground allies must belong to the same side')
        if self.within_zone and (self.resolute is None or not self.close_before or self.close_after
                or self.away_from_entity_id is not None and self.away_from_entity_id not in self.close_before):
            raise ValueError('within-Zone Give Ground needs Resolute and actual retreat from Close to Short')

    @property
    def within_zone(self) -> bool:
        return self.state.placement_for(self.mover_id).zone_id == self.destination_zone_id

    @property
    def prevents_zone_broken(self) -> bool:
        return ((self.monstrosity_enemy_ids is not None and not any(
                    self.state.placement_for(actor).zone_id == self.destination_zone_id for actor in self.monstrosity_enemy_ids))
                or (self.resolute is not None and not any(self.is_enemy_entity(actor) for actor in self.close_after))
                or (self.valour is not None and bool(self.ally_entity_ids)))

    def is_enemy_entity(self,entity_id: str) -> bool:
        """Explicit live creatures, or the generic all-foreign-sides assumption."""
        placement=self.state.placement_for(entity_id)
        if self.enemy_entity_ids is not None:
            return entity_id in self.enemy_entity_ids
        mover=self.state.placement_for(self.mover_id)
        return entity_id!=self.mover_id and placement.side_id!=mover.side_id


@dataclass(frozen=True, slots=True)
class GiveGroundResolutionResult:
    source: GiveGroundRequest
    mover_id: str
    origin_zone_id: str
    destination_zone_id: str
    previous_state: SpatialBattleState
    state: SpatialBattleState
    conditions: ConditionState
    condition_application: ConditionApplicationResult | None
    entered_enemy_zone: bool
    applied_rule_ids: tuple[str, ...]
    source_request: GiveGroundResolutionRequest | None = None
    acrobatic: AcrobaticSource | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        validate_acrobatic_trace(self.acrobatic,self.mover_id,self.applied_rule_ids)
        if self.acrobatic is not None and self.source_request is None:
            raise ValueError('Acrobatic Give Ground requires its complete path/source request')
        if not isinstance(self.source, GiveGroundRequest):
            raise TypeError("source must be a GiveGroundRequest")
        _validate_non_empty_string(self.mover_id, "mover_id")
        _validate_non_empty_string(self.origin_zone_id, "origin_zone_id")
        _validate_non_empty_string(
            self.destination_zone_id,
            "destination_zone_id",
        )
        within_zone = self.origin_zone_id == self.destination_zone_id
        if within_zone and (type(self.source_request) is not GiveGroundResolutionRequest
                or not self.source_request.within_zone or self.source_request.resolute is None):
            raise ValueError('within-Zone Give Ground requires its complete Resolute request')
        if not isinstance(self.previous_state, SpatialBattleState):
            raise TypeError("previous_state must be a SpatialBattleState")
        if not isinstance(self.state, SpatialBattleState):
            raise TypeError("state must be a SpatialBattleState")
        if self.previous_state.graph != self.state.graph:
            raise ValueError("Give Ground cannot replace the Zone graph")
        if self.previous_state.round_number != self.state.round_number:
            raise ValueError("Give Ground cannot advance the round")
        if not self.state.graph.contains(self.origin_zone_id):
            raise ValueError("result origin is not in the Zone graph")
        if not self.state.graph.contains(self.destination_zone_id):
            raise ValueError("result destination is not in the Zone graph")
        if not within_zone and not self.state.graph.are_adjacent(
            self.origin_zone_id,
            self.destination_zone_id,
        ):
            raise ValueError("result movement is not between adjacent Zones")
        previous_mover = self.previous_state.placement_for(self.mover_id)
        if previous_mover.zone_id != self.origin_zone_id:
            raise ValueError("previous state does not match result origin")
        mover = self.state.placement_for(self.mover_id)
        if mover.zone_id != self.destination_zone_id:
            raise ValueError("result state does not contain completed movement")
        expected_placements = tuple(
            SpatialEntityPlacement(
                entity_id=placement.entity_id,
                side_id=placement.side_id,
                zone_id=self.destination_zone_id,
            )
            if placement.entity_id == self.mover_id
            else placement
            for placement in self.previous_state.placements
        )
        if self.state.placements != expected_placements:
            raise ValueError("Give Ground result changed unrelated placements")
        expected_usage = tuple(dict.fromkeys((
            *self.previous_state.gave_ground_entity_ids, self.mover_id,
        )))
        if self.source.destination_preference is GiveGroundDestinationPreference.VERTICAL_MIDAIR_IF_ABLE:
            if (type(self.source_request) is not GiveGroundResolutionRequest
                    or self.source_request.has_given_ground_this_turn is not False):
                raise ValueError('Monstrous Flight requires its actual unused turn retreat source')
        elif self.mover_id in self.previous_state.gave_ground_entity_ids:
            raise ValueError('ordinary Give Ground cannot repeat in the same round')
        if self.state.gave_ground_entity_ids != expected_usage:
            raise ValueError("result state does not record exact Give Ground usage")
        if (
            self.state.free_move_used_entity_ids
            != self.previous_state.free_move_used_entity_ids
        ):
            raise ValueError("Give Ground cannot change free movement usage")
        if (
            self.state.difficult_terrain_tested_entity_ids
            != self.previous_state.difficult_terrain_tested_entity_ids
        ):
            raise ValueError("Give Ground cannot change Difficult Terrain usage")
        if not isinstance(self.conditions, ConditionState):
            raise TypeError("conditions must be a ConditionState")
        if self.condition_application is not None:
            if not isinstance(
                self.condition_application,
                ConditionApplicationResult,
            ):
                raise TypeError(
                    "condition_application must be a "
                    "ConditionApplicationResult"
                )
            if self.condition_application.condition is not Condition.BROKEN:
                raise ValueError("Give Ground can only apply Broken")
            if self.condition_application.state != self.conditions:
                raise ValueError(
                    "condition application does not match result conditions"
                )
        _validate_bool(self.entered_enemy_zone, "entered_enemy_zone")
        actual_enemy_zone = not within_zone and any(
            (self.source_request.is_enemy_entity(placement.entity_id)
                if type(self.source_request) is GiveGroundResolutionRequest else
                placement.entity_id != self.mover_id and placement.side_id != mover.side_id)
            for placement in self.state.placements_in(
                self.destination_zone_id
            )
        )
        if self.entered_enemy_zone != actual_enemy_zone:
            raise ValueError(
                "enemy-Zone flag does not match result placement state"
            )
        apply_broken = self.entered_enemy_zone and (self.source_request is None
            or not self.source_request.prevents_zone_broken)
        if apply_broken != (self.condition_application is not None):
            raise ValueError(
                "enemy-Zone flag must match Broken condition application"
            )
        applied_rule_ids = tuple(self.applied_rule_ids)
        if len(set(applied_rule_ids)) != len(applied_rule_ids):
            raise ValueError("applied_rule_ids must be unique")
        for rule_id in applied_rule_ids:
            _validate_non_empty_string(rule_id, "applied rule_id")
        if self.source.rule_id not in applied_rule_ids:
            raise ValueError("result must trace its source Give Ground rule")
        object.__setattr__(self, "applied_rule_ids", applied_rule_ids)
        if self.source_request is not None:
            request = self.source_request
            if not isinstance(request, GiveGroundResolutionRequest):
                raise TypeError("source_request must be a GiveGroundResolutionRequest")
            replace(request)
            if (request.source != self.source or request.state != self.previous_state
                    or request.mover_id != self.mover_id or request.destination_zone_id != self.destination_zone_id
                    or request.acrobatic != self.acrobatic):
                raise ValueError("Give Ground result differs from its source request")
            expected_conditions = (request.mover_conditions.with_condition(Condition.BROKEN)
                                   if apply_broken else request.mover_conditions)
            if self.conditions != expected_conditions:
                raise ValueError("Give Ground result changed unrelated source Conditions")
            application = self.condition_application
            if application is not None:
                from towr.domain.condition_models import ConditionApplicationRequest
                from towr.rules.condition_effect_resolution import resolve_condition_application
                expected = resolve_condition_application(ConditionApplicationRequest(
                    f'{self.source.resolution_id}:{self.mover_id}:enemy-zone-broken',
                    request.mover_conditions, Condition.BROKEN, 'RULE-COMBAT-015:give-ground'))
                if application != expected:
                    raise ValueError('Give Ground Broken application differs from source')


@dataclass(frozen=True, slots=True)
class ConditionAfterGiveGroundRequest:
    resolution_id: str
    condition: Condition
    rule_id: str
    classification: EffectClassification = EffectClassification.UNCLASSIFIED
    target_effect_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    broken_recovery_threshold: int = field(default=1, kw_only=True)

    def __post_init__(self) -> None:
        if (type(self.broken_recovery_threshold) is not int or self.broken_recovery_threshold < 1
                or self.broken_recovery_threshold > 1 and self.condition is not Condition.BROKEN):
            raise ValueError('only Broken can impose an elevated recovery threshold')
        _validate_non_empty_string(self.resolution_id, "resolution_id")
        if not isinstance(self.condition, Condition):
            raise TypeError("condition must be a Condition")
        if self.condition is Condition.STAGGERED:
            raise ValueError(
                "Staggered after Give Ground requires the Stagger impact policy"
            )
        _validate_non_empty_string(self.rule_id, "rule_id")
        if not isinstance(self.classification, EffectClassification):
            raise TypeError(
                "classification must be an EffectClassification"
            )
        object.__setattr__(
            self,
            "target_effect_immunities",
            _normalize_effect_immunities(self.target_effect_immunities),
        )


@dataclass(frozen=True, slots=True)
class NearbyTargetsStaggerRequest:
    """Stagger every other creature that was near the primary target on hit."""

    resolution_id: str
    rule_id: str

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.resolution_id, "resolution_id")
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class MonstrousFlightReactionSpec:
    rule_id: str

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class UnsteadyReactionSpec:
    rule_id: str

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class MonstrousRegenerationReactionSpec:
    rule_id: str

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class UndeadMonstrosityReactionSpec:
    rule_id: str

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.rule_id, "rule_id")


MonstrosityReactionSpec = (
    MonstrousFlightReactionSpec
    | UnsteadyReactionSpec
    | MonstrousRegenerationReactionSpec
    | UndeadMonstrosityReactionSpec
)
_MONSTROSITY_REACTION_SPEC_TYPES = (
    MonstrousFlightReactionSpec,
    UnsteadyReactionSpec,
    MonstrousRegenerationReactionSpec,
    UndeadMonstrosityReactionSpec,
)


@dataclass(frozen=True, slots=True)
class MonstrousFlightReactionContext:
    has_given_ground_this_turn: bool
    can_give_ground: bool

    def __post_init__(self) -> None:
        _validate_bool(
            self.has_given_ground_this_turn,
            "has_given_ground_this_turn",
        )
        _validate_bool(self.can_give_ground, "can_give_ground")


@dataclass(frozen=True, slots=True)
class UndeadMonstrosityReactionContext:
    rider: BoneDragonRider
    has_given_ground_this_round: bool
    can_give_ground: bool

    def __post_init__(self) -> None:
        if not isinstance(self.rider, BoneDragonRider):
            raise TypeError("rider must be a BoneDragonRider")
        _validate_bool(
            self.has_given_ground_this_round,
            "has_given_ground_this_round",
        )
        _validate_bool(self.can_give_ground, "can_give_ground")


MonstrosityReactionContext = (
    MonstrousFlightReactionContext | UndeadMonstrosityReactionContext
)


@dataclass(frozen=True, slots=True)
class MonstrosityReactionRequest:
    resolution_id: str
    reaction: MonstrosityReactionSpec
    additional_profile_wounds: tuple[AdditionalProfileWound, ...] = field(
        default_factory=tuple
    )
    give_ground_or_wound_effects: tuple[
        ConditionOnGiveGroundOrWoundSpec, ...
    ] = field(default_factory=tuple)
    target_effect_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    wound_negation_options: tuple[WoundNegationOption, ...] = field(default=(), kw_only=True)

    target_id: str | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.resolution_id, "resolution_id")
        if self.target_id is not None:_validate_non_empty_string(self.target_id,"actual Monstrosity target")
        options = tuple(self.wound_negation_options)
        if any(type(option) is not WoundNegationOption for option in options):
            raise TypeError('Monstrosity Wound negation requires exact typed options')
        for option in options:
            replace(option)
        if len({option.rule_id for option in options}) != len(options):
            raise ValueError('Monstrosity Wound negation options cannot repeat')
        object.__setattr__(self, 'wound_negation_options', options)
        if not isinstance(self.reaction, _MONSTROSITY_REACTION_SPEC_TYPES):
            raise TypeError("reaction must be a MonstrosityReactionSpec")
        additional_wounds = tuple(self.additional_profile_wounds)
        if not all(
            isinstance(item, AdditionalProfileWound)
            for item in additional_wounds
        ):
            raise TypeError(
                "additional_profile_wounds must contain "
                "AdditionalProfileWound values"
            )
        object.__setattr__(
            self,
            "additional_profile_wounds",
            additional_wounds,
        )
        effects = tuple(self.give_ground_or_wound_effects)
        if not all(
            isinstance(item, ConditionOnGiveGroundOrWoundSpec)
            for item in effects
        ):
            raise TypeError(
                "give_ground_or_wound_effects must contain "
                "ConditionOnGiveGroundOrWoundSpec values"
            )
        rule_ids = tuple(item.rule_id for item in effects)
        if len(set(rule_ids)) != len(rule_ids):
            raise ValueError("outcome Condition rule_ids must be unique")
        object.__setattr__(
            self,
            "give_ground_or_wound_effects",
            effects,
        )
        object.__setattr__(
            self,
            "target_effect_immunities",
            _normalize_effect_immunities(self.target_effect_immunities),
        )


@dataclass(frozen=True, slots=True)
class MonstrosityReactionResolutionRequest:
    id: str
    source: MonstrosityReactionRequest
    state: ProfileInjuryState
    context: MonstrosityReactionContext | None = None

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Monstrosity reaction request id")
        if not isinstance(self.source, MonstrosityReactionRequest):
            raise TypeError("source must be a MonstrosityReactionRequest")
        if not isinstance(self.state, ProfileInjuryState):
            raise TypeError("state must be a ProfileInjuryState")
        if isinstance(self.source.reaction, MonstrousFlightReactionSpec):
            if not isinstance(self.context, MonstrousFlightReactionContext):
                raise TypeError(
                    "Monstrous Flight requires "
                    "MonstrousFlightReactionContext"
                )
        elif isinstance(
            self.source.reaction,
            UndeadMonstrosityReactionSpec,
        ):
            if self.context is not None and not isinstance(
                self.context,
                UndeadMonstrosityReactionContext,
            ):
                raise TypeError(
                    "Undead Monstrosity requires mounted context or None"
                )
        elif self.context is not None:
            raise ValueError(
                "reaction context is not valid for this Reaction"
            )


@dataclass(frozen=True, slots=True)
class ZoneHazardRequest:
    """Describe a Hazard applied to every selected creature in one Zone."""

    resolution_id: str
    rating: int
    avoidance_skill: Skill
    rule_id: str
    inflicts_wound: bool
    failure_conditions: tuple[Condition, ...]
    classification: EffectClassification = EffectClassification.UNCLASSIFIED
    repeated_condition_replacements: tuple[
        RepeatedConditionReplacement, ...
    ] = field(default_factory=tuple)
    alternative_avoidance_skills: tuple[Skill, ...] = field(
        default_factory=tuple
    )
    persistence: ZoneHazardPersistence = ZoneHazardPersistence.TRANSIENT
    zone_anchor_target_id: str | None = None

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.resolution_id, "resolution_id")
        if not isinstance(self.rating, int) or isinstance(self.rating, bool):
            raise TypeError("rating must be an integer")
        if self.rating < 1:
            raise ValueError("rating must be positive")
        if not isinstance(self.avoidance_skill, Skill):
            raise TypeError("avoidance_skill must be a Skill")
        alternative_skills = tuple(self.alternative_avoidance_skills)
        if not all(isinstance(item, Skill) for item in alternative_skills):
            raise TypeError(
                "alternative_avoidance_skills must contain Skill values"
            )
        if self.avoidance_skill in alternative_skills:
            raise ValueError(
                "the primary avoidance skill must not be repeated"
            )
        if len(set(alternative_skills)) != len(alternative_skills):
            raise ValueError("alternative avoidance skills must be unique")
        _validate_non_empty_string(self.rule_id, "rule_id")
        _validate_bool(self.inflicts_wound, "inflicts_wound")
        conditions = tuple(self.failure_conditions)
        if not all(isinstance(item, Condition) for item in conditions):
            raise TypeError("failure_conditions must contain Condition values")
        if len(set(conditions)) != len(conditions):
            raise ValueError("failure_conditions must be unique")
        replacements = _validate_repeated_condition_replacements(
            self.repeated_condition_replacements,
            conditions,
        )
        if not self.inflicts_wound and not conditions:
            raise ValueError(
                "a Hazard must inflict a Wound or at least one Condition"
            )
        if not isinstance(self.classification, EffectClassification):
            raise TypeError(
                "classification must be an EffectClassification"
            )
        if not isinstance(self.persistence, ZoneHazardPersistence):
            raise TypeError("persistence must be a ZoneHazardPersistence")
        if self.zone_anchor_target_id is not None:
            _validate_non_empty_string(
                self.zone_anchor_target_id,
                "zone_anchor_target_id",
            )
        object.__setattr__(self, "failure_conditions", conditions)
        object.__setattr__(
            self,
            "alternative_avoidance_skills",
            alternative_skills,
        )
        object.__setattr__(
            self,
            "repeated_condition_replacements",
            replacements,
        )

    @property
    def avoidance_skills(self) -> tuple[Skill, ...]:
        return (self.avoidance_skill, *self.alternative_avoidance_skills)


@dataclass(frozen=True, slots=True)
class ReactorZoneHazardRequest(ZoneHazardRequest):
    """Expose every other creature in the reactor's Zone to a Hazard."""


@dataclass(frozen=True, slots=True)
class SuppressRegenerationNextTurnRequest:
    """Prevent the reacting profile from regenerating on its next turn."""

    resolution_id: str
    rule_id: str

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.resolution_id, "resolution_id")
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class MonstrousRegenerationEndTurnRequest:
    """Resolve one Ghorgon or Troll Hag end-turn regeneration window."""

    id: str
    target_id: str
    target_state: ProfileInjuryState
    has_non_fire_wound: bool
    pending_suppression: SuppressRegenerationNextTurnRequest | None = None
    rule_id: str = "RULE-NPC-014:monstrous-regeneration"

    def __post_init__(self) -> None:
        _validate_non_empty_string(
            self.id,
            "Monstrous Regeneration end-turn request id",
        )
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.target_state, ProfileInjuryState):
            raise TypeError("target_state must be a ProfileInjuryState")
        if self.target_state.defeated:
            raise ValueError("a defeated Monstrosity cannot regenerate")
        _validate_bool(self.has_non_fire_wound, "has_non_fire_wound")
        if self.target_state.wounds == 0 and self.has_non_fire_wound:
            raise ValueError(
                "an unwounded Monstrosity cannot have a non-fire Wound"
            )
        _validate_non_empty_string(self.rule_id, "rule_id")
        if self.pending_suppression is not None:
            if not isinstance(
                self.pending_suppression,
                SuppressRegenerationNextTurnRequest,
            ):
                raise TypeError(
                    "pending_suppression must be a "
                    "SuppressRegenerationNextTurnRequest"
                )
            if self.pending_suppression.rule_id != self.rule_id:
                raise ValueError(
                    "pending suppression must originate from the same "
                    "Monstrous Regeneration rule"
                )


@dataclass(frozen=True, slots=True)
class MonstrousRegenerationEndTurnResult:
    request_id: str
    target_id: str
    state: ProfileInjuryState
    outcome: MonstrousRegenerationOutcome
    decision_owner: DecisionOwner | None
    allowed_choices: tuple[MonstrousRegenerationChoice, ...]
    selected_choice: MonstrousRegenerationChoice | None
    wounds_healed: int
    condition_application: ConditionApplicationResult | None
    state_change: ProfileStateChangeRequest | None
    consumed_suppression: SuppressRegenerationNextTurnRequest | None
    applied_rule_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MonstrosityReactionResolutionResult:
    request_id: str
    source_resolution_id: str
    reaction_rule_id: str
    state: ProfileInjuryState
    outcome: MonstrosityReactionOutcome
    profile_wound: ProfileWoundResult | None
    follow_ups: tuple[FollowUpRequest, ...]
    applied_rule_ids: tuple[str, ...]
    condition_applications: tuple[ConditionApplicationResult, ...] = field(
        default_factory=tuple
    )


@dataclass(frozen=True, slots=True)
class ConsumeWoundNegationRequest:
    resolution_id: str
    rule_id: str


@dataclass(frozen=True, slots=True)
class HazardExposureRequest:
    resolution_id: str
    test_id: str
    rating: int
    avoidance_skill: Skill
    rule_id: str
    inflicts_wound: bool
    failure_conditions: tuple[Condition, ...]
    classification: EffectClassification = EffectClassification.UNCLASSIFIED
    repeated_condition_replacements: tuple[
        RepeatedConditionReplacement, ...
    ] = field(default_factory=tuple)
    acrobatic_fall: AcrobaticFallReduction | None = field(default=None, kw_only=True)
    ranald_fall: RanaldFallReduction | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.resolution_id, "resolution_id")
        _validate_non_empty_string(self.test_id, "test_id")
        if not isinstance(self.rating, int) or isinstance(self.rating, bool):
            raise TypeError("rating must be an integer")
        if self.ranald_fall is not None:
            from towr.domain.faith_ranald_fall_models import RanaldFallReduction
            if type(self.ranald_fall) is not RanaldFallReduction or replace(self.ranald_fall)!=self.ranald_fall:
                raise TypeError('fall Hazard retains its actual current Ranald reduction')
            if self.rating!=self.ranald_fall.rating or self.avoidance_skill is not Skill.ATHLETICS:
                raise ValueError('Ranald reduction must match the actual Athletics falling Hazard')
            if self.acrobatic_fall is None and self.ranald_fall.base_rating<1:
                raise ValueError('Ranald alone reduces an actual positive original fall Hazard')
        if self.acrobatic_fall is None and self.ranald_fall is None:
            if self.rating < 1:
                raise ValueError("rating must be positive")
        elif self.acrobatic_fall is not None:
            if type(self.acrobatic_fall) is not AcrobaticFallReduction:
                raise TypeError('fall Hazard requires its exact Acrobatic reduction witness')
            replace(self.acrobatic_fall)
            expected=self.rating if self.ranald_fall is None else self.ranald_fall.base_rating
            if expected != self.acrobatic_fall.rating:
                raise ValueError('fall Hazard rating differs from its actual Acrobatic source and GM base')
            if self.avoidance_skill is not Skill.ATHLETICS:
                raise ValueError('Acrobatic fall reduction applies to a declared Athletics fall Hazard')
        if not isinstance(self.avoidance_skill, Skill):
            raise TypeError("avoidance_skill must be a Skill")
        _validate_non_empty_string(self.rule_id, "rule_id")
        _validate_bool(self.inflicts_wound, "inflicts_wound")
        conditions = tuple(self.failure_conditions)
        if not all(isinstance(item, Condition) for item in conditions):
            raise TypeError("failure_conditions must contain Condition values")
        if len(set(conditions)) != len(conditions):
            raise ValueError("failure_conditions must be unique")
        replacements = _validate_repeated_condition_replacements(
            self.repeated_condition_replacements,
            conditions,
        )
        if not self.inflicts_wound and not conditions:
            raise ValueError(
                "a Hazard must inflict a Wound or at least one Condition"
            )
        if not isinstance(self.classification, EffectClassification):
            raise TypeError(
                "classification must be an EffectClassification"
            )
        object.__setattr__(self, "failure_conditions", conditions)
        object.__setattr__(
            self,
            "repeated_condition_replacements",
            replacements,
        )

    @classmethod
    def from_spec(
        cls,
        resolution_id: str,
        spec: HazardImpactSpec,
    ) -> HazardExposureRequest:
        return cls(
            resolution_id=resolution_id,
            test_id=f"{resolution_id}:hazard",
            rating=spec.rating,
            avoidance_skill=spec.avoidance_skill,
            rule_id=spec.rule_id,
            inflicts_wound=spec.inflicts_wound,
            failure_conditions=spec.failure_conditions,
            repeated_condition_replacements=(
                spec.repeated_condition_replacements
            ),
            classification=spec.classification,
        )


@dataclass(frozen=True, slots=True)
class ConditionImpactResult:
    application: ConditionApplicationResult

    @property
    def condition(self) -> Condition:
        return self.application.condition

    @property
    def was_already_present(self) -> bool:
        return self.application.was_already_present

    @property
    def blocked(self) -> bool:
        return self.application.blocked

    @property
    def source_rule_id(self) -> str:
        return self.application.source_rule_id

    @property
    def blocked_by_rule_id(self) -> str | None:
        return self.application.blocked_by_rule_id

    @property
    def applied_rule_ids(self) -> tuple[str, ...]:
        return self.application.applied_rule_ids


@dataclass(frozen=True, slots=True)
class HazardImpactResult:
    exposure: HazardExposureRequest
    application: EffectApplicationResult

    @property
    def blocked(self) -> bool:
        return self.application.blocked

    @property
    def source_rule_id(self) -> str:
        return self.application.source_rule_id

    @property
    def blocked_by_rule_id(self) -> str | None:
        return self.application.blocked_by_rule_id

    @property
    def applied_rule_ids(self) -> tuple[str, ...]:
        return self.application.applied_rule_ids


@dataclass(frozen=True, slots=True)
class CowardlyFlightSpellEffectRequest:
    """Provide target context for an already prepared spell effect."""

    source: SpellEffectApplicationRequest
    can_give_ground: bool
    willpower_test: TestRequest
    target_state: TargetInjuryState
    target_effect_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )

    def __post_init__(self) -> None:
        if not isinstance(self.source, SpellEffectApplicationRequest):
            raise TypeError("source must be a SpellEffectApplicationRequest")
        _validate_bool(self.can_give_ground, "can_give_ground")
        if not isinstance(self.willpower_test, TestRequest):
            raise TypeError("willpower_test must be a TestRequest")
        if not isinstance(
            self.target_state,
            (CharacterInjuryState, ProfileInjuryState),
        ):
            raise TypeError("target_state must be a TargetInjuryState")
        object.__setattr__(
            self,
            "target_effect_immunities",
            _normalize_effect_immunities(self.target_effect_immunities),
        )


@dataclass(frozen=True, slots=True)
class CowardlyFlightZoneBatchRequest:
    id: str
    source: SpellCastExecutionResult
    contexts: tuple[CowardlyFlightSpellEffectRequest, ...]
    rule_id: str = "RULE-MAGIC-001:curse-of-cowardly-flight"

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Cowardly Flight Zone batch id")
        if not isinstance(self.source, SpellCastExecutionResult):
            raise TypeError("source must be a SpellCastExecutionResult")
        contexts = tuple(self.contexts)
        if not all(
            isinstance(item, CowardlyFlightSpellEffectRequest)
            for item in contexts
        ):
            raise TypeError(
                "contexts must contain CowardlyFlightSpellEffectRequest values"
            )
        target_ids = tuple(item.source.target_id for item in contexts)
        if len(set(target_ids)) != len(target_ids):
            raise ValueError("Cowardly Flight context target IDs must be unique")
        test_ids = tuple(item.willpower_test.id for item in contexts)
        if len(set(test_ids)) != len(test_ids):
            raise ValueError("Cowardly Flight Willpower Test IDs must be unique")
        object.__setattr__(self, "contexts", contexts)
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class CowardlyFlightRequest:
    """Apply Curse of Cowardly Flight to one already selected enemy."""

    id: str
    target_id: str
    potency: int
    can_give_ground: bool
    willpower_test: TestRequest
    target_state: TargetInjuryState
    target_effect_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    rule_id: str = "RULE-MAGIC-001:curse-of-cowardly-flight"

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Cowardly Flight request id")
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.potency, int) or isinstance(self.potency, bool):
            raise TypeError("potency must be an integer")
        if self.potency < 1:
            raise ValueError("potency must be positive")
        _validate_bool(self.can_give_ground, "can_give_ground")
        if not isinstance(self.willpower_test, TestRequest):
            raise TypeError("willpower_test must be a TestRequest")
        if not isinstance(
            self.target_state,
            (CharacterInjuryState, ProfileInjuryState),
        ):
            raise TypeError("target_state must be a TargetInjuryState")
        _validate_non_empty_string(self.rule_id, "rule_id")
        object.__setattr__(
            self,
            "target_effect_immunities",
            _normalize_effect_immunities(self.target_effect_immunities),
        )


@dataclass(frozen=True, slots=True)
class CowardlyFlightWillpowerRequest:
    """Resolve the spell's Test after any Give Ground has completed."""

    id: str
    target_id: str
    potency: int
    test: TestRequest
    target_state: TargetInjuryState
    source_application: EffectApplicationResult
    rule_id: str

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Cowardly Flight Test request id")
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.potency, int) or isinstance(self.potency, bool):
            raise TypeError("potency must be an integer")
        if self.potency < 1:
            raise ValueError("potency must be positive")
        if not isinstance(self.test, TestRequest):
            raise TypeError("test must be a TestRequest")
        if not isinstance(
            self.target_state,
            (CharacterInjuryState, ProfileInjuryState),
        ):
            raise TypeError("target_state must be a TargetInjuryState")
        if not isinstance(self.source_application, EffectApplicationResult):
            raise TypeError(
                "source_application must be an EffectApplicationResult"
            )
        if self.source_application.blocked:
            raise ValueError("a blocked spell cannot request its Willpower Test")
        _validate_non_empty_string(self.rule_id, "rule_id")
        if self.source_application.source_rule_id != self.rule_id:
            raise ValueError("source application does not match the spell rule")


@dataclass(frozen=True, slots=True)
class CowardlyFlightResult:
    request_id: str
    target_id: str
    application: EffectApplicationResult
    follow_ups: tuple[GiveGroundRequest | CowardlyFlightWillpowerRequest, ...]


@dataclass(frozen=True, slots=True)
class CowardlyFlightMovementFollowUp:
    target_id: str
    request: GiveGroundRequest

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.target_id, "movement target_id")
        if not isinstance(self.request, GiveGroundRequest):
            raise TypeError("request must be a GiveGroundRequest")


@dataclass(frozen=True, slots=True)
class CowardlyFlightMovementCompletion:
    """Confirm that spatial orchestration completed one requested movement."""

    source: CowardlyFlightMovementFollowUp
    resolution: GiveGroundResolutionResult

    def __post_init__(self) -> None:
        if not isinstance(self.source, CowardlyFlightMovementFollowUp):
            raise TypeError("source must be a CowardlyFlightMovementFollowUp")
        if not isinstance(self.resolution, GiveGroundResolutionResult):
            raise TypeError("resolution must be a GiveGroundResolutionResult")
        if self.resolution.source != self.source.request:
            raise ValueError("movement result does not match its follow-up")
        if self.resolution.mover_id != self.source.target_id:
            raise ValueError("movement result does not match its target")


@dataclass(frozen=True, slots=True)
class CowardlyFlightZoneBatchResult:
    request_id: str
    source_execution_id: str
    caster_id: str
    spell_rule_id: str
    lore_id: str
    selected_zone_id: str
    targets: tuple[CowardlyFlightResult, ...]
    movement_follow_ups: tuple[CowardlyFlightMovementFollowUp, ...]
    willpower_follow_ups: tuple[CowardlyFlightWillpowerRequest, ...]
    applied_rule_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CowardlyFlightWillpowerResult:
    request_id: str
    target_id: str
    test: TestResult
    resisted: bool
    state: TargetInjuryState
    condition_application: ConditionApplicationResult | None
    applied_rule_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CowardlyFlightWillpowerBatchRequest:
    id: str
    source: CowardlyFlightZoneBatchResult
    spatial_state_after_movements: SpatialBattleState
    movement_completions: tuple[CowardlyFlightMovementCompletion, ...]
    rule_id: str = "RULE-MAGIC-001:curse-of-cowardly-flight"

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Cowardly Flight Willpower batch id")
        if not isinstance(self.source, CowardlyFlightZoneBatchResult):
            raise TypeError("source must be a CowardlyFlightZoneBatchResult")
        if not isinstance(
            self.spatial_state_after_movements,
            SpatialBattleState,
        ):
            raise TypeError(
                "spatial_state_after_movements must be a SpatialBattleState"
            )
        completions = tuple(self.movement_completions)
        if not all(
            isinstance(item, CowardlyFlightMovementCompletion)
            for item in completions
        ):
            raise TypeError(
                "movement_completions must contain "
                "CowardlyFlightMovementCompletion values"
            )
        resolution_ids = tuple(
            item.source.request.resolution_id for item in completions
        )
        if len(set(resolution_ids)) != len(resolution_ids):
            raise ValueError(
                "Cowardly Flight movement completion IDs must be unique"
            )
        object.__setattr__(self, "movement_completions", completions)
        _validate_non_empty_string(self.rule_id, "rule_id")


@dataclass(frozen=True, slots=True)
class CowardlyFlightWillpowerBatchResult:
    request_id: str
    source_batch_id: str
    source_execution_id: str
    caster_id: str
    spell_rule_id: str
    lore_id: str
    selected_zone_id: str
    spatial_state: SpatialBattleState
    completed_movements: tuple[CowardlyFlightMovementCompletion, ...]
    targets: tuple[CowardlyFlightWillpowerResult, ...]
    applied_rule_ids: tuple[str, ...]


ReplacementImpactResult = ConditionImpactResult | HazardImpactResult | BrawnDisplacementImpactResult


FollowUpRequest = (
    AttackerStaggerRequest
    | BrawnDisplacementRequest
    | ConditionAfterGiveGroundRequest
    | ConsumeWoundNegationRequest
    | DeferredCharacterWound
    | GiveGroundRequest
    | CowardlyFlightWillpowerRequest
    | DropHeldHandItemRequest
    | HazardExposureRequest
    | MonstrosityReactionRequest
    | NearbyTargetsStaggerRequest
    | WoundEnduranceTestRequest
    | WoundConsequenceRequest
    | WoundChoiceRequest
    | ProfileStateChangeRequest
    | MinionStaggerDefeatCause
    | ReactorZoneHazardRequest
    | SuppressRegenerationNextTurnRequest
)


TargetInjuryState = CharacterInjuryState | ProfileInjuryState


@dataclass(frozen=True, slots=True)
class FirstStaggerWoundSpec:
    """An explicit ability choice replacing a healthy Brute's first Staggered."""

    rule_id: str

    def __post_init__(self) -> None:
        if type(self.rule_id) is not str or not self.rule_id.strip():
            raise TypeError("first-Staggered Wound requires an exact nonempty rule ID")


@dataclass(frozen=True, slots=True)
class StaggerImpactRequest:
    id: str
    target_id: str
    target_policy: TargetInjuryPolicy
    target_state: TargetInjuryState
    can_target_leave_zone: bool
    target_has_given_ground_this_round: bool
    wound_dice_modifiers: tuple[WoundDiceModifier, ...] = field(
        default_factory=tuple
    )
    wound_negation_options: tuple[WoundNegationOption, ...] = field(
        default_factory=tuple
    )
    additional_profile_wounds: tuple[AdditionalProfileWound, ...] = field(
        default_factory=tuple
    )
    after_give_ground_effects: tuple[ConditionAfterGiveGroundSpec, ...] = field(
        default_factory=tuple
    )
    give_ground_or_wound_effects: tuple[
        ConditionOnGiveGroundOrWoundSpec, ...
    ] = field(default_factory=tuple)
    target_effect_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    minion_stagger_defeat: MinionStaggerDefeatSpec | None = None
    first_stagger_wound: FirstStaggerWoundSpec | None = field(default=None, kw_only=True)
    fixed_character_wound: FixedWoundSelection | None = field(default=None, kw_only=True)
    living_profile_harm: MorrProfileHarmPermission | None = field(default=None, kw_only=True)
    require_choice: bool = field(default=False, kw_only=True)
    must_choose_wound: bool = field(default=False, kw_only=True)
    bilocation_target: BilocationImpactTarget | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _validate_bilocation_target(self.target_id, self.bilocation_target)
        _validate_bool(self.require_choice, 'require_choice')
        _validate_bool(self.must_choose_wound, 'must_choose_wound')
        if self.require_choice and (self.minion_stagger_defeat is not None or self.first_stagger_wound is not None):
            raise ValueError('an explicit retreat/prone/wound choice does not apply Staggered')
        if self.living_profile_harm is not None:
            from towr.domain.morr_profile_harm_models import validate_living_profile_harm
            validate_living_profile_harm(self.living_profile_harm,target_id=self.target_id,
                state=self.target_state,source_id=self.id+':wound')
        _validate_minion_stagger_defeat(self.minion_stagger_defeat, self.target_policy, self.target_state)
        _validate_first_stagger_wound(self.first_stagger_wound, self.target_policy,
            self.target_state, self.minion_stagger_defeat)
        _validate_fixed_character_wound(self.fixed_character_wound, self.target_policy, self.target_state)
        _validate_non_empty_string(self.id, "Stagger impact request id")
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.target_policy, TargetInjuryPolicy):
            raise TypeError("target_policy must be a TargetInjuryPolicy")
        _validate_bool(self.can_target_leave_zone, "can_target_leave_zone")
        _validate_bool(
            self.target_has_given_ground_this_round,
            "target_has_given_ground_this_round",
        )
        object.__setattr__(
            self,
            "wound_dice_modifiers",
            tuple(self.wound_dice_modifiers),
        )
        object.__setattr__(
            self,
            "wound_negation_options",
            tuple(self.wound_negation_options),
        )
        object.__setattr__(
            self,
            "additional_profile_wounds",
            tuple(self.additional_profile_wounds),
        )
        effects = tuple(self.after_give_ground_effects)
        if not all(
            isinstance(item, ConditionAfterGiveGroundSpec) for item in effects
        ):
            raise TypeError(
                "after_give_ground_effects must contain "
                "ConditionAfterGiveGroundSpec values"
            )
        rule_ids = tuple(item.rule_id for item in effects)
        if len(set(rule_ids)) != len(rule_ids):
            raise ValueError("after-Give-Ground effect rule_ids must be unique")
        object.__setattr__(self, "after_give_ground_effects", effects)
        outcome_effects = tuple(self.give_ground_or_wound_effects)
        if not all(
            isinstance(item, ConditionOnGiveGroundOrWoundSpec)
            for item in outcome_effects
        ):
            raise TypeError(
                "give_ground_or_wound_effects must contain "
                "ConditionOnGiveGroundOrWoundSpec values"
            )
        outcome_rule_ids = tuple(item.rule_id for item in outcome_effects)
        if len(set(outcome_rule_ids)) != len(outcome_rule_ids):
            raise ValueError("outcome Condition rule_ids must be unique")
        if set(rule_ids) & set(outcome_rule_ids):
            raise ValueError(
                "Give-Ground Condition rule_ids must be unique across phases"
            )
        object.__setattr__(
            self,
            "give_ground_or_wound_effects",
            outcome_effects,
        )
        object.__setattr__(
            self,
            "target_effect_immunities",
            _normalize_effect_immunities(self.target_effect_immunities),
        )
        _validate_target_policy_state(
            self.target_policy,
            self.target_state,
        )
        _validate_injury_options(
            self.target_policy,
            self.wound_dice_modifiers,
            self.wound_negation_options,
            self.additional_profile_wounds,
        )


@dataclass(frozen=True, slots=True)
class StaggerImpactResult:
    request_id: str
    state: TargetInjuryState
    stagger: StaggerResult | None
    character_wound: CharacterWoundResult | None
    wound_effect: WoundEffectResult | None
    profile_wound: ProfileWoundResult | None
    follow_ups: tuple[FollowUpRequest, ...]
    applied_rule_ids: tuple[str, ...]
    condition_applications: tuple[ConditionApplicationResult, ...] = field(
        default_factory=tuple
    )
    pending_character_wound: CharacterWoundLifecycleRollResult | None = None
    deferred_wound_conditions: tuple[
        ConditionOnGiveGroundOrWoundSpec, ...
    ] = field(default_factory=tuple)
    deferred_wound_condition_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    character_wound_completion: (
        CharacterWoundLifecycleCompletionResult | None
    ) = None
    minion_stagger_defeat: MinionStaggerDefeatResult | None = None
    deferred_character_wound: DeferredCharacterWound | None = field(default=None, kw_only=True)
    familiar_destruction: FamiliarDestructionResult | None = field(default=None, kw_only=True)
    bilocation_reveal: BilocationImpactReveal | None = field(default=None, kw_only=True)
    talisman_protection: TalismanProtectionRoll | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class ConditionAfterGiveGroundResult:
    resolution_id: str
    state: TargetInjuryState
    application: ConditionApplicationResult

    @property
    def condition(self) -> Condition:
        return self.application.condition

    @property
    def was_already_present(self) -> bool:
        return self.application.was_already_present

    @property
    def blocked(self) -> bool:
        return self.application.blocked

    @property
    def source_rule_id(self) -> str:
        return self.application.source_rule_id

    @property
    def blocked_by_rule_id(self) -> str | None:
        return self.application.blocked_by_rule_id

    @property
    def applied_rule_ids(self) -> tuple[str, ...]:
        return self.application.applied_rule_ids


@dataclass(frozen=True, slots=True)
class IdentifiedStaggerTarget:
    target_id: str
    impact: StaggerImpactRequest
    placement_id: str | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.impact, StaggerImpactRequest):
            raise TypeError("impact must be a StaggerImpactRequest")
        if self.impact.target_id != self.target_id:
            raise ValueError("Stagger impact belongs to another target")
        if self.placement_id is not None:
            target = self.impact.bilocation_target
            if target is None or self.placement_id not in (
                    self.target_id, target.effect.source_cast_id + ':bilocation-body'):
                raise ValueError("secondary placement requires its actual Bilocation body")

    @property
    def physical_target_id(self) -> str:
        return self.placement_id or self.target_id


@dataclass(frozen=True, slots=True)
class NearbyTargetsStaggerResolutionRequest:
    id: str
    source: NearbyTargetsStaggerRequest
    primary_target_id: str
    targets: tuple[IdentifiedStaggerTarget, ...]

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "nearby Stagger resolution id")
        if not isinstance(self.source, NearbyTargetsStaggerRequest):
            raise TypeError("source must be a NearbyTargetsStaggerRequest")
        _validate_non_empty_string(self.primary_target_id, "primary_target_id")
        targets = tuple(self.targets)
        if not all(isinstance(item, IdentifiedStaggerTarget) for item in targets):
            raise TypeError("targets must contain IdentifiedStaggerTarget values")
        target_ids = tuple(item.physical_target_id for item in targets)
        if self.primary_target_id in target_ids:
            raise ValueError("the primary target cannot be a secondary target")
        if len(set(target_ids)) != len(target_ids):
            raise ValueError("secondary target_ids must be unique")
        impact_ids = tuple(item.impact.id for item in targets)
        if len(set(impact_ids)) != len(impact_ids):
            raise ValueError("secondary Stagger impact ids must be unique")
        object.__setattr__(self, "targets", targets)


@dataclass(frozen=True, slots=True)
class NearbyTargetStaggerResult:
    target_id: str
    impact: StaggerImpactResult


@dataclass(frozen=True, slots=True)
class NearbyTargetsStaggerResolutionResult:
    request_id: str
    source_resolution_id: str
    targets: tuple[NearbyTargetStaggerResult, ...]
    applied_rule_ids: tuple[str, ...]
    source_request: NearbyTargetsStaggerResolutionRequest

    def __post_init__(self) -> None:
        source = self.source_request
        if not isinstance(source, NearbyTargetsStaggerResolutionRequest):
            raise TypeError("nearby Stagger result requires its full source request")
        targets = tuple(self.targets)
        if not all(isinstance(item, NearbyTargetStaggerResult) and isinstance(item.impact, StaggerImpactResult)
                   for item in targets):
            raise TypeError("nearby Stagger result requires typed target impacts")
        if (self.request_id != source.id or self.source_resolution_id != source.source.resolution_id
                or tuple(self.applied_rule_ids) != (source.source.rule_id,)):
            raise ValueError("nearby Stagger result differs from source identifiers/rules")
        if tuple((item.target_id, item.impact.request_id) for item in targets) != tuple(
            (item.target_id, item.impact.id) for item in source.targets
        ):
            raise ValueError("nearby Stagger result differs from ordered source targets")
        object.__setattr__(self, "targets", targets)
        object.__setattr__(self, "applied_rule_ids", tuple(self.applied_rule_ids))


@dataclass(frozen=True, slots=True)
class IdentifiedHazardTarget:
    target_id: str
    avoidance_test: TestRequest
    target_policy: TargetInjuryPolicy
    target_state: TargetInjuryState
    wound_dice_modifiers: tuple[WoundDiceModifier, ...] = field(
        default_factory=tuple
    )
    wound_negation_options: tuple[WoundNegationOption, ...] = field(
        default_factory=tuple
    )
    additional_profile_wounds: tuple[AdditionalProfileWound, ...] = field(
        default_factory=tuple
    )
    target_effect_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    selected_avoidance_skill: Skill | None = None

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.avoidance_test, TestRequest):
            raise TypeError("avoidance_test must be a TestRequest")
        if not isinstance(self.target_policy, TargetInjuryPolicy):
            raise TypeError("target_policy must be a TargetInjuryPolicy")
        wound_dice_modifiers = tuple(self.wound_dice_modifiers)
        wound_negation_options = tuple(self.wound_negation_options)
        additional_profile_wounds = tuple(self.additional_profile_wounds)
        object.__setattr__(
            self,
            "wound_dice_modifiers",
            wound_dice_modifiers,
        )
        object.__setattr__(
            self,
            "wound_negation_options",
            wound_negation_options,
        )
        object.__setattr__(
            self,
            "additional_profile_wounds",
            additional_profile_wounds,
        )
        object.__setattr__(
            self,
            "target_effect_immunities",
            _normalize_effect_immunities(self.target_effect_immunities),
        )
        if self.selected_avoidance_skill is not None and not isinstance(
            self.selected_avoidance_skill,
            Skill,
        ):
            raise TypeError("selected_avoidance_skill must be a Skill or None")
        _validate_target_policy_state(self.target_policy, self.target_state)
        _validate_injury_options(
            self.target_policy,
            wound_dice_modifiers,
            wound_negation_options,
            additional_profile_wounds,
        )


@dataclass(frozen=True, slots=True)
class ZoneHazardResolutionRequest:
    id: str
    source: ZoneHazardRequest
    targets: tuple[IdentifiedHazardTarget, ...]

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Zone Hazard resolution id")
        if not isinstance(self.source, ZoneHazardRequest):
            raise TypeError("source must be a ZoneHazardRequest")
        targets = _validate_identified_hazard_targets(self.targets)
        _validate_zone_hazard_skill_choices(self.source, targets)
        object.__setattr__(self, "targets", targets)


@dataclass(frozen=True, slots=True)
class ReactorZoneHazardResolutionRequest:
    id: str
    source: ReactorZoneHazardRequest
    reactor_target_id: str
    targets: tuple[IdentifiedHazardTarget, ...]

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Zone Hazard resolution id")
        if not isinstance(self.source, ReactorZoneHazardRequest):
            raise TypeError("source must be a ReactorZoneHazardRequest")
        _validate_non_empty_string(self.reactor_target_id, "reactor_target_id")
        targets = _validate_identified_hazard_targets(self.targets)
        target_ids = tuple(item.target_id for item in targets)
        if self.reactor_target_id in target_ids:
            raise ValueError("Zone Hazard targets must exclude the reactor")
        _validate_zone_hazard_skill_choices(self.source, targets)
        object.__setattr__(self, "targets", targets)


@dataclass(frozen=True, slots=True)
class ZoneHazardTargetResult:
    target_id: str
    exposure: HazardExposureRequest
    application: EffectApplicationResult
    avoidance_test: TestResult | None
    hazard: HazardResolutionResult | None


@dataclass(frozen=True, slots=True)
class ZoneHazardResolutionResult:
    request_id: str
    source_resolution_id: str
    targets: tuple[ZoneHazardTargetResult, ...]
    applied_rule_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReactorZoneHazardTargetResult:
    target_id: str
    exposure: HazardExposureRequest
    application: EffectApplicationResult
    avoidance_test: TestResult | None
    hazard: HazardResolutionResult | None


@dataclass(frozen=True, slots=True)
class ReactorZoneHazardResolutionResult:
    request_id: str
    source_resolution_id: str
    reactor_target_id: str
    targets: tuple[ReactorZoneHazardTargetResult, ...]
    applied_rule_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HazardResolutionRequest:
    id: str
    target_id: str
    exposure: HazardExposureRequest
    avoidance_test: TestResult
    target_policy: TargetInjuryPolicy
    target_state: TargetInjuryState
    wound_dice_modifiers: tuple[WoundDiceModifier, ...] = field(
        default_factory=tuple
    )
    wound_negation_options: tuple[WoundNegationOption, ...] = field(
        default_factory=tuple
    )
    additional_profile_wounds: tuple[AdditionalProfileWound, ...] = field(
        default_factory=tuple
    )
    living_profile_harm: MorrProfileHarmPermission | None = field(default=None,kw_only=True)
    bilocation_target: BilocationImpactTarget | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        _validate_bilocation_target(self.target_id, self.bilocation_target)
        if self.living_profile_harm is not None:
            from towr.domain.morr_profile_harm_models import validate_living_profile_harm
            validate_living_profile_harm(self.living_profile_harm,target_id=self.target_id,
                state=self.target_state,source_id=self.id+':wound')
        _validate_non_empty_string(self.id, "Hazard resolution request id")
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.exposure, HazardExposureRequest):
            raise TypeError("exposure must be a HazardExposureRequest")
        replace(self.exposure)
        if self.exposure.acrobatic_fall is not None:
            validate_acrobatic_source(self.exposure.acrobatic_fall.source,self.target_id)
        if self.exposure.ranald_fall is not None and self.exposure.ranald_fall.observance.source.actor_id!=self.target_id:
            raise ValueError('Ranald falling protection belongs to another actual target')
        if not isinstance(self.avoidance_test, TestResult):
            raise TypeError("avoidance_test must be a TestResult")
        if self.avoidance_test.trace.request_id != self.exposure.test_id:
            raise ValueError("avoidance Test result does not match the exposure")
        if not isinstance(self.target_policy, TargetInjuryPolicy):
            raise TypeError("target_policy must be a TargetInjuryPolicy")
        object.__setattr__(
            self,
            "wound_dice_modifiers",
            tuple(self.wound_dice_modifiers),
        )
        object.__setattr__(
            self,
            "wound_negation_options",
            tuple(self.wound_negation_options),
        )
        object.__setattr__(
            self,
            "additional_profile_wounds",
            tuple(self.additional_profile_wounds),
        )
        _validate_target_policy_state(self.target_policy, self.target_state)
        _validate_injury_options(
            self.target_policy,
            self.wound_dice_modifiers,
            self.wound_negation_options,
            self.additional_profile_wounds,
        )


@dataclass(frozen=True, slots=True)
class HazardResolutionResult:
    request_id: str
    state: TargetInjuryState
    avoided: bool
    successes: int
    rating: int
    shortfall: int
    character_wound: CharacterWoundResult | None
    wound_effect: WoundEffectResult | None
    profile_wound: ProfileWoundResult | None
    failure_conditions: tuple[Condition, ...]
    follow_ups: tuple[FollowUpRequest, ...]
    applied_rule_ids: tuple[str, ...]
    condition_applications: tuple[ConditionApplicationResult, ...] = field(
        default_factory=tuple
    )
    pending_character_wound: CharacterWoundLifecycleRollResult | None = None
    deferred_failure_exposure: HazardExposureRequest | None = None
    character_wound_completion: (
        CharacterWoundLifecycleCompletionResult | None
    ) = None
    deferred_character_wound: DeferredCharacterWound | None = field(default=None, kw_only=True)
    familiar_destruction: FamiliarDestructionResult | None = field(default=None, kw_only=True)
    bilocation_reveal: BilocationImpactReveal | None = field(default=None, kw_only=True)
    talisman_protection: TalismanProtectionRoll | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class MountedMonstrosityReactionSource:
    body_id: str
    reaction: MonstrosityReactionSpec
    injury: ProfileInjuryState
    immunities: tuple[EffectImmunity,...] = ()
    wound_negation_options: tuple[WoundNegationOption,...] = ()

    def __post_init__(self):
        _validate_non_empty_string(self.body_id,'mounted Monstrosity body')
        if (type(self.injury) is not ProfileInjuryState or self.injury.defeated
                or not isinstance(self.reaction,_MONSTROSITY_REACTION_SPEC_TYPES)):
            raise ValueError('mounted reaction requires its actual surviving profile body')
        replace(self.injury);replace(self.reaction)


@dataclass(frozen=True, slots=True)
class KernelAttackRequest:
    id: str
    target_id: str
    attack: AttackRequest
    target_policy: TargetInjuryPolicy
    target_state: TargetInjuryState
    can_target_leave_zone: bool
    target_has_given_ground_this_round: bool
    wound_dice_modifiers: tuple[WoundDiceModifier, ...] = field(
        default_factory=tuple
    )
    wound_negation_options: tuple[WoundNegationOption, ...] = field(
        default_factory=tuple
    )
    additional_profile_wounds: tuple[AdditionalProfileWound, ...] = field(
        default_factory=tuple
    )
    monstrosity_reaction: MonstrosityReactionSpec | None = None
    target_effect_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    physical_attack: bool = False
    minion_stagger_defeat: MinionStaggerDefeatSpec | None = None
    first_stagger_wound: FirstStaggerWoundSpec | None = field(default=None, kw_only=True)
    fixed_character_wound: FixedWoundSelection | None = field(default=None, kw_only=True)
    living_profile_harm: MorrProfileHarmPermission | None = field(default=None, kw_only=True)
    bilocation_target: BilocationImpactTarget | None = field(default=None, kw_only=True)
    mounted_monstrosity: MountedMonstrosityReactionSource | None = field(default=None,kw_only=True)
    must_choose_wound: bool = field(default=False, kw_only=True)

    def __post_init__(self) -> None:
        _validate_bool(self.must_choose_wound, 'must_choose_wound')
        from towr.domain.swarm_models import SwarmExterminationImpactSpec, is_swarm_injury
        if type(self.attack) is AttackRequest and type(self.attack.impact_spec) is SwarmExterminationImpactSpec:
            if (self.attack.impact_spec.target_id != self.target_id or self.target_policy is not TargetInjuryPolicy.MINION
                    or not is_swarm_injury(self.target_state) or self.target_state.defeated):
                raise ValueError('Extermination requires its actual surviving Swarm target')
        if self.mounted_monstrosity is not None:
            if (type(self.mounted_monstrosity) is not MountedMonstrosityReactionSource
                    or self.target_policy is TargetInjuryPolicy.MONSTROSITY
                    or self.mounted_monstrosity.body_id!=self.target_id+':mount'):
                raise ValueError('mounted reaction must retain the actual separate rider and Monstrosity')
            replace(self.mounted_monstrosity)
        _validate_bilocation_target(self.target_id, self.bilocation_target)
        if self.living_profile_harm is not None:
            from towr.domain.morr_profile_harm_models import validate_living_profile_harm
            validate_living_profile_harm(self.living_profile_harm,target_id=self.target_id,
                state=self.target_state,source_id=self.id+':wound')
        _validate_minion_stagger_defeat(self.minion_stagger_defeat, self.target_policy, self.target_state)
        _validate_first_stagger_wound(self.first_stagger_wound, self.target_policy,
            self.target_state, self.minion_stagger_defeat)
        _validate_fixed_character_wound(self.fixed_character_wound, self.target_policy, self.target_state)
        if type(self.physical_attack) is not bool:
            raise TypeError("physical_attack must be a bool")
        if not isinstance(self.id, str):
            raise TypeError("kernel attack request id must be a string")
        if not self.id.strip():
            raise ValueError("kernel attack request id must not be empty")
        _validate_non_empty_string(self.target_id, "target_id")
        if not isinstance(self.attack, AttackRequest):
            raise TypeError("attack must be an AttackRequest")
        if isinstance(self.attack.impact_spec, BrawnDisplacementImpactSpec):
            replace(self.attack.impact_spec)
            if (not self.physical_attack or not self.attack.is_close_range
                    or self.attack.impact_spec.actor_id == self.target_id):
                raise ValueError('Brawn displacement requires a real physical Close Attack on another actor')
        from towr.domain.gullet_models import GulletImpactSpec
        if type(self.attack.impact_spec) is GulletImpactSpec and (
                not self.physical_attack or self.attack.impact_spec.actor_id==self.target_id):
            raise ValueError('Swallow Whole must retain a real physical attack on another body')
        from towr.domain.giant_models import GiantThrowImpactSpec
        if type(self.attack.impact_spec) is GiantThrowImpactSpec and (
                not self.physical_attack or self.attack.impact_spec.actor_id==self.target_id):
            raise ValueError('Get Lost requires its actual physical attack on another enemy')
        if self.fixed_character_wound is not None and (
                not self.physical_attack or type(self.attack.impact_spec) is not DamageImpactSpec
                or not any(mod.rule_id == self.fixed_character_wound.rule_id
                    and mod.quality is TestQuality.GRIM for mod in self.attack.attacker_test.quality_modifiers)):
            raise ValueError('Headsman fixed Wound requires its actual physical Damage/Grim source')
        if self.first_stagger_wound is not None and not isinstance(self.attack.impact_spec, DamageImpactSpec):
            raise ValueError("first-Staggered Wound requires a damage Attack")
        if not isinstance(self.target_policy, TargetInjuryPolicy):
            raise TypeError("target_policy must be a TargetInjuryPolicy")
        _validate_bool(self.can_target_leave_zone, "can_target_leave_zone")
        _validate_bool(
            self.target_has_given_ground_this_round,
            "target_has_given_ground_this_round",
        )
        object.__setattr__(
            self,
            "wound_dice_modifiers",
            tuple(self.wound_dice_modifiers),
        )
        object.__setattr__(
            self,
            "wound_negation_options",
            tuple(self.wound_negation_options),
        )
        object.__setattr__(
            self,
            "additional_profile_wounds",
            tuple(self.additional_profile_wounds),
        )
        object.__setattr__(
            self,
            "target_effect_immunities",
            _normalize_effect_immunities(self.target_effect_immunities),
        )
        self._validate_policy_state()
        self._validate_policy_options()

    def _validate_policy_state(self) -> None:
        character_policy = self.target_policy in {
            TargetInjuryPolicy.PLAYER,
            TargetInjuryPolicy.CHAMPION,
        }
        if character_policy and not isinstance(
            self.target_state, CharacterInjuryState
        ):
            raise TypeError("Player/Champion requires CharacterInjuryState")
        if not character_policy and not isinstance(
            self.target_state, ProfileInjuryState
        ):
            raise TypeError("profile NPC requires ProfileInjuryState")
        if (
            self.target_policy is TargetInjuryPolicy.MINION
            and isinstance(self.target_state, ProfileInjuryState)
            and self.target_state.wound_limit != 1
        ):
            raise ValueError("Minion requires a wound_limit of 1")

    def _validate_policy_options(self) -> None:
        if not all(
            isinstance(item, WoundDiceModifier)
            for item in self.wound_dice_modifiers
        ):
            raise TypeError(
                "wound_dice_modifiers must contain WoundDiceModifier values"
            )
        if not all(
            isinstance(item, WoundNegationOption)
            for item in self.wound_negation_options
        ):
            raise TypeError(
                "wound_negation_options must contain WoundNegationOption values"
            )
        if not all(
            isinstance(item, AdditionalProfileWound)
            for item in self.additional_profile_wounds
        ):
            raise TypeError(
                "additional_profile_wounds must contain AdditionalProfileWound values"
            )
        character_policy = self.target_policy in {
            TargetInjuryPolicy.PLAYER,
            TargetInjuryPolicy.CHAMPION,
        }
        if not character_policy and self.wound_dice_modifiers:
            raise ValueError(
                "profile NPCs use additional_profile_wounds, not table options"
            )
        if character_policy and self.additional_profile_wounds:
            raise ValueError(
                "Player/Champion uses Wounds Table dice, not profile wounds"
            )
        if self.target_policy is TargetInjuryPolicy.MONSTROSITY:
            if not isinstance(
                self.monstrosity_reaction,
                _MONSTROSITY_REACTION_SPEC_TYPES,
            ):
                raise ValueError(
                    "Monstrosity requires a MonstrosityReactionSpec"
                )
        elif self.monstrosity_reaction is not None:
            raise ValueError(
                "monstrosity_reaction is only valid for Monstrosity"
            )


@dataclass(frozen=True, slots=True)
class ResolutionResult:
    request_id: str
    attack: AttackResult
    replacement_impact: ReplacementImpactResult | None
    target_state: TargetInjuryState
    stagger: StaggerResult | None
    character_wound: CharacterWoundResult | None
    wound_effect: WoundEffectResult | None
    profile_wound: ProfileWoundResult | None
    monstrosity_impact: MonstrosityImpactResult | None
    follow_ups: tuple[FollowUpRequest, ...]
    applied_secondary_rule_ids: tuple[str, ...] = field(default_factory=tuple)
    condition_applications: tuple[ConditionApplicationResult, ...] = field(
        default_factory=tuple
    )
    pending_character_wound: CharacterWoundLifecycleRollResult | None = None
    deferred_wound_conditions: tuple[
        ConditionOnGiveGroundOrWoundSpec, ...
    ] = field(default_factory=tuple)
    deferred_wound_condition_immunities: tuple[EffectImmunity, ...] = field(
        default_factory=tuple
    )
    character_wound_completion: (
        CharacterWoundLifecycleCompletionResult | None
    ) = None
    minion_stagger_defeat: MinionStaggerDefeatResult | None = None
    deferred_character_wound: DeferredCharacterWound | None = field(default=None, kw_only=True)
    familiar_destruction: FamiliarDestructionResult | None = field(default=None, kw_only=True)
    bilocation_reveal: BilocationImpactReveal | None = field(default=None, kw_only=True)
    talisman_protection: TalismanProtectionRoll | None = field(default=None, kw_only=True)
    swarm_extermination: ExactingTestContributionResult | None = field(default=None,kw_only=True)


def _validate_bilocation_target(target_id: str, target: BilocationImpactTarget | None) -> None:
    if target is None:
        return
    if type(target) is not BilocationImpactTarget:
        raise TypeError('impact requires its exact Bilocation target')
    replace(target)
    if target_id not in (target.body_id, target.effect.caster_id):
        raise ValueError('Bilocation impact changed its physical body or owner')


def _validate_fixed_character_wound(spec, policy, state) -> None:
    if spec is None:
        return
    if type(spec) is not FixedWoundSelection:
        raise TypeError('fixed character Wound requires its exact explicit selection')
    replace(spec)
    if (spec.rule_id != 'RULE-MAGIC-ITEM-003:headsman-prone-execution'
            or spec.entry_id is not WoundEntryId.DECAPITATION or spec.table_total != 27):
        raise ValueError('this Attack fixed Wound requires its exact Headsman Decapitation source')
    if type(policy) is not TargetInjuryPolicy:
        raise TypeError('fixed Wound requires its exact actual injury policy')
    character = policy in (TargetInjuryPolicy.PLAYER, TargetInjuryPolicy.CHAMPION)
    if type(state) is not (CharacterInjuryState if character else ProfileInjuryState):
        raise TypeError('fixed Wound requires the exact injury family of its actual target policy')
    replace(state)
    if not state.conditions.has(Condition.PRONE):
        raise ValueError('Headsman execution requires the actual Prone target')


def _validate_first_stagger_wound(spec, policy, state, minion_spec) -> None:
    if spec is None:
        return
    if type(spec) is not FirstStaggerWoundSpec:
        raise TypeError("first-Staggered Wound requires its exact typed spec")
    replace(spec)
    if minion_spec is not None:
        raise ValueError("first-Staggered Wound cannot combine with Minion fleeing defeat")
    if type(policy) is not TargetInjuryPolicy or policy is not TargetInjuryPolicy.BRUTE:
        raise ValueError("first-Staggered Wound only supports Brutes")
    if type(state) is not ProfileInjuryState:
        raise TypeError("first-Staggered Wound requires an exact profile state")
    replace(state)
    if (type(state.wounds) is not int or state.wounds != 0
            or type(state.defeated) is not bool or state.defeated
            or state.conditions.has(Condition.STAGGERED)):
        raise ValueError("first-Staggered Wound requires a living unstaggered Brute at zero Wounds")


def _validate_minion_stagger_defeat(spec, policy, state) -> None:
    if isinstance(state, ProfileInjuryState) and type(state.defeat_cause) is MinionStaggerDefeatCause:
        replace(state)
        if type(policy) is not TargetInjuryPolicy or policy is not TargetInjuryPolicy.MINION:
            raise ValueError("a Minion repeated-Staggered defeat cause cannot be used by another injury policy")
    if spec is None:
        return
    if type(spec) is not MinionStaggerDefeatSpec:
        raise TypeError("Minion Staggered defeat requires its exact typed spec")
    replace(spec)
    if type(policy) is not TargetInjuryPolicy or policy is not TargetInjuryPolicy.MINION:
        raise ValueError("repeated-Staggered defeat is only supported for Minions")
    if type(state) is not ProfileInjuryState:
        raise TypeError("repeated-Staggered defeat requires an exact profile state")
    replace(state)
    replace(state.conditions)
    if type(state.wound_limit) is not int or state.wound_limit != 1:
        raise ValueError("repeated-Staggered defeat requires a one-Wound Minion")
    if state.defeated:
        raise ValueError("repeated-Staggered defeat cannot target an already defeated Minion")


def condition_forces_wound(
    request: KernelAttackRequest,
    attack: AttackResult,
) -> bool:
    """Derive a forced Wound from this successful damage attack's real source.

    Damage/Resilience and the original Attack trace remain unchanged. Other
    impact families retain their own semantics; physical damage is confirmed
    explicitly by orchestration rather than inferred from a damage profile.
    """
    if not isinstance(request, KernelAttackRequest) or not isinstance(attack, AttackResult):
        raise TypeError("condition impact requires a kernel request and Attack result")
    if type(request.physical_attack) is not bool:
        raise TypeError("physical_attack must retain its bool type")
    if attack.request_id != request.attack.id:
        raise ValueError("condition impact belongs to another Attack")
    if attack.outcome is not AttackOutcome.HIT or not isinstance(attack.impact_spec, DamageImpactSpec):
        return False
    if request.target_state.conditions.has(Condition.DEFENCELESS):
        return True
    return (request.physical_attack and attack.impact is ImpactOutcome.STAGGERED
        and isinstance(request.target_state, CharacterInjuryState)
        and any(isinstance(effect, WoundRestrictionEffect)
            and effect.restriction is WoundRestriction.PHYSICAL_STAGGER_BECOMES_WOUND
            for effect in request.target_state.active_wound_effects))


def _validate_bool(value: bool, name: str) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean")


def _validate_non_empty_string(value: str, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")


def _normalize_effect_immunities(
    values: tuple[EffectImmunity, ...],
) -> tuple[EffectImmunity, ...]:
    immunities = tuple(values)
    if not all(isinstance(item, EffectImmunity) for item in immunities):
        raise TypeError(
            "target_effect_immunities must contain EffectImmunity values"
        )
    classifications = tuple(item.classification for item in immunities)
    if len(set(classifications)) != len(classifications):
        raise ValueError(
            "target effect immunity classifications must be unique"
        )
    return immunities


def _validate_repeated_condition_replacements(
    values: tuple[RepeatedConditionReplacement, ...],
    failure_conditions: tuple[Condition, ...],
) -> tuple[RepeatedConditionReplacement, ...]:
    replacements = tuple(values)
    if not all(
        isinstance(item, RepeatedConditionReplacement)
        for item in replacements
    ):
        raise TypeError(
            "repeated_condition_replacements must contain "
            "RepeatedConditionReplacement values"
        )
    replaced_conditions = tuple(item.condition for item in replacements)
    if len(set(replaced_conditions)) != len(replaced_conditions):
        raise ValueError("repeated Condition replacements must be unique")
    if not set(replaced_conditions).issubset(failure_conditions):
        raise ValueError(
            "repeated Condition replacements must target failure_conditions"
        )
    return replacements


def _validate_identified_hazard_targets(
    values: tuple[IdentifiedHazardTarget, ...],
) -> tuple[IdentifiedHazardTarget, ...]:
    targets = tuple(values)
    if not all(isinstance(item, IdentifiedHazardTarget) for item in targets):
        raise TypeError("targets must contain IdentifiedHazardTarget values")
    target_ids = tuple(item.target_id for item in targets)
    if len(set(target_ids)) != len(target_ids):
        raise ValueError("Zone Hazard target_ids must be unique")
    test_ids = tuple(item.avoidance_test.id for item in targets)
    if len(set(test_ids)) != len(test_ids):
        raise ValueError("Zone Hazard Test request ids must be unique")
    return targets


def _validate_zone_hazard_skill_choices(
    source: ZoneHazardRequest,
    targets: tuple[IdentifiedHazardTarget, ...],
) -> None:
    allowed = source.avoidance_skills
    for target in targets:
        selected = target.selected_avoidance_skill
        if len(allowed) > 1 and selected is None:
            raise ValueError(
                "a Zone Hazard with multiple avoidance skills requires "
                "an explicit choice for every target"
            )
        if selected is not None and selected not in allowed:
            raise ValueError(
                "selected avoidance skill is not allowed by the Zone Hazard"
            )


def _validate_target_policy_state(
    policy: TargetInjuryPolicy,
    state: TargetInjuryState,
) -> None:
    character_policy = policy in {
        TargetInjuryPolicy.PLAYER,
        TargetInjuryPolicy.CHAMPION,
    }
    if character_policy and not isinstance(state, CharacterInjuryState):
        raise TypeError("Player/Champion requires CharacterInjuryState")
    if not character_policy and not isinstance(state, ProfileInjuryState):
        raise TypeError("profile NPC requires ProfileInjuryState")
    if (
        policy is TargetInjuryPolicy.MINION
        and isinstance(state, ProfileInjuryState)
        and state.wound_limit != 1
    ):
        raise ValueError("Minion requires a wound_limit of 1")


def _validate_injury_options(
    policy: TargetInjuryPolicy,
    wound_dice_modifiers: tuple[WoundDiceModifier, ...],
    wound_negation_options: tuple[WoundNegationOption, ...],
    additional_profile_wounds: tuple[AdditionalProfileWound, ...],
) -> None:
    if not all(
        isinstance(item, WoundDiceModifier) for item in wound_dice_modifiers
    ):
        raise TypeError(
            "wound_dice_modifiers must contain WoundDiceModifier values"
        )
    if not all(
        isinstance(item, WoundNegationOption)
        for item in wound_negation_options
    ):
        raise TypeError(
            "wound_negation_options must contain WoundNegationOption values"
        )
    if not all(
        isinstance(item, AdditionalProfileWound)
        for item in additional_profile_wounds
    ):
        raise TypeError(
            "additional_profile_wounds must contain AdditionalProfileWound values"
        )
    character_policy = policy in {
        TargetInjuryPolicy.PLAYER,
        TargetInjuryPolicy.CHAMPION,
    }
    if character_policy and additional_profile_wounds:
        raise ValueError(
            "Player/Champion uses Wounds Table dice, not profile wounds"
        )
    if not character_policy and wound_dice_modifiers:
        raise ValueError(
            "profile NPCs use additional_profile_wounds, not table options"
        )
