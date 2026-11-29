from __future__ import annotations

from typing import Protocol
from towr.domain.battle_event import BattleEvent


class EventSink(Protocol):
    def emit(self, event: BattleEvent) -> None: ...


class NullEventSink:
    def emit(self, event: BattleEvent) -> None:
        del event


class RecordingEventSink:
    def __init__(self) -> None:
        self.events: list[BattleEvent] = []

    def emit(self, event: BattleEvent) -> None:
        self.events.append(event)

