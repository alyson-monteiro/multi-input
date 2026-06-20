"""Event model and validation helpers for the JSONL wire protocol."""

from __future__ import annotations

from dataclasses import dataclass, field
from time import time
from typing import Any

MOUSE_MOVE = "mouse_move"
MOUSE_DOWN = "mouse_down"
MOUSE_UP = "mouse_up"
MOUSE_WHEEL = "mouse_wheel"
KEY_DOWN = "key_down"
KEY_UP = "key_up"
HEARTBEAT = "heartbeat"
CONNECT = "connect"
DISCONNECT = "disconnect"

EVENT_TYPES = {
    MOUSE_MOVE,
    MOUSE_DOWN,
    MOUSE_UP,
    MOUSE_WHEEL,
    KEY_DOWN,
    KEY_UP,
    HEARTBEAT,
    CONNECT,
    DISCONNECT,
}

MOUSE_BUTTONS = {"left", "right", "middle"}


class EventValidationError(ValueError):
    """Raised when an event does not match the protocol contract."""


@dataclass(slots=True)
class InputEvent:
    """A normalized input event transferred between server and clients."""

    type: str
    timestamp: float = field(default_factory=time)
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return the event as a JSON-compatible dictionary."""
        event = {"timestamp": self.timestamp, "type": self.type}
        event.update(self.data)
        validate_event(event)
        return event

    @classmethod
    def from_dict(cls, raw_event: dict[str, Any]) -> "InputEvent":
        """Build an InputEvent from a dictionary after protocol validation."""
        validate_event(raw_event)
        data = dict(raw_event)
        event_type = data.pop("type")
        timestamp = float(data.pop("timestamp"))
        return cls(type=event_type, timestamp=timestamp, data=data)


def validate_event(event: dict[str, Any]) -> None:
    """Validate the required fields and type-specific payload shape."""
    if not isinstance(event, dict):
        raise EventValidationError("event must be a dictionary")

    event_type = event.get("type")
    if event_type not in EVENT_TYPES:
        raise EventValidationError(f"unsupported event type: {event_type!r}")

    timestamp = event.get("timestamp")
    if not isinstance(timestamp, (int, float)):
        raise EventValidationError("event timestamp must be numeric")

    if event_type == MOUSE_MOVE:
        _require_number(event, "x")
        _require_number(event, "y")
        _optional_number(event, "screen_width")
        _optional_number(event, "screen_height")
    elif event_type in {MOUSE_DOWN, MOUSE_UP}:
        button = event.get("button")
        if button not in MOUSE_BUTTONS:
            raise EventValidationError(f"unsupported mouse button: {button!r}")
    elif event_type == MOUSE_WHEEL:
        _require_number(event, "dx")
        _require_number(event, "dy")
    elif event_type in {KEY_DOWN, KEY_UP}:
        key = event.get("key")
        if not isinstance(key, str) or not key:
            raise EventValidationError("keyboard events require a non-empty key")
        if "vk" in event and not isinstance(event["vk"], int):
            raise EventValidationError("keyboard event vk must be an integer")


def create_mouse_move(
    x: int,
    y: int,
    *,
    screen_width: int | None = None,
    screen_height: int | None = None,
) -> InputEvent:
    """Create a mouse movement event with absolute screen coordinates."""
    data: dict[str, Any] = {"x": int(x), "y": int(y)}
    if screen_width is not None:
        data["screen_width"] = int(screen_width)
    if screen_height is not None:
        data["screen_height"] = int(screen_height)
    return InputEvent(type=MOUSE_MOVE, data=data)


def create_mouse_button(event_type: str, button: str) -> InputEvent:
    """Create a mouse button down/up event."""
    return InputEvent(type=event_type, data={"button": button})


def create_mouse_wheel(dx: int, dy: int) -> InputEvent:
    """Create a mouse wheel event."""
    return InputEvent(type=MOUSE_WHEEL, data={"dx": int(dx), "dy": int(dy)})


def create_key_event(event_type: str, key: str, vk: int | None = None) -> InputEvent:
    """Create a keyboard down/up event."""
    data: dict[str, Any] = {"key": key}
    if vk is not None:
        data["vk"] = int(vk)
    return InputEvent(type=event_type, data=data)


def create_heartbeat() -> InputEvent:
    """Create a heartbeat event used by clients to detect a live server."""
    return InputEvent(type=HEARTBEAT)


def _require_number(event: dict[str, Any], field_name: str) -> None:
    value = event.get(field_name)
    if not isinstance(value, (int, float)):
        raise EventValidationError(f"{field_name} must be numeric")


def _optional_number(event: dict[str, Any], field_name: str) -> None:
    if field_name in event and not isinstance(event[field_name], (int, float)):
        raise EventValidationError(f"{field_name} must be numeric")

