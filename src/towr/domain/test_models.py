from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.honour_bound_models import HonourBoundOutcomeGrant


class Characteristic(str, Enum):
    STRENGTH = "strength"
    TOUGHNESS = "toughness"
    INITIATIVE = "initiative"
    AGILITY = "agility"
    REASON = "reason"
    FELLOWSHIP = "fellowship"


class Skill(str, Enum):
    MELEE = "melee"
    DEFENCE = "defence"
    SHOOTING = "shooting"
    THROWING = "throwing"
    BRAWN = "brawn"
    TOIL = "toil"
    SURVIVAL = "survival"
    ENDURANCE = "endurance"
    AWARENESS = "awareness"
    DEXTERITY = "dexterity"
    ATHLETICS = "athletics"
    STEALTH = "stealth"
    WILLPOWER = "willpower"
    RECALL = "recall"
    LEADERSHIP = "leadership"
    CHARM = "charm"


class TestQuality(str, Enum):
    NORMAL = "normal"
    GRIM = "grim"
    GLORIOUS = "glorious"


class QualityModifierSource(str, Enum):
    RULE = "rule"
    FATE = "fate"
    TALENT = "talent"


FATE_GLORIOUS_RULE_ID = "RULE-FATE-002:glorious-test"
LUCKSTONE_RULE_ID = "RULE-MAGIC-ITEM-005:luckstone"


class LuckstoneTiming(str, Enum):
    BEFORE = "before"
    AFTER = "after"


@dataclass(frozen=True, slots=True)
class LuckstoneUse:
    """The declared lucky dice added to this actual Test (GM1.1 VI86)."""

    count: int
    timing: LuckstoneTiming
    actor_id: str | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        if type(self.count) is not int or not 1 <= self.count <= 3:
            raise ValueError("a Luckstone use adds one to three lucky dice")
        if type(self.timing) is not LuckstoneTiming:
            raise TypeError("Luckstone requires its actual declared roll timing")
        if self.actor_id is not None and (type(self.actor_id) is not str or not self.actor_id.strip()):
            raise TypeError("native Luckstone use requires its actual owner identity")


class BasicOutcome(str, Enum):
    FAILURE = "failure"
    MARGINAL_SUCCESS = "marginal_success"
    SUCCESS = "success"
    TOTAL_SUCCESS = "total_success"


class OpposedSide(str, Enum):
    INITIATOR = "initiator"
    OPPONENT = "opponent"


class OpposedOutcome(str, Enum):
    INITIATOR_WINS = "initiator_wins"
    OPPONENT_WINS = "opponent_wins"
    BOTH_FAIL = "both_fail"


@dataclass(frozen=True, slots=True)
class TestProfile:
    """A book profile: Characteristic supplies dice and Skill supplies threshold."""

    characteristic: int
    skill: int

    def __post_init__(self) -> None:
        _validate_positive_int(self.characteristic, "characteristic")
        _validate_threshold(self.skill)

    @property
    def base_dice(self) -> int:
        return self.characteristic

    @property
    def threshold(self) -> int:
        return self.skill

    @property
    def maximum_dice(self) -> int:
        return self.characteristic * 2


@dataclass(frozen=True, slots=True)
class InlineProfile:
    """A ready profile, primarily for NPCs whose sheets already contain Xd/Y."""

    dice: int
    threshold: int
    pool_cap: int | None = None

    def __post_init__(self) -> None:
        _validate_positive_int(self.dice, "dice")
        _validate_threshold(self.threshold)
        if self.pool_cap is not None:
            _validate_positive_int(self.pool_cap, "pool_cap")

    @property
    def base_dice(self) -> int:
        return self.dice

    @property
    def maximum_dice(self) -> int:
        return self.pool_cap if self.pool_cap is not None else self.dice * 2


RollProfile = TestProfile | InlineProfile


@dataclass(frozen=True, slots=True)
class DiceModifier:
    rule_id: str
    amount: int
    bypasses_pool_cap: bool = False

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)
        _validate_int(self.amount, "dice modifier amount")
        if self.amount == 0:
            raise ValueError("dice modifier amount must not be zero")
        if self.bypasses_pool_cap and self.amount < 1:
            raise ValueError("only bonus dice can bypass the pool cap")


@dataclass(frozen=True, slots=True)
class QualityModifier:
    rule_id: str
    quality: TestQuality
    source: QualityModifierSource = QualityModifierSource.RULE
    source_id: str | None = None

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)
        if not isinstance(self.quality, TestQuality):
            raise TypeError("quality must be a TestQuality")
        if self.quality is TestQuality.NORMAL:
            raise ValueError("a quality modifier must be Grim or Glorious")
        if not isinstance(self.source, QualityModifierSource):
            raise TypeError("source must be a QualityModifierSource")
        if self.source is QualityModifierSource.FATE:
            if self.quality is not TestQuality.GLORIOUS:
                raise ValueError("Fate can only make a Test Glorious")
            if self.rule_id != FATE_GLORIOUS_RULE_ID:
                raise ValueError("Fate Glorious requires its canonical rule")
            _validate_source_id(self.source_id, "Fate source_id")
        elif self.source is QualityModifierSource.TALENT:
            _validate_source_id(self.source_id, "Talent source_id")
        elif self.source_id is not None:
            raise ValueError("rule-sourced quality cannot name a source_id")


@dataclass(frozen=True, slots=True)
class FateGloriousProof:
    id: str
    session_id: str
    actor_id: str
    test_id: str
    source_spend_id: str
    rule_id: str = FATE_GLORIOUS_RULE_ID

    def __post_init__(self) -> None:
        _validate_source_id(self.id, "Fate proof id")
        _validate_source_id(self.session_id, "Fate proof session_id")
        _validate_source_id(self.actor_id, "Fate proof actor_id")
        _validate_source_id(self.test_id, "Fate proof test_id")
        _validate_source_id(
            self.source_spend_id,
            "Fate proof source_spend_id",
        )
        _validate_rule_id(self.rule_id)
        if self.rule_id != FATE_GLORIOUS_RULE_ID:
            raise ValueError("Fate Glorious proof requires its canonical rule")


@dataclass(frozen=True, slots=True)
class SuccessModifier:
    rule_id: str
    amount: int

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)
        _validate_int(self.amount, "success modifier amount")
        if self.amount == 0:
            raise ValueError("success modifier amount must not be zero")


@dataclass(frozen=True, slots=True)
class RerollLock:
    rule_id: str
    value: int

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)
        _validate_int(self.value, "locked reroll value")
        if not 1 <= self.value <= 10:
            raise ValueError("locked reroll value must be between 1 and 10")


PROFESSIONAL_PRIDE_RULE_ID = 'RULE-PROFILE-TALABEC-002:professional-pride'


@dataclass(frozen=True, slots=True)
class ProfessionalPrideUse:
    purchase_id: str
    item_id: str
    bonus_allowed: bool

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.purchase_id,self.item_id)):
            raise ValueError('Professional Pride requires its actual purchase and physical trapping')
        if type(self.bonus_allowed) is not bool:
            raise TypeError('Professional Pride bonus requires its exact effective permission')

    @property
    def rule_id(self):return PROFESSIONAL_PRIDE_RULE_ID+':'+self.purchase_id


@dataclass(frozen=True, slots=True)
class TestRequest:
    id: str
    profile: RollProfile
    dice_modifiers: tuple[DiceModifier, ...] = field(default_factory=tuple)
    quality_modifiers: tuple[QualityModifier, ...] = field(default_factory=tuple)
    success_modifiers: tuple[SuccessModifier, ...] = field(default_factory=tuple)
    reroll_locks: tuple[RerollLock, ...] = field(default_factory=tuple)
    automatic_failure_rule_id: str | None = field(default=None, kw_only=True)
    luckstone: LuckstoneUse | None = field(default=None, kw_only=True)
    professional_pride: tuple[ProfessionalPrideUse,...] = field(default=(),kw_only=True)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str):
            raise TypeError("test request id must be a string")
        if not self.id.strip():
            raise ValueError("test request id must not be empty")
        if self.automatic_failure_rule_id is not None:
            _validate_rule_id(self.automatic_failure_rule_id)
        if self.luckstone is not None:
            if type(self.luckstone) is not LuckstoneUse:
                raise TypeError("Luckstone use must retain its typed declaration")
            self.luckstone.__post_init__()
        object.__setattr__(self, "dice_modifiers", tuple(self.dice_modifiers))
        object.__setattr__(self, "quality_modifiers", tuple(self.quality_modifiers))
        object.__setattr__(self, "success_modifiers", tuple(self.success_modifiers))
        object.__setattr__(self, "reroll_locks", tuple(self.reroll_locks))
        if (type(self.professional_pride) is not tuple or any(type(row) is not ProfessionalPrideUse for row in self.professional_pride)
                or len({row.purchase_id for row in self.professional_pride})!=len(self.professional_pride)
                or len({row.item_id for row in self.professional_pride})!=len(self.professional_pride)):
            raise ValueError('Professional Pride Tests retain their distinct typed item purchases')
        for row in self.professional_pride:row.__post_init__()
        if not isinstance(self.profile, (TestProfile, InlineProfile)):
            raise TypeError("profile must be a TestProfile or InlineProfile")
        if not all(isinstance(item, DiceModifier) for item in self.dice_modifiers):
            raise TypeError("dice_modifiers must contain DiceModifier values")
        if not all(
            isinstance(item, QualityModifier) for item in self.quality_modifiers
        ):
            raise TypeError("quality_modifiers must contain QualityModifier values")
        fate_modifiers = tuple(
            item
            for item in self.quality_modifiers
            if item.source is QualityModifierSource.FATE
        )
        if len(fate_modifiers) > 1:
            raise ValueError("a Test cannot spend Fate on Glorious twice")
        if fate_modifiers and sum(
            item.quality is TestQuality.GLORIOUS
            for item in self.quality_modifiers
        ) > 1:
            raise ValueError("Fate cannot be spent on an already Glorious Test")
        bound_source_ids = tuple(
            item.source_id
            for item in self.quality_modifiers
            if item.source is not QualityModifierSource.RULE
        )
        if len(set(bound_source_ids)) != len(bound_source_ids):
            raise ValueError("bound quality modifier source IDs must be unique")
        if not all(
            isinstance(item, SuccessModifier) for item in self.success_modifiers
        ):
            raise TypeError("success_modifiers must contain SuccessModifier values")
        if not all(isinstance(item, RerollLock) for item in self.reroll_locks):
            raise TypeError("reroll_locks must contain RerollLock values")
        lock_rule_ids = tuple(item.rule_id for item in self.reroll_locks)
        if len(set(lock_rule_ids)) != len(lock_rule_ids):
            raise ValueError("reroll lock rule IDs must be unique")
        lock_values = tuple(item.value for item in self.reroll_locks)
        if len(set(lock_values)) != len(lock_values):
            raise ValueError("reroll lock values must be unique")


@dataclass(frozen=True, slots=True)
class InitialTestRoll:
    """Immutable snapshot of a Test after its initial dice, before rerolls."""

    request: TestRequest
    base_dice: int
    pool_cap: int
    regular_dice_delta: int
    cap_bypassing_dice: int
    dice_before_minimum: int
    rolled_dice: int
    threshold: int
    minimum_die_rule_applied: bool
    initial_values: tuple[int, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.request, TestRequest):
            raise TypeError("request must be a TestRequest")
        expected = _expected_initial_roll_parameters(self.request)
        actual = (
            self.base_dice,
            self.pool_cap,
            self.regular_dice_delta,
            self.cap_bypassing_dice,
            self.dice_before_minimum,
            self.rolled_dice,
            self.threshold,
            self.minimum_die_rule_applied,
        )
        if actual != expected or any(
            type(value) is not type(expected_value)
            for value, expected_value in zip(actual, expected, strict=True)
        ):
            raise ValueError("initial Test roll has stale pool provenance")
        values = tuple(self.initial_values)
        if len(values) != self.rolled_dice:
            raise ValueError("initial Test values do not match the rolled pool")
        if any(
            not isinstance(value, int)
            or isinstance(value, bool)
            or not 1 <= value <= 10
            for value in values
        ):
            raise ValueError("initial Test values must be integers from 1 to 10")
        object.__setattr__(self, "initial_values", values)


@dataclass(frozen=True, slots=True)
class RerollTrace:
    index: int
    original: int
    replacement: int


@dataclass(frozen=True, slots=True)
class RollTrace:
    request_id: str
    base_dice: int
    pool_cap: int
    regular_dice_delta: int
    cap_bypassing_dice: int
    dice_before_minimum: int
    rolled_dice: int
    threshold: int
    minimum_die_rule_applied: bool
    quality: TestQuality
    initial_values: tuple[int, ...]
    rerolls: tuple[RerollTrace, ...]
    final_values: tuple[int, ...]
    rolled_successes: int
    success_delta: int
    successes: int
    applied_rule_ids: tuple[str, ...]
    luckstone: LuckstoneUse | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        if self.luckstone is not None:
            if type(self.luckstone) is not LuckstoneUse:
                raise TypeError("lucky dice trace requires its actual typed declaration")
            self.luckstone.__post_init__()

    @property
    def lucky_indices(self) -> tuple[int, ...]:
        if self.luckstone is None:
            return ()
        return tuple(range(self.rolled_dice - self.luckstone.count, self.rolled_dice))


@dataclass(frozen=True, slots=True)
class TestResult:
    trace: RollTrace
    honour_bound: HonourBoundOutcomeGrant | None = field(default=None, kw_only=True)

    def __post_init__(self):
        if self.honour_bound is not None:
            from dataclasses import fields, replace
            from towr.domain.honour_bound_models import HonourBoundOutcomeGrant
            if type(self.honour_bound) is not HonourBoundOutcomeGrant:
                raise TypeError('a Test outcome override requires its exact Honour Bound grant')
            if (type(self.honour_bound.maximum_successes) is not int
                    or replace(self.honour_bound) != self.honour_bound):
                raise ValueError('cached Honour Bound maximum differs from its actual Test source')
            raw = self.honour_bound.raw_test.trace
            if (type(self.trace) is not RollTrace
                    or any(type(getattr(self.trace,item.name)) is not type(getattr(raw,item.name))
                        for item in fields(RollTrace))
                    or any(type(value) is not int for value in (*self.trace.initial_values,*self.trace.final_values))
                    or any(type(value) is not RerollTrace
                        or any(type(getattr(value,name)) is not int for name in ('index','original','replacement'))
                        for value in self.trace.rerolls)
                    or any(type(value) is not str for value in self.trace.applied_rule_ids)
                    or self.trace != raw):
                raise ValueError('Honour Bound cannot rewrite or replace the actual raw Test trace')

    @property
    def successes(self) -> int:
        return self.trace.successes

    @property
    def effective_successes(self) -> int:
        return self.successes if self.honour_bound is None else self.honour_bound.maximum_successes

    @property
    def succeeded(self) -> bool:
        return self.honour_bound is not None or self.effective_successes > 0


@dataclass(frozen=True, slots=True)
class BasicTestResult:
    test: TestResult
    outcome: BasicOutcome


@dataclass(frozen=True, slots=True)
class TieBreak:
    rule_id: str
    winner: OpposedSide

    def __post_init__(self) -> None:
        _validate_rule_id(self.rule_id)
        if not isinstance(self.winner, OpposedSide):
            raise TypeError("winner must be an OpposedSide")


@dataclass(frozen=True, slots=True)
class OpposedTestRequest:
    id: str
    initiator: TestRequest
    opponent: TestRequest
    tie_break: TieBreak

    def __post_init__(self) -> None:
        if not isinstance(self.id, str):
            raise TypeError("opposed test request id must be a string")
        if not self.id.strip():
            raise ValueError("opposed test request id must not be empty")


@dataclass(frozen=True, slots=True)
class OpposedTestResult:
    request_id: str
    initiator: TestResult
    opponent: TestResult
    outcome: OpposedOutcome
    winner: OpposedSide | None
    success_margin: int
    consequence: BasicOutcome | None
    tie_break_applied: bool
    tie_break_rule_id: str | None


def _expected_initial_roll_parameters(
    request: TestRequest,
) -> tuple[int, int, int, int, int, int, int, bool]:
    regular_delta = sum(
        modifier.amount
        for modifier in request.dice_modifiers
        if not modifier.bypasses_pool_cap
    ) + sum(row.bonus_allowed for row in request.professional_pride)
    bypassing_dice = sum(
        modifier.amount
        for modifier in request.dice_modifiers
        if modifier.bypasses_pool_cap
    )
    capped_dice = min(
        request.profile.base_dice + regular_delta,
        request.profile.maximum_dice,
    )
    dice_before_minimum = capped_dice + bypassing_dice
    if request.automatic_failure_rule_id is not None:
        return (request.profile.base_dice,request.profile.maximum_dice,regular_delta,
            bypassing_dice,dice_before_minimum,0,request.profile.threshold,False)
    minimum_die_rule_applied = dice_before_minimum < 1
    rolled_dice = max(1, dice_before_minimum)
    threshold = 1 if minimum_die_rule_applied else request.profile.threshold
    if request.luckstone is not None:
        rolled_dice += request.luckstone.count
        if rolled_dice > request.profile.maximum_dice:
            raise ValueError("Luckstone dice exceed the actual Test pool cap")
    return (
        request.profile.base_dice,
        request.profile.maximum_dice,
        regular_delta,
        bypassing_dice,
        dice_before_minimum,
        rolled_dice,
        threshold,
        minimum_die_rule_applied,
    )


def rolled_test_successes(request: TestRequest, values: tuple[int, ...], threshold: int) -> int:
    """The final lucky face can spoil the pool without rewriting any die."""
    if request.luckstone is not None and 10 in values[-request.luckstone.count:]:
        return 0
    return sum(value <= threshold for value in values)


def test_applied_rule_ids(request: TestRequest) -> tuple[str, ...]:
    rules = tuple(modifier.rule_id for modifiers in (
        request.dice_modifiers, request.quality_modifiers,
        request.success_modifiers, request.reroll_locks,
    ) for modifier in modifiers)
    rules=(*rules,*(row.rule_id for row in request.professional_pride))
    if request.luckstone is not None:
        return (*rules, LUCKSTONE_RULE_ID)
    return rules


def _validate_threshold(value: int) -> None:
    _validate_int(value, "skill/threshold")
    if not 1 <= value <= 10:
        raise ValueError("skill/threshold must be between 1 and 10")


def _validate_rule_id(rule_id: str) -> None:
    if not isinstance(rule_id, str):
        raise TypeError("rule_id must be a string")
    if not rule_id.strip():
        raise ValueError("rule_id must not be empty")


def _validate_source_id(value: str | None, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")


def _validate_positive_int(value: int, name: str) -> None:
    _validate_int(value, name)
    if value < 1:
        raise ValueError(f"{name} must be positive")


def _validate_int(value: int, name: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an integer")
