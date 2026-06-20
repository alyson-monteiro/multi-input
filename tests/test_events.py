import pytest

from shared.events import (
    EventValidationError,
    InputEvent,
    KEY_DOWN,
    MOUSE_MOVE,
    create_key_event,
    create_mouse_move,
    validate_event,
)


def test_create_mouse_move_event_contains_screen_metadata():
    event = create_mouse_move(100, 200, screen_width=1920, screen_height=1080).to_dict()

    assert event["type"] == MOUSE_MOVE
    assert event["x"] == 100
    assert event["y"] == 200
    assert event["screen_width"] == 1920
    assert event["screen_height"] == 1080


def test_keyboard_event_accepts_virtual_key_code():
    event = create_key_event(KEY_DOWN, "a", 65).to_dict()

    assert event["key"] == "a"
    assert event["vk"] == 65


def test_unknown_event_type_is_rejected():
    with pytest.raises(EventValidationError):
        validate_event({"timestamp": 1.0, "type": "unknown"})


def test_input_event_from_dict_validates_payload():
    event = InputEvent.from_dict({"timestamp": 1.0, "type": KEY_DOWN, "key": "a"})

    assert event.type == KEY_DOWN
    assert event.data == {"key": "a"}

