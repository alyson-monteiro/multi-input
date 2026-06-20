import pytest

from shared.events import MOUSE_MOVE, create_mouse_move
from shared.serializer import SerializerError, deserialize_event, serialize_event


def test_serialize_event_returns_json_line():
    line = serialize_event(create_mouse_move(10, 20))

    assert line.endswith("\n")
    assert '"type":"mouse_move"' in line


def test_deserialize_valid_event():
    event = deserialize_event('{"timestamp":1.0,"type":"mouse_move","x":10,"y":20}\n')

    assert event["type"] == MOUSE_MOVE
    assert event["x"] == 10


def test_invalid_json_raises_serializer_error():
    with pytest.raises(SerializerError):
        deserialize_event("{bad json}\n")


def test_invalid_event_payload_raises_serializer_error():
    with pytest.raises(SerializerError):
        deserialize_event('{"timestamp":1.0,"type":"mouse_move","x":10}\n')

