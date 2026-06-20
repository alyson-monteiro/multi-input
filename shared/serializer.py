"""JSON-lines serializer used over TCP sockets."""

from __future__ import annotations

import json
from typing import Any

from shared.events import EventValidationError, InputEvent, validate_event


class SerializerError(ValueError):
    """Raised when a wire message cannot be decoded into a valid event."""


def serialize_event(event: InputEvent | dict[str, Any]) -> str:
    """Serialize an event to compact JSON and append the protocol newline."""
    event_dict = event.to_dict() if isinstance(event, InputEvent) else dict(event)
    validate_event(event_dict)
    return json.dumps(event_dict, separators=(",", ":"), ensure_ascii=False) + "\n"


def deserialize_event(line: str | bytes) -> dict[str, Any]:
    """Deserialize one JSONL message into a validated event dictionary."""
    if isinstance(line, bytes):
        line = line.decode("utf-8")

    try:
        event = json.loads(line.strip())
    except json.JSONDecodeError as exc:
        raise SerializerError(f"invalid JSON event: {exc.msg}") from exc

    try:
        validate_event(event)
    except EventValidationError as exc:
        raise SerializerError(str(exc)) from exc

    return event

