"""Source interfaces and direct fixture adapters."""

from dataclasses import dataclass
from typing import Protocol

from .fixtures import checkins_for, messages_for, telemetry_for
from .models import CheckIn, Message, Telemetry


class SourceError(RuntimeError):
    """An expected source failure with a message safe to display."""


class MessageSource(Protocol):
    def messages(self, client_id: str) -> tuple[Message, ...]: ...


class CheckInSource(Protocol):
    def checkins(self, client_id: str) -> tuple[CheckIn, ...]: ...


class TrackingSource(Protocol):
    def telemetry(self, client_id: str) -> Telemetry: ...


class FixtureSources:
    def messages(self, client_id: str) -> tuple[Message, ...]:
        return messages_for(client_id)

    def checkins(self, client_id: str) -> tuple[CheckIn, ...]:
        return checkins_for(client_id)

    def telemetry(self, client_id: str) -> Telemetry:
        return telemetry_for(client_id)


@dataclass(frozen=True)
class Sources:
    messages: MessageSource
    checkins: CheckInSource
    tracking: TrackingSource
