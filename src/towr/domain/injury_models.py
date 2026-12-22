from __future__ import annotations

from towr.domain.talisman_protection_models import TalismanProtectionRoll, PROTECTION_RULE_ID, validate_talisman_protection

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.exacting_test_models import ExactingTestProgress
from towr.domain.swarm_models import SwarmDefeatCause, SwarmDefeatKind, SWARM_RULE_ID

if TYPE_CHECKING:
    from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
    from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission


class WoundEntryId(str, Enum):
    SUPERFICIAL_INJURY = "superficial_injury"
    NICKED_ARM = "nicked_arm"
    BATTERED_LEG = "battered_leg"
    STOMACH_BLOW = "stomach_blow"
    GASHED_BROW = "gashed_brow"
    SHAKING_GRIP = "shaking_grip"
    LEG_SPASM = "leg_spasm"
    CRUSHED_RIB = "crushed_rib"
    EARS_RINGING = "ears_ringing"
    SMASHED_HAND = "smashed_hand"
    TORN_LEG = "torn_leg"
    INTERNAL_INJURY = "internal_injury"
    SCARRING_STRIKE = "scarring_strike"
    SLASHED_FOREARMS = "slashed_forearms"
    SHATTERED_KNEE = "shattered_knee"
    SPILLING_GUTS = "spilling_guts"
    BLACKING_OUT = "blacking_out"
    SEVERED_ARM = "severed_arm"
    SEVERED_LEG = "severed_leg"
    RUPTURED_ORGANS = "ruptured_organs"
    RUINED_EYES = "ruined_eyes"
    APPALLING_STRIKE = "appalling_strike"
    BISECTION = "bisection"
    PIERCED_HEART = "pierced_heart"
    DECAPITATION = "decapitation"


class HealingRequirement(str, Enum):
    CATCH_YOUR_BREATH = "catch_your_breath"
    NIGHTS_REST = "nights_rest"
    REST_AND_RECOVERY = "rest_and_recovery"
    SURGERY_AND_RECOVERY = "surgery_and_recovery"
    NOT_APPLICABLE = "not_applicable"


class ProfileNpcType(str, Enum):
    MINION = "minion"
    BRUTE = "brute"
    MONSTROSITY = "monstrosity"


class CharacterWoundType(str, Enum):
    PLAYER = "player"
    CHAMPION = "champion"


class WoundRecordOrigin(str, Enum):
    TABLE_ROLL = "table_roll"
    FIXED_ENTRY = "fixed_entry"


class MonstrosityImpactChoice(str, Enum):
    SUFFER_WOUND = "suffer_wound"
    TRIGGER_REACTION = "trigger_reaction"


class DecisionOwner(str, Enum):
    ACTOR = "actor"
    ATTACKER = "attacker"
    GM = "gm"
    MONSTROSITY = "monstrosity"
    TARGET = "target"


class WoundEffectDuration(str, Enum):
    END_OF_NEXT_TURN = "end_of_next_turn"
    UNTIL_REMOVED = "until_removed"
    UNTIL_TREATED = "until_treated"
    UNTIL_HEALED = "until_healed"
    NEXT_TEST = "next_test"
    PERMANENT = "permanent"


class WoundRestriction(str, Enum):
    CANNOT_AIM = "cannot_aim"
    MOVEMENT_IS_DIFFICULT_TERRAIN = "movement_is_difficult_terrain"
    NEXT_TEST_IS_GRIM = "next_test_is_grim"
    USING_INJURED_HAND_CAUSES_CRITICAL = (
        "using_injured_hand_causes_critical"
    )
    REMOVING_PRONE_CAUSES_CRITICAL = "removing_prone_causes_critical"
    NON_RECOVER_ACTION_CAUSES_CRITICAL = (
        "non_recover_action_causes_critical"
    )
    NON_FACE_PROTECTION_ACTION_CAUSES_CRITICAL = (
        "non_face_protection_action_causes_critical"
    )
    INJURED_ARM_UNUSABLE = "injured_arm_unusable"
    ARM_LOST = "arm_lost"
    LEG_LOST = "leg_lost"
    SPEED_IS_SLOW = "speed_is_slow"
    PHYSICAL_STAGGER_BECOMES_WOUND = (
        "physical_stagger_becomes_wound"
    )


class WoundEnduranceFailure(str, Enum):
    DROP_RANDOM_HAND_ITEM = "drop_random_hand_item"
    FALL_PRONE = "fall_prone"
    BLINDED_UNTIL_END_OF_NEXT_TURN = (
        "blinded_until_end_of_next_turn"
    )
    LOSE_D10_TEETH = "lose_d10_teeth"
    LOSE_RANDOM_FINGER = "lose_random_finger"
    LOSE_RANDOM_EYE = "lose_random_eye"


class WoundConsequence(str, Enum):
    DROP_RANDOM_HAND_ITEM = "drop_random_hand_item"
    LOSE_D10_TEETH = "lose_d10_teeth"
    LOSE_RANDOM_FINGER = "lose_random_finger"
    LOSE_RANDOM_EYE = "lose_random_eye"
    RANDOMISE_INJURED_ARM = "randomise_injured_arm"
    RANDOMISE_SEVERED_ARM = "randomise_severed_arm"
    RANDOMISE_SEVERED_LEG = "randomise_severed_leg"
    DROP_ONE_HAND_ITEM_AND_CLUTCH_STOMACH = (
        "drop_one_hand_item_and_clutch_stomach"
    )


class WoundChoice(str, Enum):
    DROP_AND_CLUTCH_STOMACH = "drop_and_clutch_stomach"
    BECOME_DEFENCELESS = "become_defenceless"


@dataclass(frozen=True, slots=True)
class WoundTableEntry:
    id: WoundEntryId
    minimum: int
    maximum: int | None
    healing: HealingRequirement
    lethal: bool

    def __post_init__(self) -> None:
        _validate_positive_int(self.minimum, "minimum")
        if self.maximum is not None:
            _validate_positive_int(self.maximum, "maximum")
            if self.maximum < self.minimum:
                raise ValueError("maximum must not be lower than minimum")
        if not isinstance(self.id, WoundEntryId):
            raise TypeError("id must be a WoundEntryId")
        if not isinstance(self.healing, HealingRequirement):
            raise TypeError("healing must be a HealingRequirement")
        _validate_bool(self.lethal, "lethal")

    def includes(self, total: int) -> bool:
        return total >= self.minimum and (
            self.maximum is None or total <= self.maximum
        )


@dataclass(frozen=True, slots=True)
class WoundDiceModifier:
    rule_id: str
    amount: int

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)
        _validate_non_zero_int(self.amount, "wound dice modifier amount")


@dataclass(frozen=True, slots=True)
class WoundNegationOption:
    rule_id: str

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)


@dataclass(frozen=True, slots=True)
class FixedWoundSelection:
    """An explicit rule selects a named Wound instead of rolling the table."""
    entry_id: WoundEntryId
    table_total: int
    rule_id: str

    def __post_init__(self) -> None:
        if type(self.entry_id) is not WoundEntryId:
            raise TypeError('fixed Wound selection requires an exact named entry')
        if type(self.table_total) is not int or self.table_total < 1:
            raise TypeError('fixed Wound selection requires an exact positive table position')
        if type(self.rule_id) is not str or not self.rule_id.strip():
            raise TypeError('fixed Wound selection requires its exact source rule ID')


@dataclass(frozen=True, slots=True)
class WoundRecord:
    sequence: int
    entry_id: WoundEntryId
    table_total: int
    roll_values: tuple[int, ...]
    treated: bool = False
    effect_resolved: bool = False
    origin: WoundRecordOrigin = WoundRecordOrigin.TABLE_ROLL
    healed: bool = False

    def __post_init__(self) -> None:
        _validate_positive_int(self.sequence, "wound sequence")
        if not isinstance(self.entry_id, WoundEntryId):
            raise TypeError("entry_id must be a WoundEntryId")
        _validate_positive_int(self.table_total, "table_total")
        values = tuple(self.roll_values)
        if not isinstance(self.origin, WoundRecordOrigin):
            raise TypeError("origin must be a WoundRecordOrigin")
        if self.origin is WoundRecordOrigin.TABLE_ROLL and not values:
            raise ValueError("a table-roll Wound must retain roll_values")
        if self.origin is WoundRecordOrigin.FIXED_ENTRY and values:
            raise ValueError("a fixed-entry Wound must not invent roll_values")
        if any(not isinstance(value, int) or not 1 <= value <= 10 for value in values):
            raise ValueError("roll_values must contain d10 results")
        if values and sum(values) != self.table_total:
            raise ValueError("table_total must equal the sum of roll_values")
        object.__setattr__(self, "roll_values", values)
        _validate_bool(self.treated, "treated")
        _validate_bool(self.effect_resolved, "effect_resolved")
        _validate_bool(self.healed, "healed")
        if self.healed and not self.treated:
            raise ValueError("a healed Wound must already be treated")
        if self.healed and not self.effect_resolved:
            raise ValueError("a healed Wound must have resolved effects")


@dataclass(frozen=True, slots=True)
class WoundConditionSourceSnapshot:
    condition: Condition
    has_other_active_source: bool

    def __post_init__(self) -> None:
        if not isinstance(self.condition, Condition):
            raise TypeError("condition must be a Condition")
        _validate_bool(
            self.has_other_active_source,
            "has_other_active_source",
        )


@dataclass(frozen=True, slots=True)
class WoundConditionEffect:
    wound_sequence: int
    condition: Condition
    duration: WoundEffectDuration

    def __post_init__(self) -> None:
        _validate_positive_int(self.wound_sequence, "wound sequence")
        if not isinstance(self.condition, Condition):
            raise TypeError("condition must be a Condition")
        if not isinstance(self.duration, WoundEffectDuration):
            raise TypeError("duration must be a WoundEffectDuration")


@dataclass(frozen=True, slots=True)
class WoundRestrictionEffect:
    wound_sequence: int
    restriction: WoundRestriction
    duration: WoundEffectDuration

    def __post_init__(self) -> None:
        _validate_positive_int(self.wound_sequence, "wound sequence")
        if not isinstance(self.restriction, WoundRestriction):
            raise TypeError("restriction must be a WoundRestriction")
        if not isinstance(self.duration, WoundEffectDuration):
            raise TypeError("duration must be a WoundEffectDuration")


ActiveWoundEffect = WoundConditionEffect | WoundRestrictionEffect


@dataclass(frozen=True, slots=True)
class CharacterInjuryState:
    wounds: tuple[WoundRecord, ...] = field(default_factory=tuple)
    conditions: ConditionState = field(default_factory=ConditionState)
    active_wound_effects: tuple[ActiveWoundEffect, ...] = field(
        default_factory=tuple
    )
    dead: bool = False

    def __post_init__(self) -> None:
        wounds = tuple(self.wounds)
        if not all(isinstance(item, WoundRecord) for item in wounds):
            raise TypeError("wounds must contain WoundRecord values")
        if tuple(item.sequence for item in wounds) != tuple(range(1, len(wounds) + 1)):
            raise ValueError("wound sequences must be contiguous and start at 1")
        object.__setattr__(self, "wounds", wounds)
        if not isinstance(self.conditions, ConditionState):
            raise TypeError("conditions must be a ConditionState")
        effects = tuple(self.active_wound_effects)
        if not all(
            isinstance(item, (WoundConditionEffect, WoundRestrictionEffect))
            for item in effects
        ):
            raise TypeError(
                "active_wound_effects must contain active Wound effects"
            )
        wound_sequences = {wound.sequence for wound in wounds}
        if any(item.wound_sequence not in wound_sequences for item in effects):
            raise ValueError("active Wound effects must refer to an existing Wound")
        healed_sequences = {
            wound.sequence for wound in wounds if wound.healed
        }
        if any(
            item.wound_sequence in healed_sequences
            and item.duration is not WoundEffectDuration.PERMANENT
            for item in effects
        ):
            raise ValueError(
                "a healed Wound may retain only permanent active effects"
            )
        object.__setattr__(self, "active_wound_effects", effects)
        _validate_bool(self.dead, "dead")

    @property
    def untreated_wounds(self) -> int:
        return sum(
            not wound.treated and not wound.healed
            for wound in self.wounds
        )

    @property
    def active_wounds(self) -> int:
        return sum(not wound.healed for wound in self.wounds)


def wound_adrenaline_conditions(state: CharacterInjuryState) -> ConditionState:
    """Remove ordinary Staggered while retaining its ongoing Wound source.

    PG190's adrenaline does not end the explicit until-healed Staggered of
    Wounds15/19 (PG122 ongoing causes). Keeping a set member is not another
    application of Staggered and therefore cannot itself cause a second Wound.
    """
    if not isinstance(state, CharacterInjuryState):
        raise TypeError("Wound adrenaline requires character injury state")
    ongoing = any(isinstance(effect, WoundConditionEffect)
        and effect.condition is Condition.STAGGERED
        and effect.duration in (WoundEffectDuration.UNTIL_TREATED,
            WoundEffectDuration.UNTIL_HEALED, WoundEffectDuration.PERMANENT,
            WoundEffectDuration.END_OF_NEXT_TURN)
        for effect in state.active_wound_effects)
    return (state.conditions.with_condition(Condition.STAGGERED) if ongoing
        else state.conditions.without_condition(Condition.STAGGERED))


@dataclass(frozen=True, slots=True)
class CharacterWoundRequest:
    id: str
    state: CharacterInjuryState
    subject_type: CharacterWoundType = CharacterWoundType.PLAYER
    dice_modifiers: tuple[WoundDiceModifier, ...] = field(default_factory=tuple)
    negation_options: tuple[WoundNegationOption, ...] = field(default_factory=tuple)
    base_dice: int = 1
    fixed_entry: FixedWoundSelection | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _validate_request_id(self.id, "character wound request")
        if not isinstance(self.state, CharacterInjuryState):
            raise TypeError("state must be a CharacterInjuryState")
        _validate_positive_int(self.base_dice, "base_dice")
        if self.fixed_entry is not None:
            if type(self.fixed_entry) is not FixedWoundSelection:
                raise TypeError('fixed_entry must retain its exact explicit Wound source')
            replace(self.fixed_entry)
        if not isinstance(self.subject_type, CharacterWoundType):
            raise TypeError("subject_type must be a CharacterWoundType")
        object.__setattr__(self, "dice_modifiers", tuple(self.dice_modifiers))
        object.__setattr__(self, "negation_options", tuple(self.negation_options))
        if not all(
            isinstance(item, WoundDiceModifier) for item in self.dice_modifiers
        ):
            raise TypeError("dice_modifiers must contain WoundDiceModifier values")
        if not all(
            isinstance(item, WoundNegationOption) for item in self.negation_options
        ):
            raise TypeError(
                "negation_options must contain WoundNegationOption values"
            )
        option_ids = tuple(item.rule_id for item in self.negation_options)
        if len(set(option_ids)) != len(option_ids):
            raise ValueError("negation option rule IDs must be unique")


@dataclass(frozen=True, slots=True)
class FixedCharacterWoundRequest:
    id: str
    state: CharacterInjuryState
    entry_id: WoundEntryId
    table_total: int
    source_rule_id: str
    subject_type: CharacterWoundType = CharacterWoundType.PLAYER

    def __post_init__(self) -> None:
        _validate_request_id(self.id, "fixed character Wound request")
        if not isinstance(self.state, CharacterInjuryState):
            raise TypeError("state must be a CharacterInjuryState")
        if not isinstance(self.entry_id, WoundEntryId):
            raise TypeError("entry_id must be a WoundEntryId")
        _validate_positive_int(self.table_total, "table_total")
        _validate_rule_id(self.source_rule_id)
        if not isinstance(self.subject_type, CharacterWoundType):
            raise TypeError("subject_type must be a CharacterWoundType")


@dataclass(frozen=True, slots=True)
class WoundTableRoll:
    dice: int
    values: tuple[int, ...]
    total: int
    entry: WoundTableEntry

    def __post_init__(self) -> None:
        _validate_positive_int(self.dice, "wound table dice")
        _validate_positive_int(self.total, "wound table total")
        values = tuple(self.values)
        if len(values) != self.dice:
            raise ValueError("wound table values must match dice count")
        if any(not isinstance(value, int) or not 1 <= value <= 10 for value in values):
            raise ValueError("wound table values must contain d10 results")
        object.__setattr__(self, "values", values)
        if sum(values) != self.total:
            raise ValueError("wound table total must equal the sum of values")
        if not isinstance(self.entry, WoundTableEntry):
            raise TypeError("entry must be a WoundTableEntry")
        if not self.entry.includes(self.total):
            raise ValueError("entry must include the wound table total")


@dataclass(frozen=True, slots=True)
class FixedWoundTableSelection:
    """Named entry evidence with no invented Wounds Table dice or RNG work."""
    source: FixedWoundSelection
    entry: WoundTableEntry

    def __post_init__(self) -> None:
        if type(self.source) is not FixedWoundSelection or type(self.entry) is not WoundTableEntry:
            raise TypeError('fixed Wound result requires its exact selection and table entry')
        replace(self.source)
        replace(self.entry)
        if self.entry.id is not self.source.entry_id or not self.entry.includes(self.source.table_total):
            raise ValueError('fixed Wound entry differs from its explicit source position')

    @property
    def dice(self) -> int:
        return 0

    @property
    def values(self) -> tuple[int, ...]:
        return ()

    @property
    def total(self) -> int:
        return self.source.table_total


@dataclass(frozen=True, slots=True)
class WoundEffectRequest:
    id: str
    wound_sequence: int
    entry_id: WoundEntryId
    rule_id: str

    def __post_init__(self) -> None:
        _validate_request_id(self.id, "Wound effect request")
        _validate_positive_int(self.wound_sequence, "wound sequence")
        if not isinstance(self.entry_id, WoundEntryId):
            raise TypeError("entry_id must be a WoundEntryId")
        _validate_rule_id(self.rule_id)


@dataclass(frozen=True, slots=True)
class WoundEnduranceTestRequest:
    test_id: str
    wound_sequence: int
    entry_id: WoundEntryId
    failure: WoundEnduranceFailure
    rule_id: str

    def __post_init__(self) -> None:
        _validate_request_id(self.test_id, "Wound Endurance Test request")
        _validate_positive_int(self.wound_sequence, "wound sequence")
        if not isinstance(self.entry_id, WoundEntryId):
            raise TypeError("entry_id must be a WoundEntryId")
        if not isinstance(self.failure, WoundEnduranceFailure):
            raise TypeError("failure must be a WoundEnduranceFailure")
        _validate_rule_id(self.rule_id)


@dataclass(frozen=True, slots=True)
class WoundConsequenceRequest:
    wound_sequence: int
    consequence: WoundConsequence
    rule_id: str

    def __post_init__(self) -> None:
        _validate_positive_int(self.wound_sequence, "wound sequence")
        if not isinstance(self.consequence, WoundConsequence):
            raise TypeError("consequence must be a WoundConsequence")
        _validate_rule_id(self.rule_id)


@dataclass(frozen=True, slots=True)
class WoundChoiceRequest:
    wound_sequence: int
    options: tuple[WoundChoice, ...]
    rule_id: str

    def __post_init__(self) -> None:
        _validate_positive_int(self.wound_sequence, "wound sequence")
        options = tuple(self.options)
        if not options:
            raise ValueError("Wound choice options must not be empty")
        if not all(isinstance(item, WoundChoice) for item in options):
            raise TypeError("options must contain WoundChoice values")
        if len(set(options)) != len(options):
            raise ValueError("Wound choice options must be unique")
        object.__setattr__(self, "options", options)
        _validate_rule_id(self.rule_id)


WoundEffectFollowUp = (
    WoundEnduranceTestRequest | WoundConsequenceRequest | WoundChoiceRequest
)


@dataclass(frozen=True, slots=True)
class WoundEffectResult:
    request: WoundEffectRequest
    state: CharacterInjuryState
    follow_ups: tuple[WoundEffectFollowUp, ...]
    applied_rule_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class WoundEnduranceTestResult:
    request: WoundEnduranceTestRequest
    state: CharacterInjuryState
    succeeded: bool
    follow_ups: tuple[WoundConsequenceRequest, ...]


@dataclass(frozen=True, slots=True)
class WoundChoiceResult:
    request: WoundChoiceRequest
    state: CharacterInjuryState
    selected_choice: WoundChoice
    follow_ups: tuple[WoundConsequenceRequest, ...]


@dataclass(frozen=True, slots=True)
class CharacterWoundResult:
    request_id: str
    subject_type: CharacterWoundType
    state: CharacterInjuryState
    table_roll: WoundTableRoll | FixedWoundTableSelection
    wound_accepted: bool
    negated_by_rule_id: str | None
    effect_request: WoundEffectRequest | None
    applied_rule_ids: tuple[str, ...]


def validate_character_wound_result_provenance(
    request: CharacterWoundRequest,
    result: CharacterWoundResult,
) -> None:
    """Validate the deterministic transition around a Wounds Table roll."""
    if not isinstance(request, CharacterWoundRequest):
        raise TypeError("request must be a CharacterWoundRequest")
    if not isinstance(result, CharacterWoundResult):
        raise TypeError("result must be a CharacterWoundResult")
    if request.state.dead:
        raise ValueError("Wound source character was already dead")
    if (
        result.request_id != request.id
        or result.subject_type is not request.subject_type
    ):
        raise ValueError("character Wound result belongs to another request")

    dice = max(
        1,
        request.base_dice
        + request.state.untreated_wounds
        + sum(item.amount for item in request.dice_modifiers),
    )
    table_roll = result.table_roll
    if request.fixed_entry is not None:
        if type(table_roll) is not FixedWoundTableSelection:
            raise TypeError('a fixed Wound must retain named-entry evidence, not invented rolled dice')
        replace(request.fixed_entry)
        replace(table_roll)
        if table_roll.source != request.fixed_entry:
            raise ValueError('fixed character Wound lost its actual selection source')
    else:
        if type(table_roll) is not WoundTableRoll:
            raise TypeError('an ordinary character Wound requires its actual Wounds Table roll')
        replace(table_roll)
        if (
            table_roll.dice != dice
            or len(table_roll.values) != dice
            or table_roll.total != sum(table_roll.values)
            or not table_roll.entry.includes(table_roll.total)
        ):
            raise ValueError("character Wound roll has stale provenance")

    modifier_rule_ids = tuple(
        item.rule_id for item in request.dice_modifiers
    )
    if request.fixed_entry is not None:
        modifier_rule_ids = (*modifier_rule_ids, request.fixed_entry.rule_id)
    if not result.wound_accepted:
        option_rule_ids = {
            item.rule_id for item in request.negation_options
        }
        if (
            result.negated_by_rule_id not in option_rule_ids
            or result.effect_request is not None
            or result.state != request.state
            or result.applied_rule_ids
            != (*modifier_rule_ids, result.negated_by_rule_id)
        ):
            raise ValueError("negated character Wound has stale provenance")
        return

    if result.negated_by_rule_id is not None or result.effect_request is None:
        raise ValueError("accepted character Wound has stale provenance")
    entry = table_roll.entry
    sequence = len(request.state.wounds) + 1
    wound = WoundRecord(
        sequence=sequence,
        entry_id=entry.id,
        table_total=table_roll.total,
        roll_values=table_roll.values,
        origin=(WoundRecordOrigin.FIXED_ENTRY if request.fixed_entry is not None
            else WoundRecordOrigin.TABLE_ROLL),
    )
    expected_state = CharacterInjuryState(
        wounds=(*request.state.wounds, wound),
        conditions=wound_adrenaline_conditions(request.state),
        active_wound_effects=request.state.active_wound_effects,
        dead=entry.lethal,
    )
    expected_effect = WoundEffectRequest(
        id=f"{request.id}:effect",
        wound_sequence=sequence,
        entry_id=entry.id,
        rule_id=f"RULE-WOUND-TABLE:{entry.id.value}",
    )
    if (
        result.state != expected_state
        or result.effect_request != expected_effect
        or result.applied_rule_ids != modifier_rule_ids
    ):
        raise ValueError("accepted character Wound has stale provenance")


@dataclass(frozen=True, slots=True)
class FixedCharacterWoundResult:
    request_id: str
    subject_type: CharacterWoundType
    state: CharacterInjuryState
    entry: WoundTableEntry
    effect_request: WoundEffectRequest
    applied_rule_ids: tuple[str, ...]


def validate_fixed_character_wound_result_provenance(
    request: FixedCharacterWoundRequest,
    result: FixedCharacterWoundResult,
) -> None:
    """Validate a named Wounds Table entry without requiring rolled dice."""
    if not isinstance(request, FixedCharacterWoundRequest):
        raise TypeError("request must be a FixedCharacterWoundRequest")
    if not isinstance(result, FixedCharacterWoundResult):
        raise TypeError("result must be a FixedCharacterWoundResult")
    if request.state.dead:
        raise ValueError("fixed Wound source character was already dead")
    if (
        result.request_id != request.id
        or result.subject_type is not request.subject_type
        or result.entry.id is not request.entry_id
        or not result.entry.includes(request.table_total)
    ):
        raise ValueError("fixed character Wound belongs to another request")

    sequence = len(request.state.wounds) + 1
    wound = WoundRecord(
        sequence=sequence,
        entry_id=result.entry.id,
        table_total=request.table_total,
        roll_values=(),
        origin=WoundRecordOrigin.FIXED_ENTRY,
    )
    expected_state = CharacterInjuryState(
        wounds=(*request.state.wounds, wound),
        conditions=wound_adrenaline_conditions(request.state),
        active_wound_effects=request.state.active_wound_effects,
        dead=result.entry.lethal,
    )
    expected_effect = WoundEffectRequest(
        id=f"{request.id}:effect",
        wound_sequence=sequence,
        entry_id=result.entry.id,
        rule_id=f"RULE-WOUND-TABLE:{result.entry.id.value}",
    )
    if (
        result.state != expected_state
        or result.effect_request != expected_effect
        or result.applied_rule_ids != (request.source_rule_id,)
    ):
        raise ValueError("fixed character Wound has stale provenance")


def _minion_defeat_id(value: str, name: str) -> None:
    if type(value) is not str or not value.strip():
        raise TypeError(f"{name} must be an exact nonempty string")


class MinionStaggerDefeatOutcome(str, Enum):
    FLED = 'fled'
    DESTROYED = 'destroyed'


@dataclass(frozen=True, slots=True)
class MinionStaggerDefeatSpec:
    """A printed Minion rule replaces repeated Staggered with typed defeat."""
    rule_id: str
    outcome: MinionStaggerDefeatOutcome = field(default=MinionStaggerDefeatOutcome.FLED, kw_only=True)

    def __post_init__(self) -> None:
        _minion_defeat_id(self.rule_id, "Minion Staggered defeat rule")
        if type(self.outcome) is not MinionStaggerDefeatOutcome:
            raise TypeError('Minion Staggered defeat requires its exact typed outcome')


@dataclass(frozen=True, slots=True)
class MinionStaggerDefeatCause:
    source_id: str
    target_id: str
    rule_id: str
    outcome: MinionStaggerDefeatOutcome = field(default=MinionStaggerDefeatOutcome.FLED, kw_only=True)

    def __post_init__(self) -> None:
        for name in ("source_id", "target_id", "rule_id"):
            _minion_defeat_id(getattr(self, name), name)
        if type(self.outcome) is not MinionStaggerDefeatOutcome:
            raise TypeError('Minion Staggered defeat cause requires its exact typed outcome')


HEADSMAN_DECAPITATION_RULE_ID = 'RULE-MAGIC-ITEM-003:headsman-prone-execution'


@dataclass(frozen=True, slots=True)
class ProfileDecapitationCause:
    """An actual Headsman Wound kills a profile without inventing extra Wounds."""
    source_id: str
    target_id: str
    rule_id: str = HEADSMAN_DECAPITATION_RULE_ID

    def __post_init__(self) -> None:
        for name in ('source_id', 'target_id', 'rule_id'):
            _minion_defeat_id(getattr(self, name), name)
        if self.rule_id != HEADSMAN_DECAPITATION_RULE_ID:
            raise ValueError('profile Decapitation requires its actual Headsman source rule')


@dataclass(frozen=True, slots=True)
class ProfileDirectDeathCause:
    """Direct death from a closed source, without an invented profile Wound."""
    source_id: str
    rule_id: str = 'RULE-MISCAST-TABLE:catastrophic_death'

    def __post_init__(self) -> None:
        if type(self.source_id) is not str or not self.source_id.strip():
            raise TypeError('direct profile death requires its exact actual effect source')
        if type(self.rule_id) is not str or self.rule_id not in (
                'RULE-MISCAST-TABLE:catastrophic_death','RULE-SPELL-002:pit-of-despair',
                'RULE-SPELL-005:destroy-undead'):
            raise ValueError('direct profile death requires its actual fatal rule')


@dataclass(frozen=True, slots=True)
class LastRitesMinionDestructionCause:
    """PG145 destroys an undead Minion without inventing a Wound."""
    source_id: str
    rule_id: str = 'RULE-FAITH-003:last-rites'

    def __post_init__(self) -> None:
        if type(self.source_id) is not str or not self.source_id.strip():
            raise TypeError('Last Rites destruction requires its exact actual source')
        if type(self.rule_id) is not str or self.rule_id != 'RULE-FAITH-003:last-rites':
            raise ValueError('Last Rites destruction requires its canonical Prayer Rule ID')


@dataclass(frozen=True, slots=True)
class ProfileMiracleLifeEndCause:
    """PG145/C54 ends a returned life without manufacturing a Wound."""
    source_id:str
    rule_id:str='RULE-FAITH-003:morr-miracle-life-end'

    def __post_init__(self):
        if type(self.source_id) is not str or not self.source_id.strip():
            raise TypeError('returned-life death retains its exact actual ending source')
        if type(self.rule_id) is not str or self.rule_id!='RULE-FAITH-003:morr-miracle-life-end':
            raise ValueError('returned-life death retains its canonical Miracle rule')


@dataclass(frozen=True, slots=True)
class ProfileCriticalDeathCause:
    """PG123 failed Endurance while Defenceless: death without another Wound."""
    source_id:str
    target_id:str
    test_id:str
    rule_id:str='RULE-HEALTH-008:critically-injured'

    def __post_init__(self):
        for value in (self.source_id,self.target_id,self.test_id):
            if type(value) is not str or not value.strip():
                raise TypeError('Critical profile death retains its exact actual Test source')
        if type(self.rule_id) is not str or self.rule_id!='RULE-HEALTH-008:critically-injured':
            raise ValueError('Critical profile death retains the PG123 Condition rule')


@dataclass(frozen=True, slots=True)
class ProfileInjuryState:
    wounds: int
    wound_limit: int
    conditions: ConditionState = field(default_factory=ConditionState)
    defeated: bool = False
    defeat_cause: MinionStaggerDefeatCause | ProfileDecapitationCause | ProfileDirectDeathCause | LastRitesMinionDestructionCause | ProfileMiracleLifeEndCause | ProfileCriticalDeathCause | SwarmDefeatCause | None = None
    swarm_progress: ExactingTestProgress | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        _validate_non_negative_int(self.wounds, "wounds")
        _validate_positive_int(self.wound_limit, "wound_limit")
        if self.wounds > self.wound_limit:
            raise ValueError("wounds must not exceed wound_limit")
        if not isinstance(self.conditions, ConditionState):
            raise TypeError("conditions must be a ConditionState")
        _validate_bool(self.defeated, "defeated")
        if self.swarm_progress is not None:
            if type(self.swarm_progress) is not ExactingTestProgress:
                raise TypeError('Swarm injury requires its exact Exacting progress')
            replace(self.swarm_progress)
            if (self.wounds != 0 or self.wound_limit != 1 or self.conditions.conditions
                    or {row.condition for row in self.conditions.immunities} != set(Condition)
                    or any(row.source_swarm is None or row.source_swarm.extermination_successes != self.swarm_progress.required_successes
                        for row in self.conditions.immunities)):
                raise ValueError('Swarm injury retains all Condition immunities and no Wounds')
            if self.defeated:
                if type(self.defeat_cause) is not SwarmDefeatCause:
                    raise ValueError('Swarm defeat requires its actual Extermination/Hazard/zone attack source')
                replace(self.defeat_cause)
                if self.swarm_progress.completed != (self.defeat_cause.kind is SwarmDefeatKind.EXTERMINATION):
                    raise ValueError('Swarm defeat kind must match actual completed extermination progress')
                if self.swarm_progress.completed and self.swarm_progress.contributions[-1].request_id != self.defeat_cause.source_id:
                    raise ValueError('Swarm Extermination defeat requires its actual last contribution')
            elif self.defeat_cause is not None or self.swarm_progress.completed:
                raise ValueError('surviving Swarm must retain incomplete extermination progress')
            return
        if self.defeat_cause is not None:
            if type(self.defeat_cause) not in (MinionStaggerDefeatCause, ProfileDecapitationCause, ProfileDirectDeathCause,
                    LastRitesMinionDestructionCause,ProfileMiracleLifeEndCause,ProfileCriticalDeathCause):
                raise TypeError("profile defeat requires its exact typed printed cause")
            replace(self.defeat_cause)
            if type(self.defeat_cause) is LastRitesMinionDestructionCause:
                if (type(self.wound_limit) is not int or self.wound_limit != 1
                        or type(self.defeated) is not bool or not self.defeated):
                    raise ValueError('Last Rites destroys an undead Minion without manufacturing a Wound')
            elif type(self.defeat_cause) in (ProfileDirectDeathCause,ProfileMiracleLifeEndCause,ProfileCriticalDeathCause):
                if type(self.defeated) is not bool or not self.defeated:
                    raise ValueError('direct profile death requires an actually defeated target')
            elif type(self.defeat_cause) is ProfileDecapitationCause:
                if (type(self.wounds) is not int or self.wounds < 1
                        or type(self.defeated) is not bool or not self.defeated):
                    raise ValueError('profile Decapitation requires an actually Wounded defeated target')
            elif (type(self.wounds) is not int or self.wounds != 0
                    or type(self.wound_limit) is not int or self.wound_limit != 1
                    or type(self.defeated) is not bool or not self.defeated):
                raise ValueError("Staggered defeat requires an unwounded defeated Minion")
            elif self.defeat_cause.outcome is MinionStaggerDefeatOutcome.DESTROYED:
                replace(self.conditions)
                if not self.conditions.has(Condition.STAGGERED):
                    raise ValueError('Undead Minion destruction requires its actual Staggered condition')
        elif self.defeated != (self.wounds >= self.wound_limit):
            raise ValueError("defeated must match whether wound_limit was reached")


@dataclass(frozen=True, slots=True)
class MinionStaggerDefeatResult:
    request_id: str
    state: ProfileInjuryState
    cause: MinionStaggerDefeatCause
    applied_rule_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _minion_defeat_id(self.request_id, "Minion Staggered defeat result")
        if type(self.cause) is not MinionStaggerDefeatCause:
            raise TypeError("Minion Staggered defeat result requires its exact cause")
        replace(self.cause)
        if type(self.state) is not ProfileInjuryState:
            raise TypeError("Minion Staggered defeat result requires its exact profile state")
        replace(self.state)
        if (self.cause.source_id != self.request_id or self.state.defeat_cause != self.cause
                or not self.state.conditions.has(Condition.STAGGERED)):
            raise ValueError("Minion Staggered defeat result is detached from its actual cause/state")
        if (type(self.applied_rule_ids) is not tuple or len(self.applied_rule_ids) != 1
                or type(self.applied_rule_ids[0]) is not str
                or self.applied_rule_ids != (self.cause.rule_id,)):
            raise ValueError("Minion Staggered defeat must retain exactly its source Rule ID")


@dataclass(frozen=True, slots=True)
class AdditionalProfileWound:
    rule_id: str
    count: int = 1

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)
        _validate_positive_int(self.count, "additional wound count")


@dataclass(frozen=True, slots=True)
class ProfileWoundRequest:
    id: str
    npc_type: ProfileNpcType
    state: ProfileInjuryState
    additional_wounds: tuple[AdditionalProfileWound, ...] = field(
        default_factory=tuple
    )
    base_wounds: int = 1
    decapitation_cause: ProfileDecapitationCause | None = field(default=None, kw_only=True)
    negation_options: tuple[WoundNegationOption, ...] = field(default=(), kw_only=True)
    target_id: str | None = field(default=None, kw_only=True)
    living_profile_harm: MorrProfileHarmPermission | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _validate_request_id(self.id, "profile wound request")
        if self.target_id is not None:_validate_request_id(self.target_id,'profile Wound target')
        if self.living_profile_harm is not None:
            from towr.domain.morr_profile_harm_models import validate_living_profile_harm
            validate_living_profile_harm(self.living_profile_harm,target_id=self.target_id,
                state=self.state,source_id=self.id)
        if not isinstance(self.npc_type, ProfileNpcType):
            raise TypeError("npc_type must be a ProfileNpcType")
        if not isinstance(self.state, ProfileInjuryState):
            raise TypeError("state must be a ProfileInjuryState")
        _validate_positive_int(self.base_wounds, "base_wounds")
        if self.decapitation_cause is not None:
            if type(self.decapitation_cause) is not ProfileDecapitationCause:
                raise TypeError('profile lethal Wound requires its exact Decapitation source')
            replace(self.decapitation_cause)
            if self.decapitation_cause.source_id != self.id:
                raise ValueError('profile Decapitation belongs to another actual Wound request')
            if not self.state.conditions.has(Condition.PRONE):
                raise ValueError('Headsman profile Decapitation requires its actual Prone target')
        if self.npc_type is ProfileNpcType.MINION and self.state.wound_limit != 1:
            raise ValueError("a Minion must have a wound_limit of 1")
        object.__setattr__(self, "additional_wounds", tuple(self.additional_wounds))
        if not all(
            isinstance(item, AdditionalProfileWound)
            for item in self.additional_wounds
        ):
            raise TypeError(
                "additional_wounds must contain AdditionalProfileWound values"
            )
        for item in self.additional_wounds:
            replace(item)
        object.__setattr__(self, 'negation_options', tuple(self.negation_options))
        if any(type(item) is not WoundNegationOption for item in self.negation_options):
            raise TypeError('profile Wound negation requires exact typed options')
        for item in self.negation_options:
            replace(item)
        if len({item.rule_id for item in self.negation_options}) != len(self.negation_options):
            raise ValueError('profile Wound negation Rule IDs cannot repeat')


@dataclass(frozen=True, slots=True)
class ProfileStateChangeRequest:
    npc_type: ProfileNpcType
    previous_wounds: int
    current_wounds: int
    defeated: bool


@dataclass(frozen=True, slots=True)
class ProfileWoundResult:
    request_id: str
    state: ProfileInjuryState
    wounds_requested: int
    wounds_inflicted: int
    state_change: ProfileStateChangeRequest
    applied_rule_ids: tuple[str, ...]
    negated_by_rule_id: str | None = field(default=None, kw_only=True)
    wounds_negated: int = field(default=0, kw_only=True)
    familiar_destruction: FamiliarDestructionResult | None = field(default=None,kw_only=True)
    talisman_protection: TalismanProtectionRoll | None = field(default=None,kw_only=True)


def _validate_profile_wound_source(request):
    if type(request) is not ProfileWoundRequest or type(request.npc_type) is not ProfileNpcType:
        raise TypeError('profile Wounds require their exact request and injury policy')
    replace(request)
    if type(request.state) is not ProfileInjuryState or type(request.state.conditions) is not ConditionState:
        raise TypeError('profile Wounds retain their actual exact injury and Conditions')
    replace(request.state)
    replace(request.state.conditions)
    if type(request.state.conditions.conditions) is not frozenset:
        raise TypeError('profile Wounds retain immutable source Conditions')
    if (type(request.additional_wounds) is not tuple or type(request.negation_options) is not tuple
            or any(type(item) is not AdditionalProfileWound for item in request.additional_wounds)):
        raise TypeError('profile Wounds retain exact immutable additional Wounds and negation options')
    if request.state.defeated and request.living_profile_harm is None:
        raise ValueError('a defeated NPC cannot suffer another Wound')


def _expected_profile_wound_result(request, negated_by_rule_id=None, familiar_destruction=None, talisman_protection=None):
    """One chosen cancellation or Familiar replacement precedes HP clamping."""
    _validate_profile_wound_source(request)
    if negated_by_rule_id is not None and (type(negated_by_rule_id) is not str
            or negated_by_rule_id not in {option.rule_id for option in request.negation_options}):
        raise ValueError('profile Wound negation must select an actually offered Rule ID')
    requested = request.base_wounds + sum(item.count for item in request.additional_wounds)
    if request.state.swarm_progress is not None:
        if any(value is not None for value in (negated_by_rule_id,familiar_destruction,talisman_protection)):
            raise ValueError('Swarm Wound immunity requires no additional offer or resource')
        return ProfileWoundResult(request.id,request.state,requested,0,
            ProfileStateChangeRequest(request.npc_type,0,0,False),(SWARM_RULE_ID+':wound-immunity',))
    prevented = 0
    if talisman_protection is not None:
        validate_talisman_protection(talisman_protection, request.id, request.target_id, requested)
        prevented = talisman_protection.prevented
    negated = int(negated_by_rule_id is not None)
    if familiar_destruction is not None:
        from towr.domain.familiar_wound_interception_models import validate_familiar_wound_interception
        validate_familiar_wound_interception(request,familiar_destruction)
        if negated_by_rule_id is not None:
            raise ValueError('an already selected Wound negation precedes Familiar sacrifice')
    remaining = requested - prevented - negated - int(familiar_destruction is not None)
    if remaining < 0:
        raise ValueError('Wound cancellation exceeds the actual incoming Wounds')
    if remaining:
        wounds = min(request.state.wound_limit, request.state.wounds + remaining)
        injury = ProfileInjuryState(wounds, request.state.wound_limit,
            request.state.conditions.without_condition(Condition.STAGGERED),
            wounds >= request.state.wound_limit or request.decapitation_cause is not None,
            request.decapitation_cause)
    else:
        injury = request.state
    inflicted=(remaining if request.living_profile_harm is not None else injury.wounds-request.state.wounds)
    return ProfileWoundResult(request.id, injury, requested, inflicted,
        ProfileStateChangeRequest(request.npc_type, request.state.wounds, injury.wounds, injury.defeated),
        (*tuple(item.rule_id for item in request.additional_wounds),
            *((request.decapitation_cause.rule_id,) if request.decapitation_cause is not None else ()),
            *((negated_by_rule_id,) if negated_by_rule_id is not None else ()),
            *(('RULE-TALENT-002:familiar-combatant',) if familiar_destruction is not None else ()),
            *((PROTECTION_RULE_ID,) if talisman_protection is not None else ())),
        negated_by_rule_id=negated_by_rule_id, wounds_negated=negated,
        familiar_destruction=familiar_destruction, talisman_protection=talisman_protection)


def validate_profile_wound_result_provenance(request, result):
    """Validate the actual early decision without invoking a selector again."""
    if type(result) is not ProfileWoundResult or type(result.state) is not ProfileInjuryState:
        raise TypeError('profile Wound receipt requires exact result and injury families')
    replace(result.state)
    if type(result.state.conditions) is not ConditionState:
        raise TypeError('profile Wound result requires exact Conditions')
    replace(result.state.conditions)
    if (type(result.wounds_requested) is not int or type(result.wounds_inflicted) is not int
            or type(result.wounds_negated) is not int or result.wounds_negated not in (0, 1)
            or type(result.applied_rule_ids) is not tuple
            or type(result.state_change) is not ProfileStateChangeRequest):
        raise TypeError('profile Wound receipt requires exact counters, state change and Rule IDs')
    change = result.state_change
    if (type(change.npc_type) is not ProfileNpcType or type(change.previous_wounds) is not int
            or type(change.current_wounds) is not int or type(change.defeated) is not bool):
        raise TypeError('profile Wound state change requires exact counters and policy')
    expected = _expected_profile_wound_result(request, result.negated_by_rule_id,result.familiar_destruction,result.talisman_protection)
    if result != expected:
        raise ValueError('profile Wound result differs from its actual source and early negation')


@dataclass(frozen=True, slots=True)
class MonstrosityImpactRequest:
    id: str
    state: ProfileInjuryState | CharacterInjuryState
    damage: int
    resilience: int

    def __post_init__(self) -> None:
        _validate_request_id(self.id, "Monstrosity impact request")
        if type(self.state) not in (ProfileInjuryState, CharacterInjuryState):
            raise TypeError("state must be the actual profile or mounted rider injury")
        _validate_non_negative_int(self.damage, "damage")
        _validate_non_negative_int(self.resilience, "resilience")


@dataclass(frozen=True, slots=True)
class MonstrosityImpactResult:
    request_id: str
    state: ProfileInjuryState | CharacterInjuryState
    decision_owner: DecisionOwner | None
    selected_choice: MonstrosityImpactChoice | None
    wound_requested: bool
    reaction_requested: bool
    staggered_applied: bool


def _validate_request_id(value: str, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} id must be a string")
    if not value.strip():
        raise ValueError(f"{name} id must not be empty")


def _validate_rule_id(value: str) -> None:
    if not isinstance(value, str):
        raise TypeError("rule_id must be a string")
    if not value.strip():
        raise ValueError("rule_id must not be empty")


def _validate_positive_int(value: int, name: str) -> None:
    _validate_int(value, name)
    if value < 1:
        raise ValueError(f"{name} must be positive")


def _validate_non_negative_int(value: int, name: str) -> None:
    _validate_int(value, name)
    if value < 0:
        raise ValueError(f"{name} must not be negative")


def _validate_non_zero_int(value: int, name: str) -> None:
    _validate_int(value, name)
    if value == 0:
        raise ValueError(f"{name} must not be zero")


def _validate_int(value: int, name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an integer")


def _validate_bool(value: bool, name: str) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean")


def injury_is_defeated(injury: CharacterInjuryState | ProfileInjuryState) -> bool:
    """A real Character dies; a profile NPC uses its explicit defeat flag.

    Defenceless alone does not turn a living Champion into a defeated Minion.
    """
    if type(injury) is CharacterInjuryState:
        return injury.dead
    if type(injury) is ProfileInjuryState:
        return injury.defeated
    raise TypeError('defeat query requires an actual Character or profile injury state')


def injury_wound_count(injury: CharacterInjuryState | ProfileInjuryState) -> int:
    """Count real Wound records or actual profile Wounds, without an HP alias."""
    if type(injury) is CharacterInjuryState:
        return sum(not wound.healed for wound in injury.wounds)
    if type(injury) is ProfileInjuryState:
        return injury.wounds
    raise TypeError('Wound count requires an actual Character or profile injury state')
