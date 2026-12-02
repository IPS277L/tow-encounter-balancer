"""An actual, unrolled Wounds Table obligation awaiting Martyr routing."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest


@dataclass(frozen=True, slots=True)
class DeferredCharacterWound:
    source_request: CharacterWoundLifecycleRollRequest

    def __post_init__(self) -> None:
        # Lazy admission avoids the lifecycle/Fate/resolution import cycle and
        # reuses Martyr's source-bound, nonfixed preparation checks.
        from towr.domain.faith_martyr_models import _roll

        source = self.source_request
        _roll(source)
        wound = source.wound
        body = wound.state
        if any(type(value) is not str for value in (
                source.id, source.target_id, source.rule_id, wound.id)):
            raise TypeError("deferred Wound retains exact source identifiers")
        if type(wound.base_dice) is not int or type(body.dead) is not bool:
            raise TypeError("deferred Wound retains exact preparation scalars")
        for row in body.wounds:
            if (type(row.roll_values) is not tuple
                    or any(type(value) is not int for value in row.roll_values)
                    or any(type(value) is not bool for value in (
                        row.treated, row.effect_resolved, row.healed))
                    or replace(row) != row):
                raise TypeError("deferred Wound retains immutable actual Wound records")

    @property
    def interception_rule_id(self) -> str:
        return "RULE-FAITH-003:martyr-transfer"

    @property
    def id(self) -> str:
        return self.source_request.id + ":martyr"

    @property
    def request_id(self) -> str:
        return self.id

    @property
    def target_id(self) -> str:
        return self.source_request.target_id
