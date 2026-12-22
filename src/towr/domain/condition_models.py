from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Condition(str, Enum):
    ABLAZE = "ablaze"
    BLINDED = "blinded"
    BROKEN = "broken"
    BURDENED = "burdened"
    CRITICALLY_INJURED = "critically_injured"
    DEAFENED = "deafened"
    DEFENCELESS = "defenceless"
    DISTRACTED = "distracted"
    DRAINED = "drained"
    PRONE = "prone"
    STAGGERED = "staggered"


class EffectClassification(str, Enum):
    UNCLASSIFIED = "unclassified"
    PSYCHOLOGICAL = "psychological"
    MUNDANE_FIRE = "mundane_fire"


_MAGICAL_IGNITION_RULES = frozenset((
    'RULE-SPELL-002:ignite-missiles', 'RULE-SPELL-003:flaming-sword',
    'RULE-SPELL-003:spontaneous-combustion', 'RULE-MAGIC-ITEM-003:dragon-fire-arrow',
    'RULE-FAITH-003:hammer-of-sigmar-first-hit', 'RULE-SPELL-005:screaming-skull',
))


def magical_ignition(rule_id: str) -> bool:
    category, _, tier = rule_id.partition(':')
    return rule_id in _MAGICAL_IGNITION_RULES or (
        category == 'RULE-SPELL-001' and tier.partition(':')[0] in ('petty', 'cardinal', 'advanced', 'master'))


@dataclass(frozen=True, slots=True)
class RepeatedConditionReplacement:
    """Replace a repeated Condition application with another Condition."""

    condition: Condition
    replacement: Condition
    rule_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.condition, Condition):
            raise TypeError("condition must be a Condition")
        if not isinstance(self.replacement, Condition):
            raise TypeError("replacement must be a Condition")
        if self.condition is self.replacement:
            raise ValueError("replacement must differ from condition")
        _validate_non_empty_string(self.rule_id, "replacement rule_id")


@dataclass(frozen=True, slots=True)
class EffectImmunity:
    classification: EffectClassification
    rule_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.classification, EffectClassification):
            raise TypeError(
                "classification must be an EffectClassification"
            )
        if self.classification is EffectClassification.UNCLASSIFIED:
            raise ValueError("an immunity must name a classified effect")
        _validate_non_empty_string(self.rule_id, "immunity rule_id")


@dataclass(frozen=True, slots=True)
class EffectApplicationRequest:
    id: str
    source_rule_id: str
    classification: EffectClassification = EffectClassification.UNCLASSIFIED
    immunities: tuple[EffectImmunity, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Effect application id")
        _validate_non_empty_string(self.source_rule_id, "source_rule_id")
        if not isinstance(self.classification, EffectClassification):
            raise TypeError(
                "classification must be an EffectClassification"
            )
        immunities = tuple(self.immunities)
        if not all(isinstance(item, EffectImmunity) for item in immunities):
            raise TypeError("immunities must contain EffectImmunity values")
        classifications = tuple(item.classification for item in immunities)
        if len(set(classifications)) != len(classifications):
            raise ValueError("effect immunity classifications must be unique")
        object.__setattr__(self, "immunities", immunities)


@dataclass(frozen=True, slots=True)
class EffectApplicationResult:
    request_id: str
    blocked: bool
    source_rule_id: str
    blocked_by_rule_id: str | None
    applied_rule_ids: tuple[str, ...]


class StaggerChoice(str, Enum):
    GIVE_GROUND = "give_ground"
    FALL_PRONE = "fall_prone"
    SUFFER_WOUND = "suffer_wound"


class StaggerOutcome(str, Enum):
    CONDITION_ADDED = "condition_added"
    GAVE_GROUND = "gave_ground"
    FELL_PRONE = "fell_prone"
    WOUND_REQUESTED = "wound_requested"


@dataclass(frozen=True, slots=True)
class ConditionImmunity:
    """One specific immunity from a complete acquisition or printed profile."""
    condition: Condition
    source_talent: object = None
    source_profile: object = field(default=None, kw_only=True)
    source_swarm: object = field(default=None, kw_only=True)

    def __post_init__(self):
        from towr.domain.talent_catalog import TalentId
        from towr.domain.talent_models import AcquiredTalent
        from dataclasses import replace
        if self.source_swarm is not None:
            from towr.domain.swarm_models import SwarmSource
            if (self.source_talent is not None or self.source_profile is not None
                    or type(self.source_swarm) is not SwarmSource or type(self.condition) is not Condition):
                raise ValueError('Swarm immunity requires its actual source and typed Condition')
            replace(self.source_swarm)
            return
        if self.source_profile is not None:
            from towr.domain.npc_roster_models import NpcDefinition
            from towr.domain.npc_support_models import npc_support_source
            if (self.source_talent is not None or type(self.source_profile) is not NpcDefinition
                    or type(self.condition) is not Condition):
                raise ValueError('printed immunity requires its actual NPC definition and typed Condition')
            source = npc_support_source(self.source_profile)
            if source is not None:
                replace(source)
            generated = self.source_profile.generated_components
            if generated is not None and generated.support != self.source_profile.support:
                raise ValueError('printed immunity changed its generated ability source')
            if (source is None or not (source.paragons and self.condition in (Condition.BROKEN,Condition.DISTRACTED)
                    or source.unbreakable and self.condition is Condition.BROKEN)):
                raise ValueError('printed immunity requires its exact source ability and Condition')
            return
        if type(self.source_talent) is not AcquiredTalent:
            raise TypeError('Condition immunity retains its complete acquired Talent')
        replace(self.source_talent)
        expected = {TalentId.QUESTING_VOW: Condition.DISTRACTED,
                    TalentId.GRAIL_VOW: Condition.BROKEN,
                    TalentId.UNBREAKABLE: Condition.BROKEN}
        if type(self.condition) is not Condition or expected.get(self.source_talent.id) is not self.condition:
            raise ValueError('Talent immunity must match its printed specific Condition')

    @property
    def rule_id(self):
        if self.source_swarm is not None:
            from towr.domain.swarm_models import SWARM_RULE_ID
            return SWARM_RULE_ID + ':condition-immunity'
        if self.source_profile is not None:
            from towr.domain.npc_support_models import npc_support_source
            if npc_support_source(self.source_profile).paragons:
                from towr.domain.pc_npc_psychology_models import PARAGONS_RULE_ID
                return PARAGONS_RULE_ID
            from towr.domain.pc_flagellant_policy_models import UNBREAKABLE_RULE_ID
            return UNBREAKABLE_RULE_ID
        return 'RULE-TALENT-002:' + self.source_talent.id.value + '-immunity'


@dataclass(frozen=True, slots=True)
class ConditionState:
    conditions: frozenset[Condition] = field(default_factory=frozenset)
    immunities: tuple[ConditionImmunity, ...] = field(default=(), kw_only=True)
    fire_hazard_rating: int | None = field(default=None, kw_only=True)
    magical_fire_hazard_rating: int = field(default=0, kw_only=True)
    mundane_fire_hazard_rating: int | None = field(default=None, kw_only=True)
    broken_recovery_threshold: int = field(default=1, kw_only=True)

    def __post_init__(self) -> None:
        values = frozenset(self.conditions)
        if (type(self.broken_recovery_threshold) is not int or self.broken_recovery_threshold < 1
                or self.broken_recovery_threshold > 1 and Condition.BROKEN not in values):
            raise ValueError('only active Broken can retain an elevated recovery threshold')
        if not all(isinstance(item, Condition) for item in values):
            raise TypeError("conditions must contain Condition values")
        object.__setattr__(self, "conditions", values)
        if type(self.immunities) is not tuple or any(type(row) is not ConditionImmunity for row in self.immunities):
            raise TypeError('specific Condition immunities require their exact ordered Talent sources')
        from dataclasses import replace
        for row in self.immunities:
            replace(row)
        if len({row.condition for row in self.immunities}) != len(self.immunities):
            raise ValueError('specific Condition immunities cannot repeat')
        if any(row.condition in values for row in self.immunities):
            raise ValueError('an immune Condition cannot be present')
        if self.fire_hazard_rating is not None and (Condition.ABLAZE not in values
                or type(self.fire_hazard_rating) is not int or self.fire_hazard_rating < 1):
            raise ValueError('a fire Hazard rating requires its actual Ablaze Condition')
        magic, mundane = self.magical_fire_hazard_rating, self.mundane_fire_hazard_rating
        if (type(magic) is not int or magic < 0 or bool(magic) != (mundane is not None)
                or magic and (Condition.ABLAZE not in values or type(mundane) is not int or mundane < 0
                    or max(magic,mundane) != (self.fire_hazard_rating or 2))):
            raise ValueError('an identified magical flame must retain its independent fire ratings')

    def immunity(self, condition):
        return next((row for row in self.immunities if row.condition is condition), None)

    def replacing(self, conditions):
        """Keep the actor's actual immunities when replacing physical causes."""
        values=frozenset(conditions)-frozenset(row.condition for row in self.immunities)
        rating=self.fire_hazard_rating if Condition.ABLAZE in values else None
        burning = Condition.ABLAZE in values
        return ConditionState(values,immunities=self.immunities,fire_hazard_rating=rating,
            magical_fire_hazard_rating=self.magical_fire_hazard_rating if burning else 0,
            mundane_fire_hazard_rating=self.mundane_fire_hazard_rating if burning else None,
            broken_recovery_threshold=self.broken_recovery_threshold if Condition.BROKEN in values else 1)

    def has(self, condition: Condition) -> bool:
        return condition in self.conditions

    @property
    def ablaze_rating(self) -> int:
        return (self.fire_hazard_rating or 2) if self.has(Condition.ABLAZE) else 0

    @property
    def ordinary_fire_rating(self) -> int:
        return self.ablaze_rating if self.mundane_fire_hazard_rating is None else self.mundane_fire_hazard_rating

    def with_condition(self, condition: Condition, *, fire_hazard_rating: int | None = None,
                       magical_fire: bool = False) -> ConditionState:
        if not isinstance(condition, Condition):
            raise TypeError("condition must be a Condition")
        if fire_hazard_rating is not None and (condition is not Condition.ABLAZE
                or type(fire_hazard_rating) is not int or fire_hazard_rating < 1):
            raise ValueError('only Ablaze takes a positive fire Hazard rating')
        if self.immunity(condition) is not None:
            return self
        if condition is not Condition.ABLAZE:
            return self.replacing(self.conditions | {condition})
        mundane = self.ordinary_fire_rating
        magic = self.magical_fire_hazard_rating
        if magical_fire:
            magic = max(magic,fire_hazard_rating or 2)
        else:
            mundane = max(mundane,fire_hazard_rating or 2)
        strongest = max(magic,mundane)
        return ConditionState(self.conditions | {condition},immunities=self.immunities,
            fire_hazard_rating=None if strongest == 2 else strongest, magical_fire_hazard_rating=magic,
            mundane_fire_hazard_rating=mundane if magic else None,
            broken_recovery_threshold=self.broken_recovery_threshold)

    def without_condition(self, condition: Condition) -> ConditionState:
        if not isinstance(condition, Condition):
            raise TypeError("condition must be a Condition")
        return self.replacing(self.conditions - {condition})


@dataclass(frozen=True, slots=True)
class ConditionApplicationRequest:
    id: str
    state: ConditionState
    condition: Condition
    source_rule_id: str
    classification: EffectClassification = EffectClassification.UNCLASSIFIED
    immunities: tuple[EffectImmunity, ...] = field(default_factory=tuple)
    fire_hazard_rating: int | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _validate_non_empty_string(self.id, "Condition application id")
        if not isinstance(self.state, ConditionState):
            raise TypeError("state must be a ConditionState")
        if not isinstance(self.condition, Condition):
            raise TypeError("condition must be a Condition")
        if self.fire_hazard_rating is not None and (self.condition is not Condition.ABLAZE
                or type(self.fire_hazard_rating) is not int or self.fire_hazard_rating < 1):
            raise ValueError('a fire Hazard rating requires its own Ablaze application')
        _validate_non_empty_string(self.source_rule_id, "source_rule_id")
        if not isinstance(self.classification, EffectClassification):
            raise TypeError(
                "classification must be an EffectClassification"
            )
        immunities = tuple(self.immunities)
        if not all(isinstance(item, EffectImmunity) for item in immunities):
            raise TypeError("immunities must contain EffectImmunity values")
        classifications = tuple(item.classification for item in immunities)
        if len(set(classifications)) != len(classifications):
            raise ValueError("effect immunity classifications must be unique")
        object.__setattr__(self, "immunities", immunities)


@dataclass(frozen=True, slots=True)
class ConditionApplicationResult:
    request_id: str
    state: ConditionState
    condition: Condition
    was_already_present: bool
    blocked: bool
    source_rule_id: str
    blocked_by_rule_id: str | None
    applied_rule_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StaggerRequest:
    id: str
    state: ConditionState
    can_leave_zone: bool
    has_given_ground_this_round: bool
    require_choice: bool = field(default=False, kw_only=True)
    must_choose_wound: bool = field(default=False, kw_only=True)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str):
            raise TypeError("stagger request id must be a string")
        if not self.id.strip():
            raise ValueError("stagger request id must not be empty")
        if not isinstance(self.state, ConditionState):
            raise TypeError("state must be a ConditionState")
        _validate_bool(self.can_leave_zone, "can_leave_zone")
        _validate_bool(self.require_choice, "require_choice")
        _validate_bool(self.must_choose_wound, "must_choose_wound")
        _validate_bool(
            self.has_given_ground_this_round,
            "has_given_ground_this_round",
        )


@dataclass(frozen=True, slots=True)
class StaggerResult:
    request_id: str
    state: ConditionState
    outcome: StaggerOutcome
    allowed_choices: tuple[StaggerChoice, ...]
    selected_choice: StaggerChoice | None
    wound_requested: bool
    gave_ground: bool


def _validate_bool(value: bool, name: str) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean")


def _validate_non_empty_string(value: str, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")
