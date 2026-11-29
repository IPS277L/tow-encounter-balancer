"""Immutable event data shared by prototype battle results and event sinks."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True, slots=True)
class BattleEvent:
    type: str
    round: int
    actor_id: str | None = None
    target_id: str | None = None
    data: Mapping[str, object] = field(default_factory=dict)
